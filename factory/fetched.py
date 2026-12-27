"""Gets PostgreSQL's programs when this PC has none: once, from Maven Central, checked against the checksums below.

They are the builds of github.com/zonkyio/embedded-postgres-binaries. Nothing is installed; deleting the folder
"postgresql" in the data folder removes them."""

import hashlib
import io
import logging
import os
import platform
import shutil
import sys
import tarfile
import urllib.request
import zipfile

from . import config

VERSION = 18
RELEASE = "18.7.0"
PLACE = "https://repo1.maven.org/maven2/io/zonky/test/postgres/embedded-postgres-binaries-{0}/{1}/embedded-postgres-binaries-{0}-{1}.jar"
CHECKSUMS = {
    "windows-amd64": "789d0261833f6c1fc9ea9e0a882ba5ef5d49366144516a44ed6fd7461d08c3f8",
    "linux-amd64": "10a1954a80519c634b59a9c452c3a4c5ea24c409fa0a65ba28b76f36157edecc",
    "linux-arm64v8": "762b7e43792918748e1e19c027f3ea2b294e8574c58a110faeef0e239affac0f",
    "darwin-arm64v8": "42b3812af4fd991ba3b06378590069b082a5912c77ee35b54b25800fcfc52af1",
    "darwin-amd64": "b30057b89dcf6d9c45b22d1f9acddd1a0c8999193d00e7fad8058b6863c6620b",
}
log = logging.getLogger("fetched")


def kind():
    system = {"win32": "windows", "darwin": "darwin"}.get(sys.platform, "linux")
    chip = {"arm64": "arm64v8", "aarch64": "arm64v8", "amd64": "amd64", "x86_64": "amd64"}.get(
        platform.machine().lower()
    )
    return f"{system}-{'amd64' if system == 'windows' else chip}"


def possible():
    return kind() in CHECKSUMS


def folder():
    return config.CLUSTER / "postgresql" / RELEASE


def here():
    return (folder() / "bin").exists()


def programs():
    if not here():
        unpack(fetch(PLACE.format(kind(), RELEASE)), folder())
    return folder() / "bin"


def fetch(url):
    log.info("getting PostgreSQL %s, once", RELEASE)
    try:
        with urllib.request.urlopen(url, timeout=60) as answer:
            package = answer.read()
    except OSError as error:
        raise RuntimeError(
            f"PostgreSQL is not on this PC and could not be fetched ({error}). Install PostgreSQL 17 or newer, or try again."
        ) from error
    if hashlib.sha256(package).hexdigest() != CHECKSUMS[kind()]:
        raise RuntimeError(
            "PostgreSQL was fetched, but it is not the file that was expected. It was not used."
        )
    return package


def unpack(package, to):
    """The package is a zip with a tar in it. Each start unpacks into a folder of its own, which gets its name
    last: half of one is never used, also when the dashboard and the demo both start for the first time."""
    # Not tempfile.mkdtemp: only its owner may open that, and PostgreSQL gives up an administrator's rights before it starts.
    part = to.with_name(f"unpacking-{os.getpid()}")
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(package)) as outer:
        inner = next(name for name in outer.namelist() if name.endswith(".txz"))
        with outer.open(inner) as stream, tarfile.open(fileobj=io.BytesIO(stream.read()), mode="r:xz") as tar:
            tar.extractall(part, filter="data")
    try:
        part.rename(to)
    except OSError:
        shutil.rmtree(part, ignore_errors=True)
        if not to.exists():
            raise  # otherwise another start was faster
