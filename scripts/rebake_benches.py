#!/usr/bin/env python3
"""Recompile the comparison drivers and refresh the published benchmark tables and charts."""

import argparse
import io
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from statistics import median

import bench
import run_vs
from bench_table import human
from prepare import ABC, BUILD, MICRON, ROOT, header_digest

RESULTS = ROOT / "benches/results"
CHARTS = ROOT / "benches/charts"
ROUNDS = 7
FIRST_SEED = 902314
SAMPLES = {1: 1_000_000, 2: 65536, 8: 65536}
SIZES = {"32": "32 B", "mixed": "Mixed", "4k": "4 KiB"}
NS = ("p50 ns", "p99.9 ns")
TSC = ("p50", "p99.9")
TIMING = ("CPU ns/op", "ns/op")
PROFILES = (
    "fib",
    "fib-provisioned",
    "abc",
    "gperftools",
    "tcmalloc",
    "snmalloc",
    "rpmalloc",
    "jemalloc",
    "mimalloc",
    "glibc",
    "tbbmalloc",
    "libumem",
)
LABELS = {
    "fib": "fibmalloc",
    "fib-provisioned": "fibmalloc, 16 MiB",
    "abc": "abcmalloc",
    "gperftools": "gperftools TCMalloc",
    "tcmalloc": "Google TCMalloc",
    "tbbmalloc": "oneTBB",
}
# One main-thread capture contains both locking modes.
MODES = {
    "locked": ("Single Threaded (with locking)", "single", ("solo",), PROFILES),
    "unlocked": (
        "Single Threaded (locking OFF)",
        "single",
        ("solo",),
        tuple(p + "-single" for p in PROFILES[:3]),
    ),
    "two": ("Two Worker", "workers-2", ("dual", "swap"), PROFILES),
    "eight": ("8 Worker", "workers-8", ("many", "swap"), PROFILES),
    "native": (
        "Freestanding results",
        "workers-native",
        ("dual", "swap"),
        ("fib", "abc"),
    ),
}
WORKERS = {"single": 1, "workers-2": 2, "workers-8": 8, "workers-native": 2}


def label(profile):
    key = profile.removesuffix("-single")
    return LABELS.get(key, key)


def capture(directory, cpu, other_cpu):
    env = {**bench.process_env(), "GLIBC_TUNABLES": "glibc.pthread.rseq=0"}
    stamp = date.today().isoformat()
    captures = {}
    for name, count in WORKERS.items():
        dest = directory / (name + ".jsonl")
        args = ["single"] if count == 1 else ["threads", "--workers", str(count)]
        if name == "workers-native":
            args += ["--freestanding", "--allocator", "abc"]
        else:
            args.append("--include-hpc")
            # Explicit providers make a missing dependency an error instead of silently dropping a row.
            for peer in run_vs.PEERS:
                args += ["--allocator", peer]
        print(f"Measuring {name}", flush=True)
        subprocess.run(
            [
                ROOT / "scripts/guarded.sh",
                "--small",
                sys.executable,
                ROOT / "scripts/run_vs.py",
                *args,
                "--cpu",
                str(cpu),
                "--other-cpu",
                str(other_cpu),
                "--pairs",
                str(ROUNDS),
                "--first-seed",
                str(FIRST_SEED),
                "--samples",
                str(SAMPLES[count]),
                "--json",
                "--output",
                dest,
            ],
            cwd=ROOT,
            env=env,
            check=True,
        )
        records = [json.loads(line) for line in dest.read_text().splitlines()]
        for row in records:
            if "samples" in row:
                row["measured"] = stamp
        captures[name] = records
    return captures


