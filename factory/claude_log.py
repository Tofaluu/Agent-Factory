"""Reads the log of one Claude Code session, line by line."""

import json
import re

from . import activity, prices
from .state import TITLE, add, billed, branched, limit, local_day, noted, on_branch, tasked, touch

QUIET = 1200  # seconds without a word, after which a turn is taken to be over
WANTED = (b'"usage"', b'"quotaLimits"', b'"type":"user"', b'"aiTitle"')


def read(line, state):
    if b'"queue-operation"' in line and b"<task-id>" in line:
        entry = json.loads(line)  # a background command ended while the agent was at work
        if entry.get("type") == "queue-operation" and entry.get("operation") == "enqueue":
            told(state, activity.seconds(entry["timestamp"]), str(entry.get("content") or ""))
        return
    if "at" in state and not any(word in line for word in WANTED):
        return
    entry = json.loads(line)
    who(entry, state)
    message = entry.get("message")
    if entry.get("type") == "user" and isinstance(message, dict):
        heard(entry, message.get("content"), state)
    elif entry.get("type") == "assistant" and message.get("usage"):
        answered(entry["timestamp"], message, line, state)


def who(entry, state):
    """Every line can tell something about the session itself."""
    if "script" not in state and entry.get("entrypoint"):
        state["script"] = entry["entrypoint"].startswith(
            "sdk"
        )  # "claude -p" and programs: nobody talks to these
    if "at" not in state and entry.get("timestamp"):
        state.update(at=entry["timestamp"], cwd=entry.get("cwd") or "")
    if entry.get("cwd") and not state.get("cwd"):
        state["cwd"] = entry["cwd"]
    on_branch(state, entry.get("gitBranch"))
    if entry.get("type") == "ai-title" and entry.get("aiTitle"):
        state["goal"] = str(entry["aiTitle"])[:TITLE]
    hit = entry.get("quotaLimits")
    if hit and hit.get("status") == "rejected":  # Claude writes a limit down only when it is reached
        minutes = 300 if hit.get("rateLimitType") == "five_hour" else 10080
        limit(state, entry["timestamp"], minutes, 100, hit.get("resetsAt"))


def answered(stamp, message, line, state):
    """Something the agent said or did."""
    at = state["seen"] = activity.seconds(stamp)
    state["last"] = stamp
    model = str(message.get("model") or "")
    if model and not model.startswith("<"):
        state["model"] = model
    counted(local_day(stamp), message, state)
    if b'"tool_use"' in line:
        touch(state, line)
    state["done"] = message.get("stop_reason") == "end_turn"
    if model.startswith("<"):
        state.pop("asked", None)  # nobody works on that now
        return activity.end(state, at)  # a notice of Claude Code itself, such as a limit that was reached
    if not state.get("turn"):
        start = state.pop("asked", None) or state.get("heard", 0)
        activity.begin(state, start if at - start < 600 else at)
    for part in message.get("content") or []:
        if part.get("type") == "tool_use":
            called(part, state, at)
        else:
            activity.item(state, at)
    if state["done"]:
        activity.end(state, at)


def counted(day, message, state):
    """One answer is logged in several pieces, each with the total so far."""
    use = message["usage"]
    now = [
        use.get("input_tokens", 0) + use.get("cache_creation_input_tokens", 0),
        use.get("cache_read_input_tokens", 0),
        use.get("output_tokens", 0),
    ]
    kept = use.get("cache_creation_input_tokens", 0)
    hours = min(kept, (use.get("cache_creation") or {}).get("ephemeral_1h_input_tokens", 0))
    kind = prices.kind(message.get("model"), now[0] + now[1], fast=use.get("speed") == "fast")
    bill = [now[0] - kept, kept - hours, hours, now[1], now[2]]
    if state.get("message") == message.get("id"):
        more = [new - old for new, old in zip(now, state["message_use"], strict=True)]
        add(state, state["message_day"], *more)
        kind, before = state["message_bill"][0], state["message_bill"][1:]
        billed(state, state["message_day"], kind, [n - old for n, old in zip(bill, before, strict=True)])
    else:
        state["message_day"] = day
        add(state, day, *now)
        billed(state, day, kind, bill)
    state["message"], state["message_use"], state["message_bill"] = message.get("id"), now, [kind, *bill]


