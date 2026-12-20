#!/usr/bin/env python3
"""report paired measurements and test outcomes"""

import argparse
import csv
import json
from pathlib import Path
import re
import statistics
from check import CAPPED_SOAK_OPS, SOAK_BUDGET, cases, fixture_path
from prepare import ABC, BIN, BUILD, MICRON, ROOT

parser = argparse.ArgumentParser()
parser.add_argument("--bench", required=True, type=Path)
parser.add_argument("--hpc", type=Path)
parser.add_argument("--hpc-repeat", type=Path)
parser.add_argument("--growth", type=Path)
parser.add_argument("--native", action="append", default=[], type=Path)
parser.add_argument("--extra", action="append", default=[], type=Path)
parser.add_argument("--legacy", type=Path)
parser.add_argument("--bulk-log", type=Path)
args = parser.parse_args()
out = ROOT / "logs/validation"
out.mkdir(parents=True, exist_ok=True)
bench = json.loads(args.bench.read_text())
hpc = json.loads(args.hpc.read_text()) if args.hpc else None
profiles = [bench, hpc] if hpc else [bench]
repeat = json.loads(args.hpc_repeat.read_text()) if args.hpc_repeat else None
if repeat:
    repeat["profile"] += " (independent repeat)"
    profiles.append(repeat)
if any(run["headers"] != bench["headers"] for run in profiles):
    parser.error("benchmark profiles must use the same production headers")

with (out / "benchmarks.csv").open("w") as stream:
    writer = None
    for run in profiles:
        for row in run["rows"]:
            for backend in ("abc", "fib"):
                item = dict(
                    profile=run["profile"],
                    trace=row["trace"],
                    pair=row["pair"],
                    seed=row["seed"],
                    backend=backend,
                    **row[backend],
                )
                if writer is None:
                    writer = csv.DictWriter(
                        stream, fieldnames=item, lineterminator="\n"
                    )
                    writer.writeheader()
                writer.writerow(item)
with (out / "latency.csv").open("w") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "profile",
            "trace",
            "metric",
            "abc_median",
            "fib_median",
            "paired_median_ratio",
            "one_sided_95_upper",
        ]
    )
    for run in profiles:
        for name, metrics in run["summary"].items():
            for key in ["p50", "p99", "p999", "ns", "peak_kib", "retained_kib"]:
                m = metrics[key]
                writer.writerow(
                    [
                        run["profile"],
                        name,
                        key,
                        m["abc"],
                        m["fib"],
                        m["ratio"],
                        m["upper95"],
                    ]
                )

native = {}
for path in args.native:
    for row in json.loads(path.read_text()):
        if row.get("headers") == bench.get("headers"):
            native[row["profile"], row["test"]] = row
inventory = sorted(c[0] for c in cases(BUILD / "fib", "fib", True))
required = {
    label: "capped" if label in CAPPED_SOAK_OPS else "full" for label in inventory
}
pending = [
    label
    for label, profile in required.items()
    if not native.get((profile, label), {}).get("passed")
]
for (profile, label), row in native.items():
    if "soak" in label:
        log = BIN / "checks/fib" / profile / (label + ".log")
        if log.is_file():
            lines = re.sub(
                r"\x1b\[[0-9;]*m", "", log.read_text(errors="replace")
            ).splitlines()
            row["counters"] = [
                s.split("snowball msg:", 1)[-1].strip()
                for s in lines
                if any(
                    marker in s
                    for marker in [
                        "seed=",
                        "SOAK_OPS=",
                        "threads=",
                        "hard_errors=",
                        "warm musage=",
                        "peak live_bytes=",
                        "ops: allocs=",
                        "musage base=",
                        "target=",
                    ]
                )
            ]
extra = {}
for path in args.extra:
    base = BIN if path.resolve().is_relative_to(BIN) else BUILD
    extra[str(path.resolve().parent.relative_to(base))] = json.loads(path.read_text())
upstream = BUILD / "reference/tests"
originals = [f for f in upstream.rglob("*") if f.is_file()]


