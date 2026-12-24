# Allocation and free on the owning worker

On 20 December 2026 the new cache reduced a repeated **32-byte allocate, write and free** from 54.80 to 31.94 user core cycles. At **4 KiB** the cost fell from 55.27 to 31.90 cycles. With 4 KiB alignment it fell from 60.80 to 38.02. These are medians of seven paired runs against `7d4e4a6` on CPU 2. That revision is called `prior` or `base` below.

The [main comparison](#cycles-and-retired-instructions) uses a separate twelve-way rotation with cycles and retired instructions counted together. The [interactive table](comparison.html) shows all seven rounds of each warm workload. The [earlier report](../README.md) covers the whole-grant cache and the first arena changes.

## Cycles and retired instructions

Each iteration allocates one object, writes its first byte and frees it. The aligned case requests 4,096 bytes with 4,096-byte alignment. The fibmalloc headers match `1217cca`.

| Allocator | 32 B cycles | 32 B inst | 4 KiB cycles | 4 KiB inst | Aligned cycles | Aligned inst |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 32 | 61.00 | 32 | 60.75 | 38 | 74.75 |
| fibmalloc, 16 MiB | 32 | 61.00 | 32 | 60.75 | 38 | 74.75 |
| abcmalloc | 108 | 215.00 | 127 | 256.00 | 168 | 270.00 |
| gperftools TCMalloc | 44 | 82 | 47 | 85.02 | 92 | 126.02 |
| Google TCMalloc | 63 | 103 | 75 | 113.75 | 118 | 145.75 |
| snmalloc | 30 | 50.16 | 51 | 76.67 | 101 | 112.67 |
| rpmalloc | 30 | 48.35 | 49 | 84.00 | 95 | 128.00 |
| jemalloc | 43 | 73.29 | 68 | 107.02 | 113 | 146.91 |
| mimalloc | 63 | 101.93 | 93 | 168.70 | 213 | 295.70 |
| glibc | 38 | 75.00 | 126 | 247.00 | 313 | 511.00 |
| oneTBB | 173 | 257.00 | 175 | 269.00 | 300 | 340.00 |
| libumem | 141 | 267.00 | 145 | 274.00 | 819 | 1,071.00 |

The hardware counted user-mode cycles and retired instructions together on one core of a shared Intel Core i7-5960X. The table shows medians of 12 rotating rounds of 1,000,000 operations, rounded to the nearest cycle and two decimal places for instructions. Google TCMalloc used per-CPU caching.

[Raw counts for all 432 loops](counters.csv) · [Mixed workloads](#warm-workloads) · [Size and memory graphs](#size-sweep) · [Disassembly and profiling](#instructions-on-an-ordinary-32-b-hit)

## Repeated requests

Each process warmed its worker, then allocated an object, wrote its first byte and freed it one million times. The [raw loop measurements](roundtrip.csv) include time enabled and time running for each counter. All 490 processes recorded unscaled cycles. The driver measured allocation alone, free alone, the timed round trip and an empty timestamp bracket in separate passes.

| Request | Prior | Current | abcmalloc | gperftools | snmalloc |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16 B | 55.50 | 32.41 | 106.82 | 44.60 | 29.88 |
| 32 B | 54.80 | 31.94 | 107.96 | 43.95 | 29.74 |
| 64 B | 56.55 | 31.93 | 108.38 | 45.59 | 29.68 |
| 256 B | 56.39 | 31.96 | 106.65 | 44.39 | 32.23 |
| 1 KiB | 58.44 | 31.72 | 125.90 | 45.61 | 34.37 |
| 4 KiB | 55.27 | 31.90 | 134.13 | 45.60 | 50.57 |
| 64 KiB | 57.19 | 32.18 | 182.05 | 47.62 | 55.11 |
| 4 KiB aligned | 60.80 | 38.02 | 172.40 | 92.63 | 101.13 |

Allocation alone at 32 B took 57 reference ticks at p50, down from 66. Gperftools took 60 and snmalloc took 57. At 4 KiB the results were 57, 66, 60 and 60 respectively. The empty bracket cost about 30 ticks. Timestamped measurements include that cost. Core cycles vary with clock frequency.

## Instructions on an ordinary 32 B hit

The table follows one successful iteration through the compiled code, including the loop back edge, pointer check, byte store, calls and any PLT jumps. It assumes warm TLS, an idle inbox between polls, the expedited borrower gate and hits in the relevant free lists. The [instruction ranges](hit-paths.csv) list inclusive addresses from objdump. The addresses for the new build and the external driver come from the grouped-counter binaries. [Build identities](counters.json.gz) include the library hashes. The [earlier driver's build record](drivers.json) identifies the original binary.

| Build | Allocation instructions | Free instructions | Driver instructions | Total | Encoded bytes on path | Conditional branches | Explicit stack references |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Prior | 51 | 38 | 10 | 99 | 412 | 22 | 9 |
| Current | 29 | 22 | 6 | 57 | 255 | 15 | 0 |
| gperftools | 35 | 35 | 12 | 82 | 332 | 13 | 1 |
| snmalloc | 17 | 21 | 12 | 50 | 198 | 6 | 1 |

**Register pressure.** The previous loop called `abc::balloc` at `0x40a8f3` and `abc::dealloc` at `0x40a90a`. Both saved and restored RBX and RBP, costing four stores and four loads per iteration. The driver also compared the loop index to a stack operand. Those saves preserve callee-saved registers. The temporary spills at `0x413c03` through `0x413c0d` only execute before `spill_hot` on a miss. The two peer libraries also avoid a frame on hits. Their one explicit stack reference is in the external driver. The table excludes implicit call and return stack accesses.

**Reuse.** The previous small allocation loaded the run, class and capacity, computed the slack limit and followed the slot index to the live byte. Free reloaded the run, temporal flag, slot and trim flag. The worker now caches the allowed request interval, capacity and address of the live byte together. A single unsigned subtraction and comparison covers both ends of the interval. Trimmed windows and temporal allocations retain their normal accounting. The shared gate still protects both operations and the live byte stays outside the grant.

**Polling.** On this loop the empty inbox check at `0x40d7a0` saves RDI across a call to `0x4194a0`, then restores it. That path adds 16 instructions once per eight allocator calls, or four per round trip on average. This explains why the counter reports about **61 instructions** for the 57-instruction loop. A pending remote free adds more work. The free-side poll at `0x40d883` must preserve RSI as well. The queue and its overflow path are unchanged.

**gperftools.** In `libtcmalloc.so.4.6.5`, `tc_malloc` starts at `0x27880`. It loads TLS, looks up the small class at `0x278bf` and pops a link stored in the freed object at `0x278ee`. On free, `0x21fea` shifts by 13 to index the page-to-class cache. A matching tag gives the size class directly. The code at `0x2201e` updates the head, link and count. Larger requests and class misses take different paths.

**snmalloc.** In the shim at revision `28004f0ef67a`, `malloc` at `0x1f790` indexes the small class table by `(size - 1) >> 4`, pops the in-object link and prefetches the next object. Local `free` at `0x1a210` indexes a 16 KiB slab map, compares the owner and appends the object to the slab's list. The fast path ends at `0x1a25f`. It needs occasional refills. Fibmalloc still has two gate entries, liveness stores and inbox polling on a repeated pair.

**Mixed sizes.** With 128 live objects a free usually misses the last pointer. The worker must identify the run, verify the exact slot and its liveness, and write a magazine entry. The allocation then consults the size class and magazine. GCC emits `imul` at `0x40a11c` and `rorx` at `0x40a124` followed by a bounds check. Each run's multiplier maps its stride to bit 15 in a 32-bit product. Offsets repeat no sooner than 4 MiB, beyond the largest window. An interior address therefore cannot produce a valid slot inside the window. The [regression](../../../tests/snapshot/reuse.cpp) compares offsets against division and checks request intervals against the original size rules. All targets use the same C++ code.

## Hardware counters

[Three rotating rounds of perf stat](perf.csv) cover eight workloads on CPU 2. Each row combines five fresh processes running one million samples apiece. The first group supplied latency, elapsed time and RSS. Counts below are median totals divided by the sample count, including process startup, warmup, timers and histogram work. These are larger than the counters around the isolated loop in the main comparison.

| Trace | Build | Instructions | Branches | Retired loads | Retired stores | Decoded via MITE | Supplied by DSB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 32 B | Prior | 159.02 | 37.35 | 45.86 | 22.71 | 41.18 | 106.97 |
| | Current | 131.55 | 30.04 | 38.04 | 18.93 | 27.28 | 96.69 |
| | gperftools | 142.27 | 27.96 | 42.26 | 18.64 | 30.14 | 108.06 |
| | snmalloc | 109.35 | 20.80 | 33.08 | 14.46 | 30.50 | 77.54 |
| Mixed 1–512 B | Prior | 213.46 | 40.64 | 51.75 | 29.84 | 46.48 | 152.78 |
| | Current | 201.41 | 41.18 | 52.61 | 26.61 | 38.14 | 151.23 |
| | gperftools | 144.71 | 27.04 | 41.11 | 18.71 | 31.65 | 109.06 |
| | snmalloc | 113.49 | 20.09 | 32.04 | 15.09 | 29.05 | 84.54 |

MITE counts micro-ops from the legacy decoders. DSB counts micro-ops from the decoded instruction cache. At 32 B the front end left 57.25 issue slots unfilled per sample, down from 90.80. Several causes can leave slots empty. Branch misses stayed near 0.02 per sample, and blocked store forwarding remained below 0.001 per sample. The data support a reduction in instruction and memory traffic. They cannot assign a precise cycle cost to each change.

Inlining increases code size. With the cycle-only driver held fixed, the workload binary's `.text` grew from 49,276 to 54,756 bytes. In the allocation driver it grew from 57,468 to 81,700 bytes across several timed and untimed loop copies. Both binaries kept the same `.bss` size. The grouped event reader changes the latter `.text` to 81,380 bytes.

[Exploratory trials](trials.csv) used three rotating 300,000-operation pairs at each size and one separate mixed workload of one million samples. Branch hints alone saved little. Splitting the hit path but re-entering the gate on misses (`leaf`) reached 38 cycles at 32 B and raised mixed p50 to 144 ticks. Using one guard per operation (`single`), precomputing intervals (`table`), deferring magazine promotion (`lazy`) and caching the live byte (`direct`) brought the loop down to about 32 cycles. Inlining more work hurt aligned requests. Moving inbox inspection and refill out of line restored the aligned result. Polling on every request (`queue`) and reducing magazine capacity (`narrow`) did not improve the overall result. The final row uses the current layout.

## Warm workloads

The [five-way run](workloads.bbench) used CPU 5 and consumer CPU 4. Each trace ran in seven rotating rounds of one million samples with seeds 902314 through 902320. Lower is better in every column. Here each cell gives the median of the seven process values. Win counts in the [workload chart](../../charts/workloads.light.png) use the median of seven within-round ratios. Scheduling delays on this shared machine have a large effect on elapsed time and high percentiles.

| Trace | Build | p50 ticks | p99.9 ticks | ns/sample | Peak KiB |
| --- | --- | ---: | ---: | ---: | ---: |
| 32 B | Prior | 90 | 159 | 142.21 | 4,720 |
| | Current | 75 | 147 | 151.37 | 4,708 |
| | abcmalloc | 138 | 330 | 195.53 | 4,660 |
| | gperftools | 81 | 189 | 167.53 | 8,532 |
| | snmalloc | 72 | 222 | 149.66 | 4,756 |
| 4 KiB | Prior | 90 | 267 | 153.33 | 4,716 |
| | Current | 75 | 144 | 162.65 | 4,700 |
| | abcmalloc | 165 | 471 | 174.06 | 4,712 |
| | gperftools | 84 | 258 | 125.76 | 8,532 |
| | snmalloc | 84 | 198 | 158.96 | 4,784 |
| Mixed 1–512 B | Prior | 123 | 612 | 192.14 | 5,312 |
| | Current | 117 | 537 | 165.45 | 5,332 |
| | abcmalloc | 180 | 669 | 206.66 | 4,748 |
| | gperftools | 87 | 435 | 138.20 | 8,768 |
| | snmalloc | 87 | 951 | 165.87 | 5,032 |

The new build won 19 traces on p50 against the prior build, tied on remote free and lost on server and compute. The server ratio rose 2.3% even though the two process medians both rounded to 132 ticks. Compute alternates between page ranks with a large live set. Rebinding the larger cache entry and walking the refill path cost more here. Retired stores rose from 34.59 to 41.08 and instructions from 215.78 to 233.83 per sample. Compute p50 rose from 126 to 132 ticks.

[Additional allocators](peers.bbench) and [Google TCMalloc with per-CPU caching](percpu.bbench) ran on CPUs 3 and 4. A probe of the same Google library reported inactive per-CPU caches with the host defaults and active caches with `GLIBC_TUNABLES=glibc.pthread.rseq=0`. The latter setting applied to every provider in the twelve-way comparison and the size sweep. The external drivers verified symbol bindings. C++ traces used the inline API for the two micron allocators and the C interfaces for external libraries. The C traces used C interfaces for every participant.

## Startup, growth and memory

The default x86-64 worker still starts with a 64 KiB window. The [provisioned workload run](provisioned.bbench) requested a 16 MiB budget and 32 slots per supported small class. Provisioned workers use 2 MiB windows. The [separate memory measurements](memory.csv) used seven rounds and a 32 MiB budget on CPU 6. With 8,192 ordinary 4 KiB allocations, default startup took 192 µs, added 336 KiB of RSS and incurred 67 minor faults. The prior build took 185 µs, added 316 KiB and incurred 66 faults. Peak RSS through the first fill was 43,508 KiB, up 24 KiB. Provisioning moved 4,947 faults into startup and reduced first-fill faults from 9,635 to 4,909.

[Cold growth](cold.bbench) measured 33 processes per build, each holding 1,024 separate 32 KiB grants and touching every page. In the first 8 MiB the default median was 60,063 ticks, compared with 60,173 previously, 46,487 for abcmalloc, 42,416 for gperftools and 36,573 for snmalloc. Provisioning reduced that first phase to 873 ticks and zero faults. In the next 24 MiB default and provisioned medians were 59,376 and 56,891 ticks. The default allocator still pays for write-prefaulting usable pages before publishing each ordinary window.

## Size sweep

### Latency and cycles

Each warm round trip allocates one object, writes its first byte and frees it. This broader sweep uses 100,000 samples per warm phase and a separate cycle-only run. The [main comparison](#cycles-and-retired-instructions) counts cycles and instructions together over 1,000,000 round trips per process. The p99.9 column times allocation alone, including the fenced timestamp overhead. The two memory columns cover a separate cold fill holding 32 MiB of ordinary 4 KiB requests.

| Allocator | 64 KiB cycles | 4 KiB alloc p99.9 (ns) | Full RSS (MiB) | Payload / RSS |
| --- | ---: | ---: | ---: | ---: |
| fibmalloc | 31.6 | 36.0 | 42.5 | 75.3% |
| fibmalloc, 16 MiB | 31.6 | 36.0 | 43.1 | 74.3% |
| abcmalloc | 181.1 | 42.0 | 68.8 | 46.5% |
| gperftools TCMalloc | 47.2 | 29.0 | 40.7 | 78.6% |
| Google TCMalloc | 178.7 | 1367.0 | 40.0 | 79.9% |
| snmalloc | 58.0 | 51.0 | 37.1 | 86.4% |
| rpmalloc | 58.4 | 29.0 | 36.7 | 87.2% |
| jemalloc | 2646.2 | 94.0 | 38.4 | 83.2% |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../charts/allocation-cycle-ratios.github.png">
  <img alt="User-mode core cycles per warm round trip for each fibmalloc configuration divided by each reference allocator at 18 sizes and alignments" src="../../charts/allocation-cycle-ratios.light.png">
</picture>

Each cell shows the median of eight ratios, one per matched block. A value of 0.80 means fibmalloc used 20% fewer user-mode core cycles. Blue and amber mark cases where both one-sided 95% bootstrap bounds fell on the same side of 1 after 5,000 resamples. Gray means the bounds included 1. [Ratios and bounds for every request](size-sweep/paired.csv)

Default fibmalloc used fewer cycles than abcmalloc, gperftools, Google TCMalloc and jemalloc on **18 of 18 cases**. It led rpmalloc on 13 and snmalloc on 12. The loop reuses one object. With 128 live objects in the [mixed small trace](#warm-workloads), median latency reached 117 ticks for fibmalloc, 102 for Google and 87 for both gperftools and snmalloc.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../charts/allocation-cycles.github.png">
  <img alt="User-mode core cycles and elapsed nanoseconds per warm round trip across all 18 request cases" src="../../charts/allocation-cycles.light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../charts/allocation-latency.github.png">
  <img alt="Warm allocation, free and round-trip p50 and p99.9 latency for each allocator and request size" src="../../charts/allocation-latency.light.png">
</picture>

The [round-trip table](size-sweep/roundtrip.csv) reports counter coverage, elapsed time and context switches. The [latency table](size-sweep/latency.csv) includes the empty timestamp bracket, warm allocation and free, and cold first writes.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../charts/allocation-comparison.github.png">
  <img alt="Paired warm elapsed time for each fibmalloc configuration divided by each of six reference allocators over all 18 cases" src="../../charts/allocation-comparison.light.png">
</picture>

The elapsed-time ratios use the same matched blocks and bootstrap procedure. Elapsed time includes kernel work and time spent descheduled. Scheduling delays on this shared host affected the short loops in particular.

### Memory use, occupation and fragmentation

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../charts/allocation-memory.github.png">
  <img alt="Full, peak and post-release RSS and requested bytes as a share of RSS for all eight configurations, plus published backing and occupation for the micron builds" src="../../charts/allocation-memory.light.png">
</picture>

At 32 MiB live in ordinary 4 KiB requests, the payload occupied **96.3%** of fibmalloc's published user backing and **19.1%** of abcmalloc's. Whole-process RSS also includes metadata, the runtime and measurement buffers. With 4 KiB alignment, peak RSS through refill and release reached **98.4 MiB** for fibmalloc, **108.8 MiB** for abcmalloc and **56.8 MiB** for gperftools. [Memory snapshots](size-sweep/memory.csv)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../charts/allocation-fragmentation.github.png">
  <img alt="Unused grant capacity and extra published backing and RSS growth after fragmented refill" src="../../charts/allocation-fragmentation.light.png">
</picture>

Internal fragmentation is the unused fraction of live grant bytes. To measure the effect of reuse, one process frees alternating objects and refills with half as many requests of twice the size. A fresh process builds the same live size mix. The graphs compare RSS growth relative to each process's starting RSS. With 32 KiB requests, fragmented refill grew RSS by **23.9 MiB** more than fresh fill for fibmalloc and **16.0 MiB** more for gperftools. [Matched refill measurements](size-sweep/fragmentation.csv)

### Worker boot and first writes

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../charts/allocation-cold.github.png">
  <img alt="Explicit worker boot time, median cold allocation with page writes, and cold-fill minor faults by request size" src="../../charts/allocation-cold.light.png">
</picture>

The cold fill writes one byte on every system page that intersects a request. At 4 KiB, default fibmalloc recorded **67** minor faults during explicit boot and **9,635** during fill. Provisioning moved work to startup, with **4,947** faults at boot and **4,909** at fill. Pinned abcmalloc initializes on its first allocation. The other allocators start the cold workload after the loader and benchmark harness have initialized. [Boot and first-write measurements](size-sweep/memory.csv)

### Reproduce the figures

The size sweep ran **3,456 processes** on CPU 6 of a shared Core i7-5960X. Each configuration ran in every order position once per case. Warm timing, fragmented refill and fresh fill each ran in a separate process. Each warm phase took 100,000 samples at every size. The cold burst targets 32 MiB with a cap of 32,768 live allocations and a minimum of four. The [22-workload comparison](#warm-workloads) used a separate run with 1,000,000 samples per process.

Run these commands from the repository root with NumPy and Matplotlib installed. The [capture](size-sweep/raw.json.gz) includes process results, build commands and library identities. The [December 10 archive](../../../research/benchmarks/allocation-profile/) retains the earlier measurements.

```sh
python3 scripts/workload_chart.py benches/results/unaligned/workloads.json \
  benches/results/unaligned/peers.json benches/results/unaligned/percpu.json
python3 scripts/allocation_analysis.py benches/results/unaligned/size-sweep/raw.json.gz \
  --results benches/results/unaligned/size-sweep
```

## Captures and reproduction

The host was a shared Core i7-5960X running x86-64 Linux. GCC 16.2.1 built the main drivers with `-O3 -march=native`. The [grouped capture](counters.json.gz) contains build commands, provider revisions, counters, scheduling data and the individual samples' summary statistics. [Per-process totals](counters.csv) preserve the exact integers behind the [comparison table](#cycles-and-retired-instructions). The [cycle-only control](cycles-only.bbench) on CPU 5 used the same 12-way rotation before the instruction counter was added. The [18-case sweep](size-sweep/raw.json.gz) used that cycle-only driver with the same allocator headers. Its [tables](size-sweep/) and the [main comparison](counters.bbench) have different sample counts and rotations.

Also recorded are the [tree microbenchmarks](tree.bbench), [full growth comparison](growth.bbench) and [original programs and pathways](legacy.bbench). Each text table has a JSON file of the same name. The runs used memory-limited systemd scopes with swap disabled and at most two CPUs per job. Checkpointed jobs resumed from completed groups. Use the normal guard on a host with sufficient memory.

```sh
scripts/guarded.sh env GLIBC_TUNABLES=glibc.pthread.rseq=0 python3 scripts/run_vs.py \
  --cpu 1 --other-cpu 0 --samples 1000000 --blocks 12 \
  --allocator abc --allocator gperftools --allocator tcmalloc --allocator snmalloc \
  --allocator rpmalloc --allocator jemalloc --allocator mimalloc --allocator glibc \
  --allocator tbbmalloc --allocator libumem --case 32 --case 4096 --case aligned4k \
  --capture logs/vs/counters.json --save counters allocations
scripts/guarded.sh env GLIBC_TUNABLES=glibc.pthread.rseq=0 python3 scripts/run_vs.py \
  --cpu 6 --other-cpu 1 --samples 100000 --blocks 8 --allocator abc \
  --allocator gperftools --allocator tcmalloc --allocator snmalloc --allocator rpmalloc \
  --allocator jemalloc --capture logs/vs/size-sweep.json allocations
scripts/guarded.sh python3 scripts/run_vs.py --cpu 5 --other-cpu 4 \
  --allocator abc --allocator gperftools --allocator snmalloc workloads
```

For the old build, compile `7d4e4a6` in a separate checkout with the same pinned dependencies. Supply its C++ and C drivers with `--exe prior PATH` in their respective runs. To inspect instructions, use the binaries identified by the captures. The following commands show one trace. Repeat each event group separately for the other traces. Use the verified library path as `LD_PRELOAD` with `fib_workloads-external` for a peer.

```sh
exe=bin/vs/allocation_profile-fib
/code/C++/coreset/bin/imgs/elf -s "$exe"
/code/C++/coreset/bin/imgs/bindump -N -j .text "$exe"
objdump -dC -Mintel --no-show-raw-insn "$exe"
for events in 'cycles:u,instructions:u,branches:u,branch-misses:u' \
              'idq.dsb_uops:u,idq.mite_uops:u' \
              'idq_uops_not_delivered.core:u,uops_retired.retire_slots:u' \
              'mem_uops_retired.all_loads:u,mem_uops_retired.all_stores:u' \
              'ld_blocks.store_forward:u,resource_stalls.sb:u'
do
  taskset -c 2 perf stat -x , -e "{$events}" -- env LD_BIND_NOW=1 LC_ALL=C \
    bin/vs/fib_workloads-fib tiny32 1000000 902314 2 1
done
```

## Validation

All 31 compatibility and snapshot checks, 32 selected native checks and eight freestanding builds and runs passed. The reuse regression also passed under i386, ARMv7 and AArch64 emulation. The i386 probe used micron startup because the host lacked the 32-bit static C library. The ARM matrix passed 22 of 23 cases within the normal timeout. The remaining AArch64 concurrency binary passed on a separate two-core run with no allocator or realloc-prefix errors. Its expected success status is 1.
