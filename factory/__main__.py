"""agent-factory, or in a checkout: python -m factory

python -m factory           starts the dashboard if it is not running, then opens it
python -m factory stop      stops it, database included
python -m factory demo      shows a made-up project instead of yours
python -m factory follow <folder>   follows one project; "follow all" goes back to every project on this PC
python -m factory github on   also reads the followed project's pull requests and issues; "github off" ends that
python -m factory serve     what the first one starts in the background"""

import ctypes
import errno
import json
import logging
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from . import config, postgres

TAKEN, REFUSED = 3, 4
HOME = "http://127.0.0.1:%d" % config.WEB_PORT


def answers():
    try:
        with urllib.request.urlopen(HOME + "/api/health", timeout=3) as r:
            return json.load(r).get("app") == "agent-factory"
    except (OSError, ValueError):
        return False


def serve():
    door = socket.socket()
    if sys.platform != "win32":
        door.setsockopt(
            socket.SOL_SOCKET, socket.SO_REUSEADDR, 1
        )  # there a port stays taken for a minute after a stop; on Windows this would let two programs share it
    try:
        door.bind(
            ("127.0.0.1", config.WEB_PORT)
        )  # first, so a second copy ends here and touches neither the log nor the database
    except OSError as e:
        return TAKEN if e.errno in (errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", 0)) else REFUSED
    config.DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=config.DATA / "dashboard.log",
        filemode="w",
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    try:
        import uvicorn

        postgres.start()
        from . import server

        web = uvicorn.Server(uvicorn.Config(server.app, log_config=None, timeout_graceful_shutdown=5))
        server.server.quit = lambda: setattr(web, "should_exit", True)
        web.run(sockets=[door])
    except Exception:
        logging.exception("the dashboard stopped")
        return 1
    finally:
        postgres.stop()
    return 0


def somebody_else():
    """Another program answers at this port. A copy of this app that is still starting does not answer at all."""
    try:
        socket.create_connection(("127.0.0.1", config.WEB_PORT), 2).close()
        return not answers()
    except OSError:
        return False


def reason():
    try:
        return next(
            line
            for line in reversed(
                (config.DATA / "dashboard.log").read_text(encoding="utf-8", errors="replace").splitlines()
            )
            if line.strip()
        ).removeprefix("RuntimeError: ")
    except (OSError, StopIteration):
        return "It left no log."


def tell(text):
    if sys.stdout is None and sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(0, text, "Agent factory", 0x10)
    else:
        print(text)


def start():
    if not answers():
        background = subprocess.Popen(
            [sys.executable, "-m", "factory", "serve"],
            cwd=config.HERE,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        until = time.time() + 90
        if fetches():
            print("Getting PostgreSQL, once. This can take a minute.", flush=True)
            until += 600
        while not answers():
            if background.poll() == REFUSED:
                tell("The system does not allow port %d. Set FACTORY_PORT to another one." % config.WEB_PORT)
                return 1
            if background.poll() == TAKEN and somebody_else():
                tell("Another program uses port %d. Set FACTORY_PORT to a free one." % config.WEB_PORT)
                return 1
            if (
                background.poll() not in (None, TAKEN) or time.time() > until
            ):  # taken: another copy is starting, wait for that one
                tell(
                    "The dashboard could not start. {}\nMore in {}".format(
                        reason(), config.DATA / "dashboard.log"
                    )
                )
                return 1
            time.sleep(0.3)
    if "--quiet" not in sys.argv:
        webbrowser.open(HOME)
    return 0


def fetches():
    """Will the start have to fetch PostgreSQL first?"""
    try:
        return postgres.must_fetch()
    except RuntimeError:
        return False  # the background process says what is wrong


def stop():
    if not answers():
        postgres.stop()
        print("It was not running.")
        return 0
    with urllib.request.urlopen(HOME + "/api/health", timeout=5) as answer:
        name = json.load(answer).get("name", "")
    urllib.request.urlopen(
        urllib.request.Request(HOME + "/api/stop", method="POST", headers={"x-dashboard": "1"}), timeout=5
    ).close()
    until = time.time() + 60
    while answers() or (postgres.cluster() / "postmaster.pid").exists() and not postgres.in_use(name):
        if time.time() > until:
            print("It is taking long to stop. See %s" % (config.DATA / "dashboard.log"))
            return 1
        time.sleep(0.3)
    print("Stopped.")
    return 0


def follow():
    said = " ".join(a for a in sys.argv[2:] if not a.startswith("-"))
    file = config.DATA / "project.txt"
    if not said:
        print("Following %s" % (config.REPO or "every project on this PC"))
        return 0
    if said != "all" and not Path(said).is_dir():
        print(f"There is no folder {said}")
        return 1
    config.DATA.mkdir(parents=True, exist_ok=True)
    if said == "all":
        file.unlink(missing_ok=True)
    else:
        file.write_text(str(Path(said).absolute()), encoding="utf-8")
    print(
        "Following %s from the next start."
        % ("every project on this PC" if said == "all" else Path(said).absolute())
    )
    return 0


def from_github():
    from . import github

    said = sys.argv[2:3]
    if said not in (["on"], ["off"]):
        print("GitHub is %s. Say: github on, or github off" % ("read" if github.wanted() else "not read"))
        return 0
    return github.switch(said == ["on"])


def demo():
    from . import demo

    return demo.run()


def main():
    commands = {
        "start": start,
        "stop": stop,
        "serve": serve,
        "demo": demo,
        "follow": follow,
        "github": from_github,
    }
    what = next((a for a in sys.argv[1:] if not a.startswith("-")), "start")
    if what not in commands:
        print(__doc__)
        return 2
    return commands[what]()


if __name__ == "__main__":
    sys.exit(main())
