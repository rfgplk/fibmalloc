#!/usr/bin/env python3
"""Compare run bitmap retrieval with and without the larger-class fallback."""

import argparse
import io
import json
import os
import shlex
import subprocess
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import median

from bench import chef_command, cpu_model, cpus
from bench_table import table
from prepare import BIN, MICRON, ROOT, header_digest, prepare


def summary(probe):
    stream = io.StringIO()
    rows = []
    for trace, policies in probe["medians"].items():
        for enabled in ("0", "1"):
            row = policies[enabled]
            rows.append((trace, enabled, row["cycles"], row["instructions"]))
    table(
        f"CPU {probe['cpu']}, median of {probe['rounds']} runs per policy",
        ("Workload", "Bitmap", "Cycles/push", "Instructions/push"),
        rows,
        stream,
        text_columns=1,
    )
    return stream.getvalue().lstrip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--chef", action="store_true", help="queue probe builds with Chef"
    )
    parser.add_argument("--json", type=Path, help="also save the measured profile")
    args = parser.parse_args()
    directory = BIN / "bitmap"
    directory.mkdir(exist_ok=True, parents=True)
    tree = prepare("fib")
    builds = {}
    for enabled in (0, 1):
        exe = directory / f"bitmap-{enabled}"
        defines = [
            "ABCMALLOC_DISABLE",
            "MICRON_ABCMALLOC_STD=1",
            f"FIBMALLOC_BITMAP_REUSE={enabled}",
        ]
        source = ROOT / "benches/fib_bitmap.cpp"
        if args.chef:
            command = chef_command(source, exe, tree, ROOT / "src", defines)
        else:
            command = [
                *shlex.split(os.environ.get("CXX", "g++")),
                "-std=c++23",
                "-O3",
                "-march=native",
                "-pthread",
                "-w",
                "-fstack-usage",
                *["-D" + define for define in defines],
                f"-I{tree}",
                f"-I{ROOT / 'src'}",
                source,
                "-o",
                exe,
            ]
        subprocess.run(command, check=True)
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
        medians.setdefault(trace, {})[str(enabled)] = {
            "cycles": cycles,
            "instructions": instructions,
        }
    probe = {
        "measured": date.today().isoformat(),
        "cpu_model": cpu_model(),
        "cpu": int(cpu),
        "headers": header_digest("fib"),
        "micron": MICRON,
        "rounds": rounds,
        "medians": medians,
    }
    print(summary(probe), end="")
    print(
        f"Disassembly in {directory}"
        if args.chef
        else f"Stack reports and disassembly in {directory}"
    )
    if args.json:
        args.json.write_text(json.dumps(probe, allow_nan=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
