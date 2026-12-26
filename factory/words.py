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
        line = line.strip().lower().strip("*`#- ")
        if line in ("", "green", "red"): continue
        if line.startswith("skipped"): return "skipped"
        if line.startswith("changes needed"): return "changes needed"
        if re.match(r"approved?\b", line): return "approved"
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
    return [plain(x)[:120] for x in bullets(text)]


def field(text, name):
    return (re.search(r"\*\*%s:\*\*[ \t]*([^*\n]+)" % name, text) or [0, ""])[1].strip()


def suites(text):
    """(suite, passed, seconds, reason) of each line of an automatic check."""
    return [(suite, good == "PASS", float(sec) if sec else None, why or None)
            for good, suite, why, sec in re.findall(r"(?m)^(PASS|FAIL) (tools/\S+)(?: \((.*), ([\d.]+) s\))?", text)]


def work_of(agent):
    return "review" if re.search(r"review|check|visual|verify|judge|proof|audit", agent) else "build"
