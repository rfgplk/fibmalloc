#!/usr/bin/env python3
"""measure first use and growth up to 32 mib per worker"""

import argparse
from collections import defaultdict
import csv
import json
import math
import statistics
import subprocess
from bench import build, cpus
from prepare import BUILD

parser = argparse.ArgumentParser()
parser.add_argument("--repeats", type=int, default=33)
args = parser.parse_args()
if args.repeats < 1:
    parser.error("at least one repetition is required")
dest = BUILD / "growth"
dest.mkdir(exist_ok=True)
binaries = {
    name: build(backend, False, hpc, "fib_growth")
    for name, backend, hpc in [
        ("abc", "abc", False),
        ("fib", "fib", False),
        ("fib-provisioned", "fib", True),
    ]
}
cpu, _ = cpus()
rows = []
pooled = defaultdict(list)


def quantile(values, q):
    return sorted(values)[math.ceil(q * len(values)) - 1] if values else None


with (dest / "samples.csv").open("w") as stream:
    writer = csv.writer(stream)
    writer.writerow(
        ["profile", "repeat", "allocation", "ticks", "mapped_bytes", "context_switches"]
    )
    for repeat in range(args.repeats):
        order = list(binaries)
        order = order[repeat % len(order) :] + order[: repeat % len(order)]
        for profile in order:
            lines = subprocess.check_output(
                [binaries[profile], str(cpu)], text=True, timeout=60
            ).splitlines()
            base, first_faults, later_faults = map(int, lines[0].split())
            records = [tuple(map(int, line.split())) for line in lines[1:]]
            assert len(records) == 1024
            for i, record in enumerate(records):
                writer.writerow([profile, repeat, i + 1, *record])
            for start, end, phase, faults in [
                (0, 256, "first 8 MiB", first_faults),
                (256, 1024, "next 24 MiB", later_faults),
            ]:
                prev = records[start - 1][1] if start else base
                growth = []
                for ticks, backing, switches in records[start:end]:
                    pooled[profile, phase].append((ticks, switches))
                    if backing > prev:
                        growth.append(ticks)
                    prev = backing
                lat = sorted(v for v, _, _ in records[start:end])
                rows.append(
                    dict(
                        profile=profile,
                        repeat=repeat,
                        phase=phase,
                        minor_faults=faults,
                        publications=len(growth),
                        publication_ticks=statistics.median(growth) if growth else None,
                        p50=statistics.median(lat),
                        p999=lat[math.ceil(0.999 * len(lat)) - 1],
                        maximum=lat[-1],
                    )
                )
summary = []
for (profile, phase), samples in pooled.items():
    all_ticks = [v for v, _ in samples]
    uninterrupted = [v for v, switches in samples if not switches]
    summary.append(
        dict(
            profile=profile,
            phase=phase,
            samples=len(samples),
            switched=len(samples) - len(uninterrupted),
            p50=statistics.median(all_ticks),
            p999=quantile(all_ticks, 0.999),
            uninterrupted_p999=quantile(uninterrupted, 0.999),
        )
    )
(dest / "report.json").write_text(
    json.dumps(dict(cpu=cpu, repeats=args.repeats, rows=rows, pooled=summary), indent=2)
    + "\n"
)
