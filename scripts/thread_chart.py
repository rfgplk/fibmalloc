#!/usr/bin/env python3
"""Render the README comparison SVGs or plot an archived thread ratio capture."""

import argparse
import json
from pathlib import Path

from prepare import ROOT
from rebake_benches import RESULTS, WORKERS, saved_charts

ARCHIVE_SIZES = {"32": "32 B", "mixed": "1–512 B", "4k": "4 KiB"}
MODES = {"solo": "One worker", "dual": "Two local", "swap": "Two exchanging"}
METRICS = {"p50": "p50", "p999": "p99.9", "cpu_ns": "CPU time", "ns": "Wall time"}


def ratios(file, baseline):
    from statistics import median

    rows = json.loads(file.read_text())
    samples = {
        (r["op"], r["impl"]): r["samples"]
        for r in rows
        if r["benchmark"] == "threads" and "samples" in r
    }
    reference = ["abcmalloc", baseline]
    counts = set()
    data = []
    for mode in MODES:
        for size in ARCHIVE_SIZES:
            key = f"{mode}-{size}"
            current = samples[key, "fibmalloc"]
            counts.add((len(current), current[0]["n"]))
            line = []
            for name in reference:
                peer = samples[key, name]
                for a, b in zip(current, peer, strict=True):
                    for field in ("pair", "seed", "n", "workers"):
                        if a[field] != b[field]:
                            raise ValueError(f"{name} has unmatched {field} in {key}")
                for metric in METRICS:
                    line.append(
                        median(
                            a[metric] / b[metric]
                            for a, b in zip(current, peer, strict=True)
                        )
                    )
            data.append(line)
    ((rounds, count),) = counts
    return data, rounds, count


def plot(file, dest, baseline):
    from math import log2

    from allocation_analysis import THEMES
    from matplotlib.colors import to_rgb
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    data, rounds, count = ratios(file, baseline)
    dest.mkdir(parents=True, exist_ok=True)
    for name, (bg, fg, muted, grid, colors) in THEMES.items():
        fig = Figure(figsize=(12, 6.8), facecolor=bg)
        ax = fig.add_axes((0.025, 0.02, 0.95, 0.96))
        ax.axis("off")
        ax.set_xlim(0, 11.6)
        ax.set_ylim(12.9, -0.5)

        def label(x, y, value, size=11, color=fg, center=False, bold=False, ax=ax):
            ax.text(
                x,
                y,
                value,
                va="center",
                ha="center" if center else "left",
                color=color,
                fontsize=size,
                fontweight="bold" if bold else "normal",
            )

        label(0, 0, "Cost per release and replacement", 19, bold=True)
        label(
            0,
            0.72,
            f"Median paired ratios   /   {rounds} rounds   /   {count:,} pairs per process   /   Lower is better",
            11,
            muted,
        )
        for j, title in enumerate(
            ("fibmalloc / abcmalloc", f"fibmalloc / {baseline} fibmalloc")
        ):
            x = 3.2 + j * 4.25
            label(x + 2, 1.65, title, 13, center=True, bold=True)
            ax.plot([x, x + 4], [2.05] * 2, color=grid)
            for k, metric in enumerate(METRICS.values()):
                label(x + k + 0.5, 2.45, metric, 10, muted, True)
        for i, line in enumerate(data):
            mode, size = divmod(i, len(ARCHIVE_SIZES))
            y = 3.35 + i * 0.85 + mode * 0.25
            if size == 1:
                label(0, y, list(MODES.values())[mode], bold=True)
            label(2.12, y, list(ARCHIVE_SIZES.values())[size], color=muted)
            for j, value in enumerate(line):
                x = 3.2 + j + (j // 4) * 0.25
                color = colors[1 if value < 1 else 0]
                strength = 0.045 + min(0.37, abs(log2(value)) * 0.45)
                ax.add_patch(
                    Rectangle(
                        (x, y - 0.4),
                        0.98,
                        0.8,
                        color=to_rgb(color),
                        alpha=strength,
                        linewidth=0,
                    )
                )
                label(x + 0.49, y, f"{value:.2f}×", 11, center=True)
        label(0, 11.7, "Below 1× costs less", 11, colors[1], bold=True)
        label(2.48, 11.7, "Above 1× costs more", 11, colors[0], bold=True)
        label(5.3, 11.7, "Workers exchange 256 pointers at a time.", 11, muted)
        label(
            0,
            12.35,
            "Latency excludes barriers. CPU and wall time include barriers and the final drain. Wall time includes descheduling.",
            10,
            muted,
        )
        fig.savefig(dest / f"{file.stem}.{name}.png", dpi=160)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--file",
        type=Path,
        help="render one comparison, including workers-16.json or serial-bulk.json, or an archived threads.json",
    )
    parser.add_argument("--dest", type=Path, default=ROOT / "benches/charts")
    parser.add_argument("--baseline", default="original")
    args = parser.parse_args()
    if args.file is None:
        saved_charts([RESULTS / f"{name}.json" for name in WORKERS], args.dest)
    elif args.file.stem in WORKERS:
        saved_charts([args.file], args.dest)
    else:
        plot(args.file, args.dest, args.baseline)
