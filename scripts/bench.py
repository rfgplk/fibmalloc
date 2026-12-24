"""Build isolated drivers and run matched, CPU-pinned allocation traces."""

import hashlib
import json
import math
import os
import platform
import random
import re
import shlex
import statistics
import struct
import subprocess
import sys
import time
from pathlib import Path
from statistics import median

from prepare import (
    ABC,
    BIN,
    BUILD,
    FREESTANDING_FLAGS,
    MICRON,
    ROOT,
    header_digest,
    prepare,
    static_linkage,
)

THREAD_TRACES = [
    f"{mode}-{size}"
    for size in ("32", "mixed", "4k")
    for mode in ("solo", "dual", "swap")
]

TRACES = [
    "tiny16",
    "tiny32",
    "tiny64",
    "tiny128",
    "tiny256",
    "tiny512",
    "small-churn",
    "medium",
    "page4k",
    "page8k",
    "page16k",
    "page32k",
    "page64k",
    "aligned4k",
    "aligned64k",
    "frame",
    "server",
    "compute",
    "extension",
    "remote",
    "c-small",
    "posix4k",
]


def cpu_model():
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        key, _, model = line.partition(":")
        if key.strip() == "model name":
            return model.strip()
    return platform.machine()


def cpus():
    allowed = sorted(os.sched_getaffinity(0))

    siblings = {
        cpu: Path(
            f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list"
        ).read_text()
        for cpu in allowed
    }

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
            sum(load[i] for i in allowed if siblings[i] == siblings[c]),
            load[c],
            -c,
        ),
    )
    first = order[0]
    return first, next(
        (c for c in order[1:] if siblings[c] != siblings[first]), order[-1]
    )


def duck_command(args, name):
    manifest = "benches_vs.duck" if args.comparison else "benches.duck"
    for line in (ROOT / "duckfiles" / manifest).read_text().splitlines():
        terms = line.split()
        if terms and terms[0] == "build" and terms[-1] == name:
            return ["duck", *terms, "-f"]
    raise ValueError(f"{manifest} has no build for {name}")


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
            stats[key] = {
                "abc": statistics.median(old[key] for old, _ in pairs),
                "fib": statistics.median(new[key] for _, new in pairs),
                "ratio": statistics.median(ratios),
                "upper95": samples[math.ceil(0.95 * len(samples)) - 1],
            }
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


MICRON_PROFILES = {
    "abc": ("abc", False),
    "fib": ("fib", False),
    "fib-provisioned": ("fib", True),
}
LABELS = {
    "abc": "abcmalloc",
    "fib": "fibmalloc",
    "fib-provisioned": "fibmalloc (16 MiB)",
}
C_TRACES = {"c-small", "posix4k"}
LOGS = ROOT / "logs"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def process_env():
    env = os.environ.copy()
    for key in ("LD_PRELOAD", "LD_AUDIT", "LD_DEBUG", "LD_DEBUG_OUTPUT"):
        env.pop(key, None)
    env["LD_BIND_NOW"] = "1"
    env["LC_ALL"] = "C"
    return env


def verify_bindings(exe, env, library, symbols, timeout):
    probe = subprocess.run(
        [exe, "--probe"],
        env={**env, "LD_DEBUG": "bindings"},
        capture_output=True,
        text=True,
        timeout=timeout,
        check=True,
    )
    pattern = rf"binding file {re.escape(str(exe))} \[\d+\] to (.+?) \[\d+\]: normal symbol `([^']+)'"
    bindings = {
        symbol: Path(lib).resolve(strict=True)
        for lib, symbol in re.findall(pattern, probe.stderr)
        if symbol in symbols
    }
    if set(bindings) != set(symbols) or len(set(bindings.values())) != 1:
        raise RuntimeError(f"{exe}: unexpected allocator bindings {bindings}")
    provider = next(iter(bindings.values()))
    if library.is_absolute():
        matches = provider == library
    else:
        dynamic = subprocess.check_output(["readelf", "-d", provider], text=True)
        matches = f"Library soname: [{library}]" in dynamic
    if not matches:
        raise RuntimeError(f"{exe}: expected {library}, found {provider}")
    return {
        "library": str(provider),
        "library_sha256": sha256(provider),
        "verified_symbols": symbols,
    }


