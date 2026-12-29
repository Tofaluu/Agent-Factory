"""What an agent was doing, second by second: thinking, writing, running something, or waiting. Read from the times in the session logs.
Kept are times, kinds, the names of files and scripts, what the agent called a command, and the error it ended with.

A session's state holds: acts [start, end, kind, name, folder it worked in] without gaps inside a turn; runs [start, seconds, names of the scripts, whether it failed or None when the log does not say, more], one for each command. more: held, the seconds in which the agent did nothing but wait for it; said, what the agent called it; error; behind, when it ran in the background. How a command's time was shared among its scripts is not known, so nothing here says it;
open, the calls without an answer yet; left, the commands Codex left running, by number, with start, name and when it was last heard of; bg, commands left running in the background, with start, name and until when to believe it; idle, the times between turns while one of those ran; launched, when it started another agent from the command line."""

import datetime as dt
import re

from . import config, programs
from .state import COMMIT, MADE, place_now

OPEN = 7200  # seconds; longer than that nobody waits for a command in the background
SHORT = 5  # seconds; a shorter command counts as part of the thinking around it
LONG = 600  # characters; whoever gives a longer command was writing it
PYTHON = re.compile(
    r"""(?<![.\w-])(?:python3?|py)(?:\.exe)?["']?\s+(?:-[XW]\s+\S+\s+|-(?!m\b)\S+\s+)*(?:-m\s+([\w.]+)|["']?([^\s"'`;|<>&]+\.py)\b)"""
)
# Where a command can begin: at a line, after ";" or "&&", behind a helper such as npx, or as Codex writes it down.
BEGINS = r"""(?:^\s*|\$\(\s*|;\s*|&&\s*|\|\|\s*|\b(?:cmd|command)["']?\s*[:=]\s*["'`]|\b(?:npx|bunx|uvx|uv run|poetry run|bundle exec|time|sudo)\s+(?:-\S+\s+)*)"""
TASKS = (
    "build|test|check|ci|install|lint|typecheck|bench|run|publish|package|verify|deploy|clippy|vet|plan|apply"
)
TOOLS = [
    # Tools with a task: the name is both, such as "cargo test"
    (re.compile(p, re.I | re.M), name)
    for p, name in (
        (r"\b(npm|pnpm|yarn|bun)(?:\.cmd)? run ([\w:.-]+)", None),
        (rf"\b(npm|pnpm|yarn|bun)(?:\.cmd)? ({TASKS})\b(?! [\w:.-]+:)(?<! run)", None),
        (rf"{BEGINS}(cargo|go|dotnet|swift|flutter|deno|mix|terraform)\s+({TASKS})\b", None),
        (
            rf"{BEGINS}(?:\./|\.\\)?(mvn|gradle)w?(?:\.bat|\.cmd)?\s+(?:-\S+\s+)*(?:clean\s+)?([a-z][\w:]*)",
            None,
        ),
        (rf"{BEGINS}(docker|podman)\s+(build|compose\s+(?:up|build|run))\b", None),
        (
            rf"{BEGINS}((?-i:make|ninja|rake))\b(?:\s+-\S+)*(?:\s+((?-i:[a-z][\w-]*)))?(?=\s*(?:$|[;&|>\"'`]))",
            None,
        ),
        (
            rf"{BEGINS}(jest|vitest|mocha|cypress|playwright|tsc|eslint|ruff|mypy|ctest|cmake|rspec|phpunit|xcodebuild|msbuild)\b",
            None,
        ),
        (rf"{BEGINS}(?:node|tsx|ts-node|ruby|php|perl|bash|sh|pwsh)\s+(?:-\S+\s+)*([\w./\\-]+\.\w+)", "file"),
        (rf"{BEGINS}(?:\./|\.\\)([\w./\\-]+\.(?:sh|ps1|bat|cmd))\b", "file"),
        (r"\bpytest\b", "pytest"),
        (r"\bBuild\.bat\b|UnrealBuildTool", "Unreal build"),
        (r"\bRunUAT\b", "Unreal package"),
        (
            r"UnrealEditor(?:-Cmd)?\.exe[^;|\n]{0,300}?(?:\.uproject|-ArgumentList|-ExecCmds|-game\b|-run=)",
            "Unreal",
        ),
        (r"\bblender(?:\.exe)?[\"'`]*\s+(?:\S+\.blend\S*\s+)?(?:-b|--background|-P|--python)\b", "Blender"),
        (r"\bgit push\b", "git push"),
    )
]
INLINE = re.compile(
    r"(?<![.\w-])python3?(?:\.exe)?[\"']?\s+(?:-\S+\s+)*-c?\s"
)  # code given on the spot, which has no name
GIVEN = re.compile(
    r"<<-?\s*[\"']?(\w+)[\"']?([^\n]*)\n.*?\n\s*\1\b|@'\r?\n.*?\n'@|@\"\r?\n.*?\n\"@", re.S
)  # a text inside a command: what it mentions was not run
LOOP = "a wait loop"  # stands among the scripts of a command that waits for something
WAITS = re.compile(
    r"\b(?:while|until|for)\b.{0,600}?\b(?:Start-)?sleep\b|\bsleep [1-9]\d+\b|\bStart-Sleep (?:-S\w* )?[1-9]\d+\b"
    r"|\bWait-Process\b|\bgh run watch\b",
    re.S | re.I,
)
LAUNCH = re.compile(
    r"\bcodex(?:\.cmd|\.exe)?[\"']? (?:-\S+ )*exec\b|\bclaude(?:\.cmd|\.exe)?[\"']? (?:-\S+ )*(?:-p|--print)\b"
    r"|\bagy(?:\.exe)?[\"']? (?:-\S+ )*(?:-p|--print|--prompt)\b"
)
LEFT = re.compile(r"\bcell ID (\w[\w:.-]*\w|\w)|\bsession_id\W{1,6}(\d+)|\bsession ID (\d+)")
ASKED = re.compile(r"\bcell_id\W{1,6}(\w[\w:.-]*\w|\w)|\bsession_id\D{0,3}(\d+)")
PATCHED = re.compile(r"\*\*\* (?:Update|Add) File: ([^\n\\]+(?:\\(?!n)[^\n\\]+)*)")
POURED = re.compile(r"""(?:\bcat|\btee)\s*>+\s*["']?([^\s"'<>|;]+)["']?\s*<<""")


