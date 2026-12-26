"""Reads Codex's and Claude's own logs for tokens. Only numbers, times, folders and agent names are kept, never what was said."""
import datetime as dt, json, re
from pathlib import Path
from . import config


READER = 3                                                                       # raise it when a log should be read again from its start


def read_log(path, known, tool):
    """Continues where the last read stopped. State: who the session is, and its tokens per day."""
    fresh = lambda: (0, {"days": {}, "total": [0, 0, 0], "reader": READER, "tool": tool})
    position, state = known if known and known[1].get("reader") == READER else fresh()
    size = path.stat().st_size
    if size == position: return position, state, False
    if size < position: position, state = fresh()                                # the file was replaced
    with open(path, "rb") as f:
        f.seek(position)
        for line in f:
            if not line.endswith(b"\n"): break                                   # still being written
            position += len(line)
            try: (codex_line if tool == "codex" else claude_line)(line, state)
            except (ValueError, KeyError, TypeError, AttributeError): state["unread"] = state.get("unread", 0) + 1
    return position, state, True


def add(state, day, new, reused, output):
    d = state["days"].setdefault(day, [0, 0, 0]); d[0] += new; d[1] += reused; d[2] += output


def limit(state, stamp, minutes, used, resets):
    """Keeps one entry for each step of a usage limit: window, reset, percent, first and last time seen."""
    if not minutes or not resets or used is None: return
    resets = round(resets / 600) * 600; known = state.setdefault("limits", []); last = next((x for x in reversed(known) if x[0] == minutes), None)
    if last and last[1:3] == [resets, used]: last[4] = stamp
    else: known.append([minutes, resets, used, stamp, stamp])


def local_day(stamp):
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().date().isoformat()


def codex_line(line, state):
    if "id" not in state:
        head = json.loads(line)["payload"]; source = head.get("source"); sub = source.get("subagent") if isinstance(source, dict) else None
        spawn = sub.get("thread_spawn", {}) if isinstance(sub, dict) else {}
        state.update(id=head["id"], cwd=head.get("cwd") or "", at=head["timestamp"], agent=(spawn.get("agent_path") or "").split("/")[-1],
                     by_hand=source == "exec", child=bool(sub))
    elif b'"token_count"' in line[:400]:                                         # a running total: keep what was added since the last one
        r = json.loads(line); t = (r["payload"].get("info") or {}).get("total_token_usage")
        for part in ("primary", "secondary"):
            if window := (r["payload"].get("rate_limits") or {}).get(part): limit(state, r["timestamp"], window.get("window_minutes"), window.get("used_percent"), window.get("resets_at"))
        if not t: return
        total = [t["input_tokens"] - t["cached_input_tokens"], t["cached_input_tokens"], t["output_tokens"]]; old = state["total"]
        if sum(total) < sum(old): old = [0, 0, 0]
        state["last"] = r["timestamp"]; add(state, local_day(r["timestamp"]), *[max(0, a - b) for a, b in zip(total, old)]); state["total"] = total
    elif b'"task_started"' in line[:300]: state["done"] = False
    elif b'"task_complete"' in line[:300] or b'"turn_aborted"' in line[:300]: state["done"] = True
    elif not state.get("model") and b'"turn_context"' in line[:200]: state["model"] = json.loads(line)["payload"].get("model")


def claude_line(line, state):
    if b'"usage"' not in line and b'"quotaLimits"' not in line and "at" in state: return
    r = json.loads(line)
    if "at" not in state and r.get("timestamp"): state.update(at=r["timestamp"], cwd=r.get("cwd") or "")
    if r.get("cwd") and not state.get("cwd"): state["cwd"] = r["cwd"]
    if (hit := r.get("quotaLimits")) and hit.get("status") == "rejected":        # Claude writes a limit down only when it is reached
        limit(state, r["timestamp"], 300 if hit.get("rateLimitType") == "five_hour" else 10080, 100, hit.get("resetsAt"))
    m = r.get("message")
    if r.get("type") != "assistant" or not m.get("usage"): return
    u = m["usage"]; now = [u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0), u.get("cache_read_input_tokens", 0), u.get("output_tokens", 0)]
    if m.get("model") and not m["model"].startswith("<"): state["model"] = m["model"]
    day = local_day(r["timestamp"]); state["last"] = r["timestamp"]
    if state.get("message") == m.get("id"):                                      # one answer is logged in several pieces, each with the total so far
        add(state, state["message_day"], *[a - b for a, b in zip(now, state["message_use"])])
    else: state["message_day"] = day; add(state, day, *now)
    state["message"], state["message_use"], state["done"] = m.get("id"), now, m.get("stop_reason") == "end_turn"


