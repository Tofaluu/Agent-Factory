"""The dashboard's web server. Only this PC can reach it. A page can change only what the reader wrote: reasons, noted
changes, hidden alerts and when they last looked."""

import datetime as dt
import json
import logging
import re
import subprocess
import threading
import time
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Literal

import psycopg
from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import commands, compare, conclusions, config, github, importer, live, notify, postgres, schema, visits

EVERY = 60  # seconds between imports
SQL = {p.stem: p.read_text(encoding="utf-8") for p in (config.PACKAGE / "sql").glob("*.sql")}
LABELS, CHANGES = (
    config.DATA / "your-labels.json",
    config.DATA / "your-changes.json",
)  # everything else can be imported again, these cannot
log = logging.getLogger("factory")


class Server:
    pool = None
    problem = ""
    stop = threading.Event()
    quit = None
    last = None

    def keep_importing(self):
        while not self.stop.is_set():
            try:
                importer.run(self.url)
                self.problem = ""
                wait = EVERY
                self.look()
            except Exception as e:  # the pages keep the last good import, and say that it is old
                self.problem = str(e) if type(e) is RuntimeError else type(e).__name__
                wait = 10
                log.exception("import failed")
                if (
                    isinstance(e, psycopg.OperationalError) and not self.stop.is_set()
                ):  # the database is gone: bring it back
                    try:
                        postgres.start()
                    except Exception:
                        log.exception("the database did not start")
            self.stop.wait(wait)

    def look(self):
        seen = notify.picture(ask("attention", today=dt.date.today()), ask("turns"))
        happened = notify.news(self.last, seen)
        self.last = seen
        if notify.wanted():
            notify.tell(happened)


server = Server()
visiting = threading.Lock()


@asynccontextmanager
async def life(app):
    server.url = config.database()
    server.stop.clear()
    server.pool = ConnectionPool(
        server.url,
        min_size=1,
        max_size=6,
        kwargs={"row_factory": dict_row, "autocommit": True},
        open=True,
        check=ConnectionPool.check_connection,
    )
    with server.pool.connection() as db, db.transaction():
        schema.apply(db)
        if (
            LABELS.exists() and not db.execute("SELECT 1 FROM cause_labels LIMIT 1").fetchone()
        ):  # a new database: bring the reader's labels back
            with db.cursor() as c:
                c.executemany(
                    "INSERT INTO cause_labels (finding_id, cause) VALUES (%s, %s)",
                    list(json.loads(LABELS.read_text(encoding="utf-8")).items()),
                )
        if CHANGES.exists() and not db.execute("SELECT 1 FROM changes LIMIT 1").fetchone():
            with db.cursor() as c:
                c.executemany(
                    "INSERT INTO changes (day, text) VALUES (%(day)s, %(text)s)",
                    json.loads(CHANGES.read_text(encoding="utf-8")),
                )
    worker = threading.Thread(target=server.keep_importing, daemon=True)
    worker.start()
    if github.wanted():
        threading.Thread(target=github.keep_looking, args=(server.stop,), daemon=True).start()
    yield
    server.stop.set()
    worker.join(20)
    server.pool.close()


app = FastAPI(title="Agent factory dashboard", version=version("agent-factory-dashboard"), lifespan=life)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.middleware("http")
async def headers(request, call_next):
    if (
        request.method not in ("GET", "HEAD") and request.headers.get("x-dashboard") != "1"
    ):  # another website cannot send this header
        from starlette.responses import JSONResponse

        return JSONResponse({"detail": "only from the dashboard's own pages"}, 403)
    answer = await call_next(request)
    if not request.url.path.startswith(("/docs", "/openapi")):
        answer.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
        )
    answer.headers["X-Content-Type-Options"] = "nosniff"
    if not request.url.path.startswith("/assets/"):
        answer.headers["Cache-Control"] = "no-cache"
    return answer


def ask(name, **values):
    with server.pool.connection() as db:
        return (
            db.execute(SQL[name], values or None).fetchall()
            if values
            else db.execute(SQL[name].replace("%%", "%")).fetchall()
        )


@app.get("/api/health")
def health():
    return {"app": "agent-factory", "name": config.ME}


@app.post("/api/stop")
def stop():
    if server.quit:
        server.quit()
    return {"ok": bool(server.quit)}


@app.get("/api/now")
def now():
    """Every ticket and where it stands, the coordinator's newest note, and how fresh all this is."""
    with server.pool.connection() as db:
        notes = {n["name"]: n for n in db.execute("SELECT * FROM notes")}
        last = db.execute("SELECT max(started_at) AS at FROM imports").fetchone()["at"]
        hidden = db.execute("SELECT count(*) AS n FROM hidden_alerts").fetchone()["n"]
        empty = last and not db.execute("SELECT 1 FROM sessions LIMIT 1").fetchone()
    tickets = ask("tickets", id=None)
    return {
        "tickets": tickets,
        "away": visits.news(visits.kept(), visits.picture(tickets, new_tokens(), last.timestamp()))
        if last
        else None,
        "agents": ask("agents"),
        "turns": ask("turns"),
        "untracked": ask("untracked"),
        "limits": ask("limits"),
        "notify": notify.wanted() if notify.possible() else None,
        "attention": ask("attention", today=dt.date.today()),
        "note": {k: n["text"] for k, n in notes.items()},
        "note_at": notes.get("Status", {}).get("at"),
        "hidden": hidden,
        "searched": [str(config.CODEX_LOGS), str(config.CLAUDE_LOGS), str(config.AGY_LOGS)]
        if empty
        else None,
        "project": config.REPO.name if config.REPO else None,
        "demo": config.DEMO,
        "imported_at": last,
        "problem": server.problem or github.watch.problem,
        "unread": ask("unread")[0]["lines"],
        "reading_github": github.watch.first,
    }


