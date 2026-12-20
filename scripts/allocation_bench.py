"""Capture and validate fresh-process warm, fragmented and packed allocation sweeps."""

import json
import os
import platform
import signal
import subprocess
import sys
from datetime import UTC, datetime
from statistics import median

from bench import MICRON_PROFILES, cpu_model, process_env, rotate, sha256
from prepare import ABC, MICRON, ROOT

# combine the fixed sizes from both allocation sweeps
SIZES = (
    16,
    32,
    64,
    128,
    256,
    512,
    1024,
    4096,
    8192,
    16384,
    32768,
    65536,
    256 << 10,
    1 << 20,
    4 << 20,
    16 << 20,
)
CASES = {str(size): (size, 0) for size in SIZES} | {
    "aligned4k": (4096, 4096),
    "aligned64k": (65536, 65536),
}
MODES = ("hot", "fragmented", "packed")
PERCENTILES = (
    "min",
    "p01",
    "p10",
    "p50",
    "p90",
    "p95",
    "p99",
    "p995",
    "p999",
    "p9999",
    "max",
)


def write_report(destination, report):
    temp = destination.with_suffix(".tmp")
    temp.write_text(json.dumps(report, separators=(",", ":"), allow_nan=False) + "\n")
    temp.replace(destination)


def capture(driver, profile, mode, case, cpu, budget, timeout):
    exe, env, _ = driver
    argv = [
        str(exe),
        mode,
        str(case["size_bytes"]),
        str(case["alignment_bytes"]),
        str(cpu),
        str(case["warm_samples"]),
        str(budget),
    ]
    try:
        output = subprocess.run(
            argv, env=env, capture_output=True, check=True, text=True, timeout=timeout
        )
    except subprocess.CalledProcessError as e:
        raise RuntimeError(
            f"{' '.join(argv)} exited {e.returncode}\n{e.stderr}{e.stdout}"
        ) from e

    data = {"memory": {}, "latency": {}}
    for line in output.stdout.splitlines():
        record = json.loads(line)
        kind = record.pop("type")
        if kind in ("memory", "latency"):
            phase = record.pop("phase")
            if phase in data[kind]:
                raise ValueError(f"{argv}: duplicate {kind} phase {phase}")
            data[kind][phase] = record
        elif kind in ("clock", "roundtrip") and kind not in data:
            data[kind] = record
        else:
            raise ValueError(f"{argv}: unexpected record {kind}")

    clock = data["clock"]
    if clock["cpu"] != cpu or not 0 < clock["ns_per_tick"] < 100:
        raise ValueError(f"{argv}: invalid clock calibration or CPU")
    phases = {
        "hot": ((), ("alloc", "free", "roundtrip", "clock")),
        "fragmented": (
            ("start", "boot", "full", "holes", "refilled", "released"),
            ("full", "refilled"),
        ),
        "packed": (("start", "boot", "half", "packed", "released"), ("half", "packed")),
    }
    memory, latency = phases[mode]
    if profile not in MICRON_PROFILES:
        memory = tuple(phase for phase in memory if phase != "boot")
    for sample in data["memory"].values():
        if (sample["backing_bytes"] is None) != (
            profile not in MICRON_PROFILES
        ) or sample["granted_bytes"] < sample["requested_bytes"]:
            raise ValueError(f"{argv}: inconsistent usable size or backing")
    if set(data["memory"]) != set(memory) or set(data["latency"]) != set(latency):
        raise ValueError(f"{argv}: incomplete measurements")
    if mode == "hot" and (
        data["roundtrip"]["samples"] != case["warm_samples"]
        or any(
            item["samples"] != case["warm_samples"] for item in data["latency"].values()
        )
    ):
        raise ValueError(f"{argv}: short latency sample")
    return data


def per_roundtrip(row, event):
    enabled, running = row["enabled_ns"], row["running_ns"]
    if row["perf_errno"] or not enabled or running < 0.99 * enabled:
        return None
    if not row.get(event):
        return None
    return row[event] * enabled / (running * row["samples"])


