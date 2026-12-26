#!/usr/bin/env python3
"""build the micron matrix one case at a time and run it under qemu"""

import argparse
import json
from pathlib import Path
import subprocess
from check import uses_private_sheets
from prepare import BIN, ROOT, prepare

ap = argparse.ArgumentParser()
ap.add_argument("backend", choices=["abc", "fib"], default="fib", nargs="?")
a = ap.parse_args()
tree = prepare(a.backend)
targets = {
    "--arm": (
        "/usr/gcc-linaro/bin/arm-none-linux-gnueabihf-c++",
        "qemu-arm-static",
        ["-march=armv7-a", "-mfpu=neon", "-mfloat-abi=hard"],
    ),
    "--arm64": (
        "/usr/gcc-linaro-aarch64/bin/aarch64-none-linux-gnu-g++",
        "qemu-aarch64-static",
        ["-march=armv8-a"],
    ),
}
cases = []
for line in (tree / "tests/memory/abcmalloc.duck").read_text().splitlines():
    fields = line.split()
    if not fields or fields[0] != "test":
        continue
    if a.backend == "fib" and uses_private_sheets(tree / fields[1]):
        continue
    for target in targets:
        if target in fields:
            cases.append(
                (
                    target,
                    tree / fields[1],
                    Path(fields[fields.index("-o") + 1]).name,
                    [
                        "-D" + fields[i + 1]
                        for i, x in enumerate(fields)
                        if x == "--def"
                    ],
                    1,
                )
            )
if a.backend == "fib":
    policies = [
        "-DABCMALLOC_DISABLE",
        "-DFIBMALLOC_RUN_BATCH=1",
        "-DFIBMALLOC_SUBTREE_RECLAIM=1",
        "-DFIBMALLOC_RETAIN_BYTES_PER_WORKER=33554432u",
        "-DFIBMALLOC_RUN_HINT_COUNT=1024u",
    ]
    for t in targets:
        cases.append(
            (t, ROOT / "tests/snapshot/tree.cpp", "oracle", ["-DABCMALLOC_DISABLE"], 0)
        )
        for fixture in ("run_batch", "descriptor", "queue"):
            cases.append(
                (
                    t,
                    ROOT / f"tests/snapshot/{fixture}.cpp",
                    "worker-policies",
                    [*policies, "-DMICRON_ABC_INSPECT_DETAILS"] if fixture == "descriptor" else policies,
                    0,
                )
            )
    # armv7 normally uses the embedded profile with caching off
    cases.append(
        (
            "--arm",
            ROOT / "tests/snapshot/run_batch.cpp",
            "cached-worker",
            [*policies, '-DABCMALLOC_CONFIG_HEADER="config_amd64.hpp"'],
            0,
        )
    )
dest = BIN / "cross" / a.backend
report = []
for t, path, profile, defines, expected in cases:
    cxx, emu, flags = targets[t]
    exe = dest / t[2:] / profile / path.stem
    exe.parent.mkdir(parents=True, exist_ok=True)
    with Path(str(exe) + ".log").open("w") as log:
        stage = "build"
        try:
            code = subprocess.run(
                [
                    cxx,
                    "-std=c++23",
                    "-O2",
                    "-w",
                    "-static",
                    "-pthread",
                    *flags,
                    *defines,
                    "-DMICRON_ABCMALLOC_STD=1",
                    "-I" + str(tree),
                    str(path),
                    "-o",
                    str(exe),
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=240,
            ).returncode
            if code == 0:
                stage = "run"
                code = subprocess.run(
                    [emu, str(exe)], stdout=log, stderr=subprocess.STDOUT, timeout=300
                ).returncode
        except subprocess.TimeoutExpired:
            code = 124
    passed = stage == "run" and code == expected
    report.append(
        dict(
            test=f"{t[2:]}/{profile}/{path.stem}", stage=stage, exit=code, passed=passed
        )
    )
    print(report[-1], flush=True)
    (dest / "report.json").write_text(json.dumps(report, indent=2) + "\n")
raise SystemExit(any(not row["passed"] for row in report))
