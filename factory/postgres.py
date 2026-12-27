"""A private PostgreSQL for the dashboard: only this PC can reach it, and it runs only while the dashboard does."""
import os, secrets, subprocess, tempfile
import psycopg
from . import config

HIDDEN = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0), "stdin": subprocess.DEVNULL}
SETTINGS = "\nlisten_addresses = '127.0.0.1'\nunix_socket_directories = ''\nshared_buffers = 64MB\nmax_connections = 20\ntimezone = 'UTC'\n"


def tool(name, *args, check=True):
    # Output goes to a file: the database would keep a pipe open and this would wait for ever.
    with tempfile.TemporaryFile() as out:
        done = subprocess.run([str(config.POSTGRES / name), *map(str, args)], stdout=out, stderr=out, **HIDDEN); out.seek(0); said = out.read().decode(errors="replace")
    if check and done.returncode: raise RuntimeError("%s: %s" % (name, said.strip()[-600:]))
    return done.returncode


def cluster(): return config.CLUSTER / "pg"


def create():
    config.CLUSTER.mkdir(parents=True, exist_ok=True); password = config.CLUSTER / "password"
    if not password.exists(): password.write_text(secrets.token_urlsafe(24))
    tool("initdb", "-D", cluster(), "-U", "factory", "-A", "scram-sha-256", "--pwfile=%s" % password, "-E", "UTF8", "--locale=C")
    with open(cluster() / "postgresql.conf", "a") as f: f.write(SETTINGS)


def start():
    """Returns True if this call started it."""
    if os.environ.get("FACTORY_DATABASE_URL"): return False
    if not list(config.POSTGRES.glob("initdb*")): raise RuntimeError("PostgreSQL was not found in %s. Install version 17 or newer, or set FACTORY_POSTGRES to the folder with initdb." % config.POSTGRES)
    if not (cluster() / "PG_VERSION").exists(): create()
    if tool("pg_ctl", "status", "-D", cluster(), check=False) == 0: started = False
    else: tool("pg_ctl", "start", "-w", "-t", 60, "-D", cluster(), "-l", config.CLUSTER / "postgres.log", "-o", "-p %d" % config.DB_PORT); started = True
    with psycopg.connect(config.database("postgres"), autocommit=True, connect_timeout=10) as db:
        have = {n for n, in db.execute("SELECT datname FROM pg_database")}
        for name in ("factory",):
            if name not in have: db.execute("CREATE DATABASE " + name)
    return started


def stop():
    if not os.environ.get("FACTORY_DATABASE_URL"): tool("pg_ctl", "stop", "-D", cluster(), "-m", "fast", "-w", check=False)
