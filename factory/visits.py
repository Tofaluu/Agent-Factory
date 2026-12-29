"""What changed since the reader last looked. Pictures of the tickets are kept in one file on this PC: the newest one the
reader saw, and those from just before and after they were away."""

import json
import time

from . import config

FILE = config.DATA / "last-visit.json"
PROJECT = str(config.REPO or "")
AWAY = 2 * 3600  # seconds without the reader, after which a visit is a new one


def kept():
    try:
        old = json.loads(FILE.read_text(encoding="utf-8"))
        return old if old.get("project", PROJECT) == PROJECT else None  # of another project it says nothing
    except (OSError, ValueError):
        return None


def picture(tickets, tokens, imported):
    return {
        "imported": imported,
        "tokens": tokens,
        "tickets": {
            t["id"]: [
                t["state"],
                int(at.timestamp()) if (at := t["merged_at"] or t["only_commits"] and t["last_seen"]) else 0,
                t["sent_back"],
                int(t["sent_back_at"].timestamp()) if t["sent_back_at"] else 0,
            ]
            for t in tickets
        },
    }


def rested(old, now):
    return now - old["seen"]["at"] > AWAY


def unread(old):
    """Where the next note begins: where the last one did, if it had something to tell and was not read, or at the end of the last visit."""
    return (
        old["before"]
        if old.get("before") and told(old["before"], old["after"] or old["seen"], old["seen"])
        else old["seen"]
    )


def visit(old, seen, done=False, now=None):
    """What to keep when the reader is here. before and after: around the time they were away. after waits for the first import
    since they came back, so that it has all of that time and little of this visit. done: they have read the note."""
    now = now or int(time.time())
    new = {"seen": seen | {"at": now}, "before": None, "after": None, "back": now, "project": PROJECT}
    if done or not old:
        return new
    if rested(old, now):
        return new | {"before": unread(old)}
    return new | {
        "before": old["before"],
        "after": old["after"] or (seen if old["before"] and seen["imported"] >= old["back"] else None),
        "back": old["back"],
    }


def news(old, seen, now=None):
    """Each ticket once, under the most important thing that happened to it. None when nothing did."""
    then, after = (
        (None, None)
        if not old
        else (unread(old), seen)
        if rested(old, now or int(time.time()))
        else (old["before"], old["after"] or seen)
    )
    return told(then, after, seen) if then else None


def told(then, after, seen):
    """An old review that is only found now, after an update of this app, is no news: its time is from before."""
    out = {"waiting": [], "merged": [], "sent_back": [], "started": []}
    for tid, (state, merged, back, *sent_at) in after["tickets"].items():
        if tid not in seen["tickets"]:
            continue
        if tid not in then["tickets"] and 0 < merged <= then["at"]:
            continue  # this app only did not know it yet
        was, was_merged, was_back = then["tickets"].get(tid, ("not started", 0, 0))[:3]
        waits = state == seen["tickets"][tid][0] == "needs you"  # not when it was answered since
        what = (
            "waiting"
            if waits and was != state
            else "merged"
            if merged > was_merged
            else "sent_back"
            if back > was_back and (not sent_at or sent_at[0] > then["at"])
            else "started"
            if was == "not started" and state not in ("not started", "set aside", "needs you")
            else None
        )
        if what:
            out[what].append(tid)
    tokens = max(0, after["tokens"] - then["tokens"])
    return {"since": then["at"], "tokens": tokens, **out} if tokens or any(out.values()) else None
