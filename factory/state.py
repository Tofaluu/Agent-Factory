"""What is kept of one session's log, and the small steps that all kinds of log share.

Only numbers, times, folders, names, the few words of a title or plan step, and the one sentence in which the agent last
said what it is doing are kept."""

import datetime as dt
import re
from typing import TypedDict

from . import config

TITLE = 90  # characters kept of a title or a step
NOTE = 140  # and of what it says it is doing


class Session(TypedDict, total=False):
    """Kept as JSON between two reads, so times are ISO strings or seconds since 1970, and tuples are lists."""

    reader: str  # which version of this code read it, for which project
    tool: str  # codex, claude or agy
    unread: int  # lines that could not be understood
    packed: int  # size of the compressed file that was read to its end

    # Who it is
    id: str
    cwd: str
    root: str  # the repository, when that is not cwd itself
    at: str  # when it began
    agent: str  # the name another agent gave it
    title: str  # what a helper of Claude was started for
    goal: str  # the title of a conversation
    model: str
    child: bool  # another agent started it
    parent: str
    by_hand: bool  # Codex and Antigravity: started from a command line
    script: bool  # Claude: started from a command line or a program
    line: int  # Codex: lines read, to know where a helper's own part begins
    own: int

    # Tokens: new input, reused input, output
    days: dict[str, list[int]]
    parts: dict[str, dict[str, list[int]]]  # by day, then by the ticket or folder it was working in
    bills: dict[str, dict[str, dict[str, list[int]]]]  # by day, place and price, see prices.py
    total: list[int]  # Codex: the running total so far
    kept: int  # Codex: of that, input written to its cache
    message: str  # Claude: the answer that the last tokens belong to, its day and its total so far
    message_day: str
    message_use: list[int]
    message_bill: list
    spent: list[list[int]]  # minute, new tokens
    limits: list[list]  # window in minutes, reset, percent, first and last seen

    # Which ticket it works on
    folders: dict[str, int]
    files: dict[str, int]
    on: list  # the ticket or folder it last used, commands since
    cut: int  # when it last made a commit
    loose: dict[str, list[int]]  # tokens by day since then, for no ticket or folder

    # What it does; see activity.py
    seen: int  # the last entry
    before: int  # the entry before
    last: str  # the last time it used tokens
    done: bool
    turn: int  # when the present turn began
    upto: int  # acts are known up to here
    mark: int  # the last thing that was thought or said
    asked: int  # when a person last wrote
    heard: int
    acts: list[list]
    runs: list[list]
    open: dict[str, list]
    left: dict[str, list]
    bg: dict[str, list]
    launched: list[int]
    report: str
    patience: int  # Antigravity: after so many seconds a command waits for a person to allow it
    calls: list[list]  # Antigravity: the calls without an answer yet, in their order
    plan: list[list[str]]  # its own list of steps: text, status
    note: str  # what it last said it is doing in this turn
    task: str  # what a helper of Claude was asked to do

    # Only when pull requests are read
    head: str  # the branch of its folder
    branch: str  # the branch it works on


FOLDER = (
    re.compile(re.escape(config.TREES.name).encode() + rb"[\\/]+([A-Za-z0-9](?:[\w-]*\w)?)")
    if config.TREES
    else re.compile(rb"(?!)")
)
FILE = re.compile(
    rb"[\\/]+".join(re.escape(part.encode()) for part in config.PLACES["tickets"].split("/"))
    + rb"[\\/]+([A-Z]+-\d+)-"
)


def local_day(stamp):
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().date().isoformat()


def billed(state, day, kind, five):
    """The same tokens by what they cost: new input, input kept for minutes, for hours, read again, and output."""
    places = state.setdefault("bills", {}).setdefault(day, {})
    sums = places.setdefault(place_now(state), {}).setdefault(kind, [0] * 5)
    for i, n in enumerate(five):
        sums[i] += n


def add(state, day, new, reused, output):
    places = [state["days"].setdefault(day, [0, 0, 0])]
    if new and state.get("seen"):  # for each minute, to replay it
        minute, spent = state["seen"] // 60 * 60, state.setdefault("spent", [])
        if spent and spent[-1][0] == minute:
            spent[-1][1] += new
        else:
            spent.append([minute, new])
    if not (place := place_now(state)):
        places.append(state.setdefault("loose", {}).setdefault(day, [0, 0, 0]))
    else:
        places.append(state.setdefault("parts", {}).setdefault(day, {}).setdefault(place, [0, 0, 0]))
    for d in places:
        d[0] += new
        d[1] += reused
        d[2] += output


BRANCH = "branch "  # what a place begins with that is a branch, not a folder
NEW_BRANCH = re.compile(
    r"\bgit (?:-C \S+ )?(?:checkout -[bB]|switch(?: -[cC])?|worktree add\b[^&|;\n]*? -[bB]) ([\w./-]+)"
)
PULL = re.compile(r"\bgh pr (?:checkout|diff|review) #?(\d+)\b")


