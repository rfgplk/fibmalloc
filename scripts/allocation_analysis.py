#!/usr/bin/env python3
"""summarize the allocation profiles and draw the readme charts"""

import argparse
import csv
import gzip
import json
import math
from pathlib import Path
from statistics import median

import numpy as np
from allocation_bench import (
    MICRON_PROFILES,
    MODES,
    PERCENTILES,
    check_live_set,
    per_roundtrip,
)
from prepare import ROOT
from run_vs import PEERS as COMPARISONS

ARCHIVED_PEERS = ("glibc", "mimalloc", "jemalloc", "tcmalloc", "tbbmalloc")
PEERS = (
    *ARCHIVED_PEERS,
    *(p for p in COMPARISONS if p not in ARCHIVED_PEERS and p != "abc"),
)
PROFILES = (*MICRON_PROFILES, *PEERS)

MIB = 1024 * 1024
LABELS = {
    "abc": "abcmalloc",
    "fib": "fibmalloc",
    "fib-provisioned": "fibmalloc · 16 MiB budget",
    "glibc": "glibc (system)",
    "mimalloc": "mimalloc",
    "jemalloc": "jemalloc",
    "tcmalloc": "TCMalloc",
    "tbbmalloc": "oneTBB",
    "gperftools": "gperftools",
    "rpmalloc": "rpmalloc",
    "snmalloc": "snmalloc",
    "libumem": "libumem",
}
THEMES = {
    "light": (
        "#ffffff",
        "#1f2328",
        "#454f59",
        "#d0d7de",
        (
            "#b63828",
            "#0958ac",
            "#0b7654",
            "#535c68",
            "#7736a6",
            "#9d6200",
            "#007f93",
            "#b21c67",
        ),
    ),
    "github": (
        "#0d1117",
        "#f0f6fc",
        "#a9b5c3",
        "#3d444d",
        (
            "#f6745d",
            "#58a6ff",
            "#42c899",
            "#b6c1cc",
            "#be95ff",
            "#e7ae4f",
            "#44cde0",
            "#ff8fc9",
        ),
    ),
}


def load_report(path):
    with gzip.open(path, "rt") if path.suffix == ".gz" else path.open() as stream:
        report = json.load(stream)
    if report["schema"] not in (1, 2, 3):
        raise ValueError(f"{path}: unsupported capture schema")
    experiment = report["experiment"]
    profiles = set(MICRON_PROFILES)
    if report["schema"] == 2:
        profiles.update(experiment.get("peers", ARCHIVED_PEERS))
    if report["schema"] == 3:
        profiles = {"fib", "fib-provisioned", *experiment["peers"]}
        if "abc" in experiment["builds"]:
            profiles.add("abc")
    if not profiles.issubset(PROFILES) or set(experiment["builds"]) != profiles:
        raise ValueError(f"{path}: incomplete build identities")
    sizes = {case["name"]: case["size_bytes"] for case in experiment["cases"]}
    keys = [(row["case"], row["block"]) for row in report["rows"]]
    wanted = {(case, block) for case in sizes for block in range(experiment["blocks"])}
    if not keys or len(keys) != len(wanted) or set(keys) != wanted:
        raise ValueError(f"{path}: incomplete or duplicate capture cells")
    for row in report["rows"]:
        if len(row["order"]) != len(profiles) or set(row["order"]) != profiles:
            raise ValueError(f"{path}: invalid provider order in {row['case']}")
        if set(row["runs"]) != profiles or any(
            set(data) != set(MODES) for data in row["runs"].values()
        ):
            raise ValueError(f"{path}: incomplete profile or workload in {row['case']}")
        for runs in row["runs"].values():
            check_live_set(runs, sizes[row["case"]], experiment["budget_bytes"])
    return report


def numeric_medians(rows):
    result = {}
    for key in rows[0]:
        values = [row[key] for row in rows if row[key] is not None]
        result[key] = median(values) if values else None
    return result


def phase_latency(run, phase):
    row = run["latency"][phase]
    scale = run["clock"]["ns_per_tick"]
    metrics = {}
    for key in (*PERCENTILES, "mean"):
        ticks = row[key]
        metrics[f"{key}_ticks"] = ticks
        metrics[f"{key}_ns"] = ticks * scale if ticks is not None else None
    return dict(samples=row["samples"], **metrics)


