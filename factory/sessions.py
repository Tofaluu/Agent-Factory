"""Reads Codex's and Claude's own logs for tokens. Only numbers, times, folders and agent names are kept, never what was said."""

import datetime as dt, functools, io, json, os, re, time
from pathlib import Path
import zstandard
from . import activity, config


FOLDER = (
    re.compile(re.escape(config.TREES.name).encode() + rb"[\\/]+([A-Za-z0-9](?:[\w-]*\w)?)")
    if config.TREES
    else re.compile(rb"(?!)")
)
FILE = re.compile(rb"docs[\\/]+tickets[\\/]+([A-Z]+-\d+)-")
READER = "24 %s" % (
    config.REPO.as_posix() if config.REPO else "*"
)  # raise the number when a log should be read again from its start


STAMP = re.compile(rb'"timestamp":"([^"]+)"')


def read_log(path, known, tool):
    """Continues where the last read stopped. State: who the session is, and its tokens per day."""
    root = {"root": known[1]["root"]} if known and known[1].get("root") else {}
    fresh = lambda: (0, {"days": {}, "total": [0, 0, 0], "reader": READER, "tool": tool} | root)
    position, state = known if known and known[1].get("reader") == READER else fresh()
    size = path.stat().st_size
    if path.suffix == ".zst":
        return read_packed(path, size, position, state, fresh, tool)
    if size == position:
        return position, state, False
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
            (codex_line if tool == "codex" else claude_line)(line, state)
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


def add(state, day, new, reused, output):
    places = [state["days"].setdefault(day, [0, 0, 0])]
    if new and state.get("seen"):  # for each minute, to replay it
        minute, spent = state["seen"] // 60 * 60, state.setdefault("spent", [])
        if spent and spent[-1][0] == minute:
            spent[-1][1] += new
        else:
            spent.append([minute, new])
    if on := state.get("on"):
        places.append(state.setdefault("parts", {}).setdefault(day, {}).setdefault(on[0], [0, 0, 0]))
    for d in places:
        d[0] += new
        d[1] += reused
        d[2] += output


def touch(line, state):
    """A command was given: which ticket's folder does it use? Only the ticket's number is kept. What follows counts for that ticket, until
    another one is used or ten commands went by without it."""
    kind, ids = (
        "folders",
        {
            (re.match(r"[A-Z]+-\d+(?=-|$)", name) or [name])[0]
            for name in {m.decode() for m in FOLDER.findall(line)}
        },
    )  # C-135-red is C-135's too
    if not ids:
        kind, ids = "files", {m.decode() for m in FILE.findall(line)}
    for t in ids:
        state.setdefault(kind, {})[t] = state.get(kind, {}).get(t, 0) + 1
    on = state.get("on")
    if ids:
        state["on"] = [ids.pop(), 0] if len(ids) == 1 else None
    elif on:
        state["on"] = [on[0], on[1] + 1] if on[1] < 9 else None


def place_of(state, tickets, agent=""):
    """The folder nearly all commands used, which is a ticket's or nobody's; without any folder, the only ticket whose file was opened.
    A Codex helper's log begins with a copy of the conversation that started it, so a folder named after the helper goes first."""
    folders, files = state.get("folders", {}), state.get("files", {})
    if agent and (
        own := [f for f in folders if f not in tickets and f.lower().endswith("-" + agent.lower())]
    ):
        return max(own, key=folders.get), "worked in a folder with its own name"
    if folders:
        best = max(folders, key=folders.get)
        return (
            (
                best,
                "worked in the ticket's folder" if best in tickets else "worked in a folder without a ticket",
            )
            if folders[best] >= 0.8 * sum(folders.values())
            else None
        )
    return (
        (next(iter(files)), "used only this ticket's file")
        if len(files) == 1 and next(iter(files)) in tickets
        else None
    )


def limit(state, stamp, minutes, used, resets):
    """Keeps one entry for each step of a usage limit: window, reset, percent, first and last time seen."""
    if not minutes or not resets or used is None:
        return
    resets = round(resets / 600) * 600
    known = state.setdefault("limits", [])
    last = next((x for x in reversed(known) if x[0] == minutes), None)
    if last and last[1:3] == [resets, used]:
        last[4] = stamp
    else:
        known.append([minutes, resets, used, stamp, stamp])


