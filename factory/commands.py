"""Adds up the time of commands by script. One command often runs several scripts, and only the time of all together is
known. So each command counts once, for the script that takes the most: first come all commands with that script in
them, then the next script of those that are left. The sums never count an hour twice."""

SUMS = ("times", "seconds", "known", "failed", "failed_seconds")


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
