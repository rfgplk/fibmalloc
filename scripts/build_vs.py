#!/usr/bin/env python3
"""Build Linux allocator interposers from local git revisions, outside the checkouts."""

import argparse
import hashlib
import os
import re
import shutil
import subprocess as sp
import sys
import tarfile
import urllib.request
from pathlib import Path

from standalone import ROOT, export

DEPS = Path(os.environ.get("FIBMALLOC_DEPS", "/code/Git"))
OUT = ROOT / "bin/external"
SOURCES = {
    "jemalloc": "lib/libjemalloc.so.2",
    "mimalloc": "build/libmimalloc.so",
    "rpmalloc": "librpmalloc.so",
    "snmalloc": "build/libsnmallocshim.so",
    "tcmalloc": "build/libgoogle_tcmalloc.so",
    "libumem": ".libs/libumem_malloc.so",
}
TC_PROJECT = ROOT / "benches/vs/CMakeLists.txt"


def revision(repo):
    if not (repo / ".git").exists():
        raise FileNotFoundError(f"missing checkout {repo} (set FIBMALLOC_DEPS)")
    return sp.check_output(["git", "-C", repo, "rev-parse", "HEAD"], text=True).strip()


def google_project(src):
    # Keep upstream library targets and variant flags, excluding test-only
    # targets and the protobuf profile exporter. Only the export is modified.
    shutil.copyfile(TC_PROJECT, src / "CMakeLists.txt")
    for folder in ("tcmalloc", "tcmalloc/internal"):
        path = src / folder / "CMakeLists.txt"
        rules = re.findall(
            r"^tcmalloc_cc_library(?:_variants)?\(.*?^\)",
            path.read_text(),
            re.MULTILINE | re.DOTALL,
        )
        path.write_text(
            "\n".join(
                rule
                for rule in rules
                if not re.search(
                    r"GTest::|protobuf::|::internal_profile_cc_proto|::internal_profile_builder|::mock_",
                    rule,
                )
            )
        )


def umem_tools(env):
    # Some minimal hosts have autoconf but no automake or libtool. Install
    # only missing tools under bin/external, never into the system prefix.
    for command, package, version, checksum in (
        (
            "automake",
            "automake",
            "1.18.1",
            "168aa363278351b89af56684448f525a5bce5079d0b6842bd910fdd3f1646887",
        ),
        (
            "libtoolize",
            "libtool",
            "2.5.4",
            "f81f5860666b0bc7d84baddefa60d1cb9fa6fceb2398cc3baca6afaa60266675",
        ),
    ):
        if shutil.which(command, path=env["PATH"]):
            continue
        folder = OUT / f"{package}-{version}"
        archive = OUT / (folder.name + ".tar.xz")
        if not archive.is_file():
            url = f"https://ftp.gnu.org/gnu/{package}/{archive.name}"
            with urllib.request.urlopen(url, timeout=60) as response:
                payload = response.read()
        else:
            payload = archive.read_bytes()
        if hashlib.sha256(payload).hexdigest() != checksum:
            raise ValueError(f"unexpected checksum for {archive}")
        if not archive.is_file():
            archive.write_bytes(payload)
        with tarfile.open(archive) as source:
            source.extractall(OUT, filter="data")
        for cmd in (
            ["./configure", "--prefix=" + str(OUT / "tools")],
            ["make", "-j1", "install"],
        ):
            sp.run(cmd, cwd=folder, env=env, stdout=sys.stderr, check=True)


def build(name, *, no_build=False):
    repo = DEPS / name
    commit = revision(repo)
    inputs = Path(__file__).read_bytes()
    if name == "tcmalloc":
        inputs += TC_PROJECT.read_bytes() + os.fsencode(
            os.getenv("ABSEIL_SOURCE_DIR", "")
        )
    recipe = hashlib.sha256(inputs).hexdigest()[:12]
    src = OUT / name / (commit + "-" + recipe)
    library = src / SOURCES[name]
    if (src / ".built").is_file() and library.is_file():
        return library.resolve(), commit

    if no_build:
        raise FileNotFoundError(f"{name} {commit[:12]} has not been built")
    print(f"Building {name} {commit[:12]}", file=sys.stderr, flush=True)
    env = dict(os.environ, CFLAGS="-O3 -march=native", CXXFLAGS="-O3 -march=native")
    env["PATH"] = str(OUT / "tools/bin") + os.pathsep + env["PATH"]

    def run(*cmd):
        sp.run(cmd, cwd=src, env=env, stdout=sys.stderr, check=True)

    def cmake(target, *options):
        run(
            "cmake",
            "-S",
            ".",
            "-B",
            "build",
            "-G",
            "Ninja",
            "-DCMAKE_BUILD_TYPE=Release",
            *options,
        )
        run("cmake", "--build", "build", "-j1", "--target", target)

    if not (src / ".exported").exists():
        src.mkdir(parents=True, exist_ok=True)
        export(repo, str(repo), commit, src, [])
        if name == "tcmalloc":
            google_project(src)
        (src / ".exported").touch()

    if name == "jemalloc":
        version = sp.run(
            [
                "git",
                "-C",
                repo,
                "describe",
                "--tags",
                "--long",
                "--match",
                "[0-9]*.[0-9]*.[0-9]*",
                commit,
            ],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        run(
            "sh",
            "autogen.sh",
            "--disable-static",
            "--disable-doc",
            "--with-version=" + (version or f"0.0.0-0-g{commit}"),
        )
        run("make", "-j1", "build_lib_shared")
    elif name == "mimalloc":
        cmake("mimalloc", "-DMI_BUILD_TESTS=OFF", "-DMI_OVERRIDE=ON")
    elif name == "rpmalloc":
        run(
            env.get("CC", "gcc"),
            "-O3",
            "-march=native",
            "-DNDEBUG",
            "-DENABLE_OVERRIDE=1",
            "-fPIC",
            "-shared",
            "rpmalloc/rpmalloc.c",
            "-o",
            library,
            "-pthread",
            "-ldl",
        )
    elif name == "snmalloc":
        cmake("snmallocshim", "-DSNMALLOC_BUILD_TESTING=OFF", "-DSNMALLOC_LINK_ICF=OFF")
    elif name == "tcmalloc":
        options = []
        if abseil := env.get("ABSEIL_SOURCE_DIR"):
            options.append(
                "-DFETCHCONTENT_SOURCE_DIR_ABSEIL=" + str(Path(abseil).resolve())
            )
        cmake("google_tcmalloc", *options)
    elif name == "libumem":
        umem_tools(env)
        macros = OUT / "tools/share/aclocal"
        if macros.exists():
            env["ACLOCAL_PATH"] = os.pathsep.join(
                filter(None, (str(macros), env.get("ACLOCAL_PATH")))
            )
        run("autoreconf", "-fi")
        run("./configure", "--disable-static", "--prefix=" + str(src / "prefix"))
        run("make", "-j1", "libumem_malloc.la")

    library = library.resolve(strict=True)
    (src / ".built").touch()
    return library, commit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", help=", ".join(SOURCES))
    args = parser.parse_args()
    if set(args.names) - SOURCES.keys():
        parser.error("unknown allocator")
    failed = []
    for name in args.names or SOURCES:
        try:
            print(name, *build(name), flush=True)
        except (OSError, ValueError, tarfile.TarError, sp.SubprocessError) as error:
            failed.append(name)
            print(f"{name} failed: {error}", file=sys.stderr)
    if failed:
        sys.exit("Failed builds: " + ", ".join(failed))


if __name__ == "__main__":
    main()
