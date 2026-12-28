"""The dashboard without tickets: on every project of a PC, and on one folder that has nothing but session logs."""

import contextlib
import datetime as dt
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import cluster
import psycopg
import zstandard

NOW = dt.datetime.now(dt.UTC).replace(microsecond=0)


# Read, not imported: test_dashboard.py must be the first to load the app, with settings of its own.
FORM = int(re.search(r"(?m)^FORM = (\d+)", (cluster.HOME / "factory/github.py").read_text("utf-8"))[1])


def repository(folder):
    """With a file in it: something may tidy empty folders out of the temporary ones while the tests run."""
    (folder / ".git").mkdir(parents=True)
    (folder / ".git/HEAD").write_text("ref: refs/heads/main\n")


def stamp(minutes):
    return (NOW - dt.timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


ASK = """
import json
from fastapi.testclient import TestClient
from factory import github, importer, server
github.keep_looking = lambda stop: None  # no test asks the real GitHub
server.EVERY = 3600; importer.run()
with TestClient(server.app, base_url="http://127.0.0.1") as app: print(json.dumps({p: app.get("/api/" + p).json() for p in ("now", "live?hours=2", "time?days=7", "costs?days=7", "patterns")}))
"""


def write(path, *rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows), encoding="utf-8")


def codex(sid, cwd, tokens, agent=None, parent=None, script=False):
    source = (
        {"subagent": {"thread_spawn": {"agent_path": "/root/" + agent, "parent_thread_id": parent}}}
        if agent
        else "exec"
        if script
        else "app"
    )
    call = {"type": "custom_tool_call", "name": "exec", "call_id": "1", "input": "python tools/build.py"}
    return [
        {
            "timestamp": stamp(30),
            "type": "session_meta",
            "payload": {"id": sid, "timestamp": stamp(30), "cwd": str(cwd), "source": source},
        },
        {"timestamp": stamp(30), "type": "event_msg", "payload": {"type": "task_started"}},
        {"timestamp": stamp(28), "type": "response_item", "payload": call},
        {
            "timestamp": stamp(25),
            "type": "response_item",
            "payload": {"type": "custom_tool_call_output", "call_id": "1", "output": ""},
        },
        {
            "timestamp": stamp(24),
            "type": "event_msg",
            "payload": {
                "type": "token_count",
                "info": {
                    "total_token_usage": {
                        "input_tokens": tokens,
                        "cached_input_tokens": 0,
                        "output_tokens": 5,
                    }
                },
            },
        },
        {"timestamp": stamp(24), "type": "event_msg", "payload": {"type": "task_complete"}},
    ]


def claude(cwd, tokens):
    return [
        {"type": "user", "timestamp": stamp(20), "cwd": str(cwd), "message": {"content": "Go on."}},
        {
            "type": "assistant",
            "timestamp": stamp(18),
            "cwd": str(cwd),
            "message": {
                "id": "m",
                "model": "claude-x",
                "stop_reason": "end_turn",
                "content": [{"type": "text", "text": "."}],
                "usage": {"input_tokens": tokens, "output_tokens": 3},
            },
        },
    ]


def agy(tokens):
    """One turn: a command that goes on behind it, and ends with an error."""
    task = "x/task-2"
    call = {"name": "run_command", "args": {"CommandLine": json.dumps("python tests.py")}}
    said = {"source": "MODEL", "type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen-high"}
    lines = [
        (20, {"type": "USER_INPUT", "content": "<USER_REQUEST>Go on.</USER_REQUEST>"}),
        (
            19,
            said | {"input_tokens": tokens, "cache_read_tokens": 5, "output_tokens": 2, "tool_calls": [call]},
        ),
        (
            18,
            {
                "source": "MODEL",
                "type": "GENERIC",
                "status": "RUNNING",
                "content": f"Created At: {stamp(18)}\nTool is running as a background task with task id: {task}\n",
            },
        ),
        (17, said | {"content": "I wait for the tests."}),
        (
            12,
            {
                "source": "SYSTEM",
                "type": "SYSTEM_MESSAGE",
                "content": f'sender={task} content=Task id "{task}" finished with result:\nCommand exited with code 1.',
            },
        ),
        (11, said | {"content": "They failed."}),
    ]
    return [{"step_index": n, "created_at": stamp(at)} | line for n, (at, line) in enumerate(lines)]


