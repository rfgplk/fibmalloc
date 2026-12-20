# Fibonacci tree measurements

The baseline is fibmalloc `b6f3a43`. Both versions use micron `e9d603dae6c2`. The updated headers have SHA-256 digest `18ec067dbd50823bc72b3182887badacdf8c75d4265eb6c79a7dbf6137505662` from `scripts/prepare.py`.

## Isolated tree

[The benchmark](../../benches/fib_tree.cpp) measures initialization of 256 zeroed trees across all four layouts, repeated splits of the largest root for ranks 0–2 followed by immediate release, and filling a window with single pages before releasing them in order. Both allocation workloads maintain the worker's rank counters. One pair includes one take and one release.

| Median on amd64 | Baseline | Updated with MICRON_NO_SIMD | Updated with SIMD |
| --- | ---: | ---: | ---: |
| Initialization, ns/tree | 28.293 | 11.840 | 11.129 |
| Deep split and coalesce, ns/pair | 81.183 | 101.427 | 98.746 |
| Fill and drain, ns/pair | 20.539 | 17.759 | 19.679 |
| Deep split and coalesce, CPU ns/pair | 55.135 | 52.444 | 53.376 |
| Fill and drain, CPU ns/pair | 15.709 | 14.581 | 14.087 |

Twenty-one process triplets rotated the order of the three executables on logical CPU 15 of a shared Intel Core i7-5960X. The SIMD selection affects only initialization. Both pair workloads traverse the tree one node at a time because each step depends on the previous node. Scheduling and frequency varied between runs. The first three rows use wall time. The thread clock in the last two rows excludes time spent descheduled.

In the longer run, initialization took 61% less wall time with the updated SIMD build. Deep splits used 3% less CPU time and took 22% more wall time. Filling and draining used 10% less CPU time and took 4% less wall time.

An earlier nine-triplet wall-time run on CPU 15 measured 32.332 → 10.938 ns for initialization, 58.511 → 98.073 ns per deep split pair and 16.362 → 25.458 ns per fill pair. Large swings in wall time prompted the longer run with both clocks. These measurements describe the shared host.

Reproduce the current build from the repository root with a CPU available to the process. Add `-DMICRON_NO_SIMD` for the fallback or replace `-Isrc` with the baseline source directory for the original tree.

```sh
python3 scripts/prepare.py fib
mkdir -p bin/benches
scripts/guarded.sh g++ -std=c++23 -O3 -march=native -DABCMALLOC_DISABLE \
  -DMICRON_ABCMALLOC_STD=1 -Isrc -I.build/fib benches/fib_tree.cpp -o bin/benches/bench-tree
ABCMALLOC_BENCH_CPU=15 scripts/guarded.sh bin/benches/bench-tree
```

## Generated code

Each cell gives baseline → updated. Tree bytes are summed symbol sizes for four externally visible wrappers around `init`, `track`, `take` and `release`. They had zero call instructions on all four targets in both revisions. The last two pairs of columns cover [the ABI provider](../../tests/smoke/abi/provider.cpp) with default settings and with the policy flags from [the ABI suite](../../scripts/compat.py). Bytes include all `.text*` sections. Calls count static call instructions in the object, including indirect calls. Individual cold paths can change as the compiler adjusts inlining.

| Target | Tree bytes | Default bytes | Default calls | Policy bytes | Policy calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| amd64 | 1110 → 1006 | 45959 → 44802 | 215 → 206 | 47571 → 46410 | 218 → 208 |
| i386 | 1268 → 994 | 32850 → 31495 | 230 → 214 | 32807 → 31452 | 229 → 213 |
| ARMv7 | 912 → 826 | 21762 → 21294 | 193 → 179 | 21702 → 21250 | 194 → 180 |
| AArch64 | 1204 → 1204 | 40752 → 39872 | 226 → 212 | 43720 → 42436 | 226 → 214 |

GCC 16.2.1 on x86 and Arm GNU Toolchain 15.2.1 on ARM used C++23, `-O2`, `-DMICRON_ABCMALLOC_STD=1` and the target flags in [freestanding.py](../../scripts/freestanding.py). The provider uses `-fPIC`. No separate symbols were emitted for the extracted cache, split, quarantine, window untracking or aligned allocation helpers. The tree probe includes `<cmalloc.hpp>` with `-DABCMALLOC_DISABLE`. Each wrapper accepts a tree pointer and the operation's arguments at runtime. Inspecting `objdump -drC` showed two 128-bit loads and stores for the head table via `vmovdqu` on amd64, `movdqu` on i386, `vld1.64` and `vst1.64` on ARMv7, and `ldr q` and `stur q` on AArch64.

At `-O3` on amd64, the four wrappers totaled 1,661 → 1,535 bytes with zero calls. The default provider went from 60,009 to 53,112 bytes and from 215 to 192 calls. The policy provider went from 59,435 to 53,212 bytes and from 200 to 184 calls. Iterating the set bits in the initial rank mask kept GCC from unrolling separate loops for every possible root.

