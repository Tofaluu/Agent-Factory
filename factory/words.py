"""Turns what agents write into facts. Where the words are not clear, it says so instead of guessing."""

import re


def plain(text):
    text = re.sub(r"\[([^\]]+)\]\((?:<[^>]*>|[^)]*)\)", r"\1", text)  # links keep only their words
    return re.sub(r"\s+", " ", text).replace("**", "").strip()


def answer(text):
    """The reviewer's answer. Some early jobs saved Codex's whole transcript, which quotes entire files; only its last message counts."""
    if "OpenAI Codex v" in text[:200]:
        text = re.split(r"(?m)^codex$", text)[-1].split("\nERROR:")[0].split("\ntokens used")[0]
    return text


SENT_BACK = (
    "changes needed",
    "changes requested",
    "request changes",
    "needs changes",
    "needs work",
    "rejected",
)


def status(text):
    """A ticket's status in the words that this app uses. Others stay as they are."""
    said = text.lower()
    if re.match(r"(completed?|closed|merged|shipped|resolved|finished)\b", said):
        return "done, " + text
    if re.match(r"(cancell?ed|abandoned|dropped|won.?t (?:do|fix)|wontfix)\b", said):
        return "shelved, " + text
    if re.match(r"(blocked\b.*\b(owner|human|decision)|needs (?:a )?(decision|owner|human))\b", said):
        return "blocked: needs owner, " + text if not said.startswith("blocked: needs owner") else text
    return text


def verdict(text):
    for line in text.splitlines():
        line = re.sub(r"^(?:(?:verdict|round \d+)\W+)+", "", line.strip().lower().strip("*`#- "))
        if line in ("", "green", "red"):
            continue
        if line.startswith("skipped"):
            return "skipped"
        if line.startswith(SENT_BACK):
            return "changes needed"
        if re.match(r"approved?\b|technical diff approved\b|lgtm\b|looks good to me\b", line):
            return "approved"
    return "no clear verdict" if text.strip() else None


def bullets(text):
    return re.findall(r"(?ms)^- (.+?)(?=^- |^\s*$|\Z)", text)


def findings(text):
    """(name, summary) of each thing a review asked to be changed."""
    items = bullets(text)
    named = [x for x in items if "finding:" in x[:60]]
    out = []
    for item in named or items:  # where findings have names, other bullets are notes
        name = re.search(r"\[?finding:([\w-]+)\]?", item)
        summary = plain(re.sub(r"\[?finding:[\w-]+\]?", "", item))
        if summary:
            out.append((name and name[1], summary))
    return out


def comment(text):
    """The first sentence of a review comment, without the badges, folded parts and code that review bots put around it."""
    text = re.sub(r"(?s)<!--.*?-->|<details.*?</details>|```.*?```", " ", text)
    text = re.sub(
        r"!\[[^\]]*\]\([^)]*\)|</?(?:sub|sup|img|details|summary|br|b|i|a|p|div|span|h\d)\b[^>]*>", "", text
    )
    text = re.sub(r"(?m)^\s*_[^_\n]+_(?: *\| *_[^_\n]+_)*\s*$", "", text)  # "_Potential issue_ | _Major_"
    lines = [
        plain(re.sub(r"^[\s>#*-]+", "", line)) for line in text.splitlines() if re.search(r"\w{3}", line)
    ]
    first = re.split(r"(?<=[.!?])\s", lines[0])[0] if lines else ""
    first = re.sub(r"^\[P\d\] ", "", first)
    return first if len(first) <= 200 else first[:200].rsplit(" ", 1)[0] + "…"


def same_review(text):
    """What identifies a review, to notice when it is filed twice."""
    whole = plain(re.sub(r"\A\s*(?:green|red)\s*\n", "", text))
    return [plain(x)[:120] for x in bullets(text)] or (
        [whole] if len(whole) > 40 else []
    )  # a bare "approve" identifies nothing