def local_day(stamp):
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().date().isoformat()


def codex_line(line, state):
    if "id" not in state:
        head = json.loads(line)["payload"]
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
        return
    state["line"] += 1
    if state["line"] < state["own"] and b'"token_count"' not in line[:400]:
        return  # a helper's log can begin with a copy of the conversation that started it
    if not (m := STAMP.search(line[:100])):
        return
    at = state["seen"] = activity.seconds(m[1].decode())
    if b'"token_count"' in line[:400]:  # a running total: keep what was added since the last one
        r = json.loads(line)
        t = (r["payload"].get("info") or {}).get("total_token_usage")
        for part in ("primary", "secondary"):
            if window := (r["payload"].get("rate_limits") or {}).get(part):
                limit(
                    state,
                    r["timestamp"],
                    window.get("window_minutes"),
                    window.get("used_percent"),
                    window.get("resets_at"),
                )
        if not t:
            return
        total = [t["input_tokens"] - t["cached_input_tokens"], t["cached_input_tokens"], t["output_tokens"]]
        old = state["total"]
        if sum(total) < sum(old):
            old = [0, 0, 0]
        state["last"] = r["timestamp"]
        if state["line"] < state["own"]:
            state["total"] = total
            return
        add(state, local_day(r["timestamp"]), *[max(0, a - b) for a, b in zip(total, old)])
        state["total"] = total
    elif b'"function_call"' in line[:400] or b'"custom_tool_call"' in line[:400]:
        touch(line, state)
        call = json.loads(line)["payload"]
        given = str(call.get("input") or call.get("arguments") or "")
        activity.called(
            state,
            at,
            call["call_id"],
            *activity.codex_call(call["name"], given),
            len(given),
            activity.launches(given),
            activity.asks_for(state, at, given),
        )
    elif b'"function_call_output"' in line[:400] or b'"custom_tool_call_output"' in line[:400]:
        got = json.loads(line)["payload"]
        key = got.get("call_id")
        asked = state.get("open", {}).get(key)
        if asked and asked[1] == "run":
            activity.left_running(state, at, asked[3] or asked[0], asked[2], str(got.get("output") or ""))
        activity.returned(state, at, key)
    elif b'"task_started"' in line[:300]:
        if state.get("turn"):
            activity.end(state, state.get("before", at))  # the last turn never said that it was over
        state["done"] = False
        activity.begin(state, at)
    elif b'"task_complete"' in line[:300] or b'"turn_aborted"' in line[:300]:
        state["done"] = True
        activity.end(state, at)
    elif b'"reasoning"' in line[:300] or b'"message"' in line[:300] or b'"agent_message"' in line[:300]:
        activity.item(state, at)
    elif not state.get("model") and b'"turn_context"' in line[:200]:
        state["model"] = json.loads(line)["payload"].get("model")
    state["before"] = at


