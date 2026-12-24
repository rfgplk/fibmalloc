# fibmalloc measurements

## Threaded allocation on 24 December 2026

[Remote frees and native micron threading](threads-remote.md) · [Hosted rounds](threads-remote.json) · [Hosted medians](threads-remote.bbench) · [Freestanding rounds](threads-native.json) · [Freestanding medians](threads-native.bbench)

The new 512-pointer inbox holds two full handoff batches in the same space as the previous 64 full records. In the hosted 4 KiB exchange, paired worker CPU time fell by 32.6% and p99.9 latency fell by 32.4%. The tables separate default, provisioned and previous builds, pinned abcmalloc and nine other allocators.

### Previous 64-entry inbox at `291e3af`

[All 12 configurations, two workers](threads-all.md) · [Raw rounds](threads-all.json) · [Medians and startup](threads-all.bbench)

[Results, charts and reproduction](threads.md) · [Raw samples](threads.json) · [Summary tables](threads.bbench)

This earlier run compared one worker, two independent workers and two workers trading batches of 256 pointers. On two workers, fibmalloc had lower paired median latency for every local trace than pinned abcmalloc. Cross-thread handoffs had higher median latency and substantially lower p99.9. The original build and a separate tuning-only build quantify the impact of the allocator changes.

## Measurements on 20 December 2026