ERROR = re.compile(
    r"^[^\w\n]*((?:\w+\.)*\w*(?:Error|Exception)\b(?!s)[^\n]*|(?:error|fatal)(?:\[\w+\])?: [^\n]+)",
    re.M | re.I,
)


def error_of(answer):
    """The last error that a failed command told, or nothing. Codex puts its output into JSON, with line ends as two characters."""
    answer = re.sub(r'\\?"output\\?":\s*\\?"', "\n", answer[-20000:])
    found = ERROR.findall(answer.replace("\\r", "").replace("\\n", "\n"))
    told = re.sub(r"\s+", " ", re.sub(r"\\{2,}", r"\\", found[-1])).strip(' "}:') if found else ""
    return told[:120] or None


def seconds(stamp):
    return int(dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp())


def base(path):
    """A file's name, or nothing when the path was put together by code."""
    name = re.split(r"[\\/]+", path.strip())[-1][:60]
    return "" if re.search(r"""[${}"'`*+<>|]|:$""", name) else name


NEXT = re.compile(r"[;\n|&(){}`$]|\\n")  # between two commands
QUOTE = re.compile(r"\"[^\"\n]*\"|'[^'\n]*'")


def scripts(command):
    """The names of all that a command runs, in order. An empty one stands for code without a name beside them."""
    command = GIVEN.sub(lambda m: m[2] or "", command)
    found = [
        (m.start(), m.end(), n)
        for m in PYTHON.finditer(command)
        if re.fullmatch(r"\w[\w.-]*", n := m[1] or base(m[2]))
    ]
    # A script that starts another, such as "python lock.py 'the tests' python tests.py", only stands in front of it.
    after = [*[start for start, _, _ in found[1:]], None][: len(found)]
    found = [
        (start, n)
        for (start, end, n), then in zip(found, after, strict=True)
        if then is None or NEXT.search(QUOTE.sub("", command[end:then]))
    ]
    for pattern, name in TOOLS:
        for m in pattern.finditer(command):
            told = base(m[1]) if name == "file" else name or " ".join(filter(None, m.groups())).lower()
            found.append((m.start(), told))
    return list(dict.fromkeys(n for _, n in sorted(found))) + [""] * bool(INLINE.search(command))


def label(names):
    named = [n for n in names if n and n != LOOP]
    return (named[0] + (" + %d more" % (len(named) - 1) if len(named) > 1 else "")) if named else ""


