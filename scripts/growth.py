"""Measure first use and cold page writes up to 32 MiB per worker."""

import csv
import json
import math
from collections import defaultdict
from statistics import median

from bench import MICRON_PROFILES, rotate


def quantile(values, q):
    return sorted(values)[math.ceil(q * len(values)) - 1] if values else None


def growth(suite):
    args = suite.args
    profiles = suite.profiles(both=True)
    drivers = {p: suite.driver("fib_growth", p) for p in profiles}
    rows = []
    pooled = defaultdict(list)
    with (suite.logs / "growth.csv").open("w") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "profile",
                "repeat",
                "allocation",
                "ticks",
                "mapped_bytes",
                "context_switches",
            ]
        )
        for repeat in range(args.repeats):
            for profile in rotate(profiles, repeat):
                lines = suite.run(drivers[profile], args.cpu).splitlines()
                if len(lines) != 1025:
                    raise ValueError(f"{profile}: incomplete growth measurements")
                base, first, later = map(int, lines[0].split())
                records = [tuple(map(int, line.split())) for line in lines[1:]]
                for i, (ticks, backing, switches) in enumerate(records, 1):
                    writer.writerow(
                        [
                            profile,
                            repeat,
                            i,
                            ticks,
                            backing if profile in MICRON_PROFILES else None,
                            switches,
                        ]
                    )
                for start, end, phase, faults in [
                    (0, 256, "first 8 MiB", first),
                    (256, 1024, "next 24 MiB", later),
                ]:
                    prev = records[start - 1][1] if start else base
                    published = []
                    for ticks, backing, switches in records[start:end]:
                        pooled[phase, profile].append((ticks, switches))
                        if backing > prev:
                            published.append(ticks)
                        prev = backing
                    lat = [v for v, _, _ in records[start:end]]
                    rows.append(
                        {
                            "profile": profile,
                            "repeat": repeat,
                            "phase": phase,
                            "minor_faults": faults,
                            "publications": len(published)
                            if profile in MICRON_PROFILES
                            else None,
                            "publication_ticks": median(published)
                            if published
                            else None,
                            "p50": median(lat),
                            "p999": quantile(lat, 0.999),
                            "maximum": max(lat),
                        }
                    )
    summary = []
    for (phase, profile), samples in pooled.items():
        ticks = [v for v, _ in samples]
        uninterrupted = [v for v, switches in samples if not switches]
        runs = [r for r in rows if r["profile"] == profile and r["phase"] == phase]
        row = {
            "profile": profile,
            "phase": phase,
            "samples": len(samples),
            "switched": len(samples) - len(uninterrupted),
            "p50": median(ticks),
            "p999": quantile(ticks, 0.999),
            "uninterrupted_p999": quantile(uninterrupted, 0.999),
        }
        summary.append(row)
        yield suite.record(
            "growth",
            "cold growth, 32 KiB grants, latency in ticks",
            phase,
            profile,
            len(samples),
            {
                "p50": row["p50"],
                "p99.9": row["p999"],
                "switches": row["switched"],
                "faults/run": median(r["minor_faults"] for r in runs),
            },
            pooled=row,
            runs=runs,
            build=drivers[profile][2],
        )
    report = {"cpu": args.cpu, "repeats": args.repeats, "rows": rows, "pooled": summary}
    (suite.logs / "growth.json").write_text(json.dumps(report, indent=2) + "\n")
