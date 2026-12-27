#!/usr/bin/env python3
"""check c linkage and ownership across translation units and run the allocator regressions"""

import json
import os
import subprocess

from prepare import BIN, BUILD, ROOT, prepare

dest = BIN / "compat"
dest.mkdir(parents=True, exist_ok=True)


def run(*args):
    print(" ".join(map(str, args)), flush=True)
    subprocess.run(args, check=True)


def symbols(file):
    rows = subprocess.check_output(["readelf", "-Ws", file], text=True).splitlines()
    return {
        (cols[7], cols[3], cols[4], cols[5])
        for line in rows
        if len(cols := line.split()) >= 8 and cols[6] != "UND"
    }


exports = {
    "malloc",
    "free",
    "calloc",
    "realloc",
    "aligned_alloc",
    "posix_memalign",
    "memalign",
    "valloc",
    "pvalloc",
    "__boot_abcmalloc",
}
cxx = os.environ.get("CXX", "g++")
worker_policies = [
    "-DFIBMALLOC_RUN_BATCH=1",
    "-DFIBMALLOC_SUBTREE_RECLAIM=1",
    "-DFIBMALLOC_RETAIN_BYTES_PER_WORKER=33554432u",
    "-DFIBMALLOC_RUN_HINT_COUNT=1024u",
    "-DFIBMALLOC_INBOX_SIZE=1024u",
]
run(
    "gcc",
    "-O2",
    "-fno-builtin",
    "-c",
    ROOT / "tests/smoke/abi/c_caller.c",
    "-o",
    dest / "caller.o",
)
baseline = None
for profile, backend, policies in [
    ("abc", "abc", []),
    ("fib", "fib", []),
    ("fib-single", "fib", ["-DMICRON_ABC_SINGLE_THREADED"]),
    ("fib-policies", "fib", worker_policies),
]:
    base = prepare(backend)
    flags = [
        "-std=c++23",
        "-O2",
        "-march=native",
        "-w",
        "-DMICRON_ABCMALLOC_STD=1",
        "-I" + str(base),
        "-I" + str((ROOT if backend == "fib" else BUILD / "reference") / "src"),
    ]
    objects = []
    for name in ["provider", "second"]:
        obj = dest / (profile + "-" + name + ".o")
        run(
            cxx,
            *flags,
            *policies,
            "-fPIC",
            "-ftls-model=initial-exec",
            "-c",
            ROOT / ("tests/smoke/abi/" + name + ".cpp"),
            "-o",
            obj,
        )
        objects.append(obj)
    exe = dest / profile
    run(cxx, *objects, dest / "caller.o", "-pthread", "-o", exe)
    run(exe)
    library = dest / ("lib" + profile + ".so")
    run(cxx, "-shared", *objects, "-pthread", "-o", library)
    shared = dest / (profile + "-shared")
    run(
        "gcc",
        dest / "caller.o",
        "-L" + str(dest),
        "-l" + profile,
        "-Wl,-rpath,$ORIGIN",
        "-o",
        shared,
    )
    run(shared)
    found = {s for s in symbols(exe) if s[0] in exports}
    assert {s[0] for s in found} == exports, found
    if baseline is not None:
        assert found == baseline, (found, baseline)
    baseline = found
    assert {s for s in symbols(library) if s[0] in exports} == found
    sections = subprocess.check_output(["readelf", "-SW", exe], text=True)
    expected = ".micron." + ("fibmalloc" if backend == "fib" else "abcmalloc")
    assert (
        expected in sections
        and (".micron.abcmalloc" if backend == "fib" else ".micron.fibmalloc")
        not in sections
    )
    if backend == "fib":
        for binary in (exe, library):
            output = subprocess.check_output(["readelf", "-SW", binary], text=True)
            geometry = next(
                s.split(".micron.fibmalloc ", 1)[1]
                for s in output.splitlines()
                if ".micron.fibmalloc " in s
            )
            assert "A" in geometry.split()[5] and "W" not in geometry.split()[5]
            assert ".micron.fibmalloc.roots " in output
            assert ".micron.fibmalloc.details" not in output
            assert not any("3abc6doctor" in name for name, *_ in symbols(binary))
    for guard in ["ABCMALLOC_DISABLE", "__micron_sanitizer_owns_heap"]:
        obj = dest / (profile + "-" + guard + ".o")
        run(
            cxx,
            *flags,
            *policies,
            "-D" + guard,
            "-c",
            ROOT / "tests/smoke/abi/provider.cpp",
            "-o",
            obj,
        )
        assert not {s[0] for s in symbols(obj)}.intersection(
            exports - {"__boot_abcmalloc"}
        )


