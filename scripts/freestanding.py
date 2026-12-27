#!/usr/bin/env python3
"""link a static program with micron startup and no hosted runtime"""

import json
import subprocess
from pathlib import Path

from prepare import BIN, FREESTANDING_FLAGS, ROOT, prepare, static_linkage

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
cases = targets + [
    (name + suffix, cxx, [*flags, *options], start, emu)
    for suffix, options in (
        ("-policies", policies),
        ("-poll", ["-DMICRON_ABC_MT=1"]),
        ("-scrub-zero", ["-DMICRON_ABC_MT=1", "-DMICRON_ABC_ZERO_ON_FREE=true"]),
        ("-scrub-poison", ["-DMICRON_ABC_MT=1", "-DMICRON_ABC_POISON_ON_FREE=true"]),
        ("-single", ["-DMICRON_ABC_SINGLE_THREADED"]),
    )
    for name, cxx, flags, start, emu in targets
]
for suffix, options in (
    ("threads", []),
    ("threads-tiny", ["-DFIBMALLOC_INBOX_SIZE=2u"]),
):
    arch, compiler, isa, startup, emulator = targets[0]
    cases.append(
        (
            f"{arch}-{suffix}",
            compiler,
            [*isa, "-DMICRON_ABC_MT=1", *options],
            startup,
            emulator,
        )
    )
for name, cxx, flags, start, emu in cases:
    exe = dest / name
    if "-scrub-" in name:
        source = ROOT / "tests/snapshot/remote_scrub.cpp"
    elif name.endswith("-poll"):
        source = ROOT / "tests/snapshot/remote_poll.cpp"
    elif "-threads" in name:
        source = ROOT / "tests/smoke/abi/freestanding_threads.cpp"
    else:
        source = ROOT / "tests/smoke/abi/freestanding.cpp"
    with Path(str(exe) + ".log").open("w") as log:
        cmd = [
            cxx,
            "-std=c++23",
            "-O2",
            "-w",
            *FREESTANDING_FLAGS,
            "-DMICRON_ABCMALLOC_STD=1",
            "-I" + str(tree),
            *flags,
            str(source),
            str(tree / "start" / start),
            str(tree / "start/start.cpp"),
            "-lgcc",
            "-o",
            str(exe),
        ]
        code = subprocess.run(
            cmd, check=False, stdout=log, stderr=subprocess.STDOUT, timeout=240
        ).returncode
        stage = "build"
        if not code:
            stage = "linkage"
            code = int(not static_linkage(exe))
        if not code:
            stage = "run"
            code = subprocess.run(
                [*emu, str(exe)],
                check=False,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=60,
            ).returncode
    report.append(
        {
            "test": name,
            "stage": stage,
            "exit": code,
            "passed": code == 0 and stage == "run",
        }
    )
    print(report[-1], flush=True)
(dest / "report.json").write_text(json.dumps(report, indent=2) + "\n")
raise SystemExit(any(not row["passed"] for row in report))
