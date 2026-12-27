"""Who is doing what at this moment, or at any moment that the logs still tell. The importer writes to the database once a minute; this
reads on in the logs whenever a page asks, and keeps what it read in memory only."""

import re
import threading
import time
from pathlib import Path

from . import activity, config, sessions

FRESH = 1.5  # seconds between two looks at the logs
LISTED = 10  # seconds between two searches for new logs


class Floor:
    def __init__(self):
        self.logs, self.paths, self.read_at, self.listed_at, self.lock = {}, [], 0, 0, threading.Lock()

    def load(self, db):
        """Starts from what the importer has read, so that no log is read twice. After an update of this app, what the old one read does not count:
        the last day is read here, and what is older comes from the importer when it has read everything again."""
        self.logs = {
            r["path"]: (r["position"], r["state"])
            for r in db.execute("SELECT path, position, state FROM log_positions")
            if r["state"].get("reader") == sessions.READER
        } | self.logs
        self.behind = False

    def refresh(self, db):
        with self.lock:
            now = time.time()
            if now - self.read_at < FRESH:
                return
            if now - self.listed_at > LISTED:
                if not self.logs or self.behind:
                    self.load(db)
                self.paths = list(sessions.every_log())
                self.listed_at = now
            for tool, path in self.paths:
                known = self.logs.get(sessions.plain(path))
                if path.suffix == ".zst":
                    self.behind |= not known
                    continue  # old ones are the importer's work
                try:
                    at = path.stat()
                    if known and at.st_size == known[0]:
                        continue
                    if not known and now - at.st_mtime > 86400:
                        self.behind = True
                        continue
                    position, state, _ = sessions.read_log(path, known, tool)
                    if (
                        "subagents" in path.parts
                        and not state.get("title")
                        and (title := sessions.titled(path))
                    ):
                        state["title"] = title
                    self.logs[sessions.plain(path)] = (position, state)
                except OSError:
                    continue  # locked or gone just now: next time
            self.read_at = time.time()

    def lanes(self, db, start, end, now):
        """One lane for each job between two moments: the agents that people talk to, and below each the helpers it started. Helpers with
        the same name and work share a lane, so that a third review stands beside the first two."""
        with self.lock:
            logs = [
                (Path(p), s)
                for p, (_, s) in self.logs.items()
                if "at" in s and sessions.ours(s.get("cwd", ""), s.get("root")) and not sessions.unused(s)
            ]
        known = {
            r["id"]: r
            for r in db.execute(
                "SELECT id, tool, ticket_id, parent, agent, work, folder, name AS about FROM sessions LEFT JOIN folder_names USING (folder) WHERE last_active >= to_timestamp(%s) - interval '1 day'",
                (start,),
            )
        }
        launched = [(t, sessions.key_of(p, s)) for p, s in logs for t in s.get("launched", ())]
        people, scripts = {}, {}

        def root(s):
            return s.get("root") or sessions.root_of(s.get("cwd", ""))

        names = sessions.called({root(s) for _, s in logs}) if config.REPO is None else {}
        for path, s in logs:
            key = sessions.key_of(path, s)
            going = activity.current(s, now) if end >= now else []
            acts = [
                [max(a[0], start), min(a[1], end), *a[2:]]
                for a in [*s.get("acts", ()), *going]
                if a[1] > start and a[0] < end
            ]
            row = known.get(key) or {}
            people[key] = {
                "id": key,
                "tool": s["tool"],
                "acts": acts,
                "going": going,
                "state": s,
                "parent": row.get("parent")
                or sessions.parent_of(path, s)
                or (
                    sessions.launcher(activity.seconds(s["at"]), launched)
                    if sessions.by_script(path, s)
                    else None
                ),
                "ticket": row.get("ticket_id") or ticket_in(s.get("cwd", "")),
                "folder": row.get("folder"),
                "about": row.get("about"),
                "agent": row.get("agent") or s.get("agent") or s.get("title") or s["tool"],
                "work": row.get("work", "unknown"),
            }

            if config.REPO is None and not people[key]["parent"]:
                people[key]["about"] = names[root(s)]  # several projects at once: say which
            if (
                sessions.by_script(path, s) and not people[key]["parent"] and not people[key]["ticket"]
            ):  # nobody talks to these, and who started them is not known: one group for each project
                people[key]["agent"] = name = s["tool"].title() + " from a script"
                first = scripts.setdefault((name, people[key]["about"]), key)
                people[key]["parent"] = first if first != key else None

        def lead(p):
            seen = set()
            while p["parent"] in people and p["id"] not in seen:
                seen.add(p["id"])
                p = people[p["parent"]]
            return p

        lanes = {}
        busy = {lead(p)["id"] for p in people.values() if p["going"] and p["parent"]}
        for p in sorted(people.values(), key=lambda p: p["acts"][0][0] if p["acts"] else end):
            top = lead(p)
            first = (
                p is top
                and not p["parent"]
                and p["agent"] == p["tool"]
                and p["work"] in ("coordinate", "unknown")
            )
            if not p["acts"] and not (first and p["id"] in busy):
                continue
            name = p["tool"].title() if first else named(p)
            key = p["id"] if first else (top["id"], name, p["ticket"], p["about"])
            while (
                key in lanes
                and p["acts"]
                and lanes[key]["acts"]
                and p["acts"][0][0] < lanes[key]["acts"][-1][1]
                and lanes[key]["acts"][0][0] < p["acts"][-1][1]
            ):
                key = (key, "beside")  # both at once: two lanes
            l = lanes.setdefault(
                key,
                {
                    "id": p["id"],
                    "name": name,
                    "tool": p["tool"],
                    "lead": first,
                    "group": top["id"],
                    "ticket": p["ticket"],
                    "folder": p["folder"],
                    "about": p["about"],
                    "jobs": 0,
                    "acts": [],
                    "runs": [],
                    "spent": [],
                    "now": None,
                    "since": None,
                },
            )
            l["jobs"] += 1
            l["acts"] += p["acts"]
            l["acts"].sort()
            l["runs"] += [
                [r[0], min(r[1], end - r[0]), r[2]] for r in p["state"].get("runs", ()) if start <= r[0] < end
            ]
            l["spent"] += [t for t in p["state"].get("spent", ()) if start - 59 <= t[0] < end]
            if p["going"]:
                l["now"], l["since"] = p["going"][-1][2:], p["going"][-1][0]
            elif first and end >= now and not l["now"]:
                l["now"], l["since"] = ["helpers" if p["id"] in busy else "yours", ""], p["state"].get("upto")
        groups = {l["group"] for l in lanes.values()}
        for g in groups - {
            l["group"] for l in lanes.values() if l["lead"]
        }:  # its lead did nothing itself in this time
            if g in people and people[g]["agent"] == people[g]["tool"]:
                p = people[g]
                lanes[g] = {
                    "id": g,
                    "name": p["tool"].title(),
                    "tool": p["tool"],
                    "lead": True,
                    "group": g,
                    "ticket": None,
                    "folder": None,
                    "about": p["about"],
                    "jobs": 1,
                    "acts": [],
                    "runs": [],
                    "spent": [],
                    "now": None,
                    "since": None,
                }
        for l in lanes.values():
            l["acts"].sort()
            l["spent"].sort()
            l["runs"].sort(key=lambda r: r[0])
        begins = {}
        for l in lanes.values():
            begins[l["group"]] = min(begins.get(l["group"], end), l["acts"][0][0] if l["acts"] else end)
        order = sorted(
            lanes.values(),
            key=lambda l: (
                begins[l["group"]],
                l["group"],
                not l["lead"],
                l["acts"][0][0] if l["acts"] else end,
            ),
        )
        talks = {}  # two conversations with Codex: Codex and Codex 2, by which began first, whatever part of the day is shown
        for p in sorted(people.values(), key=lambda p: p["state"]["at"]):
            if (
                lead(p) is p
                and not p["parent"]
                and p["agent"] == p["tool"]
                and activity.seconds(p["state"]["at"]) < end
                and p["state"].get("seen", 0) > end - 86400
            ):
                talks.setdefault((p["tool"], p["about"]), []).append(p["id"])
        for l in order:
            if (
                l["lead"]
                and sum(o["lead"] and (o["tool"], o["about"]) == (l["tool"], l["about"]) for o in order) > 1
                and l["id"] in talks.get((l["tool"], l["about"]), ())
                and (n := talks[l["tool"], l["about"]].index(l["id"]))
            ):
                l["name"] += " %d" % (n + 1)
        return order


def ticket_in(cwd):
    m = config.TREES and re.search(re.escape(config.TREES.name) + r"[\\/]([A-Z]+-\d+)(?:[\\/]|$)", cwd)
    return m[1] if m else None


def named(p):
    """school_live -> School live. A helper without a name of its own is called after its work."""
    if p["agent"] == p["tool"]:
        return {"review": "Review", "build": "Build"}.get(p["work"], "Helper")
    words = re.sub(
        r"_+|(?<=[a-z])-(?=[a-z])", " ", re.sub(r"(?<=[a-z])(\d{2,3})$", r" \1", p["agent"])
    ).strip()
    return words[:1].upper() + words[1:]


floor = Floor()
