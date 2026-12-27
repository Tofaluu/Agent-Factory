"""A PostgreSQL of the tests' own, in .data/test on a free port, so that they need nothing running and can never reach your records."""
import atexit, os, socket, subprocess, sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
started = {}


def url():
    """Starts it the first time. It stops when the tests end."""
    if not started:
        with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if k != "FACTORY_DATABASE_URL"} | {"FACTORY_CLUSTER": str(HOME / ".data/test"), "FACTORY_DB_PORT": str(port)}
        def do(what): subprocess.run([sys.executable, "-c", "from factory import postgres; " + what], cwd=HOME, env=env, check=True)
        do("postgres.stop(); postgres.start()"); atexit.register(do, "postgres.stop()")               # stop first: a test run that was killed leaves one behind
        started["url"] = "postgresql://factory:%s@127.0.0.1:%d/" % ((HOME / ".data/test/password").read_text().strip(), port)
    return started["url"]


def fresh(name):
    """An empty database. Returns its address."""
    import psycopg
    with psycopg.connect(url() + "postgres", autocommit=True) as db: db.execute('DROP DATABASE IF EXISTS "%s" WITH (FORCE)' % name); db.execute('CREATE DATABASE "%s"' % name)
    return url() + name
