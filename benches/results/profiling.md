# Where the cycles went

The [paired measurements](README.md) separate a single-object reuse loop from the benchmark driver, first touches and worker startup. The table below counts retired user instructions per measured sample in the workload executable. Each process also does initialization, 8,192 warmup samples, timestamps and histogram updates. Use the paired allocation loop for cycles spent on an allocate, first-byte write and free.

| Trace | [Before](perf-before.csv) | [Tuned](perf-after.csv) | [abc](perf-abc.csv) | [glibc](perf-glibc.csv) | [gperftools](perf-gperftools.csv) | [Google](perf-tcmalloc.csv) | [Google per-CPU](perf-tcmalloc-percpu.csv) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 32 B | 176.2 | 159.0 | 289.4 | 134.1 | 142.3 | 337.8 | 166.7 |
| 4 KiB | 202.4 | 159.0 | 330.7 | 328.7 | 145.3 | 348.6 | 177.9 |
| Mixed small | 231.6 | 213.5 | 368.6 | 136.1 | 144.7 | 341.6 | 175.3 |
| Compute | 228.4 | 215.7 | 422.6 | 507.3 | 150.8 | 382.6 | 221.1 |
| POSIX 4 KiB | 317.3 | 235.7 | 609.0 | 590.8 | 182.6 | 379.5 | 205.8 |

## Whole grants

In the [baseline 4 KiB cycle profile](hotspots.csv), `abc::alloc` took 18.38% of user samples and `abc::dealloc` took 17.28%. The driver workload function took 59.42%. The original small-slot cache returned whole grants to a per-rank list even when the next request immediately needed the same rank.

Coreset and objdump both show the list updates in the baseline workload binary. The following instructions are excerpts from the [identified executables](binaries.csv). Addresses are specific to these builds.

```asm
4111f7  mov    rax,QWORD PTR [rdi+r8*8+0x10]
4111fc  test   rax,rax
411205  mov    rsi,QWORD PTR [rax+0x8]
411209  mov    QWORD PTR [rdi+r8*8+0x10],rsi
41120e  dec    DWORD PTR [rdi+rdx*4+0xe8]
411215  mov    QWORD PTR [rax+0x8],0x0
41121d  mov    BYTE PTR [rax+0xd6],0x0
411224  mov    BYTE PTR [rax+0x18],0x1
```

Within `abc::alloc`, perf attributed 9.94% to the test at `4111fc`, 7.79% to the head update at `411209` and 6.04% to clearing the parked flag at `41121d`. Sample skid can move attribution between adjacent instructions.

The tuned worker reuses the same cache entry for a small slot or a whole grant. A rank hit inside the inlined allocation in `obtain` now checks that the grant is whole and matches the rank, clears availability and restores the live byte. It still checks whether this window tracks live objects for trimming.

```asm
4091f4  mov    rax,QWORD PTR [rdi+0x10]
4091f8  cmp    BYTE PTR [rax+0x32],0x0
4091fc  jne    4092c0
409202  cmp    cl,BYTE PTR [rax+0x39]
409205  jne    4092c0
40920b  mov    BYTE PTR [rdi+0x1c],0x0
40920f  mov    BYTE PTR [rax+0x3a],0x1
409213  cmp    BYTE PTR [rax+0x38],0x0
```

The cached grant stays charged to the run until spill or eviction. A second release sees a clear live byte. A mismatched small request spills the page to its bounded rank list or returns the run to the tree if the list is full. A 4,095-byte request still comes from a small run even though that slot has 4,096 bytes of capacity.

The [separate cache measurements](cache-events.csv) counted 54.93 versus 45.86 million L1 data loads per million 4 KiB samples. Misses were 70,166 versus 69,639. The main gain here is less work on a hit. Branches fell from 46.7 to 38.4 per sample. The tuned profile attributes 15.35% to `obtain` including the inlined allocation, and 14.72% to deallocation.

## Arena and alignment

The gate, poll counter and last entry now sit together. The wait loop for a borrower is out of line. The owner still checks requests, preserves nesting and uses a hardware fence where expedited membarrier registration failed. Slot refill and vacancy handling also moved out of the hit path. In the C++ driver, `abc::balloc` shrank from 1,398 to 995 bytes and `abc::dealloc` from 1,139 to 860. More inlining elsewhere grew total workload text from 47,283 to 49,276 bytes. Allocation profile text fell from 59,251 to 57,468 bytes.

