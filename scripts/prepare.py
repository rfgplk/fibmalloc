#!/usr/bin/env python3
"""prepare pinned inputs for integration tests and comparisons"""

import argparse
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from standalone import MICRON, MICRON_URL, ROOT, export

BIN = ROOT / "bin"
BUILD = ROOT / ".build"
ABC = "08b137fa36f75c73cf1ff38b4bf1e899bd855aad"
ABC_URL = "https://github.com/rfgplk/abcmalloc.git"

FREESTANDING_FLAGS = [
    "-static",
    "-no-pie",
    "-ffreestanding",
    "-nostdlib",
    "-fno-stack-protector",
    "-fno-exceptions",
    "-fno-rtti",
]


def static_linkage(exe):
    headers = subprocess.check_output(["readelf", "-lW", "-d", exe], text=True)
    return "INTERP" not in headers and "NEEDED" not in headers


def header_digest(backend):
    source = (ROOT if backend == "fib" else BUILD / "reference") / "src"
    digest = hashlib.sha256()
    for path in sorted(source.rglob("*.hpp")):
        digest.update(str(path.relative_to(source)).encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def preserve_cache(path):
    from tempfile import mkdtemp

    previous = Path(mkdtemp(prefix="previous-", dir=BUILD))
    path.rename(previous / path.name)


def archive(repo, url, revision, dest, paths):
    if (dest / ".revision").is_file() and (dest / ".revision").read_text() == revision:
        paths = [path for path in paths if not (dest / path).exists()]
        if not paths:
            return
    elif dest.exists():
        # Never unpack a new revision over hard links in an older export.
        preserve_cache(dest)
    dest.mkdir(parents=True, exist_ok=True)
    export(repo, url, revision, dest, paths)
    (dest / ".revision").write_text(revision)


def reference():
    archive(
        ROOT.parent / "abcmalloc",
        ABC_URL,
        ABC,
        BUILD / "reference",
        ["src", "tests", "benches", "external/bbench", "build.ninja"],
    )
    return BUILD / "reference"


def prepare(name):
    source = ROOT if name == "fib" else reference()
    archive(
        ROOT.parent / "micron",
        MICRON_URL,
        MICRON,
        BUILD / "micron",
        ["src", "tests", "start", "duckfiles"],
    )
    base = BUILD / name
    marker = base / ".revision"
    if base.exists() and (not marker.exists() or marker.read_text() != MICRON):
        preserve_cache(base)
    if not (base / "src").exists():
        shutil.copytree(BUILD / "micron/src", base / "src", copy_function=os.link)
        (base / "micron").symlink_to("src")
        (base / "tests").symlink_to(BUILD / "micron/tests")
        (base / "start").symlink_to(BUILD / "micron/start")
    # The test manifests point back to the top-level duckfiles directory.
    if not (base / "duckfiles").exists():
        (base / "duckfiles").symlink_to(BUILD / "micron/duckfiles")
    directory = base / "src/memory/allocation/abcmalloc"
    if not directory.is_symlink():
        shutil.rmtree(directory)
        directory.symlink_to(source / "src")
    # keep relative includes in the tests inside this tree
    if (base / "tests").is_symlink():
        (base / "tests").unlink()
        shutil.copytree(
            BUILD / "micron/tests", base / "tests", symlinks=True, copy_function=os.link
        )
    marker.write_text(MICRON)
    return base


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("backend", choices=["abc", "fib"])
    print(prepare(args.parse_args().backend))