def called(part, state, at):
    name, given = part["name"], part.get("input") or {}
    if name == "SubagentHandback":
        state["report"] = part["id"]
    planned(name, given, state)
    if name in ("Bash", "PowerShell", "Agent", "Task") and given.get("description"):
        state.pop("note", None)  # each command has a description of its own
        noted(state, str(given["description"]))
    state.get("bg", {}).pop(str(given.get("task_id")), None)
    kind, names = activity.claude_call(name, given)
    size = sum(len(str(value)) for value in given.values())
    branched(state, str(given.get("command") or ""))
    launched = activity.launches(str(given.get("command") or ""))
    activity.called(state, at, part["id"], kind, names, size, launched=launched)


def planned(name, given, state):
    """Its own list of steps, which it writes whole (TodoWrite) or step by step."""
    if name == "TodoWrite":
        steps = given.get("todos") or []
        state["plan"] = [[str(s.get("content"))[:TITLE], str(s.get("status"))] for s in steps]
    elif name == "TaskCreate" and given.get("subject"):
        state.setdefault("plan", []).append([str(given["subject"])[:TITLE], "pending"])
    elif name == "TaskUpdate" and given.get("status") and str(given.get("taskId")).isdigit():
        number, plan = int(given["taskId"]), state.get("plan", [])
        if 0 < number <= len(plan):
            plan[number - 1][1] = given["status"]


def heard(entry, content, state):
    """An answer to a call, or a new message. Which of the two is all that is kept."""
    at, last = activity.seconds(entry["timestamp"]), state.get("seen", 0)
    state["seen"] = at
    parts = content if isinstance(content, list) else [{"type": "text", "text": str(content)}]
    parts = [part for part in parts if isinstance(part, dict)]
    answers = [part for part in parts if part.get("type") == "tool_result"]
    if answers:
        ended = [activity.returned(state, at, p.get("tool_use_id"), *failed(p)) for p in answers]
        for part in answers:
            activity.committed(state, at, text_of(part.get("content")))
        if any(p.get("tool_use_id") == state.get("report", "") for p in answers):
            state["done"] = (
                True  # a helper handed in its report: that is its last step, whatever it left running
            )
            state["bg"] = {}
            activity.end(state, at)
        if isinstance(entry.get("toolUseResult"), dict):
            left_behind(entry["toolUseResult"], state, at, ended[0])
        return
    waits = any(call[1] == "wait" for call in state.get("open", {}).values())
    if at - last > (6 * 3600 if waits else QUIET):
        activity.end(state, last)  # it had stopped without a word
    text = next((str(p.get("text")) for p in parts if p.get("type") == "text"), "")
    told(state, at, text)
    if entry.get("isSidechain") and "task" not in state:
        tasked(state, text)
    state["heard"] = at
    by_a_person = not entry.get("isMeta") or (entry.get("origin") or {}).get("kind") == "coordinator"
    if text.startswith("[Request interrupted"):
        activity.end(state, at)
    elif by_a_person and not text.startswith(("<command-", "<local-command", "<bash-")):
        state["asked"] = at


def text_of(content):
    if isinstance(content, list):
        return "\n".join(str(part.get("text") or "") for part in content if isinstance(part, dict))
    return str(content or "")


def failed(answer):
    """A command that ended with an error says "Exit code". Other errors, such as a refused command, are none of its own.
    Returns whether it failed, and with what error."""
    if not answer.get("is_error"):
        return (False if answer.get("is_error") is False else None), None
    content = answer.get("content")
    text = content if isinstance(content, str) else json.dumps(content)
    return (True, activity.error_of(text)) if "Exit code" in text[:200] else (None, None)


def left_behind(result, state, at, ended):
    """A command that goes on in the background, or a watch, which wakes the agent once or more often."""
    if task := result.get("backgroundTaskId"):
        start, name = ended or (at, "")
        state.setdefault("bg", {})[task] = [start, name, start + 7200]
    elif "timeoutMs" in result and (task := result.get("taskId")):
        lasts = 7200 if result.get("persistent") else result["timeoutMs"] // 1000
        state.setdefault("bg", {})[task] = [at, "monitor", at + lasts]


def told(state, at, text):
    """A notice about something in the background. A watch goes on after an event, a command is over."""
    text = text[:2000]
    for task in re.findall(r"<task-id>(\w+)</task-id>", text):
        ran = state.get("bg", {}).get(task)
        if ran and (ran[1] != "monitor" or "<status>" in text or "[Monitor " in text):
            del state["bg"][task]
            ended = re.search(r"<status>(\w+)</status>", text)
            failed = (
                {"completed": False, "failed": True}.get(ended[1]) if ended else None
            )  # or it was stopped
            activity.ran_behind(state, at, *ran[:2], failed=failed)
    if not state.get("bg"):
        state.pop("idle", None)
