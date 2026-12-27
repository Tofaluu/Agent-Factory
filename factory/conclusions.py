"""What slowed the work down most: at most one of each kind, the most expensive first. Only measured numbers; the page
adds the words and what to do about it."""

WORTH = 300  # seconds; less is not worth a line
OFTEN = 3  # failures


def draw(commands, tickets):
    found = [slowest(commands), again(tickets)]
    known = found[0]["name"] if found[0] else None
    found.append(failing([c for c in commands if c["name"] != known]))
    return sorted((f for f in found if f), key=lambda f: -f["seconds"])


def slowest(commands):
    """The command that took the most time, with its own failures."""
    top = max(commands, key=lambda c: c["seconds"], default=None)
    return {"kind": "slow", **top} if top and top["seconds"] >= WORTH else None


def failing(commands):
    """The command whose failed runs took the most time."""
    often = [c for c in commands if c["failed"] >= OFTEN and c["failed_seconds"] >= WORTH]
    top = max(often, key=lambda c: c["failed_seconds"], default=None)
    return {"kind": "failing", **top, "seconds": top["failed_seconds"]} if top else None


def again(tickets):
    """The ticket with the most work after its first review."""
    top = max(tickets, key=lambda t: t["seconds"], default=None)
    return {"kind": "again", **top} if top else None
