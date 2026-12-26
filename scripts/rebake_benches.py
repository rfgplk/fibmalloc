#!/usr/bin/env python3
"""Recompile the comparison drivers and refresh the published benchmark tables and charts."""

import argparse
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from math import floor, log10
from pathlib import Path
from statistics import median

import bench
import profile_bitmap
import profile_contention
import run_vs
from bench_table import human, svg_table
from prepare import ABC, BUILD, MICRON, ROOT, header_digest

RESULTS = ROOT / "benches/results"
CHARTS = ROOT / "benches/charts"
ROUNDS = 7
FIRST_SEED = 902314
SAMPLES = {1: 1_000_000, 2: 65536, 8: 65536, 16: 65536}
LARGE_SAMPLES = 4096
SIZES = bench.THREAD_SIZES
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
    "locked": ("Single thread, locking on", "single", ("solo",), PROFILES),
    "unlocked": (
        "Single thread, locking off",
        "single",
        ("solo",),
        tuple(p + "-single" for p in PROFILES[:3]),
    ),
    "two": ("2 threads", "workers-2", ("dual", "swap"), PROFILES),
    "eight": ("8 threads", "workers-8", ("many", "swap"), PROFILES),
    "sixteen": ("16 threads", "workers-16", ("many", "swap"), PROFILES),
    "bulk": ("8 threads, serial/bulk", bench.BULK, ("serial",), PROFILES),
    "native": (
        "Freestanding results",
        "workers-native",
        ("dual", "swap"),
        ("fib", "abc"),
    ),
}
WORKERS = {
    "single": 1,
    "workers-2": 2,
    "workers-8": 8,
    "workers-16": 16,
    bench.BULK: bench.BULK_WORKERS,
    "workers-native": 2,
}


def sizes(mode):
    return {"bulk": "4 KiB frees"} if mode == "bulk" else SIZES


def label(profile):
    key = profile.removesuffix("-single")
    return LABELS.get(key, key)


def capture(directory, cpu, other_cpu, chef=False):
    env = {**bench.process_env(), "GLIBC_TUNABLES": "glibc.pthread.rseq=0"}
    pins = bench.worker_cpus(cpu, other_cpu, max(WORKERS.values()))

    def run(script, *args, small=True, extra_env=None, reuse=False):
        build = ["--no-build"] if reuse else ["--chef"] if chef else []
        subprocess.run(
            [
                ROOT / "scripts/guarded.sh",
                *(["--small"] if small else []),
                sys.executable,
                ROOT / "scripts" / script,
                *build,
                *map(str, args),
            ],
            cwd=ROOT,
            env={**env, **(extra_env or {})},
            check=True,
        )

    def saved(path, name):
        if not path.is_file():
            return None
        try:
            rows = [json.loads(line) for line in path.read_text().splitlines()]
        except json.JSONDecodeError:
            return None
        # Each profile contributes warm and cold rows. Each peer also has a paired ratio row.
        expected = sum(
            len(ops) * len(sizes(mode)) * (3 * len(profiles) - 1)
            for mode, (_, file, ops, profiles) in MODES.items()
            if file == name
        )
        if len(rows) != expected:
            return None
        first = rows[0]
        if (
            first["cpus"] != pins[: WORKERS[name]]
            or first["build"]["headers"] != header_digest("fib")
            or first["build"]["micron"] != MICRON
            or date.fromtimestamp(path.stat().st_mtime) != date.today()
        ):
            raise ValueError(f"{path} has different CPUs, headers, micron pin or date")
        print(f"Using completed {name}", flush=True)
        return rows

    captures = {}
    built_threads = False
    for name, count in WORKERS.items():
        dest = directory / (name + ".jsonl")
        records = saved(dest, name)
        if records is None:
            hosted_threads = count > 1 and name != "workers-native"
            if name == bench.BULK:
                args = [bench.BULK]
            else:
                args = ["single"] if count == 1 else ["threads", "--workers", count]
                args += ["--samples", SAMPLES[count], "--large-samples", LARGE_SAMPLES]
            if name == "workers-native":
                args += ["--freestanding", "--allocator", "abc"]
            else:
                args.append("--include-hpc")
                # Explicit providers make a missing dependency an error instead of silently dropping a row.
                for peer in run_vs.PEERS:
                    args += ["--allocator", peer]
            print(f"Measuring {name}", flush=True)
            run(
                "run_vs.py",
                *args,
                "--cpu",
                cpu,
                "--other-cpu",
                other_cpu,
                "--pairs",
                ROUNDS,
                "--first-seed",
                FIRST_SEED,
                "--json",
                "--output",
                dest,
                small=count < 16 and name != bench.BULK,
                reuse=hosted_threads and built_threads,
            )
            built_threads |= hosted_threads
            records = [json.loads(line) for line in dest.read_text().splitlines()]
        stamp = date.fromtimestamp(dest.stat().st_mtime).isoformat()
        for row in records:
            if "samples" in row:
                row["measured"] = stamp
        captures[name] = records
    probe = directory / "bitmap.json"
    if not probe.is_file():
        run(
            "profile_bitmap.py",
            "--json",
            probe,
            extra_env={"ABCMALLOC_BENCH_CPU": str(cpu)},
        )
    contention = directory / "contention.json"
    if not contention.is_file():
        run(
            "profile_contention.py",
            "--cpus",
            *pins[:8],
            "--rounds",
            ROUNDS,
            "--json",
            contention,
        )
    return captures, json.loads(probe.read_text()), json.loads(contention.read_text())