def measurements(captures):
    """Check paired rounds, clock conversions, locking and provider identity before publishing."""
    warm, cold, ratios = {}, {}, {}
    for file in WORKERS:
        rows = captures.get(file)
        if not rows or "samples" not in rows[0]:
            raise ValueError(f"Missing initial measurements for {file}")
    stamp = captures["single"][0]["measured"]
    cpus = captures["workers-8"][0]["cpus"]
    headers = header_digest("fib")
    for mode, (_, file, ops, profiles) in MODES.items():
        count = WORKERS[file]
        rounds = {}
        required = {
            (op + "-" + size, bench.LABELS.get(p, p)): (mode, op, size, p)
            for p in profiles
            for op in ops
            for size in SIZES
        }
        for row in captures[file]:
            key = required.get((row["op"], row["impl"]))
            if not key:
                continue
            metrics = row["metrics"]
            if "boot us" in metrics:
                if key in cold or row["n"] != 256:
                    raise ValueError(f"Bad cold measurements for {key}")
                cold[key] = metrics
            elif "peak RSS" in metrics:
                if key in ratios or row["n"] != ROUNDS or key[-1] == profiles[0]:
                    raise ValueError(f"Bad paired ratios for {key}")
                ratios[key] = metrics
            if "samples" not in row:
                continue
            samples, build = row["samples"], row["build"]
            if (
                key in warm
                or build["micron"] != MICRON
                or row["measured"] != stamp
                or row["cpu_model"] != captures["single"][0]["cpu_model"]
                or len(samples) != ROUNDS
                or len(set(row["cpus"])) != count
                or row["cpus"] != cpus[:count]
                or len(row["clock"]) != 5
                or row["n"] != SAMPLES[count]
            ):
                raise ValueError(f"Inconsistent rounds for {key}")
            for i, sample in enumerate(samples):
                if (
                    sample["pair"] != i
                    or sample["seed"] != FIRST_SEED + i
                    or sample["workers"] != count
                    or sample["n"] != row["n"]
                    or min(sample["ns"], sample["cpu_ns"], sample["peak_kib"]) <= 0
                    or not 0 < sample["p50"] <= sample["p99"] <= sample["p999"]
                ):
                    raise ValueError(f"Unmatched sample for {key}, round {i}")
            if any(c["ns"] <= 0 or c["ticks"] <= 0 for c in row["clock"]):
                raise ValueError(f"Invalid clock reading for {key}")
            scale = median(c["ns"] / c["ticks"] for c in row["clock"])
            if scale != row["ns_per_tick"]:
                raise ValueError(f"Incorrect clock calibration for {key}")
            for raw, ticks, column in zip(("p50", "p999"), TSC, NS, strict=True):
                observed = median(s[raw] for s in samples)
                if observed != metrics[ticks]:
                    raise ValueError(f"Incorrect {ticks} TSC count for {key}")
                if observed * scale != metrics[column]:
                    raise ValueError(f"Incorrect {column} for {key}")
            if key[-1].removesuffix("-single") in bench.MICRON_PROFILES:
                if key[-1].startswith("fib") and build["headers"] != headers:
                    raise ValueError("Fibmalloc headers changed. Rerun the comparison.")
                if key[-1].startswith("abc") and build["revision"] != ABC:
                    raise ValueError("Incorrect abcmalloc pin")
                if count == 1 and build["thread_safe"] != (mode == "locked"):
                    raise ValueError(f"Wrong locking mode for {key}")
            elif set(build["verified_symbols"]) != {"malloc", "free"}:
                raise ValueError(f"Unverified provider for {key}")
            warm[key] = metrics
            rounds[key] = samples
        missing = set(required.values()) - (warm.keys() & cold.keys())
        if missing:
            raise ValueError(f"Missing measurements for {sorted(missing)}")
        for key, samples in rounds.items():
            if key[-1] != profiles[0]:
                base = rounds[(*key[:3], profiles[0])]
                pairs = list(zip(base, samples, strict=True))
                if ratios.get(key) != bench.paired_ratios(pairs, threaded=True):
                    raise ValueError(f"Incorrect or missing paired ratios for {key}")
            for raw, column, divisor in (
                ("ns", "ns/op", 1),
                ("cpu_ns", "CPU ns/op", 1),
                ("peak_kib", "peak KiB", 1),
                ("boot_ns", "boot us", 1000),
                ("cold_ns", "cold us", 1000),
                ("boot_minflt", "boot faults", 1),
                ("cold_minflt", "cold faults", 1),
            ):
                summary = warm[key] if column in warm[key] else cold[key]
                if median(s[raw] for s in samples) / divisor != summary[column]:
                    raise ValueError(f"Incorrect {column} for {key}")
    return warm, cold, ratios


