#!/usr/bin/env python3
"""run each original benchmark in a fresh process with matching profiles"""

import json
import os
from pathlib import Path
import subprocess
from prepare import BUILD, ROOT, prepare

result = []
for backend in ["abc", "fib"]:
    base = prepare(backend)
    source = BUILD / "reference" if backend == "abc" else ROOT
    out = BUILD / "legacy" / backend
    out.mkdir(parents=True, exist_ok=True)
    # both hosted allocators need the single threaded profile for these benchmarks
    config = (source / "src/config_amd64.hpp").read_text()
    gate = "#if defined(__micron_freestanding) && !defined(MICRON_ABC_MT)"
    assert config.count(gate) == 1
    single = out / "single_thread.hpp"
    single.write_text(config.replace(gate, "#if defined(MICRON_ABC_SINGLE_THREADED)"))
    for src in sorted((source / "benches").glob("*.cpp")):
        if src.stem.startswith("fib_"):
            continue
        exe = out / src.stem
        flags = [
            "-std=c++23",
            "-O2",
            "-march=native",
            "-w",
            "-DMICRON_ABCMALLOC_STD=1",
            "-DABCMALLOC_LOCAL_BENCH",
            "-I" + str(base),
            "-fno-stack-protector",
            "-fno-lto",
        ]
        if not src.stem.endswith("_mt_bench"):
            flags += [
                "-DMICRON_ABC_SINGLE_THREADED",
                f'-DABCMALLOC_CONFIG_HEADER="{single}"',
            ]
        libs = ["-lpthread"]
        if "pathways" in src.stem:
            libs += [
                "-ldl",
                "-l:libtcmalloc.so.4",
                "-ltbbmalloc",
                "-lmimalloc",
                "-ljemalloc",
            ]
        with Path(str(exe) + ".log").open("w") as log:
            stage = "build"
            try:
                code = subprocess.run(
                    [os.environ.get("CXX", "g++"), *flags, src, *libs, "-o", exe],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=240,
                ).returncode
                if code == 0:
                    stage = "run"
                    code = subprocess.run(
                        [exe], stdout=log, stderr=subprocess.STDOUT, timeout=900
                    ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        row = dict(
            backend=backend,
            test=src.stem,
            stage=stage,
            exit=code,
            passed=stage == "run" and code == 0,
        )
        print(row, flush=True)
        result.append(row)
        (BUILD / "legacy/report.json").write_text(json.dumps(result, indent=2) + "\n")
raise SystemExit(any(not r["passed"] for r in result))
