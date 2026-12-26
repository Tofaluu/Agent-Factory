"""Prints each ticket's story from factory.db.   python stories.py > stories.md"""
import datetime as dt, sqlite3
from pathlib import Path
db = sqlite3.connect(Path(__file__).parent / "factory.db"); db.row_factory = sqlite3.Row
q = lambda sql, *a: db.execute(sql, a).fetchall()


def when(s):
    if not s: return "time unknown"
    if len(s) == 10: return s
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")


def mins(a, b):
    if not a or not b or len(a) == 10: return ""
    m = (dt.datetime.fromisoformat(b.replace("Z", "+00:00")) - dt.datetime.fromisoformat(a.replace("Z", "+00:00"))).total_seconds() / 60
    return " (%d min)" % round(m) if m >= 1 else ""


for t in q("SELECT * FROM tickets ORDER BY id"):
    T = t["id"]; rounds = q("SELECT * FROM attempts WHERE ticket_id=? AND role='review' AND outcome IN ('approved','changes needed')", T)
    back = [r for r in rounds if r["outcome"] == "changes needed"]
    print("\n# %s %s\n\n**Status:** %s. **Reviews with a verdict:** %d, sent back %d." % (T, t["title"], t["status"], len(rounds), len(back)))
    span = q("SELECT min(at) a, max(at) b, count(*) n FROM commits WHERE ticket_id=?", T)[0]
    merge = q("SELECT at, sha FROM commits WHERE ticket_id=? AND is_merge=1 ORDER BY at DESC LIMIT 1", T)
    print("First commit %s, %s, %d commits." % (when(span["a"]), "merged %s (%s)" % (when(merge[0]["at"]), merge[0]["sha"]) if merge else "last %s, no merge commit found" % when(span["b"]), span["n"]))
    topics = q("SELECT coalesce(topic, name) topic, group_concat(DISTINCT cause) cause, count(DISTINCT attempt_id) n FROM findings f JOIN attempts a ON a.id=f.attempt_id WHERE ticket_id=? GROUP BY 1 HAVING n > 1 ORDER BY n DESC", T)
    if topics: print("\n**Came back more than once:** " + "; ".join("%s, in %d reviews [%s]" % (x["topic"], x["n"], x["cause"]) for x in topics))
    print("\n## What happened")
    unknown = 0
    for a in q("SELECT * FROM attempts WHERE ticket_id=? ORDER BY coalesce(ended_at, started_at), id", T):
        if a["outcome"] is None: unknown += 1; continue
        if a["role"] == "build" and a["outcome"] == "handed over": continue
        if a["role"] == "check" and a["outcome"] == "passed" or a["outcome"] == "skipped": continue
        print("- %s%s %s by %s: **%s**%s" % (when(a["ended_at"]), " round %d," % a["round"] if a["round"] else "", a["role"], a["actor"], a["outcome"], mins(a["started_at"], a["ended_at"])))
        for c in q("SELECT * FROM check_results WHERE attempt_id=? AND passed=0", a["id"]): print("    - %s: %s" % (c["suite"], c["reason"] or "failed"))
        for f in q("SELECT * FROM findings WHERE attempt_id=? ORDER BY id", a["id"]):
            print("    - [%s] %s: %s" % (f["cause"] or "no cause yet", f["topic"] or f["name"], f["summary"].split(". ")[0][:190]))
    if unknown: print("- %d more turns were started, but how they ended is not recorded" % unknown)
    use = q("SELECT role, count(*) n, sum(uncached) u, sum(cached) c, sum(output) o FROM token_usage WHERE ticket_id=? GROUP BY role", T)
    print("\n## Codex tokens found")
    for u in use: print("- %s: %d sessions, %s new input, %s reused input, %s output" % (u["role"] or "unknown role", u["n"], format(u["u"], ","), format(u["c"], ","), format(u["o"], ",")))
    if not use: print("- none")
