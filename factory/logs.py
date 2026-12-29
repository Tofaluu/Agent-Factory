"""Finds the session logs of Codex, Claude and Antigravity, and reads on in each where the last read stopped."""

import datetime as dt
import io
import json
import time
from pathlib import Path

import zstandard

from . import agy_log, claude_log, codex_log, config
from .projects import ours, root_of, tidy

VERSION = 48  # raise it when every log should be read again from its start
READER = " ".join([str(VERSION), config.REPO.as_posix() if config.REPO else "*", *config.PLACES["launchers"]])
READER += " with branches" if config.PLACES["github"] else ""
LINE = {"codex": codex_log.read, "claude": claude_log.read, "agy": agy_log.read}


def read_log(path, known, tool):
    """Continues where the last read stopped. State: who the session is, and its tokens per day."""
    root = {"root": known[1]["root"]} if known and known[1].get("root") else {}

    beside = agy_log.who(path) if tool == "agy" else {}  # what the log itself does not tell

    def fresh():
        return (0, {"days": {}, "total": [0, 0, 0], "reader": READER, "tool": tool} | root | beside)

    position, state = known if known and known[1].get("reader") == READER else fresh()
    news = any(state.get(key) != value for key, value in beside.items())
    state.update(beside)
    size = path.stat().st_size
    if path.suffix == ".zst":
        return read_packed(path, size, position, state, fresh, tool)
    if size == position:
        return position, state, news
    if size < position:
        position, state = fresh()  # the file was replaced
    with open(path, "rb") as f:
        f.seek(position)
        return read_on(f, position, state, tool), state, True


def read_on(f, position, state, tool):
    for line in f:
        if not line.endswith(b"\n"):
            break  # still being written
        position += len(line)
        try:
            LINE[tool](line, state)
        except (ValueError, KeyError, TypeError, AttributeError):
            state["unread"] = state.get("unread", 0) + 1
    if state.get("cwd") and not state.get("root") and (root := root_of(state["cwd"])) != tidy(state["cwd"]):
        state["root"] = root  # a worktree may be gone tomorrow
    return position


def read_packed(path, size, position, state, fresh, tool):
    """Codex compresses its older logs. What was read before that is not read again."""
    if state.get("packed") == size:
        return position, state, False
    old = json.dumps(state)
    try:
        with (
            open(path, "rb") as raw,
            io.BufferedReader(
                zstandard.ZstdDecompressor(max_window_size=2**31).stream_reader(raw, read_across_frames=True),
                1 << 20,
            ) as f,
        ):
            skipped = 0
            while skipped < position and (part := f.read(min(1 << 20, position - skipped))):
                skipped += len(part)
            if skipped == position:
                end = read_on(f, position, state, tool)
                state["packed"] = size
                return end, state, True
    except zstandard.ZstdError:
        return position, json.loads(old), False  # damaged, or not finished
    _, state = fresh()
    return read_packed(path, size, 0, state, fresh, tool)  # shorter than what was read: another file


def plain(path):
    return str(path).removesuffix(".zst")  # a log keeps its name here when it is compressed


def every_log():
    for top in (config.CODEX_LOGS, config.CODEX_LOGS.with_name("archived_sessions")):
        for p in top.glob("**/*.jsonl"):
            yield "codex", p
        for p in top.glob("**/*.jsonl.zst"):
            if not Path(plain(p)).exists():
                yield "codex", p
    for p in config.CLAUDE_LOGS.glob("*/**/*.jsonl"):
        if wanted(p):
            yield "claude", p
    for p in config.AGY_LOGS.glob("*/.system_generated/logs/transcript.jsonl"):
        yield "agy", p


started_in = {}  # a log of Claude's: where its session ran


def wanted(path):
    """The logs of other projects need not be read. A look at the first lines tells; the name of the log's folder
    does not, shop/web and shop-web have the same."""
    if config.REPO is None:
        return True
    if path not in started_in:
        cwd = first_folder(path)
        if not cwd:
            return True
        started_in[path] = cwd
    return ours(started_in[path])


def first_folder(path):
    try:
        with open(path, "rb") as f:
            for line, _ in zip(f, range(50), strict=False):
                if b'"cwd"' in line and line.endswith(b"\n") and (cwd := json.loads(line).get("cwd")):
                    return cwd
    except (OSError, ValueError, AttributeError):
        pass
    return None


def titled(path):
    """What a helper of Claude was started for, in a few words."""
    try:
        return str(
            json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8")).get("description") or ""
        )[:60]
    except (OSError, ValueError, AttributeError):
        return ""


def thread_names():
    """What Codex calls its conversations."""
    names = {}
    try:
        with open(config.CODEX_LOGS.with_name("session_index.jsonl"), encoding="utf-8") as f:
            for line in f:
                entry = json.loads(line)
                names[entry["id"]] = str(entry.get("thread_name") or "")
    except (OSError, ValueError, KeyError):
        pass
    return names


def moment(at):
    return dt.datetime.fromtimestamp(at, dt.UTC)


def unused(s):
    return (
        s.get("tool") == "codex"
        and not any(map(any, s["days"].values()))
        and s.get("seen", 0) < time.time() - 86400
    )  # Codex keeps empty copies of Claude's sessions


def homeless(s):
    return s["tool"] == "agy" and not s.get("cwd")  # its folder is written down a moment after the log begins


def by_script(path, s):
    return bool(
        s.get("by_hand") or s.get("script") and "subagents" not in path.parts
    )  # started from a command line


def key_of(path, s):
    return s.get("id") or "claude:" + path.stem


def parent_of(path, s):
    return "claude:" + path.parent.parent.name if path.parent.name == "subagents" else s.get("parent")


def launcher_of(at, launched):
    """Who started an agent from the command line: whoever gave such a command last, in the two minutes before."""
    return max(((t, key) for t, key in launched if -2 <= at - t <= 120), default=(0, None))[1]