Each run puts geometry next to the first live byte. Each ordinary magazine stores the 48 slot indices as bytes beside its count. The two pointers per slot form a separate array. The 64-worker inline pool fell from 2,752,512 to 2,211,840 bytes in BSS, or **43,008 to 34,560 bytes per worker**. This measures reserved storage. Process RSS also depends on which pages were touched.

Whole grants start at a 4 KiB boundary. With a power-of-two alignment of at least 4 KiB, the first usable aligned offset is between 4 KiB and one alignment, inclusive. The prefix fits in that gap. A 4 KiB payload aligned to 4 KiB therefore requests 8,192 raw bytes, down from 8,207 on amd64. That avoids rounding up to the three-page rank. C `free` checks the current grant's bounds and the existing prefix guard before falling back to owner lookup. Its share of POSIX 4 KiB cycle samples fell from 27.98% to 15.08%.

## Why mixed reuse still trails

The 128-live-object mixed small trace typically frees a different object from the most recent allocation. In the tuned profile, deallocation took 25.36% of samples. The code at `411f40–41200b` hashes the page, checks a hint and loads the run. At `412108–412155` it computes an index with a reciprocal multiply, checks the exact byte offset and liveness, and clears the live byte. At `412198–4121de` it updates the magazine. This trace counted 51.85 million L1 data loads for tuned fibmalloc versus 41.18 million for gperftools. Even with a correct hint, the run dereference and exact-slot checks remain.

* System gperftools 2.18.1 uses a short thread-local list path. In `libtcmalloc.so.4.6.5`, `tc_malloc` reads TLS, maps size to class and pops the first link around `2789c–278fa`. Its free aliases share the same entry point, which perf labels `tc_deletearray`. Fibmalloc also polls remote releases and coordinates with borrowers. The metadata lives outside the user grant.
* Google TCMalloc `ce325e7d1686` has a restartable per-CPU pop at `1ec2ca–1ec313` and push at `1e3e12–1e3e40`. With the host defaults, a probe of the same preloaded library reported the caches enabled but inactive. `strace -e rseq` showed glibc's 33-byte registration succeeded and the subsequent 32-byte registration failed with `EINVAL`. On 4 KiB, the sampled or per-thread allocation helper and `FreeWithHooksOrPerThread` took 13.79% and 9.34% of samples.
* With `GLIBC_TUNABLES=glibc.pthread.rseq=0` set only for the second experiment, the 32-byte registration succeeded and the probe reported active per-CPU caches. Both helpers fell below the 0.5% reporting cutoff. The benchmark runner's defaults were left unchanged.
* The remote trace spends much of its time waiting for the producer or consumer. The two workload functions accounted for 91.53% of tuned samples. Its elapsed time is particularly sensitive to descheduling.

## Cache experiments

[Three-round experiments](experiments.csv) measured a million untimed-loop pairs per process. The first three trials alternated each cumulative change with the original build. The last trial compared packed magazine indices with the preceding build. The labels identify development binaries.

| Trial | Change | 32 B cycles | 4 KiB cycles | Aligned 4 KiB cycles |
| --- | --- | ---: | ---: | ---: |
| base | Original, measured alongside page | 62.0 | 78.3 | 115.3 |
| page | Whole grant reuse and arena field order | 59.4 | 62.5 | 97.5 |
| layout | Run geometry, gate wait path and alignment | 56.8 | 58.5 | 61.2 |
| compact | Out-of-line slot handling and shorter owner path | 54.5 | 55.9 | 58.6 |
| magazine | Packed indices | 55.2 | 54.8 | 60.7 |

The final [cache trials](after-cache-trials.bbench) used the same headers with one switch changed. `narrow` set `FIBMALLOC_RUN_HINT_COUNT=64`. Compute p50 rose from 126 to 147 ticks. `wide` set it to 1,024 and left compute p50 at 126 while adding 12 KiB per worker. `bitmap` set `FIBMALLOC_RUN_BATCH=1`. Its mixed small p50 was 126 versus 123 ticks and peak RSS was 7,740 versus 5,316 KiB. These results favor keeping 256 hints and the ordinary magazines. Keeping reuse on the worker preserves ownership when a thread migrates. A shared CPU cache would need a way to transfer or borrow those grants safely.

## Reproducing the measurements

