"""What an agent was doing, second by second: thinking, writing, running something, or waiting. Read from the times in the session logs.
Kept are times, kinds and the names of files and scripts, never what was said.

A session's state holds: acts [start, end, kind, name, folder it worked in] without gaps inside a turn; runs [start, seconds, name], one for each script. Of several in one command only the time of all is known: they have none, and TOGETHER has it;
open, the calls without an answer yet; left, the commands Codex left running, by number, with start, name and when it was last heard of; bg, commands left running in the background, with start, name and until when to believe it; launched, when it started another agent from the command line."""
import datetime as dt, re

SHORT = 5                                                                         # seconds; a shorter command counts as part of the thinking around it
LONG = 600                                                                        # characters; whoever gives a longer command was writing it
PYTHON = re.compile(r"""(?<![.\w-])(?:python3?|py)(?:\.exe)?["']?\s+(?:-(?!m\b)\S+\s+)*(?:-m\s+([\w.]+)|["']?([^\s"'`;|<>&]+\.py)\b)""")
OTHERS = [(re.compile(p, re.I), name) for p, name in ((r"\bnpm(?:\.cmd)? (?:run )?(build|test|check|ci|install)\b", None), (r"\bpytest\b", "pytest"), (r"\bBuild\.bat\b|UnrealBuildTool", "Unreal build"),
          (r"\bRunUAT\b", "Unreal package"), (r"UnrealEditor(?:-Cmd)?\.exe[^;|\n]{0,300}?(?:\.uproject|-ArgumentList|-ExecCmds|-game\b|-run=)", "Unreal"),
          (r"\bblender(?:\.exe)?[\"'`]*\s+(?:\S+\.blend\S*\s+)?(?:-b|--background|-P|--python)\b", "Blender"), (r"\bgit push\b", "git push"))]
INLINE = re.compile(r"(?<![.\w-])python3?(?:\.exe)?[\"']?\s+(?:-\S+\s+)*-c?\s")                        # code given on the spot, which has no name
GIVEN = re.compile(r"<<-?\s*[\"']?(\w+)[\"']?([^\n]*)\n.*?\n\s*\1\b|@'\r?\n.*?\n'@|@\"\r?\n.*?\n\"@", re.S)                       # a text inside a command: what it mentions was not run
LAUNCH = re.compile(r"\bcodex(?:\.cmd|\.exe)?[\"']? (?:-\S+ )*exec\b"); TOGETHER = "Several in one command"
LEFT = re.compile(r"\bcell ID (\w+)|\bsession_id\W{1,6}(\d+)|\bsession ID (\d+)"); ASKED = re.compile(r"\bcell_id\W{1,6}(\w+)|\bsession_id\D{0,3}(\d+)")
PATCHED = re.compile(r"\*\*\* (?:Update|Add) File: ([^\n\\]+(?:\\(?!n)[^\n\\]+)*)"); POURED = re.compile(r"""(?:\bcat|\btee)\s*>+\s*["']?([^\s"'<>|;]+)["']?\s*<<""")


def seconds(stamp): return int(dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp())
def base(path):
    """A file's name, or nothing when the path was put together by code."""
    name = re.split(r"[\\/]+", path.strip())[-1][:60]; return "" if re.search(r"""[${}"'`*+<>|]|:$""", name) else name


def scripts(command):
    """The names of all that a command runs, in order. An empty one stands for code without a name beside them."""
    command = GIVEN.sub(lambda m: m[2] or "", command); found = [(m.start(), n) for m in PYTHON.finditer(command) if re.fullmatch(r"\w[\w.-]*", n := m[1] or base(m[2]))]
    for pattern, name in OTHERS: found += [(m.start(), name or "npm " + m[1].lower()) for m in pattern.finditer(command)]
    return list(dict.fromkeys(n for _, n in sorted(found))) + [""] * bool(INLINE.search(command))


def label(names):
    named = [n for n in names if n]; return (named[0] + (" + %d more" % (len(named) - 1) if len(named) > 1 else "")) if named else ""


def launches(command): return bool(LAUNCH.search(GIVEN.sub("", command))) or "dispatch.py" in scripts(command)


def codex_call(name, given):
    """What a call does: its kind, and the names of the files or scripts."""
    if name == "wait_agent": return "wait", []
    if name == "request_user_input": return "you", []
    if name == "apply_patch" or "apply_patch" in given and "*** Begin Patch" in given: m = PATCHED.search(given); return "write", [base(m[1])] if m else []
    return "run", scripts(given)


def claude_call(name, given):
    if name == "AskUserQuestion": return "you", []
    if name in ("Edit", "Write", "NotebookEdit"): return "write", [base(str(given.get("file_path") or given.get("notebook_path") or ""))]
    if name in ("Agent", "Task"): return "wait", []
    command = str(given.get("command") or ""); names = scripts(command)
    if not label(names) and (m := POURED.search(command[:3000])): return "write", [base(m[1])]
    return "run", names


