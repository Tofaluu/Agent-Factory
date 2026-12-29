"""Two periods side by side, and one ticket beside the finished ones. It calls a difference better or worse only when chance would rarely make one as large."""

import random
from statistics import mean, median

FEWEST = 8  # with fewer tickets on one side it does not judge
SHUFFLES = 1000


def by_chance(a, b, sum_up):
    """How often shuffling the tickets between the two periods gives a difference at least this large."""
    seen, both, rng = abs(sum_up(a) - sum_up(b)), a + b, random.Random(1)
    hits = 0
    for _ in range(SHUFFLES):
        rng.shuffle(both)
        hits += abs(sum_up(both[: len(a)]) - sum_up(both[len(a) :])) >= seen - 1e-9
    return hits / SHUFFLES


def verdict(a, b, sum_up, good):
    if min(len(a), len(b)) < FEWEST:
        return "too few"
    if by_chance(a, b, sum_up) >= 0.05:
        return "unclear"
    return "better" if (sum_up(b) > sum_up(a)) == (good == "more") else "worse"


def measures(tickets, before, after):
    """before and after are (first day, last day)."""

    def inside(day, span):
        return day is not None and span[0] <= day <= span[1]

    def merged(t):
        return t["merged_at"].astimezone().date() if t["merged_at"] else None

    def hours(t):
        return (
            (t["merged_at"] - t["first_commit"]).total_seconds() / 3600
            if t["merged_at"] and t["merged_at"] > t["first_commit"]
            else None
        )

    tickets = [t for t in tickets if not t["only_commits"]]  # nobody recorded a review or a merge of those
    out = []
    for key, day, value, sum_up, good in (
        ("at_once", lambda t: t["first_review"], lambda t: 1 if t["at_once"] else 0, mean, "more"),
        # a share, because in an average one ticket with twenty reviews outweighs all the others
        ("reviews", merged, lambda t: int(t["reviews"] <= 2) if t["reviews"] else None, mean, "more"),
        ("hours", merged, hours, median, "less"),
        ("tokens", merged, lambda t: t["new_input"], median, "less"),
    ):
        a, b = (
            [v for t in tickets if inside(day(t), span) and (v := value(t)) is not None]
            for span in (before, after)
        )
        out.append(
            {
                "key": key,
                "before": float(sum_up(a)) if a else None,
                "after": float(sum_up(b)) if b else None,
                "n_before": len(a),
                "n_after": len(b),
                "verdict": verdict(a, b, sum_up, good),
            }
        )
    finished = [sum(inside(merged(t), span) for t in tickets) for span in (before, after)]
    return out, finished


UNUSUAL = 8  # more or less than this many of ten finished tickets is worth saying
PARTS = {
    "review": "in reviews",
    "build": "in building",
    "coordinate": "in the main conversation",
    "unknown": "in other work",
}


def tenths(mine, others):
    """More, and less, than how many of ten others. Rounded down, so 10 is all of them. Nothing when there is too little to compare."""
    if not mine or len(others) < FEWEST:
        return None
    return 10 * sum(o < mine for o in others) // len(others), 10 * sum(o > mine for o in others) // len(
        others
    )


def cost(tickets, tid, tokens):
    """One sentence on what a ticket took beside the finished ones, or None. tokens: its own, by kind of work."""
    mine = next(t for t in tickets if t["id"] == tid)
    finished = [
        t for t in tickets if t["done"] and t["id"] != tid and t["only_commits"] == mine["only_commits"]
    ]

    def rank(key):
        return tenths(mine[key], [t[key] for t in finished if t[key]])

    if not (place := rank("new_input")):
        return None
    more, less = place
    group = "finished tickets"
    other = "other " if mine["done"] else ""

    def of(n):
        return f"all {other}{group}" if n == 10 else "%d of 10 %s" % (n, group)

    if more >= UNUSUAL:
        work = {}
        for u in tokens:
            work[u["work"]] = work.get(u["work"], 0) + u["new_input"]
        part = max(work, key=work.get)
        say = "more new tokens than {}, {} {}".format(
            of(more),
            "mostly" if 2 * work[part] > mine["new_input"] else "the largest part",
            PARTS[part],
        )
    elif less >= UNUSUAL:
        say = "fewer new tokens than " + of(less)
    else:
        say = "a usual amount of new tokens"
    also = [
        name
        for key, name in (("reviews", "reviews"), ("seconds", "time"))
        if (r := rank(key)) and r[0] >= UNUSUAL
    ]
    return (
        ("Used " if mine["done"] else "So far, used ")
        + say
        + (", with more {} than usual".format(" and ".join(also)) if also else "")
        + "."
    )