def table(headings, rows, text_columns=1):
    widths = ["---"] * text_columns + ["---:"] * (len(headings) - text_columns)
    return "\n".join(
        "| " + " | ".join(cells) + " |" for cells in (headings, widths, *rows)
    )


def name(profile):
    title = label(profile)
    return "**fibmalloc**" if title == "fibmalloc" else title


def comparison(values, mode, metrics=NS, *, relative=False):
    _, _, ops, profiles = MODES[mode]
    headings = ["Peer" if relative else "Allocator"]
    if relative:
        profiles = profiles[1:]
    timing = metrics == TIMING
    fmt = ".2f" if relative else ",.1f" if timing else ",.0f"
    suffix = "×" if relative else ""
    for op in ops:
        for size in SIZES.values():
            heading = (
                size
                if op == "solo"
                else ("Swap " if op == "swap" else "Local ")
                + size.replace("Mixed", "mixed")
            )
            headings.append(heading if timing else heading + "<br>p50 / p99.9")
    rows = []
    for profile in profiles:
        cells = [name(profile)]
        for op in ops:
            for size in SIZES:
                m = values[mode, op, size, profile]
                cells.append(" / ".join(f"{m[key]:{fmt}}{suffix}" for key in metrics))
        rows.append(cells)
    return table(headings, rows)


def startup(warm, cold):
    rows = []
    for mode, workers in (
        ("locked", "1, locking on"),
        ("unlocked", "1, locking off"),
        ("two", "2"),
        ("eight", "8"),
    ):
        _, _, ops, profiles = MODES[mode]
        for profile in profiles[:3]:
            key = mode, ops[0], "4k", profile
            m = cold[key]
            rows.append(
                [
                    workers,
                    name(profile),
                    f"{m['boot us']:,.1f}",
                    f"{m['boot faults']:,}",
                    f"{m['cold us']:,.1f}",
                    f"{m['cold faults']:,}",
                    f"{warm[key]['peak KiB']:,}",
                ]
            )
    return table(
        [
            "Workers",
            "Allocator",
            "Boot µs",
            "Boot faults",
            "Fill µs",
            "Fill faults",
            "Peak RSS (KiB)",
        ],
        rows,
        2,
    )


def cpu_model(captures):
    return captures["single"][0]["cpu_model"].replace("(R)", "").replace("(TM)", "")


def bitmap_profile(first):
    """Keep the independent hardware counter probe tied to its measured build."""
    path = RESULTS / "bitmap.json"
    if not path.exists():
        return ""
    probe = json.loads(path.read_text())
    if (
        probe["headers"] != first["build"]["headers"]
        or probe["micron"] != first["build"]["micron"]
        or probe["cpu_model"] != first["cpu_model"]
        or probe["measured"] != first["measured"]
    ):
        return ""
    labels = {
        "32B": "32 B",
        "mixed": "Mixed, 112 allocations",
        "128B-in-160B": "128 B with a 160 B run available",
        "burst": "Mixed, 512 allocations",
    }
    rows = []
    for key, label in labels.items():
        medians = probe["medians"][key]
        rows.append([label, *(f"{medians[flag]['cycles']:.2f}" for flag in ("1", "0"))])
    return (
        f"The [hardware counters](benches/hardware_counters.hpp) measured **user-mode CPU core cycles per allocation** "
        f"on logical CPU {probe['cpu']}. These [medians](benches/results/bitmap.bbench) cover "
        f"{probe['rounds']} runs per setting of `FIBMALLOC_BITMAP_REUSE`. "
        "Each run averages cycles over allocation batches and excludes frees.\n\n"
        + table(["Workload", "Search on (default)", "Search off"], rows)
    )


