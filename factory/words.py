"""Turns what agents write into facts. Where the words are not clear, it says so instead of guessing."""
import re


def plain(text):
    text = re.sub(r"\[([^\]]+)\]\((?:<[^>]*>|[^)]*)\)", r"\1", text)      # links keep only their words
    return re.sub(r"\s+", " ", text).replace("**", "").strip()


def answer(text):
    """The reviewer's answer. Some early jobs saved Codex's whole transcript, which quotes entire files; only its last message counts."""
    if "OpenAI Codex v" in text[:200]: text = re.split(r"(?m)^codex$", text)[-1].split("\nERROR:")[0].split("\ntokens used")[0]
    return text


def verdict(text):
    for line in text.splitlines():
        line = re.sub(r"^(?:(?:verdict|round \d+)\W+)+", "", line.strip().lower().strip("*`#- "))
        if line in ("", "green", "red"): continue
        if line.startswith("skipped"): return "skipped"
        if line.startswith("changes needed"): return "changes needed"
        if re.match(r"approved?\b|technical diff approved\b", line): return "approved"
    return "no clear verdict" if text.strip() else None


def bullets(text):
    return re.findall(r"(?ms)^- (.+?)(?=^- |^\s*$|\Z)", text)


def findings(text):
    """(name, summary) of each thing a review asked to be changed."""
    items = bullets(text); named = [x for x in items if "finding:" in x[:60]]
    out = []
    for item in named or items:                                           # where findings have names, other bullets are notes
        name = re.search(r"\[?finding:([\w-]+)\]?", item); summary = plain(re.sub(r"\[?finding:[\w-]+\]?", "", item))
        if summary: out.append((name and name[1], summary))
    return out


def same_review(text):
    """What identifies a review, to notice when it is filed twice."""
    whole = plain(re.sub(r"\A\s*(?:green|red)\s*\n", "", text))
    return [plain(x)[:120] for x in bullets(text)] or ([whole] if len(whole) > 40 else [])       # a bare "approve" identifies nothing


REVIEW = re.compile(r"(?m)^(?:#{2,4} (?!Answer|Worker|Handoff|Commit|Visual|Orchestrator)(?:[\w-]+ ){0,3}?(?:re-)?review(?: round \d+)? \((?P<who>[\w-]+), (?P<day>\d{4}-\d\d-\d\d)[^)\n]*\)"
                    r"(?!.*handoff).*$|\*\*Review \((?P<who2>[\w-]+), (?P<day2>\d{4}-\d\d-\d\d)\)\*\*)", re.I)


def written_reviews(text):
    """(who, day, words) of each review that is written in a ticket, in order."""
    for m in REVIEW.finditer(text):
        body = text[m.end():]; end = re.search(r"(?m)^#{2,3} ", body) if m["who"] else re.search(r"\n\s*\n", body)
        yield m["who"] or m["who2"], m["day"] or m["day2"], body[:end.start()] if end else body


def field(text, name):
    return (re.search(r"\*\*%s:\*\*[ \t]*([^*\n]+)" % name, text) or [0, ""])[1].strip()


CODE = r"[A-Z]+-?\d{1,3}"; JOIN = r"(?:, *(?:and +)?| +(?:and|through|to) +| *[–-] *)"
HEADING = re.compile(r"(?m)^#{2,} +(%s(?:%s%s)*)(?: *[·:]| +—) +(.+)$" % (CODE, JOIN, CODE))
STAND = re.compile(r"(?:^stop|[\s.·,(]*(?:\b(?:(?:ready )?for owner review|verified|pending|(?:before )?Q\d+|\d{4}-\d\d-\d\d)\b[\s.)]*)+)$", re.I)          # how far it is, not what it is


def headings(text):
    """What each piece of work without a ticket is called: "US-02 through US-04 · Night" names US02, US03 and US04. The newest stands first and wins.
    A heading that says only how far the work is names nothing."""
    names = {}
    for m in HEADING.finditer(text):
        name = plain(m[2])
        while name != (name := STAND.sub("", name)): pass
        codes = []; kind = last = None
        for join, other, n in re.findall("(%s)?([A-Z]+)-?(\\d+)" % JOIN, m[1]):
            if other == kind and join.strip() in ("through", "to", "–", "-"): codes += ["%s%0*d" % (kind, len(last), k) for k in range(int(last) + 1, int(n))]
            codes.append(other + n); kind, last = other, n
        for code in codes if name else (): names.setdefault(code, name)
    return names


def called(folder, names):
    """The name of a folder's work: US04-lamps is US04's, US045 and US04b are not."""
    m = re.match(r"([A-Z]+)-?(\d+)(?=-|$)", folder); return m and names.get(m[1] + m[2])


def suites(text):
    """(suite, passed, seconds, reason) of each line of an automatic check."""
    return [(suite, good == "PASS", float(sec) if sec else None, why or None)
            for good, suite, why, sec in re.findall(r"(?m)^(PASS|FAIL) (tools/\S+)(?: \((.*), ([\d.]+) s\))?", text)]


def work_of(agent):
    return "review" if re.search(r"review|check|visual|verify|judge|proof|audit", agent, re.I) else "build"
