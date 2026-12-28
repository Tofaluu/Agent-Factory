"""Writes session logs as Codex, Claude Code and Antigravity do, for the made-up project."""

import json
import random
import sqlite3
from contextlib import closing
from datetime import timedelta

FILES = ("booking.py", "fares.py", "piers.sql", "Timetable.tsx", "SeatMap.tsx")
SCRIPTS = ("test_booking.py", "test_booking.py", "check.py", "check.py", "test_search_speed.py")
SAID = {
    "check.py": "Run every check on the new booking prices",
    "test_booking.py": "Test that a booking still works",
    "test_search_speed.py": "Measure how fast the search answers",
}
ERRORS = {
    "check.py": "PermissionError: [Errno 13] Permission denied: 'build/report.json'",
    "test_booking.py": "AssertionError: 2 seats sold, 1 expected",
    "test_seat_map.py": "AssertionError: seat 14B is taken but shown as free",
}
FAILS = 0.18  # how often a command ends with an error


def iso(at):
    return at.isoformat().replace("+00:00", "Z")


def spells(rng, begin, end):
    """What an agent does between two moments: thinks, then writes a file or runs a script, again and again. Yields
    when each step begins, its kind, its file or script and its seconds."""
    at = begin
    while True:
        think, kind = rng.randint(15, 100), rng.choice(("write", "write", "run"))
        script = rng.choice(SCRIPTS)
        takes = rng.randint(90, 280) if script == "check.py" else rng.randint(20, 90)
        writes = rng.randint(20, 90) if kind == "write" else 0
        if at + timedelta(seconds=think + writes + takes) > end:
            return
        at += timedelta(seconds=think)
        yield at, "think", "", 0
        at += timedelta(seconds=writes)
        if kind == "write":
            yield at, "write", rng.choice(FILES), 1
        else:
            yield at, "run", script, takes
            at += timedelta(seconds=takes)


class Log:
    def __init__(self, rng=None):
        self.lines, self.calls, self.rng = [], 0, rng or random.Random(7)

    def put(self, at, line):
        self.lines.append((at, {"timestamp": iso(at)} | line))

    def text(self):
        ordered = sorted(self.lines, key=lambda line: line[0])
        return "".join(json.dumps(line, separators=(",", ":")) + "\n" for _, line in ordered)

    def step(self, at, kind, name, takes, failed=False):
        self.calls += 1
        call = f"call-{self.calls}"
        self.call(at, call, kind, name)
        if takes is not None:
            self.answer(at + timedelta(seconds=takes), call, kind, failed, name)

    def steps(self, begin, end):
        for at, kind, name, takes in spells(self.rng, begin, end):
            if kind == "think":
                self.thought(at)
            else:
                self.step(at, kind, name, takes, kind == "run" and self.rng.random() < FAILS)


