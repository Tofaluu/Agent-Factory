"""The small parts that need no database: what a log line means, when an agent seems stuck, what slowed the work down,
and getting PostgreSQL."""

import datetime as dt
import hashlib
import io
import json
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from factory import (
    activity,
    agy_log,
    claude_log,
    codex_log,
    commands,
    conclusions,
    config,
    fetched,
    github,
    helpers,
    importer,
    prices,
    pulls,
    sessions,
    state,
    trouble,
    words,
)
from factory.activity import LOOP
from factory.rows import Rows
from factory.state import noted, step

NOON = "2026-01-05T12:%02d:00Z"


def codex(*entries):
    state = {"days": {}, "total": [0, 0, 0]}
    head = {"id": "x", "timestamp": NOON % 0, "cwd": "/shop"}
    for minute, payload in enumerate([head, {"type": "task_started"}, *entries]):
        line = {"timestamp": NOON % minute, "type": "event_msg", "payload": payload}
        codex_log.read(json.dumps(line, separators=(",", ":")).encode(), state)
    return state


def agy(*steps, **who):
    """steps: second, type, what it says, more"""
    state = {"days": {}, "tool": "agy"} | who
    for number, (second, kind, text, more) in enumerate(steps):
        line = {"step_index": number, "type": kind, "content": text, "created_at": clock(second)} | more
        agy_log.read(json.dumps(line).encode(), state)
    return state


def clock(second):
    return f"2026-01-05T{12 + second // 3600}:{second // 60 % 60:02}:{second % 60:02}Z"


def asks_to_run(command, wait=5):
    args = {"CommandLine": json.dumps(command), "WaitMsBeforeAsync": str(wait * 1000)}
    return {"source": "MODEL", "tool_calls": [{"name": "run_command", "args": args}]}


def claude(*entries):
    state = {"days": {}}
    for minute, entry in enumerate(entries):
        line = {"timestamp": NOON % minute, "cwd": "/shop"} | entry
        claude_log.read(json.dumps(line, separators=(",", ":")).encode(), state)
    return state


def uses(tool, given, key="1"):
    part = {"type": "tool_use", "id": key, "name": tool, "input": given}
    message = {"id": "m" + key, "model": "claude", "content": [part], "usage": {"input_tokens": 1}}
    return {"type": "assistant", "message": message}


def gets(text="", key="1", **more):
    part = {"type": "tool_result", "tool_use_id": key, "content": text} | more
    return {"type": "user", "message": {"content": [part]}}


