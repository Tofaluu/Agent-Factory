"""Reads the log of one conversation with Antigravity's command line program (agy), line by line. Each line is a step. A
step is dated when it began, and the answer to a call also tells when it ended. The log does not say in which folder the
conversation runs, who started it, or what it is called: that is in a small database beside the logs."""

import json
import re
import sqlite3
from contextlib import closing
from urllib.parse import unquote, urlparse

from . import activity, config, prices
from .state import TITLE, add, billed, branched, local_day, noted, tasked, touch

QUIET = 1200  # seconds without a word, after which a turn is taken to be over
TIMES = re.compile(r"Created At: (\S+)\s+(?:Completed At: (\S+))?")  # what an answer begins with
TASK = re.compile(r"[Tt]ask(?: id)?:? \"?([\w-]+/task-\d+)")
EFFORT = re.compile(r"-(?:low|medium|high)$")  # ends the name of a model, and does not change its price
PATIENCE = 30  # seconds. A command goes to the background after the time that the call gives, so one that kept the agent
# longer than that was not allowed to begin yet. The log does not say so, but nothing else takes that long.
ASKS = {
    "run_command",
    "edit_file",
    "write_file",
    "write_to_file",
    "replace_file_content",
    "read_file",
    "view_file",
}
DONE = {"done": "completed"}  # a step of its plan


def read(line, state):
    entry = json.loads(line)
    stamp = entry["created_at"]
    at, text = activity.seconds(stamp), str(entry.get("content") or "")
    state.setdefault("at", stamp)
    kind = entry["type"]
    if kind == "PLANNER_RESPONSE":
        answered(entry, stamp, at, text, line, state)
    elif kind == "USER_INPUT":
        asked(at, request(text), state)
    elif kind == "SYSTEM_MESSAGE":
        told(at, text, state)
    elif entry.get("source") == "MODEL":
        returned(entry, at, text, state)


def request(text):
    """What the person wrote. "@C:/jobs/prompt.txt" gives a file as the request: then its name."""
    found = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", text, re.S)
    said = found[1] if found else text
    return activity.base(said) if re.fullmatch(r"@[^\n@]+\.\w{1,5}", said) else said


def given_to(call):
    """The arguments of a call, each of which is JSON inside a string."""
    given = {}
    for name, value in (call.get("args") or {}).items():
        try:
            given[name] = json.loads(value) if isinstance(value, str) else value
        except ValueError:
            given[name] = value
    return given


def called(name, given):
    """What kind of act a call is, and the names of the scripts or files."""
    if name == "run_command":
        return activity.claude_call("Bash", {"command": given.get("CommandLine")})
    if file := written(name, given):
        return "write", [file]
    if name in ("ask_question", "ask_permission"):
        return "you", []
    return "wait" if name in ("invoke_subagent", "schedule", "command_status") else "run", []


def written(name, given):
    if name in (
        "edit_file",
        "write_file",
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
    ):
        return activity.base(str(given.get("Path") or given.get("TargetFile") or ""))
    return ""


def asked(at, text, state):
    last = state.get("seen", 0)
    waits = any(call[1] == "wait" for call in state.get("open", {}).values())
    if at - last > (6 * 3600 if waits else QUIET):
        activity.end(state, last)  # it had stopped without a word
    state["seen"] = state["heard"] = state["asked"] = at
    if state.get("by_hand") and "task" not in state:
        tasked(state, text)


def answered(entry, stamp, at, text, line, state):
    """Something the agent said or did."""
    state["seen"], state["last"] = max(at, state.get("seen", 0)), stamp
    if model := str(entry.get("model") or ""):
        state["model"] = model
    counted(entry, local_day(stamp), model, state)
    if not state.get("turn"):
        start = state.pop("asked", None) or state.get("heard", 0)
        activity.begin(state, start if at - start < 600 else at)
    for key, *_ in state.pop("calls", ()):  # some calls never got an answer
        activity.returned(state, at, key)
    activity.item(state, at)
    if text:
        noted(state, text)
    calls = entry.get("tool_calls") or []
    if calls:
        touch(state, line)
    for number, call in enumerate(calls):
        call_of(f"{entry['step_index']}.{number}", call, at, state)
    if (
        "patience" in state
    ):  # the step is dated when the agent began to write it, and a long one takes a while
        state["patience"] += int(entry.get("output_tokens") or 0) // 50
    state["done"] = not calls
    if state["done"]:
        activity.end(state, at)


def call_of(key, call, at, state):
    name, given = call["name"], given_to(call)
    if name == "update_steps" and isinstance(given.get("steps"), list):
        steps = given["steps"]
        state["plan"] = [
            [str(s.get("title"))[:TITLE], DONE.get(s.get("status"), str(s.get("status")))] for s in steps
        ]
    if given.get("toolSummary"):
        state.pop("note", None)  # each command has a description of its own
        noted(state, str(given["toolSummary"]))
    command = str(given.get("CommandLine") or "")
    branched(state, command)
    kind, names = called(name, given)
    size = sum(len(str(value)) for value in given.values())
    # A long call was being written until its answer began, so its size is only used there.
    activity.called(state, at, key, kind, names, 0, launched=activity.launches(command))
    wait = given.get("WaitMsBeforeAsync")
    wait = int(wait) // 1000 if str(wait).isdigit() else 0
    asks = name in ASKS and not state.get("by_hand") and not state.get("child")  # nobody answers a script
    state.setdefault("calls", []).append([key, size, wait, asks])
    if asks:
        state["patience"] = wait + PATIENCE
    else:
        state.pop("patience", None)


