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

LARGE_SIZES = {"65m": "65 MB", "128m": "128 MB"}
THREAD_SIZES = {
    "32": "32 B",
    "mixed": "Mixed",
    "4k": "4 KiB",
    "64k": "64 KiB",
    **LARGE_SIZES,
}
THREAD_TRACES = [
    f"{mode}-{size}" for size in THREAD_SIZES for mode in ("solo", "dual", "swap")
]

MANY_TRACES = [f"{mode}-{size}" for size in THREAD_SIZES for mode in ("many", "swap")]
BULK = "serial-bulk"
BULK_WORKERS = 8
BLOCK_BYTES = 4096
CHUNK_BYTES = 256 << 20
CHUNKS = 4
BULK_BLOCKS = CHUNKS * CHUNK_BYTES // BLOCK_BYTES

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


def core(cpu):
    return Path(
        f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list"
    ).read_text()


def worker_cpus(first, second, count):
    selected = [first, second]
    if count == 2:
        return selected
    remaining = sorted(os.sched_getaffinity(0) - set(selected), reverse=True)
    used = {core(cpu) for cpu in selected}
    for cpu in remaining:
        siblings = core(cpu)
        if siblings not in used:
            selected.append(cpu)
            used.add(siblings)
            if len(selected) == count:
                return selected
    # Fall back to logical siblings if the affinity mask spans fewer cores.
    selected.extend(cpu for cpu in remaining if cpu not in selected)
    return selected[:count]


def cpus():
    allowed = sorted(os.sched_getaffinity(0))
    siblings = {cpu: core(cpu) for cpu in allowed}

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


def chef_command(source, exe, tree, includes, defines, *, native=False):
    command = [
        "chef",
        "build",
        "--wait",
        "--no-color",
        str(source),
        "--std",
        "c++23",
        "--perf",
        "--fp",
        "--no-ssp",
        "--no-lto",
        "-i",
        str(tree),
        "-i",
        str(includes),
    ]
    for define in defines:
        command.extend(["--def", define])
    if native:
        command.extend(["-k", "-s", "--start", str(tree / "start"), "--lib", "gcc"])
    return [*command, "-o", str(exe.parent), exe.name]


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
            and all(row["n"] >= 1000000 for pair in pairs for row in pair)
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
    "fib-single": "fibmalloc (locks off)",
    "fib-provisioned-single": "fibmalloc (16 MiB, locks off)",
    "abc-single": "abcmalloc (locks off)",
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


def single_thread_flags(backend, out):
    flags = ["-DMICRON_ABC_SINGLE_THREADED"]
    if backend == "abc":
        # The pinned abcmalloc profile only exposes this switch via a custom header.
        config = (BUILD / "reference/src/config_amd64.hpp").read_text()
        gate = "#if defined(__micron_freestanding) && !defined(MICRON_ABC_MT)"
        if config.count(gate) != 1:
            raise ValueError("abcmalloc: missing threading configuration")
        header = out / "abc_single_thread.hpp"
        header.write_text(
            config.replace(gate, "#if defined(MICRON_ABC_SINGLE_THREADED)")
        )
        flags.append(f'-DABCMALLOC_CONFIG_HEADER="{header}"')
    return flags


