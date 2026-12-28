"""Turns what was read from GitHub into tickets, reviews, checks and commits: PR-12 for a pull request, ISSUE-7 for an
issue that no pull request closes."""

import datetime as dt
from itertools import groupby

from . import github, words

BAD = {"FAILURE": "failed", "ERROR": "failed", "STARTUP_FAILURE": "did not start", "TIMED_OUT": "timed out"}


def when(stamp):
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def fill(rows, attempt, worked):
    """attempt: the importer's own way to add one. worked: commit times by ticket, which this adds to. Returns the
    tickets, and for each branch its pull requests as (closed, ticket), the oldest first."""
    if not github.wanted():
        return set(), {}
    known, ids, branches = github.kept(), set(), {}
    pulls = sorted(known.get("pulls", {}).values(), key=lambda p: p["number"])
    for p in pulls:
        tid = "PR-%d" % p["number"]
        if tid in rows.get("tickets"):
            continue  # the project has a ticket file of that name
        ids.add(tid)
        if not p.get("elsewhere"):  # a stranger's "main" is not the main that agents work on here
            branches.setdefault(p["branch"], []).append((p["closed"] and when(p["closed"]), tid))
        pull(rows, attempt, tid, p)
        worked.setdefault(tid, []).extend(int(when(c["at"]).timestamp()) for c in p["commits"])
    closed_by = {number for p in pulls for number in p["issues"]}
    for issue in known.get("issues", {}).values():
        tid = "ISSUE-%d" % issue["number"]
        if issue["number"] not in closed_by and tid not in rows.get("tickets"):
            ids.add(tid)
            put_ticket(rows, tid, issue, issue_status(issue), None, True)
    return ids, branches


def put_ticket(rows, tid, it, status, builder, mine):
    rows.put(
        "tickets",
        tid,
        id=tid,
        title=it["title"].replace("`", "") or tid,
        status=status,
        main_status=None,
        about=it.get("about"),
        waits=None,
        assigned=builder,
        mine=mine,
        reviewer=None,
        source=it["url"],
        file_changed=when(it["updated"]),
    )


def issue_status(issue):
    if issue["state"] == "OPEN":
        return "open"
    return "shelved, not planned" if issue["stateReason"] in ("NOT_PLANNED", "DUPLICATE") else "done, closed"


def builder(p):
    """The agent among the authors of the commits, or named by the branch (codex/fix-login), or else whoever opened it."""
    names = [name for c in p["commits"] for name in c["names"]]
    agent = next((made for name in names if (made := words.maker(name))), None)
    if not agent and "/" in p["branch"]:
        agent = words.maker(p["branch"].split("/")[0])
    return agent or p["author"]


def pull(rows, attempt, tid, p):
    made_by = builder(p)
    status = {"merged": "done, merged", "closed": "shelved, closed without a merge", "draft": "draft"}
    put_ticket(rows, tid, p, status.get(p["state"], "review"), made_by, p["mine"])
    for c in p["commits"]:
        put_commit(rows, tid, c["sha"], c["written"], c["subject"], False)
        checks(rows, attempt, tid, p, c)
    if p["merge"]:
        put_commit(rows, tid, *p["merge"], "Merge", True)
    # A forced push hides the commits that were there before, so it counts as one itself.
    pushed = sorted(when(c["at"]) for c in p["commits"] + p["forced"])
    before = None
    for number, turn in enumerate(rounds(p, pushed), 1):
        since = [at for at in pushed if at <= turn["at"] and (not before or at > before)]
        if since or number == 1:
            build = (min(since), max(since)) if since else (None, min(when(p["created"]), turn["at"]))
            attempt(
                rows,
                f"{tid}/{number}/build",
                tid,
                "build",
                "",
                "handed over",
                *build,
                made_by,
                number,
                p["url"],
            )
        key = f"{tid}/{number}/review"
        attempt(rows, key, tid, "review", "", turn["said"], None, turn["at"], turn["by"], number, p["url"])
        if turn["said"] == "changes needed":
            for position, asked in enumerate(turn["asked"]):
                put_finding(rows, key, position, *asked)
        before = turn["at"]


def put_commit(rows, tid, sha, at, subject, is_merge):
    rows.put("commits", (tid, sha), sha=sha, ticket_id=tid, at=when(at), subject=subject, is_merge=is_merge)