class Codex(Log):
    def __init__(self, name, at, folder, agent="", parent=None, rng=None):
        super().__init__(rng)
        self.new = 0
        spawn = {"agent_path": "/root/" + agent, "parent_thread_id": parent}
        source = {"subagent": {"thread_spawn": spawn}} if agent else "app"
        head = {"id": name, "timestamp": iso(at), "cwd": str(folder), "source": source}
        self.put(at, {"type": "session_meta", "payload": head})
        self.put(at, {"type": "turn_context", "payload": {"model": "gpt-6.2-sol"}})

    def event(self, at, kind, **more):
        self.put(at, {"type": "event_msg", "payload": {"type": kind} | more})

    def item(self, at, kind, **more):
        self.put(at, {"type": "response_item", "payload": {"type": kind} | more})

    def thought(self, at):
        self.item(at, "reasoning")

    def call(self, at, call, kind, name):
        patch = f"*** Begin Patch\n*** Update File: src/{name}\n"
        tool, given = ("apply_patch", patch) if kind == "write" else ("exec", "python tools/" + name)
        self.item(at, "custom_tool_call", name=tool, call_id=call, input=given)

    def answer(self, at, call, kind, failed, name=""):
        told = {"exit_code": int(failed), "output": ERRORS.get(name, "") if failed else ""}
        said = json.dumps(told) if kind == "run" else "Done"
        self.item(at, "custom_tool_call_output", call_id=call, output=said)

    def used(self, at, new, reused, limit=None):
        """Codex writes running totals."""
        total = {
            "input_tokens": new + reused,
            "cached_input_tokens": reused,
            "output_tokens": new // 12,
        }
        more = {}
        if limit:
            window = {"used_percent": limit[0], "window_minutes": 10080, "resets_at": limit[1]}
            more = {"rate_limits": {"primary": window}}
        self.event(at, "token_count", info={"total_token_usage": total}, **more)

    def says(self, at, text):
        self.item(at, "message", role="assistant", phase="commentary", content=[{"text": text}])

    def asks(self, at, text):
        self.item(at, "message", role="user", content=[{"text": text}])

    def work(self, begin, end, tokens, running=None, ends=True, says="", asked=""):
        self.event(begin, "task_started")
        if asked:
            self.asks(begin + timedelta(seconds=1), asked)
        if says:
            self.says(begin + timedelta(seconds=5), says)
        self.steps(begin, end)
        self.spend(begin, end, tokens)
        if running:
            self.step(max(begin, end - timedelta(seconds=40)), "run", running, None)
        elif ends:
            self.event(end, "task_complete")

    def spend(self, begin, end, until):
        """Tokens grow evenly from what was used so far."""
        steps = max(1, int((end - begin).total_seconds() // 120))
        for n in range(1, steps + 1):
            new = self.new + (until - self.new) * n // steps
            self.used(begin + (end - begin) * n / steps, new, new * 14)
        self.new = until

    def circles(self, begin, end, script, tokens):
        """The same test fails again and again, with a small edit in between."""
        at = begin
        while at + timedelta(seconds=330) < end:
            self.thought(at + timedelta(seconds=70))
            self.step(at + timedelta(seconds=110), "write", "SeatMap.tsx", 1)
            self.step(at + timedelta(seconds=130), "run", script, 95, failed=True)
            at += timedelta(seconds=260)
        self.spend(begin, end, tokens)
        self.step(at + timedelta(seconds=60), "run", script, None)


class Claude(Log):
    def __init__(self, name, folder, rng=None):
        super().__init__(rng)
        self.name, self.folder, self.before = name, str(folder), []

    def put(self, at, line):
        super().put(at, {"cwd": self.folder} | line)

    def said(self, at, part, stop=None):
        self.calls += 1
        rng = self.rng
        use = {
            "input_tokens": rng.randint(200, 4000),
            "cache_read_input_tokens": rng.randint(30_000, 90_000),
            "output_tokens": 300,
        }
        message = {"id": f"{self.name}-{self.calls}", "model": "claude-opus-5-6", "stop_reason": stop}
        self.put(at, {"type": "assistant", "message": message | {"content": [part], "usage": use}})

    def heard(self, at, content):
        self.put(at, {"type": "user", "message": {"content": content}})

    def thought(self, at, stop=None):
        self.said(at, {"type": "text", "text": "."}, stop)

    def call(self, at, call, kind, name):
        tool, given = (
            ("Edit", {"file_path": "src/" + name})
            if kind == "write"
            else ("Bash", {"command": "python tools/" + name, "description": SAID.get(name, "")})
        )
        self.said(at, {"type": "tool_use", "id": call, "name": tool, "input": given})

    def answer(self, at, call, kind, failed, name=""):
        result = {"type": "tool_result", "tool_use_id": call, "is_error": failed}
        self.heard(at, [result | {"content": "Exit code 1\n" + ERRORS.get(name, "") if failed else "ok"}])

    def titled(self, title):
        self.before.append(lambda at: self.put(at, {"type": "ai-title", "aiTitle": title}))

    def planned(self, steps, done):
        """Its own list of steps, of which the first are done."""

        def plan(at):
            states = ["completed"] * done + ["in_progress"] + ["pending"] * (len(steps) - done - 1)
            todos = [{"content": text, "status": state} for text, state in zip(steps, states, strict=True)]
            self.said(at, {"type": "tool_use", "id": "plan", "name": "TodoWrite", "input": {"todos": todos}})
            self.answer(at + timedelta(seconds=1), "plan", "write", False)

        self.before.append(plan)

    def work(self, begin, end, running=None, asked="Go on.", says=""):
        self.heard(begin, asked)
        if says:
            self.said(begin + timedelta(seconds=8), {"type": "text", "text": says})
        for number, tell in enumerate(self.before, 1):
            tell(begin + timedelta(seconds=number * 2))
        self.before = []
        self.steps(begin + timedelta(seconds=10), end)
        if running:
            self.step(max(begin, end - timedelta(seconds=40)), "run", running, None)
        else:
            self.thought(end, stop="end_turn")


class Agy(Log):
    """Every line is a step, and the answers come in the order of the calls."""

    def put(self, at, line):
        self.lines.append(
            (at, {"step_index": len(self.lines), "status": "DONE", "created_at": iso(at)} | line)
        )

    def said(self, at, text="", calls=()):
        use = {"input_tokens": self.rng.randint(1500, 9000), "output_tokens": self.rng.randint(150, 900)}
        use |= {"cache_read_tokens": self.rng.randint(20_000, 70_000), "model": "gemini-4-hydrogen-high"}
        line = {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": text, "tool_calls": list(calls)}
        self.put(at, line | use)

    def thought(self, at):
        """Its log dates a step when the agent began to write it, so this is when the next one begins."""
        self.wrote = at

    def call(self, at, call, kind, name):
        given = {"Path": "src/" + name, "Content": "."} if kind == "write" else {}
        if kind == "run":
            given = {"CommandLine": "python tools/" + name, "toolSummary": SAID.get(name, "Run " + name)}
        tool = "write_file" if kind == "write" else "run_command"
        args = {key: json.dumps(value) for key, value in given.items()}
        self.begun = at
        self.said(self.wrote if kind == "write" else at, calls=[{"name": tool, "args": args}])

    def answer(self, at, call, kind, failed, name=""):
        told = f"Created At: {iso(self.begun)}\nCompleted At: {iso(at)}\n"
        more = {"exit_code": int(failed)} if kind == "run" else {}
        told += ERRORS.get(name, "") if failed else "Done"
        self.put(self.begun, {"source": "MODEL", "type": "GENERIC", "content": told} | more)

    def text(self):
        return "".join(json.dumps(line, separators=(",", ":")) + "\n" for _, line in self.lines)

    def work(self, begin, end, asked, answer="", running=None):
        words = f"<USER_REQUEST>\n{asked}\n</USER_REQUEST>"
        self.put(begin, {"source": "USER_EXPLICIT", "type": "USER_INPUT", "content": words})
        self.steps(begin + timedelta(seconds=5), end - timedelta(seconds=45))
        if running:
            self.step(end - timedelta(seconds=40), "run", running, None)
        else:
            self.said(end, answer)


def agy_index(path, talks):
    """What Antigravity keeps beside its logs. talks: id, folder and title of each."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        columns = "conversation_id, workspace_uris, parent_conversation_id, title, agent_name"
        db.execute(f"CREATE TABLE conversation_summaries ({columns})")
        rows = [(name, json.dumps([folder.as_uri()]), "", title, "") for name, folder, title in talks]
        db.executemany("INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?)", rows)
        db.commit()