def new_tokens():
    with server.pool.connection() as db:
        return db.execute("SELECT coalesce(sum(new_input), 0)::bigint AS n FROM session_days").fetchone()["n"]


class Visit(BaseModel):
    seen: bool = False


@app.put("/api/visit")
def visit(what: Visit):
    """The reader is here. seen: and has read what happened while they were away."""
    with server.pool.connection() as db:
        last = db.execute("SELECT max(started_at) AS at FROM imports").fetchone()["at"]
    if last:  # before the first import there is nothing to have seen
        with visiting:
            keep(
                visits.FILE,
                visits.visit(
                    visits.kept(),
                    visits.picture(ask("tickets", id=None), new_tokens(), last.timestamp()),
                    what.seen,
                ),
            )
    return {"ok": bool(last)}


@app.get("/api/live")
def on_the_floor(hours: float = Query(2, gt=0, le=24), end: int | None = Query(None, ge=0)):
    """Every agent and what it did in these hours. Without an end they last until now, and what is going on is in it too."""
    with server.pool.connection() as db:
        if not db.execute("SELECT 1 FROM imports LIMIT 1").fetchone():
            return {"start": 0, "end": 0, "now": True, "lanes": []}
        live.floor.refresh(db)
        now = int(time.time())
        until = min(end or now, now)
        start = until - int(hours * 3600)
        return {
            "start": start,
            "end": until,
            "now": until == now,
            "lanes": live.floor.lanes(db, start, until, now),
        }


@app.get("/api/tickets/{tid}")
def story(tid: str):
    found = ask("tickets", id=tid) if re.fullmatch(r"[A-Z]+-\d+", tid) else None
    if not found:
        raise HTTPException(404, "There is no such ticket")
    parts = {
        part: ask("story_" + part, id=tid) for part in ("attempts", "commits", "repeats", "tokens", "time")
    }
    return {"ticket": found[0], **parts, "cost": compare.cost(ask("compare_tickets"), tid, parts["tokens"])}


@app.get("/api/patterns")
def patterns(days: int = Query(30, ge=1, le=3650)):
    return {
        part: ask("patterns_" + part, days=days, today=dt.date.today())
        for part in ("weeks", "rounds", "causes", "repeats", "builders", "checks", "gaps")
    }


@app.get("/api/costs")
def costs(days: int = Query(30, ge=1, le=3650)):
    return {
        part: ask("costs_" + part, days=days, today=dt.date.today())
        for part in ("days", "work", "tickets", "folders", "sessions", "models")
    }


@app.get("/api/time")
def times(days: int = Query(7, ge=1, le=3650)):
    span = {"days": days, "today": dt.date.today()}
    rows = ask("commands", **span)
    runs = [r for r in commands.by_script(rows) if r["seconds"] >= 60][:10]
    why = commands.purposes(rows, ask("command_runs", **span), [r["name"] for r in runs])
    unnamed = ask("time_unnamed", **span)[0]["seconds"]
    return {"unnamed": unnamed, "runs": [r | {"purpose": why[r["name"]]} for r in runs]} | {
        part: ask("time_" + part, **span) for part in ("days", "tickets", "projects")
    }


@app.get("/api/command")
def command(name: str = Query(max_length=200), days: int = Query(7, ge=1, le=3650)):
    """What is behind the time of one script."""
    span = {"days": days, "today": dt.date.today()}
    found = commands.of_script(ask("commands", **span), ask("command_runs", **span), name)
    if not found:
        raise HTTPException(404, "That did not run in this time")
    return found


@app.get("/api/session")
def session(id: str = Query(max_length=200)):
    """One conversation or helper: what it was for, and what its time and tokens went to."""
    if not (found := ask("session", id=id)):
        raise HTTPException(404, "There is no such conversation")
    parts = ("time", "files", "runs", "tickets", "helpers")
    return found[0] | {part: ask("session_" + part, id=id) for part in parts}


@app.get("/api/names")
def names():
    """Everything that can be searched for. Tickets are in /api/now already."""
    span = {"days": 3650, "today": dt.date.today()}
    found = {part: ask("find_" + part) for part in ("sessions", "files", "problems")}
    return found | {"commands": commands.by_script(ask("commands", **span))}


