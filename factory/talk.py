"""What an agent at work was asked, what it last said, and its latest steps, for the top of the Live page. This is read from
the end of its log when the page asks, and kept in memory only: the database never gets a word of it. Nothing else in the
app depends on it."""

import json
import re

from . import activity, agy_log, helpers
from .codex_log import failed as codex_failed
from .codex_log import text_of

FIRST = 2 << 20  # bytes read from the end of a log, and more until a person's message is in it
MOST = 64 << 20
KEPT = 40  # steps
SHOWN = 5
SHORT = 4  # words; "yes, go ahead" says little without the question before it

BLOCKS = re.compile(r"<(system-reminder|pasted_content)\b[^>]*>.*?</\1[^>]*>", re.S)
PASTED = re.compile(r"<pasted_content\b[^>]*>(.*?)</pasted_content", re.S)
LABELS = re.compile(
    r"^\s*\[[^\]\n]{1,30}\]:.*$", re.M
)  # a line of marks for other programs, "[TEAM]: red | [LEFT]: 2"
MINE = re.compile(
    r"^.*## My request for Codex:\s*", re.S
)  # Codex puts the files that were attached before it
LOOKS = re.compile(
    r"\b(?:Get-Content|Select-String|cat|head|tail|sed|rg|grep|type|less|nl)\b[^;|&\n]*?([\w.-]+\.[A-Za-z]\w{0,5})\b(?!\()"
)
PICTURE = re.compile(r"([\w.-]+\.(?:png|jpe?g|gif|webp))\b", re.I)
MERGED = ("read", "write", "code")  # several of these in a row are one step


def plain(text, most):
    """Text as people read it: no marks, one line, cut at a word."""
    text = re.sub(r"```.*?(?:```|$)", " ", LABELS.sub("", text), flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)|^\s*\|.*$", " ", text, flags=re.M)  # pictures and tables
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s*(?:#+|[-*+]|>|\d+\.)\s+", "", text, flags=re.M)
    text = re.sub(r"\s+", " ", re.sub(r"\*\*|__|`", "", text)).strip()
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0].rstrip(",;:.") + "…"


def closing(text):
    """How an answer ended, which is mostly the question that a short reply answers."""
    parts = [p for p in re.split(r"\n\s*\n", LABELS.sub("", text).strip()) if p.strip()]
    return plain(next((p for p in reversed(parts) if "?" in p), parts[-1] if parts else ""), 200)


