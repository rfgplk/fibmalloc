#!/usr/bin/env python3
"""build the original tests and check each exit status"""

import argparse
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import time

from observe import observe_leak
from prepare import BIN, BUILD, ROOT, header_digest, prepare, reference


# split the budget across ten seeds and keep whole epochs of 512 operations per worker
SOAK_BUDGET = 65_536_000
CAPPED_SOAK_OPS = {
    "rigor/abcmalloc_soak": SOAK_BUDGET,
    "rigor/abcmalloc_soak_rand": SOAK_BUDGET // 10,
    "rigor/abcmalloc_soak_mt_realloc": SOAK_BUDGET,
    "micron/abcmalloc_soak_mt": SOAK_BUDGET,
}


def uses_private_sheets(source):
    # These fixtures instantiate abcmalloc's buddy and TLSF implementations directly.
    return (source.parent.name, source.stem) in {
        ("core", "abcmalloc"),
        ("rigor", "abcmalloc_core_allocators"),
    }


def run_bulk(executable, stream, timeout):
    # wait on the test directly so the compiler stays out of the peak rss
    with subprocess.Popen(
        [executable], stdout=stream, stderr=subprocess.STDOUT
    ) as proc:
        deadline = time.monotonic() + timeout
        while True:
            pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
            if pid:
                proc.returncode = os.waitstatus_to_exitcode(status)
                return proc.returncode, usage.ru_maxrss
            if time.monotonic() >= deadline:
                proc.kill()
                raise subprocess.TimeoutExpired(executable, timeout)
            time.sleep(0.1)


def run_case(case, base, backend, options):
    label, source, flags, expected = case
    revision = header_digest(backend)
    if options.upstream_flags and label in options.rules:
        rule = options.rules[label]
        flags = flags + (
            ["-O0", "-g"]
            if rule.endswith(("debug", "doctor"))
            else ["-Ofast", "-mavx2", "-mbmi"]
        )
        flags += [
            "-fstack-protector-strong",
            "-fstrict-overflow",
            "-fopenmp",
            "-fext-numeric-literals",
            "-ffast-math",
            "-flto=1",
            "-Werror=return-type",
        ]
        if rule == "cc_compile_cmnd_st_rigor":
            flags.append("-DABC_RIGOR_ST_ONLY")
    out = BIN / "checks" / backend / options.profile / label
    out.parent.mkdir(parents=True, exist_ok=True)
    log = Path(str(out) + ".log")
    peak_rss = None
    if options.profile == "shared" and "soak" in label:
        flags = flags + [
            "-DSOAK_OPS=1000000ull",
            "-DSOAK_THREADS=2",
            "-DSOAK_SWEEP_EVERY=20000",
            "-DSOAK_FRAG_EVERY=10000",
            "-DBULK_TARGET_BYTES=268435456ull",
            "-DBULK_OPS=200000ull",
            "-DBULK_VERIFY_EVERY=25000ull",
        ]
    elif options.profile == "capped" and label in CAPPED_SOAK_OPS:
        flags = flags + [f"-DSOAK_OPS={CAPPED_SOAK_OPS[label]}ull"]
    cmd = [
        options.cxx,
        "-std=c++23",
        "-O2",
        "-march=native",
        "-w",
        "-fno-omit-frame-pointer",
        "-DMICRON_ABCMALLOC_STD=1",
        "-I" + str(base),
        *flags,
        str(source),
        "-pthread",
        "-o",
        str(out),
    ]
    started = time.monotonic()
    stage = "build"
    code = None
    with log.open("wb") as stream:
        try:
            code = subprocess.run(
                cmd, stdout=stream, stderr=subprocess.STDOUT, timeout=180
            ).returncode
            if code == 0:
                sections = subprocess.check_output(["readelf", "-SW", out], text=True)
                wanted, other = (
                    (".micron.fibmalloc", ".micron.abcmalloc")
                    if backend == "fib"
                    else (".micron.abcmalloc", ".micron.fibmalloc")
                )
                if wanted not in sections or other in sections:
                    stream.write(b"unexpected allocator inspection sections\n")
                    code = 8
            if code == 0 and expected is not None:
                stage = "run"
                if label == "core/abcmalloc_leak":
                    stage = "RSS observation"
                    code = expected if observe_leak(out, stream) else 6
                elif label == "rigor/abcmalloc_soak_serial_bulk":
                    code, peak_rss = run_bulk(out, stream, options.timeout)
                else:
                    code = subprocess.run(
                        [out],
                        stdout=stream,
                        stderr=subprocess.STDOUT,
                        timeout=options.timeout,
                    ).returncode
        except subprocess.TimeoutExpired:
            code = 124
    passed = code == (0 if stage == "build" else expected)
    if label == "doctor/wild" and passed:
        passed = (
            b"SIGSEGV" in log.read_bytes()
            or b"SIGSEGV".lower() in log.read_bytes().lower()
        )
    result = dict(
        test=label,
        headers=revision,
        passed=passed,
        stage=stage,
        exit=code,
        profile=options.profile,
        flags=flags,
        seconds=round(time.monotonic() - started, 2),
    )
    if options.profile == "capped" and label in CAPPED_SOAK_OPS:
        result["requested_total_operations"] = SOAK_BUDGET
        result["allowed_cpus"] = sorted(os.sched_getaffinity(0))
        output = log.read_bytes()
        counts = re.findall(rb"(?:SOAK_OPS=|total~)(\d+)", output)
        runs = 10 if label == "rigor/abcmalloc_soak_rand" else 1
        observed = sum(int(count) for count in counts)
        result["observed_total_operations"] = observed
        result["completed_runs"] = output.count(b" PASSED ===")
        passed = (
            passed
            and len(counts) == runs
            and observed == SOAK_BUDGET
            and result["completed_runs"] == runs
        )
        result["passed"] = passed
    if peak_rss is not None:
        result["peak_rss_kib"] = peak_rss
    print(
        f"{'PASS' if passed else 'FAIL'} {backend} {label} {stage}={code} {result['seconds']}s",
        flush=True,
    )
    return result


