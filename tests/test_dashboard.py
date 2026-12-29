"""Runs the whole path on a small made-up project: files -> importer -> PostgreSQL -> API. python -m unittest discover tests
It starts a PostgreSQL of its own (cluster.py), never the real one."""

import datetime as dt
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cluster

HOME = Path(__file__).resolve().parent.parent
TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
ROOT = Path(TMP.name)
REPO = ROOT / "Game"
os.environ.update(
    FACTORY_REPO=str(REPO),
    FACTORY_DATA=str(ROOT / "data"),
    FACTORY_CODEX_LOGS=str(ROOT / "codex"),
    FACTORY_CLAUDE_LOGS=str(ROOT / "claude"),
    FACTORY_AGY_LOGS=str(ROOT / "agy/brain"),
    FACTORY_DATABASE_URL=cluster.fresh("factory_test"),
)
import psycopg.rows  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from factory import (  # noqa: E402
    activity,
    compare,
    config,
    importer,
    live,
    logs,
    notify,
    server,
    sessions,
    visits,
    words,
)

NOW = dt.datetime.now(dt.UTC).replace(microsecond=0)


def stamp(minutes):
    return (NOW - dt.timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


def write(path, text, minutes=60):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    at = (NOW - dt.timedelta(minutes=minutes)).timestamp()
    os.utime(path, (at, at))
    return path


def git(*args):
    subprocess.run(
        ["git", "-C", str(REPO), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
    )


def lines(*rows):
    return "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)


def ticket(tid, title, status):
    write(
        REPO / (f"docs/tickets/{tid}-x.md"),
        f"# {tid} {title}\n\n- **Status:** {status}\n- **Assigned:** codex  **Reviewer:** claude\n",
    )


def total(at, new, reused, out):
    return {
        "timestamp": at,
        "type": "event_msg",
        "payload": {
            "type": "token_count",
            "info": {
                "total_token_usage": {
                    "input_tokens": new + reused,
                    "cached_input_tokens": reused,
                    "output_tokens": out,
                    "total_tokens": new + reused + out,
                }
            },
        },
    }


def meta(sid, at, cwd, agent):
    return {
        "timestamp": at,
        "type": "session_meta",
        "payload": {
            "id": sid,
            "timestamp": at,
            "cwd": str(cwd),
            "source": {"subagent": {"thread_spawn": {"agent_path": "/root/" + agent}}},
        },
    }


def said(at, mid, new, out, cwd):
    return {
        "type": "assistant",
        "timestamp": at,
        "cwd": str(cwd),
        "message": {
            "id": mid,
            "model": "claude-x",
            "usage": {
                "input_tokens": new,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 5,
                "output_tokens": out,
            },
        },
    }


def build():
    JOBS = REPO / "Saved/agent_jobs"
    ticket("C-001", "Sent back", "review")
    ticket("C-002", "Finished", "done (merged)")
    ticket("C-003", "Nobody began", "open")
    ticket("K-004", "Twin of C-004", "open")
    ticket("C-004", "Running", "in progress")
    write(
        REPO / "STATE.md",
        "# State\nWave: One\n\n**Status** Fine\n**Blockers** Await owner.\n\n### Older\n**Blockers** Old text\n",
    )
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "[C-002] Merge")
    git("commit", "-qm", "[C-004] Start", "--allow-empty")
    first = "changes needed\n\n- [finding:late-reply] Fix the [reply](<C:/x y/a.py:3>). It is **late**.\n- [finding:no-test] Add a test.\n- Checks passed.\n"
    for n, text in ((1, first), (2, "changes needed\n- [finding:late-reply] Still late.\n")):
        job = JOBS / ("C-001-codex-2026010%dT000000Z" % n)
        write(job / "prompt.txt", "go", 90 - n * 10)
        write(job / "result.txt", text, 85 - n * 10)
    loop = JOBS / "C-002-codex-20260101T000000Z"
    write(loop / "loop.json", '{"worker":"codex","reviewer":"claude"}')
    write(loop / "round-1-worker-prompt.txt", "go", 50)
    write(loop / "round-1-worker-result.txt", "Done.", 48)
    write(loop / "round-1-worker-output.txt", "", 48)
    write(
        loop / "round-1-check.txt",
        "PASS tools/a.py (ok, 1.5 s)\nFAIL tools/b.py (timed out after 60 s, 60.0 s)\ncheck: red\n",
        46,
    )
    write(loop / "round-1-reviewer-prompt.txt", "go", 45)
    write(
        loop / "round-1-reviewer-result.txt",
        "red\nOpenAI Codex v1\n- quoted rule\n- another\ncodex\nchanges needed\n- Only this.\ntokens used\n9",
        44,
    )
    write(loop / "round-2-reviewer-prompt.txt", "go", 43)
    write(loop / "round-2-reviewer-result.txt", "approved\n\n- All good.", 40)
    write(JOBS / "C-004-codex-20260101T000000Z/prompt.txt", "go", 5)
    write(JOBS / "C-004-codex-20260101T000000Z/notes.txt", "")
    codex = ROOT / "codex/2026"
    write(
        codex / "a.jsonl",
        lines(
            meta("s-a", stamp(4), REPO, "worker004"),
            total(stamp(3), 100, 50, 10),
            total(stamp(2), 150, 90, 15),
        ),
    )
    write(codex / "b.jsonl", lines(meta("s-b", stamp(300), REPO, "audit"), total(stamp(299), 7, 0, 1)))
    write(
        codex / "c.jsonl",
        lines(meta("s-c", stamp(300), ROOT / "Other", "worker004"), total(stamp(299), 9999, 0, 1)),
    )
    write(
        ROOT / "claude/x-Game-wt-C-001/s1.jsonl",
        lines(
            {
                "type": "user",
                "timestamp": stamp(200),
                "cwd": str(REPO.parent / "Game-wt/C-001"),
                "message": {"content": "SECRET WORDS"},
            },
            said(stamp(199), "m1", 20, 3, REPO.parent / "Game-wt/C-001"),
            said(stamp(199), "m1", 20, 8, REPO.parent / "Game-wt/C-001"),
            said(stamp(198), "m2", 30, 1, REPO.parent / "Game-wt/C-001"),
        ),
    )


def picture():
    return {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in REPO.rglob("*") if p.is_file()}


class Dashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build()
        cls.before = picture()
        server.EVERY = 3600
        importer.run()
        cls.app = TestClient(server.app, base_url="http://127.0.0.1")
        cls.app.__enter__()
        cls.now = cls.app.get("/api/now").json()
        cls.tickets = {t["id"]: t for t in cls.now["tickets"]}

    @classmethod
    def tearDownClass(cls):
        cls.app.__exit__(None, None, None)
        TMP.cleanup()

    def rows(self, query, *values):
        with psycopg.connect(config.database()) as db:
            return db.execute(query, values).fetchall()

    def story(self, tid):
        return self.app.get("/api/tickets/" + tid).json()

    def test_states(self):
        self.assertEqual(
            {k: v["state"] for k, v in self.tickets.items()},
            {
                "C-001": "sent back",
                "C-002": "done",
                "C-003": "not started",
                "K-004": "not started",
                "C-004": "running",
            },
        )
        self.assertEqual((self.tickets["C-001"]["reviews"], self.tickets["C-001"]["sent_back"]), (2, 2))

    def test_findings_are_only_what_was_asked(self):
        first, second = [a for a in self.story("C-001")["attempts"]]
        self.assertEqual(
            [f["summary"] for f in first["findings"]], ["Fix the reply. It is late.", "Add a test."]
        )
        self.assertEqual(self.story("C-001")["repeats"], [{"topic": "late reply", "reviews": 2}])
        transcript = next(a for a in self.story("C-002")["attempts"] if a["findings"])
        self.assertEqual([f["summary"] for f in transcript["findings"]], ["Only this."])

    def test_checks(self):
        failed = [a["failed"] for a in self.story("C-002")["attempts"] if a["failed"]]
        self.assertEqual(failed, [[{"suite": "tools/b.py", "reason": "timed out after 60 s"}]])

    def test_a_check_that_only_sums_up_the_others_is_left_out(self):
        said = [
            (n, suite, passed)
            for n in range(6)
            for suite, passed in (("gate", False), ("a", n > 2), ("b", n < 3))
        ]
        with psycopg.connect(config.database(), row_factory=psycopg.rows.dict_row) as db:
            db.execute(
                "CREATE TEMP TABLE check_results (attempt_id int, suite text, passed bool, seconds real, reason text)"
            )
            db.cursor().executemany("INSERT INTO check_results VALUES (%s, %s, %s)", said)
            db.execute(
                "CREATE TEMP TABLE attempts AS SELECT n AS id, current_date AS day FROM generate_series(0, 5) n"
            )
            span = {"days": 7, "today": dt.date.today()}
            text = (config.PACKAGE / "sql/patterns_checks.sql").read_text(encoding="utf-8")
            found = {r["suite"]: r["failures"] for r in db.execute(text, span).fetchall()}
            self.assertEqual(found, {"a": 3, "b": 3})
            db.execute(
                "DELETE FROM check_results WHERE suite = 'b'"
            )  # two that fail together can both be real
            self.assertIn("gate", {r["suite"] for r in db.execute(text, span).fetchall()})
            db.rollback()

    def test_tokens(self):
        self.assertEqual(
            self.rows(
                "SELECT sum(new_input), sum(reused_input), sum(output) FROM session_days WHERE session_id = 's-a'"
            ),
            [(150, 90, 15)],
        )
        self.assertEqual(
            self.rows(
                "SELECT sum(new_input), sum(reused_input), sum(output) FROM session_days WHERE session_id = 'claude:s1'"
            ),
            [(50, 10, 9)],
        )  # m1 is logged twice, counted once

    def test_sessions_are_matched_or_left_open(self):
        self.assertEqual(
            dict(self.rows("SELECT id, ticket_id FROM sessions")),
            {"s-a": "C-004", "s-b": None, "claude:s1": "C-001"},
        )  # K-004 has the same number but no work; another project is left out
        self.assertEqual([(a["agent"], a["ticket_id"]) for a in self.now["agents"]], [("worker004", "C-004")])

    def test_what_was_said_is_never_stored(self):
        for (table,) in self.rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"):
            self.assertNotIn("SECRET", str(self.rows(f'SELECT * FROM "{table}"')))

    def test_note_under_a_heading(self):
        path = REPO / "STATE.md"
        old, at = path.read_bytes(), path.stat().st_mtime_ns
        try:
            path.write_text(
                "# State\n\nWave: Two\n\n### Newest\n\n**Status** Better\n\n### Older\n**Status** Old\n"
            )
            importer.run()
            note = self.app.get("/api/now").json()["note"]
            self.assertEqual((note["Status"], note["Wave"], "Blockers" in note), ("Better", "Two", False))
        finally:
            path.write_bytes(old)
            os.utime(path, ns=(at, at))
            importer.run()

    def test_note(self):
        self.assertEqual((self.now["note"]["Blockers"], self.now["note"]["Wave"]), ("Await owner.", "One"))

    def test_import_again_changes_nothing_here_or_there(self):
        self.assertEqual(importer.run()[0], 0)
        self.assertEqual(picture(), self.before)

    def test_growing_log_is_read_on(self):
        log = ROOT / "codex/2026/b.jsonl"
        old = log.read_bytes()
        more = lines(total(stamp(1), 10, 2, 3)).encode()
        with open(log, "ab") as f:
            f.write(more[:40])
        importer.run()
        self.assertEqual(
            self.rows("SELECT sum(new_input) FROM session_days WHERE session_id = 's-b'"), [(7,)]
        )  # half a line waits
        with open(log, "ab") as f:
            f.write(more[40:])
        importer.run()
        self.assertEqual(
            self.rows("SELECT sum(new_input), sum(output) FROM session_days WHERE session_id = 's-b'"),
            [(10, 3)],
        )
        log.write_bytes(old)
        importer.run()
        self.assertEqual(
            self.rows("SELECT sum(new_input) FROM session_days WHERE session_id = 's-b'"), [(7,)]
        )

    def test_labels(self):
        finding = self.story("C-001")["attempts"][0]["findings"][0]["id"]

        def put(**a):
            return self.app.put(
                "/api/labels",
                json={"finding_id": finding, "cause": "scope"} | a,
                headers={"x-dashboard": "1"},
            )

        self.assertEqual(
            self.app.put("/api/labels", json={"finding_id": finding, "cause": "scope"}).status_code, 403
        )
        self.assertEqual(
            (put(cause="nonsense").status_code, put(finding_id="none").status_code, put().status_code),
            (422, 404, 200),
        )
        importer.run()
        got = self.story("C-001")["attempts"][0]["findings"][0]
        self.assertEqual((got["cause"], got["yours"]), ("scope", True))
        self.assertEqual(json.loads((config.DATA / "your-labels.json").read_text()), {finding: "scope"})
        put(cause=None)
        self.assertFalse(self.story("C-001")["attempts"][0]["findings"][0]["yours"])

    def test_failed_import_keeps_the_last_good_one(self):
        tickets = REPO / "docs/tickets"
        tickets.rename(REPO / "docs/away")
        try:
            with self.assertRaises(RuntimeError):
                importer.run()
        finally:
            (REPO / "docs/away").rename(tickets)
        self.assertEqual(len(self.app.get("/api/now").json()["tickets"]), 5)

    def test_deleted_log_keeps_its_tokens(self):
        log = ROOT / "codex/2026/b.jsonl"
        old = log.read_bytes()
        log.unlink()
        try:
            importer.run()
            self.assertEqual(
                self.rows("SELECT sum(new_input) FROM session_days WHERE session_id = 's-b'"), [(7,)]
            )
        finally:
            log.write_bytes(old)
            importer.run()

    def test_finished_agent_is_not_at_work(self):
        log = ROOT / "codex/2026/a.jsonl"
        old = log.read_bytes()
        try:
            for kind, count in (("task_complete", 0), ("task_started", 1)):
                with open(log, "ab") as f:
                    f.write(
                        lines(
                            {"timestamp": stamp(1), "type": "event_msg", "payload": {"type": kind}}
                        ).encode()
                    )
                importer.run()
                self.assertEqual(len(self.app.get("/api/now").json()["agents"]), count, kind)
        finally:
            log.write_bytes(old)
            importer.run()

    def test_reviews_written_in_the_ticket(self):
        path = REPO / "docs/tickets/C-003-x.md"
        old, at = path.read_bytes(), path.stat().st_mtime_ns
        day = (NOW.astimezone() - dt.timedelta(days=1)).date()
        heads = "\n\n".join(
            h % day
            for h in (
                "### Review (codex-review, %s)\n\nchanges needed\n- Fix it.",
                "### Review (codex-review, %s) \u2014 Round 2 code\n\n**Approve code.** Good.",
                "### Review round 3 (claude, %s)\n\n**Verdict:** approve",
                "**Review (codex-review, %s)** approve 123abc.",
                "### Answer to the first review (claude, %s)\n\napprove",
                "### Review (codex, %s), round 4 handoff\n\napprove",
            )
        )
        try:
            path.write_bytes(old + ("\n" + heads).encode())
            importer.run()
            found = self.story("C-003")["attempts"]
            self.assertEqual(
                [a["outcome"] for a in found], ["changes needed", "approved", "approved", "approved"]
            )
            finding = found[0]["findings"][0]["id"]
            path.write_bytes(
                old
                + (
                    f"\n### Review (claude, {day})\n\nchanges needed\n- Something earlier.\n\n" + heads
                ).encode()
            )
            importer.run()
            self.assertEqual(
                {f["id"]: f["summary"] for a in self.story("C-003")["attempts"] for f in a["findings"]}[
                    finding
                ],
                "Fix it.",
            )  # an added review does not move the others' reasons
        finally:
            path.write_bytes(old)
            os.utime(path, ns=(at, at))
            importer.run()

    def test_reviews_written_in_other_ways(self):
        """How C-139 and the first tickets write them: a reviewer of several words, the verdict in the heading, two reviews under one heading."""
        path = REPO / "docs/tickets/C-003-x.md"
        old, at = path.read_bytes(), path.stat().st_mtime_ns
        day = (NOW.astimezone() - dt.timedelta(days=1)).date()
        heads = "\n\n".join(
            h % day
            for h in (
                "**Review (Claude Opus, %s): changes needed.** One fault.",
                "**Review round 2 (Claude Opus, %s): approve, with follow-ups.** The four changes are in, and the Handoff is filled.",
                "**Review (codex-review, %s), round 3** \u2014 approve.",
                "**Review (codex independent reviewer, %s)**\n\napprove\n\nIt holds.",
                "### Review (Opus subagent, for claude-review, %s)\n\nchanges needed\n\n- [finding:cut-short] Cut too short.",
                "### Second and third review (Opus subagent, for claude-review, %s)\n\nchanges needed, twice\n\n- [finding:cut-short] Again.",
                "**Visual review (claude, %s): changes needed.** Too dark.",
                "**Review (codex, %s), round 4 handoff** approve",
            )
        )
        try:
            path.write_bytes(old + ("\n" + heads).encode())
            importer.run()
            found = self.story("C-003")
            self.assertEqual(
                [a["outcome"] for a in found["attempts"]],
                [
                    "changes needed",
                    "approved",
                    "approved",
                    "approved",
                    "changes needed",
                    "changes needed",
                    "changes needed",
                ],
            )
            self.assertEqual(
                [[f["name"] for f in a["findings"]] for a in found["attempts"]][4:],
                [["cut-short"], ["cut-short"], []],
            )
            self.assertEqual((found["ticket"]["reviews"], found["ticket"]["sent_back"]), (7, 4))
        finally:
            path.write_bytes(old)
            os.utime(path, ns=(at, at))
            importer.run()

    def test_two_rounds_that_end_with_the_same_words(self):
        """Both count. A mistyped date costs only that review, and a broken git only the commits."""
        path = REPO / "docs/tickets/C-003-x.md"
        old, at = path.read_bytes(), path.stat().st_mtime_ns
        day = (NOW.astimezone() - dt.timedelta(days=1)).date()
        head = REPO / ".git/HEAD"
        kept = head.read_bytes()
        try:
            path.write_bytes(
                old
                + (
                    f"\n**Review (codex, {day})** approve.\n\n**Review (codex, {day})** approve.\n\n**Review (codex, 2026-13-45)** approve.\n"
                ).encode()
            )
            head.write_bytes(b"broken")
            importer.run()
            self.assertEqual(
                [a["outcome"] for a in self.story("C-003")["attempts"]], ["approved", "approved"]
            )
            self.assertEqual(self.story("C-001")["commits"], [])
        finally:
            head.write_bytes(kept)
            path.write_bytes(old)
            os.utime(path, ns=(at, at))
            importer.run()

    def test_a_written_review_by_someone_else_is_not_the_one_on_file(self):
        path = next((REPO / "docs/tickets").glob("C-001-*.md"))
        old, at = path.read_bytes(), path.stat().st_mtime_ns
        before = self.story("C-001")

        def count():
            return self.story("C-001")["ticket"]["reviews"]

        filed = next(
            a
            for a in before["attempts"]
            if a["role"] == "review" and a["outcome"] == "changes needed" and "codex" in a["actor"]
        )
        try:
            for who, more in (("codex-review", 0), ("Opus subagent, for claude-review", 1)):
                path.write_bytes(
                    old
                    + (
                        "\n### Review ({}, {})\n\nchanges needed\n\n- Something.\n".format(who, filed["day"])
                    ).encode()
                )
                importer.run()
                self.assertEqual(count(), before["ticket"]["reviews"] + more, who)
        finally:
            path.write_bytes(old)
            os.utime(path, ns=(at, at))
            importer.run()

    def test_a_loop_keeps_only_its_last_reviewer(self):
        path = next((REPO / "docs/tickets").glob("C-002-*.md"))
        old, at = path.read_bytes(), path.stat().st_mtime_ns

        def reviews():
            return [
                (a["actor"], a["outcome"])
                for a in self.story("C-002")["attempts"]
                if a["role"] == "review" and a["outcome"]
            ]

        before = reviews()
        day = (NOW - dt.timedelta(minutes=44)).astimezone().date()
        self.assertIn(("claude", "changes needed"), before)
        try:
            path.write_bytes(
                old + (f"\n### Review (codex, {day})\n\nchanges needed\n\n- Only this.\n").encode()
            )
            importer.run()
            self.assertEqual(
                reviews(), [("codex", o) if o == "changes needed" else (a, o) for a, o in before]
            )
        finally:
            path.write_bytes(old)
            os.utime(path, ns=(at, at))
            importer.run()

    def test_an_approval_stays_last(self):
        """The approval has an exact time, the reviews written above it only a day: they still came first."""
        path = REPO / "docs/tickets/C-003-x.md"
        old, at = path.read_bytes(), path.stat().st_mtime_ns
        folder = REPO / "Saved/agent_reviews/C-003/1"
        day = (NOW - dt.timedelta(minutes=50)).astimezone().date()
        try:
            write(folder / "request.json", "{}", 54)
            write(
                folder / "verdict.json", json.dumps({"verdict": "approve", "reviewer": "claude-review"}), 50
            )
            path.write_bytes(
                old
                + (
                    f"\n### Second and third review (Opus subagent, for claude-review, {day})\n\nchanges needed, twice\n\n- More.\n\n### Fourth review (Opus subagent, for claude-review, {day})\n\napprove\n"
                ).encode()
            )
            importer.run()
            self.assertEqual(
                [a["outcome"] for a in self.story("C-003")["attempts"]],
                ["changes needed", "changes needed", "approved"],
            )
        finally:
            path.write_bytes(old)
            os.utime(path, ns=(at, at))
            [f.unlink() for f in folder.iterdir()]
            folder.rmdir()
            folder.parent.rmdir()
            importer.run()

    def test_attention(self):
        def alerts():
            return {a["key"]: a for a in self.app.get("/api/now").json()["attention"]}

        def hide(key, level):
            return self.app.put(
                "/api/hidden", json={"key": key, "level": level}, headers={"x-dashboard": "1"}
            )

        second = alerts()["loop:C-001"]  # sent back only twice, but for the same problem
        self.assertEqual((second["level"], second["detail"], second["amount"]), (2, "late reply", 2))
        job = REPO / "Saved/agent_jobs/C-001-codex-20260103T000000Z"
        third = write(job / "result.txt", "changes needed\n- [finding:late-reply] Late again.\n", 50)
        write(job / "prompt.txt", "go", 55)
        try:
            importer.run()
            got = alerts()["loop:C-001"]
            self.assertEqual((got["level"], got["detail"], got["amount"]), (3, "late reply", 3))
            self.assertEqual(hide("loop:C-001", 3).status_code, 200)
            self.assertNotIn("loop:C-001", alerts())
            self.assertEqual(self.app.get("/api/now").json()["hidden"], 1)
            hide("loop:C-001", 2)
            self.assertIn("loop:C-001", alerts())  # it got worse than when it was hidden
            third.write_text("approved\n")
            at = (NOW - dt.timedelta(hours=3)).timestamp()
            [os.utime(p, (at + 9999, at + 9999)) for p in job.iterdir()]
            importer.run()
            self.assertNotIn("loop:C-001", alerts())
        finally:
            for p in job.iterdir():
                p.unlink()
            job.rmdir()
            self.app.delete("/api/hidden", headers={"x-dashboard": "1"})
            importer.run()

    def test_what_happened_while_away(self):
        def put(**what):
            return self.app.put("/api/visit", json=what, headers={"x-dashboard": "1"}).status_code

        def away():
            return self.app.get("/api/now").json()["away"]

        def leave(hours):
            old = visits.kept()
            old["seen"]["at"] -= int(hours * 3600)
            visits.FILE.write_text(json.dumps(old))
            return old["seen"]["at"]

        job = REPO / "Saved/agent_jobs/C-001-codex-20260103T000000Z"
        log = ROOT / "codex/2026/night.jsonl"
        paths = [REPO / (f"docs/tickets/{t}-x.md") for t in ("C-003", "K-004")]
        kept = [(p, p.read_bytes(), p.stat().st_mtime_ns) for p in paths]
        head = subprocess.run(
            ["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True
        ).stdout.strip()
        try:
            self.assertEqual(
                (self.app.put("/api/visit", json={}).status_code, visits.kept(), away()), (403, None, None)
            )
            self.assertEqual((put(), away()), (200, None))  # the very first visit
            leave(9)
            self.assertEqual((away(), put(), away()), (None, 200, None))  # a night in which nothing happened
            importer.run()
            put()
            leave(0)  # settled: from here on nothing of this visit is told
            paths[0].write_text("# C-003 Nobody began\n\n- **Status:** blocked: needs owner (which?)\n")
            paths[1].write_text("# K-004 Twin\n\n- **Status:** in progress\n")
            git("commit", "-qm", "[C-004] Merge", "--allow-empty")
            write(job / "prompt.txt", "go", 55)
            write(job / "result.txt", "changes needed\n- Late again.\n", 50)
            write(log, lines(meta("s-n", stamp(9), REPO, "x"), total(stamp(8), 70, 0, 1)))
            importer.run()
            asks = next(a for a in self.app.get("/api/now").json()["attention"] if a["about"] == "C-003")
            self.assertEqual((asks["kind"], asks["detail"]), ("owner", "which?"))
            self.assertIsNone(away())
            leave(1.9)
            self.assertIsNone(away())
            since = leave(0.2)
            night = {
                "since": since,
                "tokens": 70,
                "waiting": ["C-003"],
                "merged": ["C-004"],
                "sent_back": ["C-001"],
                "started": ["K-004"],
            }
            self.assertEqual(away(), night)
            self.assertEqual([put(), away(), put(), away()], [200, night, 200, night])
            leave(1)
            importer.run()
            self.assertEqual((put(), away()), (200, night))  # it stays until it is read
            with open(log, "a") as f:
                f.write(lines(total(stamp(7), 90, 0, 1)))
            paths[0].write_text("# C-003 Nobody began\n\n- **Status:** in progress\n")
            importer.run()
            self.assertEqual(
                (put(), away()), (200, night | {"waiting": []})
            )  # what happens during the visit is not added, and an answered question is gone
            leave(5)
            self.assertEqual(
                (away()["since"], away()["merged"], put(), away()["merged"]),
                (since, ["C-004"], 200, ["C-004"]),
            )  # away again without having read it: it goes on
            self.assertEqual((put(seen=True), away(), put(), away()), (200, None, 200, None))
            leave(3)
            self.assertIsNone(away())
            visits.FILE.write_text("{")
            self.assertEqual((away(), put(), away()), (None, 200, None))
        finally:
            for p in job.glob("*"):
                p.unlink()
            if job.exists():
                job.rmdir()
            for p, old, at in kept:
                p.write_bytes(old)
                os.utime(p, ns=(at, at))
            git("reset", "-q", "--soft", head)
            log.unlink(missing_ok=True)
            visits.FILE.unlink(missing_ok=True)
            with psycopg.connect(config.database()) as db:
                db.execute("DELETE FROM log_positions WHERE path = %s", (str(log),))
            importer.run()

    def test_a_ticket_is_told_once(self):
        def see(tokens=0, **t):
            return {
                "imported": 0,
                "tokens": tokens,
                "tickets": {k: list(v) for k, v in t.items()},
            }

        def told(a, b):
            return {k: v for k, v in (visits.news({"seen": a | {"at": 0}}, b, 9999) or {}).items() if v}

        self.assertEqual(
            told(
                see(A=("not started", 0, 0)),
                see(A=("done", 5, 2), B=("not started", 0, 0), C=("running", 0, 0)),
            ),
            {"merged": ["A"], "started": ["C"]},
        )
        self.assertEqual(
            told(
                see(A=("needs you", 0, 1), B=("sent back", 0, 1)),
                see(A=("needs you", 0, 1), B=("needs you", 0, 2)),
            ),
            {"waiting": ["B"]},
        )
        self.assertEqual(told(see(9), see(4)), {})
        self.assertEqual(told(see(A=("quiet", 0, 0)), see(3, A=("in progress", 0, 0))), {"tokens": 3})
        old = {"seen": see() | {"at": 100}}
        self.assertEqual(
            visits.news(old, see(A=("done", 50, 0), B=("done", 150, 0)), 9999)["merged"], ["B"]
        )  # A was there before this app could see it
        left = {"seen": see(A=("done", 5, 0, 0), B=("sent back", 0, 1, 50)) | {"at": 100}}
        self.assertEqual(
            visits.news(left, see(A=("done", 5, 1, 40), B=("sent back", 0, 2, 150)), 9999)["sent_back"], ["B"]
        )  # A's old review was only found now

    def test_usage_left(self):
        resets = (NOW + dt.timedelta(days=4)).timestamp()
        log = ROOT / "codex/2026/limits.jsonl"
        other = ROOT / "claude/x-Game/hit.jsonl"

        def step(minutes, percent, new):
            r = total(stamp(minutes), new, 0, 1)
            r["payload"]["rate_limits"] = {
                "primary": {"used_percent": percent, "window_minutes": 10080, "resets_at": resets + new % 3},
                "secondary": None,
            }
            return r

        def now():
            return self.app.get("/api/now").json()

        def limits():
            return {x["tool"]: x for x in now()["limits"]}

        self.assertEqual(limits(), {})
        try:
            write(
                log,
                lines(
                    meta("s-l", stamp(4000), ROOT / "Other", "x"),
                    step(3000, 10, 1),
                    step(1500, 40, 2),
                    step(1400, 42, 3),
                    step(5, 70, 4),
                    step(1, 70, 5),
                ),
            )  # another project's session: the limit is the account's
            write(
                other,
                lines(
                    said(stamp(30), "m9", 1, 1, REPO),
                    {
                        "type": "assistant",
                        "timestamp": stamp(20),
                        "cwd": str(REPO),
                        "message": {},
                        "quotaLimits": {
                            "status": "rejected",
                            "rateLimitType": "five_hour",
                            "resetsAt": (NOW + dt.timedelta(hours=1)).timestamp(),
                        },
                    },
                ),
            )
            importer.run()
            got = limits()
            self.assertEqual(
                (
                    got["codex"]["used"],
                    got["codex"]["minutes"],
                    got["claude"]["used"],
                    got["claude"]["minutes"],
                ),
                (70, 10080, 100, 300),
            )
            hours = (dt.datetime.fromisoformat(got["codex"]["runs_out"]) - NOW).total_seconds() / 3600
            self.assertAlmostEqual(hours, 24, delta=0.2)  # 30 percent in a day, 30 are left
            self.assertEqual(self.rows("SELECT count(*) FROM limits WHERE tool = 'codex'"), [(4,)])
            self.assertEqual(
                {a["title"]: (a["level"], a["detail"]) for a in now()["attention"] if a["kind"] == "limit"},
                {"codex": (1, "early"), "claude": (3, "out")},
            )
            self.assertEqual(importer.run()[0], 0)
        finally:
            log.unlink(missing_ok=True)
            other.unlink(missing_ok=True)
            with psycopg.connect(config.database()) as db:
                db.execute(
                    "DELETE FROM log_positions WHERE path LIKE '%limits.jsonl' OR path LIKE '%hit.jsonl'"
                )
            importer.run()

    def test_the_folder_used_tells_the_ticket(self):
        def call(text):
            return {
                "timestamp": stamp(20),
                "type": "response_item",
                "payload": {"type": "function_call", "arguments": json.dumps({"command": text})},
            }

        wt = "cd C:\\\\x\\Game-wt\\%s; SECRET"
        files = {}

        def put(name, *rows):
            return files.setdefault(write(ROOT / name, lines(*rows)), 1)

        def parts(sid):
            return {
                t: n
                for t, n in self.rows(
                    "SELECT place, sum(new_input)::int FROM session_days WHERE session_id = %s GROUP BY 1",
                    sid,
                )
            }

        app = meta("s-main", stamp(30), REPO, "")
        app["payload"]["source"] = "app"
        before = self.rows("SELECT sum(new_input) FROM session_days")[0][0]
        try:
            put(
                "codex/2026/f1.jsonl",
                meta("s-f1", stamp(30), REPO, "lamps"),
                *[call(wt % "C-001")] * 5,
                call("../Game-wt/C-003/a.py"),
                total(stamp(19), 40, 0, 1),
            )
            put(
                "codex/2026/f2.jsonl",
                meta("s-f2", stamp(30), REPO, "mixed"),
                call(wt % "C-001"),
                total(stamp(19), 40, 0, 1),
                call(wt % "C-003"),
                total(stamp(18), 45, 0, 1),
            )
            put(
                "codex/2026/f5.jsonl",
                meta("s-f5", stamp(9), REPO, "roof"),
                *[call("../Game-wt/C-001/x")] * 6,
                call("../Game-wt/School-roof/x"),
                total(stamp(1), 6, 0, 1),
            )
            put(
                "codex/2026/f6.jsonl",
                meta("s-f6", stamp(30), REPO, "red"),
                call("../Game-wt/C-003-red/x"),
                total(stamp(19), 7, 0, 1),
            )
            put(
                "codex/2026/f3.jsonl",
                meta("s-f3", stamp(30), REPO, "reader"),
                call("cat docs/tickets/C-003-x.md"),
                total(stamp(19), 3, 0, 1),
            )
            put(
                "codex/2026/f4.jsonl",
                app,
                total(stamp(29), 10, 0, 1),
                call("../Game-wt/C-001"),
                total(stamp(28), 30, 0, 1),
                *[call("ls")] * 10,
                total(stamp(27), 37, 0, 1),
                call("Game-wt/C-001 Game-wt/C-003"),
                total(stamp(26), 38, 0, 1),
                call("Game-wt/X-999"),
                total(stamp(25), 40, 0, 1),
            )
            put(
                "claude/x-Game/s9/subagents/agent-1.jsonl",
                said(stamp(20), "m1", 5, 1, REPO)
                | {
                    "message": said(stamp(20), "m1", 5, 1, REPO)["message"]
                    | {"content": [{"type": "tool_use", "input": {"file": "Game-wt/C-001/a.py"}}]}
                },
            )
            put("claude/x-Game/s9/subagents/agent-1.meta.json", {"description": "Review the lamps"})
            importer.run()
            self.assertEqual(
                {
                    r[0]: r[1:]
                    for r in self.rows(
                        "SELECT id, ticket_id, work FROM sessions WHERE id LIKE 's-f%%' OR id LIKE 's-m%%' OR agent = 'Review the lamps'"
                    )
                },
                {
                    "s-f1": ("C-001", "build"),
                    "s-f2": (None, "unknown"),
                    "s-f3": ("C-003", "build"),
                    "s-f5": (None, "build"),
                    "s-f6": ("C-003", "build"),
                    "s-main": (None, "coordinate"),
                    "claude:agent-1": ("C-001", "review"),
                },
            )
            self.assertEqual(
                (parts("s-f1"), parts("s-f2"), parts("s-main")),
                ({"": 40}, {"C-001": 40, "C-003": 5}, {"": 18, "C-001": 20, "X-999": 2}),
            )  # ten commands without the folder end it, two folders at once are nobody's
            self.assertEqual(
                self.rows("SELECT sum(new_input) FROM session_days")[0][0],
                before + 40 + 45 + 3 + 40 + 5 + 6 + 7,
            )
            self.assertEqual(importer.run()[0], 0)
            self.test_what_was_said_is_never_stored()
            self.assertEqual(
                {(t["work"], t["new_input"]) for t in self.story("C-003")["tokens"]},
                {("build", 10), ("unknown", 5)},
            )
            self.assertEqual(
                {f["folder"]: f["new_input"] for f in self.app.get("/api/costs").json()["folders"]},
                {"School-roof": 6, "X-999": 2},
            )
            self.assertEqual(
                [(u["name"], u["agents"]) for u in self.app.get("/api/now").json()["untracked"]],
                [("School", ["roof"])],
            )
            self.assertIn(
                ("roof", "School-roof"),
                {(a["agent"], a["folder"]) for a in self.app.get("/api/now").json()["agents"]},
            )
        finally:
            for f in files:
                f.unlink()
            with psycopg.connect(config.database()) as db:
                db.execute(
                    "DELETE FROM log_positions WHERE path LIKE '%f_.jsonl' OR path LIKE '%agent-1.jsonl'"
                )
            importer.run()

    def test_headings_name_the_work(self):
        names = words.headings(
            "# State\n\n### US-05 · New lamps. Q3 pending\n\nUS-06 · Not a heading\n### US-05 · Old lamps\n### US-02 through US-04 · Night 2026-12-26\n### US-07 and US-09 · Paper birds ready for owner review\n### US-08 · Stop for owner review 2026-12-26\n### US-10 notes · Other\n### C-138 server merged\n"
        )
        self.assertEqual(
            names,
            {
                "US05": "New lamps",
                "US02": "Night",
                "US03": "Night",
                "US04": "Night",
                "US07": "Paper birds",
                "US09": "Paper birds",
            },
        )
        self.assertEqual(
            [words.called(f, names) for f in ("US04-lamps", "US-04-lamps", "US04", "US05-a-b")],
            ["Night"] * 3 + ["New lamps"],
        )
        for folder in (
            "US045-lamps",
            "US4-lamps",
            "US04b-lamps",
            "US04_lamps",
            "BUS04-lamps",
            "us04-lamps",
            "USBay-lamps",
            "US08-x",
            "US10-x",
            "C138-audit",
            "old-US04",
        ):
            self.assertIsNone(words.called(folder, names), folder)

    def test_work_that_only_its_commits_tell_of(self):
        """The agent that git answered made the commit: what it did since its last one was for it, and so was a helper."""

        def event(minutes, **payload):
            return {"timestamp": stamp(minutes), "type": "response_item", "payload": payload}

        def turn(minutes, kind):
            return {"timestamp": stamp(minutes), "type": "event_msg", "payload": {"type": kind}}

        def commit(minutes, key, subject):
            git("commit", "-qm", subject, "--allow-empty")
            sha = subprocess.run(
                ["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"], capture_output=True, text=True
            ).stdout.strip()
            return [
                event(minutes, type="function_call", name="x", call_id=key, arguments='{"cmd":"sh save.sh"}'),
                event(
                    minutes, type="function_call_output", call_id=key, output=f"ok\n[main {sha}] {subject}\n"
                ),
            ]

        head = subprocess.run(
            ["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True
        ).stdout.strip()
        files, state = [], REPO / "STATE.md"
        known, at = state.read_bytes(), state.stat().st_mtime_ns
        try:
            main = meta("s-m", stamp(100), REPO, "")
            main["payload"]["source"] = "vscode"
            files = [
                write(
                    ROOT / "codex/2026/m1.jsonl",
                    lines(
                        main,
                        turn(100, "task_started"),
                        total(stamp(95), 30, 0, 1),
                        *commit(90, "k1", "[US-07] Warm the lamps"),
                        total(stamp(85), 50, 0, 1),
                        *commit(80, "k2", "Tidy up"),
                        total(stamp(75), 57, 0, 1),
                        *commit(70, "k3", "[US-08] Lay the paths"),
                        total(stamp(65), 60, 0, 1),
                        turn(60, "task_complete"),
                    ),
                )
            ]
            helper = meta("s-h", stamp(75), REPO, "paths")
            helper["payload"]["source"]["subagent"]["thread_spawn"]["parent_thread_id"] = "s-m"
            files.append(write(ROOT / "codex/2026/m2.jsonl", lines(helper, total(stamp(74), 5, 0, 1))))
            state.write_bytes(known + b"\n### US-07 - Lamps\n")
            importer.run()
            lamps, paths = self.story("US-07"), self.story("US-08")
            self.assertEqual(
                [lamps["ticket"][k] for k in ("title", "state", "only_commits", "assigned")],
                ["Lamps", "done", True, "codex"],
            )
            self.assertEqual(
                (lamps["ticket"]["about"], paths["ticket"]["title"]), ("Warm the lamps", "Lay the paths")
            )
            self.assertEqual(sum(t["seconds"] for t in lamps["time"]), 600)
            self.assertEqual(
                sum(t["seconds"] for t in paths["time"]), 600, "not what went into the other one"
            )
            self.assertEqual([sum(t["new_input"] for t in s["tokens"]) for s in (lamps, paths)], [30, 7 + 5])
            self.assertEqual(
                self.rows("SELECT place, new_input FROM session_days WHERE session_id = 's-m' ORDER BY 1"),
                [("", 23), ("US-07", 30), ("US-08", 7)],
            )
            self.assertEqual(self.rows("SELECT ticket_id FROM sessions WHERE id = 's-h'"), [("US-08",)])
            self.assertFalse(self.story("C-002")["ticket"]["only_commits"])
            git("checkout", "-q", "--detach", head)
            importer.run()
            self.assertEqual(
                self.story("US-07")["ticket"]["state"], "in progress", "not in the main folder yet"
            )
            git("checkout", "-q", "-")
        finally:
            for f in files:
                f.unlink()
            state.write_bytes(known)
            os.utime(state, ns=(at, at))
            git("reset", "-q", "--soft", head)
            with psycopg.connect(config.database()) as db:
                db.execute("DELETE FROM log_positions WHERE path = ANY(%s)", ([str(f) for f in files],))
            subprocess.run(["git", "-C", str(REPO), "reflog", "expire", "--expire=now", "--all"], check=True)
            importer.run()

    def test_a_review_that_left_only_its_output(self):
        path, job = REPO / "docs/tickets/C-003-x.md", REPO / "Saved/agent_jobs/C-003-claude-review-1"
        old, at = path.read_bytes(), path.stat().st_mtime_ns
        try:
            write(job / "prompt.txt", "go", 9)
            importer.run()
            self.assertEqual(self.story("C-003")["ticket"]["running_role"], "review")
            write(job / "output.txt", "Warning: sign in again.\napprove\n\nI wrote it into the ticket.", 2)
            importer.run()
            story = self.story("C-003")
            self.assertEqual((story["ticket"]["running_role"], len(story["attempts"])), (None, 1))
            day = (NOW - dt.timedelta(minutes=2)).astimezone().date()
            path.write_bytes(old + f"\n### Review (claude-review, {day})\n\n**approve**\n".encode())
            importer.run()
            found = self.story("C-003")["attempts"]
            self.assertEqual([(a["outcome"], a["day_only"]) for a in found], [("approved", False)])
            self.assertEqual(dt.datetime.fromisoformat(found[0]["ended_at"]), NOW - dt.timedelta(minutes=2))
        finally:
            for f in job.glob("*"):
                f.unlink()
            job.rmdir()
            path.write_bytes(old)
            os.utime(path, ns=(at, at))
            importer.run()

    def test_a_review_that_a_loop_started_counts_once(self):
        jobs = REPO / "Saved/agent_jobs"
        run, loop = jobs / "C-003-claude-sub-1", jobs / "C-003-codex-1"
        try:
            write(run / "prompt.txt", "go", 29)
            write(run / "output.txt", "Warning: sign in again.\nIt is in the ticket.", 22)
            write(loop / "loop.json", '{"worker": "codex", "reviewer": "claude-review"}', 29)
            write(loop / "round-2-reviewer-result.txt", "green\nI approve the code and tests.", 22)
            importer.run()
            found = self.story("C-003")["attempts"]
            self.assertEqual([(a["role"], a["outcome"]) for a in found], [("review", "approved")])
            self.assertEqual(
                dt.datetime.fromisoformat(found[0]["started_at"]), NOW - dt.timedelta(minutes=29)
            )
            write(loop / "round-2-reviewer-result.txt", "approve", 25)
            importer.run()
            self.assertEqual(len(self.story("C-003")["attempts"]), 2, "another time, another review")
        finally:
            for job in (run, loop):
                for f in job.glob("*"):
                    f.unlink()
                job.rmdir()
            importer.run()

    def test_work_without_a_ticket_has_a_name(self):
        path = REPO / "STATE.md"
        old, at = path.read_bytes(), path.stat().st_mtime_ns
        logs = []

        def use(folder):
            return {
                "timestamp": stamp(20),
                "type": "response_item",
                "payload": {
                    "type": "function_call",
                    "arguments": json.dumps({"command": f"../Game-wt/{folder}/x"}),
                },
            }

        def look(state):
            path.write_text(old.decode() + state, encoding="utf-8")
            importer.run()
            live.floor.__init__()
            return (
                {
                    f["folder"]: (f["name"], f["folders"], f["new_input"])
                    for f in self.app.get("/api/costs").json()["folders"]
                },
                {
                    lane["name"]: lane["about"]
                    for lane in self.app.get("/api/live").json()["lanes"]
                    if lane["name"] in ("Lamps", "Paths", "Near")
                },
            )

        try:
            for n, (agent, folder) in enumerate(
                (("lamps", "US04-lamps"), ("paths", "US04-paths"), ("near", "US045-near"))
            ):
                logs.append(
                    write(
                        ROOT / ("codex/2026/n%d.jsonl" % n),
                        lines(
                            meta("s-n%d" % n, stamp(30), REPO, agent),
                            {
                                "timestamp": stamp(29),
                                "type": "event_msg",
                                "payload": {"type": "task_started"},
                            },
                            use(folder),
                            total(stamp(19), 10 + n, 0, 1),
                            {
                                "timestamp": stamp(18),
                                "type": "event_msg",
                                "payload": {"type": "task_complete"},
                            },
                        ),
                    )
                )
            near = {"US045-near": (None, 1, 12)}
            apart = {"US04-lamps": (None, 1, 10), "US04-paths": (None, 1, 11)} | near
            self.assertEqual(
                look("\n### US-02 through US-04 · Night\n"),
                ({"US04-lamps": ("Night", 2, 21)} | near, {"Lamps": "Night", "Paths": "Night", "Near": None}),
            )
            self.assertEqual(
                look("\n### US-04 · Day\n### US-02 through US-04 · Night\n"),
                ({"US04-lamps": ("Day", 2, 21)} | near, {"Lamps": "Day", "Paths": "Day", "Near": None}),
            )
            self.assertEqual(look(""), (apart, dict.fromkeys(("Lamps", "Paths", "Near"))))
        finally:
            for f in logs:
                f.unlink()
            with psycopg.connect(config.database()) as db:
                db.execute("DELETE FROM log_positions WHERE path = ANY(%s)", ([str(f) for f in logs],))
            path.write_bytes(old)
            os.utime(path, ns=(at, at))
            live.floor.__init__()
            importer.run()

    def test_whose_turn_it_is(self):
        log = ROOT / "codex/2026/main.jsonl"

        def stamp(minutes):  # by the real clock: the tests before this one took some minutes themselves
            at = dt.datetime.now(dt.UTC) - dt.timedelta(minutes=minutes)
            return at.isoformat(timespec="milliseconds").replace("+00:00", "Z")

        head = meta("s-m", stamp(50), REPO, "")
        head["payload"]["source"] = "app"
        over = {"timestamp": stamp(1), "type": "event_msg", "payload": {"type": "task_complete"}}
        try:
            for last, more, state in (
                (2, [], "working"),
                (2, [over], "working"),
                (5, [over], "yours"),
                (15, [], "silent"),
            ):
                write(log, lines(head, total(stamp(last), 5, 0, 1), *more))
                with psycopg.connect(config.database()) as db:
                    db.execute("DELETE FROM log_positions WHERE path = %s", (str(log),))
                importer.run()
                now = self.app.get("/api/now").json()
                self.assertEqual([(t["id"], t["state"]) for t in now["turns"]], [("s-m", state)])
                self.assertNotIn("codex", [a["agent"] for a in now["agents"]])
        finally:
            log.unlink()
            with psycopg.connect(config.database()) as db:
                db.execute("DELETE FROM log_positions WHERE path = %s", (str(log),))
            importer.run()

    def reading(self, name, rows, tool="codex"):
        """What the reader makes of one log, without the database."""
        path = write(ROOT / "loose" / name, lines(*rows))
        try:
            _, state, _ = logs.read_log(path, None, tool)
        finally:
            path.unlink()
        self.assertNotIn("unread", state)
        return state

    def test_what_a_codex_agent_did(self):
        def ago(s):
            return (NOW - dt.timedelta(seconds=s)).isoformat().replace("+00:00", "Z")

        def event(s, kind):
            return {"timestamp": ago(s), "type": "event_msg", "payload": {"type": kind}}

        def call(s, key, given, name="exec"):
            return {
                "timestamp": ago(s),
                "type": "response_item",
                "payload": {"type": "custom_tool_call", "call_id": key, "name": name, "input": given},
            }

        def back(s, key):
            return {
                "timestamp": ago(s),
                "type": "response_item",
                "payload": {"type": "custom_tool_call_output", "call_id": key},
            }

        def think(s):
            return {"timestamp": ago(s), "type": "response_item", "payload": {"type": "reasoning"}}

        s = self.reading(
            "w.jsonl",
            [
                meta("w", ago(900), REPO, "x"),
                event(900, "task_started"),
                think(860),
                call(800, "1", "*** Begin Patch\n*** Update File: a/b.py\nSECRET", "apply_patch"),
                back(799, "1"),
                call(780, "2", "python tools/check.py --secret SECRET"),
                back(700, "2"),
                call(690, "3", "ls"),
                back(689, "3"),
                call(680, "4", "{}", "wait_agent"),
                back(600, "4"),
                event(590, "task_complete"),
            ],
        )
        t = int(NOW.timestamp())
        self.assertEqual(
            [[t - a, t - b, k, n] for a, b, k, n, _ in s["acts"]],
            [
                [900, 860, "think", ""],
                [860, 799, "write", "b.py"],
                [799, 780, "think", ""],
                [780, 700, "run", "check.py"],
                [700, 680, "think", ""],
                [680, 600, "wait", ""],
                [600, 590, "think", ""],
            ],
        )
        self.assertEqual([[t - r[0], r[1], r[2]] for r in s["runs"]], [[780, 80, ["check.py"]]])
        self.assertNotIn("SECRET", str(s))
        self.assertEqual(activity.current(s, t), [])

    def test_a_long_command_is_followed(self):
        def ago(s):
            return (NOW - dt.timedelta(seconds=s)).isoformat().replace("+00:00", "Z")

        def call(s, key, given, name="exec"):
            return {
                "timestamp": ago(s),
                "type": "response_item",
                "payload": {"type": "custom_tool_call", "call_id": key, "name": name, "input": given},
            }

        def back(s, key, text=""):
            return {
                "timestamp": ago(s),
                "type": "response_item",
                "payload": {"type": "custom_tool_call_output", "call_id": key, "output": text},
            }

        s = self.reading(
            "l.jsonl",
            [
                meta("l", ago(900), REPO, "x"),
                call(800, "1", "python long.py"),
                back(790, "1", "Script running with cell ID 7"),
                call(700, "2", '{"cell_id":"7"}', "wait"),
                back(640, "2", "cell ID 7"),
                call(630, "3", '{"cell_id":"7"}', "wait"),
                back(500, "3", "done"),
                call(490, "4", "Get-Process UnrealEditor"),
                back(480, "4"),
            ],
        )
        self.assertEqual([r[1:3] for r in s["runs"]], [[300, ["long.py"]]])
        self.assertEqual([a[3] for a in s["acts"] if a[2] == "run"], ["long.py"] * 3 + [""])
        for command, name in (
            ("python -u tools/a.py", "a.py"),
            ("rg blender docs", ""),
            ("git diff tools/a.py tools/b.py", ""),
            (".venv/Scripts/python.exe tools/b.py", "b.py"),
            ("& 'C:/x/blender.exe' -b -P a", "Blender"),
            ("Get-Process UnrealEditor", ""),
            ("& 'C:/x/UnrealEditor-Cmd.exe' 'C:/g/G.uproject' -run=x", "Unreal"),
            ("git status; git push", "git push"),
            ("python - <<'E'\npython in_a_text.py\nE\ngit push", "git push"),
            ("python a.py; python b.py && python c.py; python a.py", "a.py + 2 more"),
        ):
            self.assertEqual(activity.label(activity.scripts(command)), name, command)

    def test_several_scripts_in_one_command(self):
        """Each one counts. How long each took is not known, only how long the command did."""

        def ago(s):
            return (NOW - dt.timedelta(seconds=s)).isoformat().replace("+00:00", "Z")

        def call(s, key, given):
            return {
                "timestamp": ago(s),
                "type": "response_item",
                "payload": {"type": "custom_tool_call", "call_id": key, "name": "exec", "input": given},
            }

        def back(s, key):
            return {
                "timestamp": ago(s),
                "type": "response_item",
                "payload": {"type": "custom_tool_call_output", "call_id": key},
            }

        s = self.reading(
            "s.jsonl",
            [
                meta("s", ago(900), REPO, "x"),
                call(800, "1", "python a.py; python b.py"),
                back(700, "1"),
                call(690, "2", "python a.py"),
                back(680, "2"),
                call(670, "3", "python - <<'E'\nx\nE\ngit push"),
                back(610, "3"),
            ],
        )
        self.assertEqual(
            [r[1:3] for r in s["runs"]], [[100, ["a.py", "b.py"]], [10, ["a.py"]], [60, ["git push"]]]
        )
        with mock.patch.dict(config.PLACES, launchers=["dispatch.py"]):
            self.assertEqual(
                [
                    activity.launches(c)
                    for c in (
                        "python tools/dispatch.py C-1",
                        "rg dispatch.py docs",
                        "claude -p hi",
                        "codex exec x",
                    )
                ],
                [True, False, True, True],
            )
        self.assertFalse(activity.launches("python tools/dispatch.py C-1"), "a script of one project")
        self.assertEqual(
            [activity.base(x) for x in ("a/b.py", "${load('x')}a.md", '"+p+"x.cpp', "C:")],
            ["b.py", "", "", ""],
        )

    def test_a_copied_history_counts_for_nobody_twice(self):
        def ago(s):
            return (NOW - dt.timedelta(seconds=s)).isoformat().replace("+00:00", "Z")

        def call(s, key):
            return {
                "timestamp": ago(s),
                "type": "response_item",
                "payload": {
                    "type": "custom_tool_call",
                    "call_id": key,
                    "name": "exec",
                    "input": "python copied.py",
                },
            }

        def back(s, key):
            return {
                "timestamp": ago(s),
                "type": "response_item",
                "payload": {"type": "custom_tool_call_output", "call_id": key},
            }

        head = meta("h", ago(500), REPO, "x")
        head["payload"]["subagent_history_start_ordinal"] = 4
        s = self.reading(
            "h.jsonl",
            [
                head,
                call(400, "1"),
                back(350, "1"),
                total(ago(349), 1000, 0, 1),
                call(300, "2"),
                back(250, "2"),
                total(ago(249), 1030, 0, 1),
            ],
        )
        self.assertEqual([r[1:3] for r in s["runs"]], [[50, ["copied.py"]]])
        self.assertEqual(sum(d[0] for d in s["days"].values()), 30)

    def test_a_command_in_the_background_goes_on(self):
        def ago(s):
            return (NOW - dt.timedelta(seconds=s)).isoformat().replace("+00:00", "Z")

        t = int(NOW.timestamp())

        def heard(s, content, **more):
            return {
                "type": "user",
                "timestamp": ago(s),
                "cwd": str(REPO),
                "message": {"content": content},
            } | more

        def answer(s, mid, part, stop=None):
            r = said(ago(s), mid, 1, 1, REPO)
            r["message"] |= {"content": [part], "stop_reason": stop}
            return r

        rows = [
            heard(900, "Go"),
            answer(
                890,
                "1",
                {"type": "tool_use", "id": "c1", "name": "Bash", "input": {"command": "python long.py"}},
            ),
            heard(
                889, [{"type": "tool_result", "tool_use_id": "c1"}], toolUseResult={"backgroundTaskId": "b1"}
            ),
            answer(880, "2", {"type": "text", "text": "SECRET"}, "end_turn"),
        ]
        s = self.reading("b.jsonl", rows, "claude")
        self.assertEqual([a[2:] for a in activity.current(s, t)], [["run", "long.py"]])
        s = self.reading(
            "b.jsonl", rows + [heard(400, "<task-notification>\n<task-id>b1</task-id>")], "claude"
        )
        self.assertEqual([[t - r[0], r[1], r[2]] for r in s["runs"]], [[890, 490, ["long.py"]]])
        self.assertEqual(
            [t - s["acts"][-1][0], t - s["acts"][-1][1], *s["acts"][-1][2:4]], [880, 400, "run", "long.py"]
        )
        self.assertEqual(s["bg"], {})
        self.assertNotIn("SECRET", str(s))

    def test_the_background_ends_while_the_agent_works(self):
        def ago(s):
            return (NOW - dt.timedelta(seconds=s)).isoformat().replace("+00:00", "Z")

        t = int(NOW.timestamp())

        def heard(s, content, **more):
            return {
                "type": "user",
                "timestamp": ago(s),
                "cwd": str(REPO),
                "message": {"content": content},
            } | more

        def answer(s, mid, part, stop=None):
            r = said(ago(s), mid, 1, 1, REPO)
            r["message"] |= {"content": [part], "stop_reason": stop}
            return r

        def start(command, result):
            return [
                heard(900, "Go"),
                answer(
                    890, "1", {"type": "tool_use", "id": "c1", "name": "Bash", "input": {"command": command}}
                ),
                heard(889, [{"type": "tool_result", "tool_use_id": "c1"}], toolUseResult=result),
            ]

        def notice(s, text, operation="enqueue"):
            return {
                "type": "queue-operation",
                "operation": operation,
                "timestamp": ago(s),
                "content": "<task-notification>\n<task-id>b1</task-id>\n" + text,
            }

        done = answer(500, "2", {"type": "text", "text": "x"}, "end_turn")
        s = self.reading(
            "q.jsonl",
            start("python long.py", {"backgroundTaskId": "b1"})
            + [
                notice(600, "<status>completed</status>"),
                notice(590, "<status>completed</status>", "remove"),
                done,
            ],
            "claude",
        )
        self.assertEqual(
            ([[t - r[0], r[1], r[2]] for r in s["runs"]], s["bg"], activity.current(s, t)),
            ([[890, 290, ["long.py"]]], {}, []),
        )
        watch = start("", {"taskId": "b1", "timeoutMs": 1200000, "persistent": False}) + [done]
        s = self.reading("q.jsonl", watch, "claude")
        self.assertEqual([a[2:] for a in activity.current(s, t)], [["run", "monitor"]])
        self.assertEqual(activity.current(s, t + 900), [])
        s = self.reading("q.jsonl", watch + [notice(400, "<event>one</event>")], "claude")
        self.assertIn("b1", s["bg"])
        s = self.reading("q.jsonl", watch + [notice(400, "<event>[Monitor expired]</event>")], "claude")
        self.assertEqual(s["bg"], {})

    def test_a_report_ends_a_helper(self):
        def ago(s):
            return (NOW - dt.timedelta(seconds=s)).isoformat().replace("+00:00", "Z")

        r = said(ago(90), "1", 1, 1, REPO)
        r["message"] |= {
            "stop_reason": "tool_use",
            "content": [
                {"type": "tool_use", "id": "h", "name": "SubagentHandback", "input": {"message": "SECRET"}}
            ],
        }

        def heard(s, content):
            return {
                "type": "user",
                "timestamp": ago(s),
                "cwd": str(REPO),
                "message": {"content": content},
            }

        rows = [heard(100, "Go"), r, heard(89, [{"type": "tool_result", "tool_use_id": "h"}])]
        s = self.reading("r.jsonl", rows, "claude")
        self.assertEqual((s["done"], s["turn"], activity.current(s, int(NOW.timestamp()))), (True, None, []))
        self.assertNotIn("SECRET", str(s))
        more = said(ago(10), "2", 1, 1, REPO)
        more["message"] |= {"stop_reason": "tool_use", "content": [{"type": "text", "text": "x"}]}
        s = self.reading(
            "r.jsonl",
            rows + [heard(20, "From the lead") | {"isMeta": True, "origin": {"kind": "coordinator"}}, more],
            "claude",
        )
        self.assertEqual(int(NOW.timestamp()) - s["turn"], 20)  # not since its report
        s = self.reading("r.jsonl", rows + [heard(20, "One more thing")], "claude")
        self.assertEqual([a[2] for a in activity.current(s, int(NOW.timestamp()))], ["think"])

    def test_two_helpers_at_once_have_two_lanes(self):
        def ago(s):
            return (dt.datetime.now(dt.UTC) - dt.timedelta(seconds=s)).isoformat().replace("+00:00", "Z")

        def event(s, kind):
            return {"timestamp": ago(s), "type": "event_msg", "payload": {"type": kind}}

        logs = []
        for sid, begin, end in (("s-p1", 7000, 300), ("s-p2", 900, 200), ("s-p3", 100, 50)):
            head = meta(sid, ago(begin), REPO, "same_name")
            head["payload"]["source"]["subagent"]["thread_spawn"]["parent_thread_id"] = "s-a"
            logs.append(
                write(
                    ROOT / (f"codex/2026/{sid}.jsonl"),
                    lines(head, event(begin, "task_started"), event(end, "task_complete")),
                )
            )
        try:
            for f in logs:
                os.utime(f)
            importer.run()
            live.floor.__init__()
            got = self.app.get("/api/live", params={"hours": 1}).json()
            mine = [lane for lane in got["lanes"] if lane["name"] == "Same name"]
            self.assertEqual(sorted(lane["jobs"] for lane in mine), [1, 2])
            self.assertTrue(
                all(got["start"] <= a[0] < a[1] <= got["end"] for lane in mine for a in lane["acts"])
            )  # nothing from before the hour
            self.assertAlmostEqual(
                sum(a[1] - a[0] for lane in mine for a in lane["acts"]), 3600 - 300 + 700 + 50, delta=5
            )
        finally:
            for f in logs:
                f.unlink()
            with psycopg.connect(config.database()) as db:
                db.execute("DELETE FROM log_positions WHERE path = ANY(%s)", ([str(f) for f in logs],))
            live.floor.__init__()
            importer.run()

    def test_who_started_a_review(self):
        a, b = "claude:x", "codex-1"
        real = sessions.builder
        try:
            sessions.builder = lambda rows, s: a
            rows = type("R", (), {"get": lambda self, n: {"k": {}}})()
            self.assertEqual(sessions.started_by(rows, "k", 100, [(90, b)]), a)
            sessions.builder = lambda rows, s: None
            self.assertEqual(sessions.started_by(rows, "k", 100, [(90, b)]), b)
        finally:
            sessions.builder = real

    def test_who_is_doing_what(self):
        def ago(s):
            return (dt.datetime.now(dt.UTC) - dt.timedelta(seconds=s)).isoformat().replace("+00:00", "Z")

        def event(s, kind):
            return {"timestamp": ago(s), "type": "event_msg", "payload": {"type": kind}}

        def call(s, key, given):
            return {
                "timestamp": ago(s),
                "type": "response_item",
                "payload": {"type": "custom_tool_call", "call_id": key, "name": "exec", "input": given},
            }

        head = meta("s-m", ago(1500), REPO, "")
        head["payload"]["source"] = "app"
        helper = meta("s-h", ago(900), REPO, "roof_tiles")
        helper["payload"]["source"]["subagent"]["thread_spawn"]["parent_thread_id"] = "s-m"
        logs = [
            write(
                ROOT / "codex/2026/main.jsonl",
                lines(
                    head,
                    event(1500, "task_started"),
                    total(ago(1000), 500, 0, 1),
                    event(600, "task_complete"),
                ),
            ),
            write(
                ROOT / "codex/2026/help.jsonl",
                lines(
                    helper,
                    event(900, "task_started"),
                    total(ago(800), 70, 0, 1),
                    call(100, "1", "python tools/check.py SECRET"),
                ),
            ),
        ]

        def view(**more):
            live.floor.__init__()
            return self.app.get("/api/live", params={"hours": 1} | more).json()

        try:
            for f in logs:
                os.utime(f)
            importer.run()
            lanes = view()["lanes"]
            mine = {lane["name"]: lane for lane in lanes if lane["group"] == "s-m"}
            self.assertEqual(
                (mine["Codex"]["now"][0], mine["Roof tiles"]["now"][:2], mine["Roof tiles"]["lead"]),
                ("helpers", ["run", "check.py"], False),
            )
            self.assertEqual(sum(n for _, n in mine["Roof tiles"]["spent"]), 70)
            self.assertNotIn("SECRET", str(lanes))
            self.assertEqual(
                [t["state"] for t in self.app.get("/api/now").json()["turns"] if t["id"] == "s-m"],
                ["working"],
            )  # its helper is still at work
            with psycopg.connect(config.database()) as db:
                db.execute(
                    """UPDATE log_positions SET state = state || '{"reader": 0, "acts": [[1]], "bg": {"x": [1]}}'"""
                )  # read by an older version of this app
            self.assertEqual({lane["name"] for lane in view()["lanes"] if lane["group"] == "s-m"}, set(mine))
            with open(logs[1], "a") as f:
                f.write(lines(event(1, "task_complete")))
            mine = {lane["name"]: lane for lane in view()["lanes"] if lane["group"] == "s-m"}
            self.assertEqual((mine["Codex"]["now"][0], mine["Roof tiles"]["now"]), ("yours", None))
            importer.run()
            self.assertEqual(
                [t["state"] for t in self.app.get("/api/now").json()["turns"] if t["id"] == "s-m"], ["yours"]
            )
            self.assertEqual(self.rows("SELECT parent FROM sessions WHERE id = 's-h'"), [("s-m",)])
            self.assertEqual(
                [
                    lane["id"]
                    for lane in view(end=int(NOW.timestamp()) - 5 * 3600)["lanes"]
                    if lane["group"] == "s-m"
                ],
                [],
            )
            time_spent = self.app.get("/api/time", params={"days": 3650}).json()
            self.assertIn("check.py", [r["name"] for r in time_spent["runs"]])
            self.assertEqual(self.app.get("/api/live", params={"hours": 99}).status_code, 422)
        finally:
            for f in logs:
                f.unlink()
            with psycopg.connect(config.database()) as db:
                db.execute("DELETE FROM log_positions WHERE path = ANY(%s)", ([str(f) for f in logs],))
            live.floor.__init__()
            importer.run()

    def test_recorded_verdicts(self):
        path = REPO / "docs/tickets/C-003-x.md"
        old, at = path.read_bytes(), path.stat().st_mtime_ns
        folder = REPO / "Saved/agent_reviews/C-003"
        try:
            for n, said_ in ((90, "changes needed"), (60, "approve"), (50, "approve")):
                write(folder / str(100 - n) / "request.json", "{}", n + 4)
                write(
                    folder / str(100 - n) / "verdict.json",
                    json.dumps({"verdict": said_, "reviewer": "codex-review"}),
                    n,
                )
            importer.run()
            self.assertEqual(
                self.rows(
                    "SELECT outcome, extract(epoch FROM ended_at - started_at)::int FROM attempts WHERE ticket_id = 'C-003' ORDER BY ended_at"
                ),
                [("changes needed", 240), ("approved", 240)],
            )  # the second approval only repeats the first
        finally:
            import shutil

            shutil.rmtree(folder)
            shutil.rmtree(folder.parent, ignore_errors=True)
            path.write_bytes(old)
            os.utime(path, ns=(at, at))
            importer.run()

    def test_notifications(self):
        def turn(state):
            return [{"id": "a", "tool": "codex", "state": state}]

        loop = {
            "key": "loop:C-1",
            "kind": "loop",
            "about": "C-1",
            "title": "A thing",
            "level": 3,
            "amount": 2,
        }
        limit = {"key": "limit:x", "kind": "limit", "about": "x", "title": "codex", "level": 1, "amount": 81}
        see = notify.picture

        def news(a, b):
            return [n[0] for n in notify.news(a, b)]

        self.assertEqual(news(None, see([loop], turn("yours"))), [])
        self.assertEqual(news(see([], turn("working")), see([], turn("yours"))), ["Codex finished its turn"])
        self.assertEqual(news(see([], turn("yours")), see([], turn("yours"))), [])
        self.assertEqual(
            news(see([], []), see([loop, loop | {"key": "quiet:", "kind": "quiet"}], turn("yours"))),
            ["C-1 keeps being sent back"],
        )
        self.assertEqual(news(see([loop], []), see([loop | {"level": 4}], [])), [])
        self.assertEqual(
            news(see([limit], []), see([limit | {"level": 2}], [])), ["Codex is close to its usage limit"]
        )
        shown = []

        def put(on, **headers):
            return self.app.put("/api/notify", json={"on": on}, headers=headers).status_code

        def broken(*a):
            raise OSError("no")

        real = notify.show, notify.possible
        try:
            notify.possible = lambda: True
            notify.show = lambda *a: shown.append(a)
            self.assertEqual((put(True), notify.wanted()), (403, False))
            self.assertEqual((put(True, **{"x-dashboard": "1"}), notify.wanted(), len(shown)), (200, True, 1))
            notify.tell([("One", "x", "/"), ("Two", "y", "/")])
            self.assertEqual(shown[-1], ("2 things need a look", "One. Two", "/"))
            notify.show = broken
            notify.tell([("One", "x", "/")])
            self.assertEqual((put(False, **{"x-dashboard": "1"}), notify.wanted()), (200, False))
            self.assertEqual((put(True, **{"x-dashboard": "1"}), notify.wanted()), (502, False))
        finally:
            notify.show, notify.possible = real

    def test_same_name_gets_the_same_reason(self):
        first, second = [a["findings"][0] for a in self.story("C-001")["attempts"]]

        def put(cause):
            return self.app.put(
                "/api/labels", json={"finding_id": first["id"], "cause": cause}, headers={"x-dashboard": "1"}
            )

        def waiting():
            return {f["id"] for f in self.app.get("/api/reasons").json()}

        self.assertTrue({first["id"], second["id"]} <= waiting())
        try:
            put("bug")
            importer.run()
            got = self.story("C-001")["attempts"][1]["findings"][0]
            self.assertEqual((got["cause"], got["yours"], got["suggested_from"]), ("bug", False, "same name"))
            self.assertFalse({first["id"], second["id"]} & waiting())
        finally:
            put(None)
            importer.run()
        self.assertIn(second["id"], waiting())

    def test_noted_changes(self):
        def send(**a):
            return self.app.post(
                "/api/changes",
                json={"day": "2026-01-05", "text": " New reviewer "} | a,
                headers={"x-dashboard": "1"},
            )

        self.assertEqual(
            (
                send(text="  ").status_code,
                send(day="soon").status_code,
                self.app.post("/api/changes", json={}).status_code,
            ),
            (422, 422, 403),
        )
        number = send().json()["id"]
        self.assertEqual(
            self.app.get("/api/changes").json(), [{"id": number, "day": "2026-01-05", "text": "New reviewer"}]
        )
        self.assertEqual(
            json.loads((config.DATA / "your-changes.json").read_text()),
            [{"day": "2026-01-05", "text": "New reviewer"}],
        )

        def drop():
            return self.app.delete("/api/changes/%d" % number, headers={"x-dashboard": "1"}).status_code

        self.assertEqual((drop(), drop(), self.app.get("/api/changes").json()), (200, 404, []))

    def test_compare(self):
        today = dt.date.today()

        def ask(*d):
            return self.app.get(
                "/api/compare",
                params=dict(
                    zip(("before_from", "before_to", "after_from", "after_to"), map(str, d), strict=True)
                ),
            )

        got = ask(today - dt.timedelta(9), today - dt.timedelta(5), today - dt.timedelta(1), today).json()
        by = {m["key"]: m for m in got["measures"]}
        self.assertEqual(
            (
                by["at_once"]["n_before"],
                by["at_once"]["n_after"],
                by["at_once"]["after"],
                by["at_once"]["verdict"],
            ),
            (0, 2, 0.0, "too few"),
        )
        self.assertEqual(got["finished"], [0, 1])
        self.assertEqual(ask(today, today - dt.timedelta(1), today, today).status_code, 422)

    def test_verdicts_on_differences(self):
        def say(a, b, good="more"):
            return compare.verdict(a, b, compare.mean, good)

        low, high = [0] * 18 + [1] * 2, [1] * 18 + [0] * 2
        self.assertEqual(
            [
                say(low, high),
                say(high, low),
                say(low, high, "less"),
                say(low, low),
                say(low[:7], high),
                say([0, 1] * 10, [0, 1] * 9 + [1, 1]),
            ],
            ["better", "worse", "worse", "unclear", "too few", "unclear"],
        )

    def test_one_extreme_ticket_does_not_decide(self):
        day = dt.datetime(2026, 1, 5, 12, tzinfo=dt.UTC)

        def tickets(day, counts):
            return [
                {
                    "only_commits": False,
                    "first_review": day.date(),
                    "at_once": n == 1,
                    "reviews": n,
                    "first_commit": day,
                    "merged_at": day + dt.timedelta(hours=1),
                    "new_input": 100,
                }
                for n in counts
            ]

        later = day + dt.timedelta(days=7)
        rows = tickets(day, [1, 2] * 5) + tickets(later, [1, 2] * 5 + [200])
        spans = [(d.date(), d.date()) for d in (day, later)]
        reviews = next(m for m in compare.measures(rows, *spans)[0] if m["key"] == "reviews")
        self.assertEqual((reviews["before"], reviews["verdict"]), (1, "unclear"))
        self.assertAlmostEqual(reviews["after"], 10 / 11)

    def test_was_it_expensive(self):
        def row(n, new, done=True, reviews=1, seconds=60):
            return {
                "id": "T-%d" % n,
                "only_commits": False,
                "done": done,
                "new_input": new,
                "reviews": reviews,
                "seconds": seconds,
            }

        others = [row(n, n * 100) for n in range(1, 11)]

        def build(new):
            return [{"work": "build", "new_input": new}]

        def say(mine, tokens, them=others):
            return compare.cost([*them, mine], mine["id"], tokens)

        self.assertEqual(
            say(
                row(99, 950, reviews=5, seconds=900),
                [
                    {"work": "review", "new_input": 300},
                    {"work": "build", "new_input": 350},
                    {"work": "review", "new_input": 300},
                ],
            ),
            "Used more new tokens than 9 of 10 finished tickets, mostly in reviews, with more reviews and time than usual.",
        )
        self.assertEqual(
            say(
                row(99, 5000),
                [
                    {"work": w, "new_input": n}
                    for w, n in (("build", 2000), ("review", 1500), ("unknown", 1500))
                ],
            ),
            "Used more new tokens than all other finished tickets, the largest part in building.",
        )
        self.assertEqual(
            say(row(99, 550, seconds=61), build(550)),
            "Used a usual amount of new tokens, with more time than usual.",
        )
        self.assertEqual(
            say(row(99, 150), build(150)), "Used fewer new tokens than 9 of 10 finished tickets."
        )
        self.assertEqual(
            say(row(99, 5000, done=False), build(5000)),
            "So far, used more new tokens than all finished tickets, mostly in building.",
        )
        self.assertEqual(
            say(row(99, 150, done=False), build(150)),
            "So far, used fewer new tokens than 9 of 10 finished tickets.",
        )
        unfinished, unknown = (
            [row(n, 9, done=False) for n in range(20, 30)],
            [row(n, None) for n in range(30, 40)],
        )
        self.assertEqual(
            (say(row(99, 5000), build(5000), others[:7] + unfinished + unknown), say(row(99, None), [])),
            (None, None),
        )
        self.assertIsNotNone(say(row(99, 5000), build(5000), others[:8]))
        self.assertIsNone(self.story("C-001")["cost"])  # one finished ticket is too few

    def test_a_ticket_beside_eight_finished_ones(self):
        files = [REPO / ("docs/tickets/C-0%d-x.md" % n) for n in range(11, 19)] + [
            ROOT / ("claude/x-Game-wt-C-0%d/old%d.jsonl" % (n, n)) for n in range(11, 19)
        ]
        try:
            for n in range(11, 19):
                ticket("C-0%d" % n, "Old", "done")
                write(files[n - 3], lines(said(stamp(100), "m1", n, 1, REPO.parent / ("Game-wt/C-0%d" % n))))
            importer.run()
            self.assertEqual(
                self.story("C-001")["cost"],
                "So far, used more new tokens than all finished tickets, mostly in other work.",
            )
            self.assertEqual(self.story("C-011")["cost"], None)
            self.assertIsNone(self.story("C-002")["cost"])  # seven others; and its own sessions are not known
        finally:
            for f in files:
                f.unlink(missing_ok=True)
            with psycopg.connect(config.database()) as db:
                db.execute("DELETE FROM log_positions WHERE path LIKE '%old__.jsonl'")
            importer.run()

    def test_pages_and_limits(self):
        for path in ("/api/patterns", "/api/costs?days=30", "/api/health"):
            self.assertEqual(self.app.get(path).status_code, 200, path)
        self.assertEqual(
            (
                self.app.get("/api/tickets/X-9").status_code,
                self.app.get("/api/tickets/C%00").status_code,
                self.app.get("/api/costs?days=0").status_code,
            ),
            (404, 404, 422),
        )
        self.assertEqual(self.app.get("/api/now", headers={"host": "evil.example"}).status_code, 400)
        self.assertEqual(self.app.post("/api/stop").status_code, 403)

    def test_verdicts(self):
        for text, want in (
            ("approved\n", "approved"),
            ("**Changes needed**\n- x", "changes needed"),
            ("green\napprove", "approved"),
            ("**Verdict:** approve", "approved"),
            ("I could not decide.", "no clear verdict"),
            ("", None),
        ):
            self.assertEqual(words.verdict(text), want, text)


if __name__ == "__main__":
    unittest.main()
