"""Notices an agent that seems stuck. Each sign is something the log says, not a guess about what it thinks."""

IN_A_ROW = 3  # failures of the same command, without a success in between
LATELY = 3600  # seconds; older failures are history
LONG = 600  # seconds; nothing shorter is worth a mark
TIMES = 3  # so many times longer than usual,
BEYOND = 1.5  # and than the longest run so far: some scripts vary a lot


def of(state, doing, usual, now):
    """What is wrong with an agent at work, or None. doing: its present act. usual: seconds for each script, and its longest run."""
    start, _, kind, name = doing[:4]
    if failing := in_circles(state.get("runs", ()), now):
        return failing
    took = now - start
    in_front = state.get(
        "turn"
    )  # what it left in the background, such as a server, may take as long as it likes
    if kind == "run" and in_front and name in usual:
        middle, longest = usual[name]
        if took >= max(LONG, TIMES * middle, BEYOND * longest):
            return {"kind": "slow", "name": name, "times": round(took / max(1, middle))}
    if kind == "think" and now - state.get("seen", now) >= LONG:
        return {"kind": "quiet", "name": "", "times": (now - state["seen"]) // 60}
    return None


def in_circles(runs, now):
    """The same script failed again and again. Only commands with one script count: of others the log does not tell
    which one failed."""
    streaks = {}
    for start, took, names, failed in runs:
        if len(names) == 1 and failed is not None and now - start - took < LATELY:
            streaks[names[0]] = streaks.get(names[0], 0) + 1 if failed else 0
    name, times = max(streaks.items(), key=lambda s: s[1], default=("", 0))
    return {"kind": "failing", "name": name, "times": times} if times >= IN_A_ROW else None