def environment(captures):
    first = captures["single"][0]
    stamp = date.fromisoformat(first["measured"]).strftime("%-d %B %Y")
    compiler = first["build"]["compiler"]
    model = cpu_model(captures)
    pins = ", ".join(str(c) for c in captures["workers-8"][0]["cpus"])
    digest = first["build"]["headers"][:12]
    return (
        f"The {stamp} measurements used {model} and `{compiler}`. "
        f"The eight workers used logical CPUs {pins}. The smaller runs used the first one or two of these CPUs. "
        f"All fibmalloc builds used the same [headers](src) (SHA-256 prefix `{digest}`). "
        f"Fibmalloc and [pinned abcmalloc](https://github.com/rfgplk/abcmalloc/tree/{ABC}) used their inline C++ APIs. "
        "The runner verified the `malloc` and `free` bindings for all nine external allocators."
    )


def replace(text, key, value):
    start, end = f"<!-- bench:{key} -->", f"<!-- /bench:{key} -->"
    if (
        text.count(start) != 1
        or text.count(end) != 1
        or text.index(end) < text.index(start)
    ):
        raise ValueError(f"Missing or ambiguous README markers for {key}")
    return (
        text.split(start)[0]
        + start
        + "\n\n"
        + value
        + "\n\n"
        + end
        + text.split(end)[1]
    )