def phase_memory(run, phase):
    row = run["memory"][phase]
    mapped = row["backing_bytes"]
    granted = row["granted_bytes"]
    requested = row["requested_bytes"]
    peak = 0
    for stage, checkpoint in run["memory"].items():
        peak = max(peak, checkpoint["rss_kib"], checkpoint["peak_rss_kib"])
        if stage == phase:
            break
    return dict(
        row,
        phase_ns=row["ticks"] * run["clock"]["ns_per_tick"]
        if row["ticks"] is not None
        else None,
        rss_above_start_kib=row["rss_kib"] - run["memory"]["start"]["rss_kib"],
        observed_peak_rss_kib=peak,
        slack_bytes=granted - requested,
        slack_pct=100 * (granted - requested) / granted if granted else None,
        requested_occupation_pct=100 * requested / mapped if mapped else None,
        granted_occupation_pct=100 * granted / mapped if mapped else None,
        requested_rss_pct=100 * requested / (1024 * row["rss_kib"])
        if row["rss_kib"]
        else None,
    )


def roundtrip(run):
    row = run["roundtrip"]
    count = row["samples"]
    enabled, running = row["enabled_ns"], row["running_ns"]
    coverage = running / enabled if enabled else 0
    return {
        "samples": count,
        "elapsed_ns_per_roundtrip": row["elapsed_ns"] / count,
        "ticks_per_roundtrip": row["ticks"] / count,
        "core_cycles_per_roundtrip": per_roundtrip(row, "core_cycles"),
        "instructions_per_roundtrip": per_roundtrip(row, "instructions"),
        "pmu_running_pct": 100 * coverage,
        "minor_faults": row["minor_faults"],
        "context_switches": row["context_switches"],
    }


def fragmentation(runs):
    holes = phase_memory(runs["fragmented"], "holes")
    refilled = phase_memory(runs["fragmented"], "refilled")
    packed = phase_memory(runs["packed"], "packed")
    if (refilled["requested_bytes"], refilled["live_objects"]) != (
        packed["requested_bytes"],
        packed["live_objects"],
    ):
        raise ValueError("fragmented and packed endpoints have different live payload")
    backing = refilled["backing_bytes"]
    return {
        "requested_bytes": refilled["requested_bytes"],
        "live_objects": refilled["live_objects"],
        "refilled_granted_bytes": refilled["granted_bytes"],
        "packed_granted_bytes": packed["granted_bytes"],
        "refill_backing_growth_bytes": backing - holes["backing_bytes"]
        if backing is not None
        else None,
        "refilled_backing_bytes": refilled["backing_bytes"],
        "packed_backing_bytes": packed["backing_bytes"],
        "history_backing_delta_bytes": backing - packed["backing_bytes"]
        if backing is not None
        else None,
        "refilled_rss_kib": refilled["rss_kib"],
        "packed_rss_kib": packed["rss_kib"],
        "history_rss_delta_kib": refilled["rss_kib"] - packed["rss_kib"],
        "history_rss_growth_delta_kib": (
            refilled["rss_above_start_kib"] - packed["rss_above_start_kib"]
        ),
        "refilled_occupation_pct": refilled["requested_occupation_pct"],
        "packed_occupation_pct": packed["requested_occupation_pct"],
        "refilled_requested_rss_pct": refilled["requested_rss_pct"],
        "packed_requested_rss_pct": packed["requested_rss_pct"],
        "refilled_p50_ns": phase_latency(runs["fragmented"], "refilled")["p50_ns"],
        "packed_p50_ns": phase_latency(runs["packed"], "packed")["p50_ns"],
    }


def comparison_metrics(runs):
    warm = roundtrip(runs["hot"])
    result = {
        key: warm[key]
        for key in (
            "elapsed_ns_per_roundtrip",
            "ticks_per_roundtrip",
            "core_cycles_per_roundtrip",
        )
    }
    for phase in ("alloc", "free", "roundtrip"):
        latency = phase_latency(runs["hot"], phase)
        for percentile in ("p50_ns", "p99_ns", "p999_ns"):
            result[f"{phase}_{percentile}"] = latency[percentile]
    memory = runs["fragmented"]["memory"]
    result["observed_peak_rss_kib"] = phase_memory(runs["fragmented"], "released")[
        "observed_peak_rss_kib"
    ]
    result["full_backing_bytes"] = memory["full"]["backing_bytes"]
    result["full_rss_kib"] = memory["full"]["rss_kib"]
    result["released_rss_kib"] = memory["released"]["rss_kib"]
    result["full_granted_bytes"] = memory["full"]["granted_bytes"]
    return result


