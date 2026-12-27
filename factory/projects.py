"""Which project a working folder belongs to, and what to call it."""

import functools
import os
import re
from pathlib import Path

from . import config


def tidy(cwd):
    return cwd.replace("\\", "/").rstrip("/")


def same(cwd):
    return os.path.normcase(tidy(str(cwd))).replace("\\", "/")  # Windows does not tell C:/Shop from c:/shop


# A log may name a link or what it leads to, so both count. Worktrees of the project's tickets are beside it.
FOLLOWED = {config.REPO, config.REPO.resolve()} if config.REPO else set()
BESIDE = {repo.with_name(repo.name + "-wt") for repo in FOLLOWED}


@functools.cache
def real(cwd):
    try:
        return str(Path(cwd).resolve()) if Path(cwd).is_absolute() else cwd
    except (OSError, RuntimeError):
        return cwd


def at_top(cwd):
    """Is it the followed project's own folder, not one inside it?"""
    return any(same(at) == same(repo) for at in (cwd, real(cwd)) for repo in FOLLOWED)


@functools.cache
def ours(cwd, root=None):
    """Does a session in this folder belong to what is followed? The project's own folder, one inside it, or
    one of its worktrees."""
    if config.REPO is None:
        return True
    inside = any(
        (same(at) + "/").startswith(same(top) + "/") for at in (cwd, real(cwd)) for top in FOLLOWED | BESIDE
    )
    return inside or at_top(root or root_of(cwd))


@functools.cache
def root_of(cwd):
    """The project a session worked on: the repository's folder, also from a folder inside it or a worktree."""
    cwd = re.sub(r"/\.claude/worktrees/.*", "", tidy(cwd))
    if not cwd or cwd.endswith(":"):
        return ""  # no folder, or a whole drive
    here = Path(cwd)
    for folder in (here, *here.parents):
        try:
            if root := repository(folder):
                return root.as_posix()
        except OSError:
            break
    return cwd


def repository(folder):
    """The repository that begins in this folder, or that this folder is a worktree of."""
    main = folder.with_name(folder.name.removesuffix("-wt")) if folder.name.endswith("-wt") else None
    if main and (main / ".git").exists():
        return main  # maybe the worktree itself was removed since
    git = folder / ".git"
    if git.is_dir():
        return folder
    if not git.is_file():
        return None
    worktree = re.search(
        r"gitdir: (.+)[\\/]worktrees[\\/]", git.read_text(encoding="utf-8", errors="replace")
    )
    if not worktree:
        return folder
    store = Path(os.path.normpath(folder / worktree[1]))
    return (
        store.parent if store.name in (".git", ".bare") else store.with_name(store.name.removesuffix(".git"))
    )


def called(roots):
    """A name for each project: its folder's, with the folders above it as far as two would be called the same."""
    parts = {same(root): root.split("/") for root in roots}
    names = {}
    for key, mine in parts.items():
        others = [theirs for other, theirs in parts.items() if other != key]
        for n in range(1, len(mine) + 1):
            name = "/".join(mine[-n:])
            if not any(same("/".join(theirs[-n:])) == same(name) for theirs in others):
                break
        names[key] = name or "Unknown folder"
    return {root: names[same(root)] for root in roots}


def inside_tree(cwd):
    return bool(config.TREES) and "/" + config.TREES.name + "/" in cwd


def ticket_in(cwd):
    """The ticket whose worktree this folder is in."""
    found = config.TREES and re.search(re.escape(config.TREES.name) + r"[\\/]([A-Z]+-\d+)(?:[\\/]|$)", cwd)
    return found[1] if found else None
