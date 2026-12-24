#!/usr/bin/env python3
"""plot paired workload comparisons from saved runner tables"""

import argparse
import json
from pathlib import Path

from allocation_analysis import LABELS, THEMES
from prepare import ROOT
from rebake_benches import WORKERS, saved_charts

METRICS = {
    "p50": "Median latency",
    "p99.9": "p99.9 latency",
    "ns/op": "Elapsed time",
    "peak RSS": "Peak RSS",
}
NAMES = {
    **LABELS,
    "before": "Original fibmalloc",
    "prior": "Previous fibmalloc",
    "gperftools": "gperftools TCMalloc",
    "tcmalloc": "Google TCMalloc",
    "tcmalloc-default": "Google default",
}


def comparisons(files):
    peers = {}
    counts = set()
    for path in files:
        for row in json.loads(path.read_text()):
            if row["benchmark"] != "workloads":
                continue
            if not row["section"].startswith("median paired ratios"):
                continue
            name, trace = row["impl"], row["op"]
            traces = peers.setdefault(name, {})
            if trace in traces:
                raise ValueError(f"{path}: repeated {name} comparison for {trace}")
            traces[trace] = row["metrics"]
            counts.add(row["n"])
    if not peers or len(counts) != 1:
        raise ValueError("expected paired workloads with a common round count")
    traces = next(iter(peers.values())).keys()
    if any(rows.keys() != traces for rows in peers.values()):
        raise ValueError("the reference allocators cover different workloads")
    wins = {
        name: [sum(r[key] < 1 for r in rows.values()) for key in METRICS]
        for name, rows in peers.items()
    }
    return wins, len(traces), counts.pop()


def render(wins, total, rounds, directory):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    directory.mkdir(parents=True, exist_ok=True)
    order = sorted(
        wins, key=lambda p: (p not in ("before", "prior"), -wins[p][0], p)
    )
    names = [NAMES.get(name, name) for name in order]
    height = 1.95 + 0.39 * len(order)
    for theme, (surface, ink, muted, grid, colors) in THEMES.items():
        fig, axes = plt.subplots(1, 4, figsize=(14, height), facecolor=surface)
        fig.text(
            0.025,
            1 - 0.35 / height,
            f"Where fibmalloc led across {total} workloads",
            fontsize=17,
            weight="bold",
            color=ink,
        )
        fig.text(
            0.025,
            1 - 0.65 / height,
            f"Traces with a lower result for fibmalloc than the named allocator  ·  {rounds} paired rounds per trace",
            fontsize=10.5,
            color=muted,
        )
        for col, (title, ax) in enumerate(zip(METRICS.values(), axes, strict=True)):
            ax.set_title(title, fontsize=11, loc="left", color=ink, weight="bold")
            ax.set_xlim(0, total * 1.19)
            ax.set_ylim(len(order) - 0.5, -0.5)
            ax.set_axis_off()
            for y, peer in enumerate(order):
                count = wins[peer][col]
                if not col:
                    ax.text(-1, y, names[y], ha="right", va="center", color=ink)
                ax.barh(y, total, height=0.46, color=grid, alpha=0.55)
                ax.barh(y, count, height=0.46, color=colors[(1, 1, 4, 2)[col]])
                ax.text(total * 1.05, y, str(count), va="center", color=ink)
        fig.subplots_adjust(
            left=0.183,
            right=0.986,
            top=1 - 1.22 / height,
            bottom=0.54 / height,
            wspace=0.10,
        )
        fig.text(
            0.025,
            0.17 / height,
            "Each trace counts once if fibmalloc's median paired ratio is below 1. Ties are excluded. Timings include shared-host scheduling noise.",
            fontsize=9.5,
            color=muted,
        )
        fig.savefig(directory / f"workloads.{theme}.png", dpi=150)
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--charts", type=Path, default=ROOT / "benches/charts")
    args = parser.parse_args()
    paired = [path for path in args.files if path.stem in WORKERS]
    other = [path for path in args.files if path.stem not in WORKERS]
    if paired:
        saved_charts(paired, args.charts)
    if other:
        render(*comparisons(other), args.charts)


if __name__ == "__main__":
    main()
