"""Where everything is. Each path can be changed with an environment variable."""

import os
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("FACTORY_DATA", HERE / ".data"))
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
CLUSTER = Path(os.environ.get("FACTORY_CLUSTER", DATA))  # holds the private database and its password
DB_PORT, WEB_PORT = int(os.environ.get("FACTORY_DB_PORT", 8322)), int(os.environ.get("FACTORY_PORT", 8321))
DEMO = "FACTORY_DEMO" in os.environ


def chosen():
    """The one project to follow, or None to follow every project on this PC. "python -m factory follow <folder>" writes the file."""
    said = os.environ.get("FACTORY_REPO") or (
        (DATA / "project.txt").read_text(encoding="utf-8").strip() if (DATA / "project.txt").exists() else ""
    )
    return Path(said).absolute() if said else None


REPO = chosen()
TREES = REPO and REPO.parent / (REPO.name + "-wt")  # where the worktrees of its tickets are


def database(name="factory"):
    if url := os.environ.get("FACTORY_DATABASE_URL"):
        return url
    return "postgresql://factory:%s@127.0.0.1:%d/%s" % (
        (CLUSTER / "password").read_text().strip(),
        DB_PORT,
        name,
    )
