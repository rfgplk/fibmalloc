"""Opt-in compatibility runs of the original fixed benchmark programs."""

import json
import os
import re
import subprocess
import sys

from bench import process_env
from prepare import BIN, ROOT, prepare, reference


def parse(suite, backend, name, text):
    section = name
    for line in text.splitlines():
        if line.startswith("["):
            section = name + " " + line[1:].split("]")[0]
        if line.startswith("row "):
            data = dict(item.split("=", 1) for item in line.split()[1:])
            provider = (
                data["allocator"]
                .replace("abc", backend)
                .replace("tcmalloc", "gperftools")
            )
            op = data["workload"] + " " + data["phase"]
            metrics = {
                k: float(data[k])
                for k in (
                    "threads",
                    "count",
                    "cycles_per_op",
                    "ns_per_op",
                    "p50_ns",
                    "p999_ns",
                )
                if k in data
            }
            yield suite.record(
                "legacy",
                name + " with " + backend,
                op,
                provider,
                int(data.get("size", data.get("samples"))),
                metrics,
                raw=data,
            )
        elif re.search(r"\s\d+\s+\d+\.\d+\s+\d+\.\d+\s+\d+\.\d+$", line):
            left, ops, cycles, ipc, misses = line.rsplit(None, 4)
            if name == "abcmalloc_bench":
                n, op = left.split(None, 1)
            else:
                op, n = left.rsplit(None, 1)
            yield suite.record(
                "legacy",
                section,
                op.strip(),
                backend,
                int(n),
                {
                    "ops/rep": int(ops),
                    "cyc/op": float(cycles),
                    "IPC": float(ipc),
                    "bmiss%": float(misses),
                },
            )


def legacy(suite):
    args = suite.args
    results = []
    for backend in ["abc", "fib"] if args.comparison else ["fib"]:
        source = ROOT if backend == "fib" else reference()
        directory = source / "benches"
        sources = sorted(directory.glob("abcmalloc*_bench.cpp"))
        if args.comparison:
            sources.extend(
                sorted(
                    (directory / "vs" if backend == "fib" else directory).glob(
                        "malloc_pathways*bench.cpp"
                    )
                )
            )
        out = BIN / ("vs" if args.comparison else "benches") / "legacy" / backend
        single = out / "single_thread.hpp"
        if not args.no_build:
            out.mkdir(parents=True, exist_ok=True)
            base = prepare(backend)
            config = (source / "src/config_amd64.hpp").read_text()
            gate = "#if defined(__micron_freestanding) && !defined(MICRON_ABC_MT)"
            if config.count(gate) != 1:
                raise ValueError(f"{backend}: missing threading configuration")
            single.write_text(
                config.replace(gate, "#if defined(MICRON_ABC_SINGLE_THREADED)")
            )
        for src in sources:
            exe = out / src.stem
            if not args.no_build:
                flags = [
                    "-std=c++23",
                    "-O2",
                    "-march=native",
                    "-w",
                    "-DMICRON_ABCMALLOC_STD=1",
                    "-DABCMALLOC_LOCAL_BENCH",
                    "-I" + str(base),
                    "-I" + str(reference() / "external"),
                    "-fno-stack-protector",
                    "-fno-lto",
                ]
                if not src.stem.endswith("_mt_bench"):
                    flags += [
                        "-DMICRON_ABC_SINGLE_THREADED",
                        f'-DABCMALLOC_CONFIG_HEADER="{single}"',
                    ]
                libs = ["-pthread"]
                if "pathways" in src.stem:
                    libs += [
                        "-ldl",
                        "-l:libtcmalloc.so.4",
                        "-ltbbmalloc",
                        "-lmimalloc",
                        "-ljemalloc",
                    ]
                subprocess.run(
                    [os.environ.get("CXX", "g++"), *flags, src, *libs, "-o", exe],
                    stdout=sys.stderr,
                    check=True,
                )
            log = suite.logs / f"{backend}-{src.stem}.log"
            with log.open("w") as stream:
                subprocess.run(
                    [exe],
                    env=dict(process_env(), ABCMALLOC_BENCH_CPU=str(args.cpu)),
                    stdout=stream,
                    stderr=subprocess.STDOUT,
                    timeout=args.timeout,
                    check=True,
                )
            records = list(parse(suite, backend, src.stem, log.read_text()))
            if not records:
                raise ValueError(f"no measurements in {log}")
            yield from records
            results.append(
                {
                    "backend": backend,
                    "test": src.stem,
                    "stage": "run",
                    "exit": 0,
                    "passed": True,
                }
            )
    (suite.logs / "legacy.json").write_text(json.dumps(results, indent=2) + "\n")