The [December 20 measurements](unaligned/README.md) include [cycles and retired instructions](../../README.md#comparison) for twelve configurations, an updated [interactive workload comparison](unaligned/comparison.html) and an [18-case size sweep](unaligned/size-sweep/).

## Whole-grant cache at `7d4e4a6`

[Open the interactive comparison](comparison.html) locally to switch between p50, p99.9, elapsed time and peak RSS. Select any cell to see the seven paired rounds. The measurements below compare `7d4e4a6` with `f714de9`. The [current README graphs](../../README.md#benchmark-results) use the later cache changes.

The largest gain came from reusing a whole grant on the owning worker. On a 4 KiB allocate, write and free loop, the median fell from **80.1 to 56.8 user core cycles**. For 4 KiB requests with 4 KiB alignment it fell from **116.3 to 61.8 cycles**. The aligned burst also needed 35% less peak RSS. The worker still starts with a 64 KiB window on this host.

The [profiling notes](profiling.md) trace these changes to the machine code and explain the two Google TCMalloc configurations. The main remaining gap is mixed-size reuse. A free that misses the last grant has to locate the run, check the exact slot and its live byte, and update the worker's cache.

## Paired warm workloads

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="chart-sweep/workloads.github.png">
  <img alt="Count of lower paired medians for tuned fibmalloc on 22 workloads against the original build and ten peers" src="chart-sweep/workloads.light.png">
</picture>

The chart counts a trace when the median of seven within-round ratios is below 1. Each trace has equal weight and ties are excluded. Google TCMalloc uses [active per-CPU caches](after-tcmalloc-percpu.json). Gperftools uses the system library. Each provider group ran separately, so a bar compares fibmalloc with that peer under the conditions of their paired run.

[Twenty C++ traces](after-paired.bbench) and [two C entry points](after-paired-c.bbench) each ran seven times with 1,000,000 samples per process. Each round rotated provider order and used the same seed across builds. The table gives medians of the seven process results. Latencies are timestamp counter ticks, about 0.333 ns each on this machine. Elapsed time includes the driver and descheduling.

| Trace | Build | p50 ticks | p99.9 ticks | ns/sample | Peak KiB |
| --- | --- | ---: | ---: | ---: | ---: |
| 32 B | Before | 96 | 225 | 207.36 | 4,720 |
| | Tuned | 93 | 342 | 204.17 | 4,708 |
| | abcmalloc | 141 | 612 | 258.27 | 4,596 |
| | gperftools | 81 | 162 | 169.37 | 8,520 |
| 4 KiB | Before | 114 | 330 | 227.35 | 4,728 |
| | Tuned | 90 | 204 | 181.26 | 4,708 |
| | abcmalloc | 162 | 528 | 264.23 | 4,720 |
| | gperftools | 84 | 285 | 165.13 | 8,532 |
| 4 KiB aligned | Before | 147 | 630 | 237.52 | 4,952 |
| | Tuned | 129 | 360 | 190.17 | 4,728 |
| Mixed 1–512 B | Before | 132 | 627 | 256.24 | 5,336 |
| | Tuned | 123 | 582 | 267.03 | 5,320 |
| | gperftools | 84 | 546 | 172.93 | 8,772 |
| POSIX 4 KiB | Before | 186 | 639 | 266.08 | 5,708 |
| | Tuned | 150 | 426 | 280.77 | 5,672 |

The median of the seven **within-round ratios** favored the tuned build on p50 for 22 of 22 traces, p99.9 for 18 and elapsed time for 17. Dividing the process medians above can give a different result. For example, 32 B p99.9 rose from 225 to 342 ticks in the table while the median paired ratio was 0.98. The 4 KiB paired ratios were 0.82 for p50, 0.62 for p99.9 and 0.81 for time. Mixed small allocations, medium allocations and compute each took 1–4% longer by paired elapsed time. The shared host had substantial competing CPU work. Small differences in elapsed time and high percentiles need a quieter rerun.

## Allocation, first write and free

The [round-trip measurements](paired-roundtrip.csv) used the allocation driver on CPU 5 with seven rotating rounds of one million operations. The driver counts user core cycles across the loop without per-call timers. All measurements in this table had full counter coverage. The reduction column uses the median percentage change within a round. Each build column gives its median cycles per pair.

| Request | Before | Tuned | Reduction | abcmalloc | gperftools | Google default |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 32 B | 61.2 | 56.6 | 9.2% | 109.0 | 44.4 | 170.5 |
| 4 KiB | 80.1 | 56.8 | 27.9% | 136.3 | 46.7 | 186.0 |
| 4 KiB aligned | 116.3 | 61.8 | 46.9% | 168.9 | 91.6 | 222.0 |
| 64 KiB | 78.6 | 54.9 | 29.4% | 180.8 | 46.7 | 291.2 |

All seven 4 KiB rounds used fewer cycles than the baseline, with reductions from 23.3% to 31.2%. The aligned 4 KiB reductions ranged from 45.8% to 48.8%. At 32 B, six of seven rounds improved. Across all seven rounds, gperftools used fewer cycles for each ordinary request size and more for aligned 4 KiB.

Google TCMalloc's per-CPU caches were inactive under the host defaults. A [second series](paired-percpu.csv) ran all participants with `GLIBC_TUNABLES=glibc.pthread.rseq=0` so TCMalloc could register restartable sequences itself. For 4 KiB the medians were 80.3 cycles before, 59.0 tuned, 46.2 for gperftools and 73.3 for Google. In the [matched warm run with per-CPU caches active](after-tcmalloc-percpu.bbench), tuned fibmalloc had a lower 4 KiB p50 at 90 versus 102 ticks. Google led on mixed small requests at 102 versus 123 ticks. The [default Google run](after-tcmalloc.bbench) and the system gperftools library are separate comparisons.

In the [other external comparisons](after-peers.bbench), snmalloc and rpmalloc led at 32 B with p50s of 72 and 75 ticks against fibmalloc's 93. At 4 KiB, jemalloc measured 84 ticks, snmalloc 87, and rpmalloc and fibmalloc both 90. Mixed small allocations still took 123 ticks in fibmalloc against 84 for glibc, mimalloc, rpmalloc and jemalloc.

## Worker startup and cold growth

Explicit boot, summarized across the 18 per-case medians in [before](before-allocations.bbench) and [after](after-allocations.bbench), includes provisioning. RSS includes the benchmark process. The 16 MiB profile requests 32 slots per supported small class and starts with 2 MiB windows.

| Worker | Boot ms | Minor faults | RSS KiB |
| --- | ---: | ---: | ---: |
| Before, default | 0.186 | 68 | 4,829 |
| Tuned, default | 0.180 | 66 | 4,860 |
| Before, 16 MiB | 20.389 | 4,948 | 24,361 |
| Tuned, 16 MiB | 21.179 | 4,946 | 24,363 |

The [cold growth run](after-growth.json) made 1,024 live 32 KiB grants per process and wrote each page. The table pools 33 fresh processes per build. The last column excludes samples with context switches. The unfiltered column shows their effect.

| Build | Phase | Faults/run | p50 ticks | p99.9 ticks | Uninterrupted p99.9 |
| --- | --- | ---: | ---: | ---: | ---: |
| Tuned | First 8 MiB | 3,620 | 59,670 | 57,935,856 | 520,230 |
| Tuned, 16 MiB | First 8 MiB | 0 | 861 | 4,410 | 4,410 |
| abcmalloc | First 8 MiB | 2,343 | 46,384.5 | 59,819,622 | 581,115 |
| gperftools | First 8 MiB | 2,052 | 42,346.5 | 42,763,530 | 278,745 |
| Tuned | Next 24 MiB | 9,086 | 59,010 | 34,099,974 | 423,216 |
| Tuned, 16 MiB | Next 24 MiB | 7,996 | 56,464.5 | 34,248,837 | 401,793 |
| abcmalloc | Next 24 MiB | 6,926 | 46,729.5 | 42,727,146 | 263,643 |
| gperftools | Next 24 MiB | 6,155 | 42,474 | 38,021,931 | 165,411 |

Default fibmalloc still pays for write-prefaulting usable pages before publishing each window. Its first 8 MiB took 3,620 faults per run both [before](before-growth.bbench) and after. Preprovisioning moves much of that work into boot. At 4 KiB, the [provisioned warm p50](after-provisioned.bbench) also fell from 114 to 90 ticks.

For 8,192 live **aligned** 4 KiB requests, first-fill faults fell from 37,656 to 23,706 and peak RSS across fill, holes, refill and release fell from 155,542 to 100,766 KiB. Ordinary 4 KiB requests stayed at 9,635 faults with 65,558 and 65,574 KiB peak RSS respectively. These are independent two-block runs with a 32 MiB payload budget.

## Size and alignment graphs

The [18-case sweep](after-chart-sweep.bbench) used eight rotating blocks with the tuned headers on CPU 2. It used 100,000 samples per warm phase at every size and a 32 MiB burst budget. All providers used the same setting for restartable sequences. The host interrupted the sweep several times. The runner resumed from complete blocks for each size, checked build identities and repeated each interrupted group of 24 processes.

The [raw capture](chart-sweep/raw.json.gz) includes the exact compiler commands and library paths. The [paired ratios](chart-sweep/paired.csv), [cycles](chart-sweep/roundtrip.csv), [latency](chart-sweep/latency.csv), [memory](chart-sweep/memory.csv) and [fragmentation](chart-sweep/fragmentation.csv) tables supply the per-size graphs. The seven-round results on CPU 5 above come from a separate experiment.

To collect another sweep with the same settings, run the following from the repository root.

```sh
scripts/guarded.sh env GLIBC_TUNABLES=glibc.pthread.rseq=0 python3 scripts/run_vs.py \
  --cpu 2 --other-cpu 1 --allocator abc --allocator gperftools --allocator tcmalloc \
  --allocator snmalloc --allocator rpmalloc --allocator jemalloc --samples 100000 \
  --capture logs/vs/chart-sweep.json --save chart-sweep allocations
```

## Files and conditions

Each runner capture has a human-readable `.bbench` table and the matching `.json` array with the underlying measurements. The `before` executable in paired runs is the original fibmalloc driver. The other fibmalloc entry in those runs uses the changed headers.

| Files | Coverage |
| --- | --- |
| `before-{tree,workloads,allocations,growth}` | Full local suite |
| [before-legacy](before-legacy.bbench) | Four original allocator programs and both pathways programs, each built against both allocators |
| `before-system`, `before-system-allocations` | abcmalloc, glibc, gperftools and oneTBB |
| `before-ports-*` | mimalloc, rpmalloc and snmalloc |
| `before-{jemalloc,libumem,tcmalloc}-*` | Each library compared separately |
| [before-provisioned](before-provisioned.bbench), [after-provisioned](after-provisioned.bbench) | All 22 traces before, six paired checks after |
| `after-{tree,allocations,growth,paired,paired-c}` | Local retests, paired C++ and C drivers, abcmalloc and gperftools |
| `after-tcmalloc*`, `after-peers` | Warm comparisons with Google and the other external providers |
| `after-chart-sweep`, [chart-sweep](chart-sweep/) | Two tuned worker configurations and six references at 18 sizes and alignments |
| [after-cache-trials](after-cache-trials.bbench) | Eight traces with alternative worker cache settings |

The machine was a shared Intel Core i7-5960X, Linux 7.3.9-300.fc45.x86_64, glibc 2.44, GCC 16.2.1, C++23, `-O3 -march=native`. Baseline commit `f714de99e106` used micron `b0a8e79867e2` and abcmalloc `08b137fa36f7`. Header digests start with `3aca6c0c9b39` before and `066eedbbdf88` after. Rebuild all translation units containing inline allocator code together.

Benchmarks ran in memory- and CPU-limited scopes with swap disabled. The host headroom guard was bypassed for these runs. Independent jobs overlapped, with no CPU isolation. The baseline comparisons ran in provider groups, with one full order rotation per group for the 18 allocation cases. They used 1,000,000 hot samples, capped at 100,000 from 256 KiB, and a 32 MiB burst budget. The first block in each comparison group was saved before resuming the remaining rotations with the same binaries. Cross-group wall times have different load conditions. Use within-group paired observations for comparisons.

## Correctness checks

The same tuned headers passed all 31 ABI and snapshot checks, 32 selected native cases including the hardening matrix, and eight freestanding builds and runs. The extra full-list spill and slot-index eviction regressions also passed in the default, one-hint and worker-policy builds.

All four capped endurance tests completed 65,536,000 operations apiece. The randomized test split the budget across ten seeds. The multithreaded realloc test moved all 65,536,000 grants across workers with zero hard errors, prefix errors or allocation failures.

The first QEMU matrix passed 22 of 23 cases within the runner timeout. AArch64 concurrency reached the five-minute limit during the last phase. Running the same executable separately with a longer timeout completed all phases with zero errors and the expected success exit of 1. Later attempts to repeat the whole matrix received termination signals, so the complete coverage comes from the first matrix and the individual retry.
