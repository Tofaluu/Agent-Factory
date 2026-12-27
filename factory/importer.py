"""Reads the records that the agents leave behind into PostgreSQL. It never writes to the project. Running it again changes nothing.
Tickets, job folders, git and STATE.md are optional: without them only the session logs are read.

    python -m factory.importer"""

import datetime as dt
import hashlib
import json
import logging
import re
import subprocess
import time
from pathlib import Path

import psycopg

from . import config, schema, sessions, words
from .rows import Rows

UTC = dt.UTC
TABLES = (
    "tickets",
    "attempts",
    "findings",
    "check_results",
    "commits",
    "sessions",
    "session_days",
    "activity",
    "runs",
    "limits",
    "notes",
    "folder_names",
)
JOB = re.compile(r"([A-Z]+-\d+)-(.+?)(?:-\d{8}\w*)?$")  # C-042-agy-20261213T015337Z, and some named by hand


def changed(p):
    return dt.datetime.fromtimestamp(p.stat().st_mtime, UTC).replace(microsecond=0) if p.exists() else None


def said_in(p):
    return words.answer(read(p))


def read(p):
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def every_ticket():
    found = {}
    if not config.REPO:
        return found
    if not config.REPO.exists():
        raise RuntimeError(f"There is no folder {config.REPO}")
    for p in sorted((config.REPO / "docs/tickets").glob("*.md")):
        if m := re.match(r"([A-Z]+-\d+)-", p.name):
            found.setdefault(m[1], p)
    return found


def ticket(rows, tid, on_main):
    inside = next(iter((config.TREES / tid / "docs/tickets").glob(tid + "-*.md")), None)
    text = read(on_main)
    main_says = words.field(text, "Status")
    path = on_main
    if inside and not main_says.startswith(("done", "blocked")):
        path, text = inside, read(inside)  # work under way is newer in its worktree
    title = (text.splitlines() or [tid])[0].lstrip("# ").removeprefix(tid).strip(" :")
    rows.put(
        "tickets",
        tid,
        id=tid,
        title=title or tid,
        status=words.field(text, "Status") or "unknown",
        main_status=main_says or None,
        assigned=words.field(text, "Assigned") or None,
        reviewer=words.field(text, "Reviewer") or None,
        source=str(path),
        file_changed=changed(path) if path == inside else None,
    )
    return text


def attempt(
    rows, key, tid, role, text, said, start, end, actor=None, round=None, source=None, day_only=False
):
    rows.put(
        "attempts",
        key,
        id=key,
        ticket_id=tid,
        role=role,
        actor=actor,
        round=round,
        started_at=start,
        ended_at=end,
        day=(end or start).astimezone().date() if end or start else None,
        day_only=day_only,
        outcome=said,
        source=str(source),
    )
    if role == "review" and said == "changes needed":
        for i, (name, summary) in enumerate(words.findings(text)):
            rows.put(
                "findings",
                (key, i),
                id="%s#%d" % (key, i),
                attempt_id=key,
                position=i,
                name=name,
                summary=summary,
                suggested_cause=None,
                suggested_topic=None,
                suggested_from=None,
            )


