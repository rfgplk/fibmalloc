#!/usr/bin/env python3
"""run each size in a fresh process pinned to one cpu"""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from bench import build, cpu_model, cpus
from prepare import ABC, BUILD, MICRON, ROOT, header_digest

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
MICRON_PROFILES = {
    "abc": ("abc", False),
    "fib": ("fib", False),
    "fib-provisioned": ("fib", True),
}
PEERS = {
    "glibc": ("libc.so.6", ("malloc", "posix_memalign", "free", "malloc_usable_size")),
    "mimalloc": (
        "libmimalloc.so.2",
        ("mi_malloc", "mi_malloc_aligned", "mi_free", "mi_usable_size"),
    ),
    "jemalloc": ("libjemalloc.so.2", ("mallocx", "dallocx", "sallocx")),
    "tcmalloc": (
        "libtcmalloc.so.4",
        ("tc_malloc", "tc_memalign", "tc_free", "tc_malloc_size"),
    ),
    "tbbmalloc": (
        "libtbbmalloc.so.2",
        (
            "scalable_malloc",
            "scalable_aligned_malloc",
            "scalable_free",
            "scalable_aligned_free",
            "scalable_msize",
        ),
    ),
}
PROFILES = (*MICRON_PROFILES, *PEERS)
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


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_report(destination, report):
    temp = destination.with_suffix(".tmp")
    temp.write_text(json.dumps(report, separators=(",", ":"), allow_nan=False) + "\n")
    temp.replace(destination)


def process_env():
    env = os.environ.copy()
    for key in ("LD_PRELOAD", "LD_AUDIT", "LD_DEBUG", "LD_DEBUG_OUTPUT"):
        env.pop(key, None)
    env["LD_BIND_NOW"] = "1"
    return env


def build_peer(profile, cpu, env):
    soname, symbols = PEERS[profile]
    exe = BUILD / "bench" / ("allocation_profile-" + profile)
    command = [
        os.environ.get("CXX", "g++"),
        "-std=c++23",
        "-O3",
        "-march=native",
        "-pthread",
        "-DFIBMALLOC_PROFILE_" + profile.upper(),
        str(ROOT / "benches/allocation_profile.cpp"),
        "-Wl,--no-as-needed",
        "-lstdc++",
        "-lc",
        "-Wl,--as-needed",
        *([] if profile == "glibc" else ["-l:" + soname]),
        "-o",
        str(exe),
    ]
    subprocess.run(command, check=True)
    probe = subprocess.run(
        [exe, "hot", "16", "0", str(cpu), "1", "4096"],
        env={**env, "LD_DEBUG": "bindings"},
        capture_output=True,
        text=True,
        check=True,
    )
    pattern = rf"binding file {re.escape(str(exe))} \[\d+\] to (.+?) \[\d+\]: normal symbol `([^']+)'"
    bindings = {
        symbol: Path(lib).resolve(strict=True)
        for lib, symbol in re.findall(pattern, probe.stderr)
        if symbol in symbols
    }
    if bindings.keys() != set(symbols) or len(set(bindings.values())) != 1:
        raise RuntimeError(
            f"{exe}: allocator symbols bind to unexpected libraries: {bindings}"
        )
    provider = next(iter(bindings.values()))
    dynamic = subprocess.check_output(["readelf", "-d", provider], text=True)
    if not re.search(r"\(SONAME\).*\[" + re.escape(soname) + r"\]", dynamic):
        raise RuntimeError(f"{exe}: expected {soname}, found {provider}")
    package = None
    if shutil.which("rpm"):
        query = subprocess.run(
            ["rpm", "-qf", str(provider)], text=True, capture_output=True, check=False
        )
        if query.returncode == 0:
            package = query.stdout.strip()
    return exe, {
        "command": command,
        "sha256": sha256(exe),
        "library": str(provider),
        "library_sha256": sha256(provider),
        "soname": soname,
        "package": package,
        "verified_symbols": list(symbols),
    }


def capture(exe, profile, mode, case, cpu, budget, env):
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
            argv, env=env, capture_output=True, check=True, text=True, timeout=180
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
    if profile in PEERS:
        memory = tuple(phase for phase in memory if phase != "boot")
    for sample in data["memory"].values():
        if (sample["backing_bytes"] is None) != (profile in PEERS) or sample[
            "granted_bytes"
        ] < sample["requested_bytes"]:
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


