"""Where everything is. Each path can be changed with an environment variable."""
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("FACTORY_DATA", HERE / ".data"))
REPO = Path(os.environ.get("FACTORY_REPO", Path.home() / "Documents/Unreal Projects/CampusHD2D"))
TREES = REPO.parent / (REPO.name + "-wt")
CODEX_LOGS = Path(os.environ.get("FACTORY_CODEX_LOGS", Path.home() / ".codex/sessions"))
CLAUDE_LOGS = Path(os.environ.get("FACTORY_CLAUDE_LOGS", Path.home() / ".claude/projects"))
POSTGRES = Path(os.environ.get("FACTORY_POSTGRES", Path.home() / "Tools/postgresql/bin"))
DB_PORT, WEB_PORT = 8322, int(os.environ.get("FACTORY_PORT", 8321))
DEMO = "FACTORY_DEMO" in os.environ


def database(name="factory"):
    if url := os.environ.get("FACTORY_DATABASE_URL"): return url
    return "postgresql://factory:%s@127.0.0.1:%d/%s" % ((DATA / "password").read_text().strip(), DB_PORT, name)