def put_finding(rows, key, position, path, text, cause):
    """The file it is about serves as its topic, so that a file that keeps coming back is noticed."""
    rows.put(
        "findings",
        (key, position),
        id="%s#%d" % (key, position),
        attempt_id=key,
        position=position,
        name=None,
        summary=text,
        suggested_cause=cause,
        suggested_topic=path,
        suggested_from=None,
    )


def rounds(p, pushed):
    """All reviews between two pushes are one round, however many people and bots spoke: the last word of each counts,
    and one who asks for changes is enough. What is said after the end of the pull request changes nothing."""
    changed = [when(c["written"]) for c in p["commits"]] + [
        when(f["at"]) for f in p["forced"] if f["changed"]
    ]
    said = [s for r in p["reviews"] if (s := result(r, p["author"], changed))]
    said += [{**c, "at": when(c["at"])} for c in p["comments"]]
    end = p["closed"] and when(p["closed"])
    said = sorted((s for s in said if not end or s["at"] <= end), key=lambda s: s["at"])
    for s in said:  # answered, or let be: nothing was changed for it, and the work was merged all the same
        let_be = p["state"] == "merged" and not any(later > s["at"] for later in changed)
        if let_be and s["said"] == "changes needed" and s.get("state") != "CHANGES_REQUESTED":
            s["said"] = "no clear verdict"
    standing = set()  # who asked for changes with GitHub's own button, and did not take it back
    for _, group in groupby(said, key=lambda s: sum(at <= s["at"] for at in pushed)):
        group = list(group)
        for s in group:
            if state := s.get("state"):
                (standing.add if state == "CHANGES_REQUESTED" else standing.discard)(s["by"])
        last = {s["by"]: s["said"] for s in group if s["said"] != "no clear verdict"}
        outcome = next((o for o in ("changes needed", "approved") if o in last.values()), "no clear verdict")
        unclear = any(s["by"] not in last for s in group) and not any(
            s.get("state") == "APPROVED" for s in group
        )
        if outcome == "approved" and p["state"] != "merged" and (standing or unclear):
            outcome = "no clear verdict"  # one is content, but another is not, or leaves it to a person
        yield {
            "at": group[-1]["at"],
            "by": ", ".join(dict.fromkeys(s["by"] for s in group)),
            "said": outcome,
            "asked": [asked for s in group for asked in s["asked"]],
        }


def result(review, author, changed):
    """What a review decided. Many bots, and agents that share one account, can only comment. Then the words count, and
    without clear words the remarks do: if new work followed them, the work was sent back. Moving the same commits onto a
    newer main is no new work."""
    at = when(review["at"])
    said = {"APPROVED": "approved", "CHANGES_REQUESTED": "changes needed"}.get(review["state"])
    on_lines = any(
        path for path, *_ in review["asked"]
    )  # "no findings" in one sentence, and yet remarks on the code
    if not said and (review["said"] == "changes needed" or review["said"] == "approved" and not on_lines):
        said = review["said"]
    if not said and review["asked"] and review["by"] != author and review["state"] == "COMMENTED":
        said = "changes needed" if any(later > at for later in changed) else "no clear verdict"
    if not said and review["state"] != "DISMISSED":
        said = review["said"]
    if not said:
        return None
    asked = review["asked"] or ([[None, review["text"], None]] if review["text"] else [])
    state = review["state"] if review["state"] in ("APPROVED", "CHANGES_REQUESTED") else None
    asked = asked if said == "changes needed" else []
    return {"at": at, "by": review["by"], "said": said, "asked": asked, "state": state}


def checks(rows, attempt, tid, p, commit):
    """The automatic checks of one commit. One that ran twice counts as failed if it failed once."""
    if not commit["checks"]:
        return
    key = f"{tid}/{commit['sha']}/check"
    failed = any(result in BAD for _, result, _, _ in commit["checks"])
    start = min(when(c[2] or c[3]) for c in commit["checks"])
    end = max(when(c[3]) for c in commit["checks"])
    attempt(
        rows, key, tid, "check", "", "failed" if failed else "passed", start, end, "GitHub", None, p["url"]
    )
    for name, result, began, ended in sorted(commit["checks"], key=lambda c: c[1] in BAD):
        rows.put(
            "check_results",
            (key, name),
            attempt_id=key,
            suite=name,
            passed=result not in BAD,
            seconds=(when(ended) - when(began)).total_seconds() if began else None,
            reason=BAD.get(result),
        )
