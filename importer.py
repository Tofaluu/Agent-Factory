"""Reads the records CampusHD2D's agents leave behind into factory.db. Never writes to CampusHD2D. Running it again changes nothing.

    python importer.py                  every ticket
    python importer.py C-138 C-042      only these
"""
import datetime as dt, glob, hashlib, json, os, re, sqlite3, subprocess, sys
from pathlib import Path

HERE = Path(__file__).parent
REPO = Path(os.environ.get("FACTORY_REPO", Path.home() / "Documents/Unreal Projects/CampusHD2D"))
TREES = REPO.parent / (REPO.name + "-wt")
SESSIONS = Path(os.environ.get("FACTORY_SESSIONS", Path.home() / ".codex/sessions"))
UTC = dt.timezone.utc
TABLES = ("token_usage", "check_results", "findings", "commits", "attempts", "tickets", "notes")


def iso(t): return dt.datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
def changed(p): return iso(p.stat().st_mtime) if p.exists() else None
def read(p): return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def put(db, table, **row):
    db.execute("INSERT OR REPLACE INTO %s (%s) VALUES (%s)" % (table, ",".join(row), ",".join("?" * len(row))), list(row.values()))


# ---- reading words

def plain(text):
    text = re.sub(r"\[([^\]]+)\]\((?:<[^>]*>|[^)]*)\)", r"\1", text)      # links keep only their words
    return re.sub(r"\s+", " ", text).strip()


def points(text):
    """A review's findings without their links, to tell whether two files hold the same review."""
    return [plain(x)[:120] for x in re.findall(r"(?m)^- (.+)", text)]


def verdict(text):
    for line in text.splitlines():
        line = line.strip().lower().strip("*`# ")
        if line in ("", "green", "red"): continue
        if line.startswith("skipped"): return "skipped"
        if line.startswith("changes needed"): return "changes needed"
        if re.match(r"approved?\b", line): return "approved"
    return "no clear verdict" if text.strip() else None


def field(text, name): return (re.search(r"\*\*%s:\*\*\s*([^*\n]+)" % name, text) or [0, ""])[1].strip()


def add_findings(db, attempt, text):
    items = re.findall(r"(?ms)^- (.+?)(?=^- |^\s*$|\Z)", text)
    named = [x for x in items if "finding:" in x[:60]]
    for i, item in enumerate(named or items):                             # where findings have names, other bullets are notes
        name = re.search(r"\[?finding:([\w-]+)\]?", item)
        put(db, "findings", id="%s#%d" % (attempt, i), attempt_id=attempt, name=name and name[1],
            summary=plain(re.sub(r"\[?finding:[\w-]+\]?", "", item)))


# ---- one source at a time

def ticket(db, tid):
    on_main = list((REPO / "docs/tickets").glob(tid + "-*.md")); inside = list((TREES / tid / "docs/tickets").glob(tid + "-*.md"))
    main_says = field(read(on_main[0]), "Status") if on_main else None
    path = (on_main if main_says and main_says.startswith("done") else inside or on_main or [None])[0]   # work under way is newer in its worktree
    if path is None: sys.exit("no ticket file for " + tid)
    text = read(path)
    put(db, "tickets", id=tid, title=text.splitlines()[0].lstrip("# ").removeprefix(tid).strip(" :"), status=field(text, "Status"), main_status=main_says,
        assigned=field(text, "Assigned"), reviewer=field(text, "Reviewer"), source=str(path), file_changed=changed(path) if inside and path == inside[0] else None)
    return text, str(path)


