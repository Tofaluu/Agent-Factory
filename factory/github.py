"""Asks GitHub for the pull requests and issues of the followed project, when settings.json says "github": true.

It uses GitHub's own program gh and its sign-in, which this app never sees. It only reads. What is kept, in github.json
in the data folder: titles, names, times, branches, results, the first
paragraph of each description and the first sentence of each review comment."""

import json
import logging
import re
import shutil
import subprocess

from . import config, words

EVERY = 300  # seconds between two looks
MOST = 300  # pull requests, and as many issues, the first time
FORM = 7  # of what is kept; another one is read anew
FILE = config.DATA / "github.json"
log = logging.getLogger("factory")

PULLS = """query($owner: String!, $name: String!, $size: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    page: pullRequests(first: $size, after: $after, orderBy: {field: UPDATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number title url body state isDraft createdAt updatedAt closedAt headRefName baseRefName isCrossRepository author { login __typename }
        viewerDidAuthor viewerCanUpdate
        timelineItems(last: 50, itemTypes: HEAD_REF_FORCE_PUSHED_EVENT) { nodes { ... on HeadRefForcePushedEvent {
          createdAt beforeCommit { additions deletions } afterCommit { additions deletions } } } }
        mergeCommit { oid committedDate }
        closingIssuesReferences(first: 10) { nodes { number } }
        commits(last: 60) { nodes { commit { oid committedDate authoredDate messageHeadline authors(first: 5) { nodes { name } }
          statusCheckRollup { contexts(first: 40) { nodes {
            ... on CheckRun { name conclusion startedAt completedAt }
            ... on StatusContext { context state createdAt } } } } } } }
        reviews(last: 50) { nodes { state submittedAt body author { login __typename }
          comments(first: 20) { nodes { path body replyTo { id } } } } }
        comments(last: 40) { nodes { createdAt lastEditedAt body author { login __typename } } }
      } } } }"""
ISSUES = """query($owner: String!, $name: String!, $size: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    page: issues(first: $size, after: $after, orderBy: {field: UPDATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes { number title url body state stateReason createdAt updatedAt closedAt } } } }"""


class Trouble(Exception):
    """Something the reader can do something about, in words for the page."""


class Watch:
    problem = ""
    first = False  # reading everything for the first time


watch = Watch()


def wanted():
    return bool(config.PLACES["github"] and config.REPO and not config.DEMO)


def run(*command):
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def repository():
    """owner/name: from the settings, or else where the project's own git pushes to."""
    if isinstance(config.PLACES["github"], str):
        said = config.PLACES["github"]
    else:
        try:
            said = run("git", "-C", str(config.REPO), "remote", "get-url", "origin").stdout.strip()
        except OSError:
            said = ""
        said = (re.search(r"github\.com[:/](.+)$", said) or [""] * 2)[1].removesuffix(".git").strip("/")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", said):
        raise Trouble("This project has no GitHub address. Name it in settings.json: owner/name")
    return said


def ask(query, repo, size, after=None):
    """One question to GitHub. A question can never change anything there, only a "mutation" can."""
    gh = shutil.which("gh")
    if not gh:
        raise Trouble("Reading GitHub needs its program gh, from cli.github.com")
    owner, name = repo.split("/")
    command = [gh, "api", "graphql", "--hostname", "github.com", "-f", "query=" + query]
    command += ["-f", "owner=" + owner, "-f", "name=" + name, "-F", f"size={size}"]
    try:
        done = run(*command, *(["-f", "after=" + after] if after else []))
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Trouble("GitHub did not answer") from error
    try:
        found = (json.loads(done.stdout).get("data") or {}).get("repository")
    except (ValueError, AttributeError):
        found = None
    if found and found.get("page"):
        return found["page"]
    if done.returncode == 4 or "gh auth login" in done.stderr:
        raise Trouble("GitHub does not know you yet. Run once: gh auth login")
    if "Could not resolve to a Repository" in done.stderr + done.stdout:
        raise Trouble(f"GitHub shows you no repository {repo}")
    raise Trouble("GitHub did not answer")


def pages(query, repo, size):
    """Page after page. A page too heavy for GitHub is asked for again in smaller parts."""
    after, seen = None, 0
    while seen < MOST:
        try:
            page = ask(query, repo, size, after)
        except Trouble:
            if size <= 5:
                raise
            size = 5
            page = ask(query, repo, size, after)
        nodes = [node for node in page["nodes"] if node]
        seen += len(page["nodes"])
        yield nodes
        if not page["pageInfo"]["hasNextPage"]:
            return
        after = page["pageInfo"]["endCursor"]


def login(author):
    return (author or {}).get("login") or "someone"


def program(author):
    return (author or {}).get("__typename") == "Bot"


def nodes(part):
    return [node for node in (part or {}).get("nodes") or [] if node]