Compile this probe with the same include order as the benchmark, then inspect the four symbols with `nm -S` and the target's `objdump -drC`.

```cpp
#include <cmalloc.hpp>
using namespace abc;
extern "C" u16 take(__fib_tree *t, u8 rank) { return t->take(rank); }
extern "C" void release(__fib_tree *t, u16 id) { t->release(id); }
extern "C" void track(__fib_tree *t, usize *bins) { t->track(bins); }
extern "C" void init(__fib_tree *t, unsigned shape) { t->init(shape); }
```

## Paired allocator measurements

Each cell lists pinned abcmalloc `08b137fa36f7` first and the updated fibmalloc second. Seven fresh process pairs alternated order on the shared host. Each process warmed up for 8,192 operations and timed a million samples including the first-byte write. The columns give process medians. The timing criteria require all three one-sided 95% upper bounds on paired ratios to be below one. Peak RSS is measured separately.

| Worker | Trace | p50 ticks | p99.9 ticks | ns/sample | Peak MiB | Timing pass |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Default | tiny32 | 135 / 96 | 333 / 222 | 117.42 / 108.33 | 4.22 / 4.18 | no |
| Default | small-churn | 171 / 132 | 639 / 615 | 137.74 / 136.40 | 4.23 / 4.89 | no |
| Default | page4k | 159 / 114 | 486 / 336 | 154.03 / 109.80 | 4.29 / 4.29 | yes |
| Default | page64k | 177 / 111 | 465 / 321 | 136.89 / 109.40 | 4.28 / 4.99 | no |
| Provisioned | tiny32 | 135 / 96 | 405 / 357 | 125.49 / 97.01 | 4.23 / 23.34 | yes |
| Provisioned | small-churn | 171 / 135 | 651 / 624 | 137.05 / 129.04 | 4.34 / 23.37 | no |
| Provisioned | page4k | 159 / 111 | 474 / 429 | 146.41 / 110.40 | 4.26 / 23.36 | yes |
| Provisioned | page64k | 180 / 111 | 642 / 333 | 140.75 / 72.42 | 4.18 / 23.36 | yes |

All eight comparisons had lower median p50, p99.9 and elapsed time with fibmalloc. Four cleared all three bounds. With default provisioning, the upper bound reached 1.019 for tiny32 elapsed time, 1.009 and 1.211 for small-churn p99.9 and elapsed time, and 1.165 for page64k p99.9. With explicit provisioning the small-churn elapsed-time bound reached 1.003.

The default amd64 worker starts with a 64 KiB window. The provisioned profile requests 16 MiB per worker and 32 slots per supported small class with 2 MiB windows. The following medians cover the boot hook before warmup across the four traces.

| Fibmalloc profile | CPU | Boot ticks, abc / fib | Minor faults, abc / fib |
| --- | --- | ---: | ---: |
| Default | 15 | 33 / 559,797 | 0 / 71 |
| Provisioned | 15 | 33 / 43,093,600 | 0 / 4,951 |

## Cold growth

Each of 33 processes per profile allocated 1,024 live 32 KiB blocks and wrote one byte on every 4 KiB page. The first two latency columns pool all samples. The last latency column excludes allocations where the thread was descheduled. Minor faults are medians per process.

| Allocator | Payload added | p50 ticks | p99.9 ticks | p99.9 without switches | Minor faults |
| --- | --- | ---: | ---: | ---: | ---: |
| abc | first 8 MiB | 45,946.5 | 18,044,643 | 579,384 | 2343 |
| abc | next 24 MiB | 46,156.5 | 14,024,727 | 261,852 | 6926 |
| fib | first 8 MiB | 58,290.0 | 25,160,541 | 516,042 | 3620 |
| fib | next 24 MiB | 58,014.0 | 10,728,954 | 405,747 | 9086 |
| fib-provisioned | first 8 MiB | 885.0 | 5,028 | 4,977 | 0 |
| fib-provisioned | next 24 MiB | 55,269.0 | 9,341,112 | 406,002 | 7996 |

The provisioned worker had zero minor faults during the first 8 MiB of growth. It incurred about 4,951 minor faults at boot and peaked near 23.4 MiB RSS on the warm traces. The default worker incurred 71 minor faults at boot. Its first 8 MiB had a higher median latency than abcmalloc.

Reproduce the allocator comparisons with these commands. The paired summaries in `logs/vs/` include the timing criteria.

```sh
scripts/guarded.sh python3 scripts/run_vs.py --allocator abc tiny32 small-churn page4k page64k
scripts/guarded.sh python3 scripts/run_vs.py --allocator abc tiny32 small-churn page4k page64k --hpc
scripts/guarded.sh python3 scripts/run_vs.py growth --allocator abc
```