def bounds(pairs, rng):
    ratios = [
        new / old
        for new, old in pairs
        if new is not None and old is not None and old > 0
    ]
    if not ratios:
        return {"pairs": 0, "ratio": None, "lower95": None, "upper95": None}
    indices = rng.integers(len(ratios), size=(5000, len(ratios)))
    resamples = np.sort(np.median(np.asarray(ratios)[indices], axis=1))
    return {
        "pairs": len(ratios),
        "ratio": median(ratios),
        "lower95": float(resamples[249]),
        "upper95": float(resamples[4749]),
    }


def summarize(report):
    tables = {
        name: []
        for name in ("roundtrip", "latency", "memory", "fragmentation", "paired")
    }
    rng = np.random.default_rng(19073)
    for case in report["experiment"]["cases"]:
        cells = sorted(
            (row for row in report["rows"] if row["case"] == case["name"]),
            key=lambda row: row["block"],
        )
        profiles = report["experiment"]["builds"]
        metrics = {
            p: [comparison_metrics(row["runs"][p]) for row in cells] for p in profiles
        }
        for profile in profiles:
            runs = [row["runs"][profile] for row in cells]
            head = {
                "case": case["name"],
                "size_bytes": case["size_bytes"],
                "alignment_bytes": case["alignment_bytes"],
                "profile": profile,
                "processes": len(runs),
            }
            hot = [roundtrip(row["hot"]) for row in runs]
            tables["roundtrip"].append(
                dict(
                    head,
                    pmu_processes=sum(
                        r["core_cycles_per_roundtrip"] is not None for r in hot
                    ),
                    **numeric_medians(hot),
                )
            )
            for mode in MODES:
                for phase in runs[0][mode]["memory"]:
                    memory = [phase_memory(row[mode], phase) for row in runs]
                    tables["memory"].append(
                        dict(head, mode=mode, phase=phase, **numeric_medians(memory))
                    )
                for phase in runs[0][mode]["latency"]:
                    samples = [phase_latency(row[mode], phase) for row in runs]
                    tables["latency"].append(
                        dict(
                            head,
                            mode=mode,
                            phase=phase,
                            observed_max_ticks=max(
                                sample["max_ticks"] for sample in samples
                            ),
                            observed_max_ns=max(sample["max_ns"] for sample in samples),
                            **numeric_medians(samples),
                        )
                    )
            tables["fragmentation"].append(
                dict(head, **numeric_medians([fragmentation(row) for row in runs]))
            )
            if profile not in ("fib", "fib-provisioned"):
                continue
            for other in ("abc", *PEERS):
                if other not in metrics:
                    continue
                candidate, reference = metrics[profile], metrics[other]
                for metric in reference[0]:
                    if metric == "full_backing_bytes" and other in PEERS:
                        continue
                    paired = [
                        (new[metric], old[metric])
                        for new, old in zip(candidate, reference, strict=True)
                    ]
                    tables["paired"].append(
                        dict(
                            head, reference=other, metric=metric, **bounds(paired, rng)
                        )
                    )
    return tables


