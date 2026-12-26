"""Reads the records CampusHD2D's agents leave behind into PostgreSQL. It never writes to CampusHD2D. Running it again changes nothing.

    python -m factory.importer"""
import datetime as dt, json, re, subprocess, time
import psycopg
from . import config, schema, sessions, words
from .rows import Rows

UTC = dt.timezone.utc
TABLES = ("tickets", "attempts", "findings", "check_results", "commits", "sessions", "session_days", "notes")
JOB = re.compile(r"([A-Z]+-\d+)-(.+?)(?:-\d{8}\w*)?$")                      # C-042-agy-20261213T015337Z, and some named by hand


def changed(p): return dt.datetime.fromtimestamp(p.stat().st_mtime, UTC).replace(microsecond=0) if p.exists() else None
def said_in(p): return words.answer(read(p))
def read(p): return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def every_ticket():
    found = {}
    for p in sorted((config.REPO / "docs/tickets").glob("*.md")):
        if m := re.match(r"([A-Z]+-\d+)-", p.name): found.setdefault(m[1], p)
    return found


def ticket(rows, tid, on_main):
    inside = next(iter((config.TREES / tid / "docs/tickets").glob(tid + "-*.md")), None); text = read(on_main); main_says = words.field(text, "Status")
    path = on_main
    if inside and not main_says.startswith("done"): path, text = inside, read(inside)      # work under way is newer in its worktree
    title = (text.splitlines() or [tid])[0].lstrip("# ").removeprefix(tid).strip(" :")
    rows.put("tickets", tid, id=tid, title=title or tid, status=words.field(text, "Status") or "unknown", main_status=main_says or None, assigned=words.field(text, "Assigned") or None,
             reviewer=words.field(text, "Reviewer") or None, source=str(path), file_changed=changed(path) if path == inside else None)
    return text


def attempt(rows, key, tid, role, text, said, start, end, actor=None, round=None, source=None, day_only=False):
    rows.put("attempts", key, id=key, ticket_id=tid, role=role, actor=actor, round=round, started_at=start, ended_at=end, day_only=day_only, outcome=said, source=str(source))
    if role == "review" and said == "changes needed":
        for i, (name, summary) in enumerate(words.findings(text)):
            rows.put("findings", (key, i), id="%s#%d" % (key, i), attempt_id=key, position=i, name=name, summary=summary, suggested_cause=None, suggested_topic=None)


def jobs(rows, tid, folders):
    in_loops = [words.same_review(read(f)) for job in folders for f in job.glob("round-*-reviewer-result.txt")]
    for job in folders:
        actor = JOB.match(job.name)[2]
        if (job / "prompt.txt").exists() or (job / "result.txt").exists():                 # started by hand; no result yet: still running, or stopped
            text = said_in(job / "result.txt"); said = words.verdict(text)
            if words.same_review(text) and words.same_review(text) in in_loops: continue   # the same review, also filed under its loop
            role = "review" if words.work_of(actor) == "review" or said in ("approved", "changes needed") else "build"
            attempt(rows, job.name, tid, role, text, "handed over" if text and role == "build" else said, changed(job / "prompt.txt"), changed(job / "result.txt"), actor,
                    source=job / ("result.txt" if text else "prompt.txt"))
            continue
        try: loop = json.loads(read(job / "loop.json") or "{}")
        except ValueError: loop = {}                                                       # being written right now
        for n in sorted({int(m[1]) for f in job.iterdir() if (m := re.match(r"round-(\d+)-", f.name))}):
            f = lambda part: job / ("round-%d-%s.txt" % (n, part)); key = "%s/%d" % (job.name, n)
            if f("worker-prompt").exists():
                text = read(f("worker-result")); blocked = re.search(r"\bis blocked\b|\*\*Status\*\* *blocked", text[:600], re.I)
                attempt(rows, key + "/build", tid, "build", text, "blocked" if blocked else "handed over" if text else None, changed(f("worker-prompt")),
                        changed(f("worker-output")), loop.get("worker", actor), n, f("worker-prompt"))
            if f("check").exists():
                text = read(f("check"))
                attempt(rows, key + "/check", tid, "check", text, "passed" if "check: green" in text else "failed", changed(f("worker-result")), changed(f("check")), "check.py", n, f("check"))
                for suite, passed, seconds, reason in words.suites(text):
                    rows.put("check_results", (key, suite), attempt_id=key + "/check", suite=suite, passed=passed, seconds=seconds, reason=reason)
            if f("reviewer-result").exists() or f("reviewer-prompt").exists():
                text = said_in(f("reviewer-result"))
                attempt(rows, key + "/review", tid, "review", text, words.verdict(text), changed(f("reviewer-prompt")), changed(f("reviewer-result")), loop.get("reviewer"), n,
                        f("reviewer-result") if text else f("reviewer-prompt"))