class Talk:
    def __init__(self):
        self.position = 0
        self.asked = self.said = None
        self.ended = ""  # how its last answer ended
        self.steps = []
        self.open = {}
        self.waiting = []  # Antigravity: the calls without an answer yet

    # What is in a log, for every program

    def request(self, at, text):
        text = MINE.sub("", text)
        own = plain(BLOCKS.sub(" ", text), 300)
        pasted = "" if own else plain(" ".join(PASTED.findall(text)), 300)
        if own.startswith("<") or not (own or pasted):
            return
        short = own and len(own.split()) <= SHORT
        self.asked = {"at": at, "text": own or pasted, "to": self.ended if short and self.ended else None}

    def says(self, at, text):
        if len(re.findall(r"\w+", line := plain(text, 420))) < 2:
            return
        self.said = {"at": at, "text": line}
        self.ended = closing(text)
        self.add(at, "said", re.split(r"(?<=[.!?])\s", plain(text, 160))[0])

    def add(self, at, kind, text, key=None):
        last = self.steps[-1] if self.steps else None
        if last and last["kind"] == kind and kind in MERGED and last["failed"] is not True:
            last["times"] += 1
            last["text"], last["key"] = text or last["text"], key
        else:
            last = {"at": at, "kind": kind, "text": text, "times": 1, "failed": None, "key": key}
            self.steps = [*self.steps[1 - KEPT :], last]
        if key:
            self.open[key] = last

    def answer(self, key, failed):
        step = self.open.pop(key, None)
        if step and step["key"] == key:
            # A search that finds nothing ends with an error code too, so only runs can fail.
            step["failed"], step["key"] = bool(failed) and step["kind"] in ("run", "own"), None

    # Codex

    def codex(self, entry, at, state):
        got = entry.get("payload") or {}
        kind = got.get("type") or ""
        if kind == "message":
            text = text_of(got.get("content"))
            if got.get("role") == "assistant":
                self.says(at, text)
            elif (
                got.get("role") == "user"
                and not state.get("child")
                and not text.startswith(("<", "# AGENTS"))
            ):
                self.request(at, text)
        elif kind.endswith("_call"):
            self.codex_step(got, at, state)
        elif kind.endswith("_call_output"):
            self.answer(got.get("call_id"), codex_failed(text_of(got.get("output"))))

    def codex_step(self, call, at, state):
        name, key = str(call.get("name")), call.get("call_id")
        given = str(call.get("input") or call.get("arguments") or "")
        kind, names = activity.codex_call(name, given)
        if kind == "write":
            return self.add(at, "write", activity.label(names), key)
        if kind != "run" or name in ("wait", "write_stdin", "update_plan"):
            return None
        theirs, waits = helpers.used(state, given)
        ran = activity.label(names) or activity.label(theirs)
        if ran:
            return self.add(at, "run", ran, key)
        if "view_image" in name + given and (m := PICTURE.search(given)):
            return self.add(at, "read", m[1], key)
        if m := LOOKS.search(given):
            return self.add(at, "read", m[1], key)
        return None if waits else self.add(at, "code", "", key)

    # Antigravity

    def agy(self, entry, at, state):
        kind, text = entry.get("type"), str(entry.get("content") or "")
        if kind == "USER_INPUT":
            self.request(at, agy_log.request(text))
        elif kind == "PLANNER_RESPONSE":
            self.says(at, text)
            self.waiting = [
                self.agy_step(call, at, f"{at}.{i}") for i, call in enumerate(entry.get("tool_calls") or [])
            ]
        elif entry.get("source") == "MODEL" and self.waiting:
            self.answer(self.waiting.pop(0), entry.get("exit_code"))

    def agy_step(self, call, at, key):
        name, given = call["name"], agy_log.given_to(call)
        kind, names = agy_log.called(name, given)
        about = plain(str(given.get("toolSummary") or ""), 110)
        file = activity.base(str(given.get("Path") or given.get("AbsolutePath") or ""))
        if kind == "write":
            self.add(at, "write", activity.label(names), key)
        elif name in ("read_file", "view_file"):
            self.add(at, "read", file, key)
        elif name in ("list_dir", "find_by_name", "grep_search"):
            self.add(at, "read", "", key)
        elif name == "invoke_subagent":
            self.add(at, "helper", plain(str(given.get("Role") or ""), 110), key)
        elif name in ("search_web", "read_url_content"):
            self.add(at, "web", "", key)
        elif name == "run_command":
            ran = activity.label(names)
            self.add(at, "own" if about else "run" if ran else "code", about or ran, key)
        return key

    # Claude Code

    def claude(self, entry, at, state):
        kind, message = entry.get("type"), entry.get("message") or {}
        if kind == "attachment":
            told = entry.get("attachment") or {}  # written while the agent was at work
            by = (told.get("origin") or {}).get("kind", "human")
            if told.get("type") == "queued_command" and told.get("commandMode") == "prompt" and by == "human":
                self.request(at, text_of(told.get("prompt")))
        elif kind == "assistant" and not str(message.get("model") or "").startswith("<"):
            for part in message.get("content") or []:
                if part.get("type") == "text":
                    self.says(at, str(part.get("text")))
                elif part.get("type") == "tool_use":
                    self.claude_step(part, at)
        elif kind == "user":
            self.heard(entry, message.get("content"), at, state)

    def heard(self, entry, content, at, state):
        parts = content if isinstance(content, list) else [{"type": "text", "text": str(content)}]
        answers = [p for p in parts if p.get("type") == "tool_result"]
        for part in answers:
            self.answer(part.get("tool_use_id"), part.get("is_error"))
        by = (entry.get("origin") or {}).get("kind", "human")
        if (
            answers
            or by != "human"
            or any(entry.get(k) for k in ("isMeta", "isCompactSummary", "isSidechain"))
        ):
            return
        text = text_of(parts)
        if not text.startswith(("[Request interrupted", "<command-", "<local-command", "<bash-", "<task-")):
            self.request(at, text)

    def claude_step(self, part, at):
        name, given, key = part["name"], part.get("input") or {}, part["id"]
        file = activity.base(str(given.get("file_path") or given.get("notebook_path") or ""))
        about = plain(str(given.get("description") or ""), 110)
        if name in ("Edit", "Write", "NotebookEdit"):
            self.add(at, "write", file, key)
        elif name == "Read":
            self.add(at, "read", file, key)
        elif name in ("Grep", "Glob"):
            self.add(at, "read", "", key)
        elif name in ("Agent", "Task"):
            self.add(at, "helper", about, key)
        elif name in ("WebSearch", "WebFetch"):
            self.add(at, "web", "", key)
        elif about:
            self.add(at, "own", about, key)
        elif name in ("Bash", "PowerShell"):
            ran = activity.label(activity.claude_call(name, given)[1])
            self.add(at, "run" if ran else "code", ran, key)


def windows(size, child):
    """Where to begin reading: near the end, and further back when no person's message is there."""
    length = MOST if child else FIRST
    while True:
        yield max(0, size - length)
        if length >= min(size, MOST):
            return
        length *= 4


def read_on(talk, path, tool, state):
    """Reads what was added to the log since the last look."""
    size = path.stat().st_size
    if size < talk.position:
        talk.__init__()
    if talk.position:
        return lines(talk, path, tool, state, talk.position)
    for start in windows(size, state.get("child")):
        talk.__init__()
        lines(talk, path, tool, state, start)
        if talk.asked:
            break
    return None


def lines(talk, path, tool, state, start):
    own = (
        state.get("own", 0) if not start else 0
    )  # a helper's log can begin with a copy of what came before it
    with open(path, "rb") as log:
        log.seek(start)
        talk.position = start
        for number, line in enumerate(log):
            if not line.endswith(b"\n"):
                break  # still being written
            talk.position += len(line)
            if number < own or len(line) > 4 << 20:
                continue
            try:
                entry = json.loads(line)
                at = activity.seconds(entry.get("timestamp") or entry["created_at"])
                getattr(talk, tool)(entry, at, state)
            except (ValueError, KeyError, TypeError, AttributeError):
                continue  # the first line of a window is mostly half a line


def shown(talk):
    """What the page gets: only what belongs to the last request."""
    since = talk.asked["at"] if talk.asked else 0
    said = talk.said if talk.said and talk.said["at"] >= since else None
    steps = [
        s
        for s in talk.steps
        if s["at"] >= since and not (s["kind"] == "said" and said and s["at"] == said["at"])
    ]
    return {
        "asked": talk.asked,
        "said": said,
        "steps": [
            {k: s[k] for k in ("at", "kind", "text", "times", "failed")} | {"open": bool(s["key"])}
            for s in steps[-SHOWN:]
        ],
    }
