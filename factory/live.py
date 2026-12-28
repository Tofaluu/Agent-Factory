"""Who is doing what at this moment, or at any moment that the logs still tell. The importer writes to the database
once a minute; this reads on in the logs whenever a page asks, and keeps what it read in memory only."""

import threading
import time
from pathlib import Path

from . import lanes, logs, talk
from .projects import ours

FRESH = 1.5  # seconds between two looks at the logs
LISTED = 10  # seconds between two searches for new logs
DAY = 86400

KNOWN = """SELECT s.id, s.tool, s.ticket_id, s.parent, s.agent, s.goal, s.work, s.folder, n.name AS about, t.title, a.round
FROM sessions s LEFT JOIN folder_names n USING (folder) LEFT JOIN tickets t ON t.id = s.ticket_id
  LEFT JOIN attempts a ON a.id = s.attempt_id
WHERE s.last_active >= to_timestamp(%s) - interval '1 day'"""
USUAL = """SELECT names[1] AS name, percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds) AS seconds, max(seconds) AS longest
FROM runs WHERE cardinality(names) = 1 GROUP BY 1 HAVING count(*) >= 3"""


class Floor:
    def __init__(self):
        self.logs, self.paths, self.usual = {}, [], {}
        self.read_at = self.listed_at = 0
        self.behind = False  # there are logs that only the importer reads
        self.talks = {}  # only of agents at work
        self.lock = threading.Lock()

    def load(self, db):
        """Starts from what the importer has read, so that no log is read twice. After an update of this app, what the
        old one read does not count: the last day is read here, and what is older comes from the importer."""
        read = db.execute("SELECT path, position, state FROM log_positions")
        usable = {
            r["path"]: (r["position"], r["state"]) for r in read if r["state"].get("reader") == logs.READER
        }
        self.logs = usable | self.logs
        self.behind = False

    def refresh(self, db):
        with self.lock:
            now = time.time()
            if now - self.read_at < FRESH:
                return
            if now - self.listed_at > LISTED:
                if not self.logs or self.behind:
                    self.load(db)
                self.paths = list(logs.every_log())
                self.usual = {r["name"]: (r["seconds"], r["longest"]) for r in db.execute(USUAL)}
                self.listed_at = now
            for tool, path in self.paths:
                try:
                    self.read(tool, path, now)
                except OSError:
                    continue  # locked or gone just now: next time
            self.read_at = time.time()

    def read(self, tool, path, now):
        name = logs.plain(path)
        known = self.logs.get(name)
        packed = path.suffix == ".zst"
        at = path.stat()
        if packed or not known and now - at.st_mtime > DAY:
            self.behind |= not known  # old ones are the importer's work
            return
        if known and at.st_size == known[0]:
            return
        position, state, _ = logs.read_log(path, known, tool)
        if "subagents" in path.parts and not state.get("title") and (title := logs.titled(path)):
            state["title"] = title
        self.logs[name] = (position, state)

    def lanes(self, db, start, end, now):
        with self.lock:
            shown = [
                (Path(name), state)
                for name, (_, state) in self.logs.items()
                if "at" in state
                and not logs.homeless(state)
                and ours(state.get("cwd", ""), state.get("root"))
                and not logs.unused(state)
            ]
        known = {row["id"]: row for row in db.execute(KNOWN, (start,))}
        rows = lanes.build(shown, known, self.usual, start, end, now)
        if end >= now:
            self.listen(rows, {logs.key_of(path, state): (path, state) for path, state in shown})
        return rows

    def listen(self, rows, of):
        """Adds what the agents at work were asked and what they say. Without it the page is still right."""
        with self.lock:
            heard = {}
            for row in rows:
                if row["who"] not in of:
                    continue
                path, state = of[row["who"]]
                heard[path] = one = self.talks.get(path) or talk.Talk()
                try:
                    talk.read_on(one, path, state["tool"], state)
                    row["talk"] = talk.shown(one)
                except OSError:
                    continue  # locked just now, or compressed
            self.talks = heard


floor = Floor()