class Lines(unittest.TestCase):
    def test_codex_says_whether_a_command_failed(self):
        call = {"type": "custom_tool_call", "name": "exec", "call_id": "1", "input": "python tools/a.py"}
        for output, failed in (
            ('{"exit_code": 0}', False),
            ('{"exit_code": 1}', True),
            ([{"text": "Script failed\nbecause"}], True),
            ([{"text": "Script completed"}], None),  # does not say how it ended
            ("exit_code: 0\nexit_code: 1", None),  # two commands: which one failed?
        ):
            answer = {"type": "custom_tool_call_output", "call_id": "1", "output": output}
            self.assertEqual([run[3] for run in codex(call, answer)["runs"]], [failed], output)

    def test_claude_says_whether_a_command_failed(self):
        ask = uses("Bash", {"command": "python tools/a.py"})
        for answer, failed in (
            (gets("ok", is_error=False), False),
            (gets("Exit code 1", is_error=True), True),
            (gets("The user refused", is_error=True), None),  # it never ran
            (gets("ok"), None),
        ):
            self.assertEqual([run[3] for run in claude(ask, answer)["runs"]], [failed], answer)

    def test_the_title_and_the_present_step(self):
        todos = [{"content": "Read", "status": "completed"}, {"content": "Build", "status": "in_progress"}]
        state = claude({"type": "ai-title", "aiTitle": "Seat map"}, uses("TodoWrite", {"todos": todos}))
        self.assertEqual((state["goal"], step(state)), ("Seat map", ["Build", 1, 2]))
        state = claude(
            uses("TaskCreate", {"subject": "Read"}, "1"),
            uses("TaskCreate", {"subject": "Build"}, "2"),
            uses("TaskUpdate", {"taskId": "1", "status": "completed"}, "3"),
        )
        self.assertIsNone(step(state), "no step has begun")
        plan = json.dumps({"plan": [{"step": "Test", "status": "in_progress"}]})
        state = codex({"type": "function_call", "name": "update_plan", "call_id": "1", "arguments": plan})
        self.assertEqual(step(state), ["Test", 0, 1])

    def test_the_sentence_in_which_it_says_what_it_does(self):
        def says(text, phase="commentary"):
            return {"type": "message", "role": "assistant", "phase": phase, "content": [{"text": text}]}

        for text, note in (
            ("I’ll check the **lamps** in `town.py`. Then the doors.", "Check the lamps in town.py"),
            ("I'm reading [the map](/C:/private/map.md) now.", "Reading the map now"),
            ("Both tests passed", "Both tests passed"),
        ):
            self.assertEqual(codex(says(text))["note"], note)
        self.assertLessEqual(len(codex(says("word " * 90))["note"]), 141)
        later = codex(says("I'll check the lamps."), says("They all work."), says("Good. I'll paint them."))
        self.assertEqual(later["note"], "Paint them")
        self.assertEqual(codex(says("I'll check the lamps."), says("They work."))["note"], "Check the lamps")
        self.assertNotIn("note", codex(says("All is done.", "final_answer")))
        again = codex(says("I'll check."), {"type": "task_complete"}, {"type": "task_started"})
        self.assertNotIn("note", again, "that was an earlier turn")
        ask = uses("Bash", {"command": "python a.py", "description": "Test the lamps"})
        self.assertEqual(claude(ask)["note"], "Test the lamps")

    def test_a_deleted_step_is_no_step(self):
        plan = [["A", "deleted"], ["B", "completed"], ["C", "in_progress"]]
        self.assertEqual(step({"plan": plan}), ["C", 1, 2])

    def test_a_stopped_background_command_did_not_pass(self):
        for status, failed in (("completed", False), ("failed", True), ("killed", None)):
            behind = gets("started") | {"toolUseResult": {"backgroundTaskId": "b1"}}
            text = f"<task-id>b1</task-id><status>{status}</status>"
            notice = {"type": "queue-operation", "operation": "enqueue", "content": text}
            state = claude(uses("Bash", {"command": "python a.py"}), behind, notice)
            self.assertEqual(state["runs"][-1][3], failed, status)

    def test_two_commands_in_the_background_hold_the_agent_up_only_once(self):
        def behind(key):
            return gets("started", key) | {"toolUseResult": {"backgroundTaskId": "b" + key}}

        def notice(key):
            return {
                "type": "user",
                "message": {"content": f"<task-id>b{key}</task-id><status>completed</status>"},
            }

        def says():
            return {
                "type": "assistant",
                "message": {
                    "id": "x",
                    "usage": {"input_tokens": 1},
                    "stop_reason": "end_turn",
                    "content": [],
                },
            }

        state = {"days": {}}
        for at, entry in (
            (0, uses("Bash", {"command": "python a.py", "description": "Compare the lamps"}, "1")),
            (0, behind("1")),
            (100, uses("Bash", {"command": "python b.py", "description": "Measure the rain"}, "2")),
            (100, behind("2")),
            (200, says()),  # from here nobody works
            (500, notice("2")),
            (520, says()),
            (900, notice("1")),
        ):
            stamp = dt.datetime.fromtimestamp(1777638000 + at, dt.UTC).isoformat()
            claude_log.read(json.dumps(entry | {"timestamp": stamp}, separators=(",", ":")).encode(), state)
        runs = [(r[2], r[1], r[4]["held"], r[4]["said"]) for r in state["runs"]]
        self.assertEqual(
            runs, [(["a.py"], 900, 380, "Compare the lamps"), (["b.py"], 400, 300, "Measure the rain")]
        )

    def test_a_wait_of_codex_has_the_name_of_what_it_waits_for(self):
        state = {}
        activity.begin(state, 0)
        for key, given, answer in (
            ("1", "python tools/a.py", "Script running with cell ID g7:806\nWall time 10 seconds"),
            ("2", "python tools/b.py", "Script running with cell ID g7:807\nWall time 10 seconds"),
            ("3", "python tools/c.py", '{"wall_time_seconds":30.0,"session_id":21312,"output":""}'),
        ):
            at = int(key) * 100
            kind, names = activity.codex_call("exec", given)
            activity.called(state, at, key, kind, names, 10)
            activity.left_running(state, at + 10, at, activity.label(names), answer)
            activity.returned(state, at + 10, key)
        for given, name in (
            ('{"cell_id":"g7:806"}', "a.py"),
            ('{"cell_id":"g7:807","yield_time_ms":1000}', "b.py"),
            ('{"cell_id":"g7:80"}', None),
            ("await eval(load('poll'))(21312,4)", "c.py"),
            ("await eval(load('poll'))(21313,4)", None),
        ):
            found = activity.asks_for(state, 400, given)
            self.assertEqual(found and found[1], name, given)

    def test_a_helper_that_codex_wrote_for_itself(self):
        state = {}
        rest = helpers.remember(
            state,
            "store('game',`async a=>text(await tools.exec_command({cmd:'python tools/game.py '+a}))`);"
            "store('poll',`async id=>text(await tools.write_stdin({session_id:id}))`);"
            "store('ps',`async c=>{let r=await tools.exec_command({cmd:c});await tools.write_stdin({session_id:r.id})}`);"
            "store('event',`async f=>tools.exec_command({cmd:'do{Start-Sleep 2}while(!(Test-Path '+f+'))'})`);text(1);"
            "store('both',`async a=>{await eval(load('game'))(a);await eval(load('poll'))(1)}`);"
            "store('game2',load('game').replace('view','map'))",
        )
        self.assertNotIn("game.py", rest)  # it was only written, not run
        for given, want in (
            ("await eval(load('game'))('view')", (["game.py"], False)),
            ("await eval(load('poll'))(71362,2)", ([], True)),
            ("await eval(load('ps'))(`Get-Date`)", ([], False)),
            ("await eval(load('event'))('a.log')", ([], True)),
            ("await eval(load('both'))('view')", (["game.py"], True)),
            ("await eval(load('game2'))()", (["game.py"], False)),
            ("await eval(load('nobody'))()", ([], False)),
        ):
            self.assertEqual(helpers.used(state, given), want, given)

    def test_a_script_that_starts_another_stands_only_in_front_of_it(self):
        for command, want in (
            ("python tools/lock.py 'the full; check' python tools/check.py --all", ["check.py"]),
            ("python lock.py python a.py; python b.py", ["a.py", "b.py"]),
            ("python a.py && python b.py", ["a.py", "b.py"]),
            ("python a.py\npython b.py", ["a.py", "b.py"]),
            ("python lock.py 'x' cargo", ["lock.py"]),
        ):
            self.assertEqual(activity.scripts(command), want, command)

    def test_a_remark_belongs_only_to_the_command_right_after_it(self):
        state = {}
        activity.begin(state, 1)
        noted(state, "I'll run the tests.")
        for n in (1, 2):
            activity.called(state, n * 10, str(n), "run", ["a.py"], 10)
            activity.returned(state, n * 10 + 5, str(n))
        self.assertEqual([r[4].get("said") for r in state["runs"]], ["Run the tests", None])
        self.assertEqual(state["note"], "Run the tests")  # still what the agent is doing

    def test_errors_go_by_the_time_they_cost(self):
        ran = [
            dict(failed=True, error=e, seconds=s) for e, s in (("KeyError: a", 2), (None, 300), (None, 400))
        ]
        self.assertEqual(
            [(e["name"], e["times"], e["seconds"]) for e in commands.errors(ran)],
            [(None, 2, 700), ("KeyError", 1, 2)],
        )

    def test_a_program_that_is_on_no_list_has_a_name_too(self):
        for command, want in (
            ("cd /x && Rscript --vanilla R/fit.R", ["Rscript fit.R"]),
            ("psql -c 'select 1; drop'", ["psql …"]),
            ("PGPASSWORD=x psql -f sql/load.sql | tail -3", ["psql load.sql"]),
            ('"C:/Program Files/R/bin/R.exe" CMD check', []),
            ("ollama run small", ["ollama run …"]),
            ("cat a.R | grep x; ls", []),
            ("$p='Source/Runtime'; Get-Content $p", []),
            ("t=$(node x.js) ; echo $t", ["x.js"]),
            ("python -X utf8 tools/a.py", ["a.py"]),
        ):
            self.assertEqual(activity.claude_call("Bash", {"command": command})[1], want, command)
        for given in (
            '{"cmd":"Rscript fit.R"}',
            "await tools.exec_command({cmd:`Rscript fit.R`})",
            "Rscript fit.R",
        ):
            self.assertEqual(activity.codex_call("exec", given), ("run", ["Rscript fit.R"]), given)
        self.assertEqual(activity.codex_call("exec", "const stored = 5; text(stored)"), ("run", []))

    def test_the_error_of_a_failed_command(self):
        for text, want in (
            (
                "Exit code 1\nTraceback\n  x\nPermissionError: [WinError 5] Access is denied: 'a'",
                "PermissionError: [WinError 5] Access is denied: 'a'",
            ),
            ("Exit code 1\nerror: no such file\nbye", "error: no such file"),
            (
                '{"exit_code":1,"output":"a\\r\\njson.JSONDecodeError: bad\\r\\n"}',
                "json.JSONDecodeError: bad",
            ),
            ('{"exit_code":1,"output":"KeyError: 5"}', "KeyError: 5"),
            ("Exit code 1\n2 errors: see above\nErrors found", None),
        ):
            self.assertEqual(activity.error_of(text), want)

    def test_a_helper_that_reported_is_finished_whatever_it_left_running(self):
        behind = gets("started") | {"toolUseResult": {"backgroundTaskId": "b1"}}
        state = claude(
            uses("Bash", {"command": "python server.py"}, "1"),
            behind,
            uses("SubagentHandback", {}, "2"),
            gets(key="2"),
        )
        self.assertEqual((state["done"], state["bg"]), (True, {}))