def claude_line(line, state):
    if (
        b'"queue-operation"' in line and b"<task-id>" in line
    ):  # a background command ended while the agent was at work
        r = json.loads(line)
        if r.get("type") == "queue-operation" and r.get("operation") == "enqueue":
            told(state, activity.seconds(r["timestamp"]), str(r.get("content") or ""))
        return
    if (
        b'"usage"' not in line
        and b'"quotaLimits"' not in line
        and b'"type":"user"' not in line
        and "at" in state
    ):
        return
    r = json.loads(line)
    if "script" not in state and r.get("entrypoint"):
        state["script"] = r["entrypoint"].startswith("sdk")  # "claude -p" and programs, nobody talks to these
    if "at" not in state and r.get("timestamp"):
        state.update(at=r["timestamp"], cwd=r.get("cwd") or "")
    if r.get("cwd") and not state.get("cwd"):
        state["cwd"] = r["cwd"]
    if (hit := r.get("quotaLimits")) and hit.get(
        "status"
    ) == "rejected":  # Claude writes a limit down only when it is reached
        limit(
            state,
            r["timestamp"],
            300 if hit.get("rateLimitType") == "five_hour" else 10080,
            100,
            hit.get("resetsAt"),
        )
    m = r.get("message")
    if r.get("type") == "user" and isinstance(m, dict):
        return claude_heard(r, m.get("content"), state)
    if r.get("type") != "assistant" or not m.get("usage"):
        return
    at = state["seen"] = activity.seconds(r["timestamp"])
    u = m["usage"]
    now = [
        u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0),
        u.get("cache_read_input_tokens", 0),
        u.get("output_tokens", 0),
    ]
    if m.get("model") and not m["model"].startswith("<"):
        state["model"] = m["model"]
    day = local_day(r["timestamp"])
    state["last"] = r["timestamp"]
    if state.get("message") == m.get(
        "id"
    ):  # one answer is logged in several pieces, each with the total so far
        add(state, state["message_day"], *[a - b for a, b in zip(now, state["message_use"])])
    else:
        state["message_day"] = day
        add(state, day, *now)
    if b'"tool_use"' in line:
        touch(line, state)
    state["message"], state["message_use"], state["done"] = (
        m.get("id"),
        now,
        m.get("stop_reason") == "end_turn",
    )
    if str(m.get("model")).startswith("<"):
        return activity.end(state, at)  # a notice of Claude Code itself, such as a limit that was reached
    if not state.get("turn"):
        activity.begin(
            state, start if at - (start := state.pop("asked", None) or state.get("heard", 0)) < 600 else at
        )
    for part in m.get("content") or []:
        if part.get("type") != "tool_use":
            activity.item(state, at)
            continue
        if part["name"] == "SubagentHandback":
            state["report"] = part["id"]
        given = part.get("input") or {}
        command = str(given.get("command") or "")
        state.get("bg", {}).pop(str(given.get("task_id")), None)
        activity.called(
            state,
            at,
            part["id"],
            *activity.claude_call(part["name"], given),
            sum(len(str(v)) for v in given.values()),
            activity.launches(command),
        )
    if state["done"]:
        activity.end(state, at)


