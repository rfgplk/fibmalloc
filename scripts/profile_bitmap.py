#!/usr/bin/env python3
"""Compare run bitmap retrieval with and without the larger-class fallback."""

import os
import shlex
import subprocess
from collections import defaultdict
from statistics import median

from bench import cpus
from prepare import BIN, ROOT, prepare


def main():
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
    for i in range(7):
        for enabled in (i % 2, 1 - i % 2):
            data = subprocess.check_output(
                ["taskset", "-c", cpu, builds[enabled]], text=True
            )
            for line in data.splitlines():
                trace, cycles, instructions = line.split()
                rows[trace, enabled].append((float(cycles), float(instructions)))
    print(
        f"CPU {cpu}, median of seven runs per policy. Stack reports and disassembly in {directory}"
    )
    print("Workload         Bitmap   Cycles/push    Instructions/push")
    for (trace, enabled), samples in rows.items():
        cycles, instructions = map(median, zip(*samples))
        print(f"{trace:16s} {enabled:6d} {cycles:13.2f} {instructions:20.2f}")


if __name__ == "__main__":
    main()