def check_static(exe):
    if not static_linkage(exe):
        raise ValueError(f"{exe} requires a hosted runtime")


def compile_driver(args, program, backend, provisioned, c_api):
    out = BIN / ("vs" if args.comparison else "benches")
    native = getattr(args, "freestanding", False)
    name = (
        program
        + "-"
        + backend
        + ("-c" if c_api else "")
        + ("-hpc" if provisioned else "")
        + ("-freestanding" if native else "")
    )
    exe = out / name
    metadata = exe.with_suffix(".json")
    if args.no_build:
        info = json.loads(metadata.read_text())
        if info["sha256"] != sha256(exe) or info["micron"] != MICRON:
            raise ValueError(
                f"{exe} differs from its build record or current micron pin"
            )
        if backend == "abc" and info["revision"] != ABC:
            raise ValueError(f"{exe} uses a different abcmalloc pin")
        if native:
            check_static(exe)
        return exe, info

    out.mkdir(parents=True, exist_ok=True)
    external = backend == "external"
    tree = prepare("fib" if external else backend)
    flags = ["-pthread", "-DABCMALLOC_DISABLE"]
    startup = []
    if native:
        flags = [*FREESTANDING_FLAGS, "-DMICRON_ABC_MT=1"]
        if provisioned:
            # NOTE: startup and the worker driver must use the same arena layout
            flags.extend(["-include", str(ROOT / "benches/bench_provision.hpp")])
        startup = [str(tree / "start/start.s"), str(tree / "start/start.cpp"), "-lgcc"]
    elif external:
        flags.extend(["-DFIBMALLOC_BENCH_EXTERNAL_C", "-fno-builtin"])
    elif c_api:
        flags = ["-pthread", "-DFIBMALLOC_BENCH_C", "-fno-builtin"]
    command = [
        *shlex.split(os.environ.get("CXX", "g++")),
        "-std=c++23",
        "-O3",
        "-march=native",
        "-w",
        *flags,
        "-DMICRON_ABCMALLOC_STD=1",
        "-I" + str(tree),
        *(["-DFIBMALLOC_BENCH_PROVISIONED"] if provisioned else []),
        "-I" + str((BUILD / "reference" if backend == "abc" else ROOT) / "src"),
        str(ROOT / "benches" / (program + ".cpp")),
        *startup,
        "-o",
        str(exe),
    ]
    if args.duck:
        command = duck_command(args, name)
    print(f"Building {name}", file=sys.stderr, flush=True)
    subprocess.run(command, cwd=ROOT, check=True, stdout=sys.stderr)
    if native:
        check_static(exe)
    info = {
        "command": command,
        "sha256": sha256(exe),
        "micron": MICRON,
        "compiler": subprocess.check_output(
            ["g++" if args.duck else command[0], "--version"], text=True
        ).splitlines()[0],
    }
    if not external and program != "fib_tree":
        sections = subprocess.check_output(["readelf", "-SW", exe], text=True)
        found = [b for b in ("abc", "fib") if f".micron.{b}malloc " in sections]
        if found != [backend]:
            raise RuntimeError(f"{exe}: unexpected allocator descriptor {found}")
        info["headers"] = header_digest(backend)
        if backend == "abc":
            info["revision"] = ABC
    metadata.write_text(json.dumps(info) + "\n")
    return exe, info