def claude_heard(r, content, state):
    """An answer to a call, or a new message. Which of the two is all that is kept, and which background command ended."""
    at, last = activity.seconds(r["timestamp"]), state.get("seen", 0)
    state["seen"] = at
    parts = content if isinstance(content, list) else [{"type": "text", "text": str(content)}]
    answers = [p for p in parts if isinstance(p, dict) and p.get("type") == "tool_result"]
    ended = [activity.returned(state, at, p.get("tool_use_id")) for p in answers]
    if any(p.get("tool_use_id") == state.get("report", "") for p in answers):
        state["done"] = True
        activity.end(state, at)  # a helper handed in its report: that is its last step
    if answers:
        if isinstance(r.get("toolUseResult"), dict) and (task := r["toolUseResult"].get("backgroundTaskId")):
            start, name = ended[0] or (at, "")
            state.setdefault("bg", {})[task] = [start, name, start + 7200]
        elif (
            isinstance(r.get("toolUseResult"), dict)
            and "timeoutMs" in r["toolUseResult"]
            and (task := r["toolUseResult"].get("taskId"))
        ):  # a watch: it wakes the agent, once or more often
            state.setdefault("bg", {})[task] = [
                at,
                "monitor",
                at
                + (7200 if r["toolUseResult"].get("persistent") else r["toolUseResult"]["timeoutMs"] // 1000),
            ]
        return
    if at - last > (6 * 3600 if any(c[1] == "wait" for c in state.get("open", {}).values()) else 1200):
        activity.end(state, last)  # it had stopped without a word
    text = next((str(p.get("text")) for p in parts if isinstance(p, dict) and p.get("type") == "text"), "")
    told(state, at, text)
    state["heard"] = at
    if text.startswith("[Request interrupted"):
        activity.end(state, at)
    elif (
        not r.get("isMeta") or (r.get("origin") or {}).get("kind") == "coordinator"
    ) and not text.startswith(("<command-", "<local-command", "<bash-")):
        state["asked"] = at


def told(state, at, text):
    """A notice about something in the background. A watch goes on after an event, a command is over."""
    for task in re.findall(r"<task-id>(\w+)</task-id>", text[:2000]):
        ran = state.get("bg", {}).get(task)
        if ran and (ran[1] != "monitor" or "<status>" in text[:2000] or "[Monitor " in text[:2000]):
            del state["bg"][task]
            activity.ran_behind(state, at, *ran[:2])


def titled(path):
    """What a helper of Claude was started for, in a few words."""
    try:
        return str(
            json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8")).get("description") or ""
        )[:60]
    except (OSError, ValueError, AttributeError):
        return ""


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


started_in = {}  # a log of Claude's: where its session ran


def wanted(path):
    """The logs of other projects need not be read. A look at the first lines tells; the name of the log's folder does not, shop/web and shop-web have the same."""
    if config.REPO is None:
        return True
    if path not in started_in:
        try:
            with open(path, "rb") as f:
                cwd = next(
                    (
                        r["cwd"]
                        for r in (
                            json.loads(line)
                            for line, _ in zip(f, range(50))
                            if b'"cwd"' in line and line.endswith(b"\n")
                        )
                        if isinstance(r, dict) and r.get("cwd")
                    ),
                    None,
                )
        except (OSError, ValueError):
            return True
        if not cwd:
            return True
        started_in[path] = cwd
    return ours(started_in[path])


def tidy(cwd):
    return cwd.replace("\\", "/").rstrip("/")


def same(cwd):
    return os.path.normcase(tidy(str(cwd))).replace("\\", "/")  # Windows does not tell C:/Shop from c:/shop


TOPS = [
    top
    for repo in ({config.REPO, config.REPO.resolve()} if config.REPO else ())
    for top in (repo, repo.with_name(repo.name + "-wt"))
]  # a log may name a link or what it leads to


@functools.lru_cache(maxsize=None)
def real(cwd):
    try:
        return str(Path(cwd).resolve()) if Path(cwd).is_absolute() else cwd
    except (OSError, RuntimeError):
        return cwd


def at_top(cwd):
    return any(same(at) == same(top) for at in (cwd, real(cwd)) for top in TOPS[::2])


@functools.lru_cache(maxsize=None)
def ours(cwd, root=None):
    """Does a session in this folder belong to what is followed? The project's own folder, one inside it, or one of its worktrees."""
    return (
        config.REPO is None
        or any((same(at) + "/").startswith(same(top) + "/") for at in (cwd, real(cwd)) for top in TOPS)
        or at_top(root or root_of(cwd))
    )


@functools.lru_cache(maxsize=None)
def root_of(cwd):
    """The project a session worked on: the repository's folder, also from a folder inside it or from a worktree."""
    cwd = re.sub(r"/\.claude/worktrees/.*", "", tidy(cwd))
    here = Path(cwd)
    if not cwd or cwd.endswith(":"):
        return ""  # no folder, or a whole drive
    for folder in (here, *here.parents):
        try:
            if folder.name.endswith("-wt") and (folder.with_name(folder.name[:-3]) / ".git").exists():
                return folder.with_name(
                    folder.name[:-3]
                ).as_posix()  # maybe a worktree that was removed since
            if (folder / ".git").is_dir():
                return folder.as_posix()
            if (folder / ".git").is_file():
                store = re.search(
                    r"gitdir: (.+)[\\/]worktrees[\\/]",
                    (folder / ".git").read_text(encoding="utf-8", errors="replace"),
                )
                if not store:
                    return folder.as_posix()
                store = Path(os.path.normpath(folder / store[1]))
                return (
                    store.parent
                    if store.name in (".git", ".bare")
                    else store.with_name(store.name.removesuffix(".git"))
                ).as_posix()
        except OSError:
            break
    return cwd


def called(roots):
    """A name for each project: its folder's, with the folders above it as far as two would be called the same."""
    parts = {same(r): r.split("/") for r in roots}
    names = {}
    for key, p in parts.items():
        n = next(
            (
                n
                for n in range(1, len(p))
                if not any(
                    k != key and same("/".join(o[-n:])) == same("/".join(p[-n:])) for k, o in parts.items()
                )
            ),
            len(p),
        )
        names[key] = "/".join(p[-n:]) or "Unknown folder"
    return {r: names[same(r)] for r in roots}


def collect(rows, positions, tickets, worked):
    """A session belongs to a ticket if it ran in the ticket's worktree, or if its agent's name ends in the ticket's number and only one
    ticket with that number was being worked on. The rest is shared or not matched, and says so."""
    numbers = {}
    moved = {}
    starts = {}
    launched = []
    by_hand = []
    for t in tickets:
        numbers.setdefault(t.split("-")[1].lstrip("0"), set()).add(t)
    for key, a in rows.get("attempts").items():
        if a["started_at"] and not a["day_only"]:
            starts.setdefault(a["ticket_id"], []).append((a["started_at"], key, a["role"]))

    def logs():
        here, met = set(), set()
        for tool, path in every_log():
            here.add(plain(path))
            position, s, new = read_log(path, positions.get(plain(path)), tool)
            if new:
                moved[plain(path)] = (position, s)
            met.add(key_of(path, s))
            yield tool, path, s
        for path, (_, s) in positions.items():  # the tools delete old logs; what was read from them stays
            if path not in here and s.get("tool") and key_of(Path(path), s) not in met:
                yield s["tool"], Path(path), s

    for tool, path, s in logs():
        for minutes, resets, used, first, last in s.get(
            "limits", []
        ):  # a limit is the account's, whatever project the session was for
            key = (tool, minutes, resets, used)
            first, last = [dt.datetime.fromisoformat(x.replace("Z", "+00:00")) for x in (first, last)]
            old = rows.get("limits").get(key)
            rows.put(
                "limits",
                key,
                tool=tool,
                minutes=minutes,
                resets_at=dt.datetime.fromtimestamp(resets, dt.timezone.utc),
                used=used,
                at=min(first, old["at"]) if old else first,
                seen=max(last, old["seen"]) if old else last,
            )
        cwd = tidy(s.get("cwd", ""))
        script = by_script(path, s)
        if "at" not in s or not ours(cwd, s.get("root")) or unused(s):
            continue
        at = dt.datetime.fromisoformat(s["at"].replace("Z", "+00:00"))
        agent = s.get("agent") or ""
        if tool == "claude" and "title" not in s:
            s["title"] = titled(path)
        agent = agent or s.get("title", "")
        top = (
            tool == "codex"
            and not s.get("child")
            and not script
            or tool == "claude"
            and "subagents" not in path.parts
            and not script
        )  # somebody talks to it
        main = top and not inside_tree(cwd) and (tool == "codex" or bool(config.REPO) and at_top(cwd))
        inside = config.TREES and re.search(re.escape(config.TREES.name) + r"/([A-Z]+-\d+)(?:/|$)", cwd)
        tid = attempt = folder = None
        work, how = "unknown", "not connected"
        if not tickets:
            folder, how, work = (
                s.get("root") or root_of(cwd),
                "ran in the project's folder",
                "coordinate" if top else work_from(agent),
            )
        elif inside and inside[1] in tickets:
            tid, how = inside[1], "ran in the ticket's folder"
            work = work_from(agent)
            near = min(
                ((abs((begin - at).total_seconds()), key, role) for begin, key, role in starts.get(tid, [])),
                default=(999,),
            )
            if near[0] < 120:
                attempt = near[1]
                work = "review" if near[2] == "review" else "build"
        elif not main and (found := place_of(s, tickets, agent)):
            tid, how = found
            work = work_from(agent)
            if tid not in tickets:
                tid, folder = None, tid
        elif m := re.search(r"[a-z](\d{2,3})(?:final)?$", agent):
            alike = numbers.get(m[1].lstrip("0"), set())
            close = [t for t in alike if any(abs(c - at.timestamp()) < 6 * 3600 for c in worked.get(t, []))]
            if len(close) == 1:
                tid, how = close[0], "agent's name and time"
                work = work_from(agent)
            elif alike:
                how = "could be " + ", ".join(sorted(close or alike))
        elif tool == "codex" and top:
            work, how = "coordinate", "runs the other agents, many tickets"
        elif top and at_top(cwd):
            work, how = "coordinate", "ran in the main folder, many tickets"
        key = key_of(path, s)
        parent = parent_of(path, s)
        launched += [(t, key) for t in s.get("launched", ())]
        if script:
            by_hand.append((key, at.timestamp()))
        for start, end, kind, name, place in s.get("acts", ()):
            rows.put(
                "activity",
                (key, start),
                session_id=key,
                started_at=moment(start),
                day=moment(start).astimezone().date(),
                seconds=end - start,
                kind=kind,
                name=name,
                place=place if tickets else "",
            )
        for i, (start, took, names) in enumerate(s.get("runs", ())):
            rows.put(
                "runs",
                (key, i),
                session_id=key,
                number=i,
                started_at=moment(start),
                day=moment(start).astimezone().date(),
                seconds=took,
                names=sorted(names),
            )
        rows.put(
            "sessions",
            key,
            id=key,
            parent=parent,
            tool=tool,
            ticket_id=tid,
            attempt_id=attempt,
            agent=agent or ("codex" if tool == "codex" else "claude"),
            work=work,
            model=s.get("model"),
            started_at=at,
            last_active=max(at, dt.datetime.fromisoformat(s.get("last", s["at"]).replace("Z", "+00:00"))),
            finished=bool(s.get("done")),
            behind=moment(max(b[2] for b in s["bg"].values())) if s.get("bg") else None,
            matched_by=how,
            folder=folder,
        )
        for day, whole in s["days"].items():
            parts = s.get("parts", {}).get(day, {}) if not tid and not folder else {}
            for t, (new_input, reused, output) in [
                *parts.items(),
                ("", [n - sum(p[i] for p in parts.values()) for i, n in enumerate(whole)]),
            ]:
                if new_input or reused or output:
                    rows.put(
                        "session_days",
                        (key, day, t),
                        session_id=key,
                        day=day,
                        place=t,
                        new_input=max(0, new_input),
                        reused_input=max(0, reused),
                        output=max(0, output),
                    )
    for key, at in by_hand:
        rows.get("sessions")[key]["parent"] = started_by(rows, key, at, launched)
    for row in rows.get("sessions").values():
        if row["parent"] not in rows.get("sessions"):
            row["parent"] = None
    if not tickets:
        names = called({row["folder"] for row in rows.get("sessions").values()})
        for row in rows.get("sessions").values():
            row["folder"] = names[row["folder"]]
    return moved


def moment(at):
    return dt.datetime.fromtimestamp(at, dt.timezone.utc)


def unused(s):
    return (
        s.get("tool") == "codex" and not s["days"] and s.get("seen", 0) < time.time() - 86400
    )  # Codex keeps empty copies of Claude's sessions


def by_script(path, s):
    return bool(
        s.get("by_hand") or s.get("script") and "subagents" not in path.parts
    )  # started from a command line


def key_of(path, s):
    return s.get("id") or "claude:" + path.stem


def parent_of(path, s):
    return "claude:" + path.parent.parent.name if path.parent.name == "subagents" else s.get("parent")


def builder(rows, session):
    """An agent from the command line that nobody seems to have started, such as a review that had to wait for its turn: it is put below
    the conversation that was building its ticket then."""
    tool = next(
        (
            t
            for t in ("claude", "codex")
            if session["ticket_id"]
            and str(rows.get("tickets")[session["ticket_id"]]["assigned"]).lower().startswith(t)
        ),
        None,
    )
    return max(
        (
            (s["started_at"], s["id"])
            for s in rows.get("sessions").values()
            if s["tool"] == tool
            and s["work"] == "coordinate"
            and s["started_at"] <= session["started_at"] <= s["last_active"]
        ),
        default=(0, None),
    )[1]


def started_by(rows, key, at, launched):
    """The conversation that builds the ticket, or one of the same tool that just gave such a command; without a ticket, whoever gave it."""
    lead = builder(rows, rows.get("sessions")[key])
    same = [x for x in launched if not lead or x[1].startswith("claude:") == lead.startswith("claude:")]
    return launcher(at, same) or lead


def launcher(at, launched):
    """Who started an agent from the command line: whoever gave such a command last, in the two minutes before."""
    return max(((t, key) for t, key in launched if -2 <= at - t <= 120), default=(0, None))[1]


def inside_tree(cwd):
    return bool(config.TREES) and "/" + config.TREES.name + "/" in cwd


def work_from(agent):
    from .words import work_of

    return work_of(agent) if agent else "unknown"