Build each revision in its own checkout with the same compiler and dependencies. Keep the original `fib_workloads-fib`, `fib_workloads-fib-c` and `allocation_profile-fib` drivers for matched retests. The [runner guide](../../README.md#benchmarks) lists providers, build inputs and the full CLI. Examples from the repository root follow. Adjust CPU numbers to the available affinity mask.

```sh
scripts/guarded.sh python3 scripts/run_benches.py --cpu 6 --other-cpu 5 --save local
scripts/guarded.sh python3 scripts/run_vs.py --cpu 6 --other-cpu 5 --save legacy legacy
scripts/guarded.sh python3 scripts/run_vs.py --cpu 6 --other-cpu 5 --allocator abc --allocator gperftools --save system
scripts/guarded.sh python3 scripts/run_vs.py --cpu 2 --other-cpu 1 --allocator tcmalloc --save google workloads
scripts/guarded.sh env GLIBC_TUNABLES=glibc.pthread.rseq=0 python3 scripts/run_vs.py --cpu 2 --other-cpu 1 --allocator tcmalloc --save google-cpu workloads
```

For the paired runs add `--exe before PATH` and select C++ traces with the original C++ binary, then `c-small posix4k` with its C binary. The round-trip CSV files use the allocation driver's `hot` mode, rotating the order by the sum of round and case indices. Cases in order are 32 B, 4 KiB, aligned 4 KiB and 64 KiB. Divide `core_cycles` by `samples` and scale by `enabled_ns / running_ns`. Multiply percentile ticks by `ns_per_tick` to obtain nanoseconds.

```sh
scripts/guarded.sh env LD_BIND_NOW=1 LC_ALL=C bin/vs/allocation_profile-fib hot 4096 0 5 1000000 33554432
```

The `perf-*.csv` files use three passes on CPU 2 for each of the 22 traces, with CPU 1 handling remote releases. The first pass supplies timing, RSS and the grouped core events. The cache and TLB columns in these files include perf's multiplex scaling. [Repeated detailed output](perf-detail.txt) uses `perf stat -d -d -r 3` on CPU 1. It includes multiplexing and missing L1 instruction events. Prefer [cache-events.csv](cache-events.csv) for cache comparisons. That pass uses CPU 4 and CPU 5 and collects two events at a time with the minimum observed running percentage recorded per row.

```sh
exe=bin/vs/fib_workloads-fib
trace=page4k
for events in '{cycles:u,instructions:u,branches:u,branch-misses:u},task-clock,page-faults' \
              'L1-dcache-loads:u,L1-dcache-load-misses:u,LLC-loads:u,LLC-load-misses:u' \
              'dTLB-loads:u,dTLB-load-misses:u,iTLB-load-misses:u'
do
  scripts/guarded.sh taskset -c 2 perf stat -x , -e "$events" -- env LD_BIND_NOW=1 LC_ALL=C "$exe" "$trace" 1000000 902314 2 1
done
for events in '{L1-dcache-loads:u,L1-dcache-load-misses:u}' '{LLC-loads:u,LLC-load-misses:u}' \
              '{dTLB-loads:u,dTLB-load-misses:u}' '{iTLB-load-misses:u,L1-icache-load-misses:u}'
do
  scripts/guarded.sh taskset -c 4 perf stat -x , -e "$events" -- env LD_BIND_NOW=1 LC_ALL=C "$exe" "$trace" 1000000 902314 4 5
done
scripts/guarded.sh taskset -c 2 perf record -o .build/page.data -e cycles:u -c 100003 -- env LD_BIND_NOW=1 LC_ALL=C "$exe" "$trace" 3000000 902314 2 1
perf report --stdio --no-children --percent-limit 0.5 -i .build/page.data
perf annotate --stdio --no-demangle -i .build/page.data -s _ZN3abc7deallocEPh
```

[Hotspots](hotspots.csv) are self percentages in separate three-million-sample profiles. All seven configurations cover `tiny32`, `page4k` and `small-churn`. Both fibmalloc builds also cover `compute`, `remote` and `posix4k`. Use the external workload binary with the appropriate `LD_PRELOAD` in the child environment for TCMalloc. The JSON build records identify each library and verified symbol binding. For Google, a small C probe called `TCMalloc_Internal_GetPerCpuCachesEnabled()` and `MallocExtension_Internal_GetPerCpuCachesActive()` after allocating 32 bytes. Both return a boolean.

Coreset tools came from `/code/C++/coreset/bin/imgs`. For the two TCMalloc libraries, inspect the exported `tc_malloc` or `malloc` symbol with `bindump -f` and compare the corresponding addresses in objdump.

```sh
tools=/code/C++/coreset/bin/imgs
"$tools/elf" -s "$exe"
"$tools/bin" -r -1 -s .text "$exe"
"$tools/bindump" -N -j .text "$exe"
objdump -dC -Mintel --no-show-raw-insn "$exe"
size -A "$exe"
nm -S "$exe"
```
