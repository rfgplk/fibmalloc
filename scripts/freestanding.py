#!/usr/bin/env python3
"""link a static program with micron startup and no hosted runtime"""

import json
from pathlib import Path
import subprocess
from prepare import BIN, ROOT, prepare

tree = prepare("fib")
targets = [
    ("amd64", "g++", ["-m64", "-march=native"], "start.s", []),
    (
        "i386",
        "g++",
        ["-m32", "-march=i686", "-msse2"],
        "start_i386.s",
        ["qemu-i386-static"],
    ),
    (
        "armv7",
        "/usr/gcc-linaro/bin/arm-none-linux-gnueabihf-c++",
        ["-march=armv7-a", "-mfpu=neon", "-mfloat-abi=hard"],
        "start_arm32.s",
        ["qemu-arm-static"],
    ),
    (
        "aarch64",
        "/usr/gcc-linaro-aarch64/bin/aarch64-none-linux-gnu-g++",
        ["-march=armv8-a", "-mno-outline-atomics"],
        "start_arm64.s",
        ["qemu-aarch64-static"],
    ),
]
dest = BIN / "freestanding"
dest.mkdir(parents=True, exist_ok=True)
report = []
policies = [
    "-DFIBMALLOC_RUN_BATCH=1",
    "-DFIBMALLOC_SUBTREE_RECLAIM=1",
    "-DFIBMALLOC_RETAIN_BYTES_PER_WORKER=33554432u",
    "-DFIBMALLOC_RUN_HINT_COUNT=1024u",
]
for name, cxx, flags, start, emu in targets + [
    (name + "-policies", cxx, [*flags, *policies], start, emu)
    for name, cxx, flags, start, emu in targets
]:
    exe = dest / name
    with Path(str(exe) + ".log").open("w") as log:
        cmd = [
            cxx,
            "-std=c++23",
            "-O2",
            "-w",
            "-static",
            "-no-pie",
            "-ffreestanding",
            "-nostdlib",
            "-fno-stack-protector",
            "-fno-exceptions",
            "-fno-rtti",
            "-DMICRON_ABCMALLOC_STD=1",
            "-I" + str(tree),
            *flags,
            str(ROOT / "tests/smoke/abi/freestanding.cpp"),
            str(tree / "start" / start),
            str(tree / "start/start.cpp"),
            "-lgcc",
            "-o",
            str(exe),
        ]
        code = subprocess.run(
            cmd, stdout=log, stderr=subprocess.STDOUT, timeout=240
        ).returncode
        stage = "build"
        if not code:
            stage = "run"
            code = subprocess.run(
                [*emu, str(exe)], stdout=log, stderr=subprocess.STDOUT, timeout=60
            ).returncode
    report.append(
        dict(test=name, stage=stage, exit=code, passed=code == 0 and stage == "run")
    )
    print(report[-1], flush=True)
(dest / "report.json").write_text(json.dumps(report, indent=2) + "\n")
raise SystemExit(any(not row["passed"] for row in report))
