"""python -m factory demo      the dashboard on a made-up project, to try it without records of your own. Ctrl+C ends it.

Writes three weeks of an invented ferry-booking project into .data/demo, exactly as the agents would leave it. The real records are not touched."""

import datetime as dt
import json
import os
import random
import shutil
import subprocess
import sys
import time
import webbrowser

import psycopg

from . import config, postgres

PORT, NAME = 8331, "Harbour"
HOME = config.DATA / "demo"
REPO = HOME / NAME
NOW = dt.datetime.now(dt.UTC).replace(microsecond=0)
TITLES = """Timetable for each pier|Search by date and pier|Seat count under load|Pay by card|Refund a cancelled trip|Ticket as a QR code|Scan tickets offline|Child and senior fares|Season tickets|Bikes and prams|Wheelchair spaces
Storm warnings on the booking page|Move passengers after a cancellation|Email with the ticket|Text message on delays|Crew rota|Captain's checklist|Fuel log|Fleet map|Arrival times from GPS|Group bookings|School trips|Invoices for companies
Price rules by season|Discount codes|Login without a password|Delete my account|Export for the accountant|Daily sales report|Rate limit on search|Faster timetable queries|Backup and restore|Error page in plain words|Keyboard use in the seat map
Contrast in dark mode|Printable timetable|Lost and found|Snack orders|Weather at the pier|Holiday timetable|Two trips in one booking|Seat map for the new ferry""".replace(
    "\n", "|"
).split("|")
PROBLEMS = [
    (
        "missing-test",
        "missing_test",
        "Nothing tests a booking that is made twice within a second. Add a test that fails without the lock.",
    ),
    (
        "double-booking",
        "bug",
        "Two requests can take the last seat. The count is read before the row is locked.",
    ),
    (
        "wrong-time-zone",
        "bug",
        "The 00:10 sailing shows on the day before. The query compares UTC with the pier's own date.",
    ),
    (
        "no-screen-proof",
        "missing_proof",
        "The ticket asks for a picture of the page on a phone. There is none.",
    ),
    (
        "unclear-refund-rule",
        "unclear_ticket",
        "The ticket says that refunds are full and also that a fee is kept. Both cannot hold.",
    ),
    ("fare-rounding", "bug", "Three children at 4.35 come to 13.04. Add up in cents."),
    ("old-handoff", "paperwork", "The handoff describes the version before the last fix."),
    ("search-slower", "regression", "The new index made search by pier three times slower."),
]


def write(path, text, at):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (at.timestamp(), at.timestamp()))


