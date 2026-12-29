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
    head = said.partition("(")[0]  # "needs orchestrator (the owner said ...)" waits for no owner
    if not re.search(r"\w\W+\w", head):
        head = said
    if re.match(r"(completed?|closed|merged|shipped|resolved|finished)\b", said):
        return "done, " + text
    if re.match(r"(cancell?ed|abandoned|dropped|won.?t (?:do|fix)|wontfix)\b", said):
        return "shelved, " + text
    if re.match(r"(blocked\b.*\b(owner|human|decision)|needs (?:a )?(decision|owner|human))\b", head):
        return "blocked: needs owner, " + text if not said.startswith("blocked: needs owner") else text
    return text


STANDS_STILL = re.compile(
    r"(?i)(?:blocked|needs|waiting|waits|on hold|paused|shelved|superseded|cancell?ed|abandoned|dropped)\b"
)


def waits(text):
    """What a ticket that stands still says about it: the words in brackets after its status, or what follows it."""
    if not STANDS_STILL.match(text):
        return None
    start = text.find("(")
    if start < 0:
        rest = re.sub(r"(?i)^(?:(?:on )?(?!needs)\w+\W*)?(?:needs (?:a |an |the )?\w+\W*)?", "", text)
        return plain(rest) or None
    depth = 0
    for end in range(start, len(text)):
        depth += {"(": 1, ")": -1}.get(text[end], 0)
        if not depth:
            break
    return plain(text[start + 1 : end if not depth else None]) or None


GOAL = re.compile(
    r"(?mi)^#{1,6} *(?:\d+[.)] *)?(?:intention|goal|summary|description|purpose|overview|objective|problem|context|background|motivation|about|what|why|tl;?dr)\b[^\n]*$"
)


FIELD = re.compile(
    r"\s*(?:#|\||[-*>\s]*(?:\*\*[A-Z][\w ]{1,20}(?::\*\*|\*\*:)|(?i:status|assigned|reviewer|kind|priority|depends on):\s))"
)  # a heading, a table or a line such as "- **Status:** open", which say nothing about the goal


SIGNED = re.compile(
    r"(?i)\W*(?:this [\w ]{2,20} (?:was|is) )?(?:posted|generated|opened|created|written|authored) (?:by|with|using)\b"
)  # who wrote it, not what it is for


def about(text):
    """What a ticket or pull request is for, in its own words: the first paragraph of its goal, or else its first paragraph."""
    text = re.sub(
        r"(?s)\A---\n.*?\n---\n|<!--.*?-->|```.*?```|<[^>\n]+>|!\[[^\]]*\]\([^)]*\)", "", text or ""
    )
    m = GOAL.search(text)
    for part in re.split(r"\n\s*\n", text[m.end() :] if m else text):
        lines = [
            re.sub(r"^\s*(?:>|[-*+]|\d+[.)])\s+(?:\[[ xX]\] )?", "", line)
            for line in part.splitlines()
            if not FIELD.match(line)
        ]
        said = re.sub(
            r"(?<![\w*])\*(?=\S)([^*]+)(?<=\S)\*(?![\w*])", r"\1", plain(" ".join(lines))
        )  # in italics
        if len(re.findall(r"\w+", said)) > 3 and not SIGNED.match(said):
            return shorter(said, 360)
    return None


def shorter(text, most):
    """Cut after a sentence where one ends in time, or else between two words."""
    if len(text) <= most:
        return text
    ends = [m.end() for m in re.finditer(r"[.!?](?= )", text[:most])]
    return text[: ends[-1]] if ends and ends[-1] > most / 3 else text[:most].rsplit(" ", 1)[0] + "…"


def verdict(text):
    for line in text.splitlines():
        line = re.sub(r"^(?:(?:verdict|round \d+)\W+)+", "", line.strip().lower().strip("*`#- "))
        if line in ("", "green", "red"):
            continue
        if line.startswith("skipped"):
            return "skipped"
        if line.startswith(SENT_BACK):
            return "changes needed"
        if re.match(r"(?:i )?approved?\b|technical diff approved\b|lgtm\b|looks good to me\b", line):
            return "approved"
    return "no clear verdict" if text.strip() else None