@app.get("/api/conclusions")
def concluded(days: int = Query(7, ge=1, le=3650)):
    span = {"days": days, "today": dt.date.today()}
    found = conclusions.draw(commands.by_script(ask("commands", **span)), ask("conclusions_tickets", **span))
    for one in found:
        if one["kind"] == "slow":  # which ticket needed it most
            behind = command(one["name"], days)
            one["ticket"] = next((t for t in behind["tickets"] if t["ticket"]), None)
            one["purpose"] = next((p for p in behind["purposes"] if p["name"]), None)
        elif one["kind"] == "failing":
            behind = command(one["name"], days)
            one["error"] = next(iter(behind["errors"]), None)
            one["by"] = max(behind["agents"], key=lambda a: a["failed"], default=None)
    return found


@app.get("/api/reasons")
def reasons():
    return ask("reasons")


@app.get("/api/compare")
def compared(before_from: dt.date, before_to: dt.date, after_from: dt.date, after_to: dt.date):
    if before_from > before_to or after_from > after_to:
        raise HTTPException(422, "A period ends before it starts")
    spans = {
        "before_from": before_from,
        "before_to": before_to,
        "after_from": after_from,
        "after_to": after_to,
    }
    measures, finished = compare.measures(
        ask("compare_tickets"), (before_from, before_to), (after_from, after_to)
    )
    tokens = ask("compare_tokens", **spans)[0]
    return {
        "measures": measures,
        "finished": finished,
        "tokens": [tokens["before"], tokens["after"]],
        "first_day": tokens["first_day"],
        "causes": ask("compare_causes", **spans),
    }


def keep(path, what):
    """A copy outside the database, written whole or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(what, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    part.replace(path)


class Change(BaseModel):
    day: dt.date
    text: str = Field(min_length=1, max_length=200, pattern=r"\S")


@app.get("/api/changes")
def changes():
    with server.pool.connection() as db:
        return db.execute("SELECT id, day, text FROM changes ORDER BY day DESC, id DESC").fetchall()


@app.post("/api/changes")
def add_change(new: Change):
    with server.pool.connection() as db:
        made = db.execute(
            "INSERT INTO changes (day, text) VALUES (%s, %s) RETURNING id", (new.day, new.text.strip())
        ).fetchone()
    keep(CHANGES, [{"day": c["day"], "text": c["text"]} for c in reversed(changes())])
    return made


@app.delete("/api/changes/{number}")
def drop_change(number: int):
    with server.pool.connection() as db:
        gone = db.execute("DELETE FROM changes WHERE id = %s", (number,)).rowcount
    if not gone:
        raise HTTPException(404, "There is no such change")
    keep(CHANGES, [{"day": c["day"], "text": c["text"]} for c in reversed(changes())])
    return {"ok": True}


class Hide(BaseModel):
    key: str = Field(max_length=300)
    level: int


@app.put("/api/hidden")
def hide(what: Hide):
    """Hides an alert until it gets worse."""
    with server.pool.connection() as db:
        db.execute(
            "INSERT INTO hidden_alerts VALUES (%s, %s) ON CONFLICT (key) DO UPDATE SET level = excluded.level",
            (what.key, what.level),
        )
    return {"ok": True}


@app.delete("/api/hidden")
def show_all():
    with server.pool.connection() as db:
        return {"shown": db.execute("DELETE FROM hidden_alerts").rowcount}


class Notify(BaseModel):
    on: bool


@app.put("/api/notify")
def notifications(what: Notify):
    """Turning them on shows one, so that the reader sees whether Windows lets them through."""
    if not notify.possible():
        raise HTTPException(409, "Notifications need Windows and your own records")
    if what.on:
        try:
            notify.show(
                "Notifications are on", "You hear when an agent finishes its turn or something needs you."
            )
        except (OSError, subprocess.SubprocessError) as error:
            log.exception("no notification")
            raise HTTPException(502, "Windows did not show a notification") from error
        notify.FLAG.write_text("")
    else:
        notify.FLAG.unlink(missing_ok=True)
    return {"on": what.on}


class Label(BaseModel):
    finding_id: str
    cause: (
        Literal[
            "unclear_ticket",
            "bug",
            "missing_test",
            "regression",
            "environment",
            "scope",
            "paperwork",
            "missing_proof",
        ]
        | None
    )


@app.put("/api/labels")
def label(new: Label):
    """The reader's own reason for a finding; none takes it back."""
    with server.pool.connection() as db, db.transaction():
        if not db.execute("SELECT 1 FROM findings WHERE id = %s", (new.finding_id,)).fetchone():
            raise HTTPException(404, "There is no such finding")
        if new.cause:
            db.execute(
                "INSERT INTO cause_labels (finding_id, cause) VALUES (%s, %s) ON CONFLICT (finding_id) DO UPDATE SET cause = excluded.cause, set_at = now()",
                (new.finding_id, new.cause),
            )
        else:
            db.execute("DELETE FROM cause_labels WHERE finding_id = %s", (new.finding_id,))
        mine = db.execute("SELECT finding_id, cause FROM cause_labels ORDER BY finding_id").fetchall()
    keep(LABELS, {r["finding_id"]: r["cause"] for r in mine})
    return {"ok": True}


if (config.PACKAGE / "page").exists():
    app.mount("/", StaticFiles(directory=config.PACKAGE / "page", html=True))
