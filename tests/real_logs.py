"""Checks this version against real logs whose right answers a person or an agent wrote down by reading them, and against
the numbers of the last release. Real logs are private, so they stay in .data/samples, which git ignores.

  python tests/real_logs.py            checks the samples
  python tests/real_logs.py numbers    compares every number in the database with the last release
  python tests/real_logs.py keep       makes the present numbers those of the last release

A sample is a folder with log.jsonl, a real log cut at some moment. answers.json tells for each of them: working, asked,
said, step (kind, text, still open), failed (a script), new, read and out (tokens), child, unused. Only what is there is
checked. Write an answer from the log itself, never from what the app says."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from factory import config, logs, talk

SAMPLES = Path(__file__).parents[1] / ".data/samples"
LAST = Path(__file__).parents[1] / ".data/last-release.json"
NUMBERS = {
    "sessions": "SELECT id, tool, ticket_id, work, agent, folder, parent, matched_by FROM sessions",
    "tokens": "SELECT session_id, day::text, place, new_input, reused_input, output FROM session_days",
    "time": "SELECT session_id, count(*), sum(seconds), string_agg(DISTINCT place, ',' ORDER BY place) FROM activity GROUP BY 1",
    "runs": "SELECT session_id, count(*), sum(seconds) FROM runs GROUP BY 1",
    "reviews": "SELECT ticket_id, count(*), string_agg(outcome, ',' ORDER BY id) FROM attempts GROUP BY 1",
}


def read(path, tool):
    """What the app makes of a log."""
    _, state, _ = logs.read_log(path, None, tool)
    one = talk.Talk()
    talk.read_on(one, path, tool, state)
    seen = talk.shown(one)
    days = state["days"].values()
    step = seen["steps"][-1] if seen["steps"] else None
    return {
        "working": bool(state.get("turn") or state.get("asked", 0) > state.get("upto", 0)),
        "asked": (seen["asked"] or {}).get("text"),
        "said": (seen["said"] or {}).get("text"),
        "step": step and [step["kind"], step["text"], step["open"]],
        "failed": [name for run in state.get("runs", ()) if len(run) > 3 and run[3] for name in run[2]],
        "new": sum(d[0] for d in days),
        "read": sum(d[1] for d in days),
        "out": sum(d[2] for d in days),
        "child": bool(state.get("child") or "helper" in path.parent.name),
        "unused": logs.unused(state | {"tool": tool}),
        "unread": state.get("unread", 0),
    }


def same(key, right, got):
    if key in ("asked", "said"):
        return right in (got or "") if right else not got
    if key == "failed":
        return right in got
    return right == got


def samples():
    answers, wrong = json.loads((SAMPLES / "answers.json").read_text(encoding="utf-8")), 0
    checked = 0
    for name, right in answers.items():
        got = read(SAMPLES / name / "log.jsonl", name.split("-")[0])
        for key, said in ({"unread": 0} | right).items():
            if key == "why":
                continue
            checked += 1
            if not same(key, said, got[key]):
                wrong += 1
                print(f"WRONG {name} {key}\n   right: {said}\n   app:   {got[key]}")
    print(f"{checked - wrong} of {checked} answers right, in {len(answers)} real logs")
    return wrong


def numbers():
    """Sessions that ended before the last release must have the same numbers as then."""
    import psycopg

    with psycopg.connect(config.database()) as db:
        quiet = {
            r[0] for r in db.execute("SELECT id FROM sessions WHERE last_active < now() - interval '3 hours'")
        }
        return {
            part: {
                str(r[0]) + (" " + str(r[1]) + " " + str(r[2]) if part == "tokens" else ""): [
                    str(v) for v in r
                ]
                for r in db.execute(query)
                if part == "reviews" or r[0] in quiet
            }
            for part, query in NUMBERS.items()
        }


def compare():
    then, now, changed = json.loads(LAST.read_text(encoding="utf-8")), numbers(), 0
    for part, rows in then.items():
        gone = [key for key in rows if key not in now[part]]
        other = [key for key, row in rows.items() if key in now[part] and now[part][key] != row]
        changed += len(gone) + len(other)
        print(f"{part}: {len(rows)} known, {len(gone)} gone, {len(other)} changed")
        for key in gone[:3]:
            print("   gone   ", rows[key])
        for key in other[:3]:
            print("   was    ", rows[key], "\n   is now ", now[part][key])
    return changed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asked = sys.argv[1] if len(sys.argv) > 1 else ""
    if asked == "keep":
        LAST.write_text(json.dumps(numbers()), encoding="utf-8")
    else:
        sys.exit(bool(compare() if asked == "numbers" else samples()))
