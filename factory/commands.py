"""Adds up the time of commands by script. One command often runs several scripts, and only the time of all together is
known. It counts for one of them when that script, run alone, takes long enough to explain it. Else it is a chain, named
after the script that takes part in the most of them, or a wait when it has a loop that waits. No hour counts twice."""

from statistics import median

from .activity import LOOP

SUMS = (
    "times",
    "seconds",
    "known",
    "failed",
    "failed_seconds",
    "again",
    "again_seconds",
    "behind",
    "behind_seconds",
)
MOST = 8  # tickets and agents listed for one script
CHAIN = " and more"  # ends the name of a chain


def usual_alone(rows):
    """Seconds that each script takes when nothing else is in the command. Once is too little to know."""
    return {
        r["names"][0]: r["usual"]
        for r in rows
        if len(r["names"]) == 1 and r["times"] > 1 and r["names"][0] != LOOP
    }


def owners(rows):
    """For each set of scripts, the name under which its commands count."""
    alone, found, chains = usual_alone(rows), {}, []
    for row in rows:
        key, names = tuple(row["names"]), [n for n in row["names"] if n != LOOP]
        slowest = max(names, key=lambda n: alone.get(n, 0), default=None)
        if len(key) == 1:
            found[key] = key[0]
        elif slowest and 2 * alone.get(slowest, 0) >= row["usual"]:
            found[key] = slowest
        elif LOOP in key:
            found[key] = LOOP
        elif key:
            chains.append((key, row["seconds"]))
    while chains:
        heavy = {}
        for key, seconds in chains:
            for name in key:
                heavy[name] = heavy.get(name, 0) + seconds
        name = max(heavy, key=heavy.get)
        found |= {key: name + CHAIN for key, _ in chains if name in key}
        chains = [chain for chain in chains if name not in chain[0]]
    return found


def by_script(rows):
    own, alone, found = owners(rows), usual_alone(rows), {}
    for row in rows:
        if not (name := own.get(tuple(row["names"]))):
            continue
        script = name.removesuffix(CHAIN)
        one = found.setdefault(
            name,
            {
                "name": name,
                "script": script,
                "chain": name != script,
                "loop": name == LOOP,
                "alone": alone.get(script),
            }
            | dict.fromkeys(SUMS, 0),
        )
        for key in SUMS:
            one[key] += row[key]
    return sorted(found.values(), key=lambda one: -one["seconds"])


def of_script(rows, runs, name):
    """What is behind the sum of one script. rows: the sums by set of scripts. runs: every command, each with its ticket
    and agent."""
    whole = next((c for c in by_script(rows) if c["name"] == name), None)
    if not whole:
        return None
    own = owners(rows)
    its = [r for r in runs if own.get(tuple(r["names"])) == name]
    seconds = [r["seconds"] for r in its]
    return whole | {
        "usual": median(seconds) if seconds else 0,
        "longest": max(seconds, default=0),
        "together": shares(its, lambda r: ", ".join(r["names"]), ())
        if whole["chain"] or whole["loop"]
        else [],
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