def place_now(state):
    """The ticket's folder it works in, or else its branch, when pull requests are read."""
    if on := state.get("on"):
        return on[0]
    return BRANCH + state["branch"] if state.get("branch") else ""


COMMIT = "commit "  # and one that is what was done for a commit
MADE = re.compile(r"(?m)^\[(?:[\w/.#-]+|detached HEAD)(?: \(root-commit\))? ([0-9a-f]{7,40})\] ")


def on_branch(state, head):
    """The branch of its folder, as the log tells it. Only a change counts: work in another folder has its own."""
    if config.PLACES["github"] and head and head != state.get("head"):
        state["head"] = state["branch"] = head


def branched(state, command):
    """A command that begins a branch, or that opens one pull request to review it."""
    if not config.PLACES["github"]:
        return
    if made := NEW_BRANCH.findall(command):
        state["branch"] = made[-1]
    if len(numbers := set(PULL.findall(command))) == 1:
        state["on"] = ["PR-" + numbers.pop(), 0]


def touch(state, line):
    """A command was given: which ticket's folder does it use? Only the ticket's number is kept. What follows
    counts for that ticket, until another one is used or ten commands went by without it."""
    kind = "folders"
    ids = {ticket_or_folder(name.decode()) for name in FOLDER.findall(line)}
    if not ids:
        kind, ids = "files", {name.decode() for name in FILE.findall(line)}
    for name in ids:
        counts = state.setdefault(kind, {})
        counts[name] = counts.get(name, 0) + 1
    on = state.get("on")
    if ids:
        state["on"] = [ids.pop(), 0] if len(ids) == 1 else None
    elif on:
        state["on"] = [on[0], on[1] + 1] if on[1] < 9 else None


def ticket_or_folder(name):
    """C-135-red is C-135's too."""
    ticket = re.match(r"[A-Z]+-\d+(?=-|$)", name)
    return ticket[0] if ticket else name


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


AIM = re.compile(r"(?:I['’]ll|I will|I['’]m|I am)(?: now)? (?=\w)")


def noted(state, text):
    """Keeps the sentence in which the agent says what it is doing: "Both tests pass. I'll check the lamps." is
    "Check the lamps". A sentence without such a beginning counts only until there is a better one."""
    text = re.sub(r"\s+", " ", re.sub(r"\[([^\]]*)\]\([^)]*\)|[*`#]", r"\1", text)).strip()
    text = re.sub(r"^\[[^\]]*\]\s*", "", text)  # a mark such as [WAVE] is for other programs
    sentences = re.split(r"(?<=[.!?:;])\s", text)
    aim = next((s for s in sentences if AIM.match(s)), None)
    said = AIM.sub("", aim or sentences[0], count=1).rstrip(".:;")
    if len(said) > NOTE:
        said = said[:NOTE].rsplit(" ", 1)[0] + "…"
    if len(re.findall(r"\w+", said)) < 2:
        return
    if aim or "note" not in state:
        state["note"] = said[0].upper() + said[1:]
        state["fresh"] = True  # said just now, so the next command is what it was about


ROLE = re.compile(r"You are (?:now )?(?:an? |the )?", re.I)
PLACE = re.compile(
    r"(?: (?:in|of|at|from|on)(?: [\w-]+){0,4})? [\"'`]?(?:[A-Za-z]:[\\/]|~?/\w+/|https?://)\S*"
)
NO_TASK = re.compile(
    r"You\b|It\b|This\b|The\b|There\b|Read\b|\w+:|<", re.I
)  # tells about the work, not what it is


def tasked(state, text):
    """What a helper was started for, from the beginning of its instructions: the first sentence that asks for something.
    "You are an independent reviewer. Find real mistakes." is "Find real mistakes"."""
    text = PLACE.sub("", re.sub(r"[*`#]", "", text[:2000]))
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    role = next((ROLE.sub("", s, count=1) for s in sentences[:1] if ROLE.match(s)), "")
    asked = next((s for s in sentences if not NO_TASK.match(s) and len(s.split()) > 2), "")
    said = role if len(role.split()) > 5 or not asked else asked
    if said:
        found = {}
        noted(found, said)
        if "note" in found:
            state["task"] = re.sub(
                r" \([^)]*$", "", found["note"]
            )  # a bracket that lost its end with the path


def step(state):
    """Where it is in its own plan: the present step, how many are done, how many there are."""
    plan = [s for s in state.get("plan", ()) if s[1] != "deleted"]
    done = sum(status == "completed" for _, status in plan)
    now = next((text for text, status in plan if status == "in_progress"), None)
    return [now, done, len(plan)] if now else None
