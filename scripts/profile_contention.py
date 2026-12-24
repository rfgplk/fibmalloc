#!/usr/bin/env python3
"""Measure concurrent 32-byte frees to a single owner."""

import argparse
import json
import os
import shlex
import subprocess
from datetime import date
from pathlib import Path

import bench
from prepare import BIN, MICRON, ROOT, header_digest, prepare

CASES = ((3, 8192), (7, 8192), (7, 512))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpus", nargs=8, type=int, help="owner CPU and seven sender CPUs")
    parser.add_argument("--rounds", default=7, type=int)
    parser.add_argument("--json", type=Path, help="save all measurements")
    args = parser.parse_args()
    cpus = args.cpus or bench.worker_cpus(*bench.cpus(), 8)
    if len(set(cpus)) != 8 or not set(cpus) <= os.sched_getaffinity(0) or args.rounds < 1:
        parser.error("select eight distinct available CPUs and at least one round")
    tree = prepare("fib")
    exe = BIN / "fib_contention"
    exe.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            *shlex.split(os.environ.get("CXX", "g++")),
            "-std=c++23", "-O3", "-march=native", "-pthread", "-w",
            "-DABCMALLOC_DISABLE", "-DMICRON_ABCMALLOC_STD=1",
            f"-I{tree}", f"-I{ROOT / 'src'}",
            ROOT / "benches/fib_contention.cpp", "-o", exe,
        ],
        check=True,
    )
    samples = []
    for i in range(args.rounds):
        for senders, batch in bench.rotate(CASES, i):
            output = subprocess.check_output(
                [exe, str(batch), *map(str, cpus[: senders + 1])], text=True, timeout=90
            )
            print(output, end="", flush=True)
            samples.append(json.loads(output))
    if args.json:
        result = dict(
            measured=date.today().isoformat(),
            cpu_model=bench.cpu_model(),
            cpus=cpus,
            headers=header_digest("fib"),
            micron=MICRON,
            samples=samples,
        )
        args.json.write_text(json.dumps(result, allow_nan=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