class Suite:
    def __init__(self, args, peers):
        self.args = args
        self.peers = peers
        self.drivers = {}
        self.mode = "vs" if args.comparison else "local"
        self.logs = LOGS / self.mode
        self.logs.mkdir(parents=True, exist_ok=True)

    def profiles(self, both=False):
        fib = (
            ["fib", "fib-provisioned"]
            if both
            else ["fib-provisioned" if self.args.hpc else "fib"]
        )
        return [*fib, *self.peers]

    def driver(self, program, profile, c_api=False):
        custom = self.peers.get(profile)
        if isinstance(custom, Path):
            if self.args.freestanding:
                check_static(custom)
            return (
                custom,
                process_env(),
                {"path": str(custom), "sha256": sha256(custom)},
            )
        backend, provisioned = MICRON_PROFILES.get(profile, ("external", False))
        key = program, backend, provisioned, c_api and backend != "external"
        if key not in self.drivers:
            self.drivers[key] = compile_driver(self.args, *key)
        exe, info = self.drivers[key]
        env = process_env()
        if backend == "external":
            library, commit = self.peers[profile]
            if profile != "glibc":
                env["LD_PRELOAD"] = str(library)
            if profile == "libumem":
                env["LD_LIBRARY_PATH"] = str(library.parent)
            symbols = ["malloc", "free"]
            if program not in ("fib_growth", "fib_threads"):
                symbols.append("posix_memalign")
            if program == "allocation_profile":
                symbols.append("malloc_usable_size")
            info = dict(
                info,
                revision=commit,
                **verify_bindings(exe, env, library, symbols, self.args.timeout),
            )
        return exe, env, info

    def run(self, driver, *argv):
        exe, env, _ = driver
        native = self.args.freestanding
        result = subprocess.check_output(
            [exe, *map(str, argv)], env=env, text=not native, timeout=self.args.timeout
        )
        if not native:
            return result
        # the static driver writes counters directly after both workers have joined
        fields = [
            "n",
            "workers",
            "p50",
            "p99",
            "p999",
            "max",
            "ns",
            "cpu_ns",
            "peak_kib",
            "retained_kib",
            "minflt",
            "involuntary",
            "boot_ns",
            "boot_minflt",
            "cold_ns",
            "cold_minflt",
        ]
        counters = struct.Struct(f"<{len(fields)}Q")
        if len(result) != counters.size:
            raise ValueError(f"{exe} returned an invalid freestanding counter record")
        row = dict(zip(fields, counters.unpack(result), strict=True))
        if row["n"] != argv[1] or row["workers"] != (
            1 if argv[0].startswith("solo-") else 2
        ):
            raise ValueError(f"{exe} returned an inconsistent worker or sample count")
        for key in ("ns", "cpu_ns"):
            row[key] = round(row[key] / row["n"], 3)
        return json.dumps(row)

    def record(self, benchmark, section, op, profile, n, metrics, **extra):
        return dict(
            benchmark=benchmark,
            section=section,
            op=op,
            impl=LABELS.get(profile, profile),
            n=n,
            cpu=self.args.cpu,
            metrics=metrics,
            **extra,
        )


def rotate(order, index):
    offset = index % len(order)
    return order[offset:] + order[:offset]