BY = r"\((?P<who>[^(),\n]+)(?:, [^(),\n]+)*?, (?P<day>\d{4}-\d\d-\d\d)[^)\n]*\)"  # (codex-review, 2026-12-26) or (Opus subagent, for claude-review, 2026-12-26)
HEADED = re.compile(
    r"(?mi)^#{2,4} (?!Answer|Worker|Handoff|Commit|Visual|Orchestrator)(?P<before>(?:[\w-]+ ){0,3}?)(?:re-)?review(?: round \d+)? "
    + BY
    + r"(?P<rest>(?!.*handoff).*)$"
)
BOLD = re.compile(
    r"(?mi)^\*\*Review(?: round \d+)? " + BY + r"(?P<rest>(?![^*\n]*handoff)[^*\n]*)\*\*[ \u2014\u2013-]*\s*"
)


def maker(name):
    """Whose agent it is, or None when the name does not say."""
    return next(
        (
            of
            for part, of in (
                ("codex", "codex"),
                ("claude", "claude"),
                ("opus", "claude"),
                ("sonnet", "claude"),
                ("agy", "agy"),
            )
            if part in (name or "").lower()
        ),
        None,
    )


ORDINAL = r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)"


def written_reviews(text):
    """(who, day, words) of each review that is written in a ticket, in order. The verdict may stand in the heading itself.
    "Second and third review" is two reviews; what they found is told together, so it is kept with the first of them."""
    for m in sorted([*HEADED.finditer(text), *BOLD.finditer(text)], key=lambda m: m.start()):
        headed = m.re is HEADED
        body = text[m.end() :]
        end = re.search(r"(?m)^#{2,3} " if headed else r"\n\s*\n", body)
        body = body[: end.start()] if end else body
        said = m["rest"].strip(" :,.")
        if verdict(said) in ("approved", "changes needed"):
            body = said + "\n" + body
        yield m["who"].strip(), m["day"], body
        if headed and re.fullmatch(ORDINAL + " and " + ORDINAL + " ", m["before"], re.I) and verdict(body):
            yield m["who"].strip(), m["day"], verdict(body)


def field(text, name):
    """What a line such as "- **Status:** open" or "status: open" says."""
    found = re.search(rf"\*\*{name}:\*\*[ \t]*([^*\n]+)", text) or re.search(
        rf"(?mi)^[ \t>*-]*{name}\**:\**[ \t]*([^*\n]+)", text
    )
    return found[1].strip() if found else ""


CODE = r"[A-Z]+-?\d{1,3}"
JOIN = r"(?:, *(?:and +)?| +(?:and|through|to) +| *[–-] *)"
HEADING = re.compile(rf"(?m)^#{{2,}} +({CODE}(?:{JOIN}{CODE})*)(?: *[·:]| +—) +(.+)$")
STAND = re.compile(
    r"(?:^stop|[\s.·,(]*(?:\b(?:(?:ready )?for owner review|verified|pending|(?:before )?Q\d+|\d{4}-\d\d-\d\d)\b[\s.)]*)+)$",
    re.I,
)  # how far it is, not what it is


def headings(text):
    """What each piece of work without a ticket is called: "US-02 through US-04 · Night" names US02, US03 and US04. The newest stands first and wins.
    A heading that says only how far the work is names nothing."""
    names = {}
    for m in HEADING.finditer(text):
        name = plain(m[2])
        while name != (name := STAND.sub("", name)):
            pass
        codes = []
        kind = last = None
        for join, other, n in re.findall(f"({JOIN})?([A-Z]+)-?(\\d+)", m[1]):
            if other == kind and join.strip() in ("through", "to", "–", "-"):
                codes += ["%s%0*d" % (kind, len(last), k) for k in range(int(last) + 1, int(n))]
            codes.append(other + n)
            kind, last = other, n
        for code in codes if name else ():
            names.setdefault(code, name)
    return names


def called(folder, names):
    """The name of a folder's work: US04-lamps is US04's, US045 and US04b are not."""
    m = re.match(r"([A-Z]+)-?(\d+)(?=-|$)", folder)
    return m and names.get(m[1] + m[2])


def suites(text):
    """(suite, passed, seconds, reason) of each line of an automatic check."""
    return [
        (suite, good == "PASS", float(sec) if sec else None, why or None)
        for good, suite, why, sec in re.findall(
            r"(?m)^(PASS|FAIL) (tools/\S+)(?: \((.*), ([\d.]+) s\))?", text
        )
    ]


def work_of(agent):
    return "review" if re.search(r"review|check|visual|verify|judge|proof|audit", agent, re.I) else "build"