COUNTED = r"(?:findings?|issues?|problems?|bugs?|concerns?|comments?|suggestions?)\b"
NOT_DONE = re.compile(
    r"\b(?:couldn.t run|could not run|unable to|didn.t review|did not review|not reviewed|review(?:s)? (?:was |were )?(?:skipped|paused|failed)"
    r"|usage limits?|limit reached|trial has ended|shows the latest [\w ]*activity|excluded|does not receive|running|in progress|closed automatically|automatically closed|auto-closed|reviewer.s guide)\b"
)
CLEAN = re.compile(
    r"\b(?:no|0|zero|without) (?:[\w-]+ ){0,3}(?:findings?|issues|problems|bugs|concerns|comments|suggestions)\b|\bno issue (?:was )?found\b|\bnothing (?:is )?blocking\b|\b(?:didn.t|did not) find any\b"
    r"|\blooks? (?:good|great)\b|\blgtm\b|\bcomments posted: 0\b|\bapproval recommended\b|\bsafe to merge\b|^\W*approved?\b|\bauto-approve\b|\bchanges approved\b|\bready to merge\b"
)
ASKS = re.compile(
    r"\b[1-9]\d* (?:[\w-]+ ){0,3}"
    + COUNTED
    + r"|\b(?:changes?|fix(?:es)?) (?:\w+ )?(?:needed|required|requested|necessary)\b"
    r"|\b(?:requires?|needs?|must|requests?|requesting) (?:\w+ )?(?:changes?|fix(?:es|ed)?|work)\b|\brejected\b|\bcomments posted: [1-9]"
    r"|\b(?:not|isn.t) (?:yet )?(?:safe|ready) to merge\b|\bnot approved\b|\bnot merged\b|\bfix\b.{0,80}\bbefore merg|\b(?:do not|don.t) merge\b"
)
OUT_OF = re.compile(r"\bscore\W+(\d)\s*/\s*5\b")


def review_said(text, by_program, by_author=False):
    """The result of a review that was written as free text on GitHub; None when it is no review, or was not done.
    A review whose words are not understood is "no clear verdict", never dropped, so that the page can count it.
    by_program: a program wrote it. A person's words count only under "Verdict" or a heading with "review", and those of
    the author, who mostly answers a review, only under "Verdict"."""
    text = re.sub(r"(?s)<!--.*?-->|```.*?```", " ", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>", " ", text).replace("’", "'")
    title = re.match(r"\W*(?:#|\*\*)", text)
    lines = [re.sub(r"[*_`]", "", plain(x)).lower().strip("#>- ") for x in text.splitlines()]
    lines = [x for x in lines if re.search(r"[a-z]{3}", x) and x != "stale comment"]
    if not lines:
        return None
    verdicts = [m[1] for x in lines if (m := re.match(r"\W*verdict\W+(.+)", x))]
    headed = re.search(r"\breview\b", lines[0]) and len(lines[0]) < 80 and (title or by_program)
    if not verdicts and (by_author or lines[0].startswith("@")):
        return None  # an answer, or an order to a review bot
    if not verdicts and any(NOT_DONE.search(x) for x in lines[:3]):
        return None
    if not (verdicts or headed or by_program):
        return said if (said := verdict("\n".join(lines[:2]))) in ("approved", "changes needed") else None
    for line in verdicts or lines[:8]:
        if (m := OUT_OF.search(line)) and m[1] != "4":  # with 4 of 5, the words after it decide
            return "approved" if m[1] == "5" else "changes needed"
        for sentence in re.split(r"(?<=[.!?;]) ", line):
            if re.match(r"if\b(?! merged)", sentence):
                continue  # what would be, not what is
            asks, clean = ASKS.search(sentence), CLEAN.search(sentence)
            if asks or clean:
                return "changes needed" if asks else "approved"
    return "no clear verdict" if verdicts or headed else None


def optional(text):
    """A remark that needs no answer, or a review that says so of all its remarks."""
    return bool(
        re.search(r"(?i)\bnothing (?:is )?blocking\b|^\W*\(?(?:optional|nit(?:pick)?)\b", (text or "")[:300])
    )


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


PLACED = re.compile(
    r"^\s*(?:[-*]|\d+[.)]) +[^\w`]*`?([\w./@-]+\.[a-zA-Z]\w{0,7}):\d+[-–\d]*`?[*:\s—-]*(.*)$", re.M
)


NO_TEST = re.compile(
    r"\b(?:no|missing|lacks?|without|add|needs?) (?:[\w-]+ ){0,3}(?:tests?|coverage)\b|\buntested\b", re.I
)
A_BUG = re.compile(r"Potential issue|\bP[0-2]\b|\b(?:critical|high|medium)[ -]severity|\bbug\b|\bcrash", re.I)


def why(text):
    """The reason that a remark on GitHub gives itself: by the mark that a review bot puts on it, or by plain words."""
    return "missing_test" if NO_TEST.search(comment(text)) else "bug" if A_BUG.search(text[:300]) else None


def remarks(text):
    """[file, first sentence, reason] of each point in a review that names a line: "- `src/lamp.py:12`: The lamp stays on."."""
    return [[path, said, why(rest)] for path, rest in PLACED.findall(text) if (said := comment(rest))]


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
HEADING = re.compile(rf"(?m)^#{{2,}} +({CODE}(?:{JOIN}{CODE})*)(?: *[·:]| +[—–-]) +(.+)$")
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