def jobs(rows, tid, folders):
    in_loops = [
        words.same_review(read(f)) for job in folders for f in job.glob("round-*-reviewer-result.txt")
    ]
    for job in folders:
        actor = JOB.match(job.name)[2]
        if (job / "prompt.txt").exists() or (
            job / "result.txt"
        ).exists():  # started by hand; no result yet: still running, or stopped
            text = said_in(job / "result.txt")
            said = words.verdict(text)
            if words.same_review(text) and words.same_review(text) in in_loops:
                continue  # the same review, also filed under its loop
            role = (
                "review"
                if words.work_of(actor) == "review" or said in ("approved", "changes needed")
                else "build"
            )
            attempt(
                rows,
                job.name,
                tid,
                role,
                text,
                "handed over" if text and role == "build" else said,
                changed(job / "prompt.txt"),
                changed(job / "result.txt"),
                actor,
                source=job / ("result.txt" if text else "prompt.txt"),
            )
            continue
        try:
            loop = json.loads(read(job / "loop.json") or "{}")
        except ValueError:
            loop = {}  # being written right now
        for n in sorted({int(m[1]) for f in job.iterdir() if (m := re.match(r"round-(\d+)-", f.name))}):

            def f(part):
                return job / ("round-%d-%s.txt" % (n, part))

            key = "%s/%d" % (job.name, n)
            if f("worker-prompt").exists():
                text = read(f("worker-result"))
                blocked = re.search(r"\bis blocked\b|\*\*Status\*\* *blocked", text[:600], re.I)
                attempt(
                    rows,
                    key + "/build",
                    tid,
                    "build",
                    text,
                    "blocked" if blocked else "handed over" if text else None,
                    changed(f("worker-prompt")),
                    changed(f("worker-output")),
                    loop.get("worker", actor),
                    n,
                    f("worker-prompt"),
                )
            if f("check").exists():
                text = read(f("check"))
                attempt(
                    rows,
                    key + "/check",
                    tid,
                    "check",
                    text,
                    "passed" if "check: green" in text else "failed",
                    changed(f("worker-result")),
                    changed(f("check")),
                    "check.py",
                    n,
                    f("check"),
                )
                for suite, passed, seconds, reason in words.suites(text):
                    rows.put(
                        "check_results",
                        (key, suite),
                        attempt_id=key + "/check",
                        suite=suite,
                        passed=passed,
                        seconds=seconds,
                        reason=reason,
                    )
            if f("reviewer-result").exists() or f("reviewer-prompt").exists():
                text = said_in(f("reviewer-result"))
                attempt(
                    rows,
                    key + "/review",
                    tid,
                    "review",
                    text,
                    words.verdict(text),
                    changed(f("reviewer-prompt")),
                    changed(f("reviewer-result")),
                    loop.get("reviewer"),
                    n,
                    f("reviewer-result") if text else f("reviewer-prompt"),
                )


def recorded_verdicts(rows, tid):
    """The project's own record of verdicts, which has the exact time but not the words. One that a result file already tells is left out, and so is
    an approval right after an approval: that repeats it for a moved base."""
    known = [
        a
        for a in rows.get("attempts").values()
        if a["ticket_id"] == tid
        and a["role"] == "review"
        and a["outcome"] in ("approved", "changes needed")
        and a["ended_at"]
    ]
    found = []
    for folder in (config.REPO / "Saved/agent_reviews" / tid).glob("*"):
        try:
            record = json.loads(read(folder / "verdict.json") or "{}")
        except ValueError:
            continue  # being written right now
        if record.get("verdict") in ("approve", "changes needed"):
            found.append((changed(folder / "verdict.json"), changed(folder / "request.json"), folder, record))
    for end, start, folder, record in sorted(found, key=lambda f: f[0]):
        said = "approved" if record["verdict"] == "approve" else "changes needed"
        same = min(
            (
                a
                for a in known
                if a["outcome"] == said and abs((a["ended_at"] - end).total_seconds()) < 4 * 3600
            ),
            key=lambda a: abs(a["ended_at"] - end),
            default=None,
        )
        if same:
            known.remove(same)
            continue
        before = max(
            (
                a
                for a in rows.get("attempts").values()
                if a["ticket_id"] == tid
                and a["role"] == "review"
                and a["outcome"] in ("approved", "changes needed")
                and a["ended_at"]
                and a["ended_at"] < end
            ),
            key=lambda a: a["ended_at"],
            default=None,
        )
        if said == "approved" and before and before["outcome"] == "approved":
            continue
        attempt(
            rows,
            f"verdict/{tid}/{folder.name}",
            tid,
            "review",
            "",
            said,
            start,
            end,
            record.get("reviewer"),
            source=folder / "verdict.json",
        )