class AnyWorkflow(unittest.TestCase):
    """Nothing may depend on the tools or the words of the project that this app was first made for."""

    def test_the_tools_of_other_languages_have_names(self):
        for command, names in (
            ("cargo test --release && cargo clippy", ["cargo test", "cargo clippy"]),
            ("cd api; go test ./...", ["go test"]),
            ("dotnet build App.sln", ["dotnet build"]),
            ("./gradlew clean assembleDebug", ["gradle assembledebug"]),
            ("mvn -q verify", ["mvn verify"]),
            ("pnpm run test:unit", ["pnpm test:unit"]),
            ("npm run build", ["npm build"]),
            ("yarn test", ["yarn test"]),
            ("npx tsc --noEmit", ["tsc"]),
            ("make -j8 check", ["make check"]),
            ("docker compose up -d", ["docker compose up"]),
            ("bash scripts/release.sh", ["release.sh"]),
            ("node tools/seed.mjs", ["seed.mjs"]),
            ('tools.exec_command({cmd:"cargo build"})', ["cargo build"]),
            ("uv run pytest -q", ["pytest"]),
            ("rg 'cargo test' docs", []),
            ("git commit -m 'make tests go faster'", []),
            ("cat Makefile", []),
            ("rg -n 'Say it|make small|ruff|Hello' src", []),
        ):
            self.assertEqual(activity.scripts(command), names, command)

    def test_other_words_for_the_same_result(self):
        for text, said in (
            ("Changes requested\n- x", "changes needed"),
            ("**Verdict:** needs work", "changes needed"),
            ("LGTM", "approved"),
            ("Approve", "approved"),
            ("green\nI approve the code and tests.", "approved"),
            ("I read it.", "no clear verdict"),
        ):
            self.assertEqual(words.verdict(text), said)
        for text, starts in (
            ("Closed", "done"),
            ("completed 2026-01-05", "done"),
            ("cancelled", "shelved"),
            ("blocked, waits for a human", "blocked: needs owner"),
            ("in progress", "in progress"),
            ("blocked (owner decision)", "blocked: needs owner"),
            ("blocked: needs orchestrator (the owner dropped the card)", "blocked: needs orchestrator"),
        ):
            self.assertTrue(words.status(text).startswith(starts), text)
        for text in ("- **Status:** open", "status: open", "* Status: open", "**Status**: open"):
            self.assertEqual(words.field("# T\n" + text + "\n", "Status"), "open", text)

    def test_what_a_ticket_waits_for(self):
        for status, said in (
            (
                "blocked: needs owner (red or blue (dark)? Both work). See C-2 (merged)",
                "red or blue (dark)? Both work",
            ),
            ("blocked, waits for a human", "waits for a human"),
            ("blocked: needs owner", None),
            ("needs a decision: red or blue?", "red or blue?"),
            ("on hold until May", "until May"),
            ("blocked: needs owner (never closed", "never closed"),
            ("done (merged)", None),
            ("in progress (round 2)", None),
        ):
            self.assertEqual(words.waits(status), said, status)

    def test_what_a_ticket_is_for(self):
        fields = "# C-1 Lamps\n\n- **Status:** open (soon, I hope)\n- **Assigned:** codex\n\n"
        for text, said in (
            (fields + "Some words that stand first.\n\n## Goal\n\nLamps light\nthe **whole** pier.\n\nMore.", "Lamps light the whole pier."),
            ("This pull request was posted by a robot for Ann.\n\nThe lamps go on at dusk.", "The lamps go on at dusk."),
            (fields + "The lamps go on at dusk.", "The lamps go on at dusk."),
            (fields + '## Intention\n\nThe owner: "it is dark".\nSo add lamps.', 'The owner: "it is dark". So add lamps.'),
            ("<!-- Tell us what it does here -->\n## Summary\n\n- Adds [lamps](http://x) to `pier.py`\n- Tests them\n\n## Test", "Adds lamps to `pier.py` Tests them"),
            (fields, None),
            ("", None),
            (None, None),
        ):  # fmt: skip
            self.assertEqual(words.about(text), said)
        self.assertEqual(
            words.about('*"Why so slow"*, they said of 3 * 4 * 5'), '"Why so slow", they said of 3 * 4 * 5'
        )
        long = words.about("One sentence of some length stands here. " * 20)
        self.assertTrue(200 < len(long) <= 360 and long.endswith("here."), long)

    def test_the_places_of_the_records_can_be_changed(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(config, "DATA", Path(folder)):
            self.assertEqual(config.arranged()["tickets"], "docs/tickets")
            (Path(folder) / "settings.json").write_text('{"tickets": "issues"}')
            self.assertEqual(
                (config.arranged()["tickets"], config.arranged()["notes"]), ("issues", "STATE.md")
            )
            (Path(folder) / "settings.json").write_text("{")
            with self.assertRaisesRegex(RuntimeError, "not valid JSON"):
                config.arranged()
        with mock.patch.dict(config.PLACES, worktrees="../{project}/trees"):
            self.assertEqual(config.trees_of(Path("/a/shop")), Path("/a/shop/trees"))


class Kept(unittest.TestCase):
    def test_what_an_older_version_read_from_a_log_that_is_gone(self):
        rows = mock.Mock()
        sessions.put_activity(
            rows, "codex:x", {"runs": [[1000, 5, ["a.py"]], [2000, 5, ["a.py"], True]]}, False
        )
        self.assertEqual([call.kwargs["failed"] for call in rows.put.call_args_list], [None, True])


class Trouble(unittest.TestCase):
    def runs(self, *failed, name="a.py"):
        return [[1000 + 60 * n, 10, [name], bad] for n, bad in enumerate(failed)]

    def of(self, runs=(), doing=(2000, 2000, "think", ""), now=2000, **state):
        return trouble.of(
            {"runs": runs, "turn": 1, "seen": now} | state, list(doing), {"a.py": (60, 400)}, now
        )

    def test_the_same_command_fails_again_and_again(self):
        self.assertEqual(
            self.of(self.runs(False, True, True, True)), {"kind": "failing", "name": "a.py", "times": 3}
        )
        self.assertIsNone(self.of(self.runs(True, True, False, True)), "it passed in between")
        self.assertIsNone(self.of(self.runs(True, True, None)), "the log does not say how it ended")
        self.assertIsNone(self.of(self.runs(True, True, True), now=9000), "that was long ago")
        self.assertIsNone(self.of(self.runs(True, True, True), now=2500), "it does something else since")
        trying = self.of(self.runs(True, True, True), (2400, 2500, "run", "a.py"), now=2500)
        self.assertEqual(trying["times"], 3)
        several = [
            [start, took, ["a.py", "b.py"], bad] for start, took, _, bad in self.runs(True, True, True)
        ]
        self.assertIsNone(self.of(several), "which of the two failed is not known")

    def test_a_command_takes_much_longer_than_usual(self):
        doing = (1000, 2000, "run", "a.py")
        self.assertEqual(self.of(doing=doing), {"kind": "slow", "name": "a.py", "times": 17})
        self.assertIsNone(self.of(doing=doing, turn=None), "a server in the background may")
        self.assertIsNone(self.of(doing=(1700, 2000, "run", "a.py")), "five minutes are nothing")
        polled = {"c": [1900, "run", "a.py", 1000, ["a.py"]]}
        self.assertEqual(self.of(doing=(1900, 2000, "run", "a.py"), open=polled)["kind"], "slow")
        varies = trouble.of({"turn": 1, "seen": 2000}, list(doing), {"a.py": (60, 900)}, 2000)
        self.assertIsNone(varies, "it took nearly as long before")
        self.assertIsNone(self.of(doing=(1000, 2000, "run", "new.py")), "nobody knows what is usual")

    def test_no_sign_of_life(self):
        self.assertEqual(self.of(seen=1200), {"kind": "quiet", "name": "", "times": 13})
        self.assertIsNone(self.of(seen=1900))


class Conclusions(unittest.TestCase):
    def command(self, name, seconds, failed=0, failed_seconds=0):
        return {
            "name": name,
            "times": 9,
            "seconds": seconds,
            "known": 9,
            "failed": failed,
            "failed_seconds": failed_seconds,
        }

    def test_one_of_each_kind_and_the_most_expensive_first(self):
        commands = [
            self.command("slow.py", 9000, 5, 4000),
            self.command("bad.py", 2000, 4, 1500),
            self.command("worse.py", 1800, 2, 1800),  # only twice
        ]
        tickets = [{"id": "A-1", "seconds": 5000}, {"id": "A-2", "seconds": 7000}]
        found = conclusions.draw(commands, tickets)
        self.assertEqual([f["kind"] for f in found], ["slow", "again", "failing"])
        self.assertEqual((found[1]["id"], found[2]["name"], found[2]["seconds"]), ("A-2", "bad.py", 1500))
        self.assertEqual(conclusions.draw([], []), [])

    def test_a_chain_counts_for_a_script_only_when_that_explains_the_time(self):
        def row(names, times, usual, failed=0):
            return dict.fromkeys(commands.SUMS, 0) | dict(
                names=names, times=times, usual=usual, seconds=times * usual, known=times, failed=failed
            )

        rows = [
            row(["check.py"], 4, 100),
            row(["check.py", "git push"], 1, 120, 1),  # as long as the check alone
            row(["check.py", "slow.py"], 2, 900),  # nobody knows how long slow.py takes
            row(["a.py", "slow.py"], 1, 300),
            row(["check.py", LOOP], 1, 700),
            row(["git push"], 3, 5),
            row([], 1, 999),
        ]
        found = commands.by_script(rows)
        self.assertEqual(
            [(c["name"], c["times"], c["seconds"], c["failed"], c["alone"]) for c in found],
            [
                ("slow.py and more", 3, 2100, 0, None),
                ("check.py and more", 1, 700, 0, 100),
                ("check.py", 5, 520, 1, 100),
                ("git push", 3, 15, 0, 5),
            ],
        )
        self.assertEqual(sum(c["seconds"] for c in found), sum(r["seconds"] for r in rows if r["names"]))
        self.assertEqual([c["loop"] for c in found], [0, 1, 0, 0])
        known = [row(["quick.py"], 3, 4), row(["long.py"], 3, 90), row(["quick.py", "long.py"], 2, 900)]
        self.assertEqual(commands.by_script(known)[0]["name"], "long.py and more")
        quick = [
            row(["quick.py"], 3, 4),
            row(["quick.py", "tests.py"], 2, 900),
            row(["quick.py", "b.py"], 2, 700),
        ]
        self.assertEqual(
            [c["name"] for c in commands.by_script(quick)], ["tests.py and more", "b.py and more", "quick.py"]
        )
        ran = [
            dict(
                names=n,
                seconds=s,
                took=s,
                said=None,
                error=None,
                failed=f,
                ticket=t,
                title=t,
                folder=o,
                tool="codex",
                agent=a,
            )
            for n, s, f, t, o, a in (
                (["check.py"], 100, None, "A-1", None, "builder"),
                (["check.py"], 200, True, None, "shop", "builder"),
                (["check.py", "git push"], 300, False, "A-1", None, "codex"),
                (["check.py", "slow.py"], 350, None, "A-1", None, "codex"),
            )
        ]
        one = commands.of_script(rows, ran, "check.py")
        self.assertEqual((one["usual"], one["longest"], one["together"]), (200, 300, []))
        told = [(t["name"], t["ticket"], t["times"], t["seconds"], t["failed"]) for t in one["tickets"]]
        self.assertEqual(told, [("A-1", "A-1", 2, 400, 0), ("shop", None, 1, 200, 1)])
        self.assertEqual(
            [(a["name"], a["seconds"]) for a in one["agents"]], [("builder", 300), ("codex", 300)]
        )
        chain = commands.of_script(rows, ran, "slow.py and more")
        self.assertEqual([(t["name"], t["seconds"]) for t in chain["together"]], [("check.py, slow.py", 350)])
        self.assertIsNone(commands.of_script(rows, ran, "nothing.py"))
        many = [ran[0] | {"ticket": f"B-{n}", "seconds": 20 - n} for n in range(10)] + [
            ran[0] | {"ticket": None}
        ]
        rest = commands.shares(many, lambda r: r["ticket"], ("ticket",))[commands.MOST :]
        self.assertEqual(
            [(r["rest"], r["times"], r["seconds"]) for r in rest], [("none", 1, 100), ("small", 2, 23)]
        )

    def test_a_command_that_waits(self):
        for command, want in (
            ("until test -f x; do sleep 5; done", ("wait", [])),
            ("until test -f x; do sleep 5; done; python a.py", ("run", ["a.py", LOOP])),
            ("while (Get-Process x) { Start-Sleep 5 }", ("wait", [])),
            ("gh run watch 12", ("wait", [])),
            ("sleep 2; python a.py", ("run", ["a.py"])),
            ("python a.py --sleep", ("run", ["a.py"])),
            ("cat > w.sh <<'E'\nwhile true; do sleep 9; done\nE\npython a.py", ("run", ["a.py"])),
        ):
            self.assertEqual(activity.claude_call("Bash", {"command": command}), want, command)

    def test_a_command_came_again_when_no_edit_was_between(self):
        runs = [
            [10, 5, ["check.py"], None],
            [20, 5, ["check.py"], None],  # again
            [40, 5, ["check.py", "a.py"], None],  # after an edit
            [50, 5, ["a.py"], None],  # again, as a part of the one before
            [60, 5, [], None],
        ]
        state = {"runs": runs, "acts": [[30, 32, "write", "x.py", ""], [34, 36, "think", "", ""]]}
        self.assertEqual(sessions.run_again(state), {1, 3})

    def test_a_script_that_starts_agents_is_noticed(self):
        def state(name, starts, took=600):
            return {"runs": [[s, took, [name], None] for s in starts]}

        starts = [k * 1000 for k in range(1, 9)]
        begun = [s + 40 for s in starts[:6]]
        found = sessions.launchers(
            [
                state("start.py", starts),
                state("check.py", [s + 300 for s in starts]),
                state("quick.py", starts, 30),
            ],
            begun,
        )
        self.assertEqual(found, {"start.py"})

    def test_a_mark_for_other_programs_is_no_sentence(self):
        for said, note in (
            ("[WAVE]", None),
            ("[WAVE] Reading the ticket now.", "Reading the ticket now"),
            ("Done.", None),
        ):
            state = {}
            noted(state, said)
            self.assertEqual((state.get("note") or "").rstrip(".") or None, note, said)

    def test_a_helper_is_known_by_what_it_was_asked(self):
        for text, said in (
            ("Rate a software project honestly. You did not build it.", "Rate a software project honestly"),
            (
                "You are an independent code reviewer. You did not write it. Find real mistakes: x.",
                "Find real mistakes",
            ),
            (
                "You are the reviewer of ticket A-7 (gift cards) for the shop. Try hard.",
                "Reviewer of ticket A-7 (gift cards) for the shop",
            ),
            (
                "Build ticket F-6 in the git worktree C:\\Users\\me\\F-6 (branch F-6). Read README.md first.",
                "Build ticket F-6 (branch F-6)",
            ),
            ("Read README.md first. It is an app. Fix the two lamps.", "Fix the two lamps"),
            ("You are a blind judge. Folder: C:/x/y . Judge the packets now.", "Judge the packets now"),
            ("", None),
        ):
            known = {}
            state.tasked(known, text)
            self.assertEqual(known.get("task"), said)


def pull(number, **more):
    return {
        "number": number, "title": "Fix the lamps", "url": "https://github.com/a/b/pull/%d" % number,
        "state": "merged", "created": "2026-05-01T08:00:00Z", "updated": "2026-05-01T12:00:00Z",
        "closed": "2026-05-01T12:00:00Z", "branch": "codex/lamps", "author": "ann",
        "merge": ["fff", "2026-05-01T12:00:00Z"], "issues": [], "commits": [], "reviews": [], "comments": [],
        "mine": True, "forced": [],
    } | more  # fmt: skip


def commit(sha, hour, checks=(), written=None):
    at = "2026-05-01T%02d:00:00Z" % hour
    written = "2026-05-01T%02d:00:00Z" % (written or hour)
    return {
        "sha": sha,
        "at": at,
        "written": written,
        "subject": sha,
        "names": ["Ann"],
        "checks": list(checks),
    }


def review(hour, state, by="bot", asked=(), said=None):
    at = "2026-05-01T%02d:00:00Z" % hour
    return {"at": at, "by": by, "state": state, "said": said, "text": "", "asked": list(asked)}


class FromGitHub(unittest.TestCase):
    def fill(self, pulls_, issues=()):
        rows, worked = Rows(), {}
        kept = {"pulls": {p["number"]: p for p in pulls_}, "issues": {i["number"]: i for i in issues}}
        with (
            mock.patch.object(github, "wanted", return_value=True),
            mock.patch.object(github, "kept", return_value=kept),
        ):
            ids, branches = pulls.fill(rows, importer.attempt, worked)
        return rows, ids, branches

    def test_no_findings_beside_remarks_on_the_code_is_no_approval(self):
        one = {
            "at": "2026-05-01T09:00:00Z",
            "by": "bot",
            "state": "COMMENTED",
            "said": "approved",
            "text": "",
        }
        for now, asked, later, want in (
            ("COMMENTED", [], [], "approved"),
            ("COMMENTED", [["a.py", "Close the file.", None]], [], "no clear verdict"),
            ("COMMENTED", [["a.py", "Close the file.", None]], ["2026-05-01T10:00:00Z"], "changes needed"),
            ("APPROVED", [["a.py", "Close the file.", None]], [], "approved"),
        ):
            got = pulls.result(one | {"state": now, "asked": asked}, "eve", [pulls.when(x) for x in later])
            self.assertEqual(got["said"], want)

    def test_one_bot_without_findings_does_not_speak_for_the_other(self):
        def said(by, words_, state="COMMENTED"):
            return {
                "at": "2026-05-01T09:00:00Z",
                "by": by,
                "state": state,
                "said": words_,
                "text": "",
                "asked": [],
            }

        safe, unsure = said("a", "approved"), said("b", "no clear verdict")
        for reviews, want in (
            ([safe], "approved"),
            ([safe, unsure], "no clear verdict"),
            ([safe, unsure, said("ann", None, "APPROVED")], "approved"),
        ):
            one = pull(1, state="open", author="eve", commits=[commit("a", 8)], reviews=reviews)
            rows, _, _ = self.fill([one])
            found = [a["outcome"] for a in rows.get("attempts").values() if a["role"] == "review"]
            self.assertEqual(found, [want])

    def test_optional_remarks_and_those_let_be_send_nothing_back(self):
        for text, want in (
            ("**Nothing blocking.** The comments below are optional.", True),
            ("\U0001f7e1 (optional) Convention: a name.", True),
            ("nit: a space", True),
            ("This is not optional.", False),
        ):
            self.assertEqual(words.optional(text), want, text)
        self.assertEqual(
            words.review_said("**Nothing blocking.** Optional comments below.", True), "approved"
        )
        bot = {
            "at": "2026-05-01T09:00:00Z",
            "by": "bot",
            "state": "COMMENTED",
            "said": "changes needed",
            "text": "",
            "asked": [],
        }
        yes = bot | {"by": "ann", "state": "APPROVED", "said": None}
        for now, commits, want in (
            ("merged", [commit("a", 8)], ["approved"]),
            ("open", [commit("a", 8)], ["changes needed"]),
            ("merged", [commit("a", 8), commit("b", 10)], ["changes needed"]),
        ):
            rows, _, _ = self.fill([pull(1, state=now, author="eve", commits=commits, reviews=[bot, yes])])
            found = [a["outcome"] for a in rows.get("attempts").values() if a["role"] == "review"]
            self.assertEqual(found, want)

    def test_the_main_branch_of_a_stranger_is_not_ours(self):
        _, _, branches = self.fill([pull(1, branch="main", elsewhere=True), pull(2, branch="lamps")])
        self.assertEqual(list(branches), ["lamps"])

    def test_who_asked_for_changes_must_take_it_back(self):
        def said(by, state, hour):
            at = "2026-05-01T%02d:00:00Z" % hour
            return {"at": at, "by": by, "state": state, "said": None, "text": "", "asked": []}

        reviews = [said("ann", "CHANGES_REQUESTED", 9), said("bot", "APPROVED", 11)]
        commits = [commit("a", 8), commit("b", 10)]
        for now, then, last in (
            ("open", [], "no clear verdict"),
            ("open", [said("ann", "APPROVED", 11)], "approved"),
            ("merged", [], "approved"),
        ):
            one = pull(1, state=now, author="eve", commits=commits, reviews=reviews + then)
            rows, _, _ = self.fill([one])
            found = [a["outcome"] for a in rows.get("attempts").values() if a["role"] == "review"]
            self.assertEqual(found, ["changes needed", last])

    def test_reviews_builds_and_checks_of_a_pull_request(self):
        slow = ["lint", "TIMED_OUT", "2026-05-01T09:00:00Z", "2026-05-01T09:10:00Z"]
        good = ["unit", "SUCCESS", "2026-05-01T09:00:00Z", "2026-05-01T09:01:00Z"]
        rows, ids, branches = self.fill(
            [
                pull(
                    12,
                    commits=[commit("a1", 9, [slow, good]), commit("a2", 11)],
                    reviews=[
                        review(10, "COMMENTED", asked=[["src/lamp.py", "The lamp stays on.", None]]),
                        review(10, "COMMENTED", "bot2", asked=[["src/lamp.py", "No test.", "missing_test"]]),
                        review(10, "COMMENTED", "ann", asked=[["src/lamp.py", "My own note.", None]]),
                        review(12, "APPROVED", "bob"),
                    ],
                )
            ]
        )
        self.assertEqual(ids, {"PR-12"})
        self.assertEqual(rows.get("tickets")["PR-12"]["assigned"], "codex")  # as the branch says
        said = [(a["role"], a["outcome"], a["actor"]) for a in rows.get("attempts").values()]
        self.assertEqual(
            said,
            [
                ("check", "failed", "GitHub"),
                ("build", "handed over", "codex"),
                ("review", "changes needed", "bot, bot2"),  # one round, and commits followed
                ("build", "handed over", "codex"),
                ("review", "approved", "bob"),
            ],
        )
        found = [(f["suggested_topic"], f["summary"]) for f in rows.get("findings").values()]
        self.assertEqual(found, [("src/lamp.py", "The lamp stays on."), ("src/lamp.py", "No test.")])
        checks = {c["suite"]: (c["passed"], c["reason"]) for c in rows.get("check_results").values()}
        self.assertEqual(checks, {"lint": (False, "timed out"), "unit": (True, None)})
        self.assertEqual([c["is_merge"] for c in rows.get("commits").values()], [False, False, True])

    def test_an_issue_counts_only_without_a_pull_request(self):
        def issue(number, state, reason=None):
            url, at = "https://github.com/a/b/issues/%d" % number, "2026-05-01T08:00:00Z"
            return {
                "number": number,
                "title": "x",
                "url": url,
                "state": state,
                "stateReason": reason,
                "updated": at,
            }

        issues = [issue(1, "OPEN"), issue(2, "OPEN"), issue(3, "CLOSED", "NOT_PLANNED")]
        rows, ids, _ = self.fill([pull(5, issues=[2], state="open", closed=None, merge=None)], issues)
        self.assertEqual(
            {t["id"]: t["status"] for t in rows.get("tickets").values()},
            {"PR-5": "review", "ISSUE-1": "open", "ISSUE-3": "shelved, not planned"},
        )

    def test_a_branch_that_is_used_again_belongs_to_the_next_pull_request(self):
        _, ids, branches = self.fill([pull(1), pull(2, state="open", closed=None, merge=None)])
        matcher = sessions.Matcher(ids, {}, {}, branches)
        at = pulls.when
        self.assertEqual(matcher.place("branch codex/lamps", at("2026-05-01T10:00:00Z")), "PR-1")
        self.assertEqual(matcher.place("branch codex/lamps", at("2026-05-03T10:00:00Z")), "PR-2")
        self.assertEqual(matcher.place("branch main", at("2026-05-01T10:00:00Z")), "")
        self.assertEqual(matcher.place("PR-9", at("2026-05-01T10:00:00Z")), "")

    def test_the_words_of_review_bots(self):
        badge = "**<sub><sub>![P2 Badge](https://x/y)</sub></sub>  Keep the `<body>` open**\n\nMore words."
        for text, short in (
            (badge, "Keep the `<body>` open"),
            (
                "_⚠️ Potential issue_ | _🟠 Major_\n\n**Lock the file first.**\n\n<details>x</details>",
                "Lock the file first.",
            ),
            ("[P3] Test it. Twice.", "Test it."),
            ("", ""),
        ):
            self.assertEqual(words.comment(text), short)
        good, bad, unclear = "approved", "changes needed", "no clear verdict"
        for text, said in (  # as eleven review bots wrote them in public in December 2026
            ("## roborev: Review (`1a`)\n\n**Verdict:** No findings at or above medium severity.", good),
            ("## roborev: Review (`1a`)\n\n**Verdict:** Changes require fixes before merge.", bad),
            ("## Code review\n\nNo issues found. Checked for bugs and CLAUDE.md compliance.", good),
            ("### Code review\n\nFound 3 issues:\n\n1. The lock is missing", bad),
            ("Codex Review: Didn't find any major issues. Keep it up!", good),
            ("### 💡 Codex Review\n\nHere are some automated review suggestions.", unclear),
            ("<details><summary>**Codex Review Summary**: Running</summary>\n\nx</details>", None),
            ("Cursor Bugbot has reviewed your changes and found 2 potential issues.", bad),
            ("<h3>Bugbot couldn't run - usage limit reached</h3>", None),
            ("<h2>Confidence Score: 5/5</h2>\n\nThis PR is safe to merge.", good),
            ("<h2>Confidence Score: 4/5</h2>\n\nFix the lookup before merging.", bad),
            ("<h2>Confidence Score: 2/5</h2>", bad),
            ("> [!CAUTION]\n> **Changes requested :x:**\n>\n> Reviewed everything", bad),
            ("> [!IMPORTANT]\n> **Looks good to me! :+1:**", good),
            ("Hey - I've found 13 issues", bad),
            ("**Actionable comments posted: 0**", good),
            ("**Actionable comments posted: 4**", bad),
            ("Hey - I've reviewed your changes and they look great!", good),
            ("### 🟢 Approval recommended\n\nNo open issues", good),
            ("No actionable comments were generated in the recent review. 🎉", good),
            ("> [!NOTE]\n> ## Review skipped\n>\n> Bot user detected.", None),
            ("## Code Review\n\nThis pull request makes the route stricter.", unclear),
            ("Deployed to https://x.y", None),
        ):
            self.assertEqual(words.review_said(text, True), said, text)
        for text, said in (
            ("LGTM!", good),
            ("Thanks.\n\nAnother line.\n\nApproved by nobody", None),
            ("When is this released?", None),
            ("This has 3 issues with the design", None),  # a person who talks, not a review
            ("## Review\n\nVerdict: not ready to merge", bad),
            ("## Docs preview\n\nNo problems.", None),
            ("Answer to the other notes of the review: no issues are left.", None),
        ):
            self.assertEqual(words.review_said(text, False), said, text)
        closed = "This PR has been closed automatically. If there's no issue for this yet, please open one."
        self.assertIsNone(words.review_said(closed, True))
        self.assertIsNone(words.review_said("Please link it. There is no issue for this yet.", True))
        self.assertIsNone(words.review_said("**Docs Preview** is ready", True))
        self.assertIsNone(words.review_said("@coderabbitai review", False))
        self.assertIsNone(words.review_said("## Review\n\nNo issues are left.", False, by_author=True))
        self.assertEqual(words.review_said("Verdict: approved", False, by_author=True), good)
        self.assertEqual(words.why("_⚠️ Potential issue_ | _Major_\n\n**Lock it.**"), "bug")

    def test_the_files_that_a_comment_complains_about(self):
        text = """**Verdict:** Changes require fixes.\n\n- `docs/lamp.md:86`: The switch is missing. More.
- `src/a.py:23-39`: It can pass. More.\n- Runs on http://x.y:80\n1. **src/b.ts:4** — No test."""
        self.assertEqual(
            words.remarks(text),
            [
                ["docs/lamp.md", "The switch is missing.", None],
                ["src/a.py", "It can pass.", None],
                ["src/b.ts", "No test.", "missing_test"],
            ],
        )

    def rounds(self, **more):
        rows, _, _ = self.fill([pull(1, **more)])
        return [a["outcome"] for a in rows.get("attempts").values() if a["role"] == "review"]

    def test_all_who_speak_between_two_pushes_are_one_round(self):
        bad, good = "changes needed", "approved"
        push = [commit("a", 8), commit("b", 11)]
        reviews = [
            review(9, "APPROVED", "one"),
            review(10, "CHANGES_REQUESTED", "two", said="x"),  # on the same commit
            review(12, "CHANGES_REQUESTED", "two", said="x"),
            review(13, "APPROVED", "two"),  # changed its mind
            review(14, "CHANGES_REQUESTED", "two", said="x"),  # after the end
        ]
        more = dict(commits=push, reviews=reviews, closed="2026-05-01T13:30:00Z")
        self.assertEqual(self.rounds(**more), [bad, good])

    def test_a_forced_push_neither_hides_nor_adds_a_round(self):
        asked = [review(h, "CHANGES_REQUESTED", said="x") for h in (9, 11)] + [review(13, "APPROVED")]
        forced = [{"at": "2026-05-01T%02d:00:00Z" % h, "changed": True} for h in (10, 12)]
        only = [commit("a9", 12, written=8)]  # amended twice: one commit is left
        bad, good = "changes needed", "approved"
        self.assertEqual(
            self.rounds(commits=only, reviews=asked, forced=forced, closed=None), [bad, bad, good]
        )
        remark = [review(10, "COMMENTED", asked=[["a.py", "Nice.", None]])]
        moved = [{"at": "2026-05-01T12:00:00Z", "changed": False}]
        self.assertEqual(self.rounds(commits=only, reviews=remark, forced=moved), ["no clear verdict"])

    def test_only_what_changed_is_read_again(self):
        def page(numbers, more, at="1"):
            nodes = [{"number": n, "updatedAt": at} for n in numbers]
            return {"nodes": nodes, "pageInfo": {"hasNextPage": more, "endCursor": "c"}}

        end = page([], False)
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(github, "FILE", Path(folder) / "github.json"),
            mock.patch.object(config, "DATA", Path(folder)),
            mock.patch.object(github, "repository", return_value="a/b"),
            mock.patch.object(github, "small_pull", dict),
            mock.patch.object(github, "ask") as ask,
        ):
            ask.side_effect = [
                page([4, 3], True),
                github.Trouble("GitHub did not answer"),
                github.Trouble("x"),
            ]
            with self.assertRaises(github.Trouble):
                github.look()
            ask.side_effect = [page([4, 3], True), page([2, 1], False), end]  # it had not reached the end
            github.look()
            self.assertEqual(set(github.kept()["pulls"]), {"1", "2", "3", "4"})
            ask.side_effect = [page([4, 3], True), end]
            github.look()
            ask.side_effect = [page([4, 3], True, "1a"), github.Trouble("x"), github.Trouble("x")]
            with self.assertRaises(github.Trouble):  # the page after a changed one is not forgotten
                github.look()
            ask.side_effect = [page([4, 3], True, "1a"), page([2, 1], False, "1a"), end]
            github.look()
            self.assertEqual(github.kept()["pulls"]["1"]["updated"], "1a")
            ask.side_effect = [page([4, 3], True, "2"), page([2, 1], True, "1a"), end]
            github.look()

    def test_it_can_only_ask(self):
        for query in (github.PULLS, github.ISSUES):
            self.assertTrue(query.startswith("query("))
        with (
            mock.patch.object(github.shutil, "which", return_value="gh"),
            mock.patch.object(github, "run") as run,
        ):
            run.return_value = mock.Mock(stdout="", stderr="To get started, run: gh auth login", returncode=4)
            with self.assertRaisesRegex(github.Trouble, "gh auth login"):
                github.ask(github.ISSUES, "a/b", 5)
        self.assertFalse(github.wanted())  # off unless it is turned on


