#!/usr/bin/env python3
"""Compare fibmalloc with pinned abcmalloc and isolated Linux malloc providers."""

import sys
from ctypes.util import find_library
from pathlib import Path

import build_vs
from bench import MICRON_PROFILES
from run_benches import run

SYSTEM = {"glibc": "c", "gperftools": "tcmalloc", "tbbmalloc": "tbbmalloc_proxy"}
PEERS = ("abc", *build_vs.SOURCES, *SYSTEM)


def providers(args):
    chosen = {}
    for name, path in args.exe or []:
        if name in {
            *PEERS,
            *MICRON_PROFILES,
            *chosen,
            "trace",
            "pair",
            "seed",
            "order",
        }:
            raise ValueError(f"duplicate or reserved executable name {name}")
        chosen[name] = Path(path).resolve(strict=True)
    for name in dict.fromkeys(args.allocator or (() if args.exe else PEERS)):
        if name == "abc":
            chosen[name] = None
        elif name in SYSTEM:
            soname = find_library(SYSTEM[name])
            if soname:
                chosen[name] = Path(soname), None
        elif (build_vs.DEPS / name / ".git").exists():
            chosen[name] = build_vs.build(name, no_build=args.no_build)
        if name not in chosen:
            if args.allocator:
                raise FileNotFoundError(f"unavailable allocator {name}")
            print(f"Skipping unavailable {name}", file=sys.stderr)
    return chosen


if __name__ == "__main__":
    run(__doc__, providers, PEERS)