def check_live_set(runs, request, budget):
    count = min(32768, max(4, budget // request & ~3))
    spread = runs["fragmented"]["memory"]
    packed = runs["packed"]["memory"]
    expected = (
        (spread["full"], count, count * request),
        (spread["holes"], count // 2, count * request // 2),
        (spread["refilled"], count * 3 // 4, count * request),
        (packed["half"], count // 2, count * request // 2),
        (packed["packed"], count * 3 // 4, count * request),
        (spread["released"], 0, 0),
        (packed["released"], 0, 0),
    )
    for sample, objects, requested in expected:
        if (sample["live_objects"], sample["requested_bytes"]) != (objects, requested):
            raise ValueError(f"mismatched live payload for request {request}: {sample}")


def capture_cell(binaries, order, case, cpu, budget, timeout):
    runs = {profile: {} for profile in binaries}
    for mode in MODES:
        for profile in order:
            runs[profile][mode] = capture(
                binaries[profile], profile, mode, case, cpu, budget, timeout
            )
    for levels in runs.values():
        check_live_set(levels, case["size_bytes"], budget)
    return runs


def allocations(suite):
    args = suite.args
    profiles = suite.profiles(both=True)
    blocks = args.blocks or len(profiles)
    destination = args.capture or suite.logs / "allocation-profile.json"
    cpu = args.cpu
    requested_cases = set(args.case or CASES)
    cases = [
        {
            "name": name,
            "size_bytes": size,
            "alignment_bytes": alignment,
            "warm_samples": min(args.samples, args.large_samples)
            if size >= 256 << 10
            else args.samples,
        }
        for name, (size, alignment) in sorted(CASES.items(), key=lambda item: item[1])
        if name in requested_cases
    ]
    destination.parent.mkdir(parents=True, exist_ok=True)
    old = (
        json.loads(destination.read_text())
        if args.resume and destination.is_file()
        else None
    )
    binaries = {p: suite.driver("allocation_profile", p) for p in profiles}
    builds = {p: driver[2] for p, driver in binaries.items()}
    env = process_env()
    experiment = {
        "cpu": cpu,
        "cases": cases,
        "blocks": blocks,
        "budget_bytes": args.budget_mib << 20,
        "cpu_model": cpu_model(),
        "kernel": platform.release(),
        "machine": platform.machine(),
        "compiler": builds["fib"]["compiler"],
        "pinned": {"abcmalloc": ABC, "micron": MICRON},
        "builds": builds,
        "allocator_environment": {
            key: value
            for key, value in env.items()
            if key.startswith(
                (
                    "MIMALLOC_",
                    "MALLOC_",
                    "TCMALLOC_",
                    "TBB_MALLOC",
                    "GLIBC_TUNABLES",
                    "LD_",
                )
            )
        },
        "source": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in (
                ROOT / "benches/allocation_profile.cpp",
                ROOT / "benches/vs/allocation_provider.hpp",
                ROOT / "benches/bench_common.hpp",
            )
        },
    }
    experiment["peers"] = [p for p in profiles if p not in MICRON_PROFILES]
    if old and (old["schema"] != 3 or old["experiment"] != experiment):
        raise ValueError("the saved experiment has different settings or builds")
    report = old or {
        "schema": 3,
        "experiment": experiment,
        "date_utc": datetime.now(UTC).isoformat(),
        "loadavg": list(os.getloadavg()),
        "rows": [],
    }
    done = {(row["block"], row["case"]) for row in report["rows"]}
    order = tuple(builds)
    resumptions = 0

    def resumed(_signum, _frame):
        nonlocal resumptions
        resumptions += 1

    # the guard can pause the entire process group under memory pressure
    previous = signal.signal(signal.SIGCONT, resumed)
    try:
        print(
            f"CPU {cpu}, {len(cases)} cases, {blocks} blocks, {len(order)} builds",
            file=sys.stderr,
            flush=True,
        )
        for block in range(blocks):
            for index, case in enumerate(cases):
                key = (block, case["name"])
                if key in done:
                    continue
                cycle = order[::-1] if index % 2 else order
                sequence = rotate(cycle, block + index)
                retries = 0
                while True:
                    before = resumptions
                    try:
                        runs = capture_cell(
                            binaries,
                            sequence,
                            case,
                            cpu,
                            experiment["budget_bytes"],
                            args.timeout,
                        )
                    except (RuntimeError, ValueError, subprocess.TimeoutExpired):
                        if before == resumptions:
                            raise
                    if before == resumptions:
                        break
                    retries += 1
                    print(
                        f"Process group resumed, repeating block {block + 1} · {case['name']}",
                        file=sys.stderr,
                        flush=True,
                    )
                row = {
                    "block": block,
                    "case": case["name"],
                    "order": sequence,
                    "runs": runs,
                }
                if retries:
                    row["discarded_after_resume"] = retries
                report["rows"].append(row)
                write_report(destination, report)
                print(
                    f"{len(report['rows'])}/{blocks * len(cases)} block {block + 1} · {case['name']}",
                    file=sys.stderr,
                    flush=True,
                )
    finally:
        signal.signal(signal.SIGCONT, previous)

    for case in cases:
        cells = [r for r in report["rows"] if r["case"] == case["name"]]
        for profile in profiles:
            runs = [row["runs"][profile] for row in cells]
            warm = [run["hot"] for run in runs]
            cold = [run["fragmented"] for run in runs]
            if profile in MICRON_PROFILES:
                boots = [r["memory"]["boot"] for r in cold]
                yield suite.record(
                    "allocations",
                    "explicit worker boot, N in bytes",
                    case["name"],
                    profile,
                    case["size_bytes"],
                    {
                        "boot ns": median(
                            m["ticks"] * r["clock"]["ns_per_tick"]
                            for m, r in zip(boots, cold, strict=True)
                        ),
                        "faults": median(m["minor_faults"] for m in boots),
                        "RSS KiB": median(m["rss_kib"] for m in boots),
                    },
                    blocks=blocks,
                )
            for label in ("alloc", "free", "roundtrip"):

                def ns(percentile, warm=warm, label=label):
                    values = [
                        w["latency"][label][percentile] * w["clock"]["ns_per_tick"]
                        for w in warm
                        if w["latency"][label][percentile] is not None
                    ]
                    return median(values) if values else None

                metrics = {
                    "samples": case["warm_samples"],
                    "p50 ns": ns("p50"),
                    "p99.9 ns": ns("p999"),
                }
                if label == "roundtrip":
                    metrics["ns/op"] = median(
                        w["roundtrip"]["elapsed_ns"] / w["roundtrip"]["samples"]
                        for w in warm
                    )
                    for event, column in (
                        ("core_cycles", "cyc/op"),
                        ("instructions", "inst/op"),
                    ):
                        counters = [
                            value
                            for w in warm
                            if (value := per_roundtrip(w["roundtrip"], event))
                            is not None
                        ]
                        metrics[column] = median(counters) if counters else None
                yield suite.record(
                    "allocations",
                    "warm " + label + ", N in bytes",
                    case["name"],
                    profile,
                    case["size_bytes"],
                    metrics,
                    blocks=blocks,
                    build=builds[profile],
                )
            peak = median(
                max(max(m["rss_kib"], m["peak_rss_kib"]) for m in r["memory"].values())
                for r in cold
            )
            full = [r["memory"]["full"] for r in cold]
            yield suite.record(
                "allocations",
                "cold fill and fragmented refill, N in bytes",
                case["name"],
                profile,
                case["size_bytes"],
                {
                    "live": full[0]["live_objects"],
                    "p50 ns": median(
                        r["latency"]["full"]["p50"] * r["clock"]["ns_per_tick"]
                        for r in cold
                    ),
                    "faults": median(r["minor_faults"] for r in full),
                    "peak KiB": peak,
                    "end KiB": median(r["memory"]["released"]["rss_kib"] for r in cold),
                },
                blocks=blocks,
                build=builds[profile],
                runs=runs,
            )