class Fetching(unittest.TestCase):
    def package(self):
        inner, outer = io.BytesIO(), io.BytesIO()
        with tarfile.open(fileobj=inner, mode="w:xz") as tar:
            info = tarfile.TarInfo("bin/initdb")
            info.size = 4
            tar.addfile(info, io.BytesIO(b"here"))
        with zipfile.ZipFile(outer, "w") as whole:
            whole.writestr("postgres.txz", inner.getvalue())
        return outer.getvalue()

    def test_it_is_fetched_once_and_only_the_expected_file_is_used(self):
        package = self.package()
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(config, "CLUSTER", Path(folder)):
            site = mock.patch("urllib.request.urlopen", side_effect=lambda *_, **__: io.BytesIO(package))
            with site as asked:
                with self.assertRaisesRegex(RuntimeError, "not the file that was expected"):
                    fetched.programs()
                self.assertFalse(fetched.here())
                right = {fetched.kind(): hashlib.sha256(package).hexdigest()}
                with mock.patch.object(fetched, "CHECKSUMS", right):
                    self.assertEqual((fetched.programs() / "initdb").read_bytes(), b"here")
                    fetched.programs()
                self.assertEqual(asked.call_count, 2)

    def test_two_starts_at_once_do_not_spoil_it(self):
        package, seen = self.package(), []
        with tempfile.TemporaryDirectory() as folder:
            to, extract = Path(folder) / "postgresql/18", tarfile.TarFile.extractall

            def slowly(tar, *args, **more):
                if not seen:
                    seen.append(1)
                    fetched.unpack(package, to)  # another start begins and ends in the middle of this one
                extract(tar, *args, **more)

            with mock.patch.object(tarfile.TarFile, "extractall", slowly):
                fetched.unpack(package, to)
            self.assertEqual((to / "bin/initdb").read_bytes(), b"here")
            self.assertEqual([p.name for p in to.parent.iterdir()], ["18"])

    def test_a_processor_without_a_package(self):
        with mock.patch("sys.platform", "linux"), mock.patch("platform.machine", return_value="riscv64"):
            self.assertFalse(fetched.possible())

    def test_without_a_network_it_says_what_to_do(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(config, "CLUSTER", Path(folder)),
            mock.patch("urllib.request.urlopen", side_effect=OSError("no network")),
            self.assertRaisesRegex(RuntimeError, "Install PostgreSQL"),
        ):
            fetched.programs()