def chart(warm, file):
    """Two panels share a scale relative to the fastest measurement in each column."""
    panels = {
        "single": (
            "Main thread",
            [("locked", "solo", "Locking on"), ("unlocked", "solo", "Locking off")],
        ),
        "workers-2": (
            "Two workers",
            [("two", "dual", "Local frees"), ("two", "swap", "Cross-thread frees")],
        ),
        "workers-8": (
            "Eight workers",
            [("eight", "many", "Local frees"), ("eight", "swap", "Cross-thread frees")],
        ),
    }
    title, groups = panels[file]
    height = 94 + sum(94 + 30 * len(MODES[key][3]) for key, _, _ in groups)
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="984" height="{height}" viewBox="0 0 984 {height}" role="img">',
        f"<title>{title} — latency of one free and allocation, in nanoseconds</title>",
        "<desc>Each cell shows the median of seven runs. Colors compare values with the fastest allocator in the same column.</desc>",
        "<style>text { font-family: DejaVu Sans, sans-serif; font-variant-numeric: tabular-nums; fill: #142b3a }</style>",
        '<rect width="100%" height="100%" fill="#fff"/>',
    ]

    def text(x, y, value, size=15, bold=False, anchor="start"):
        weight = 700 if bold else 400
        svg.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}">{value}</text>'
        )

    def box(x, y, width, height, color):
        svg.append(
            f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="3" fill="{color}"/>'
        )

    text(22, 35, title + "  /  Latency per pair (ns)", 23, True)
    text(
        22,
        63,
        "Lower is better. Color compares each value with the fastest in its column.",
        14,
    )
    palette = [
        (1, "#65d2be"),
        (1.25, "#b0e8da"),
        (1.5, "#dcf2ea"),
        (2, "#f1f3f5"),
        (float("inf"), "#fbe3c7"),
    ]
    for i, caption in enumerate(("Best", "≤1.25×", "≤1.5×", "≤2×", ">2×")):
        x = 592 + i * 75
        box(x, 19, 71, 29, palette[i][1])
        text(x + 35, 38, caption, 13, True, "middle")
    y = 86
    for mode, op, heading in groups:
        profiles = MODES[mode][3]
        text(22, y + 23, heading, 18, True)
        columns = [
            (metric, size) for metric in ("p50 ns", "p99.9 ns") for size in SIZES
        ]
        for j, percentile in enumerate(("p50", "p99.9")):
            box(240 + j * 366, y, 354, 28, "#e5edf5")
            text(417 + j * 366, y + 20, percentile, 16, True, "middle")
        for col, (metric, size) in enumerate(columns):
            x = 240 + 119 * col + 9 * (col // 3)
            text(x + 58, y + 50, SIZES[size], 14, True, "middle")
            values = [warm[mode, op, size, p][metric] for p in profiles]
            best = min(values)
            for i, value in enumerate(values):
                top = y + 60 + i * 30
                color = next(color for limit, color in palette if value <= limit * best)
                box(x, top, 116, 27, color)
                text(x + 58, top + 19, f"{value:,.0f}", 15, value == best, "middle")
        for i, profile in enumerate(profiles):
            text(22, y + 79 + i * 30, label(profile), 15, i == 0)
        y += 94 + 30 * len(profiles)
    return "\n".join([*svg, "</svg>", ""])


def render(captures):
    warm, cold, ratios = measurements(captures)
    files = {}
    for file, records in captures.items():
        files[RESULTS / (file + ".json")] = (
            json.dumps(records, indent=2, allow_nan=False) + "\n"
        )
        stream = io.StringIO()
        human(records, stream, True)
        files[RESULTS / (file + ".bbench")] = stream.getvalue()
    readme = ROOT / "README.md"
    doc = readme.read_text()
    model = cpu_model(captures).partition(" CPU @")[0]
    doc = replace(
        doc,
        "processor",
        f"**{model}** · Latencies are in **nanoseconds**. "
        "Expand the section below each table for [TSC reference cycles](#benchmark-results).",
    )
    doc = replace(doc, "bitmap", bitmap_profile(captures["single"][0]))
    details, relative = [], []
    for mode, (title, _, _, _) in MODES.items():
        latency = (
            f"{comparison(warm, mode)}\n\n"
            "<details>\n<summary>p50 / p99.9 in TSC reference cycles</summary>\n\n"
            f"{comparison(warm, mode, TSC)}\n\n</details>"
        )
        doc = replace(doc, mode, latency)
        opened = " open" if mode == "locked" else ""
        relative.append(
            f"<details{opened}>\n<summary>{title}</summary>\n\n"
            f"{comparison(ratios, mode, TSC, relative=True)}\n\n</details>"
        )
        if mode != "native":
            details.append(
                f"<details>\n<summary>{title}</summary>\n\n"
                f"{comparison(warm, mode, TIMING)}\n\n"
                "**CPU / elapsed time relative to each peer**\n\n"
                f"{comparison(ratios, mode, TIMING, relative=True)}\n\n</details>"
            )
    doc = replace(doc, "ratios", "\n\n".join(relative))
    doc = replace(doc, "timing", "\n\n".join(details))
    doc = replace(doc, "boot", startup(warm, cold))
    files[readme] = replace(doc, "host", environment(captures))
    index = RESULTS / "README.md"
    stamp = date.fromisoformat(captures["single"][0]["measured"]).strftime("%-d %B %Y")
    files[index] = replace(index.read_text(), "date", "## Allocation on " + stamp)
    for file in ("single", "workers-2", "workers-8"):
        files[CHARTS / (file + ".svg")] = chart(warm, file)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--render-only",
        action="store_true",
        help="regenerate from the four saved JSON captures",
    )
    parser.add_argument("--cpu", type=int, help="first worker CPU")
    parser.add_argument("--other-cpu", type=int, help="second worker CPU")
    args = parser.parse_args()
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD, prefix="rebake-") as work:
        staging = Path(work)
        if args.render_only:
            captures = {
                file: json.loads((RESULTS / (file + ".json")).read_text())
                for file in WORKERS
            }
        else:
            if platform.machine() != "x86_64":
                parser.error("the freestanding comparison requires amd64")
            allowed = os.sched_getaffinity(0)
            first, second = bench.cpus()
            cpu = first if args.cpu is None else args.cpu
            other = (
                args.other_cpu
                if args.other_cpu is not None
                else (second if cpu == first else first)
            )
            if cpu == other or len(allowed) < 8 or not {cpu, other} <= allowed:
                parser.error(
                    "the published comparison requires eight distinct logical CPUs"
                )
            captures = capture(staging, cpu, other)
        # Finish validation and rendering before replacing any published file.
        pending = []
        for i, (path, content) in enumerate(render(captures).items()):
            if path.exists() and path.read_text() == content:
                continue
            staged = staging / str(i)
            staged.write_text(content)
            pending.append((staged, path))
        for staged, path in pending:
            staged.replace(path)
        print(f"Verified the comparison and updated {len(pending)} files.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except (OSError, KeyError, ValueError, RuntimeError) as error:
        sys.exit(f"Cannot refresh benchmark results: {error}")