def handoff_reviews(rows, tid, text):
    """Reviews written only in the ticket: work done from an app leaves no result files."""
    if any(a["ticket_id"] == tid and a["outcome"] in ("approved", "changes needed") for a in rows.get("attempts").values()): return
    for i, (who, day, body) in enumerate(re.findall(r"(?ms)^### Review \(([\w-]+), (\d{4}-\d\d-\d\d)\)\n(.*?)(?=^###? |\Z)", text)):
        noon = dt.datetime.fromisoformat(day + "T12:00:00").astimezone() + dt.timedelta(seconds=i)      # keeps their order
        attempt(rows, "%s/handoff/%d" % (tid, i), tid, "review", body, words.verdict(body), noon, noon, who, source=rows.get("tickets")[tid]["source"], day_only=True)


def git(rows, tickets):
    """Commits whose subject starts with a ticket's id. Returns every ticket's commit times."""
    out = subprocess.run(["git", "--no-optional-locks", "-C", str(config.REPO), "log", "--all", "--format=%h%x09%ct%x09%s"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    worked = {}
    for line in out.splitlines():
        sha, at, subject = line.split("\t", 2)
        if not (m := re.match(r"\[([A-Z]+-\d+)\] ?(.*)", subject)): continue
        worked.setdefault(m[1], []).append(int(at))
        if m[1] in tickets: rows.put("commits", (m[1], sha), sha=sha, ticket_id=m[1], at=dt.datetime.fromtimestamp(int(at), UTC), subject=m[2], is_merge=m[2] == "Merge")
    return worked


def orchestrator_note(rows):
    path = config.REPO / "STATE.md"; text = read(path); newest = text.split("\n### ")[0]
    for name, m in [("Wave", re.search(r"(?m)^Wave: (.+)", text))] + [(n, re.search(r"\*\*%s:?\*\* *(.+)" % n, newest)) for n in ("Status", "Remaining", "Blockers")]:
        if m: rows.put("notes", name, name=name, text=words.plain(m[1]), at=changed(path))


def suggestions(rows):
    """Reasons that Claude read out of the findings once, and the bullets that turned out to be notes on what was fine."""
    file = json.loads(read(config.HERE / "factory/suggested_causes.json") or "{}"); data, notes = file.get("findings", {}), set(file.get("not_findings", []))
    for key, f in list(rows.get("findings").items()):
        if f["id"] in notes: del rows.get("findings")[key]; continue
        if f["id"] in data: f["suggested_cause"], f["suggested_topic"] = data[f["id"]]


def collect(positions):
    rows, tickets = Rows(), every_ticket()
    if not tickets: raise RuntimeError("no tickets found in %s" % config.REPO)              # better the last good import than an empty page
    folders = {}
    for job in sorted((config.REPO / "Saved/agent_jobs").iterdir()):
        if (m := JOB.match(job.name)) and job.is_dir(): folders.setdefault(m[1], []).append(job)
    texts = {tid: ticket(rows, tid, path) for tid, path in tickets.items()}; worked = git(rows, tickets)
    for tid, text in texts.items(): jobs(rows, tid, folders.get(tid, [])); handoff_reviews(rows, tid, text)
    orchestrator_note(rows); suggestions(rows)
    return rows, sessions.collect(rows, positions, tickets, worked)


def run(url=None):
    """Everything is read first, then written in one transaction, so a page never shows half an import."""
    began = time.time(); started = dt.datetime.now(UTC)
    with psycopg.connect(url or config.database()) as db:
        db.execute("SELECT pg_advisory_xact_lock(8321)")                                    # one import at a time
        schema.apply(db)
        rows, moved = collect({p: (n, s) for p, n, s in db.execute("SELECT path, position, state FROM log_positions")})
        count = rows.write(db, TABLES)
        with db.cursor() as c:
            c.executemany("INSERT INTO log_positions VALUES (%s, %s, %s) ON CONFLICT (path) DO UPDATE SET position = excluded.position, state = excluded.state",
                          [(p, n, json.dumps(s)) for p, (n, s) in moved.items()])
        db.execute("DELETE FROM imports WHERE started_at < now() - interval '7 days'")
        db.execute("INSERT INTO imports (started_at, seconds, changed) VALUES (%s, %s, %s)", (started, time.time() - began, count))
    return count, time.time() - began


if __name__ == "__main__":
    count, seconds = run(); print("%d rows changed in %.1f s" % (count, seconds))
