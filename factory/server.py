"""The dashboard's web server. Only this PC can reach it. The one thing a page can change is the reader's own label for a finding."""
import datetime as dt, json, logging, re, threading
from contextlib import asynccontextmanager
from typing import Literal
import psycopg
from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware
from . import config, importer, postgres, schema

EVERY = 60                                                                # seconds between imports
SQL = {p.stem: p.read_text(encoding="utf-8") for p in (config.HERE / "sql").glob("*.sql")}
LABELS = config.DATA / "your-labels.json"                                 # everything else can be imported again, these cannot
log = logging.getLogger("factory")


class Server:
    pool = None; problem = ""; stop = threading.Event(); quit = None

    def keep_importing(self):
        while not self.stop.is_set():
            try: importer.run(self.url); self.problem = ""; wait = EVERY
            except Exception as e:                                        # the pages keep the last good import, and say that it is old
                self.problem = type(e).__name__; wait = 10; log.exception("import failed")
                if isinstance(e, psycopg.OperationalError):               # the database is gone: bring it back
                    try: postgres.start()
                    except Exception: log.exception("the database did not start")
            self.stop.wait(wait)


server = Server()


@asynccontextmanager
async def life(app):
    server.url = config.database(); server.stop.clear()
    server.pool = ConnectionPool(server.url, min_size=1, max_size=6, kwargs={"row_factory": dict_row, "autocommit": True}, open=True, check=ConnectionPool.check_connection)
    with server.pool.connection() as db, db.transaction():
        schema.apply(db)
        if LABELS.exists() and not db.execute("SELECT 1 FROM cause_labels LIMIT 1").fetchone():      # a new database: bring the reader's labels back
            with db.cursor() as c: c.executemany("INSERT INTO cause_labels (finding_id, cause) VALUES (%s, %s)", list(json.loads(LABELS.read_text(encoding="utf-8")).items()))
    worker = threading.Thread(target=server.keep_importing, daemon=True); worker.start()
    yield
    server.stop.set(); worker.join(20); server.pool.close()


app = FastAPI(title="Agent factory dashboard", lifespan=life)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.middleware("http")
async def headers(request, call_next):
    if request.method not in ("GET", "HEAD") and request.headers.get("x-dashboard") != "1":     # another website cannot send this header
        from starlette.responses import JSONResponse
        return JSONResponse({"detail": "only from the dashboard's own pages"}, 403)
    answer = await call_next(request)
    if not request.url.path.startswith(("/docs", "/openapi")):
        answer.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
    answer.headers["X-Content-Type-Options"] = "nosniff"
    if not request.url.path.startswith("/assets/"): answer.headers["Cache-Control"] = "no-cache"
    return answer


def ask(name, **values):
    with server.pool.connection() as db: return db.execute(SQL[name], values or None).fetchall() if values else db.execute(SQL[name].replace("%%", "%")).fetchall()


@app.get("/api/health")
def health(): return {"app": "agent-factory"}


@app.post("/api/stop")
def stop():
    if server.quit: server.quit()
    return {"ok": bool(server.quit)}


@app.get("/api/now")
def now():
    """Every ticket and where it stands, the coordinator's newest note, and how fresh all this is."""
    with server.pool.connection() as db:
        notes = {n["name"]: n for n in db.execute("SELECT * FROM notes")}; last = db.execute("SELECT max(started_at) AS at FROM imports").fetchone()["at"]
    return {"tickets": ask("tickets", id=None), "agents": ask("agents"), "note": {k: n["text"] for k, n in notes.items()}, "note_at": notes.get("Status", {}).get("at"),
            "imported_at": last, "problem": server.problem}


@app.get("/api/tickets/{tid}")
def story(tid: str):
    found = ask("tickets", id=tid) if re.fullmatch(r"[A-Z]+-\d+", tid) else None
    if not found: raise HTTPException(404, "There is no such ticket")
    return {"ticket": found[0], **{part: ask("story_" + part, id=tid) for part in ("attempts", "commits", "repeats", "tokens")}}


@app.get("/api/patterns")
def patterns(): return {part: ask("patterns_" + part) for part in ("weeks", "rounds", "causes", "repeats", "builders", "checks", "gaps")}


@app.get("/api/costs")
def costs(days: int = Query(30, ge=1, le=3650)): return {part: ask("costs_" + part, days=days, today=dt.date.today()) for part in ("days", "work", "tickets", "sessions")}


class Label(BaseModel):
    finding_id: str
    cause: Literal["unclear_ticket", "bug", "missing_test", "regression", "environment", "scope", "paperwork", "missing_proof"] | None


@app.put("/api/labels")
def label(new: Label):
    """The reader's own reason for a finding; none takes it back."""
    with server.pool.connection() as db, db.transaction():
        if not db.execute("SELECT 1 FROM findings WHERE id = %s", (new.finding_id,)).fetchone(): raise HTTPException(404, "There is no such finding")
        if new.cause: db.execute("INSERT INTO cause_labels (finding_id, cause) VALUES (%s, %s) ON CONFLICT (finding_id) DO UPDATE SET cause = excluded.cause, set_at = now()", (new.finding_id, new.cause))
        else: db.execute("DELETE FROM cause_labels WHERE finding_id = %s", (new.finding_id,))
        mine = db.execute("SELECT finding_id, cause FROM cause_labels ORDER BY finding_id").fetchall()
    LABELS.parent.mkdir(parents=True, exist_ok=True); part = LABELS.with_suffix(".part"); part.write_text(json.dumps({r["finding_id"]: r["cause"] for r in mine}, indent=1), encoding="utf-8"); part.replace(LABELS)
    return {"ok": True}


if (config.HERE / "web/dist").exists(): app.mount("/", StaticFiles(directory=config.HERE / "web/dist", html=True))
