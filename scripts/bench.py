#!/usr/bin/env python3
"""alternate pinned processes and bootstrap the paired latency ratios"""

import argparse
import json
import math
import os
from pathlib import Path
import random
import statistics
import platform
import time
import subprocess
from prepare import BUILD, ROOT, header_digest, prepare

TRACES = (
    "tiny16 tiny32 tiny64 tiny128 tiny256 tiny512 small-churn medium page4k page8k page16k "
    "page32k page64k aligned4k aligned64k frame server compute extension remote c-small posix4k"
).split()


def cpu_model():
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        key, _, model = line.partition(":")
        if key.strip() == "model name":
            return model.strip()
    return platform.machine()


def cpus():
    allowed = sorted(os.sched_getaffinity(0))

    def siblings(cpu):
        return Path(
            f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list"
        ).read_text()

    def cpu_times():
        result = {}
        for line in Path("/proc/stat").read_text().splitlines():
            fields = line.split()
            if fields and fields[0][3:].isdigit() and fields[0].startswith("cpu"):
                times = list(map(int, fields[1:9]))
                result[int(fields[0][3:])] = (
                    sum(times) - times[3] - times[4],
                    sum(times),
                )
        return result

    start = cpu_times()
    time.sleep(0.5)
    end = cpu_times()
    load = {
        i: (end[i][0] - start[i][0]) / max(1, end[i][1] - start[i][1]) for i in allowed
    }
    order = sorted(
        allowed,
        key=lambda c: (
            sum(load[i] for i in allowed if siblings(i) == siblings(c)),
            load[c],
            -c,
        ),
    )
    first = order[0]
    return first, next((c for c in order[1:] if siblings(c) != siblings(first)), first)


def build(backend, c_api, provisioned, program="fib_workloads", *, commands=None):
    tree = prepare(backend)
    out = (
        BUILD
        / "bench"
        / (
            program
            + "-"
            + backend
            + ("-c" if c_api else "")
            + ("-hpc" if provisioned else "")
        )
    )
    out.parent.mkdir(exist_ok=True)
    profile = []
    if provisioned and backend == "fib":
        demand = [0] * 129
        for capacity in [
            *range(32, 513, 32),
            576,
            768,
            1024,
            1280,
            1536,
            2048,
            2560,
            3072,
            4096,
        ]:
            demand[capacity // 32] = 32
        profile = [
            "-DFIBMALLOC_BYTES_PER_WORKER=16777216",
            "-DFIBMALLOC_CLASS_DEMAND={" + ",".join(map(str, demand)) + "}",
        ]
    command = [
        os.environ.get("CXX", "g++"),
        "-std=c++23",
        "-O3",
        "-march=native",
        "-w",
        "-pthread",
        *(
            ["-DFIBMALLOC_BENCH_C", "-fno-builtin"]
            if c_api
            else ["-DABCMALLOC_DISABLE"]
        ),
        "-DMICRON_ABCMALLOC_STD=1",
        "-I" + str(tree),
        *profile,
        "-I" + str((ROOT if backend == "fib" else BUILD / "reference") / "src"),
        str(ROOT / "benches" / (program + ".cpp")),
        "-o",
        str(out),
    ]
    subprocess.run(command, check=True)
    if commands is not None:
        commands.append(command)
    return out


def summarize(rows, a):
    result = {}
    rng = random.Random(19073)
    for name in sorted({r["trace"] for r in rows}):
        pairs = [(r["abc"], r["fib"]) for r in rows if r["trace"] == name]
        stats = {}
        for key in ["p50", "p99", "p999", "ns", "peak_kib", "retained_kib"]:
            ratios = [new[key] / old[key] for old, new in pairs]
            samples = sorted(
                statistics.median(rng.choices(ratios, k=len(ratios)))
                for _ in range(5000)
            )
            stats[key] = dict(
                abc=statistics.median(old[key] for old, _ in pairs),
                fib=statistics.median(new[key] for _, new in pairs),
                ratio=statistics.median(ratios),
                upper95=samples[math.ceil(0.95 * len(samples)) - 1],
            )
        stats["passes"] = (
            a.pairs >= 7
            and a.samples >= 1000000
            and stats["p50"]["upper95"] < 1
            and stats["p999"]["upper95"] < 1
            and stats["ns"]["upper95"] < 1
        )
        stats["rss_within_10pct"] = stats["peak_kib"]["upper95"] <= 1.10
        result[name] = stats
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "traces", nargs="*", help="defaults to all fixed and application workloads"
    )
    ap.add_argument("--pairs", type=int, default=7)
    ap.add_argument("--samples", type=int, default=1000000)
    ap.add_argument(
        "--hpc",
        action="store_true",
        help="provision 16 MiB and 32 slots per small size class on each fib worker",
    )
    ap.add_argument("--out", type=Path, default=BUILD / "benchmark.json")
    ap.add_argument("--first-seed", type=int, default=902314)
    ap.add_argument("--cpu", type=int)
    ap.add_argument("--other-cpu", type=int)
    a = ap.parse_args()
    traces = a.traces or TRACES
    if not set(traces) <= set(TRACES) or min(a.pairs, a.samples) < 1:
        ap.error("invalid trace, pair count or sample count")
    c_traces = {"c-small", "posix4k"}
    binaries = {
        (b, c): build(b, c, a.hpc)
        for b in ["abc", "fib"]
        for c in sorted({t in c_traces for t in traces})
    }
    cpu, other = cpus()
    if a.cpu is not None:
        cpu = a.cpu
    if a.other_cpu is not None:
        other = a.other_cpu
    report = dict(
        headers=header_digest("fib"),
        profile="16 MiB per worker" if a.hpc else "default",
        cpus=[cpu, other],
        samples=a.samples,
        pairs=a.pairs,
        kernel=platform.release(),
        cpu_model=cpu_model(),
        compiler=subprocess.check_output(
            [os.environ.get("CXX", "g++"), "--version"], text=True
        ).splitlines()[0],
        loadavg=list(os.getloadavg()),
        rows=[],
    )
    a.out.parent.mkdir(parents=True, exist_ok=True)
    for i in range(a.pairs):
        for j, t in enumerate(traces):
            row = dict(trace=t, pair=i, seed=a.first_seed + i)
            for backend in ["abc", "fib"] if (i + j) % 2 == 0 else ["fib", "abc"]:
                v = subprocess.check_output(
                    [
                        binaries[backend, t in c_traces],
                        t,
                        str(a.samples),
                        str(row["seed"]),
                        str(cpu),
                        str(other),
                    ],
                    text=True,
                    timeout=240,
                )
                row[backend] = json.loads(v.strip().splitlines()[-1])
            report["rows"].append(row)
            a.out.write_text(json.dumps(report, indent=2) + "\n")
            print(
                t,
                i + 1,
                "abc/fib p50",
                row["abc"]["p50"],
                row["fib"]["p50"],
                "p99.9",
                row["abc"]["p999"],
                row["fib"]["p999"],
                flush=True,
            )
    report["summary"] = summarize(report["rows"], a)
    a.out.write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(0 if all(r["passes"] for r in report["summary"].values()) else 1)
