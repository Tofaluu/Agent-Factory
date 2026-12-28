"""python -m factory demo      the dashboard on a made-up project, to try it without records of your own. Ctrl+C ends it.

The real records are not touched. With "--answers <file>" it writes what the online demo shows, and ends."""

import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

import psycopg

from . import config, demo_answers, postgres
from .demo_data import HOME, REPO, Harbour

PORT = int(os.environ.get("FACTORY_PORT", 8331))
PAGE = "http://127.0.0.1:%d" % PORT


TAKEN = "Port %d is taken. Is the demo running already? Set FACTORY_PORT to use another." % PORT


def run():
    if answers():
        print(TAKEN)
        return 1
    if not os.environ.get("FACTORY_DATABASE_URL") and postgres.must_fetch():
        print("Getting PostgreSQL, once. This can take a minute.", flush=True)
    postgres.start()
    try:
        web = serve()
        try:
            return show(web)
        except KeyboardInterrupt:
            return 0
        finally:
            web.terminate()
            web.wait(20)
    finally:
        postgres.stop()


def serve():
    """The dashboard itself, on the made-up project and a database of its own."""
    with psycopg.connect(config.database("postgres"), autocommit=True) as db:
        db.execute("DROP DATABASE IF EXISTS factory_demo WITH (FORCE)")
        db.execute("CREATE DATABASE factory_demo")
    Harbour().build()
    settings = {
        "FACTORY_REPO": str(REPO),
        "FACTORY_DATA": str(HOME / "data"),
        "FACTORY_CODEX_LOGS": str(HOME / "codex"),
        "FACTORY_CLAUDE_LOGS": str(HOME / "claude"),
        "FACTORY_AGY_LOGS": str(HOME / "agy/brain"),
        "FACTORY_DATABASE_URL": config.database("factory_demo"),
        "FACTORY_PORT": str(PORT),
        "FACTORY_DEMO": "1",
    }
    command = [sys.executable, "-m", "factory", "serve"]
    return subprocess.Popen(command, cwd=config.HERE, env=os.environ | settings)


def show(web):
    while not answers():
        if web.poll() is not None:
            print("The demo could not start. " + TAKEN)
            return 1
        time.sleep(0.3)
    if "--answers" in sys.argv:
        file = Path(sys.argv[sys.argv.index("--answers") + 1])
        demo_answers.collect(PAGE, file)
        print(f"Wrote {file}")
        return 0
    print(f"The demo is at {PAGE}. Press Ctrl+C to end it.", flush=True)
    if "--quiet" not in sys.argv:
        webbrowser.open(PAGE)
    return web.wait()


def answers():
    try:
        urllib.request.urlopen(PAGE + "/api/health", timeout=3).close()
        return True
    except OSError:
        return False