def compile_driver(args, program, backend, provisioned, c_api, locks_off=False):
    out = BIN / ("vs" if args.comparison else "benches")
    native = getattr(args, "freestanding", False)
    single = program == "fib_single"
    if locks_off and (not single or backend == "external"):
        raise ValueError("only a single-thread micron driver can disable locking")
    name = (
        program
        + "-"
        + backend
        + ("-c" if c_api else "")
        + ("-hpc" if provisioned else "")
        + ("-no-locks" if locks_off else "")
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
        if program in ("fib_threads", "fib_single") and backend != "external":
            if info.get("headers") != header_digest(backend):
                raise ValueError(f"{exe} uses different allocator headers")
            if single and info.get("thread_safe") != (not locks_off):
                raise ValueError(f"{exe} uses different locking")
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
    if single:
        flags.append("-DFIBMALLOC_BENCH_SINGLE")
        if locks_off:
            flags.extend(single_thread_flags(backend, out))
    source = "fib_threads" if single else program
    includes = (BUILD / "reference" if backend == "abc" else ROOT) / "src"
    source = ROOT / "benches" / (source + ".cpp")
    flags.append("-DMICRON_ABCMALLOC_STD=1")
    if provisioned:
        flags.append("-DFIBMALLOC_BENCH_PROVISIONED")
    command = [
        *shlex.split(os.environ.get("CXX", "g++")),
        "-std=c++23",
        "-O3",
        "-march=native",
        "-w",
        *flags,
        "-I" + str(tree),
        "-I" + str(includes),
        str(source),
        *startup,
        "-o",
        str(exe),
    ]
    if args.duck:
        command = duck_command(args, name)
    elif args.chef:
        command = chef_command(
            source,
            exe,
            tree,
            includes,
            [flag[2:] for flag in flags if flag.startswith("-D")],
            native=native,
        )
    print(f"Building {name}", file=sys.stderr, flush=True)
    subprocess.run(command, cwd=ROOT, check=True, stdout=sys.stderr)
    if native:
        check_static(exe)
    info = {
        "command": command,
        "sha256": sha256(exe),
        "micron": MICRON,
        "compiler": subprocess.check_output(
            ["g++" if args.duck or args.chef else command[0], "--version"], text=True
        ).splitlines()[0],
    }
    if not external and program != "fib_tree":
        sections = subprocess.check_output(["readelf", "-SW", exe], text=True)
        found = [b for b in ("abc", "fib") if f".micron.{b}malloc " in sections]
        if found != [backend]:
            raise RuntimeError(f"{exe}: unexpected allocator descriptor {found}")
        info["headers"] = header_digest(backend)
        if single:
            info["thread_safe"] = not locks_off
            if backend == "abc" and locks_off:
                info["config_sha256"] = sha256(out / "abc_single_thread.hpp")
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
        locks_off = program == "fib_single" and profile.endswith("-single")
        base = profile.removesuffix("-single") if locks_off else profile
        backend, provisioned = MICRON_PROFILES.get(base, ("external", False))
        key = program, backend, provisioned, c_api and backend != "external", locks_off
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
            if program not in ("fib_growth", "fib_threads", "fib_single"):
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
        if argv[0] == "--clock":
            if len(result) != 16:
                raise ValueError(f"{exe} returned an invalid clock record")
            return " ".join(map(str, struct.unpack("<2Q", result)))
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
        if len(result) == (len(fields) + 3) * 8:
            fields += ["cycles", "instructions", "coverage_ppm"]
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


def large_trace(trace):
    return trace.rpartition("-")[2] in LARGE_SIZES


def fill_grants(trace):
    if trace == BULK:
        return BULK_BLOCKS // BULK_WORKERS
    return 1 if large_trace(trace) else 256


def bulk_peak(sample):
    # VmHWM read after join can be smaller than an earlier VmRSS observation.
    return max(sample["hwm_kib"], sample["retained_kib"], *sample["rss_kib"])


def bulk_rss_column(phase):
    return f"RSS #{phase} MiB" if phase else "RSS fill MiB"


def bulk_metrics(samples):
    for sample in samples:
        if (
            sample["workers"] != BULK_WORKERS
            or sample["n"] != BULK_BLOCKS
            or sample["block_bytes"] != BLOCK_BYTES
            or sample["chunk_bytes"] != CHUNK_BYTES
            or len(sample["chunk_ns"]) != CHUNKS
            or len(sample["rss_kib"]) != CHUNKS + 1
            or sample["peak_kib"] != bulk_peak(sample)
            or min(sample["fill_ns"], *sample["chunk_ns"], *sample["rss_kib"]) <= 0
            or abs(sum(sample["chunk_ns"]) / BULK_BLOCKS - sample["ns"]) > 0.00051
        ):
            raise ValueError("invalid serial/bulk phase counts, times or RSS")
    return {
        "fill ms": median(s["fill_ns"] for s in samples) / 1e6,
        **{
            f"free {i + 1} ms": median(s["chunk_ns"][i] for s in samples) / 1e6
            for i in range(CHUNKS)
        },
        "free ms": median(sum(s["chunk_ns"]) for s in samples) / 1e6,
        **{
            bulk_rss_column(i): median(s["rss_kib"][i] for s in samples) / 1024
            for i in range(CHUNKS + 1)
        },
    }


def paired_ratios(pairs, threaded):
    """Divide within each matched round before taking the median."""
    fields = {
        "p50": "p50",
        "p99.9": "p999",
        "ns/op": "ns",
        "peak RSS": "peak_kib",
    }
    if threaded:
        fields["CPU ns/op"] = "cpu_ns"
        if all(r.get("cycles") for pair in pairs for r in pair):
            fields["core cycles/op"] = "cycles"
    return {
        label: median(fib[key] / peer[key] for fib, peer in pairs)
        for label, key in fields.items()
    }


def workloads(suite, traces, group="workloads"):
    args = suite.args
    profiles = suite.profiles(both=args.include_hpc)
    threaded = group in ("single", "threads")
    if group == "single":
        profiles += [p + "-single" for p in profiles if p in MICRON_PROFILES]
    drivers = {
        (p, c): suite.driver("fib_" + group, p, c)
        for p in profiles
        for c in sorted({trace in C_TRACES for trace in traces})
    }
    pins = args.worker_cpus if group == "threads" else [args.cpu, args.other_cpu]
    clock = []
    if threaded:
        for _ in range(5):
            elapsed, ticks = map(
                int, suite.run(drivers[profiles[0], False], "--clock", args.cpu).split()
            )
            if min(elapsed, ticks) <= 0:
                raise ValueError("clock calibration did not advance")
            clock.append({"ns": elapsed, "ticks": ticks})
        ns_per_tick = median(r["ns"] / r["ticks"] for r in clock)
    rows = []
    for pair in range(args.pairs):
        if threaded:
            print(f"Thread round {pair + 1}/{args.pairs}", file=sys.stderr, flush=True)
        for index, trace in enumerate(traces):
            count = BULK_BLOCKS if trace == BULK else args.samples
            if large_trace(trace):
                count = min(count, args.large_pair_samples)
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
                        count,
                        row["seed"],
                        *pins,
                    )
                )
                if result["n"] != count or result["ns"] <= 0:
                    raise ValueError(
                        f"{profile}: invalid sample count or time for {trace}"
                    )
                expected = 1 if trace.startswith("solo-") else len(pins)
                if threaded and result["workers"] != expected:
                    raise ValueError(f"{profile}: wrong worker count for {trace}")
                if trace == BULK:
                    result["hwm_kib"] = result["peak_kib"]
                    result["peak_kib"] = bulk_peak(result)
                row[profile] = result
            rows.append(row)

    for trace in traces:
        paired = [r for r in rows if r["trace"] == trace]
        bulk = trace == BULK
        section = "warm workloads, median per process, latency in ticks"
        if threaded:
            section = "worker pairs, percentiles in ticks unless marked ns"
        if bulk:
            section = "serial/bulk, per free, percentiles in ticks unless marked ns"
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

            events = {}
            if threaded:
                for field, column in (
                    ("cycles", "core cycles/op"),
                    ("instructions", "instructions/op"),
                ):
                    if all(sample.get(field) for sample in samples):
                        events[column] = mid(field) / samples[0]["n"]

            yield suite.record(
                group,
                section,
                trace,
                profile,
                samples[0]["n"],
                {
                    "p50": mid("p50"),
                    "p99": mid("p99"),
                    "p99.9": mid("p999"),
                    **(
                        {
                            "p50 ns": mid("p50") * ns_per_tick,
                            "p99.9 ns": mid("p999") * ns_per_tick,
                        }
                        if clock
                        else {}
                    ),
                    "ns/op": mid("ns"),
                    **events,
                    **(
                        {
                            "CPU ns/op": mid("cpu_ns"),
                            "M frees/s" if bulk else "M pairs/s": 1000 / mid("ns"),
                        }
                        if threaded
                        else {}
                    ),
                    "peak KiB": mid("peak_kib"),
                    "end KiB": mid("retained_kib"),
                    **(bulk_metrics(samples) if bulk else {}),
                },
                other_cpu=args.other_cpu,
                samples=samples,
                **({"clock": clock, "ns_per_tick": ns_per_tick} if clock else {}),
                **(
                    {
                        "cpus": pins[: samples[0]["workers"]],
                        "cpu_model": cpu_model(),
                        "kernel": platform.release(),
                        "loadavg": os.getloadavg(),
                    }
                    if threaded
                    else {}
                ),
                build=drivers[profile, trace in C_TRACES][2],
            )
            off = group == "single" and profile.endswith("-single")
            fib = profiles[0] + ("-single" if off else "")
            if profile != fib:
                yield suite.record(
                    group,
                    f"median paired ratios, {LABELS[fib]} / peer, N in pairs",
                    trace,
                    profile,
                    args.pairs,
                    paired_ratios([(r[fib], r[profile]) for r in paired], threaded),
                )
            if threaded:
                yield suite.record(
                    group,
                    "slowest worker boot and cold fill (N grants each), summed faults",
                    trace,
                    profile,
                    fill_grants(trace),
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
    suffixes = ("", "-single") if group == "single" else ("",)
    for suffix in suffixes:
        if "abc" + suffix not in profiles:
            continue
        fib = profiles[0] + suffix
        matched = [
            {
                "trace": r["trace"],
                "pair": r["pair"],
                "seed": r["seed"],
                "order": r["order"],
                "abc": r["abc" + suffix],
                "fib": r[fib],
            }
            for r in rows
        ]
        report = {
            "headers": drivers[fib, traces[0] in C_TRACES][2]["headers"],
            "profile": LABELS[fib]
            if group == "single"
            else ("16 MiB per worker" if args.hpc else "default"),
            "cpus": pins[:1] if group == "single" else pins,
            "samples": BULK_BLOCKS if traces == [BULK] else args.samples,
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
            prefix = f"threads-{len(pins)}" if len(pins) > 2 else group
            if traces == [BULK]:
                prefix = BULK
            name = prefix + "-" + name
        if suffix:
            name += "-no-locks"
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