def written_reviews(rows, tid, text):
    """Reviews in the ticket's own text that no result file holds: work done from an app leaves no files. If the verdict was recorded, its time is known.
    Otherwise only the date is, so each is placed at the end of that day, before the merge if there was one."""
    recorded = {key: a for key, a in rows.get("attempts").items() if key.startswith(f"verdict/{tid}/")}
    on_file = [
        a | {"by": None if "/" in key else words.maker(a["actor"])}
        for key, a in rows.get("attempts").items()
        if a["ticket_id"] == tid and a["role"] == "review" and a["outcome"] and key not in recorded
    ]
    source = rows.get("tickets")[tid]["source"]
    missing, used = [], {}
    for who, day, body in words.written_reviews(text):
        try:
            said, day = words.verdict(body), dt.date.fromisoformat(day)
        except ValueError:
            continue  # no such day
        key = written_key(tid, who, day, body)
        used[key] = used.get(key, 0) + 1
        key += "-%d" % used[key] if used[key] > 1 else ""  # two rounds can end with the same words
        if same := min(
            (k for k, a in recorded.items() if a["outcome"] == said and abs((a["day"] - day).days) < 2),
            key=lambda k: (abs((recorded[k]["day"] - day).days), recorded[k]["ended_at"]),
            default=None,
        ):
            a = recorded.pop(same)
            del rows.get("attempts")[same]
            attempt(
                rows,
                key,
                tid,
                "review",
                body,
                said,
                a["started_at"],
                a["ended_at"],
                a["actor"] or who,
                source=source,
            )
            for m in missing:
                m[4].append(a["ended_at"])  # it stands below them in the ticket, so it came after them
            continue
        maker = words.maker(who)
        fits = [
            f
            for f in on_file
            if f["outcome"] == said
            and abs((f["day"] - day).days) < 2
            and (None in (f["by"], maker) or f["by"] == maker)
        ]
        same = min(
            fits, key=lambda f: f["by"] != maker, default=None
        )  # agents write the date of another time zone now and then
        if same:
            on_file.remove(same)
            if maker and maker != words.maker(same["actor"]):
                rows.get("attempts")[same["id"]]["actor"] = (
                    who  # a loop keeps only the name of its last reviewer; the ticket says who it was
                )
        elif said:
            missing.append((who, day, body, said, [], key))
    merges = [
        c["at"].astimezone() for c in rows.get("commits").values() if c["ticket_id"] == tid and c["is_merge"]
    ]
    for i, (who, day, body, said, later, key) in enumerate(missing):
        at = min(
            [dt.datetime.combine(day, dt.time(23)).astimezone(), changed(Path(source))]
            + [m for m in merges + later if m.astimezone().date() == day]
        ) - dt.timedelta(seconds=len(missing) - i)
        attempt(rows, key, tid, "review", body, said, at, at, who, source=source, day_only=True)


def written_key(tid, who, day, body):
    return f"{tid}/written/{hashlib.sha256((who + str(day) + words.plain(body)[:200]).encode()).hexdigest()[:10]}"  # stays the same when other reviews are added


