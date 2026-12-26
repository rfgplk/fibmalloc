#!/usr/bin/env python3
"""Build and run fibmalloc's local benchmarks or selected traces."""

import argparse
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

from allocation_bench import CASES, allocations
from bench import (
    BULK,
    BULK_WORKERS,
    LOGS,
    MANY_TRACES,
    THREAD_TRACES,
    TRACES,
    Suite,
    cpus,
    large_trace,
    tree,
    worker_cpus,
    workloads,
)
from bench_table import output
from growth import growth
from legacy_bench import legacy


def options(parser):
    parser.add_argument(
        "--list", action="store_true", help="list groups, traces and allocation cases"
    )
    build = parser.add_mutually_exclusive_group()
    build.add_argument(
        "--chef", action="store_true", help="queue benchmark driver builds with Chef"
    )
    build.add_argument(
        "--duck",
        action="store_true",
        help="build selected drivers with the Duck manifests",
    )
    build.add_argument(
        "--no-build", action="store_true", help="reuse existing binaries"
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help="one short run, small and page-sized requests",
    )
    parser.add_argument(
        "--json", action="store_true", help="emit one JSON object per line"
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="write the selected format to this file (default stdout)",
    )
    parser.add_argument(
        "--save",
        metavar="NAME",
        help="save a .json and .bbench pair under benches/results",
    )
    parser.add_argument(
        "--timeout", type=int, default=900, help="seconds per benchmark process"
    )
    parser.add_argument("--cpu", type=int)
    parser.add_argument(
        "--freestanding",
        action="store_true",
        help="use static amd64 micron threads and startup for the threads group",
    )
    parser.add_argument(
        "--other-cpu", type=int, help="consumer CPU for the remote trace"
    )
    parser.add_argument(
        "--samples", type=int, help="samples per warm process (default 1000000)"
    )
    parser.add_argument(
        "--pairs", type=int, help="matched workload repeats (default 7)"
    )
    parser.add_argument("--first-seed", type=int, default=902314)
    provision = parser.add_mutually_exclusive_group()
    provision.add_argument(
        "--hpc",
        action="store_true",
        help="provision 16 MiB per worker for warm workloads",
    )
    provision.add_argument(
        "--include-hpc",
        action="store_true",
        help="run both default and 16 MiB fibmalloc builds in warm comparisons",
    )
    parser.add_argument(
        "--workers",
        type=int,
        choices=(2, 8, 16),
        help="run only the local and swap traces for this many workers",
    )
    parser.add_argument(
        "--thread-trace",
        action="append",
        choices=sorted({*THREAD_TRACES, *MANY_TRACES, BULK}),
        help="select a worker trace, repeatable",
    )
    parser.add_argument("--repeats", type=int, help="growth repeats (default 33)")
    parser.add_argument(
        "--case", action="append", choices=CASES, help="allocation case, repeatable"
    )
    parser.add_argument(
        "--blocks", type=int, help="allocation blocks (default one per profile)"
    )
    parser.add_argument(
        "--large-samples",
        type=int,
        help="cap large allocations (4096 for 65 MB and 128 MB pairs, 100000 for allocation traces)",
    )
    parser.add_argument(
        "--budget-mib", type=int, help="allocation burst budget (1..64, default 32)"
    )
    parser.add_argument(
        "--capture", type=Path, help="raw allocation capture for allocation_analysis.py"
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="reuse completed cells of a matching allocation capture",
    )
    parser.add_argument("names", nargs="*", help="benchmark groups or warm trace names")


