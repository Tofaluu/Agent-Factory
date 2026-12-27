"""A private PostgreSQL for the dashboard: only this PC can reach it, and it runs only while the dashboard does."""

import functools
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

import psycopg

from . import config

HIDDEN = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0), "stdin": subprocess.DEVNULL}
SETTINGS = "\nlisten_addresses = '127.0.0.1'\nunix_socket_directories = ''\nshared_buffers = 64MB\nmax_connections = 20\ntimezone = 'UTC'\n"


@functools.cache
def programs():
    """Where PostgreSQL's programs are: named by the reader, or the first that is new enough of those in ~/Tools, on the PATH and in the usual places."""
    named, found = os.environ.get("FACTORY_POSTGRES"), shutil.which("initdb")
    made = cluster() / "PG_VERSION"
    made = int(made.read_text()) if made.exists() else None
    usual = [
        p
        for top, below in (
            (os.environ.get("ProgramFiles", "/none"), "PostgreSQL/*/bin"),
            ("/usr/lib/postgresql", "*/bin"),
            ("/opt/homebrew/opt", "postgresql@*/bin"),
            ("/usr/local/opt", "postgresql@*/bin"),
        )
        for p in Path(top).glob(below)
    ]
    places = (
        [Path(named)]
        if named
        else [
            Path.home() / "Tools/postgresql/bin",
            *([Path(found).parent] if found else []),
            *sorted(usual, key=lambda p: -int((re.search(r"\d+", p.parent.name) or [0])[0])),
        ]
    )
    old = []
    for place in places:
        if not list(place.glob("initdb*")):
            continue
        try:
            version = int(
                re.search(
                    r"\) (\d+)",
                    subprocess.run(
                        [str(place / "initdb"), "--version"], capture_output=True, text=True, **HIDDEN
                    ).stdout,
                )[1]
            )
        except (OSError, TypeError):
            continue  # cannot be run
        if version == made or not made and version >= 17:
            return place
        old.append("%d in %s" % (version, place))
    raise RuntimeError(
        "PostgreSQL {} was not found{}. Install it, or set FACTORY_POSTGRES to the folder with initdb.".format(
            made or "17 or newer", ", only " + ", ".join(old) if old else ""
        )
    )


def tool(name, *args, check=True):
    # Output goes to a file: the database would keep a pipe open and this would wait for ever.
    with tempfile.TemporaryFile() as out:
        done = subprocess.run([str(programs() / name), *map(str, args)], stdout=out, stderr=out, **HIDDEN)
        out.seek(0)
        said = out.read().decode(errors="replace")
    if check and done.returncode:
        raise RuntimeError(f"{name}: {said.strip()[-600:]}")
    return done.returncode


def cluster():
    return config.CLUSTER / "pg"


def create():
    config.CLUSTER.mkdir(parents=True, exist_ok=True)
    password = config.CLUSTER / "password"
    if not password.exists():
        password.write_text(secrets.token_urlsafe(24))
    tool(
        "initdb",
        "-D",
        cluster(),
        "-U",
        "factory",
        "-A",
        "scram-sha-256",
        f"--pwfile={password}",
        "-E",
        "UTF8",
        "--locale=C",
    )
    with open(cluster() / "postgresql.conf", "a") as f:
        f.write(SETTINGS)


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
    ):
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
                db.execute("CREATE DATABASE " + name)
    return started


def stop():
    if not os.environ.get("FACTORY_DATABASE_URL") and (cluster() / "postmaster.pid").exists():
        tool("pg_ctl", "stop", "-D", cluster(), "-m", "fast", "-w", check=False)
