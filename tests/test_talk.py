"""What the Live page tells about an agent at work. Everything here is made up."""

import json
import tempfile
import unittest
from pathlib import Path

from factory import logs, talk


def stamp(second):
    return f"2026-05-01T09:{second // 60:02}:{second % 60:02}.000Z"


def codex(*items):
    head = {"id": "s-1", "timestamp": stamp(0), "cwd": "C:/shop", "source": "app"}
    rows = [{"type": "session_meta", "payload": head}]
    rows += [{"type": "response_item", "payload": item} for item in items]
    return [{"timestamp": stamp(n)} | row for n, row in enumerate(rows)]


def message(role, text, phase=None):
    return {"type": "message", "role": role, "phase": phase, "content": [{"text": text}]}


def runs(key, command, code=0):
    return (
        {"type": "custom_tool_call", "name": "exec", "call_id": key, "input": command},
        {"type": "custom_tool_call_output", "call_id": key, "output": json.dumps({"exit_code": code})},
    )


def claude(*rows):
    return [{"timestamp": stamp(n), "cwd": "C:/shop"} | row for n, row in enumerate(rows, 1)]


def person(text, **more):
    return {"type": "user", "message": {"content": [{"type": "text", "text": text}]}} | more


def agent(*parts, model="claude-opus-5-6"):
    return {"type": "assistant", "message": {"model": model, "content": list(parts)}}


def says(text):
    return {"type": "text", "text": text}


def uses(key, name, **given):
    return {"type": "tool_use", "id": key, "name": name, "input": given}


def call(name, **given):
    return {"name": name, "args": {key: json.dumps(value) for key, value in given.items()}}