def every_log():
    for p in config.CODEX_LOGS.glob("**/*.jsonl"): yield "codex", p
    for top in config.CLAUDE_LOGS.glob("*%s*" % config.REPO.name):
        for p in top.glob("**/*.jsonl"): yield "claude", p


def collect(rows, positions, tickets, worked):
    """A session belongs to a ticket if it ran in the ticket's worktree, or if its agent's name ends in the ticket's number and only one
    ticket with that number was being worked on. The rest is shared or not matched, and says so."""
    numbers = {}; moved = {}; starts = {}
    for t in tickets: numbers.setdefault(t.split("-")[1].lstrip("0"), set()).add(t)
    for key, a in rows.get("attempts").items():
        if a["started_at"] and not a["day_only"]: starts.setdefault(a["ticket_id"], []).append((a["started_at"], key, a["role"]))
    def logs():
        here = set()
        for tool, path in every_log():
            here.add(str(path)); position, s, new = read_log(path, positions.get(str(path)), tool)
            if new: moved[str(path)] = (position, s)
            yield tool, path, s
        for path, (_, s) in positions.items():                                   # the tools delete old logs; what was read from them stays
            if path not in here and s.get("tool"): yield s["tool"], Path(path), s
    for tool, path, s in logs():
        for minutes, resets, used, first, last in s.get("limits", []):               # a limit is the account's, whatever project the session was for
            key = (tool, minutes, resets, used); first, last = [dt.datetime.fromisoformat(x.replace("Z", "+00:00")) for x in (first, last)]; old = rows.get("limits").get(key)
            rows.put("limits", key, tool=tool, minutes=minutes, resets_at=dt.datetime.fromtimestamp(resets, dt.timezone.utc), used=used, at=min(first, old["at"]) if old else first, seen=max(last, old["seen"]) if old else last)
        cwd = s.get("cwd", "").replace("\\", "/").rstrip("/")
        if "at" not in s or config.REPO.name not in cwd: continue
        at = dt.datetime.fromisoformat(s["at"].replace("Z", "+00:00")); agent = s.get("agent") or ""
        inside = re.search(re.escape(config.TREES.name) + r"/([A-Z]+-\d+)(?:/|$)", cwd)
        tid = attempt = None; work, how = "unknown", "no ticket named"
        if inside and inside[1] in tickets:
            tid, how = inside[1], "ran in the ticket's folder"; work = work_from(agent)
            near = min(((abs((begin - at).total_seconds()), key, role) for begin, key, role in starts.get(tid, [])), default=(999,))
            if near[0] < 120: attempt = near[1]; work = "review" if near[2] == "review" else "build"
        elif m := re.search(r"[a-z](\d{2,3})(?:final)?$", agent):
            same = numbers.get(m[1].lstrip("0"), set()); close = [t for t in same if any(abs(c - at.timestamp()) < 6 * 3600 for c in worked.get(t, []))]
            if len(close) == 1: tid, how = close[0], "agent's name and time"; work = work_from(agent)
            elif same: how = "could be " + ", ".join(sorted(close or same))
        elif tool == "codex" and not s.get("child") and not s.get("by_hand"): work, how = "coordinate", "runs the other agents, many tickets"
        elif tool == "claude" and "subagents" not in path.parts and cwd.endswith("/" + config.REPO.name): work, how = "coordinate", "ran in the main folder, many tickets"
        key = s.get("id") or "claude:" + path.stem
        rows.put("sessions", key, id=key, tool=tool, ticket_id=tid, attempt_id=attempt, agent=agent or ("codex" if tool == "codex" else "claude"), work=work,
                 model=s.get("model"), started_at=at, last_active=max(at, dt.datetime.fromisoformat(s.get("last", s["at"]).replace("Z", "+00:00"))), finished=bool(s.get("done")), matched_by=how)
        for day, (new_input, reused, output) in s["days"].items():
            if new_input or reused or output: rows.put("session_days", (key, day), session_id=key, day=day, new_input=max(0, new_input), reused_input=max(0, reused), output=max(0, output))
    return moved


def work_from(agent):
    from .words import work_of
    return work_of(agent) if agent else "unknown"
