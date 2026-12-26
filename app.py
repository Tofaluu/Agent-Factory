"""The dashboard's local web server.   uv run python app.py   then open http://127.0.0.1:8321

Only this PC can reach it, and it only reads: there is no way to change anything through it."""
import logging, sqlite3, threading, time
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
import importer, queries

EVERY = 60  # seconds between imports
PROBLEM = {"text": ""}
STOP = threading.Event()


def refresh():
    while not STOP.is_set():
        try: importer.run()[0].close(); PROBLEM["text"] = ""
        except Exception as e:                                            # keep showing the last good import, and say so
            PROBLEM["text"] = "%s: %s" % (type(e).__name__, e); logging.exception("import failed")
        STOP.wait(EVERY)


@asynccontextmanager
async def life(app):
    importer.connect().close(); threading.Thread(target=refresh, daemon=True).start()
    yield
    STOP.set()


app = FastAPI(title="Agent factory dashboard", lifespan=life)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def only_our_own_code(request, call_next):
    answer = await call_next(request)
    if not request.url.path.startswith(("/docs", "/openapi")): answer.headers["Content-Security-Policy"] = "default-src 'self'"
    answer.headers["Cache-Control"] = "no-cache"; return answer


def ask(sql, *args):
    db = sqlite3.connect("file:%s?mode=ro" % importer.HERE.joinpath("factory.db").as_posix(), uri=True, timeout=10); db.row_factory = sqlite3.Row
    try: return [dict(r) for r in db.execute(sql, args)]
    finally: db.close()


@app.get("/api/tickets")
def tickets():
    """Every ticket and where it stands, the orchestrator's newest note, and how fresh all this is."""
    notes = {r["name"]: r for r in ask("SELECT * FROM notes")}
    return {"tickets": ask(queries.TICKETS + " ORDER BY last_seen DESC"), "note": {k: v["text"] for k, v in notes.items() if k != "Imported"},
            "note_at": notes.get("Status", {}).get("at"), "imported_at": notes.get("Imported", {}).get("at"), "problem": PROBLEM["text"]}


@app.get("/api/tickets/{tid}")
def story(tid: str):
    found = ask(queries.ONE, tid)
    if not found: raise HTTPException(404, "no ticket " + tid)
    attempts = ask(queries.ATTEMPTS, tid)
    for key, rows in (("findings", ask(queries.FINDINGS, tid)), ("failed", ask(queries.FAILED, tid))):
        for a in attempts: a[key] = [r for r in rows if r["attempt_id"] == a["id"]]
    return {"ticket": found[0], "attempts": attempts, "commits": ask(queries.COMMITS, tid), "repeats": ask(queries.REPEATS, tid), "tokens": ask(queries.TOKENS, tid)}


app.mount("/", StaticFiles(directory=importer.HERE / "web", html=True))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8321, log_level="warning")