def build():
    if HOME.exists():
        shutil.rmtree(
            HOME, onexc=lambda again, path, _: (os.chmod(path, 0o700), again(path))
        )  # git's own files are read-only
    rng = random.Random(7)
    better_from = NOW - dt.timedelta(days=7)
    commits, causes = [], {}
    jobs = REPO / "Saved/agent_jobs"

    def minutes(n):
        return dt.timedelta(minutes=n)

    def seconds(n):
        return dt.timedelta(seconds=n)

    logs = 0

    def codex(name, at, cwd, agent, steps, end=None):
        return write(
            HOME / "codex" / (name + ".jsonl"),
            "".join(
                json.dumps(r, separators=(",", ":")) + "\n"
                for r in [
                    {
                        "timestamp": iso(at),
                        "type": "session_meta",
                        "payload": {
                            "id": name,
                            "timestamp": iso(at),
                            "cwd": str(cwd),
                            "source": {"subagent": {"thread_spawn": {"agent_path": "/root/" + agent}}}
                            if agent
                            else "app",
                        },
                    },
                    *steps,
                    *([end] if end else []),
                ]
            ),
            at,
        )

    def iso(t):
        return t.isoformat().replace("+00:00", "Z")

    resets = (NOW + dt.timedelta(days=3, hours=5)).timestamp()

    def limit(percent):
        return {
            "rate_limits": {
                "primary": {"used_percent": percent, "window_minutes": 10080, "resets_at": resets}
            }
        }

    def used(at, new, reused, out, more={}):
        return {
            "timestamp": iso(at),
            "type": "event_msg",
            "payload": {
                "type": "token_count",
                "info": {
                    "total_token_usage": {
                        "input_tokens": new + reused,
                        "cached_input_tokens": reused,
                        "output_tokens": out,
                    }
                },
            }
            | more,
        }

    def claude(name, at, end, cwd, new, reused, out):
        def line(t, **more):
            return json.dumps({"timestamp": iso(t), "cwd": str(cwd)} | more, separators=(",", ":")) + "\n"

        write(
            HOME / "claude" / (NAME + "-made-up") / (name + ".jsonl"),
            line(at, type="user")
            + line(
                end,
                type="assistant",
                message={
                    "id": name,
                    "model": "claude",
                    "stop_reason": "end_turn",
                    "usage": {"input_tokens": new, "cache_read_input_tokens": reused, "output_tokens": out},
                },
            ),
            end,
        )

    def acts(begin, end, running=False):
        """What an agent did between two moments, as the log tells it: thinking, writing a file, running a script."""
        at = begin
        yield "start", at, 0, ""
        while True:
            think, kind = rng.randint(15, 100), rng.choice(("write", "write", "run"))
            took = rng.randint(20, 150) if kind == "run" else 1
            write_for = rng.randint(20, 90) if kind == "write" else 0
            if at + seconds(think + write_for + took) > end:
                break
            at += seconds(think)
            yield "thought", at, 0, ""
            at += seconds(write_for)
            yield (
                kind,
                at,
                took,
                rng.choice(("booking.py", "fares.py", "piers.sql", "Timetable.tsx", "SeatMap.tsx"))
                if kind == "write"
                else rng.choice(("test_booking.py", "test_booking.py", "check.py", "test_search_speed.py")),
            )
            at += seconds(took)
        if running:
            yield "run", at, None, "check.py"
        else:
            yield "end", end, 0, ""

    def codex_acts(begin, end, running=False):
        def item(at, kind, **more):
            return {
                "timestamp": iso(at),
                "type": "response_item",
                "payload": {"type": kind} | more,
            }

        for n, (what, at, took, name) in enumerate(acts(begin, end, running)):
            if what in ("start", "end"):
                yield {
                    "timestamp": iso(at),
                    "type": "event_msg",
                    "payload": {"type": "task_started" if what == "start" else "task_complete"},
                }
            elif what == "thought":
                yield item(at, "reasoning")
            else:
                yield item(
                    at,
                    "custom_tool_call",
                    name="apply_patch" if what == "write" else "exec",
                    call_id=str(n),
                    input=f"*** Begin Patch\n*** Update File: src/{name}\n"
                    if what == "write"
                    else "python tools/" + name,
                )
                if took is not None:
                    yield item(at + seconds(took), "custom_tool_call_output", call_id=str(n))

    def claude_acts(begin, end, running=False):
        for n, (what, at, took, name) in enumerate(acts(begin, end, running)):

            def said(*parts, stop=None):
                return {
                    "type": "assistant",
                    "timestamp": iso(at),
                    "message": {
                        "id": "%s-%d" % (begin, n),
                        "model": "claude",
                        "stop_reason": stop,
                        "content": list(parts),
                        "usage": {"input_tokens": rng.randint(200, 4000), "output_tokens": 300},
                    },
                }

            if what == "start":
                yield {"type": "user", "timestamp": iso(at), "message": {"content": "Go on."}}
            elif what in ("thought", "end"):
                yield said({"type": "text", "text": "."}, stop="end_turn" if what == "end" else None)
            else:
                yield said(
                    {
                        "type": "tool_use",
                        "id": str(at),
                        "name": "Edit" if what == "write" else "Bash",
                        "input": {"file_path": "src/" + name}
                        if what == "write"
                        else {"command": "python tools/" + name},
                    }
                )
                if took is not None:
                    yield {
                        "type": "user",
                        "timestamp": iso(at + seconds(took)),
                        "message": {"content": [{"type": "tool_result", "tool_use_id": str(at)}]},
                    }

    def codex_log(name, begin, end, cwd, agent, parent, new, running=False):
        steps = list(codex_acts(begin, end, running))
        marks = [s["timestamp"] for s in steps]
        for i, m in enumerate(marks[1:], 1):
            steps.append(used(dt.datetime.fromisoformat(m), new * i // len(marks), new * i, new * i // 200))
        source = (
            {
                "source": {
                    "subagent": {"thread_spawn": {"agent_path": "/root/" + agent, "parent_thread_id": parent}}
                }
            }
            if agent
            else {"source": "app"}
        )
        write(
            HOME / "codex" / (name + ".jsonl"),
            "".join(
                json.dumps(r, separators=(",", ":")) + "\n"
                for r in [
                    {
                        "timestamp": iso(begin),
                        "type": "session_meta",
                        "payload": {"id": name, "timestamp": iso(begin), "cwd": str(cwd)} | source,
                    },
                    *sorted(steps, key=lambda s: s["timestamp"]),
                ]
            ),
            end,
        )

    def claude_log(path, spans, cwd, running=False):
        write(
            HOME / "claude" / (NAME + "-made-up") / path,
            "".join(
                json.dumps(r | {"cwd": str(cwd)}, separators=(",", ":")) + "\n"
                for k, (a, b) in enumerate(spans)
                for r in claude_acts(a, b, running and k == len(spans) - 1)
            ),
            spans[-1][1],
        )

    def over(at):
        return {"timestamp": iso(at), "type": "event_msg", "payload": {"type": "task_complete"}}

    for i, title in enumerate(TITLES):
        tid = "F-%03d" % (i + 1)
        at = NOW - dt.timedelta(days=18 - i * 0.42, hours=rng.random() * 5)
        late = at > better_from
        left = len(TITLES) - i
        folder = REPO.parent / (NAME + "-wt") / tid
        status = "open" if left <= 3 else "done"
        commits.append((at, tid, "Start: " + title))
        worker = rng.choice(("codex", "codex", "claude"))
        if left == 7:
            status = "blocked: needs owner (which piers get the new prices?)"
        if status != "open" and left != 7:
            rounds = rng.choices((1, 2, 3, 5), (80, 15, 5, 0) if late else (15, 40, 30, 15))[0]
            stuck = left == 5
            waits = left == 6
            forgotten = left == 20
            if stuck:
                rounds = 5
                at = NOW - minutes(330)
            if waits:
                at = NOW - minutes(420)
                rounds = 1
            same = rng.choice(PROBLEMS[:6])
            job = jobs / ("{}-{}-{}".format(tid, worker, at.strftime("%Y%m%dT%H%M%SZ")))
            write(
                job / "loop.json",
                json.dumps(
                    {"worker": worker, "reviewer": "codex-review" if worker == "claude" else "claude-review"}
                ),
                at,
            )
            for n in range(1, rounds + 1):

                def file(part):
                    return job / ("round-%d-%s.txt" % (n, part))

                begin = at
                at += minutes(rng.randint(14, 50))
                write(file("worker-prompt"), "Build it.", begin)
                write(file("worker-result"), "Done.", at)
                write(file("worker-output"), "", at)
                slow = rng.random() < 0.12
                at += minutes(3)
                write(
                    file("check"),
                    "PASS tools/test_booking.py (ok, 4.1 s)\n{}\ncheck: {}\n".format(
                        "FAIL tools/test_search_speed.py (timed out after 20 s, 20.0 s)"
                        if slow
                        else "PASS tools/test_search_speed.py (ok, 6.0 s)",
                        "red" if slow else "green",
                    ),
                    at,
                )
                back = n < rounds or stuck or forgotten
                found = (
                    ([same] if n > 1 and (stuck or rng.random() < 0.5) else [])
                    + rng.sample([p for p in PROBLEMS if p != same], rng.randint(1, 2))
                    if back
                    else []
                )
                if back and n == 1:
                    found = [same] + found[:1]
                write(file("reviewer-prompt"), "Review it.", at)
                asked = at
                at += minutes(rng.randint(2, 9))
                write(
                    file("reviewer-result"),
                    "changes needed\n\n" + "\n".join(f"- [finding:{p[0]}] {p[2]}" for p in found)
                    if back
                    else "approved\n\nIt does what the ticket asks.",
                    at,
                )
                for k, p in enumerate(found):
                    causes["%s/%d/review#%d" % (job.name, n, k)] = [p[1], None]
                logs += 1
                new = rng.randint(60, 240) * 1000
                if worker == "claude":
                    claude("s%03d" % logs, begin, at, folder, new, new * rng.randint(9, 30), new // 12)
                else:
                    codex(
                        "s%03d" % logs,
                        begin,
                        folder,
                        "builder",
                        [used(at, new, new * rng.randint(9, 30), new // 12)],
                        over(at),
                    )
                logs += 1
                new = rng.randint(20, 70) * 1000
                if worker == "claude":
                    codex(
                        "s%03d" % logs,
                        asked,
                        folder,
                        "reviewer",
                        [used(at, new, new * 12, new // 20)],
                        over(at),
                    )
                else:
                    claude("s%03d" % logs, asked, at, folder, new, new * 12, new // 20)
                at += minutes(rng.randint(5, 60))
            if stuck:
                status = "in progress"
            elif waits:
                status = "review"
            elif forgotten:
                status = "in progress"
            else:
                commits.append((min(at, NOW - minutes(30)), tid, "Merge"))
        write(
            REPO / ("docs/tickets/{}-{}.md".format(tid, title.lower().replace(" ", "-").replace("'", ""))),
            "# {} {}\n\n- **Status:** {}\n- **Assigned:** {}  **Reviewer:** {}\n".format(
                tid, title, status, worker, "codex" if worker == "claude" else "claude"
            ),
            NOW - dt.timedelta(days=19),
        )
    running = "F-%03d" % (len(TITLES) - 2)
    write(
        jobs / (running + "-codex-" + NOW.strftime("%Y%m%dT%H%M%SZ")) / "prompt.txt",
        "Build it.",
        NOW - minutes(9),
    )
    folder = REPO.parent / (NAME + "-wt") / running
    lead = NOW - minutes(114)
    codex_log("crew", lead, NOW - seconds(5), REPO, "", None, 420000, True)
    for k, (agent, begin, end, new) in enumerate(
        (
            ("timetable_model", 108, 71, 160000),
            ("search_page", 104, 80, 90000),
            ("pier_photos", 101, 92, 30000),
            ("fare_rules", 63, 24, 210000),
            ("seat_map", 58, 0, 340000),
            ("refund_page", 31, 0, 150000),
        )
    ):
        codex_log(
            "crew%d" % k,
            NOW - minutes(begin),
            NOW - minutes(end) - seconds(9),
            folder if agent == "refund_page" else REPO,
            agent,
            "crew",
            new,
            not end,
        )
    days = [NOW - dt.timedelta(days=d) for d in range(15, -1, -1)]
    codex(
        "long",
        days[0],
        REPO,
        "",
        [
            used(
                d - minutes(4),
                (k + 1) * 610000,
                (k + 1) ** 2 * 5400000,
                (k + 1) * 52000,
                limit((k - 11) * 14) if k > 11 else {},
            )
            for k, d in enumerate(days)
        ],
    )
    claude_log(
        "chat.jsonl",
        [(NOW - minutes(a), NOW - minutes(b)) for a, b in ((117, 95), (88, 60), (52, 33), (12, 0))],
        REPO,
        True,
    )
    for k, (title, spans) in enumerate(
        (("Review the fare rules", ((94, 86), (59, 53), (22, 13))), ("Find slow queries", ((80, 62),)))
    ):
        claude_log(
            "chat/subagents/agent-%d.jsonl" % k,
            [(NOW - minutes(a), NOW - minutes(b)) for a, b in spans],
            REPO,
        )
        write(
            HOME / "claude" / (NAME + "-made-up") / ("chat/subagents/agent-%d.meta.json" % k),
            json.dumps({"description": title}),
            NOW,
        )
    write(
        REPO / "STATE.md",
        "# State\nWave: Bookings\n\n**Status** Search and payment are live on the test pier. Refunds are next.\n**Remaining** Refunds, storm warnings.\n**Blockers** The owner decides which piers get the new prices.\n",
        NOW - minutes(50),
    )
    write(HOME / "data/suggested_causes.json", json.dumps({"findings": causes, "not_findings": []}), NOW)
    write(
        HOME / "data/your-changes.json",
        json.dumps(
            [
                {
                    "day": str(better_from.astimezone().date()),
                    "text": "Tickets list their tests before work starts",
                }
            ]
        ),
        NOW,
    )
    subprocess.run(["git", "init", "-q", str(REPO)], check=True, capture_output=True)
    commits.sort()
    stream = ""
    for at, tid, subject in commits:
        text = f"[{tid}] {subject}"
        stream += "commit refs/heads/main\ncommitter Demo <demo@example.com> %d +0000\ndata %d\n%s\n" % (
            at.timestamp(),
            len(text.encode()),
            text,
        )
    subprocess.run(
        ["git", "-C", str(REPO), "fast-import", "--quiet"],
        input=stream.encode(),
        check=True,
        capture_output=True,
    )


def run():
    started = postgres.start()
    url = config.database("factory_demo")
    try:
        with psycopg.connect(config.database("postgres"), autocommit=True) as db:
            db.execute("DROP DATABASE IF EXISTS factory_demo WITH (FORCE)")
            db.execute("CREATE DATABASE factory_demo")
        build()
        env = os.environ | {
            "FACTORY_REPO": str(REPO),
            "FACTORY_DATA": str(HOME / "data"),
            "FACTORY_CODEX_LOGS": str(HOME / "codex"),
            "FACTORY_CLAUDE_LOGS": str(HOME / "claude"),
            "FACTORY_DATABASE_URL": url,
            "FACTORY_PORT": str(PORT),
            "FACTORY_DEMO": "1",
        }
        web = subprocess.Popen([sys.executable, "-m", "factory", "serve"], cwd=config.HERE, env=env)
        time.sleep(3)
        if web.poll() is None:
            print("The demo is at http://127.0.0.1:%d. Press Ctrl+C to end it." % PORT, flush=True)
            if "--quiet" not in sys.argv:
                webbrowser.open("http://127.0.0.1:%d" % PORT)
        try:
            return web.wait()
        except KeyboardInterrupt:
            web.terminate()
            web.wait(20)
            return 0
    finally:
        if started:
            postgres.stop()