def capture_cell(binaries, order, case, cpu, budget, env):
    runs = {profile: {} for profile in binaries}
    for mode in MODES:
        for profile in order:
            runs[profile][mode] = capture(
                binaries[profile], profile, mode, case, cpu, budget, env
            )
    for levels in runs.values():
        check_live_set(levels, case["size_bytes"], budget)
    return runs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--case",
        action="append",
        choices=CASES,
        help="repeat to select individual sizes",
    )
    parser.add_argument("--blocks", type=int, default=len(PROFILES))
    parser.add_argument(
        "--peers",
        nargs="*",
        choices=PEERS,
        default=list(PEERS),
        help="external allocators to compare alongside the three micron builds (default: all)",
    )
    parser.add_argument("--samples", type=int, default=1_000_000)
    parser.add_argument(
        "--large-samples",
        type=int,
        default=100_000,
        help="per-call sample cap from 256 KiB",
    )
    parser.add_argument(
        "--budget-mib", type=int, default=32, choices=range(1, 65), metavar="1..64"
    )
    parser.add_argument("--cpu", type=int)
    parser.add_argument(
        "--out", type=Path, default=BUILD / "allocation-profile/raw.json"
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="reuse the completed cells of the same capture",
    )
    args = parser.parse_args()
    if platform.machine() != "x86_64":
        parser.error("this suite uses the x86-64 timestamp counter")
    if args.blocks < 1 or not 1 <= args.samples <= 4_000_000 or args.large_samples < 1:
        parser.error("invalid block or sample count")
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
    args.out.parent.mkdir(parents=True, exist_ok=True)
    old = (
        json.loads(args.out.read_text()) if args.resume and args.out.is_file() else None
    )
    cpu = args.cpu
    if cpu is None:
        cpu = old["experiment"]["cpu"] if old else cpus()[0]
    if cpu not in os.sched_getaffinity(0):
        parser.error(f"CPU {cpu} is outside the current affinity mask")

    binaries = {}
    builds = {}
    peers = [p for p in PEERS if p in args.peers]
    env = process_env()
    for profile, (backend, provisioned) in MICRON_PROFILES.items():
        commands = []
        executable = build(
            backend, False, provisioned, "allocation_profile", commands=commands
        )
        sections = subprocess.check_output(["readelf", "-SW", executable], text=True)
        expected = "abcmalloc" if backend == "abc" else "fibmalloc"
        other = "fibmalloc" if backend == "abc" else "abcmalloc"
        if f".micron.{expected} " not in sections or f".micron.{other} " in sections:
            raise RuntimeError(f"{executable}: unexpected allocator descriptor")
        binaries[profile] = executable
        builds[profile] = {
            "command": commands[0],
            "sha256": sha256(executable),
            "headers": header_digest(backend),
        }
    for profile in peers:
        binaries[profile], builds[profile] = build_peer(profile, cpu, env)

    experiment = {
        "cpu": cpu,
        "cases": cases,
        "blocks": args.blocks,
        "budget_bytes": args.budget_mib << 20,
        "cpu_model": cpu_model(),
        "kernel": platform.release(),
        "machine": platform.machine(),
        "compiler": subprocess.check_output(
            [os.environ.get("CXX", "g++"), "--version"], text=True
        ).splitlines()[0],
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
                ROOT / "benches/allocation_provider.hpp",
                ROOT / "benches/bench_common.hpp",
            )
        },
    }
    if len(peers) != len(PEERS):
        experiment["peers"] = peers
    if old and (old["schema"] != 2 or old["experiment"] != experiment):
        parser.error("the saved experiment has different settings or builds")
    report = old or {
        "schema": 2,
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
    signal.signal(signal.SIGCONT, resumed)
    print(
        f"CPU {cpu}, {len(cases)} cases, {args.blocks} blocks, {len(order)} builds",
        flush=True,
    )
    for block in range(args.blocks):
        for index, case in enumerate(cases):
            key = (block, case["name"])
            if key in done:
                continue
            start = (block + index) % len(order)
            cycle = order[::-1] if index % 2 else order
            profiles = cycle[start:] + cycle[:start]
            retries = 0
            while True:
                before = resumptions
                try:
                    runs = capture_cell(
                        binaries, profiles, case, cpu, experiment["budget_bytes"], env
                    )
                except (RuntimeError, ValueError, subprocess.TimeoutExpired):
                    if before == resumptions:
                        raise
                if before == resumptions:
                    break
                retries += 1
                print(
                    f"Process group resumed, repeating block {block + 1} · {case['name']}",
                    flush=True,
                )
            row = {
                "block": block,
                "case": case["name"],
                "order": profiles,
                "runs": runs,
            }
            if retries:
                row["discarded_after_resume"] = retries
            report["rows"].append(row)
            write_report(args.out, report)
            print(
                f"{len(report['rows'])}/{args.blocks * len(cases)} block {block + 1} · {case['name']}",
                flush=True,
            )


if __name__ == "__main__":
    main()