class Prices(unittest.TestCase):
    def test_a_request_is_priced_by_its_model_and_its_size(self):
        for model, size, fast, want in (
            ("claude-opus-5-6", 900_000, False, [4, 5, 8, 0.2, 20]),
            ("claude-opus-5-6[1m]", 10, True, [8, 10, 16, 0.4, 40]),
            ("claude-haiku-4-5-20251001", 10, False, [1, 1.25, 2, 0.1, 5]),
            ("claude-haiku-5-5", 100_000, False, [0.1, 0.125, 0.2, 0.01, 0.5]),
            ("claude-haiku-5-5", 100_001, False, [0.5, 0.625, 1, 0.05, 2.5]),
            ("gpt-6.2-sol", 272_001, False, [4, 5, 10, 0.2, 15]),
            ("somebody-elses", 10, False, None),
            ("claude-haiku-5-5", 10, True, None),  # nobody says what that costs
            (None, 10, False, None),
        ):
            self.assertEqual(prices.price(prices.kind(model, size, fast)), want, (model, size, fast))

    def test_claude_is_billed_once_for_an_answer_in_several_pieces(self):
        state = {"days": {}}

        def use(output):
            kept = {"ephemeral_1h_input_tokens": 100_000, "ephemeral_5m_input_tokens": 200_000}
            sums = {"input_tokens": 50_000, "cache_creation_input_tokens": 300_000}
            more = {"cache_read_input_tokens": 1_000_000, "output_tokens": output, "cache_creation": kept}
            return {"id": "m", "model": "claude-opus-5-6", "usage": sums | more}

        for output in (10, 100_000):
            claude_log.counted("2026-05-01", use(output), state)
        dollars, tokens = prices.worth(state["bills"]["2026-05-01"][""])
        self.assertAlmostEqual(dollars, 0.05 * 4 + 0.2 * 5 + 0.1 * 8 + 1 * 0.2 + 0.1 * 20)
        self.assertEqual(tokens, sum(state["days"]["2026-05-01"]))

    def test_antigravity_is_billed_by_the_model_without_its_effort(self):
        use = {"input_tokens": 1_000_000, "cache_read_tokens": 2_000_000, "output_tokens": 100_000}
        said = {"source": "MODEL", "model": "gemini-4-hydrogen-high"} | use
        state = agy((0, "PLANNER_RESPONSE", "Hi", said))
        self.assertAlmostEqual(prices.worth(state["bills"]["2026-01-05"][""])[0], 1.5 + 2 * 0.075 + 0.75)

    def test_codex_is_billed_by_the_model_of_the_turn(self):
        state = {"days": {}, "total": [0, 0, 0]}
        for model, total, size in (("gpt-6-luna", 1_000_000, 200_000), ("gpt-6.2-sol", 2_000_000, 300_000)):
            state["model"] = model
            info = {
                "total_token_usage": {"input_tokens": total, "cached_input_tokens": 0, "output_tokens": 0},
                "last_token_usage": {"input_tokens": size},
            }
            entry = {"timestamp": "2026-05-01T12:00:00Z", "payload": {"info": info}}
            codex_log.counted(entry, state, False)
        self.assertAlmostEqual(prices.worth(state["bills"]["2026-05-01"][""])[0], 0.1 + 4)


