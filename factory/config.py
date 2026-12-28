"""Where everything is. Each path can be changed with an environment variable."""

import json
import os
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
HERE = PACKAGE.parent  # the folder to start "python -m factory" in


def own_folder():
    """Where the database and the reader's notes go: beside the code in a checkout, otherwise in the user's own place."""
    if (HERE / "pyproject.toml").exists():
        return HERE / ".data"
    home = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(home) / "agent-factory"


DATA = Path(os.environ.get("FACTORY_DATA", own_folder()))
CODEX_LOGS = Path(
    os.environ.get(
        "FACTORY_CODEX_LOGS", Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "sessions"
    )
)
CLAUDE_LOGS = Path(
    os.environ.get(
        "FACTORY_CLAUDE_LOGS", Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects"
    )
)
AGY_LOGS = Path(os.environ.get("FACTORY_AGY_LOGS", Path.home() / ".gemini/antigravity-cli/brain"))
CLUSTER = Path(os.environ.get("FACTORY_CLUSTER", DATA))  # holds the private database and its password
DB_PORT, WEB_PORT = int(os.environ.get("FACTORY_DB_PORT", 8322)), int(os.environ.get("FACTORY_PORT", 8321))
NAMES = {"codex": "Codex", "claude": "Claude", "agy": "Antigravity"}  # the tools whose logs are read
DEMO = "FACTORY_DEMO" in os.environ


def chosen():
    """The one project to follow, or None to follow every project on this PC. "python -m factory follow <folder>" writes the file."""
    said = os.environ.get("FACTORY_REPO") or (
        (DATA / "project.txt").read_text(encoding="utf-8").strip() if (DATA / "project.txt").exists() else ""
    )
    return Path(said).absolute() if said else None


def arranged():
    """How the followed project keeps its records. A file settings.json in the data folder changes any of these."""
    usual = {
        "tickets": "docs/tickets",  # Markdown files such as C-012-title.md
        "jobs": "Saved/agent_jobs",  # a folder for each run of an agent on a ticket
        "reviews": "Saved/agent_reviews",
        "notes": "STATE.md",
        "worktrees": "../{project}-wt",  # a folder for each ticket under way
        "launchers": [],  # scripts of your own that start agents
        "prices": {},  # dollars for a million tokens of other models, see prices.json for the order
        "github": False,  # true, or "owner/name": also read its pull requests and issues, see github.py
    }
    file = DATA / "settings.json"
    try:
        return usual | (json.loads(file.read_text(encoding="utf-8")) if file.exists() else {})
    except ValueError as error:
        raise RuntimeError(f"{file} is not valid JSON: {error}") from error


def trees_of(repo):
    """Where the worktrees of a project's tickets are."""
    return Path(os.path.normpath(repo / PLACES["worktrees"].replace("{project}", repo.name)))


REPO = chosen()
PLACES = arranged()
TREES = REPO and trees_of(REPO)


ME = "factory-%d" % os.getpid()  # so that the database can tell its programs apart


def database(name="factory"):
    if url := os.environ.get("FACTORY_DATABASE_URL"):
        return url
    return "postgresql://factory:%s@127.0.0.1:%d/%s?application_name=%s" % (
        (CLUSTER / "password").read_text().strip(),
        DB_PORT,
        name,
        ME,
    )