def put(state, start, end, kind, name=""):
    place = (state.get("on") or [""])[0]; acts = state.setdefault("acts", []); start = max(start, state.get("upto", 0))
    if end <= start: return
    if acts and acts[-1][1] == start and acts[-1][2] == kind and acts[-1][4] == place and (acts[-1][3] == name or not name): acts[-1][1] = end
    else: acts.append([start, end, kind, name, place])
    state["upto"] = end


def begin(state, at):
    if state.get("turn"): return
    state["turn"] = state["upto"] = state["mark"] = max(at, state.get("upto", 0)); state["open"] = {}


def end(state, at):
    """The turn is over. What was still going on, such as a command that somebody stopped, ends here too."""
    if state.get("turn"):
        for key in sorted(state["open"], key=lambda k: state["open"][k][0]): returned(state, at, key)
        put(state, state["upto"], at, "think")
    state["turn"] = None; state["open"] = {}


def item(state, at):
    """Something was thought or said: what comes next starts here."""
    if state.get("turn"): state["mark"] = at


def called(state, at, key, kind, names, size, launched=False, again=None):
    """again: the start and name of an earlier command that this one only asks about."""
    name = label(names)
    if not state.get("turn"): begin(state, at)
    if kind == "write" or size > LONG:
        put(state, state["upto"], state["mark"], "think"); put(state, state["mark"], at, "write", name if kind == "write" else "")
    again = again if kind == "run" and not name else None
    state["open"][key] = [at, kind, again[1] if again else name, again and again[0], [] if again else names]; state["mark"] = at
    if launched: state.setdefault("launched", []).append(at)


def timed(state, start, name): return next((r for r in reversed(state.get("runs", ())) if r[0] == start and r[1] is not None and r[2] in (name, TOGETHER)), None)


def returned(state, at, key):
    """The answer to a call came. Returns when the call began, and its name."""
    if key not in state.get("open", {}): return None
    start, kind, name, first, names = state["open"].pop(key); state["mark"] = at
    if kind == "run" and name:
        runs = state.setdefault("runs", [])
        if first and (old := timed(state, first, name)): old[1] = max(old[1], min(at - first, 7200))
        elif len(names) < 2: runs.append([start, at - start, name])
        else: runs += [[start, None, n] for n in names] + [[start, at - start, TOGETHER]]
    if at - start >= SHORT or kind == "write": put(state, state["upto"], start, "think"); put(state, start, at, kind, name)
    return start, name


def left_running(state, at, start, name, answer):
    """Codex does not wait for a long command: it gets a number, and asks for it again later."""
    if not name: return
    left = state.setdefault("left", {})
    for number in {next(filter(None, m)) for m in LEFT.findall(answer[:4000])}: left.pop(number, None); left[number] = [start, name, at]
    while len(left) > 40: del left[next(iter(left))]


def asks_for(state, at, given):
    """The command it asks about. After a long silence the same number is more likely to be something else."""
    known = [state["left"][n] for m in ASKED.findall(given[:4000]) if (n := next(filter(None, m))) in state.get("left", {})]
    return next((k[:2] for k in known if at - k[2] <= 900), None)


def split(whole, names, alone):
    """An estimate of how a command's time went to its scripts: by how long each usually takes alone, and never more than it ever took
    alone. alone: the seconds of each script's own runs. What is left over goes to those that are not known, or to code without a name."""
    middle = lambda found: sorted(found)[len(found) // 2]; usual = middle([n for found in alone.values() for n in found] or [1]); known = {n: alone[n] for n in names if len(alone.get(n, ())) > 2}
    weight = {n: max(1, middle(known[n]) if n in known else usual) for n in names}; out = {}; left = whole
    while weight:
        share = left / sum(weight.values()); full = [n for n in weight if n in known and weight[n] * share > max(known[n])]
        if not full: out |= {n: round(w * share) for n, w in weight.items()}; left = 0; break
        for n in full: out[n] = max(known[n]); left -= out[n]; del weight[n]
    if left > 0: out[""] = out.get("", 0) + round(left)
    return out


def ran_behind(state, at, start, name):
    """A command in the background ended. It counts in full, and while nobody was at work in front of it, it is what the agent did."""
    if name and (run := timed(state, start, name)): run[1] = at - start
    if not state.get("turn"): put(state, state.get("upto", start), at, "run", name)


def current(state, now, patience=1200):
    """What it is doing at this moment: the acts still going on, or nothing. An agent that wrote nothing for a long time has stopped or crashed."""
    if not state.get("turn"):
        asked = state.get("asked", 0)
        return [[asked, now, "think", ""]] if asked > state.get("upto", 0) and now - asked < 180 else [[state.get("upto", now), now, "run", behind[0][1]]] if (behind := [b for b in state.get("bg", {}).values() if now < b[2]]) else []
    upto, waiting = state["upto"], state.get("open") or {}
    if now - state.get("seen", upto) > (6 * patience if waiting else patience): return []
    if not waiting: return [[upto, max(now, upto + 1), "think", ""]]
    start, kind, name = max(w[:3] for w in waiting.values()); start = max(start, upto)
    return ([[upto, start, "think", ""]] if start > upto else []) + [[start, max(now, start + 1), kind, name]]