class Shared(unittest.TestCase):
    def test_the_last_program_to_leave_turns_the_database_off(self):
        """The demo and the real dashboard share it: ending one must not take it from the other."""
        cluster.url()
        home = next(
            h for h in (cluster.HOME / ".data").glob("test-*") if str(cluster.port_of(h)) in cluster.url()
        )
        running = home / "pg/postmaster.pid"
        port = cluster.port_of(home)
        with psycopg.connect(cluster.url() + "postgres"):
            cluster.do("postgres.stop()", home, port)
            self.assertTrue(running.exists())
        cluster.do("postgres.stop()", home, port)
        self.assertFalse(running.exists())
        cluster.do("postgres.start()", home, port)


class AnyProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = cls.root = Path(cls.tmp.name)
        for name in ("shop", "My blog.v2"):
            repository(root / name)
        (root / "shop/web").mkdir()
        (root / "shop-fix").mkdir()
        (root / "shop-fix/.git").write_text("gitdir: %s\n" % (root / "shop/.git/worktrees/shop-fix"))
        write(root / "codex/a.jsonl", *codex("a", root / "shop", 100))
        write(root / "codex/b.jsonl", *codex("b", root / "shop", 40, "tests", "a"))
        write(root / "codex/c.jsonl", *codex("c", root / "shop/web", 7))
        write(root / "codex/d.jsonl", *codex("d", root / "shop-fix", 5))
        write(root / "codex/e.jsonl", *codex("e", root / "gone", 3))
        write(root / "codex/f.jsonl", *codex("f", root / "shop-wt/T-1", 2, script=True))
        write(
            root / "codex/g.jsonl", *codex("g", root / "shop-wt/T-2", 1, script=True)
        )  # worktrees that are gone
        write(root / "claude/x-My-blog-v2/s.jsonl", *claude(root / "My blog.v2", 60))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ask(self, repo=None, database=None, root=None, code=ASK, ok=True):
        root = root or self.root
        env = {k: v for k, v in os.environ.items() if not k.startswith("FACTORY_")} | {
            "FACTORY_DATA": str(root / "data"),
            "FACTORY_CODEX_LOGS": str(root / "codex"),
            "FACTORY_CLAUDE_LOGS": str(root / "claude"),
            "FACTORY_AGY_LOGS": str(root / "agy/brain"),
            "FACTORY_DATABASE_URL": database or cluster.fresh("factory_any"),
        }
        done = subprocess.run(
            [sys.executable, "-W", "ignore", "-c", code],
            cwd=cluster.HOME,
            env=env | ({"FACTORY_REPO": str(repo)} if repo else {}),
            capture_output=True,
            text=True,
        )

        if not ok:
            self.assertNotEqual(done.returncode, 0)
            return done.stderr
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        return json.loads(done.stdout.splitlines()[-1])

    def test_every_project_on_the_pc(self):
        got = self.ask()
        now, live, time, costs = got["now"], got["live?hours=2"], got["time?days=7"], got["costs?days=7"]
        self.assertEqual((now["tickets"], now["project"], now["problem"]), ([], None, ""))
        self.assertEqual(
            {f["folder"]: f["new_input"] for f in costs["folders"]},
            {"shop": 155, "My blog.v2": 60, "gone": 3},
        )  # a folder inside, a helper and a worktree all count for the repository
        self.assertEqual(
            {p["id"]: p["kinds"].get("run") for p in time["projects"]},
            {"shop": 1080, "My blog.v2": None, "gone": 180},
        )
        self.assertEqual(
            sorted((x["name"].split()[0], x["about"]) for x in live["lanes"] if x["lead"]),
            [
                ("Claude", "My blog.v2"),
                ("Codex", "gone"),
                ("Codex", "shop"),
                ("Codex", "shop"),
                ("Codex", "shop"),
            ],
        )
        self.assertEqual(
            [(x["name"], x["about"]) for x in live["lanes"] if not x["lead"]],
            [("Tests", None), ("Codex from a script", "shop"), ("Codex from a script", "shop")],
        )  # both at once, so two rows, but one group
        self.assertEqual(len({x["group"] for x in live["lanes"] if x["name"] == "Codex from a script"}), 1)

    def test_lines_that_are_not_understood_are_told(self):
        root = self.folder("shop")
        rows = codex("s1", root / "shop", 100)
        odd = {"timestamp": stamp(3), "type": "response_item", "payload": {"type": "function_call", "new": 1}}
        write(root / "codex/a.jsonl", *rows)
        self.assertEqual(self.ask(root=root)["now"]["unread"], 0)
        write(root / "codex/b.jsonl", *codex("s2", root / "shop", 100), odd, odd)
        self.assertEqual(self.ask(root=root)["now"]["unread"], 2)

    def test_one_folder_without_tickets(self):
        for name, tokens in (("shop", 155), ("My blog.v2", 60)):
            got = self.ask(self.root / name)
            self.assertEqual(
                (got["now"]["project"], got["now"]["tickets"], got["now"]["problem"]), (name, [], "")
            )
            self.assertEqual(sum(w["new_input"] for w in got["costs?days=7"]["work"]), tokens)
            self.assertTrue(got["live?hours=2"]["lanes"])

    def folder(self, *repos):
        root = Path(tempfile.mkdtemp(dir=self.root))
        for name in repos:
            repository(root / name)
        return root

    def test_projects_with_like_names_stay_apart(self):
        root = self.folder("a/shop", "b/shop", "a/shop-old", "wt/store.git")
        (root / "wt/main").mkdir()
        (root / "wt/main/.git").write_text("gitdir: ../store.git/worktrees/main\n")
        for n, (cwd, tokens) in enumerate(
            (("a/shop", 5000), ("b/shop", 700), ("a/shop-old", 90), ("wt/main", 8), ("c/shop-inc/api", 1))
        ):
            write(root / ("codex/%d.jsonl" % n), *codex("s%d" % n, root / cwd, tokens))
            write(root / ("claude/p%d/c%d.jsonl" % (n, n)), *claude(root / cwd, tokens))
        self.assertEqual(
            {f["folder"]: f["new_input"] for f in self.ask(root=root)["costs?days=7"]["folders"]},
            {"a/shop": 10000, "b/shop": 1400, "shop-old": 180, "store": 16, "api": 2},
        )
        for name, tokens in (("a/shop", 10000), ("b/shop", 1400)):
            self.assertEqual(
                sum(w["new_input"] for w in self.ask(root / name, root=root)["costs?days=7"]["work"]), tokens
            )
        if sys.platform == "win32":
            self.assertEqual(
                sum(
                    w["new_input"]
                    for w in self.ask(str(root / "a/shop").upper(), root=root)["costs?days=7"]["work"]
                ),
                10000,
            )

    def test_changing_the_project_never_gets_stuck(self):
        root = self.folder("a/shop", "b/shop")
        write(root / "codex/1.jsonl", *codex("s1", root / "a/shop", 5))
        write(root / "codex/2.jsonl", *codex("s2", root / "b/shop", 7))
        ticket = root / "a/shop/docs/tickets/T-001-x.md"
        ticket.parent.mkdir(parents=True)
        ticket.write_text("# T-001 X\n\n- **Status:** open\n")
        db = cluster.fresh("factory_switch")

        def see(repo):
            return len(self.ask(repo and root / repo, db, root)["now"]["tickets"])

        self.assertEqual(
            [see(x) for x in ("a/shop", None, "b/shop", "a/shop", "b/shop", "a/shop", None)],
            [1, 0, 0, 1, 0, 1, 0],
        )
        see("a/shop")
        ticket.unlink()
        self.assertIn(
            "are gone", self.ask(root / "a/shop", db, root, ok=False)
        )  # for a moment the last good import stays
        self.assertEqual(
            self.ask(
                root / "a/shop",
                db,
                root,
                "import json\nfrom factory import importer\nfor _ in range(importer.PATIENCE):\n    try: importer.run()\n    except RuntimeError: pass\n"
                + ASK,
            )["now"]["tickets"],
            [],
        )
        shutil.rmtree(root / "a/shop")
        self.assertIn("There is no folder", self.ask(root / "a/shop", db, root, ok=False))

    def test_compressed_logs(self):
        """One that was compressed all along, and one that is compressed after half of it was read."""
        root = self.folder("shop")
        rows = codex("s1", root / "shop", 100)
        log = root / "codex/r.jsonl"
        db = cluster.fresh("factory_packed")

        def total():
            return [
                sum(f[k] for f in self.ask(None, db, root)["costs?days=7"]["folders"])
                for k in ("new_input", "sessions")
            ]

        def pack(path, *rows):
            return (
                write(path, *rows),
                path.with_name(path.name + ".zst").write_bytes(
                    zstandard.ZstdCompressor().compress(path.read_bytes())
                ),
                path.unlink(),
            )

        write(log, *rows[:-1])
        pack(root / "codex/old.jsonl", *codex("s0", root / "shop", 30))
        self.assertEqual(total(), [130, 2])
        more = json.loads(json.dumps(rows[4]))
        more["payload"]["info"]["total_token_usage"]["input_tokens"] = 160
        pack(log, *rows[:-1], more, rows[-1])
        self.assertEqual(total(), [190, 2])
        self.assertEqual(total(), [190, 2])
        (root / "codex/broken.jsonl.zst").write_bytes(b"no")
        self.assertEqual(total(), [190, 2])
        self.assertEqual(
            [x["new_input"] for x in self.ask(None, root=root)["costs?days=7"]["folders"]], [190]
        )
        moved = root / "archived_sessions/old.jsonl.zst"
        moved.parent.mkdir()
        (root / "codex/old.jsonl.zst").rename(moved)
        self.assertEqual(total(), [190, 2])

    def test_claude_from_a_script_is_no_conversation(self):
        root = self.folder("shop", "blog")

        def by(rows, how):
            return [r | {"entrypoint": how} for r in rows]

        for n in range(3):
            write(root / ("claude/shop/s%d.jsonl" % n), *by(claude(root / "shop", 10), "sdk-cli"))
        write(root / "claude/shop/me.jsonl", *by(claude(root / "shop", 1), "cli"))
        write(root / "claude/blog/me2.jsonl", *by(claude(root / "blog", 1), "cli"))
        write(root / "claude/shop/me/subagents/agent-1.jsonl", *by(claude(root / "shop", 2), "cli"))
        got = self.ask(root=root)
        self.assertEqual(
            sorted((x["name"], x["about"]) for x in got["live?hours=2"]["lanes"] if x["lead"]),
            [("Claude", "blog"), ("Claude", "shop")],
        )
        self.assertEqual(
            {w["work"]: w["new_input"] for w in got["costs?days=7"]["work"]},
            {"main conversations": 2, "work without a ticket": 32},
        )
        self.assertEqual(
            sorted((t["folder"], t["state"]) for t in got["now"]["turns"]),
            [("blog", "yours"), ("shop", "yours")],
        )  # one for each project

    def test_antigravity(self):
        """Its log does not say where it runs, who started it or whether a person types: a database beside it does."""
        root = self.folder("shop")
        typed = [{"conversationId": name} for name in ("me", "late")]
        write(root / "agy/history.jsonl", *typed)
        talks = {"me": ("", "New doors"), "helper": ("me", ""), "script": ("", ""), "late": None}
        for number, name in enumerate(talks):
            write(root / f"agy/brain/{name}/.system_generated/logs/transcript.jsonl", *agy(10**number))
        folder = json.dumps([(root / "shop").as_uri()])
        with contextlib.closing(sqlite3.connect(root / "agy/conversation_summaries.db")) as db:
            db.execute(
                "CREATE TABLE conversation_summaries (conversation_id, workspace_uris, parent_conversation_id, title, agent_name)"
            )
            for name, row in talks.items():
                if row:
                    values = (name, folder, row[0], row[1], "")
                    db.execute("INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?)", values)
            db.commit()
            kept = cluster.fresh("factory_agy")
            got = self.ask(root=root, database=kept)
            tokens = {w["work"]: (w["tool"], w["new_input"]) for w in got["costs?days=7"]["work"]}
            self.assertEqual(
                tokens, {"main conversations": ("agy", 1), "work without a ticket": ("agy", 110)}
            )
            leads = [x for x in got["live?hours=2"]["lanes"] if x["lead"]]
            self.assertEqual([(x["name"], x["goal"]) for x in leads], [("Antigravity", "New doors")])
            self.assertEqual([t["state"] for t in got["now"]["turns"]], ["yours"])
            # The program may write the row later than the log: it is found without a new line in the log.
            db.execute(
                "INSERT INTO conversation_summaries VALUES ('late', ?, '', 'Old doors', '')", (folder,)
            )
            db.commit()
            again = self.ask(root=root, database=kept)["costs?days=7"]["work"]
        self.assertEqual({w["work"]: w["new_input"] for w in again}["main conversations"], 1001)

    def test_unusual_folders(self):
        """A worktree that is removed later, two folders with one log folder, a link, a drive, and an empty copy that Codex made of a Claude session."""
        root = self.folder("shop")
        tree = root / "fix1"
        tree.mkdir()
        (tree / ".git").write_text("gitdir: %s\n" % (root / "shop/.git/worktrees/fix1"))
        db = cluster.fresh("factory_odd")

        def used(got):
            return sum(w["new_input"] for w in got["costs?days=7"]["work"])

        write(root / "codex/1.jsonl", *codex("s1", tree, 9))
        write(root / "claude/x-shop-web/0.jsonl", *claude(root / "shop-web", 10))
        write(root / "claude/x-shop-web/1.jsonl", *claude(root / "shop/web", 300))
        self.assertEqual(used(self.ask(root / "shop", db, root)), 309)
        shutil.rmtree(tree)
        self.assertEqual(used(self.ask(root / "shop", db, root)), 309)
        got = self.ask(None, db, root)
        self.assertEqual(
            {f["folder"]: f["new_input"] for f in got["costs?days=7"]["folders"]},
            {"shop": 309, "shop-web": 10},
        )
        self.assertEqual(used(self.ask(root / "shop", db, root)), 309)
        link = root / "link"
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(root / "shop")], check=True, capture_output=True
        ) if sys.platform == "win32" else link.symlink_to(root / "shop", True)
        self.assertEqual(used(self.ask(link, db, root)), 309)
        link.rmdir() if sys.platform == "win32" else link.unlink()
        empty = codex("s2", root / "shop", 0)[:1]
        empty[0]["timestamp"] = empty[0]["payload"]["timestamp"] = stamp(5000)
        write(root / "codex/2.jsonl", *empty)
        write(root / "codex/3.jsonl", *codex("s3", "C:\\", 2))
        got = self.ask(root=root)
        self.assertEqual(
            {f["folder"]: (f["new_input"], f["sessions"]) for f in got["costs?days=7"]["folders"]},
            {"shop": (300, 1), "shop-web": (10, 1), "fix1": (9, 1), "Unknown folder": (2, 1)},
        )

    def test_time_and_tokens_go_to_the_pull_request_of_the_branch(self):
        root = self.folder("shop")
        one = {
            "number": 7,
            "title": "Lamps",
            "url": "https://github.com/a/shop/pull/7",
            "state": "open",
            "issues": [],
        }
        one |= {"created": stamp(40), "updated": stamp(5), "closed": None, "branch": "lamps", "author": "ann"}
        one |= {"merge": None, "commits": [], "comments": [], "reviews": [], "mine": True, "forced": []}
        (root / "data").mkdir()
        (root / "data/settings.json").write_text('{"github": "a/shop"}')
        (root / "data/github.json").write_text(
            json.dumps({"repo": "a/shop", "form": FORM, "pulls": {"7": one}, "issues": {}})
        )
        for name, branch, tokens in (("s1", "lamps", 100), ("s2", "main", 30)):
            rows = codex(name, root / "shop", tokens, script=name == "s1")
            rows[0]["payload"]["git"] = {"branch": branch}
            write(root / f"codex/{name}.jsonl", *rows)
        mixed = [r | {"gitBranch": "main"} for r in claude(root / "shop", 5)]
        later = json.loads(json.dumps(mixed[1])) | {"gitBranch": "lamps", "timestamp": stamp(10)}
        later["message"] |= {"id": "m2", "usage": {"input_tokens": 60, "output_tokens": 1}}
        write(root / "claude/x/me.jsonl", *mixed, later)
        got = self.ask(root / "shop", root=root)
        self.assertEqual([(t["id"], t["link"]) for t in got["now"]["tickets"]], [("PR-7", one["url"])])
        self.assertEqual({t["id"]: t["new_input"] for t in got["costs?days=7"]["tickets"]}, {"PR-7": 160})
        self.assertEqual(sum(w["new_input"] for w in got["costs?days=7"]["work"]), 195)
        self.assertGreaterEqual(got["time?days=7"]["tickets"][0]["seconds"], 180)

    def test_no_logs(self):
        root = self.folder()
        got = self.ask(root=root)["now"]
        self.assertEqual(
            (got["searched"], got["problem"]),
            ([str(root / "codex"), str(root / "claude"), str(root / "agy/brain")], ""),
        )
        self.assertIsNone(self.ask()["now"]["searched"])


if __name__ == "__main__":
    unittest.main()
