"""A private PostgreSQL for the dashboard: only this PC can reach it, and it runs only while the dashboard does."""

import contextlib
import functools
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import psycopg

from . import config, fetched

HIDDEN = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0), "stdin": subprocess.DEVNULL}
SETTINGS = "\nlisten_addresses = '127.0.0.1'\nunix_socket_directories = ''\nshared_buffers = 64MB\nmax_connections = 20\ntimezone = 'UTC'\n"


OLDEST = 17


def programs():
    """The folder with PostgreSQL's programs."""
    return found_here() or fetched.programs()


def must_fetch():
    return not found_here() and not fetched.here()


@functools.cache
def found_here():
    """Named by the reader, or the first good one on this PC. None: it has to be fetched."""
    named = os.environ.get("FACTORY_POSTGRES")
    made = cluster() / "PG_VERSION"
    needed = int(made.read_text()) if made.exists() else None  # only that version can read the database
    others = []
    for place in [] if named == "fetch" else [Path(named)] if named else usual_places():
        version = version_of(place)
        if version and (version == needed or not needed and version >= OLDEST):
            return place
        if version:
            others.append("%d in %s" % (version, place))
    if named in (None, "", "fetch") and needed in (None, fetched.VERSION) and fetched.possible():
        return None
    raise RuntimeError(
        "PostgreSQL {} was not found{}. Install it, or set FACTORY_POSTGRES to the folder with initdb.".format(
            needed or f"{OLDEST} or newer", ", only " + ", ".join(others) if others else ""
        )
    )


def usual_places():
    """~/Tools, the PATH, and where installers put it, the newest first."""
    installed = [
        path
        for top, below in (
            (os.environ.get("ProgramFiles", "/none"), "PostgreSQL/*/bin"),
            ("/usr/lib/postgresql", "*/bin"),
            ("/opt/homebrew/opt", "postgresql@*/bin"),
            ("/usr/local/opt", "postgresql@*/bin"),
        )
        for path in Path(top).glob(below)
    ]
    installed.sort(key=lambda path: -int((re.search(r"\d+", path.parent.name) or [0])[0]))
    on_path = shutil.which("initdb")
    return [
        Path.home() / "Tools/postgresql/bin",
        *([Path(on_path).parent] if on_path else []),
        *installed,
    ]


def version_of(place):
    """The main version of the programs in a folder, or None when there are none that run."""
    if not list(place.glob("initdb*")):
        return None
    try:
        done = subprocess.run([str(place / "initdb"), "--version"], capture_output=True, text=True, **HIDDEN)
    except OSError:
        return None
    said = re.search(r"\) (\d+)", done.stdout)
    return int(said[1]) if said else None


def tool(name, *args, check=True):
    # Output goes to a file: the database would keep a pipe open and this would wait for ever.
    with tempfile.TemporaryFile() as out:
        done = subprocess.run([str(programs() / name), *map(str, args)], stdout=out, stderr=out, **HIDDEN)
        out.seek(0)
        said = out.read().decode(errors="replace")
    if check and done.returncode:
        raise RuntimeError(
            f"{name}: {said.strip()[-600:] or f'ended with code {done.returncode:#x} and no message'}"
        )
    return done.returncode


def cluster():
    return config.CLUSTER / "pg"


def create():
    config.CLUSTER.mkdir(parents=True, exist_ok=True)
    password = config.CLUSTER / "password"
    with contextlib.suppress(FileExistsError), open(password, "x") as f:
        f.write(secrets.token_urlsafe(24))
    new = config.CLUSTER / f"pg-{os.getpid()}"  # gets its name when it is complete
    shutil.rmtree(new, ignore_errors=True)
    tool(
        "initdb",
        "-D",
        new,
        "-U",
        "factory",
        "-A",
        "scram-sha-256",
        f"--pwfile={password}",
        "-E",
        "UTF8",
        "--locale=C",
    )
    with open(new / "postgresql.conf", "a") as f:
        f.write(SETTINGS)
    try:
        new.rename(cluster())
    except OSError:
        shutil.rmtree(new, ignore_errors=True)
        if not cluster().exists():
            raise  # otherwise another start was faster


def start():
    """Returns True if this call started it."""
    if os.environ.get("FACTORY_DATABASE_URL"):
        return False
    if not (cluster() / "PG_VERSION").exists():
        create()
    if tool("pg_ctl", "status", "-D", cluster(), check=False) == 0:
        started = False
    elif tool(
        "pg_ctl",
        "start",
        "-w",
        "-t",
        60,
        "-D",
        cluster(),
        "-l",
        config.CLUSTER / "postgres.log",
        "-o",
        "-p %d" % config.DB_PORT,
        check=False,
    ) and tool("pg_ctl", "status", "-D", cluster(), check=False):  # unless another start was faster
        raise RuntimeError(
            "The database did not start. Another program may use port %d: set FACTORY_DB_PORT to a free one. Its own log is %s"
            % (config.DB_PORT, config.CLUSTER / "postgres.log")
        )
    else:
        started = True
    with psycopg.connect(config.database("postgres"), autocommit=True, connect_timeout=10) as db:
        have = {n for (n,) in db.execute("SELECT datname FROM pg_database")}
        for name in ("factory",):
            if name not in have:
                with contextlib.suppress(psycopg.errors.DuplicateDatabase, psycopg.errors.UniqueViolation):
                    db.execute("CREATE DATABASE " + name)
    return started


LOOKING = "factory-looking"  # who only asks whether somebody is there does not count


def in_use(besides=config.ME):
    """Whether another copy is at work in it: the demo and the real dashboard share one PostgreSQL."""
    try:
        with psycopg.connect(config.database("postgres"), connect_timeout=5, application_name=LOOKING) as db:
            others = "SELECT 1 FROM pg_stat_activity WHERE backend_type = 'client backend' AND application_name NOT IN (%s, %s, %s) LIMIT 1"
            return bool(db.execute(others, [config.ME, besides, LOOKING]).fetchone())
    except psycopg.OperationalError:
        return False


def stop(force=False):
    """The last one to leave turns it off."""
    if os.environ.get("FACTORY_DATABASE_URL") or not (cluster() / "postmaster.pid").exists():
        return
    for _ in range(5):  # a program that just ended can still be listed for a moment
        if force or not in_use():
            break
        time.sleep(0.2)
    else:
        return
    if (cluster() / "postmaster.pid").exists():
        tool("pg_ctl", "stop", "-D", cluster(), "-m", "fast", "-w", check=False)