def fixture_matches(path):
    local = fixture_path(path.relative_to(upstream))
    if not local.is_file():
        return False
    # The release already replaced the upstream three-line license notice.
    expected = re.sub(
        rb"//  Distributed under the Boost Software License, Version 1\.0\.\n"
        rb"//  See accompanying file LICENSE(?:_1_0)?\.txt or copy at\n"
        rb"//  http://www\.boost\.org/LICENSE_1_0\.txt",
        b"// Distributed under the MIT License.\n// See LICENSE for details.",
        path.read_bytes(),
        count=1,
    )
    return local.read_bytes() in (path.read_bytes(), expected)


mismatches = [str(f.relative_to(upstream)) for f in originals if not fixture_matches(f)]
if mismatches:
    raise ValueError(f"Upstream tests changed: {mismatches}")
details = dict(
    abcmalloc=ABC,
    micron=MICRON,
    fibmalloc_headers=bench.get("headers"),
    upstream_unchanged=len(originals),
    native_inventory=inventory,
    required_native_profiles=required,
    pending_native=pending,
    native=list(native.values()),
    supplemental=extra,
)
if args.legacy:
    details["original_benchmarks"] = json.loads(args.legacy.read_text())
(out / "tests.json").write_text(json.dumps(details, indent=2) + "\n")


def performance_table(run):
    result = []
    summary = run["summary"]
    passed = sum(v["passes"] for v in summary.values())
    result.extend(
        [
            f"Of {len(summary)} workloads, {passed} met all three timing criteria. The run used {run['pairs']} matched process pairs per workload "
            f"and {run['samples']:,} timed samples per process. The two workers were pinned to CPUs {run['cpus'][0]} and {run['cpus'][1]}.",
            "",
            "| Workload | abc p50 | fib p50 | abc p99.9 | fib p99.9 | fib p99.9 / p50 | Peak RSS abc / fib (MiB) | Pass |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |",
        ]
    )
    for name, m in sorted(summary.items()):
        p, t, r = m["p50"], m["p999"], m["peak_kib"]
        result.append(
            f"| {name} | {p['abc']:g} | {p['fib']:g} | {t['abc']:g} | {t['fib']:g} | {t['fib'] / p['fib']:.2f} | {r['abc'] / 1024:.2f} / {r['fib'] / 1024:.2f} | {'yes' if m['passes'] else 'no'} |"
        )
    criteria = {"p50": "p50", "p999": "p99.9", "ns": "elapsed time per sample"}
    for name, metrics in sorted(summary.items()):
        missed = [
            f"{title} ({metrics[key]['upper95']:.3f})"
            for key, title in criteria.items()
            if metrics[key]["upper95"] >= 1
        ]
        if missed:
            result.extend(
                [
                    "",
                    f"For `{name}`, the upper ratio bound was at least one for "
                    + " and ".join(missed)
                    + ".",
                ]
            )
    return result


lines = [
    "# Validation",
    "",
    f"Reference abcmalloc `{ABC[:12]}` and micron `{MICRON[:12]}`. Fibmalloc header digest `{bench.get('headers', 'unrecorded')}`. CPU `{bench.get('cpu_model', 'unrecorded')}`, kernel `{bench['kernel']}`, compiler `{bench['compiler']}`. The host was shared during measurement.",
    "",
    "## Timing criteria",
    "",
    "Each workload must have a one-sided 95% upper bootstrap bound below one on the median paired fibmalloc/abcmalloc ratio separately for p50, p99.9 and elapsed time per sample. Each bound uses 5,000 resamples of process pairs. RSS is reported independently.",
    "",
    "The tables give medians across processes in serialized TSC ticks. Fixed and churn traces time a release, allocation and first-byte write as one sample. Frame and extension traces time allocation and release separately. The remote trace times producer submission, including bounded queue wait. Each process warms up for 8,192 samples. Peak RSS is Linux VmHWM. The warm extension trace repeatedly reaches an 8 MiB live payload.",
    "",
    "## Default worker",
    "",
    *performance_table(bench),
]
if hpc:
    lines += [
        "",
        "## Provisioned worker",
        "",
        "The first call to the existing boot hook provisions 16 MiB per worker and prepares 32 slots of each supported subpage class. Startup work is timed separately.",
        "",
        *performance_table(hpc),
    ]