def workloads(suite, traces, threaded=False):
    args = suite.args
    profiles = suite.profiles()
    group = "threads" if threaded else "workloads"
    drivers = {
        (p, c): suite.driver("fib_threads" if threaded else "fib_workloads", p, c)
        for p in profiles
        for c in sorted({trace in C_TRACES for trace in traces})
    }
    rows = []
    for pair in range(args.pairs):
        if threaded:
            print(f"Thread round {pair + 1}/{args.pairs}", file=sys.stderr, flush=True)
        for index, trace in enumerate(traces):
            order = rotate(profiles, pair + index)
            row = {
                "trace": trace,
                "pair": pair,
                "seed": args.first_seed + pair,
                "order": order,
            }
            for profile in order:
                driver = drivers[profile, trace in C_TRACES]
                result = json.loads(
                    suite.run(
                        driver,
                        trace,
                        args.samples,
                        row["seed"],
                        args.cpu,
                        args.other_cpu,
                    )
                )
                if result["n"] != args.samples or result["ns"] <= 0:
                    raise ValueError(
                        f"{profile}: invalid sample count or time for {trace}"
                    )
                row[profile] = result
            rows.append(row)

    for trace in traces:
        paired = [r for r in rows if r["trace"] == trace]
        for profile in profiles:
            samples = [
                dict(
                    pair=r["pair"],
                    seed=r["seed"],
                    position=r["order"].index(profile),
                    **r[profile],
                )
                for r in paired
            ]

            def mid(key, samples=samples):
                return median(sample[key] for sample in samples)

            yield suite.record(
                group,
                "worker pairs, latency in ticks"
                if threaded
                else "warm workloads, median per process, latency in ticks",
                trace,
                profile,
                args.samples,
                {
                    "p50": mid("p50"),
                    "p99": mid("p99"),
                    "p99.9": mid("p999"),
                    "ns/op": mid("ns"),
                    **(
                        {"CPU ns/op": mid("cpu_ns"), "M pairs/s": 1000 / mid("ns")}
                        if threaded
                        else {}
                    ),
                    "peak KiB": mid("peak_kib"),
                    "end KiB": mid("retained_kib"),
                },
                other_cpu=args.other_cpu,
                samples=samples,
                **(
                    {
                        "cpu_model": cpu_model(),
                        "kernel": platform.release(),
                        "loadavg": os.getloadavg(),
                    }
                    if threaded
                    else {}
                ),
                build=drivers[profile, trace in C_TRACES][2],
            )
            if profile != profiles[0]:
                ratios = {
                    label: median(r[profiles[0]][key] / r[profile][key] for r in paired)
                    for key, label in (
                        ("p50", "p50"),
                        ("p999", "p99.9"),
                        ("ns", "ns/op"),
                        ("peak_kib", "peak RSS"),
                    )
                }
                if threaded:
                    ratios["CPU ns/op"] = median(
                        r[profiles[0]]["cpu_ns"] / r[profile]["cpu_ns"] for r in paired
                    )
                yield suite.record(
                    group,
                    "median paired ratios, fibmalloc / peer, N in pairs",
                    trace,
                    profile,
                    args.pairs,
                    ratios,
                )
            if threaded:
                yield suite.record(
                    group,
                    "slowest worker boot and cold fill (256 grants each), summed faults",
                    trace,
                    profile,
                    256,
                    {
                        "boot us": mid("boot_ns") / 1000,
                        "boot faults": mid("boot_minflt"),
                        "cold us": mid("cold_ns") / 1000,
                        "cold faults": mid("cold_minflt"),
                    },
                )
            elif profile in MICRON_PROFILES:
                yield suite.record(
                    group,
                    "worker startup and warmup",
                    trace,
                    profile,
                    8192,
                    {
                        "boot ticks": mid("boot_ticks"),
                        "boot faults": mid("boot_minflt"),
                        "warm ns": mid("warm_ns"),
                        "warm faults": mid("warm_minflt"),
                    },
                )
    if "abc" in profiles:
        fib = profiles[0]
        matched = [
            {
                "trace": r["trace"],
                "pair": r["pair"],
                "seed": r["seed"],
                "order": r["order"],
                "abc": r["abc"],
                "fib": r[fib],
            }
            for r in rows
        ]
        report = {
            "headers": drivers[fib, traces[0] in C_TRACES][2]["headers"],
            "profile": "16 MiB per worker" if args.hpc else "default",
            "cpus": [args.cpu, args.other_cpu],
            "samples": args.samples,
            "pairs": args.pairs,
            "kernel": platform.release(),
            "cpu_model": cpu_model(),
            "loadavg": list(os.getloadavg()),
            "compiler": drivers[fib, traces[0] in C_TRACES][2]["compiler"],
            "rows": matched,
            "summary": summarize(matched, args),
        }
        name = "provisioned" if args.hpc else "default"
        if threaded:
            name = "threads-" + name
        (suite.logs / f"{name}.json").write_text(
            json.dumps(report, allow_nan=False) + "\n"
        )


def tree(suite):
    driver = suite.driver("fib_tree", "fib")
    driver[1]["ABCMALLOC_BENCH_CPU"] = str(suite.args.cpu)
    records = [json.loads(line) for line in suite.run(driver).splitlines()]
    if [r["op"] for r in records] != ["init", "split", "fill"]:
        raise ValueError("incomplete tree measurements")
    for row in records:
        yield suite.record(
            "tree",
            "Fibonacci tree, per tree or take/release pair",
            row["op"],
            "fib",
            row["n"],
            {"ns/op": row["wall"], "cpu ns/op": row.get("cpu")},
            build=driver[2],
        )
