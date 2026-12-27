"""Where everything is. Each path can be changed with an environment variable."""
import os, shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("FACTORY_DATA", HERE / ".data"))
CODEX_LOGS = Path(os.environ.get("FACTORY_CODEX_LOGS", Path.home() / ".codex/sessions"))
CLAUDE_LOGS = Path(os.environ.get("FACTORY_CLAUDE_LOGS", Path.home() / ".claude/projects"))
CLUSTER = Path(os.environ.get("FACTORY_CLUSTER", DATA))                    # holds the private database and its password
DB_PORT, WEB_PORT = int(os.environ.get("FACTORY_DB_PORT", 8322)), int(os.environ.get("FACTORY_PORT", 8321))
DEMO = "FACTORY_DEMO" in os.environ


def chosen():
    """The one project to follow, or None to follow every project on this PC. "python -m factory follow <folder>" writes the file."""
    said = os.environ.get("FACTORY_REPO") or ((DATA / "project.txt").read_text(encoding="utf-8").strip() if (DATA / "project.txt").exists() else "")
    return Path(said) if said else None


def programs():
    """Where PostgreSQL's programs are: named by the reader, on the PATH, or in one of the usual places, newest version first."""
    if named := os.environ.get("FACTORY_POSTGRES"): return Path(named)
    if (mine := Path.home() / "Tools/postgresql/bin").exists(): return mine
    usual = [p for top, below in ((os.environ.get("ProgramFiles", "/none"), "PostgreSQL/*/bin"), ("/usr/lib/postgresql", "*/bin"), ("/opt/homebrew/opt", "postgresql@*/bin"), ("/usr/local/opt", "postgresql@*/bin")) for p in Path(top).glob(below)]
    version = lambda p: max([int(n) for n in p.parent.name.replace("@", " ").split() if n.isdigit()], default=0)
    if usual: return max(usual, key=version)
    found = shutil.which("initdb"); return Path(found).parent if found else mine


REPO = chosen()
TREES = REPO and REPO.parent / (REPO.name + "-wt")                         # where the worktrees of its tickets are
POSTGRES = programs()


def database(name="factory"):
    if url := os.environ.get("FACTORY_DATABASE_URL"): return url
    return "postgresql://factory:%s@127.0.0.1:%d/%s" % ((CLUSTER / "password").read_text().strip(), DB_PORT, name)