def write_tables(tables, directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        if not rows:
            continue
        with (directory / (name + ".csv")).open("w", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=list(rows[0]), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(
                {
                    key: round(value, 9) if isinstance(value, float) else value
                    for key, value in row.items()
                }
                for row in rows
            )


def case_label(case):
    size = case["size_bytes"]
    if size >= 1_000_000 and size % 1_000_000 == 0:
        label = f"{size // 1_000_000} MB"
    elif size >= MIB and size % MIB == 0:
        label = f"{size // MIB} MiB"
    elif size >= 1024 and size % 1024 == 0:
        label = f"{size // 1024} KiB"
    else:
        label = f"{size} B"
    return label + "\naligned" if case["alignment_bytes"] else label


def chart_data(tables):
    def series(table, field, scale=1, **matching):
        return {
            (row["case"], row["profile"]): row[field] / scale
            if row[field] is not None
            else math.nan
            for row in tables[table]
            if all(row[k] == v for k, v in matching.items())
        }

    def memory(field, phase, scale=1):
        return series("memory", field, scale, mode="fragmented", phase=phase)

    return {
        "allocation-cycles": (
            "Warm allocation round trips",
            "The throughput loop measures user-mode hardware cycles and elapsed time without per-call timers.",
            1,
            [
                (
                    "Core cycles",
                    "cycles / round trip",
                    True,
                    series("roundtrip", "core_cycles_per_roundtrip"),
                ),
                (
                    "Elapsed time",
                    "ns / round trip",
                    True,
                    series("roundtrip", "elapsed_ns_per_roundtrip"),
                ),
            ],
        ),
        "allocation-latency": (
            "Warm per-call latency by request size",
            "Each point includes the fenced timer overhead. The CSV also records the empty bracket and percentiles through p99.99.",
            2,
            [
                (
                    f"{phase} · {label}",
                    "ns",
                    True,
                    series("latency", field, mode="hot", phase=key),
                )
                for phase, key in (
                    ("Allocation", "alloc"),
                    ("Free", "free"),
                    ("Round trip", "roundtrip"),
                )
                for label, field in (("p50", "p50_ns"), ("p99.9", "p999_ns"))
            ],
        ),
        "allocation-memory": (
            "Memory use and occupation by request size",
            "RSS covers the whole process. Published backing counts user capacity reported by the micron allocators.",
            2,
            [
                ("RSS at full payload", "MiB", True, memory("rss_kib", "full", 1024)),
                (
                    "Requested live bytes / full process RSS",
                    "%",
                    False,
                    memory("requested_rss_pct", "full"),
                ),
                (
                    "Peak observed RSS through release",
                    "MiB",
                    True,
                    memory("observed_peak_rss_kib", "released", 1024),
                ),
                (
                    "RSS immediately after release",
                    "MiB",
                    True,
                    memory("rss_kib", "released", 1024),
                ),
                (
                    "Published user backing · micron builds",
                    "MiB",
                    True,
                    memory("backing_bytes", "full", MIB),
                ),
                (
                    "Requested live bytes / published backing · micron builds",
                    "%",
                    False,
                    memory("requested_occupation_pct", "full"),
                ),
            ],
        ),
        "allocation-fragmentation": (
            "Internal fragmentation and refill after making holes",
            "The refill and fresh fill end with the same live size mix. Each process supplies its own starting RSS.",
            1,
            [
                (
                    "Unused grant bytes / live grant bytes at full payload",
                    "%",
                    False,
                    memory("slack_pct", "full"),
                ),
                (
                    "Extra RSS growth after fragmented refill",
                    "Δ MiB",
                    False,
                    series("fragmentation", "history_rss_growth_delta_kib", 1024),
                ),
                (
                    "Extra published backing after fragmented refill · micron builds",
                    "Δ MiB",
                    False,
                    series("fragmentation", "history_backing_delta_bytes", MIB),
                ),
            ],
        ),
        "allocation-cold": (
            "Worker boot and cold first writes",
            "The cold fill writes one byte on every system page intersecting each request.",
            1,
            [
                (
                    "Explicit worker boot · micron builds",
                    "ms",
                    True,
                    memory("phase_ns", "boot", 1_000_000),
                ),
                (
                    "Cold allocation and first writes, p50",
                    "ns",
                    True,
                    series("latency", "p50_ns", mode="fragmented", phase="full"),
                ),
                (
                    "Minor faults during the cold fill",
                    "faults",
                    False,
                    memory("minor_faults", "full"),
                ),
            ],
        ),
    }


def provider_label(profile, metadata):
    if profile == "tcmalloc":
        library = Path(metadata["builds"][profile].get("library", "")).name
        if library.startswith("libgoogle_tcmalloc"):
            return "Google TCMalloc"
        if library.startswith("libtcmalloc.so"):
            return "gperftools"
    return LABELS[profile]


def render_comparison(rows, metadata, directory, theme, surface, ink, muted, metric):
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    cells = {
        (row["profile"], row["reference"], row["case"]): row
        for row in rows
        if row["metric"] == metric
    }
    if not cells or any(row["pairs"] != metadata["blocks"] for row in cells.values()):
        return
    if metric == "core_cycles_per_roundtrip":
        name = "allocation-cycle-ratios"
        unit = "user core cycles"
        labels = ("Fibmalloc used fewer cycles", "Reference used fewer cycles")
    else:
        name = "allocation-comparison"
        unit = "elapsed time"
        labels = ("Fibmalloc faster", "Reference faster")
    references = [
        profile for profile in ("abc", *PEERS) if profile in metadata["builds"]
    ]
    cases = metadata["cases"]
    colors = (
        ("#cde5fa", "#eef0f2", "#fcdfb4")
        if theme == "light"
        else ("#173f64", "#272e36", "#624423")
    )
    height = 3.3 + len(references) * 0.53
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(14, height), facecolor=surface)
    fig.suptitle(
        f"Warm round-trip {unit} relative to each allocator",
        color=ink,
        fontsize=17,
        y=1 - 0.13 / height,
    )
    fig.legend(
        handles=[
            Patch(color=c, label=label)
            for c, label in zip(
                colors,
                (labels[0], "Bounds include parity", labels[1]),
                strict=True,
            )
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, 1 - 0.44 / height),
        ncol=3,
        frameon=False,
        labelcolor=ink,
        fontsize=9,
    )
    for ax, profile in zip(axes, ("fib", "fib-provisioned"), strict=True):
        shades = []
        for y, reference in enumerate(references):
            line = []
            for x, case in enumerate(cases):
                row = cells[profile, reference, case["name"]]
                ratio = row["ratio"]
                line.append(
                    -1 if row["upper95"] < 1 else 1 if row["lower95"] > 1 else 0
                )
                ax.text(
                    x,
                    y,
                    f"{ratio:.3f}" if ratio < 0.1 else f"{ratio:.2f}",
                    ha="center",
                    va="center",
                    color=ink,
                    fontsize=8,
                )
            shades.append(line)
        ax.imshow(
            shades,
            cmap=ListedColormap(colors),
            vmin=-1,
            vmax=1,
            aspect="auto",
            interpolation="nearest",
        )
        ax.set_title(
            f"{LABELS[profile]} / reference", loc="left", color=ink, fontsize=11
        )
        ax.set_yticks(
            range(len(references)), [provider_label(p, metadata) for p in references]
        )
        ax.set_xticks([i - 0.5 for i in range(len(cases) + 1)], minor=True)
        ax.set_yticks([i - 0.5 for i in range(len(references) + 1)], minor=True)
        ax.grid(which="minor", color=surface, linewidth=1.5)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.tick_params(which="both", colors=muted, length=0, labelsize=9)
    axes[-1].set_xticks(range(len(cases)), [case_label(case) for case in cases])
    axes[-1].set_xlabel("Request size", fontsize=9, color=muted)
    fig.subplots_adjust(
        left=0.105, right=0.98, top=1 - 1.12 / height, bottom=1.04 / height, hspace=0.42
    )
    fig.text(
        0.5,
        0.25 / height,
        f"CPU {metadata['cpu']} · median ratios across {metadata['blocks']} matched blocks · one-sided 95% bootstrap bounds",
        ha="center",
        color=muted,
        fontsize=9,
    )
    fig.savefig(directory / f"{name}.{theme}.png", dpi=150, facecolor=surface)
    plt.close(fig)


def render(tables, metadata, directory):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.ticker import NullFormatter

    directory.mkdir(parents=True, exist_ok=True)
    cases = metadata["cases"]
    x = range(len(cases))
    labels = [case_label(case) for case in cases]
    profiles = metadata["builds"]
    markers = ("o", "s", "^", "D", "v", "P", "X", "h", "*", "<", ">", "p")
    for theme, (surface, ink, muted, grid, colors) in THEMES.items():
        for metric in ("elapsed_ns_per_roundtrip", "core_cycles_per_roundtrip"):
            render_comparison(
                tables["paired"],
                metadata,
                directory,
                theme,
                surface,
                ink,
                muted,
                metric,
            )
        colors += (
            ("#4e48ab", "#ac364d", "#684e33", "#607502")
            if theme == "light"
            else ("#a2b1ff", "#ffac8c", "#dec497", "#dcf574")
        )
        styles = {
            p: (color, marker)
            for p, color, marker in zip(PROFILES, colors, markers, strict=True)
            if p in profiles
        }
        for name, (title, note, cols, panels) in chart_data(tables).items():
            rows = len(panels) // cols
            height = 2.05 * rows + (2.65 if cols == 2 else 2.23)
            fig, axes = plt.subplots(
                rows,
                cols,
                sharex=True,
                squeeze=False,
                figsize=(14, height),
                facecolor=surface,
            )
            fig.suptitle(title, color=ink, fontsize=17, y=1 - 0.13 / height)
            handles = [
                Line2D(
                    [0],
                    [0],
                    color=color,
                    marker=marker,
                    label=provider_label(profile, metadata),
                )
                for profile, (color, marker) in styles.items()
            ]
            fig.legend(
                handles=handles,
                loc="upper center",
                bbox_to_anchor=(0.5, 1 - 0.44 / height),
                ncol=4,
                frameon=False,
                labelcolor=ink,
                fontsize=9,
            )
            for ax, (label, units, log, values) in zip(axes.flat, panels, strict=True):
                ax.set_facecolor(surface)
                ax.set_title(label, color=ink, fontsize=11, loc="left")
                ax.set_ylabel(units, color=muted)
                for sp in ("top", "right"):
                    ax.spines[sp].set_visible(False)
                for sp in ("left", "bottom"):
                    ax.spines[sp].set_color(grid)
                ax.tick_params(which="both", colors=muted, labelsize=8)
                ax.grid(axis="y", color=grid, linewidth=0.7)
                ax.set_axisbelow(True)
                if log:
                    ax.set_yscale("log")
                    ax.yaxis.set_minor_formatter(NullFormatter())
                if units == "%":
                    ax.set_ylim(-2, 102)
                    ax.set_yticks(range(0, 101, 20))
                if units == "Δ MiB":
                    ax.axhline(0, color=muted, linewidth=0.9)
                present = False
                for profile, (color, marker) in styles.items():
                    y = [
                        values.get((case["name"], profile), math.nan) for case in cases
                    ]
                    if any(math.isfinite(value) for value in y):
                        present = True
                        ax.plot(
                            x,
                            y,
                            color=color,
                            marker=marker,
                            markersize=4,
                            linewidth=1.45,
                        )
                if not present:
                    ax.text(
                        0.5,
                        0.5,
                        "PMU unavailable",
                        color=ink,
                        ha="center",
                        va="center",
                        transform=ax.transAxes,
                    )
            for ax in axes[-1]:
                if cols == 2:
                    ax.set_xticks(
                        x,
                        [label.replace("\naligned", " aligned") for label in labels],
                        rotation=53,
                        ha="right",
                        rotation_mode="anchor",
                    )
                else:
                    ax.set_xticks(x, labels)
                ax.set_xlabel("Request size", color=muted, fontsize=9)
            fig.subplots_adjust(
                left=0.075,
                right=0.98,
                top=1 - 1.26 / height,
                bottom=(1.68 if cols == 2 else 1.12) / height,
                wspace=0.22,
                hspace=0.48,
            )
            fig.text(0.5, 0.37 / height, note, ha="center", color=muted, fontsize=8.5)
            fig.text(
                0.5,
                0.16 / height,
                f"CPU {metadata['cpu']} · {metadata['blocks']} matched process blocks · medians",
                ha="center",
                color=muted,
                fontsize=8.5,
            )
            fig.savefig(directory / f"{name}.{theme}.png", dpi=150, facecolor=surface)
            plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument(
        "--results", type=Path, default=ROOT / "logs/allocation-profile"
    )
    parser.add_argument("--charts", type=Path, default=ROOT / "benches/charts")
    args = parser.parse_args()
    from rebake_benches import WORKERS, saved_charts

    if args.capture.stem in WORKERS:
        saved_charts([args.capture], args.charts)
        return
    report = load_report(args.capture)
    tables = summarize(report)
    write_tables(tables, args.results)
    archive = args.results / "raw.json.gz"
    if args.capture.resolve() != archive.resolve():
        with gzip.GzipFile(archive, "wb", mtime=0) as stream:
            stream.write(
                (
                    json.dumps(report, separators=(",", ":"), allow_nan=False) + "\n"
                ).encode()
            )
    render(tables, report["experiment"], args.charts)
    print(f"{len(report['rows'])} complete matched cells")
    print(f"Results: {args.results}")
    print(f"Charts: {args.charts}")


if __name__ == "__main__":
    main()