def git(rows, tickets):
    """Commits whose subject starts with a ticket's id. Returns every ticket's commit times."""
    if not tickets or not (config.REPO / ".git").exists():
        return {}
    try:
        out = subprocess.run(
            [
                "git",
                "--no-optional-locks",
                "-C",
                str(config.REPO),
                "log",
                "--all",
                "--format=%h%x09%ct%x09%s",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        logging.getLogger("factory").warning("git told nothing about %s", config.REPO)
        return {}
    worked = {}
    for line in out.splitlines():
        sha, at, subject = line.split("\t", 2)
        if not (m := re.match(r"\[([A-Z]+-\d+)\] ?(.*)", subject)):
            continue
        worked.setdefault(m[1], []).append(int(at))
        if m[1] in tickets:
            rows.put(
                "commits",
                (m[1], sha),
                sha=sha,
                ticket_id=m[1],
                at=dt.datetime.fromtimestamp(int(at), UTC),
                subject=m[2],
                is_merge=m[2] == "Merge",
            )
    return worked


def orchestrator_note(rows):
    path = config.REPO / "STATE.md"
    text = read(path)
    newest = next(
        (
            part
            for part in text.split("\n### ")
            if re.search(r"\*\*(?:Status|Remaining|Blockers):?\*\*", part)
        ),
        "",
    )  # with or without a heading above it
    for name, m in [("Wave", re.search(r"(?m)^Wave: (.+)", text))] + [
        (n, re.search(rf"\*\*{n}:?\*\* *(.+)", newest)) for n in ("Status", "Remaining", "Blockers")
    ]:
        if m:
            rows.put("notes", name, name=name, text=words.plain(m[1]), at=changed(path))


def folder_names(rows, tickets):
    names = words.headings(read(config.REPO / "STATE.md"))
    for folder in {s["folder"] for s in rows.get("sessions").values()} | {
        d["place"] for d in rows.get("session_days").values()
    } - set(tickets):
        if folder and (name := words.called(folder, names)):
            rows.put("folder_names", folder, folder=folder, name=name)


def suggestions(rows, yours):
    """Reasons that Claude read out of the findings once, and the bullets that turned out to be notes on what was fine. A finding without one
    takes the reason of the others with its name, if they all agree."""
    file = json.loads(read(config.DATA / "suggested_causes.json") or "{}")
    data, notes = file.get("findings", {}), set(file.get("not_findings", []))
    for key, f in list(rows.get("findings").items()):
        if f["id"] in notes:
            del rows.get("findings")[key]
            continue
        if f["id"] in data:
            f["suggested_cause"], f["suggested_topic"] = data[f["id"]]
            f["suggested_from"] = "claude"
    named = {}
    for f in rows.get("findings").values():
        if f["name"] and (cause := yours.get(f["id"]) or f["suggested_cause"]):
            named.setdefault(f["name"], set()).add(cause)
    for f in rows.get("findings").values():
        if not f["suggested_cause"] and len(named.get(f["name"], ())) == 1:
            f["suggested_cause"], f["suggested_from"] = next(iter(named[f["name"]])), "same name"


def collect(positions, yours):
    rows, tickets = Rows(), every_ticket()
    folders = {}
    for job in sorted((config.REPO / "Saved/agent_jobs").glob("*")) if tickets else ():
        if (m := JOB.match(job.name)) and job.is_dir():
            folders.setdefault(m[1], []).append(job)
    texts = {tid: ticket(rows, tid, path) for tid, path in tickets.items()}
    worked = git(rows, tickets)
    for tid, text in texts.items():
        jobs(rows, tid, folders.get(tid, []))
        recorded_verdicts(rows, tid)
        written_reviews(rows, tid, text)
    if config.REPO:
        orchestrator_note(rows)
    suggestions(rows, yours)
    moved = sessions.collect(rows, positions, tickets, worked)
    if tickets:
        folder_names(rows, tickets)
    return rows, moved


PATIENCE, missed = 5, {"times": 0}  # so often in a row tickets may be gone before that is believed


def run(url=None):
    """Everything is read first, then written in one transaction, so a page never shows half an import."""
    began = time.time()
    started = dt.datetime.now(UTC)
    with psycopg.connect(url or config.database()) as db:
        db.execute("SELECT pg_advisory_xact_lock(8321)")  # one import at a time
        schema.apply(db)
        for again in (True, True, False):
            try:
                rows, moved = collect(
                    {p: (n, s) for p, n, s in db.execute("SELECT path, position, state FROM log_positions")},
                    dict(db.execute("SELECT finding_id, cause FROM cause_labels").fetchall()),
                )
                break
            except OSError:  # an agent moved or locked a file just then
                if not again:
                    raise
                time.sleep(1)
        project = str(config.REPO or "")
        before = db.execute("SELECT project FROM imports ORDER BY id DESC LIMIT 1").fetchone()
        if (
            not rows.get("tickets")
            and before == (project,)
            and missed["times"] < PATIENCE
            and db.execute("SELECT 1 FROM tickets LIMIT 1").fetchone()
        ):
            missed["times"] += 1
            raise RuntimeError(
                f"The tickets in {config.REPO} are gone"
            )  # for a moment better the last good import than an empty page
        missed["times"] = 0
        count = rows.write(db, TABLES)
        with db.cursor() as c:
            c.executemany(
                "INSERT INTO log_positions VALUES (%s, %s, %s) ON CONFLICT (path) DO UPDATE SET position = excluded.position, state = excluded.state",
                [(p, n, json.dumps(s)) for p, (n, s) in moved.items()],
            )
        db.execute("DELETE FROM imports WHERE started_at < now() - interval '7 days'")
        db.execute(
            "INSERT INTO imports (started_at, seconds, changed, project) VALUES (%s, %s, %s, %s)",
            (started, time.time() - began, count, project),
        )
    return count, time.time() - began


if __name__ == "__main__":
    count, seconds = run()
    print("%d rows changed in %.1f s" % (count, seconds))
