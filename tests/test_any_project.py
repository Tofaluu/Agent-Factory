"""The dashboard without tickets: on every project of a PC, and on one folder that has nothing but session logs."""
import datetime as dt, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
import cluster

NOW = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
stamp = lambda minutes: (NOW - dt.timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")
ASK = """
import json
from fastapi.testclient import TestClient
from factory import importer, server
server.EVERY = 3600; importer.run()
with TestClient(server.app, base_url="http://127.0.0.1") as app: print(json.dumps({p: app.get("/api/" + p).json() for p in ("now", "live?hours=2", "time?days=7", "costs?days=7", "patterns")}))
"""


def write(path, *rows):
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows), encoding="utf-8")


def codex(sid, cwd, tokens, agent=None, parent=None, script=False):
    source = {"subagent": {"thread_spawn": {"agent_path": "/root/" + agent, "parent_thread_id": parent}}} if agent else "exec" if script else "app"
    call = {"type": "custom_tool_call", "name": "exec", "call_id": "1", "input": "python tools/build.py"}
    return [{"timestamp": stamp(30), "type": "session_meta", "payload": {"id": sid, "timestamp": stamp(30), "cwd": str(cwd), "source": source}}, {"timestamp": stamp(30), "type": "event_msg", "payload": {"type": "task_started"}},
            {"timestamp": stamp(28), "type": "response_item", "payload": call}, {"timestamp": stamp(25), "type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": "1", "output": ""}},
            {"timestamp": stamp(24), "type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {"input_tokens": tokens, "cached_input_tokens": 0, "output_tokens": 5}}}}, {"timestamp": stamp(24), "type": "event_msg", "payload": {"type": "task_complete"}}]


def claude(cwd, tokens):
    return [{"type": "user", "timestamp": stamp(20), "cwd": str(cwd), "message": {"content": "Go on."}},
            {"type": "assistant", "timestamp": stamp(18), "cwd": str(cwd), "message": {"id": "m", "model": "claude-x", "stop_reason": "end_turn", "content": [{"type": "text", "text": "."}], "usage": {"input_tokens": tokens, "output_tokens": 3}}}]


class AnyProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); root = cls.root = Path(cls.tmp.name)
        for name in ("shop", "My blog.v2"): (root / name / ".git").mkdir(parents=True)
        (root / "shop/web").mkdir(); (root / "shop-fix").mkdir(); (root / "shop-fix/.git").write_text("gitdir: %s\n" % (root / "shop/.git/worktrees/shop-fix"))
        write(root / "codex/a.jsonl", *codex("a", root / "shop", 100)); write(root / "codex/b.jsonl", *codex("b", root / "shop", 40, "tests", "a")); write(root / "codex/c.jsonl", *codex("c", root / "shop/web", 7))
        write(root / "codex/d.jsonl", *codex("d", root / "shop-fix", 5)); write(root / "codex/e.jsonl", *codex("e", root / "gone", 3))
        write(root / "codex/f.jsonl", *codex("f", root / "shop-wt/T-1", 2, script=True)); write(root / "codex/g.jsonl", *codex("g", root / "shop-wt/T-2", 1, script=True))          # worktrees that are gone
        write(root / "claude/x-My-blog-v2/s.jsonl", *claude(root / "My blog.v2", 60))

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def ask(self, repo=None, database="factory_any"):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FACTORY_")} | {"FACTORY_DATA": str(self.root / "data"), "FACTORY_CODEX_LOGS": str(self.root / "codex"), "FACTORY_CLAUDE_LOGS": str(self.root / "claude"), "FACTORY_DATABASE_URL": cluster.fresh(database)}
        done = subprocess.run([sys.executable, "-W", "ignore", "-c", ASK], cwd=cluster.HOME, env=env | ({"FACTORY_REPO": str(repo)} if repo else {}), capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:]); return json.loads(done.stdout.splitlines()[-1])

    def test_every_project_on_the_pc(self):
        got = self.ask(); now, live, time, costs = got["now"], got["live?hours=2"], got["time?days=7"], got["costs?days=7"]
        self.assertEqual((now["tickets"], now["project"], now["problem"]), ([], None, ""))
        self.assertEqual({f["folder"]: f["new_input"] for f in costs["folders"]}, {"shop": 155, "My blog.v2": 60, "gone": 3})          # a folder inside, a helper and a worktree all count for the repository
        self.assertEqual({p["id"]: p["kinds"].get("run") for p in time["projects"]}, {"shop": 1080, "My blog.v2": None, "gone": 180})
        self.assertEqual(sorted((x["name"].split()[0], x["about"]) for x in live["lanes"] if x["lead"]), [("Claude", "My blog.v2"), ("Codex", "gone"), ("Codex", "shop"), ("Codex", "shop"), ("Codex", "shop")])
        self.assertEqual([(x["name"], x["about"]) for x in live["lanes"] if not x["lead"]], [("Tests", None), ("Codex from a script", "shop"), ("Codex from a script", "shop")])          # both at once, so two rows, but one group
        self.assertEqual(len({x["group"] for x in live["lanes"] if x["name"] == "Codex from a script"}), 1)

    def test_one_folder_without_tickets(self):
        for name, tokens in (("shop", 155), ("My blog.v2", 60)):
            got = self.ask(self.root / name); self.assertEqual((got["now"]["project"], got["now"]["tickets"], got["now"]["problem"]), (name, [], ""))
            self.assertEqual(sum(w["new_input"] for w in got["costs?days=7"]["work"]), tokens); self.assertTrue(got["live?hours=2"]["lanes"])


if __name__ == "__main__": unittest.main()