def doctor_off_code(name, *options):
    exe = dest / name
    run(
        cxx,
        *flags,
        "-DABCMALLOC_DISABLE",
        "-fPIC",
        *options,
        ROOT / "tests/snapshot/doctor_off.cpp",
        "-pthread",
        "-o",
        exe,
    )
    run(exe)
    names = subprocess.check_output(["nm", "-C", exe], text=True)
    assert "abc::doctor::" not in names
    assert not all(f"abc::__resize_chunk<{mode}>" in names for mode in ("true", "false")), (
        "Doctor-off binary includes both resize specializations"
    )
    return subprocess.check_output(["readelf", "-x", ".text", exe])


ordinary = doctor_off_code("doctor-off")
rescue_only = doctor_off_code(
    "doctor-off-options",
    "-DABCMALLOC_DOCTOR_RESCUE",
    "-DABCMALLOC_DOCTOR_RESCUE_CONSERVATIVE",
    "-DMICRON_ABC_INSPECT_HISTORY",
)
assert ordinary == rescue_only, "rescue or history changed machine code without Doctor"

rescue = [
    "-DABCMALLOC_DOCTOR_HELP",
    "-DABCMALLOC_DOCTOR_RESCUE",
    "-DMICRON_ABC_INSPECT_DETAILS",
    "-DMICRON_ABC_INSPECT_HISTORY",
    "-DMICRON_ABC_VA_RESERVE_SIZE=2097152U",
    "-fno-omit-frame-pointer",
]
limits = [
    "-DMICRON_ABC_GUARD_ARENA_METADATA=true",
    "-DMICRON_ABC_CACHE_SLOTS_PRECISE=0",
    "-DMICRON_ABC_MAX_SHEETS_MEDIUM=1",
    "-DMICRON_ABC_MAX_SHEETS_HUGE=1",
]
for name, defs in [
    ("allocator_handoff_32", []),
    ("allocator_handoff_32", ["-DABCMALLOC_DOCTOR_HELP", "-fno-omit-frame-pointer"]),
    ("doctor", ["-DABCMALLOC_DOCTOR_HELP", "-fno-omit-frame-pointer"]),
    ("doctor", [*rescue, "-DMICRON_ABC_REDZONE=true"]),
    ("doctor", [*rescue, "-DABCMALLOC_DOCTOR_RESCUE_CONSERVATIVE"]),
    ("limits", limits),
    ("limits", [*limits, "-DFIBMALLOC_RUN_BATCH=1"]),
    ("limits", [*limits, "-D__ABC_ENTERPRISE", "-DMICRON_ABC_ENFORCE_PROVENANCE=true"]),
    ("tree", []),
    ("tree", ["-DFIBMALLOC_GUARD_PAGES=0"]),
    ("tree", ["-DFIBMALLOC_GUARD_PAGES=1", "-DMICRON_NO_SIMD"]),
    ("descriptor", []),
    ("descriptor", [*worker_policies, "-DMICRON_ABC_INSPECT_DETAILS"]),
    ("descriptor", ["-DMICRON_ABC_SINGLE_THREADED", "-DMICRON_ABC_INSPECT_DETAILS"]),
    (
        "single_thread",
        ["-DMICRON_ABC_SINGLE_THREADED", "-DMICRON_ABC_VA_RESERVE_SIZE=2097152u"],
    ),
    ("external", []),
    ("bitmap", []),
    ("bitmap", ["-DFIBMALLOC_BITMAP_REUSE=0"]),
    ("bitmap", ["-DFIBMALLOC_CLASS_DEMAND={0,1}"]),
    ("bitmap", ["-DFIBMALLOC_RUN_BATCH=1"]),
    ("reuse", []),
    ("reuse", ["-DFIBMALLOC_RUN_HINT_COUNT=1"]),
    ("reuse", worker_policies),
    ("remote_poll", []),
    ("remote_scrub", ["-DMICRON_ABC_ZERO_ON_FREE=true"]),
    ("remote_scrub", ["-DMICRON_ABC_POISON_ON_FREE=true"]),
    ("remote_poll", ["-DFIBMALLOC_INBOX_SIZE=1024u"]),
    ("remote_poll", ["-DFIBMALLOC_INBOX_SIZE=2u"]),
    ("queue", []),
    ("legacy", ["-DFIBMALLOC_LEGACY_SHEETS"]),
    ("temporal", ["-DFIBMALLOC_WORKERS=1"]),
    ("temporal", [*worker_policies, "-DFIBMALLOC_WORKERS=1"]),
    ("temporal", ["-DFIBMALLOC_WORKERS=1", "-DMICRON_ABC_REDZONE=true"]),
    ("temporal", ["-DFIBMALLOC_WORKERS=1", "-DMICRON_ABC_REDZONE=true", "-DMICRON_ABC_STATS"]),
    ("reclaim", []),
    ("reclaim", ["-DFIBMALLOC_CLASS_DEMAND={0,128}"]),
    ("reclaim", [*worker_policies, "-DFIBMALLOC_CLASS_DEMAND={0,128}"]),
    (
        "subtree",
        ["-DFIBMALLOC_BYTES_PER_WORKER=1048576", "-DFIBMALLOC_SUBTREE_RECLAIM=0"],
    ),
    ("subtree", [*worker_policies, "-DFIBMALLOC_BYTES_PER_WORKER=1048576"]),
    ("run_batch", worker_policies),
    ("retention", ["-DFIBMALLOC_RETAIN_BYTES_PER_WORKER=1"]),
    (
        "retention",
        [
            "-DFIBMALLOC_RETAIN_BYTES_PER_WORKER=6291456u",
            "-DFIBMALLOC_RUN_BATCH=1",
            "-DFIBMALLOC_SUBTREE_RECLAIM=1",
        ],
    ),
    ("spare", []),
    ("spare", ["-DMICRON_ABC_VA_RESERVE_SIZE=2097152U"]),
    ("worker_failure", ["-DFIBMALLOC_WORKERS=1"]),
    ("worker_failure", ["-DFIBMALLOC_WORKERS=1", "-DFIBMALLOC_BYTES_PER_WORKER=16777216U"]),
    (
        "workers",
        [
            "-DFIBMALLOC_CLASS_DEMAND={0,1536}",
            "-DFIBMALLOC_BYTES_PER_WORKER=1048576",
            "-DMICRON_ABC_VA_RESERVE_SIZE=2097152U",
        ],
    ),
]:
    exe = dest / (name + str(len(defs)))
    run(
        cxx,
        *flags,
        "-DABCMALLOC_DISABLE",
        *defs,
        ROOT / ("tests/snapshot/" + name + ".cpp"),
        "-pthread",
        "-o",
        exe,
    )
    run(exe)

