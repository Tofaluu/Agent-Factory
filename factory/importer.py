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

from . import config, pulls, schema, sessions, words
from .rows import Rows

UTC = dt.UTC
ONLY_COMMITS = "commits"  # the source of a ticket that has no file
TABLES = (
    "tickets",
    "attempts",
    "findings",
    "check_results",
    "commits",
    "sessions",
    "session_days",
    "model_days",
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
    for p in sorted((config.REPO / config.PLACES["tickets"]).glob("*.md")):
        if m := re.match(r"([A-Z]+-\d+)-", p.name):
            found.setdefault(m[1], p)
    return found


def ticket(rows, tid, on_main):
    inside = next(iter((config.TREES / tid / config.PLACES["tickets"]).glob(tid + "-*.md")), None)
    text = read(on_main)
    main_says = words.status(words.field(text, "Status"))
    path = on_main
    if inside and not main_says.startswith(("done", "blocked")):
        path, text = inside, read(inside)  # work under way is newer in its worktree
    title = (text.splitlines() or [tid])[0].lstrip("# ").removeprefix(tid).strip(" :")
    rows.put(
        "tickets",
        tid,
        id=tid,
        title=title or tid,
        status=words.status(words.field(text, "Status")) or "unknown",
        main_status=main_says or None,
        about=words.about(text),
        waits=words.waits(words.field(text, "Status")),
        assigned=words.field(text, "Assigned") or None,
        mine=True,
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
    """The job folders of a ticket: agents started by hand, and loops of build, check and review."""
    in_loops = [
        words.same_review(read(file)) for job in folders for file in job.glob("round-*-reviewer-result.txt")
    ]
    own = [job for job in folders if (job / "prompt.txt").exists() or (job / "result.txt").exists()]
    for job in folders:
        if job not in own:
            loop(rows, tid, job)
    for job in own:
        by_hand(rows, tid, job, in_loops)


def by_hand(rows, tid, job, in_loops):
    """Without a result it is still running, or it stopped."""
    actor, text = JOB.match(job.name)[2], said_in(job / "result.txt")
    if words.same_review(text) and words.same_review(text) in in_loops:
        return  # the same review, also filed under its loop
    said, end, source = (
        words.verdict(text),
        changed(job / "result.txt"),
        "result.txt" if text else "prompt.txt",
    )
    if not end and stopped(job / "output.txt"):
        end, source = changed(job / "output.txt"), "output.txt"
    review = words.work_of(actor) == "review" or said in ("approved", "changes needed")
    if source == "output.txt" and (same := round_of(rows, tid, end)):
        same["started_at"] = changed(job / "prompt.txt")
        return  # the loop started it, and copied its answer
    attempt(
        rows,
        job.name,
        tid,
        "review" if review else "build",
        text,
        "handed over" if text and not review else said,
        changed(job / "prompt.txt"),
        end,
        actor,
        source=job / source,
    )


def round_of(rows, tid, end):
    """The review in a loop whose answer was written at the same moment as this run ended."""
    return next(
        (
            a
            for key, a in rows.get("attempts").items()
            if a["ticket_id"] == tid
            and key.endswith("/review")
            and a["ended_at"]
            and not a["started_at"]
            and abs((a["ended_at"] - end).total_seconds()) < 2
        ),
        None,
    )


def stopped(output):
    """Without a result file: did the agent say its last word? Some tools write their answer only there."""
    return output.exists() and (
        words.verdict(said_in(output)) in ("approved", "changes needed")
        or time.time() - output.stat().st_mtime > 600
    )


def loop(rows, tid, job):
    try:
        who = json.loads(read(job / "loop.json") or "{}")
    except ValueError:
        who = {}  # being written right now
    who.setdefault("worker", JOB.match(job.name)[2])
    numbers = {int(m[1]) for file in job.iterdir() if (m := re.match(r"round-(\d+)-", file.name))}
    for number in sorted(numbers):
        loop_round(rows, tid, job, number, who)


def loop_round(rows, tid, job, number, who):
    """One round: what was built, what the checks said, what the review said."""
    key = "%s/%d" % (job.name, number)

    def file(part):
        return job / ("round-%d-%s.txt" % (number, part))

    if file("worker-prompt").exists():
        text = read(file("worker-result"))
        blocked = re.search(r"\bis blocked\b|\*\*Status\*\* *blocked", text[:600], re.I)
        said = "blocked" if blocked else "handed over" if text else None
        times = changed(file("worker-prompt")), changed(file("worker-output"))
        source = file("worker-prompt")
        attempt(rows, key + "/build", tid, "build", text, said, *times, who["worker"], number, source)
    if file("check").exists():
        text = read(file("check"))
        said = "passed" if "check: green" in text else "failed"
        times = changed(file("worker-result")), changed(file("check"))
        attempt(rows, key + "/check", tid, "check", text, said, *times, "check.py", number, file("check"))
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
    if file("reviewer-result").exists() or file("reviewer-prompt").exists():
        text = said_in(file("reviewer-result"))
        said = words.verdict(text)
        times = changed(file("reviewer-prompt")), changed(file("reviewer-result"))
        source = file("reviewer-result") if text else file("reviewer-prompt")
        attempt(rows, key + "/review", tid, "review", text, said, *times, who.get("reviewer"), number, source)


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
    for folder in (config.REPO / config.PLACES["reviews"] / tid).glob("*"):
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
        elif same := output_of(rows, tid, said, day, maker):
            attempt(
                rows, key, tid, "review", body, said, same["started_at"], same["ended_at"], who, source=source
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


def output_of(rows, tid, said, day, maker):
    """The run that a review in the ticket's text came from, when it left no result file: then its times are known."""
    runs = rows.get("attempts")
    for key, a in sorted(
        runs.items(), key=lambda run: run[1]["started_at"].timestamp() if run[1]["started_at"] else 0
    ):
        if (
            a["ticket_id"] == tid
            and a["role"] == "review"
            and a["source"].endswith("output.txt")
            and maker
            and words.maker(a["actor"]) == maker
            and abs((a["day"] - day).days) < 2
            and words.verdict(said_in(Path(a["source"]))) in (said, "no clear verdict")
        ):
            return runs.pop(key)
    return None


def written_key(tid, who, day, body):
    return f"{tid}/written/{hashlib.sha256((who + str(day) + words.plain(body)[:200]).encode()).hexdigest()[:10]}"  # stays the same when other reviews are added


def told_by_git(*asked):
    try:
        return subprocess.run(
            ["git", "--no-optional-locks", "-C", str(config.REPO), "log", *asked],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        logging.getLogger("factory").warning("git told nothing about %s", config.REPO)
        return ""


def git(rows, tickets):
    """Commits whose subject starts with a ticket's id. Returns every ticket's commit times, and the tickets of the
    commits that belong to no ticket's file: some work is never written down anywhere else."""
    if not tickets or not (config.REPO / ".git").exists():
        return {}, {}
    worked, others = {}, {}
    for line in told_by_git("--all", "--format=%h%x09%ct%x09%s").splitlines():
        sha, at, subject = line.split("\t", 2)
        if not (m := re.match(r"\[([A-Z]+-\d+)\] ?(.*)", subject)):
            continue
        worked.setdefault(m[1], []).append(int(at))
        if m[1] not in tickets:
            others[sha[:7]] = m[1]
        rows.put(
            "commits",
            (m[1], sha),
            sha=sha,
            ticket_id=m[1],
            at=dt.datetime.fromtimestamp(int(at), UTC),
            subject=m[2],
            is_merge=m[2] == "Merge",
        )
    if others:
        only_commits(rows, set(others.values()))
    return worked, others


def only_commits(rows, ids):
    """Tickets without a file. The orchestrator's notes may have a name for them; otherwise the first commit has."""
    names = words.headings(read(config.REPO / config.PLACES["notes"]))
    here = {m[1] for m in re.finditer(r"(?m)^\[([A-Z]+-\d+)\]", told_by_git("--format=%s"))}
    first = {}
    for c in sorted(rows.get("commits").values(), key=lambda c: c["at"]):
        if c["ticket_id"] in ids and not c["is_merge"]:
            first.setdefault(c["ticket_id"], c["subject"])
    for tid in ids:
        name, said = names.get(tid.replace("-", "")), first.get(tid) or tid
        rows.put(
            "tickets",
            tid,
            id=tid,
            title=name or said,
            status="done" if tid in here else "in progress",
            main_status=None,
            about=said if name else None,
            waits=None,
            assigned=None,
            mine=True,
            reviewer=None,
            source=ONLY_COMMITS,
            file_changed=None,
        )


def orchestrator_note(rows):
    path = config.REPO / config.PLACES["notes"]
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
    names = words.headings(read(config.REPO / config.PLACES["notes"]))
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
    for job in sorted((config.REPO / config.PLACES["jobs"]).glob("*")) if tickets else ():
        if (m := JOB.match(job.name)) and job.is_dir():
            folders.setdefault(m[1], []).append(job)
    texts = {tid: ticket(rows, tid, path) for tid, path in tickets.items()}
    worked, others = git(rows, tickets)
    for tid, text in texts.items():
        jobs(rows, tid, folders.get(tid, []))
        recorded_verdicts(rows, tid)
        written_reviews(rows, tid, text)
    if config.REPO:
        orchestrator_note(rows)
    from_github, branches = pulls.fill(rows, attempt, worked)
    suggestions(rows, yours)
    moved = sessions.collect(
        rows, positions, {*tickets, *from_github, *others.values()}, worked, branches, others
    )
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