def agy(*calls, text=""):
    return {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": text, "tool_calls": list(calls)}


def got(key, failed=False):
    part = {
        "type": "tool_result",
        "tool_use_id": key,
        "is_error": failed,
        "content": "Exit code 1" if failed else "ok",
    }
    return {"type": "user", "message": {"content": [part]}}


class Talks(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.path = Path(place.name) / "log.jsonl"
        self.talk = talk.Talk()

    def hear(self, tool, rows, state=None):
        with open(self.path, "a", encoding="utf-8") as log:
            log.writelines(json.dumps(row) + "\n" for row in rows)
        talk.read_on(self.talk, self.path, tool, state or {})
        return talk.shown(self.talk)

    def told(self, seen):
        return [(s["kind"], s["text"], s["times"], s["failed"], s["open"]) for s in seen["steps"]]

    def test_codex_what_was_asked_what_it_says_and_its_steps(self):
        seen = self.hear(
            "codex",
            codex(
                message("user", "# AGENTS.md instructions for C:/shop"),
                message("user", "Mock up three styles for the menu"),
                message(
                    "assistant",
                    "[TEAM]: red | [LEFT]: none\n\nI'll **draw** them. Then you can pick.",
                    "commentary",
                ),
                *runs("1", "Get-Content menu.css; cat notes.md"),
                *runs("2", "cat old.css", 1),
                message("assistant", "The first is done.", "commentary"),
                *runs("3", "python shots.py", 1),
                message("assistant", "I'm on the second one now.", "commentary"),
                runs("4", "python shots.py")[0],
            ),
        )
        self.assertEqual(
            (seen["asked"]["text"], seen["asked"]["to"]), ("Mock up three styles for the menu", None)
        )
        self.assertEqual(seen["said"]["text"], "I'm on the second one now.")
        self.assertEqual(
            self.told(seen),
            [
                ("said", "I'll draw them.", 1, None, False),
                ("read", "old.css", 2, False, False),  # a search that finds nothing is no failure
                ("said", "The first is done.", 1, None, False),
                ("run", "shots.py", 1, True, False),
                ("run", "shots.py", 1, None, True),
            ],
        )

    def test_a_short_answer_comes_with_its_question(self):
        rows = [
            person("Paint the door"),
            agent(says("The door is red.\n\nShall I paint the wall too?")),
            person("yea"),
        ]
        seen = self.hear("claude", claude(*rows))
        self.assertEqual((seen["asked"]["text"], seen["asked"]["to"]), ("yea", "Shall I paint the wall too?"))
        self.assertIsNone(seen["said"], "that was about the last request")

    def test_only_a_person_asks(self):
        origin = {"origin": {"kind": "task-notification"}}
        rows = [
            person("Paint the door"),
            person("<task-notification>done</task-notification>", **origin),
            person("Another session sent a message", origin={"kind": "peer"}),
            person("This session is being continued", isCompactSummary=True),
            person("Base directory for this skill", isMeta=True),
            person("[Request interrupted by user]"),
            person("<system-reminder>be nice</system-reminder>"),
            agent(says("A limit was reached"), model="<synthetic>"),
        ]
        seen = self.hear("claude", claude(*rows))
        self.assertEqual((seen["asked"]["text"], seen["said"]), ("Paint the door", None))
        queued = {
            "type": "queued_command",
            "commandMode": "prompt",
            "prompt": "Use blue",
            "origin": {"kind": "human"},
        }
        seen = self.hear("claude", claude({"type": "attachment", "attachment": queued}))
        self.assertEqual(seen["asked"]["text"], "Use blue")

    def test_pasted_text_is_named_only_when_there_is_nothing_else(self):
        paste = '<pasted_content id="a1">A long report</pasted_content id="a1">'
        self.assertEqual(self.hear("claude", claude(person(paste)))["asked"]["text"], "A long report")
        self.assertEqual(
            self.hear("claude", claude(person("What do you think of this? " + paste)))["asked"]["text"],
            "What do you think of this?",
        )

    def test_claude_describes_its_steps(self):
        rows = [
            person("Paint the door"),
            agent(uses("1", "Bash", command="x", description="Look at the door")),
            got("1", True),
            agent(uses("2", "Edit", file_path="C:/shop/door.py")),
            got("2"),
            agent(uses("3", "Agent", description="Mix the paint")),
        ]
        self.assertEqual(
            self.told(self.hear("claude", claude(*rows))),
            [
                ("own", "Look at the door", 1, True, False),
                ("write", "door.py", 1, False, False),
                ("helper", "Mix the paint", 1, None, True),
            ],
        )

    def test_a_long_log_is_read_from_its_end_and_then_onwards(self):
        noise = [agent(says("word " * 200)) for _ in range(4000)]  # over three megabytes
        seen = self.hear("claude", claude(person("Paint the door"), *noise))
        self.assertEqual(
            seen["asked"]["text"], "Paint the door", "it looks further back until it finds a person"
        )
        before = self.talk.position
        self.assertEqual(before, self.path.stat().st_size)
        with open(self.path, "a", encoding="utf-8") as log:
            log.write('{"half": ')
        self.hear("claude", [])
        self.assertEqual(self.talk.position, before, "a line that is still being written")

    def test_antigravity(self):
        """Its answers come in the order of the calls, and it wraps what a person writes."""
        rows = [
            {"type": "USER_INPUT", "content": "<USER_REQUEST>\nPaint the door\n</USER_REQUEST>\n<X>time</X>"},
            agy(call("read_file", Path="C:/shop/door.md"), call("run_command", CommandLine="python fit.py")),
            {"source": "MODEL", "type": "GENERIC", "content": "Showing lines"},
            {"source": "MODEL", "type": "GENERIC", "content": "Command exited", "exit_code": 1},
            agy(
                call("run_command", CommandLine="npm test", toolSummary="Test the hinges"),
                text="The door is red.",
            ),
        ]
        seen = self.hear("agy", [{"created_at": stamp(n), "step_index": n} | r for n, r in enumerate(rows)])
        self.assertEqual(
            (seen["asked"]["text"], seen["said"]["text"]), ("Paint the door", "The door is red.")
        )
        self.assertEqual(
            [(s["kind"], s["text"], s["failed"], s["open"]) for s in seen["steps"]],
            [
                ("read", "door.md", False, False),
                ("run", "fit.py", True, False),
                ("own", "Test the hinges", None, True),
            ],
        )

    def test_a_log_that_was_replaced_is_read_anew(self):
        self.hear("claude", claude(person("Paint the door and the wall of the shop")))
        self.path.write_text("", encoding="utf-8")
        self.assertEqual(self.hear("claude", claude(person("Stop")))["asked"]["text"], "Stop")

    def test_none_of_this_reaches_what_the_importer_keeps(self):
        rows = {
            "claude": claude(person("SECRET plan for the shop"), agent(says("A SECRET answer for you"))),
            "codex": codex(
                message("user", "SECRET plan"), message("assistant", "SECRET final words", "final_answer")
            ),
        }
        for tool, lines in rows.items():
            self.path.write_text("".join(json.dumps(row) + "\n" for row in lines), encoding="utf-8")
            self.assertNotIn("SECRET", json.dumps(logs.read_log(self.path, None, tool)[1]))


if __name__ == "__main__":
    unittest.main()