def jobs(db, tid, folders):
    in_loops = [points(read(f)) for job in folders for f in job.glob("round-*-reviewer-result.txt")]
    for job in folders:
        actor = re.sub(r"-\d{8}T\d{6}Z$", "", job.name)[len(tid) + 1:]
        if (job / "prompt.txt").exists() or (job / "result.txt").exists():      # a review started by hand; no result yet: still running or stopped
            text = read(job / "result.txt")
            if points(text) and points(text) in in_loops: continue              # the same review, also filed under its loop
            said = verdict(text); role = "review" if "review" in actor or said in ("approved", "changes needed") else "build"
            put(db, "attempts", id=job.name, ticket_id=tid, role=role, actor=actor, started_at=changed(job / "prompt.txt"), ended_at=changed(job / "result.txt"),
                outcome="handed over" if text and role == "build" else said, source=str(job / ("result.txt" if text else "prompt.txt")))
            if verdict(text) == "changes needed": add_findings(db, job.name, text)
            continue
        try: loop = json.loads(read(job / "loop.json") or "{}")
        except ValueError: loop = {}                                            # being written right now
        worker, reviewer = loop.get("worker", actor), loop.get("reviewer")
        for n in sorted({int(m[1]) for f in job.iterdir() if (m := re.match(r"round-(\d+)-", f.name))}):
            f = lambda part: job / ("round-%d-%s.txt" % (n, part)); key = "%s/%d" % (job.name, n)
            if f("worker-prompt").exists():
                text = read(f("worker-result")); blocked = re.search(r"\bis blocked\b|\*\*Status\*\* *blocked", text[:600], re.I)
                put(db, "attempts", id=key + "/build", ticket_id=tid, role="build", actor=worker, round=n, started_at=changed(f("worker-prompt")),
                    ended_at=changed(f("worker-output")), outcome="blocked" if blocked else "handed over" if text else None, source=str(f("worker-prompt")))
            if f("check").exists():
                text = read(f("check"))
                put(db, "attempts", id=key + "/check", ticket_id=tid, role="check", actor="check.py", round=n, started_at=changed(f("worker-result")),
                    ended_at=changed(f("check")), outcome="passed" if "check: green" in text else "failed", source=str(f("check")))
                for good, suite, why, sec in re.findall(r"(?m)^(PASS|FAIL) (tools/\S+)(?: \((.*), ([\d.]+) s\))?", text):
                    put(db, "check_results", attempt_id=key + "/check", suite=suite, passed=int(good == "PASS"), seconds=sec or None, reason=why or None)
            if f("reviewer-result").exists() or f("reviewer-prompt").exists():
                text = read(f("reviewer-result"))
                put(db, "attempts", id=key + "/review", ticket_id=tid, role="review", actor=reviewer, round=n, started_at=changed(f("reviewer-prompt")),
                    ended_at=changed(f("reviewer-result")), outcome=verdict(text), source=str(f("reviewer-result") if text else f("reviewer-prompt")))
                if verdict(text) == "changes needed": add_findings(db, key + "/review", text)


def handoff_reviews(db, tid, text, source):
    """Reviews written only in the ticket: work done from an app leaves no result files."""
    for i, (who, day, body) in enumerate(re.findall(r"(?ms)^### Review \(([\w-]+), ([\d-]+)\)\n(.*?)(?=^###? |\Z)", text)):
        key = "%s/handoff/%d" % (tid, i)
        put(db, "attempts", id=key, ticket_id=tid, role="review", actor=who, started_at=day, ended_at=day, outcome=verdict(body),
            detail="written in the ticket, time of day not recorded", source=source)
        if verdict(body) == "changes needed": add_findings(db, key, body)