def fixture_path(path):
    """Map a path relative to abcmalloc/tests to its local copy."""
    if path.parent == Path("general"):
        return ROOT / "benches" / path
    if path.parent == Path("."):
        tier = "fuzz" if path.stem.startswith("fuzz") else "smoke"
        return ROOT / "tests" / tier / path
    if path.parent == Path("rigor"):
        return ROOT / "tests" / path
    return ROOT / "tests/rigor" / path


def cases(base, backend, matrix):
    standalone = ROOT if backend == "fib" else BUILD / "reference"
    for src in sorted((standalone / "tests").rglob("*.cpp")):
        if backend == "fib" and uses_private_sheets(src):
            continue
        folder = src.parent.name
        if folder in ("general", "snapshot", "abi"):
            continue
        name = src.stem
        # Preserve abcmalloc labels for Ninja, exit codes and upstream flags.
        if folder in ("smoke", "fuzz"):
            folder = "tests"
        label = name if folder == "tests" else f"{folder}/{name}"
        flags = []
        expected = (
            0
            if folder == "tests"
            or name in ("dtor_order", "abcmalloc_arena", "abcmalloc_soak_rand")
            else 1
        )
        if folder == "doctor":
            flags.append("-DABCMALLOC_DOCTOR_HELP")
            if name == "wild":
                expected = -11
        if name == "abcmalloc_cross_sized":
            flags.append("-DMICRON_ABC_VA_RESERVE_SIZE=134217728U")
        if backend == "fib":
            # The upstream fixtures use paths relative to their original tier.
            for path in ("tests", "tests/rigor", "tests/rigor/core"):
                flags.extend(["-iquote", str(ROOT / path)])
        yield label, src, flags, expected
    if not matrix:
        return
    tests = base / "tests"
    for name in (
        "abcmalloc_adversarial",
        "abcmalloc_arena_recycle",
        "abcmalloc_concurrent",
        "abcmalloc_mt",
        "abcmalloc_soak_mt",
    ):
        yield ("micron/" + name, tests / "rigor" / (name + ".cpp"), [], 1)
    if backend == "abc":
        yield ("micron/abcmalloc_sheets", tests / "core/abcmalloc.cpp", [], 1)
    for line in (tests / "memory/abcmalloc.duck").read_text().splitlines():
        terms = line.split()
        if (
            not terms
            or terms[0] != "test"
            or any(a in terms for a in ("--arm", "--arm64", "--i386"))
        ):
            continue
        src = base / terms[1]
        if backend == "fib" and uses_private_sheets(src):
            continue
        flags = ["-D" + terms[i + 1] for i, t in enumerate(terms) if t == "--def"]
        profile = Path(terms[terms.index("-o") + 1]).name
        yield ("matrix/" + profile + "/" + src.stem, src, flags, 1)
    yield (
        "micron/inspect_layout",
        tests / "compiletests/abc_inspect_layout.cpp",
        [],
        None,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("backend", choices=["abc", "fib"])
    ap.add_argument("filter", nargs="*", help="substrings of test names")
    ap.add_argument(
        "--skip", action="append", default=[], help="exclude a substring, repeatable"
    )
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument(
        "--profile",
        choices=["shared", "capped", "full"],
        default="shared",
        help="capped uses 65,536,000 total operations for each billion-operation soak",
    )
    ap.add_argument("--matrix", action="store_true")
    ap.add_argument("--exact", action="store_true", help="match complete test labels")
    ap.add_argument(
        "--upstream-flags",
        action="store_true",
        help="apply the standalone upstream target's optimization, debug and language flags",
    )
    ap.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    args = ap.parse_args()
    if args.jobs != 1:
        ap.error("run one compiler or test at a time on the shared machine")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    tree = prepare(args.backend)
    args.rules = {}
    if args.upstream_flags:
        for line in (reference() / "build.ninja").read_text().splitlines():
            fields = line.split()
            if (
                len(fields) == 4
                and fields[0] == "build"
                and fields[1].startswith("test_")
                and fields[3].endswith(".cpp")
            ):
                args.rules[
                    str(Path(fields[3]).relative_to("tests").with_suffix(""))
                ] = fields[2]
    work = [
        c
        for c in cases(tree, args.backend, args.matrix)
        if not args.filter
        or (c[0] in args.filter if args.exact else any(x in c[0] for x in args.filter))
    ]
    work = [c for c in work if not any(term in c[0] for term in args.skip)]
    if not work:
        ap.error("no tests selected")
    work.sort(key=lambda c: ("soak" in c[0], c[0]))
    dest = BIN / "checks" / args.backend / ("report-" + str(time.time_ns()) + ".json")
    results = []
    for case in work:
        results.append(run_case(case, tree, args.backend, args))
        temp = dest.with_suffix(".tmp")
        temp.write_text(json.dumps(results, indent=2) + "\n")
        temp.replace(dest)
    raise SystemExit(any(not r["passed"] for r in results))