def main(description, comparison, peers):
    parser = argparse.ArgumentParser(description=description)
    options(parser)
    if comparison:
        parser.add_argument(
            "--allocator",
            action="append",
            choices=peers,
            help="compare against this peer, repeatable",
        )
        parser.add_argument(
            "--exe",
            action="append",
            nargs=2,
            metavar=("NAME", "PATH"),
            help="compare another fib_workloads or fib_threads executable, repeatable",
        )
    args = parser.parse_intermixed_args()
    args.comparison = comparison is not None
    groups = ["workloads", "allocations", "growth"]
    if not comparison:
        groups.insert(0, "tree")
    if args.list:
        print(
            *groups, "single (opt-in)", "threads (opt-in)", "legacy (opt-in)", sep="\n"
        )
        print("workload traces", *TRACES)
        print("thread traces", *THREAD_TRACES)
        print("threads --workers 8", *MANY_TRACES)
        print("threads --workers 16", *MANY_TRACES)
        print("serial-bulk (opt-in, threads --workers 8 --thread-trace serial-bulk)")
        print("allocation cases", *CASES)
        if comparison:
            print("allocators", *peers)
        return
    names = args.names or (["workloads"] if comparison and args.exe else groups)
    if BULK in names:
        if (
            names != [BULK]
            or args.thread_trace
            or args.workers not in (None, BULK_WORKERS)
        ):
            parser.error("serial-bulk runs alone with eight workers")
        names, args.workers, args.thread_trace = ["threads"], BULK_WORKERS, [BULK]
    if BULK in (args.thread_trace or []):
        if (
            args.workers != BULK_WORKERS
            or args.thread_trace != [BULK]
            or names != ["threads"]
        ):
            parser.error(
                "use serial-bulk or threads --workers 8 --thread-trace serial-bulk"
            )
        if args.samples is not None or args.large_samples is not None:
            parser.error("serial-bulk has a fixed 1 GiB live set")
    if args.freestanding:
        if args.chef and (args.hpc or args.include_hpc):
            parser.error(
                "the provisioned freestanding build needs the compiler's forced include"
            )
        if set(names) != {"threads"} or platform.machine() != "x86_64" or args.duck:
            parser.error(
                "--freestanding requires the amd64 threads group and native compiler"
            )
        if comparison and (
            (not args.allocator and not args.exe) or set(args.allocator or []) - {"abc"}
        ):
            parser.error(
                "--freestanding accepts --allocator abc or a static --exe driver"
            )
    if "single" in names and (args.duck or (comparison and args.exe)):
        parser.error("single builds its own hosted drivers without --duck or --exe")
    if unknown := set(names) - {*groups, "legacy", "single", "threads", *TRACES}:
        parser.error(f"unknown benchmark {sorted(unknown)}, see --list")
    if "legacy" in names and (
        args.quick or args.duck or args.chef or (comparison and args.allocator)
    ):
        parser.error("legacy has fixed sizes, build flags and providers")
    if (
        comparison
        and args.exe
        and set(names) != {"threads"}
        and set(names).intersection({"growth", "allocations", "legacy", "threads"})
    ):
        parser.error("--exe requires threads alone, workloads or specific traces")
    if args.save is not None and not re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", args.save
    ):
        parser.error("--save expects a basename")
    if args.capture and args.output and args.capture.resolve() == args.output.resolve():
        parser.error("--capture and --output need separate paths")
    if "allocations" in names and platform.machine() != "x86_64":
        parser.error("allocation profiles require the x86-64 timestamp counter")
    if args.quick:
        args.case = args.case or ["32", "4096"]
    args.large_pair_samples = 4096 if args.large_samples is None else args.large_samples
    for key, regular, quick in (
        ("samples", 1000000, 2000),
        ("pairs", 7, 1),
        ("repeats", 33, 1),
        ("blocks", None, 1),
        ("budget_mib", 32, 1),
        ("large_samples", 100000, 100000),
    ):
        if getattr(args, key) is None:
            setattr(args, key, quick if args.quick else regular)
    if not (
        1 <= args.samples <= 4000000
        and 1 <= args.budget_mib <= 64
        and min(args.pairs, args.repeats, args.timeout, args.large_samples) > 0
        and (args.blocks is None or args.blocks > 0)
        and 0 < args.first_seed <= 2**32 - args.pairs
    ):
        parser.error("invalid sample count, seed, repetitions, budget or timeout")
    if args.resume and args.cpu is None:
        capture = (
            args.capture
            or LOGS / ("vs" if comparison else "local") / "allocation-profile.json"
        )
        if capture.is_file():
            args.cpu = json.loads(capture.read_text())["experiment"]["cpu"]
    allowed = os.sched_getaffinity(0)
    if any(c is not None and c not in allowed for c in (args.cpu, args.other_cpu)):
        parser.error("CPU is outside the current affinity mask")
    if args.cpu is None or args.other_cpu is None:
        first, second = cpus()
        if args.cpu is None:
            args.cpu = first
        if args.other_cpu is None:
            args.other_cpu = second if args.cpu == first else first
    traces = list(dict.fromkeys(n for n in names if n in TRACES))
    if "workloads" in names and not traces:
        traces = ["tiny32", "page4k"] if args.quick else TRACES
    if args.thread_trace and not {"threads", "single"}.intersection(names):
        parser.error("--thread-trace requires the threads or single group")
    if args.workers and "threads" not in names:
        parser.error("--workers requires the threads group")
    if args.workers in (8, 16) and args.freestanding:
        parser.error("eight and sixteen workers require the hosted driver")
    solo_traces = [trace for trace in THREAD_TRACES if trace.startswith("solo-")]
    worker_traces = MANY_TRACES if args.workers in (8, 16) else THREAD_TRACES
    if args.thread_trace == [BULK]:
        worker_traces = [BULK]
    if args.workers == 2:
        worker_traces = [t for t in worker_traces if t not in solo_traces]
    if args.thread_trace:
        chosen_traces = list(dict.fromkeys(args.thread_trace))
        if "single" in names and not set(chosen_traces).issubset(solo_traces):
            parser.error("single accepts only " + ", ".join(solo_traces))
        if "threads" in names and not set(chosen_traces).issubset(worker_traces):
            parser.error("incompatible thread trace for this worker count, see --list")
        worker_traces = solo_traces = chosen_traces
    if "threads" in names:
        count = args.workers or 2
        args.worker_cpus = worker_cpus(args.cpu, args.other_cpu, count)
        large = any(map(large_trace, worker_traces))
        if (
            len(set(args.worker_cpus)) != count
            or args.samples % count
            or (large and min(args.samples, args.large_pair_samples) % count)
        ):
            parser.error(
                f"threads requires {count} distinct CPUs and samples divisible by {count}"
            )
    jobs = {
        "single": lambda suite: workloads(suite, solo_traces, group="single"),
        "threads": lambda suite: workloads(suite, worker_traces, group="threads"),
        "tree": tree,
        "growth": growth,
        "allocations": allocations,
        "legacy": legacy,
        "workloads": lambda suite: workloads(suite, traces),
    }
    selected = list(dict.fromkeys("workloads" if n in TRACES else n for n in names))
    chosen = comparison(args) if comparison and set(selected) != {"legacy"} else {}
    suite = Suite(args, chosen)
    records = []
    for name in selected:
        print(f"Running {name}", file=sys.stderr, flush=True)
        records.extend(jobs[name](suite))
    if not records:
        raise RuntimeError("no measurements")
    output(records, args)


def run(description=__doc__, comparison=None, peers=()):
    try:
        main(description, comparison, peers)
    except (
        OSError,
        KeyError,
        ValueError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as error:
        sys.exit(f"Benchmark failed: {error}")


if __name__ == "__main__":
    run()
