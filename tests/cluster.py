"""A PostgreSQL of the tests' own, in .data/test-<port> on a free port, so that they need nothing running, can never reach your records and
two runs at once do not meet."""

import atexit
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
started = {}


def do(what, home, port=0):
    env = {k: v for k, v in os.environ.items() if k != "FACTORY_DATABASE_URL"} | {
        "FACTORY_CLUSTER": str(home),
        "FACTORY_DB_PORT": str(port),
    }
    subprocess.run(
        [sys.executable, "-c", "from factory import postgres; " + what], cwd=HOME, env=env, check=True
    )


def port_of(home):
    return int(home.name.split("-")[-1])


def remove(home):
    do("postgres.stop(True)", home, port_of(home))
    shutil.rmtree(home, ignore_errors=True)


def url():
    """Starts it the first time. It stops when the tests end."""
    if not started:
        for old in (HOME / ".data").glob("test-*"):
            if time.time() - old.stat().st_mtime > 3600:
                remove(old)  # left behind by a run that was killed
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        home = HOME / ".data" / ("test-%d" % port)
        atexit.register(remove, home)
        do("postgres.start()", home, port)
        started["url"] = "postgresql://factory:%s@127.0.0.1:%d/" % (
            (home / "password").read_text().strip(),
            port,
        )
    return started["url"]


def fresh(name):
    """An empty database. Returns its address."""
    import psycopg

    with psycopg.connect(url() + "postgres", autocommit=True) as db:
        db.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        db.execute(f'CREATE DATABASE "{name}"')
    return url() + name
