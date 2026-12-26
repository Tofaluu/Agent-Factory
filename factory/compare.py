"""Two periods side by side. It calls a difference better or worse only when chance would rarely make one as large."""
import random
from statistics import mean, median

FEWEST = 8                                                                # with fewer tickets on one side it does not judge
SHUFFLES = 1000


def by_chance(a, b, sum_up):
    """How often shuffling the tickets between the two periods gives a difference at least this large."""
    seen, both, rng = abs(sum_up(a) - sum_up(b)), a + b, random.Random(1); hits = 0
    for _ in range(SHUFFLES):
        rng.shuffle(both); hits += abs(sum_up(both[:len(a)]) - sum_up(both[len(a):])) >= seen - 1e-9
    return hits / SHUFFLES


def verdict(a, b, sum_up, good):
    if min(len(a), len(b)) < FEWEST: return "too few"
    if by_chance(a, b, sum_up) >= 0.05: return "unclear"
    return "better" if (sum_up(b) > sum_up(a)) == (good == "more") else "worse"


def measures(tickets, before, after):
    """before and after are (first day, last day)."""
    inside = lambda day, span: day is not None and span[0] <= day <= span[1]
    merged = lambda t: t["merged_at"].astimezone().date() if t["merged_at"] else None
    hours = lambda t: (t["merged_at"] - t["first_commit"]).total_seconds() / 3600 if t["merged_at"] and t["merged_at"] > t["first_commit"] else None
    out = []
    for key, day, value, sum_up, good in (
            ("at_once", lambda t: t["first_review"], lambda t: 1 if t["at_once"] else 0, mean, "more"),
            ("reviews", merged, lambda t: t["reviews"] or None, mean, "less"),
            ("hours", merged, hours, median, "less"),
            ("tokens", merged, lambda t: t["new_input"], median, "less")):
        a, b = ([v for t in tickets if inside(day(t), span) and (v := value(t)) is not None] for span in (before, after))
        out.append({"key": key, "before": float(sum_up(a)) if a else None, "after": float(sum_up(b)) if b else None, "n_before": len(a), "n_after": len(b), "verdict": verdict(a, b, sum_up, good)})
    finished = [sum(inside(merged(t), span) for t in tickets) for span in (before, after)]
    return out, finished