def launches(command):
    return bool(LAUNCH.search(GIVEN.sub("", command))) or any(
        script in config.PLACES["launchers"] for script in scripts(command)
    )


def codex_call(name, given):
    """What a call does: its kind, and the names of the files or scripts."""
    kind, names = codex_kind(name, given)
    return waited(names, given, programs.shell(given)) if kind == "run" else (kind, names)


def codex_kind(name, given):
    if name in ("wait_agent", "sleep"):
        return "wait", []
    if name == "request_user_input":
        return "you", []
    if name == "apply_patch" or "apply_patch" in given and "*** Begin Patch" in given:
        m = PATCHED.search(given)
        return "write", [base(m[1])] if m else []
    return "run", scripts(given)


def claude_call(name, given):
    kind, names = claude_kind(name, given)
    command = str(given.get("command") or "")
    return waited(names, command, command) if kind == "run" else (kind, names)


def waited(names, command, shell):
    """A command that starts an agent, or does nothing but sleep until something is ready, is a wait."""
    if launches(command):
        return "wait", []
    other, sure = (None, False) if label(names) else programs.named(GIVEN.sub(" ", shell))
    if sure:
        names = [other, *names]
    if not WAITS.search(GIVEN.sub("", command)):
        return "run", [other, *names] if other and not sure else names
    return ("run", [*names, LOOP]) if names else ("wait", [])


def claude_kind(name, given):
    if name == "AskUserQuestion":
        return "you", []
    if name in ("Edit", "Write", "NotebookEdit"):
        return "write", [base(str(given.get("file_path") or given.get("notebook_path") or ""))]
    if name in ("Agent", "Task"):
        return "wait", []
    command = str(given.get("command") or "")
    names = scripts(command)
    if not label(names) and (m := POURED.search(command[:3000])):
        return "write", [base(m[1])]
    return "run", names


def put(state, start, end, kind, name=""):
    place = place_now(state)
    acts = state.setdefault("acts", [])
    start = max(start, state.get("upto", 0))
    if end <= start:
        return
    if (
        acts
        and acts[-1][1] == start
        and acts[-1][2] == kind
        and acts[-1][4] == place
        and (acts[-1][3] == name or not name)
    ):
        acts[-1][1] = end
    else:
        acts.append([start, end, kind, name, place])
    state["upto"] = end


def begin(state, at):
    if state.get("turn"):
        return
    state.pop("note", None)
    if state.get("bg") and at > state.get("upto", at):
        state.setdefault("idle", []).append([state["upto"], at])
    state["turn"] = state["upto"] = state["mark"] = max(at, state.get("upto", 0))
    state["open"] = {}


def end(state, at):
    """The turn is over. What was still going on, such as a command that somebody stopped, ends here too."""
    if state.get("turn"):
        for key in sorted(state["open"], key=lambda k: state["open"][k][0]):
            returned(state, at, key)
        put(state, state["upto"], at, "think")
    state["turn"] = None
    state["open"] = {}


def item(state, at):
    """Something was thought or said: what comes next starts here."""
    if state.get("turn"):
        state["mark"] = at


def called(state, at, key, kind, names, size, launched=False, again=None):
    """again: the start and name of an earlier command that this one only asks about."""
    name = label(names)
    if not state.get("turn"):
        begin(state, at)
    if kind == "write" or size > LONG:
        put(state, state["upto"], state["mark"], "think")
        put(state, state["mark"], at, "write", name if kind == "write" else "")
    again = again if kind == "run" and not name else None
    note = state.get("note") if state.pop("fresh", False) else None
    first, called_so = (again[0], again[1]) if again else (None, name)
    state["open"][key] = [at, kind, called_so, first, [] if again else names, note]
    state["mark"] = at
    if launched:
        state.setdefault("launched", []).append(at)


def ran(state, start, name):
    return next((r for r in reversed(state.get("runs", ())) if r[0] == start and label(r[2]) == name), None)


def returned(state, at, key, failed=None, error=None):
    """The answer to a call came. Returns when the call began, and its name."""
    if key not in state.get("open", {}):
        return None
    start, kind, name, first, names, said = state["open"].pop(key)
    held = max(0, at - max(start, state.get("upto", 0)))  # of two at once, only one held it up
    state["mark"] = at
    if kind == "run" and name:
        if first and (old := ran(state, first, name)):
            old[1] = max(old[1], min(at - first, 7200))
            old[3] = old[3] if failed is None else failed
            old[4]["held"] += held
            if error:
                old[4]["error"] = error
        else:
            more = {"held": held} | {k: v for k, v in (("said", said), ("error", error)) if v}
            state.setdefault("runs", []).append([start, at - start, [n for n in names if n], failed, more])
    if at - start >= SHORT or kind == "write":
        put(state, state["upto"], start, "think")
        put(state, start, at, kind, name)
    return start, name


