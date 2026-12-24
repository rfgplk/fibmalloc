#!/usr/bin/env python3
"""Compare run bitmap retrieval with and without the larger-class fallback."""

import argparse
import json
import os
import shlex
import subprocess
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import median

from bench import cpu_model, cpus
from prepare import BIN, MICRON, ROOT, header_digest, prepare


def summary(probe):
    lines = [
        f"CPU {probe['cpu']}, median of {probe['rounds']} runs per policy.",
        "Workload         Bitmap   Cycles/push    Instructions/push",
    ]
    for enabled in ("0", "1"):
        for trace, policies in probe["medians"].items():
            row = policies[enabled]
            lines.append(
                f"{trace:16s} {enabled:>6s} {row['cycles']:13.2f} {row['instructions']:20.2f}"
            )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="also save the measured profile")
    args = parser.parse_args()
    directory = BIN / "bitmap"
    directory.mkdir(exist_ok=True, parents=True)
    tree = prepare("fib")
    builds = {}
    for enabled in (0, 1):
        exe = directory / f"bitmap-{enabled}"
        subprocess.run(
            [
                *shlex.split(os.environ.get("CXX", "g++")),
                "-std=c++23",
                "-O3",
                "-march=native",
                "-pthread",
                "-w",
                "-fstack-usage",
                "-DABCMALLOC_DISABLE",
                "-DMICRON_ABCMALLOC_STD=1",
                f"-DFIBMALLOC_BITMAP_REUSE={enabled}",
                f"-I{tree}",
                f"-I{ROOT / 'src'}",
                ROOT / "benches/fib_bitmap.cpp",
                "-o",
                exe,
            ],
            check=True,
        )
        with exe.with_suffix(".asm").open("w") as out:
            subprocess.run(
                ["objdump", "-dC", "--no-show-raw-insn", exe], check=True, stdout=out
            )
        builds[enabled] = exe
    cpu = os.environ.get("ABCMALLOC_BENCH_CPU") or str(cpus()[0])
    rows = defaultdict(list)
    rounds = 7
    for i in range(rounds):
        for enabled in (i % 2, 1 - i % 2):
            data = subprocess.check_output(
                ["taskset", "-c", cpu, builds[enabled]], text=True
            )
            for line in data.splitlines():
                trace, cycles, instructions = line.split()
                rows[trace, enabled].append((float(cycles), float(instructions)))
    medians = {}
    for (trace, enabled), samples in rows.items():
        if len(samples) != rounds:
            raise ValueError(f"Incomplete bitmap measurements for {trace}")
        cycles, instructions = map(median, zip(*samples))
        medians.setdefault(trace, {})[str(enabled)] = dict(
            cycles=cycles, instructions=instructions
        )
    probe = dict(
        measured=date.today().isoformat(),
        cpu_model=cpu_model(),
        cpu=int(cpu),
        headers=header_digest("fib"),
        micron=MICRON,
        rounds=rounds,
        medians=medians,
    )
    print(summary(probe), end="")
    print(f"Stack reports and disassembly in {directory}")
    if args.json:
        args.json.write_text(json.dumps(probe, allow_nan=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