def git(db, wanted):
    """Commits whose subject starts with a ticket's id. Returns every ticket's commit times."""
    out = subprocess.run(["git", "--no-optional-locks", "-C", str(REPO), "log", "--all", "--format=%h%x09%ct%x09%s"],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    worked = {}
    for line in out.splitlines():
        sha, at, subject = line.split("\t", 2)
        if not (m := re.match(r"\[([A-Z]+-\d+)\] ?(.*)", subject)): continue
        worked.setdefault(m[1], []).append(int(at))
        if m[1] in wanted: put(db, "commits", sha=sha, ticket_id=m[1], at=iso(int(at)), subject=m[2], is_merge=int(m[2] == "Merge"))
    return worked


def orchestrator_note(db):
    text = read(REPO / "STATE.md"); at = changed(REPO / "STATE.md"); newest = text.split("\n### ")[0]
    put(db, "notes", name="Wave", text=(re.search(r"(?m)^Wave: (.+)", text) or [0, ""])[1], at=at)
    for name in ("Status", "Remaining", "Blockers"):
        if m := re.search(r"\*\*%s:?\*\* *(.+)" % name, newest): put(db, "notes", name=name, text=plain(m[1]), at=at)


def role_of(agent):
    return "review" if re.search(r"review|check|visual|verify|judge", agent) else "proof" if "proof" in agent else "build"


def tokens(db, wanted, worked):
    """A session belongs to a ticket if it ran in the ticket's worktree, or if its agent's name ends in the ticket's number and only
    one ticket with that number was worked on around then. Anything else stays unmatched: nothing is guessed."""
    numbers = {}
    for t in every_ticket(): numbers.setdefault(t.split("-")[1].lstrip("0"), set()).add(t)
    known = {r[0]: r[1:] for r in db.execute("SELECT path, offset, head, usage, model FROM session_files")}
    seen = unsure = 0
    for path in glob.glob(str(SESSIONS / "**/*.jsonl"), recursive=True):
        with open(path, "rb") as f:
            if path in known:
                offset, head, last, model = known[path]; head, last = json.loads(head), json.loads(last or "null")
            else:
                line = f.readline()
                try: head = json.loads(line)["payload"]
                except (ValueError, KeyError): continue
                head = {k: head.get(k) for k in ("id", "cwd", "source", "timestamp")}; offset, last, model = len(line), None, None
                put(db, "session_files", path=path, offset=offset, head=json.dumps(head))
            cwd = str(head["cwd"]).replace("\\", "/")
            if REPO.name not in cwd: continue
            seen += 1
            sub = head["source"].get("subagent") if isinstance(head["source"], dict) else None
            spawn = sub.get("thread_spawn", {}) if isinstance(sub, dict) else {}
            agent = (spawn.get("agent_path") or "").split("/")[-1]; at = (head["timestamp"] or "")[:19] + "Z"
            tid = how = None; folder = cwd.rstrip("/").split("/")[-1]
            if folder in wanted: tid, how = folder, "worktree folder"
            elif m := re.search(r"[a-z]0*(\d{2,3})(?:final)?$", agent):
                when = dt.datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp(); same = numbers.get(m[1], set())
                near = [t for t in same if any(abs(c - when) < 6 * 3600 for c in worked.get(t, []))]
                if len(near) == 1 and near[0] in wanted: tid, how = near[0], "agent name and time"
                elif len(near) != 1 and same & set(wanted): unsure += 1; how = "unsure: could be " + ", ".join(sorted(near or same))
            if not how: continue
            start = offset; f.seek(offset)                                      # only what was added since the last import
            for line in f:
                if not line.endswith(b"\n"): break                             # still being written
                offset += len(line)
                if b'"token_count"' in line[:400]: last = (json.loads(line)["payload"].get("info") or {}).get("total_token_usage") or last
                elif model is None and b'"turn_context"' in line[:200]: model = json.loads(line)["payload"].get("model")
        if offset != start: put(db, "session_files", path=path, offset=offset, head=json.dumps(head), usage=json.dumps(last), model=model)
        use = last or {}; attempt = None
        if tid and not agent:                                                   # started by the dispatcher: the turn began at the same moment
            attempt = db.execute("SELECT id, role FROM attempts WHERE ticket_id=? AND abs(strftime('%s', started_at) - strftime('%s', ?)) < 120 "
                                 "ORDER BY abs(strftime('%s', started_at) - strftime('%s', ?)) LIMIT 1", (tid, at, at)).fetchone()
        put(db, "token_usage", session_id=head["id"], ticket_id=tid, agent=agent or "codex exec", model=model, started_at=at,
            role=role_of(agent) if agent else attempt and attempt[1], attempt_id=attempt and attempt[0], matched_by=how,
            parent_session=spawn.get("parent_thread_id"), uncached=use.get("input_tokens", 0) - use.get("cached_input_tokens", 0),
            cached=use.get("cached_input_tokens", 0), output=use.get("output_tokens", 0))
    return seen, unsure


def labels(db):
    data = json.loads(read(HERE / "labels.json") or "{}")
    for key, (cause, topic) in data.get("findings", {}).items():
        db.execute("UPDATE findings SET cause=?, topic=?, cause_by=? WHERE id=?", (cause, topic, data["by"], key))


# ---- all of it

def every_ticket():
    return sorted({m[1] for p in (REPO / "docs/tickets").glob("*.md") if (m := re.match(r"([A-Z]+-\d+)-", p.name))})


def connect(path=HERE / "factory.db"):
    db = sqlite3.connect(path, timeout=30); db.execute("PRAGMA journal_mode=WAL"); db.executescript(read(HERE / "schema.sql"))
    return db


def run(wanted=None, path=HERE / "factory.db"):
    wanted = wanted or every_ticket(); db = connect(path)
    folders = {}
    for job in sorted((REPO / "Saved/agent_jobs").iterdir()):
        if job.is_dir() and (m := re.match(r"([A-Z]+-\d+)-", job.name)): folders.setdefault(m[1], []).append(job)
    with db:                                                              # all or nothing: readers see the old import until this one is done
        for t in TABLES: db.execute("DELETE FROM " + t)
        texts = {tid: ticket(db, tid) for tid in wanted}; worked = git(db, set(wanted))
        for tid, (text, source) in texts.items():
            jobs(db, tid, folders.get(tid, []))
            if not db.execute("SELECT 1 FROM attempts WHERE ticket_id=? AND outcome IN ('changes needed','approved')", (tid,)).fetchone():
                handoff_reviews(db, tid, text, source)
        orchestrator_note(db); seen = tokens(db, wanted, worked); labels(db)
        put(db, "notes", name="Imported", text="", at=iso(dt.datetime.now().timestamp()))
    return db, seen


def digest(db):
    rows = [r for t in TABLES[:-1] for r in db.execute("SELECT * FROM %s ORDER BY 1, 2" % t)]
    return hashlib.sha256(repr(rows).encode()).hexdigest()


if __name__ == "__main__":
    db, (seen, unsure) = run(sys.argv[1:])
    for t in TABLES[:-1]: print("%-14s %d" % (t, db.execute("SELECT count(*) FROM " + t).fetchone()[0]))
    print("%d CampusHD2D sessions looked at, %d not sure which ticket" % (seen, unsure))