def committed(state, at, answer):
    """Git answers "[main 1a2b3c4] Fix the lamp" to whoever made a commit. What this agent did since its last one, for
    no ticket's folder, was for this one. Whether that commit names a ticket is seen later, see sessions.py."""
    if not (made := MADE.findall(answer)):
        return
    if state.get("turn") and not state.get("open"):
        put(
            state, state["upto"], at, "think"
        )  # a quick commit is no act of its own, so nothing ended here yet
    name, since = COMMIT + made[-1][:7], state.get("cut", 0)
    for act in reversed(state.get("acts", ())):
        if act[0] < since:
            break
        act[4] = act[4] or name
    for day, some in state.pop("loose", {}).items():
        part = state.setdefault("parts", {}).setdefault(day, {}).setdefault(name, [0, 0, 0])
        part[:] = [a + b for a, b in zip(part, some, strict=True)]
    for places in state.get("bills", {}).values():
        if "" in places:
            mine = places.setdefault(name, {})
            for kind, some in places.pop("").items():
                mine[kind] = [a + b for a, b in zip(mine.get(kind, [0] * 5), some, strict=True)]
    state["cut"] = at


def left_running(state, at, start, name, answer):
    """Codex does not wait for a long command: it gets a number, and asks for it again later."""
    if not name:
        return
    left = state.setdefault("left", {})
    for number in {next(filter(None, m)) for m in LEFT.findall(answer[:4000])}:
        left.pop(number, None)
        left[number] = [start, name, at]
    while len(left) > 40:
        del left[next(iter(left))]


def asks_for(state, at, given):
    """The command it asks about. After a long silence the same number is more likely to be something else."""
    left = state.get("left", {})
    known = [left[n] for m in ASKED.findall(given[:4000]) if (n := next(filter(None, m))) in left]
    if not known:  # a helper of the agent's own, such as poll(71362, 2)
        known = [left[n] for n in re.findall(r"(?<![\w.])\d{4,6}(?![\w.])", given[:4000]) if n in left]
    return next((k[:2] for k in known if at - k[2] <= 900), None)


def ran_behind(state, at, start, name, failed=None):
    """A command in the background ended. While nobody was at work in front of it, it is what the agent did, and what held it up."""
    if name and at - start > OPEN:
        return  # a program that was left open, such as an editor or a server, is not what the agent did
    if name and (run := ran(state, start, name)):
        run[1], run[3], run[4]["behind"] = at - start, failed, True
        if not state.get("turn"):
            run[4]["held"] += max(0, at - max(start, state.get("upto", start)))
        if (
            failed is not None
        ):  # it came to its end, so the agent may have waited for it between other turns too
            idle = state.get("idle", [])
            run[4]["held"] += sum(b - a for a, b in idle if a >= start)
            state["idle"] = [i for i in idle if i[0] < start]
    if not state.get("turn"):
        put(state, state.get("upto", start), at, "run" if name else "wait", name)


def current(state, now, patience=1200):
    """What it is doing at this moment: the acts still going on, or nothing. An agent that wrote nothing for a long time has stopped or crashed."""
    if not state.get("turn"):
        asked = state.get("asked", 0)
        return (
            [[asked, now, "think", ""]]
            if asked > state.get("upto", 0) and now - asked < 180
            else [[state.get("upto", now), now, "run", behind[0][1]]]
            if (behind := [b for b in state.get("bg", {}).values() if now < b[2]])
            else []
        )
    upto, waiting = state["upto"], state.get("open") or {}
    if now - state.get("seen", upto) > (6 * patience if waiting else patience):
        return []
    if not waiting:
        return [[upto, max(now, upto + 1), "think", ""]]
    start, kind, name = max(w[:3] for w in waiting.values())
    if now - start > state.get("patience", now):
        kind, name = "you", ""  # it asks whether it may
    start = max(start, upto)
    return ([[upto, start, "think", ""]] if start > upto else []) + [[start, max(now, start + 1), kind, name]]