def measurements(captures):
    """Check paired rounds, clock conversions, locking and provider identity before publishing."""
    warm, cold, ratios = {}, {}, {}
    for file in WORKERS:
        rows = captures.get(file)
        if not rows or "samples" not in rows[0]:
            raise ValueError(f"Missing initial measurements for {file}")
    stamp = captures["single"][0]["measured"]
    cpus = captures["workers-16"][0]["cpus"]
    headers = header_digest("fib")
    for mode, (_, file, ops, profiles) in MODES.items():
        count = WORKERS[file]
        rounds = {}
        required = {
            (op + "-" + size, bench.LABELS.get(p, p)): (mode, op, size, p)
            for p in profiles
            for op in ops
            for size in sizes(mode)
        }
        for row in captures[file]:
            key = required.get((row["op"], row["impl"]))
            if not key:
                continue
            metrics = row["metrics"]
            large = key[2] in bench.LARGE_SIZES
            n = LARGE_SAMPLES if large else SAMPLES[count]
            if mode == "bulk":
                n = bench.BULK_BLOCKS
            if "boot us" in metrics:
                if key in cold or row["n"] != bench.fill_grants(row["op"]):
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
                or row["n"] != n
            ):
                raise ValueError(f"Inconsistent rounds for {key}")
            if mode == "bulk":
                for column, value in bench.bulk_metrics(samples).items():
                    if metrics.get(column) != value:
                        raise ValueError(f"Incorrect {column} for {key}")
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
                if (
                    sample.get("cycles", 0) <= 0
                    or not 0 < sample.get("coverage_ppm", 0) <= 1_000_000
                ):
                    raise ValueError(
                        f"Missing or incomplete user-space core cycles for {key}, round {i}. "
                        "Check perf_event_open access and hardware counter availability."
                    )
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
            if all(s.get("instructions") for s in samples):
                instructions = median(s["instructions"] / s["n"] for s in samples)
                if instructions != warm[key].get("instructions/op"):
                    raise ValueError(f"Incorrect instructions per pair for {key}")
            if key[-1] != profiles[0]:
                base = rounds[(*key[:3], profiles[0])]
                pairs = list(zip(base, samples, strict=True))
                if ratios.get(key) != bench.paired_ratios(pairs, threaded=True):
                    raise ValueError(f"Incorrect or missing paired ratios for {key}")
            for raw, column, divisor in (
                ("ns", "ns/op", 1),
                ("cpu_ns", "CPU ns/op", 1),
                ("cycles", "core cycles/op", samples[0]["n"]),
                ("peak_kib", "peak KiB", 1),
                ("retained_kib", "end KiB", 1),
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


def comparison(values, mode, metrics, *, relative=False):
    _, _, ops, profiles = MODES[mode]
    if relative:
        profiles = profiles[1:]
    timing = metrics == TIMING

    def format_value(value):
        if relative:
            digits = max(2, 1 - floor(log10(value))) if value else 2
            return f"{value:.{digits}f}×"
        return f"{value:,.1f}" if timing else f"{value:,.0f}"

    parts = []
    if mode == "bulk":
        headings = ["Peer" if relative else "Allocator"]
        headings.extend(
            ["CPU / free", "Elapsed / free"] if timing else ["p50", "p99.9"]
        )
        rows = []
        for profile in profiles:
            m = values[mode, "serial", "bulk", profile]
            rows.append([name(profile), *(format_value(m[key]) for key in metrics)])
        return table(headings, rows)
    for op in ops:
        if op != "solo":
            parts.append(
                "**Cross-thread frees**" if op == "swap" else "**Local frees**"
            )
        headings = ["Peer" if relative else "Allocator"]
        caption = "CPU / elapsed" if timing else "p50 / p99.9"
        headings.extend(f"{size}<br><sub>{caption}</sub>" for size in SIZES.values())
        rows = []
        for profile in profiles:
            cells = [name(profile)]
            for size in SIZES:
                m = values[mode, op, size, profile]
                first, second = (format_value(m[key]) for key in metrics)
                cells.append(f"**{first}**<br>{second}")
            rows.append(cells)
        parts.append(table(headings, rows))
    return "\n\n".join(parts)


def startup(warm, cold):
    rows = []
    for mode, workers in (
        ("locked", "1, locking on"),
        ("unlocked", "1, locking off"),
        ("two", "2"),
        ("eight", "8"),
        ("sixteen", "16"),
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


def check_probe(first, probe):
    """Keep the independent hardware counter probe tied to its measured build."""
    if (
        probe["headers"] != first["build"]["headers"]
        or probe["micron"] != first["build"]["micron"]
        or probe["cpu_model"] != first["cpu_model"]
        or probe["measured"] != first["measured"]
    ):
        raise ValueError("Probe and allocator comparison builds differ")


def contention_profile(first, probe):
    check_probe(first, probe)
    if first["cpus"] != probe["cpus"]:
        raise ValueError("Contention and eight-worker runs used different CPUs")
    samples = probe["samples"]
    if len(samples) != ROUNDS * len(profile_contention.CASES):
        raise ValueError("Incomplete contention measurements")
    rows = []
    for senders, batch in profile_contention.CASES:
        case = [r for r in samples if (r["senders"], r["batch"]) == (senders, batch)]
        if len(case) != ROUNDS or any(
            r["n"] != 8 * batch
            or not 0 < r["p50"] <= r["p999"]
            or min(r["cycles"], r["insn"], r["ns"]) <= 0
            for r in case
        ):
            raise ValueError(
                f"Bad contention data for {senders} senders and {batch} frees"
            )
        rows.append(
            [
                str(senders),
                f"{batch:,}",
                *(f"{median(r[key] for r in case):,.0f}" for key in ("p50", "p999")),
                *(
                    f"{median(r[key] for r in case):,.1f}"
                    for key in ("cycles", "insn", "ns")
                ),
            ]
        )
    return table(
        [
            "Senders",
            "Objects",
            "p50 TSC",
            "p99.9 TSC",
            "Sender cycles/free",
            "Instructions/free",
            "Elapsed ns/free",
        ],
        rows,
    )


def bitmap_profile(first, probe):
    check_probe(first, probe)
    if probe["rounds"] != ROUNDS or probe["cpu"] != first["cpus"][0]:
        raise ValueError("Bitmap profile has an unexpected round count or CPU")
    labels = {
        "32B": "32 B",
        "mixed": "Mixed, 112 allocations",
        "128B-in-160B": "128 B with a 160 B run available",
        "burst": "Mixed, 512 allocations",
    }
    rows = []
    for key, label in labels.items():
        medians = probe["medians"][key]
        if any(medians[flag]["cycles"] <= 0 for flag in ("0", "1")):
            raise ValueError(f"Missing bitmap core cycles for {key}")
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
    pins = ", ".join(str(c) for c in captures["workers-16"][0]["cpus"])
    digest = first["build"]["headers"][:12]
    chef = first["build"]["command"][0] == "chef"
    recipe = (
        "Add `--chef` to reproduce the queued builds with `--perf --fp --no-ssp --no-lto`. "
        if chef
        else ""
    )
    return (
        f"The {stamp} measurements used {model} and `{compiler}`. "
        f"{recipe}"
        f"The 16 workers used logical CPUs {pins}. Smaller runs used the first one, two or eight CPUs in that order. "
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


def chart(warm, mode, *, cycles=False):
    title, _, ops, profiles = MODES[mode]
    metric = (
        "User-mode core cycles per pair"
        if cycles
        else "Latency per pair in nanoseconds"
    )
    metrics = (
        [("core cycles/op", "Mean core cycles")]
        if cycles
        else [
            ("p50 ns", "p50 · median"),
            ("p99.9 ns", "p99.9 · tail"),
        ]
    )
    panels = []
    for op in ops:
        groups = []
        for key, caption in metrics:
            columns = [
                (heading, int(cycles), [warm[mode, op, size, p][key] for p in profiles])
                for size, heading in SIZES.items()
            ]
            groups.append((caption, columns))
        panels.append(("Cross-thread frees" if op == "swap" else "Local frees", groups))
    return svg_table(title, metric, list(map(label, profiles)), panels)


def bulk_chart(warm, *, memory=False):
    title, _, _, profiles = MODES["bulk"]

    def column(heading, key, digits=1, divisor=1):
        values = [warm["bulk", "serial", "bulk", p][key] / divisor for p in profiles]
        return heading, digits, values

    if memory:
        groups = [
            (
                "RSS in MiB by remaining live payload",
                [
                    column(
                        f"{(bench.CHUNKS - i) * (bench.CHUNK_BYTES >> 20):,} MiB",
                        bench.bulk_rss_column(i),
                    )
                    for i in range(bench.CHUNKS + 1)
                ],
            ),
            (
                "Process RSS · MiB",
                [
                    column("Peak", "peak KiB", 1, 1024),
                    column("After join", "end KiB", 1, 1024),
                ],
            ),
        ]
        subtitle = "Resident memory after filling and after each release"
    else:
        groups = [
            ("Fill · ms", [column("1 GiB", "fill ms")]),
            (
                "Release time · ms",
                [
                    *(
                        column(f"Free {i}", f"free {i} ms", 2)
                        for i in range(1, bench.CHUNKS + 1)
                    ),
                    column("All four", "free ms", 2),
                ],
            ),
            (
                "Latency · ns/free",
                [column("p50", "p50 ns", 0), column("p99.9", "p99.9 ns", 0)],
            ),
            ("Per free", [column("Cycles", "core cycles/op")]),
        ]
        subtitle = "1 GiB in 4 KiB blocks · four consecutive 256 MiB releases"
    return svg_table(
        title,
        subtitle,
        list(map(label, profiles)),
        [("Serial/bulk", groups)],
        ranked=not memory,
    )


def chart_stem(mode):
    file = MODES[mode][1]
    return file + "-no-locks" if mode == "unlocked" else file


def comparison_images(warm, modes, directory):
    images = {}
    for mode in modes:
        stem = chart_stem(mode)
        if mode == "bulk":
            images[directory / (stem + ".svg")] = bulk_chart(warm)
            images[directory / (stem + "-memory.svg")] = bulk_chart(warm, memory=True)
        else:
            images[directory / (stem + ".svg")] = chart(warm, mode)
            images[directory / (stem + "-cycles.svg")] = chart(warm, mode, cycles=True)
    return images


def saved_charts(paths, directory):
    """Use the same renderer for the standalone chart commands and the README."""
    images = {}
    for path in paths:
        modes = [mode for mode, spec in MODES.items() if spec[1] == path.stem]
        if not modes:
            raise ValueError(f"Unknown comparison file {path}")
        rows = json.loads(path.read_text())
        metrics = {(r["op"], r["impl"]): r["metrics"] for r in rows if "samples" in r}
        warm = {}
        for mode in modes:
            _, _, ops, profiles = MODES[mode]
            for op in ops:
                for size in sizes(mode):
                    for profile in profiles:
                        key = f"{op}-{size}", bench.LABELS.get(profile, profile)
                        if key not in metrics or "core cycles/op" not in metrics[key]:
                            raise ValueError(
                                f"Missing comparison or core cycles for {key} in {path}"
                            )
                        warm[mode, op, size, profile] = metrics[key]
        images.update(comparison_images(warm, modes, directory))
    directory.mkdir(parents=True, exist_ok=True)
    for path, content in images.items():
        path.write_text(content)


def comparison_note(warm, mode):
    if mode == "bulk":
        m = warm[mode, "serial", "bulk", "fib"]
        return (
            f"Fibmalloc filled **1 GiB in {m['fill ms']:,.1f} ms**. "
            f"The four releases took **{m['free ms']:,.1f} ms** in total. "
            f"Median RSS went from **{m[bench.bulk_rss_column(0)]:,.0f} MiB** after filling to "
            f"**{m[bench.bulk_rss_column(bench.CHUNKS)]:,.0f} MiB** after the last release, before the workers exited.\n\n"
        )
    if mode == "locked":
        local = warm[mode, "solo", "32", "fib"]
        reference = warm[mode, "solo", "32", "abc"]
        large = warm[mode, "solo", "128m", "fib"]
        return (
            f"At **32 B**, fibmalloc averages **{local['core cycles/op']:,.1f} core cycles** per pair "
            f"and abcmalloc averages {reference['core cycles/op']:,.1f}. "
            f"Reusing a **128 MB** mapping takes **{large['p50 ns']:,.0f} ns** at p50 "
            f"and **{large['p99.9 ns']:,.0f} ns** at p99.9 with fibmalloc.\n\n"
        )
    if mode == "unlocked":
        mixed = warm[mode, "solo", "mixed", "fib-single"]
        return (
            f"For **mixed sizes**, fibmalloc measures **{mixed['p50 ns']:,.0f} ns** at p50 "
            f"and **{mixed['p99.9 ns']:,.0f} ns** at p99.9.\n\n"
        )
    if mode in ("two", "eight", "sixteen"):
        size = "4k" if mode == "two" else "32"
        fib, abc, sn = (
            warm[mode, "swap", size, profile]["p99.9 ns"]
            for profile in ("fib", "abc", "snmalloc")
        )
        return (
            f"For **{SIZES[size]} cross-thread pairs**, p99.9 is **{fib:,.0f} ns** with fibmalloc, "
            f"{abc:,.0f} ns with abcmalloc and {sn:,.0f} ns with snmalloc.\n\n"
        )
    return ""


def render(captures, probe, contention):
    warm, cold, ratios = measurements(captures)
    files = {
        RESULTS / "contention.json": json.dumps(contention, allow_nan=False, indent=2)
        + "\n",
        RESULTS / "bitmap.json": json.dumps(probe, allow_nan=False, indent=2) + "\n",
        RESULTS / "bitmap.bbench": profile_bitmap.summary(probe),
    }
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
        f"**{model}** · **p50 and p99.9 in nanoseconds** · "
        "Expand each warm comparison for [CPU core cycles per pair](#benchmark-results).",
    )
    doc = replace(doc, "bitmap", bitmap_profile(captures["single"][0], probe))
    details, relative = [], []
    files.update(comparison_images(warm, MODES, CHARTS))
    for mode, (title, file, _, _) in MODES.items():
        stem = chart_stem(mode)
        if mode == "bulk":
            main = "Fill and release times, latency and core cycles per free"
            extra = "Resident memory after each 256 MiB release"
            suffix = "memory"
        else:
            main = "p50 and p99.9 latency in nanoseconds"
            extra = "CPU core cycles per pair"
            suffix = "cycles"
        doc = replace(
            doc,
            mode,
            comparison_note(warm, mode)
            + f"![{title} · {main}](benches/charts/{stem}.svg)\n\n"
            f"<details>\n<summary>{extra}</summary>\n\n"
            f"![{title} · {extra}](benches/charts/{stem}-{suffix}.svg)\n\n"
            f"[TSC reference cycles, core cycles and memory use](benches/results/{file}.bbench)\n\n</details>",
        )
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
    results = replace(index.read_text(), "date", "## Allocation on " + stamp)
    files[index] = replace(
        results, "contention", contention_profile(captures["workers-8"][0], contention)
    )
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--resume",
        type=Path,
        help="reuse completed groups in an interrupted capture directory",
    )
    source.add_argument(
        "--render-only",
        action="store_true",
        help="regenerate from the saved JSON captures and profiles",
    )
    parser.add_argument("--cpu", type=int, help="first worker CPU")
    parser.add_argument("--other-cpu", type=int, help="second worker CPU")
    parser.add_argument(
        "--chef", action="store_true", help="queue drivers and probes with Chef"
    )
    args = parser.parse_args()
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD, prefix="rebake-") as work:
        staging = Path(work)
        if args.render_only:
            probe = json.loads((RESULTS / "bitmap.json").read_text())
            contention = json.loads((RESULTS / "contention.json").read_text())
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
            if (
                cpu == other
                or len(allowed) < max(WORKERS.values())
                or not {cpu, other} <= allowed
            ):
                parser.error(
                    "the published comparison requires sixteen distinct logical CPUs"
                )
            directory = args.resume or Path(
                tempfile.mkdtemp(dir=BUILD, prefix="measure-")
            )
            if not directory.is_dir():
                parser.error(f"missing capture directory {directory}")
            driver = " --chef" if args.chef else ""
            print(
                f"To resume this run, use --resume {directory} --cpu {cpu} --other-cpu {other}{driver}",
                flush=True,
            )
            captures, probe, contention = capture(
                directory.resolve(), cpu, other, args.chef
            )
        # Finish validation and rendering before replacing any published file.
        pending = []
        for i, (path, content) in enumerate(
            render(captures, probe, contention).items()
        ):
            if path.exists() and path.read_text() == content:
                continue
            staged = staging / str(i)
            staged.write_text(content)
            pending.append((staged, path))
        for staged, path in pending:
            staged.replace(path)
        if not args.render_only and not args.resume:
            shutil.rmtree(directory)
        print(f"Verified the comparison and updated {len(pending)} files.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except (OSError, KeyError, ValueError, RuntimeError) as error:
        sys.exit(f"Cannot refresh benchmark results: {error}")
