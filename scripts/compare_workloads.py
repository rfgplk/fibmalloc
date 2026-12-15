#!/usr/bin/env python3
"""compare both allocators with the same traces and cpu assignments"""

import argparse
import csv
import json
import subprocess
from pathlib import Path

from bench import TRACES, cpus


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--exe", action="append", nargs=2, metavar=("NAME", "PATH"), required=True
    )
    parser.add_argument("--pairs", type=int, default=7)
    parser.add_argument("--samples", type=int, default=1000000)
    parser.add_argument("--first-seed", type=int, default=902314)
    parser.add_argument("--cpus", type=int, nargs=2, metavar=("OWNER", "OTHER"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("traces", nargs="+", choices=TRACES)
    args = parser.parse_args()
    binaries = {name: Path(path).resolve() for name, path in args.exe}
    if len(binaries) < 2 or len(binaries) != len(args.exe):
        parser.error("supply at least two uniquely named executables")
    if min(args.pairs, args.samples) < 1:
        parser.error("pairs and samples must be positive")

    cpu, other = args.cpus or cpus()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as stream:
        writer = None
        for pair in range(args.pairs):
            seed = args.first_seed + pair
            for trace_index, trace in enumerate(args.traces):
                order = list(binaries)
                if (pair // len(order)) % 2:
                    order.reverse()
                offset = (pair + trace_index) % len(order)
                for position, name in enumerate(order[offset:] + order[:offset]):
                    command = [
                        binaries[name],
                        trace,
                        str(args.samples),
                        str(seed),
                        str(cpu),
                        str(other),
                    ]
                    output = subprocess.check_output(command, text=True, timeout=240)
                    result = json.loads(output.strip().splitlines()[-1])
                    if result["n"] != args.samples:
                        raise ValueError(
                            f"{name} returned {result['n']} samples for {trace}"
                        )
                    row = dict(
                        trace=trace,
                        pair=pair,
                        seed=seed,
                        position=position,
                        cpu=cpu,
                        other_cpu=other,
                        variant=name,
                        **result,
                    )
                    if writer is None:
                        writer = csv.DictWriter(stream, fieldnames=row)
                        writer.writeheader()
                    writer.writerow(row)
                stream.flush()


if __name__ == "__main__":
    main()