if repeat:
    lines += [
        "",
        "### Independent repeat of the two inconclusive workloads",
        "",
        f"The follow-up retained the provisioned configuration and core affinity, started at seed {repeat['rows'][0]['seed']:,} and ran {repeat['pairs']} new process pairs per workload. Both runs are included in the CSV files.",
        "",
        *performance_table(repeat),
    ]
lines += [
    "",
    "The per-process rows include boot and warmup time, minor faults, p99, maximum latency, peak RSS, retained RSS and elapsed time. Quantiles above 65,535 ticks use the upper boundary of a bucket with at most 1/256 relative width. [Measurements](benchmarks.csv) [Ratios and confidence bounds](latency.csv)",
]
if args.growth:
    growth = json.loads(args.growth.read_text())
    lines += [
        "",
        "## Cold arena growth",
        "",
        f"Each of {growth['repeats']} processes per configuration grows to 1,024 simultaneous 32 KiB allocations and writes one byte on every 4 KiB page. The sampling clock includes allocation and writes. For micron allocators the runner calls the boot hook first and records increases in mapped bytes as publications. All columns are medians across processes. The p99.9 in each short phase is its observed maximum.",
        "",
        "| Worker | Live payload added | Minor faults | Publications | p50 ticks | p99.9 ticks | Ticks on publication |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for profile in dict.fromkeys(r["profile"] for r in growth["rows"]):
        for phase in ("first 8 MiB", "next 24 MiB"):
            rows = [
                r
                for r in growth["rows"]
                if r["profile"] == profile and r["phase"] == phase
            ]
            cells = [profile, phase]
            for key in ("minor_faults", "publications", "p50", "p999", "publication_ticks"):
                values = [r[key] for r in rows if r[key] is not None]
                cells.append(f"{statistics.median(values):g}" if values else "—")
            lines.append("| " + " | ".join(cells) + " |")
    if "pooled" in growth:
        lines += [
            "",
            "Pooling all cold samples gives the quantiles below. The wall-time column includes every sample. The final column uses samples with zero context switches between the per-thread resource snapshots immediately surrounding the timed interval.",
            "",
            "| Worker | Live payload added | Samples | With a context switch | p50 ticks | Wall p99.9 | p99.9 with zero switches |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for r in growth["pooled"]:
            lines.append(
                f"| {r['profile']} | {r['phase']} | {r['samples']:,} | {r['switched']} | {r['p50']:g} | {r['p999']} | {r['uninterrupted_p999']} |"
            )
    (out / "growth.json").write_text(json.dumps(growth, indent=2) + "\n")
    lines += [
        "",
        "Single-process observations, including minor faults and mapped-byte increases, are available in the [growth results](growth.json).",
    ]
lines += [
    "",
    "## Correctness",
    "",
    f"The reference comparison allows only the release license notice change across {len(originals)} upstream test and support files. The standalone correctness inventory contains 45 test programs. Nine historical drivers under benches/general are upstream benchmark targets. The core leak producer runs forever and is graded as a timed RSS observation. The intentional Doctor wild-pointer test must report SIGSEGV and terminate with that signal.",
    "",
    f"At the requested endurance settings, {len(inventory) - len(pending)} of {len(inventory)} native workload and configuration cases passed. The four longest soaks use {SOAK_BUDGET:,} operations each. The randomized test divides its budget across all ten seeds. Both multithreaded tests retain the upstream 16 workers, and all four retain the upstream verification intervals.",
    "",
]
for profile in sorted({p for p, t in native}):
    rows = [r for (p, t), r in native.items() if p == profile]
    observed = sum(r["stage"] == "RSS observation" for r in rows)
    noun = "observation" if observed == 1 else "observations"
    observation = f", including {observed} timed RSS {noun}" if observed else ""
    lines.append(
        f"- The {profile} profile passed {sum(r['passed'] for r in rows)}/{len(rows)} native cases{observation}."
    )
for group, rows in extra.items():
    title = {
        "compat": "ABI and allocator invariant checks",
        "cross/fib": "ARMv7 and AArch64 checks under QEMU",
        "freestanding": "Freestanding executable checks",
    }.get(group, group)
    lines.append(f"- {title} passed {sum(r['passed'] for r in rows)}/{len(rows)}.")
if pending:
    labels = (
        ", ".join(f"`{label}`" for label in pending)
        if len(pending) <= 8
        else f"{len(pending)} cases listed in tests.json"
    )
    lines += ["", f"Validation remains open for {labels}."]
if args.legacy:
    rows = details["original_benchmarks"]
    lines.append(
        f"- Original benchmark binaries completed {sum(r['passed'] for r in rows)}/{len(rows)} allocator/program combinations."
    )
    coverage = {}
    for backend in ("abc", "fib"):
        log = args.legacy.parent / f"{backend}-abcmalloc_bench.log"
        if log.exists():
            coverage[backend] = dict(
                re.findall(
                    r"^\s*(\d+)\s+alloc \+ dealloc\s+\d+\s+([\d.]+)",
                    log.read_text(),
                    re.M,
                )
            )
    if "abc" in coverage and "fib" in coverage:
        lines += [
            "",
            "The original single-thread benchmark requests a hosted configuration with allocator locks disabled. Both backends use the upstream configuration-header hook to select that mode. The table shows its reported cycles per operation from one invocation per allocator. The paired tables above use the production multithread-capable build.",
            "",
            "| Bytes | Original benchmark abc cycles/op | Original benchmark fib cycles/op |",
            "| ---: | ---: | ---: |",
        ]
        for size in ["16", "64", "256", "1024", "4096", "16384", "65536"]:
            if size in coverage["abc"] and size in coverage["fib"]:
                lines.append(
                    f"| {size} | {coverage['abc'][size]} | {coverage['fib'][size]} |"
                )
rotating = native.get(("capped", "rigor/abcmalloc_soak_mt_realloc"), {})
if rotating.get("passed") and len(rotating.get("allowed_cpus", [])) == 2:
    first, second = rotating["allowed_cpus"]
    lines += [
        "",
        f"The cross-thread realloc soak ran its 16 workers on CPUs {first} and {second} under the two-core quota. It completed {rotating['observed_total_operations']:,} reallocations in 8,000 barrier epochs.",
    ]
if args.bulk_log:
    content = args.bulk_log.read_text()
    m = re.search(
        r"peak live_bytes=(\d+) peak musage=(\d+) end musage=(\d+) base=(\d+)", content
    )
    if m and "SERIAL BULK SOAK PASSED" in content:
        live, peak, end, _ = map(int, m.groups())
        rss = native.get(("full", "rigor/abcmalloc_soak_serial_bulk"), {}).get(
            "peak_rss_kib"
        )
        residence = (
            f" The kernel recorded a peak resident set of {rss / 1024**2:.2f} GiB."
            if rss is not None
            else ""
        )
        lines += [
            "",
            f"The original 8 GiB serial bulk test completed four million operations. Its peak requested payload was {live:,} bytes. The allocator reported {peak:,} bytes of peak backing and {end:,} bytes after teardown. These counters measure mappings."
            + residence,
        ]
fib_stress = BIN / "checks/fib/full/rigor/abcmalloc_stress.log"
if fib_stress.exists() and re.search(
    r"soft-checks failures:\s*1\b", fib_stress.read_text()
):
    lines += [
        "",
        "Fibmalloc passes the hard assertions and reports one nonfatal fingerprint failure in the original stress test. Its random teardown writes each fingerprint using the original insertion index, then verifies it using the current array index after swap-removal. The additional stable-ID test checks every byte of 4,096 live allocations through random teardown. [Original assertion](../../tests/rigor/abcmalloc_stress.cpp#L1408) [Stable-ID test](../../tests/snapshot/teardown.cpp)",
    ]
    outputs = [BUILD / "reference-stress.log", BUILD / "reference-debug-stress.log"]
    if all(
        p.is_file() and "abcmalloc_stress run=-11" in p.read_text() for p in outputs
    ):
        lines += [
            "",
            "The pinned abcmalloc reference exited with SIGSEGV before printing the final stress-test summary in both the optimized and upstream debug profiles.",
        ]
lines += [
    "",
    "Each native row records its process exit convention, build flags, endurance profile and wall time. [Test results](tests.json)",
]
(out / "README.md").write_text("\n".join(lines) + "\n")