def small_pull(p):
    """Only what the pages use. The texts of comments are not kept."""
    return {
        "number": p["number"],
        "title": p["title"],
        "url": p["url"],
        "about": words.about(p.get("body")),
        "state": "draft" if p["isDraft"] and p["state"] == "OPEN" else p["state"].lower(),
        "created": p["createdAt"],
        "updated": p["updatedAt"],
        "closed": p["closedAt"],
        "branch": p["headRefName"],
        "elsewhere": p["headRefName"] == p["baseRefName"]
        or p["isCrossRepository"]
        and not p["viewerDidAuthor"],
        "author": login(p["author"]),
        "mine": p["viewerDidAuthor"] or program(p["author"]) and p["viewerCanUpdate"],
        "forced": [
            {"at": e["createdAt"], "changed": e["beforeCommit"] != e["afterCommit"]}
            for e in nodes(p["timelineItems"])
        ],
        "merge": p["mergeCommit"] and [p["mergeCommit"]["oid"][:9], p["mergeCommit"]["committedDate"]],
        "issues": [i["number"] for i in nodes(p["closingIssuesReferences"])],
        "commits": [small_commit(c["commit"]) for c in nodes(p["commits"])],
        "reviews": [small_review(r) for r in nodes(p["reviews"]) if r["submittedAt"]],
        "comments": [
            {"at": c["lastEditedAt"] or c["createdAt"], "by": login(c["author"]), "said": said}
            | {"asked": words.remarks(c["body"]) if said == "changes needed" else []}
            for c in nodes(p["comments"])
            if (
                said := words.review_said(
                    c["body"], program(c["author"]), login(c["author"]) == login(p["author"])
                )
            )
        ],
    }


def small_commit(c):
    checks = []
    for x in nodes((c["statusCheckRollup"] or {}).get("contexts")):
        name, result = x.get("name") or x.get("context"), x.get("conclusion") or x.get("state")
        start, end = x.get("startedAt") or x.get("createdAt"), x.get("completedAt") or x.get("createdAt")
        if name and end and result in ("SUCCESS", "FAILURE", "ERROR", "TIMED_OUT", "STARTUP_FAILURE"):
            checks.append([name, result, start, end])
    names = [a["name"] for a in nodes(c["authors"]) if a["name"]]
    return {
        "sha": c["oid"][:9],
        "at": c["committedDate"],
        "written": c["authoredDate"],  # stays the same when the commit is only moved
        "subject": c["messageHeadline"][:200],
        "names": names,
        "checks": checks,
    }


def small_review(r):
    asked = [k for k in nodes(r["comments"]) if not k["replyTo"] and not words.optional(k["body"])]
    if words.optional(r["body"]):
        asked = []
    return {
        "at": r["submittedAt"],
        "by": login(r["author"]),
        "state": r["state"],
        "said": words.review_said(r["body"], program(r["author"])),
        "text": words.comment(r["body"]),
        "asked": [
            [k["path"], text, words.why(k["body"])] for k in asked if (text := words.comment(k["body"]))
        ]
        or words.remarks(r["body"]),
    }


def small_issue(issue):
    return {key: said for key, said in issue.items() if key != "body"} | {
        "about": words.about(issue.get("body"))
    }


def kept():
    try:
        known = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return known if known.get("form") == FORM else {}


def look():
    """Reads what changed since the last look. The first page is always read, for checks that ended since."""
    repo = repository()
    known = kept()
    if known.get("repo") != repo:
        known = {"repo": repo, "form": FORM, "pulls": {}, "issues": {}}
    watch.first = not known.get("whole")
    for part, query, size, small in (
        ("pulls", PULLS, 20, small_pull),
        ("issues", ISSUES, 100, small_issue),
    ):
        # Until the first reading reached its end, what is known says nothing about what is older.
        whole = known.get("whole", {}).get(part)
        for found in pages(query, repo, size):
            old = known[part]
            news = [n for n in found if old.get(str(n["number"]), {}).get("updated", "") != n["updatedAt"]]
            for node in found:
                old[str(node["number"])] = small(node) | {"updated": node["updatedAt"]}
            if whole and len(news) < len(found):
                break
            known.setdefault("whole", {})[part] = False  # until the pages after this one are read too
            save(known)
        known.setdefault("whole", {})[part] = True
        save(known)
    watch.first = False


def save(known):
    config.DATA.mkdir(parents=True, exist_ok=True)
    part = FILE.with_suffix(".part")
    part.write_text(json.dumps(known, ensure_ascii=False), encoding="utf-8")
    part.replace(FILE)


def keep_looking(stop):
    while not stop.is_set():
        try:
            look()
            watch.problem = ""
        except Trouble as trouble:
            watch.problem = str(trouble)
        except Exception:
            watch.problem = "GitHub could not be read"
            log.exception("GitHub could not be read")
        stop.wait(EVERY)


def switch(on):
    """ "agent-factory github on" writes the setting, after trying whether it will work."""
    file = config.DATA / "settings.json"
    if on:
        if not config.REPO:
            print("First follow one project: agent-factory follow <folder>")
            return 1
        try:
            ask(ISSUES, repo := repository(), 1)
        except Trouble as trouble:
            print(trouble)
            return 1
    said = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    name = said["github"] if isinstance(said.get("github"), str) else said.pop("github_name", None)
    said["github"] = (name or True) if on else False
    if name and not on:
        said["github_name"] = name  # for the next "on"
    config.DATA.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(said, indent=2, ensure_ascii=False), encoding="utf-8")
    if on:
        print(f"Reads pull requests and issues of {repo} from the next start. It never writes to GitHub.")
    else:
        FILE.unlink(missing_ok=True)
        print("GitHub is not read from the next start, and what was read is deleted.")
    return 0
