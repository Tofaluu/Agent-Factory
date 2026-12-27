"""Codex writes helpers for itself, store("poll", `async id => …`), and later only calls eval(load("poll"))(71362). What such a helper runs
stands in its text alone, so that is kept: the names of its scripts, and whether it does nothing but wait."""

import re

from . import activity

STORED = re.compile(
    r"""\bstore\(\s*["'](\w*)["']\s*,\s*(`(?:[^`\\]|\\.)*`|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')""", re.S
)
CHANGED = re.compile(r"""\bstore\(\s*["'](\w*)["']\s*,\s*load\(\s*["'](\w*)["']\s*\)\s*\.""")
USED = re.compile(r"""\beval\(\s*load\(\s*["'](\w*)["']\s*\)""")
SLEEPS = re.compile(r"\bdo\s*\{.{0,900}?\bsleep\b|\bsetTimeout\(\w+,\s*\d{4,}", re.S | re.I)
MANY = 200


def remember(state, given):
    """Keeps the helpers that a call defines. Returns the rest of the call, which is what it does now."""
    if "store(" not in given:
        return given
    known = state.setdefault("helpers", {})
    for name, text in STORED.findall(given):
        waits = activity.WAITS.search(text) or SLEEPS.search(text)
        waits = waits or "write_stdin" in text and "exec_command" not in text
        theirs, also = used(state, text)  # a helper can call others
        known.pop(name, None)
        known[name] = [[n for n in activity.scripts(text) if n] or theirs, bool(waits or also)]
    for name, old in CHANGED.findall(given):  # another one with a few words replaced
        if old in known:
            known[name] = known[old]
    while len(known) > MANY:
        del known[next(iter(known))]
    return STORED.sub("", given)


def used(state, given):
    """What the helpers in a call run, and whether one of them waits."""
    found = [h for name in USED.findall(given) if (h := state.get("helpers", {}).get(name))]
    return list(dict.fromkeys(n for names, _ in found for n in names)), any(waits for _, waits in found)