class Antigravity(unittest.TestCase):
    def ran(self, took, **who):
        done = f"Created At: {clock(10)}\nCompleted At: {clock(10 + took)}\nCommand exited with code 0."
        steps = [
            (0, "USER_INPUT", "<USER_REQUEST>Go on.</USER_REQUEST>", {}),
            (0, "PLANNER_RESPONSE", "", asks_to_run("python fit.py")),
            (10, "GENERIC", done, {"source": "MODEL", "exit_code": 0}),
        ]
        return [[a[1] - a[0], a[2]] for a in agy(*steps, **who)["acts"]]

    def test_a_command_that_was_not_allowed_yet_waits_for_you(self):
        """It goes to the background after five seconds, so 600 in front of the agent were not its own."""
        self.assertEqual(self.ran(600), [[10, "think"], [595, "you"], [5, "run"]])
        self.assertEqual(self.ran(20), [[10, "think"], [20, "run"]])
        self.assertEqual(
            self.ran(600, by_hand=True), [[10, "think"], [600, "run"]], "nobody answers a script"
        )

    def test_it_says_so_while_it_waits(self):
        state = agy((0, "PLANNER_RESPONSE", "", asks_to_run("python fit.py") | {"output_tokens": 500}))
        start = state["turn"]
        self.assertEqual(activity.current(state, start + 44)[-1][2:4], ["run", "fit.py"])
        self.assertEqual(activity.current(state, start + 46)[-1][2:4], ["you", ""])

    def behind(self, ends):
        task = "a-1/task-3"
        started = f"Created At: {clock(10)}\nTool is running as a background task with task id: {task}\n"
        over = f'sender={task} content=Task id "{task}" finished with result:\nCommand exited with code 1.'
        return agy(
            (0, "PLANNER_RESPONSE", "", asks_to_run("python fit.py")),
            (10, "GENERIC", started, {"source": "MODEL", "status": "RUNNING"}),
            (15, "PLANNER_RESPONSE", "I wait for it.", {}),
            (ends, "SYSTEM_MESSAGE", over, {}),
        )

    def test_a_command_in_the_background(self):
        state = self.behind(900)
        self.assertEqual([state["runs"][0][1], state["runs"][0][3]], [890, True])
        self.assertEqual(state["acts"][-1][1:4], [state["upto"], "run", "fit.py"])
        self.assertEqual(sum(a[1] - a[0] for a in state["acts"]), 900)
        self.assertEqual(state["bg"], {})

    def test_a_program_that_was_left_open_is_no_work(self):
        state = self.behind(3 * 3600)
        self.assertLess(sum(a[1] - a[0] for a in state["acts"]), 60)


if __name__ == "__main__":
    unittest.main()
