"""Asks the running demo for everything that the online demo shows, and writes it to one file."""

import datetime as dt
import json
import time
import urllib.request
from urllib.parse import quote

SPANS = (1, 7, 30, 3650)  # the choices on the Bottlenecks page


def collect(home, path):
    def ask(what):
        with urllib.request.urlopen(home + what, timeout=30) as answer:
            return json.load(answer)

    until = time.time() + 60
    while not ask("/api/now")["imported_at"]:
        if time.time() > until:
            raise RuntimeError("the demo did not read its records")
        time.sleep(0.5)
    floor = ask("/api/live?hours=24")
    paths = [
        f"/api/{page}?days={days}" for page in ("time", "costs", "conclusions", "patterns") for days in SPANS
    ]
    paths += ["/api/now", "/api/reasons", "/api/changes"]
    paths += ["/api/tickets/" + ticket["id"] for ticket in ask("/api/now")["tickets"]]
    paths += [
        f"/api/command?name={quote(run['name'], safe='')}&days={days}"
        for days in SPANS
        for run in ask(f"/api/time?days={days}")["runs"]
    ]
    names = ask("/api/names")
    paths += ["/api/names"]
    paths += [f"/api/command?name={quote(c['name'], safe='')}&days=3650" for c in names["commands"]]
    paths += [f"/api/session?id={quote(s['id'], safe='')}" for s in names["sessions"]]
    paths = list(dict.fromkeys(paths))
    today = dt.date.today()
    since = (today - dt.date.fromisoformat(ask("/api/changes")[0]["day"])).days
    length = min(14, since + 1)
    periods = ((13, 7, 6, 0), (since + length, since + 1, since, since + 1 - length))
    names = ("before_from", "before_to", "after_from", "after_to")
    compared = {}
    for back in periods:
        query = "&".join(
            f"{name}={today - dt.timedelta(days=days)}" for name, days in zip(names, back, strict=True)
        )
        compared[",".join(map(str, back))] = ask("/api/compare?" + query)
    answers = {
        "at": floor["end"],
        "today": str(today),
        "paths": {"/api/live": floor} | {what: ask(what) for what in paths},
        "compared": compared,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(answers, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
