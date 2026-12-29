"""Reads the log of one Codex session, line by line."""

import json
import re

from . import activity, helpers, prices
from .state import TITLE, add, billed, branched, limit, local_day, noted, on_branch, touch

STAMP = re.compile(rb'"timestamp":"([^"]+)"')
CODE = re.compile(r'"?exit_code"?\W{1,3}(-?\d+)')


def read(line, state):
    if "id" not in state:
        return begins(json.loads(line)["payload"], state)
    state["line"] += 1
    head = line[:400]
    copied = (
        state["line"] < state["own"]
    )  # a helper's log can begin with a copy of the conversation that started it
    if copied and b'"token_count"' not in head:
        return
    if not (stamp := STAMP.search(line[:100])):
        return
    at = state["seen"] = activity.seconds(stamp[1].decode())
    if b'"token_count"' in head:
        counted(json.loads(line), state, copied)
    elif b'"function_call"' in head or b'"custom_tool_call"' in head:
        touch(state, line)
        called(json.loads(line)["payload"], state, at)
    elif b'"function_call_output"' in head or b'"custom_tool_call_output"' in head:
        answered(json.loads(line)["payload"], state, at)
    elif b'"task_started"' in head:
        if state.get("turn"):
            activity.end(state, state.get("before", at))  # the last turn never said that it was over
        state["done"] = False
        activity.begin(state, at)
    elif b'"task_complete"' in head or b'"turn_aborted"' in head:
        state["done"] = True
        activity.end(state, at)
    elif b'"reasoning"' in head or b'"message"' in head or b'"agent_message"' in head:
        activity.item(state, at)
        said(line, state)
    elif b'"turn_context"' in head:  # the model can change from turn to turn
        state["model"] = json.loads(line)["payload"].get("model") or state.get("model")
    state["before"] = at


def begins(head, state):
    """The first line says who it is and who started it."""
    source = head.get("source")
    sub = source.get("subagent") if isinstance(source, dict) else None
    spawn = sub.get("thread_spawn", {}) if isinstance(sub, dict) else {}
    state.update(
        id=head["id"],
        cwd=head.get("cwd") or "",
        at=head["timestamp"],
        agent=(spawn.get("agent_path") or "").split("/")[-1],
        by_hand=source == "exec",
        child=bool(sub),
        parent=spawn.get("parent_thread_id"),
        line=0,
        own=head.get("subagent_history_start_ordinal") or 0,
    )
    on_branch(state, (head.get("git") or {}).get("branch"))


def counted(entry, state, copied):
    """Tokens come as a running total: what was added since the last one is kept."""
    stamp, told = entry["timestamp"], entry["payload"]
    for part in ("primary", "secondary"):
        if window := (told.get("rate_limits") or {}).get(part):
            limit(
                state,
                stamp,
                window.get("window_minutes"),
                window.get("used_percent"),
                window.get("resets_at"),
            )
    use = (told.get("info") or {}).get("total_token_usage")
    if not use:
        return
    reused = use["cached_input_tokens"]
    total, old = [use["input_tokens"] - reused, reused, use["output_tokens"]], state["total"]
    if sum(total) < sum(old):
        old = [0, 0, 0]
    if not copied:
        more = [max(0, now - before) for now, before in zip(total, old, strict=True)]
        add(state, local_day(stamp), *more)
        size = (told["info"].get("last_token_usage") or {}).get("input_tokens", 0)
        kept = min(more[0], max(0, use.get("cache_write_input_tokens", 0) - state.get("kept", 0)))
        bill = [more[0] - kept, kept, 0, more[1], more[2]]
        billed(state, local_day(stamp), prices.kind(state.get("model"), size), bill)
    state["kept"] = use.get("cache_write_input_tokens", 0)
    state["last"], state["total"] = stamp, total


def said(line, state):
    """Codex tells between its steps what it is about to do. Its final answer is something else."""
    if b'"commentary"' not in line:
        return
    message = json.loads(line)["payload"]
    if message.get("phase") == "commentary":
        noted(state, text_of(message.get("content")))


def called(call, state, at):
    given = str(call.get("input") or call.get("arguments") or "")
    branched(state, given)
    now = helpers.remember(state, given)
    kind, names = activity.codex_call(call["name"], now)
    again = activity.asks_for(state, at, now)
    if kind == "run" and not again and not activity.label(names):
        theirs, waits = helpers.used(state, now)
        kind, names = ("wait", []) if waits and not theirs else (kind, theirs or names)
    activity.called(
        state,
        at,
        call["call_id"],
        kind,
        names,
        len(given),
        launched=activity.launches(given),
        again=again,
    )
    if call["name"] == "update_plan":
        steps = json.loads(given).get("plan") or []
        state["plan"] = [[str(s.get("step"))[:TITLE], str(s.get("status"))] for s in steps]


def answered(got, state, at):
    key, answer = got.get("call_id"), text_of(got.get("output"))
    asked = state.get("open", {}).get(key)
    if asked and asked[1] == "run":
        activity.left_running(state, at, asked[3] or asked[0], asked[2], answer)
    wrong = failed(answer)
    activity.returned(state, at, key, wrong, activity.error_of(answer) if wrong else None)
    activity.committed(state, at, answer)


def text_of(output):
    if isinstance(output, list):
        return "\n".join(str(part.get("text") or "") for part in output if isinstance(part, dict))
    return str(output or "")


def failed(answer):
    """True or False when the answer says so. Many do not, and of several commands it is not known which one failed: then None."""
    if answer.startswith("Script failed"):
        return True
    codes = {code != "0" for code in CODE.findall(answer[:3000])}
    return codes.pop() if len(codes) == 1 else None
