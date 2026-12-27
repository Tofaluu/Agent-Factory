"""Notices an agent that seems stuck. Each sign is something the log says, not a guess about what it thinks."""

from .programs import ANY

IN_A_ROW = 3  # failures of the same command, without a success in between
LATELY = 3600  # seconds; older failures are history,
RECENT = 1200  # and after so long without another try it does something else
LONG = 600  # seconds; nothing shorter is worth a mark
TIMES = 3  # so many times longer than usual,
BEYOND = 1.5  # and than the longest run so far: some scripts vary a lot


def of(state, doing, usual, now):
    """What is wrong with an agent at work, or None. doing: its present act. usual: seconds for each script, and its longest run."""
    start, _, kind, name = doing[:4]
    if failing := in_circles(state.get("runs", ()), now, name):
        return failing
    start = first_asked(state, name) or start
    took = now - start
    in_front = state.get(
        "turn"
    )  # what it left in the background, such as a server, may take as long as it likes
    if kind == "run" and in_front and name in usual and not name.endswith(ANY):
        middle, longest = usual[name]
        if took >= max(LONG, TIMES * middle, BEYOND * longest):
            return {"kind": "slow", "name": name, "times": round(took / max(1, middle))}
    if kind == "think" and now - state.get("seen", now) >= LONG:
        return {"kind": "quiet", "name": "", "times": (now - state["seen"]) // 60}
    return None


def first_asked(state, name):
    """Codex asks again and again how a long command is doing. This is when that command really began."""
    return next((call[3] for call in state.get("open", {}).values() if call[2] == name and call[3]), None)


def in_circles(runs, now, trying=""):
    """The same script failed again and again. Only commands with one script count: of others the log does not tell
    which one failed."""
    streaks = {}
    for start, took, names, failed, *_ in runs:
        if (
            len(names) == 1
            and not names[0].endswith(ANY)
            and failed is not None
            and now - start - took < LATELY
        ):
            streaks[names[0]] = (streaks.get(names[0], (0, 0))[0] + 1 if failed else 0, start + took)
    still = {name: n for name, (n, last) in streaks.items() if name == trying or now - last < RECENT}
    name, times = max(still.items(), key=lambda s: s[1], default=("", 0))
    return {"kind": "failing", "name": name, "times": times} if times >= IN_A_ROW else None