exe = dest / "resource-failure"
run(
    cxx,
    *flags,
    "-fno-builtin",
    "-DMICRON_ABC_VA_RESERVE_SIZE=2097152U",
    ROOT / "tests/snapshot/failure.cpp",
    "-pthread",
    "-o",
    exe,
)
run(exe)

exe = dest / "stable-id-teardown"
run(
    cxx,
    *flags,
    "-DABCMALLOC_DISABLE",
    ROOT / "tests/snapshot/teardown.cpp",
    "-pthread",
    "-o",
    exe,
)
run(exe)
checks = [
    "pinned C caller and two C++ translation units",
    "identical C ELF symbol names, bindings and visibility",
    "same C object linked to both shared libraries",
    "C allocations resolve to linked provider across translation units",
    "native ELF descriptor and allocator exclusivity",
    "ordinary binaries omit Doctor and extended inspection",
    "ordinary resize calls share one implementation and ignore Doctor rescue and history flags",
    "32 workers resize, verify and release foreign grants with and without Doctor",
    "owner-only Doctor repair, conservative rescue and quarantine",
    "trailing metadata guards, strict provenance and tier limits",
    "read-only ELF geometry in executable and shared library",
    "descriptor offsets resolve live and freed slots",
    "empty registry lookups skip the guard and registered ranges remain visible across workers",
    "single-thread build skips allocator locks, thread hooks and remote frees",
    "single-thread C linkage, weak ELF exports and descriptor flags",
    "policy build preserves C linkage, weak ELF exports and descriptor offsets",
    "selective reclaim protects a queued live grant, a quarantined run and configured class demand",
    "run-local batch reservations remain invisible until allocation and survive remote overflow and freeze",
    "retention budgets round down to whole backings and release idle windows at worker exit and explicit relinquish",
    "bitmap selection, vacancy words, retirement, freeze and class demand",
    "1-, 256- and 1024-entry run hint tables validate slot boundaries, liveness and window eviction",
    "ordinary polls bound shallow rings and service backlogs and overflow",
    "full remote queues across counter wrap",
    "low-address region lookup and legacy owner lookup after address reuse",
    "temporal grants survive worker handoff, remote backlogs, freeze and redzone resizing",
    "large-rank pressure reclaims dead runs and preserves a queued live slot",
    "large-rank pressure preserves explicitly provisioned slot classes",
    "trim reuses prefaulted backing and releases it on relinquish and worker exit",
    "backing reuse also works outside a one-window virtual reservation",
    "disabled interposition",
    "sanitizer-owned heap",
    "four guarded forest prefixes",
    "four unguarded forest prefixes",
    "scalar tree initialization and free-list invariants",
    "worker prefault and remote overflow",
    "foreign freeze and relinquish",
    "failed C and C++ realloc preserve original storage",
    "failed worker extension preserves remote free and retries",
    "stable ID full-payload random teardown",
]
(dest / "report.json").write_text(
    json.dumps([{"test": name, "passed": True} for name in checks], indent=2) + "\n"
)