def counted(entry, day, model, state):
    """The new input does not contain what was read again."""
    new, reused, output = (
        int(entry.get(k) or 0) for k in ("input_tokens", "cache_read_tokens", "output_tokens")
    )
    add(state, day, new, reused, output)
    kind = prices.kind(EFFORT.sub("", model), new + reused)
    billed(state, day, kind, [new, 0, 0, reused, output])


def returned(entry, at, text, state):
    """The answer to a call. They come in the order of the calls."""
    times = TIMES.match(text)
    begun = activity.seconds(times[1]) if times else at
    ended = max(begun, activity.seconds(times[2])) if times and times[2] else begun
    calls = state.get("calls")
    if not calls:
        state["seen"] = max(ended, state.get("seen", 0))
        return
    key, size, wait, asks = calls.pop(0)
    behind = entry.get("status") == "RUNNING"
    ended += wait if behind else 0  # so long it waited before it went on without the answer
    state["seen"] = max(ended, state.get("seen", 0))
    if call := state.get("open", {}).get(key):
        if call[1] == "write" or size > activity.LONG:
            activity.put(state, state["upto"], call[0], "think")
            activity.put(state, call[0], begun, "write", call[2] if call[1] == "write" else "")
        if asks and not behind and ended - begun > wait + PATIENCE:
            activity.put(state, state["upto"], begun, "think")
            activity.put(state, begun, ended - wait, "you")
            begun = ended - wait
        call[0] = max(call[0], begun)
    code = entry.get("exit_code")
    failed = None if code is None or behind else code != 0
    start = activity.returned(state, ended, key, failed, activity.error_of(text) if failed else None)
    activity.committed(state, ended, text)
    task = TASK.search(text[:1000])
    if behind and task and start:
        timer = re.search(r"Timer: (\d+)s", text[:1000])
        state.setdefault("bg", {})[task[1]] = (
            [begun, "monitor", begun + int(timer[1])] if timer else [*start, begun + 7200]
        )
    elif task and "Status: DONE" in text[:400]:
        over(state, ended, task[1], text)


def told(at, text, state):
    """A message of the program: a command in the background ended, or another agent wrote."""
    task = TASK.search(text[:1500])
    if task:
        over(state, at, task[1], text)
    elif still := re.search(r"sender=([\w-]+/task-\d+) .{0,80}still running", text[:1500], re.S):
        if ran := state.get("bg", {}).get(still[1]):
            ran[2] = at + 7200
    elif "background tasks have been stopped" in text[:800]:
        state["bg"] = {}
    elif state.get("child") and "task" not in state and (sent := re.search(r"\bcontent=(.*)", text, re.S)):
        tasked(state, sent[1])
    state["heard"] = at


def over(state, at, task, text):
    activity.committed(state, at, text)
    if ran := state.get("bg", {}).pop(task, None):
        code = re.search(r"exited with code (-?\d+)", text[:1500])
        activity.ran_behind(state, at, *ran[:2], failed=code[1] != "0" if code else None)
    if not state.get("bg"):
        state.pop("idle", None)


# What is not in the log itself

known = {}  # what the two files beside the logs said last, and how old they were


def who(path):
    """Of one conversation: its id, folder, title, who started it, and whether a person typed into it."""
    name = path.parents[2].name
    row, typed = beside().get(name, ({}, True))
    told = {"id": "agy:" + name} | row
    if not typed and not row.get("child"):
        told["by_hand"] = True
    return told


def beside():
    base = config.AGY_LOGS.with_name("conversation_summaries.db")
    files = [base, base.with_name(base.name + "-wal"), config.AGY_LOGS.with_name("history.jsonl")]
    age = [f.stat().st_mtime_ns if f.exists() else 0 for f in files]
    if known.get("age") != age:
        known.update(age=age, rows=rows(base, files[2]))
    return known["rows"]


def rows(base, history):
    typed = None
    try:
        with open(history, encoding="utf-8") as f:
            typed = {json.loads(line).get("conversationId") for line in f}
    except (OSError, ValueError, AttributeError):
        pass  # then it is not known, and nothing is taken for a script
    query = "SELECT conversation_id, workspace_uris, parent_conversation_id, title, agent_name FROM conversation_summaries"
    try:
        with closing(sqlite3.connect(f"{base.as_uri()}?mode=ro", uri=True, timeout=2)) as db:
            found = db.execute(query).fetchall()
    except (sqlite3.Error, ValueError):
        return known.get("rows", {})
    return {row[0]: (named(*row[1:]), typed is None or row[0] in typed) for row in found}


def named(folders, parent, title, agent):
    told = {}
    try:
        first = json.loads(folders or "[]")[:1]
    except ValueError:
        first = []
    if first:
        told["cwd"] = re.sub(r"^/(?=[A-Za-z]:)", "", unquote(urlparse(str(first[0])).path))
    if parent:
        told |= {"parent": "agy:" + parent, "child": True}
    if title:
        told["goal"] = title[:TITLE]
    if agent:
        told["agent"] = agent
    return told
