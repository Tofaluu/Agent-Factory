"""Adds up the time of commands by script. One command often runs several scripts, and only the time of all together is
known. So each command counts once, for the script that takes the most: first come all commands with that script in
them, then the next script of those that are left. The sums never count an hour twice."""

from statistics import median

SUMS = ("times", "seconds", "known", "failed", "failed_seconds", "again", "again_seconds")
MOST = 8  # tickets and agents listed for one script


def by_script(rows):
    left, found = [r for r in rows if r["names"]], []
    while left:
        heavy = {}
        for row in left:
            for name in dict.fromkeys(row["names"]):
                heavy[name] = heavy.get(name, 0) + row["seconds"]
        name = max(heavy, key=heavy.get)
        its = [r for r in left if name in r["names"]]
        left = [r for r in left if name not in r["names"]]
        found.append(
            {"name": name, "mixed": any(len(set(r["names"])) > 1 for r in its)}
            | {key: sum(r[key] for r in its) for key in SUMS}
        )
    return found


def of_script(found, runs, name):
    """What is behind the sum of one script. found: all sums, in order. runs: every command, each with its ticket and
    agent. A command belongs to the first script in that order, as in the sums."""
    order = [c["name"] for c in found]
    whole = next((c for c in found if c["name"] == name), None)
    if not whole:
        return None
    its = [r for r in runs if next((n for n in order if n in r["names"]), None) == name]
    seconds = [r["seconds"] for r in its]
    return whole | {
        "usual": median(seconds) if seconds else 0,
        "longest": max(seconds, default=0),
        "tickets": shares(its, lambda r: r["ticket"] or r["folder"], ("ticket", "title")),
        "agents": shares(its, lambda r: (r["tool"], r["agent"]), ("tool", "agent")),
    }


def shares(runs, key, also):
    """The parts add up to the whole: what belongs to none, and the small ones, are parts too, with a kind of rest."""
    parts = {}
    for run in runs:
        k = key(run)
        name = k if isinstance(k, str) else k and k[1]
        part = parts.setdefault(
            k, {"name": name, "times": 0, "seconds": 0, "failed": 0} | {a: run[a] for a in also}
        )
        part["times"] += 1
        part["seconds"] += run["seconds"]
        part["failed"] += bool(run["failed"])
    none = parts.pop(None, None)
    found = sorted(parts.values(), key=lambda part: -part["seconds"])
    small = found[MOST:]
    rest = [none | {"name": None, "rest": "none"}] if none else []
    if small:
        sums = {n: sum(part[n] for part in small) for n in ("times", "seconds", "failed")}
        rest.append({"name": None, "rest": "small"} | dict.fromkeys(also) | sums)
    return found[:MOST] + rest
