# Cross-thread frees on 24 December 2026

[Hosted comparison](#hosted-comparison) · [Freestanding comparison](#freestanding-comparison) · [Correctness](#correctness) · [Reproduction](#reproduction)

A pair in the exchange trace releases an object from the other worker and replaces it with a new one. The hosted 4 KiB exchange used **323.7 ns of worker CPU per pair**, down from 461.8 ns for the previous fibmalloc build. Gperftools TCMalloc used 171.9 ns. The ratio of process medians was 1.88×, down from 2.69× in this run. The [earlier competition](threads-all.md) measured 2.59×.

| Hosted 4 KiB exchange | p50 ticks | p99.9 ticks | CPU ns/pair | Wall ns/pair | Peak KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | 378 | 7,143 | 323.7 | 10,355 | 16,644 |
| fibmalloc at `291e3af` | 834 | 10,650 | 461.8 | 12,518 | 17,320 |
| abcmalloc | 393 | 322,559 | 424.9 | 12,694 | 13,440 |
| gperftools TCMalloc | 273 | 4,092 | 171.9 | 11,243 | 11,252 |

Within rounds, 4 KiB exchange CPU time fell by 32.6% against the previous build. The new queue used 23.6% less worker CPU than abcmalloc and 23.9% more peak RSS. Its p99.9 was 97.8% lower than abcmalloc's. Gperftools TCMalloc retained the advantage in worker CPU, p50, p99.9 and peak RSS. For 32 B and mixed exchanges, worker CPU fell by 8.8% and 14.2% while elapsed time rose by 6.7% and 8.4%.

## Where the time went

The [driver](../fib_threads.cpp) exchanges arrays of 256 pointers. The previous queue held only 64 records. A producer that ran ahead of the owner repeatedly acquired the overflow lock. The owner could also return runs to the Fibonacci tree just before it needed them again.

A separate instrumented 4 KiB exchange counted events on worker zero after warmup. The two processes used seed 902314 and 32,768 measured pairs per worker. The counters were absent from the timing builds.

| Worker zero | Previous | Updated |
| --- | ---: | ---: |
| Outgoing remote posts | 32,768 | 32,768 |
| Posts that spilled to bitmaps | 28,154 | 0 |
| Overflow lock acquisitions during drains | 14,275 | 0 |
| Runs returned to the Fibonacci tree | 2,164 | 3 |
| Received frees requiring a region lookup | 23,661 | 31,889 |

The updated owner still had to resolve the region for 97.3% of incoming frees after checking the last grant and page hints. Reducing repeated lookups for those pages is a candidate for further testing. These are counts from one diagnostic run. A stalled owner or more producers can still fill the queue.

The default 64-bit threaded build now stores 512 pointers in the same 4 KiB of cells. Each producer reserves a position and publishes a pointer. Only the consumer can release a position for reuse. The overflow bitmap still covers full queues and carries retirement markers for the pointer-only queue. The original sized queue remains available for scrubbing, Doctor, detailed inspection and 32-bit workers.

For a deep queue without spills the owner drains up to four entries. Its next poll comes after four arena lookups. Each outgoing remote release can defer the poll by one lookup, at most once per item drained. The delay accounts for both halves of a free-and-replace pair. A worker that only allocates still polls after four lookups. The [polling tests](../../tests/snapshot/remote_poll.cpp) check both rates.

A worker can also post frees without taking ownership of a shard. This matters when micron deletes a thread's launch arguments after its arena exit hook. The [native regression](../../tests/smoke/abi/freestanding_threads.cpp) caught two stale slot owners at `291e3af` after joining the workers. The new path leaves both slots available for reuse.

## Measurement protocol

The [hosted](#hosted-comparison) and [freestanding](#freestanding-comparison) tests use the same timed loop. Workers pin to CPUs 15 and 14 on a Core i7-5960X. The solo trace uses CPU 15. Local workers free their own objects. Swap workers exchange batches of 256 pointers at a barrier. Mixed sizes are uniformly selected from 1 through 512 B. Each worker fills 256 objects and warms up with 8,192 operations. The two workers divide each process budget equally.

Fenced timestamps cover checking one byte, freeing the object, allocating its replacement and writing the first byte. The two histograms merge before computing each process percentile. The summed thread CPU time and elapsed interval include the loop, histogram updates, handoffs and final drain. Worker creation, initial provisioning, cold fills and cleanup are outside the measured interval. Peak RSS includes the process and benchmark storage.

Each comparison ran seven rounds of 65,536 pairs per process, rotating build order within each trace and matching seeds 902314 through 902320. The tables show medians across processes. Charts and percentage changes use medians of within-round ratios. Dividing two table cells can yield a different ratio.

GCC 16.2.1 built the drivers for Linux 7.3.9 with the default 64 KiB starting window, except for the provisioned 16 MiB profile. All fibmalloc builds used the inline C++ API with Doctor off, as did pinned abcmalloc `08b137f`. The hosted comparison verified both malloc and free for the nine other providers. It used `GLIBC_TUNABLES=glibc.pthread.rseq=0`. Google TCMalloc reported active per-CPU caches. The static amd64 builds used micron `b0a8e79`, its startup code, TLS, `auto_thread` and barriers. ELF checks excluded a dynamic interpreter and shared dependencies.

The temporary shared-host guard allowed two CPU cores, capped memory at 768 MiB and disabled swap. Complete samples survived guard retries. A process interrupted by a memory pause was repeated. The one-minute load average reached 70.3 on 16 logical CPUs at the end of the hosted run. Scheduling especially affected barrier waits. The competition samples are below the million-pair threshold for formal timing claims.

## Hosted comparison

The 819 processes covered the same twelve configurations as the earlier competition, plus the previous fibmalloc build. The loader resolved `malloc` and `free` to the intended library for each of the nine external providers.

[Raw samples and build records](threads-remote.json) · [Medians, paired ratios and startup](threads-remote.bbench)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../charts/threads-remote.github.png">
  <img alt="Hosted release and replacement costs relative to abcmalloc and fibmalloc at 291e3af" src="../charts/threads-remote.light.png">
</picture>

### Change from `291e3af`

The median of the seven within-round percentage changes gives each pair equal weight. A negative value means lower cost.

| Trace | p50 | p99.9 | Worker CPU | Elapsed | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Solo 32 B | -2.6% | +1.5% | -0.2% | +18.3% | 0.0% |
| Solo mixed | 0.0% | -18.6% | -1.6% | -33.0% | +0.1% |
| Solo 4 KiB | +2.1% | +0.4% | +2.4% | +31.0% | -0.6% |
| Local 32 B | -2.7% | -8.4% | +2.3% | -13.9% | 0.0% |
| Local mixed | +2.4% | -2.1% | +1.0% | +20.2% | -0.2% |
| Local 4 KiB | 0.0% | +10.8% | +1.6% | -9.2% | 0.0% |
| Swap 32 B | -30.3% | -17.1% | -8.8% | +6.7% | -0.2% |
| Swap mixed | -19.1% | -5.0% | -14.2% | +8.4% | +1.2% |
| Swap 4 KiB | -53.2% | -32.4% | -32.6% | -23.5% | -4.1% |

### Latency in ticks

Each cell gives **p50 / p99.9** for a release and replacement. Bold marks the lowest median in each column, including ties.

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | 108 / 321 | 123 / 822 | 138 / 678 | 138 / 5,322 | 327 / 5,829 | 378 / 7,143 |
| fibmalloc at `291e3af` | 111 / 426 | 123 / 642 | 138 / 639 | 198 / 5,961 | 399 / 6,168 | 834 / 10,650 |
| fibmalloc, 16 MiB | 108 / 318 | 150 / 933 | 159 / 1,020 | 138 / 5,274 | 348 / 6,900 | 393 / 6,768 |
| abcmalloc | 129 / 612 | 168 / 870 | 198 / 1,200 | 162 / 72,191 | 351 / 146,431 | 393 / 322,559 |
| gperftools TCMalloc | 78 / 279 | 84 / 1,518 | **105** / **609** | **78** / 3,813 | **264** / 10,530 | **273** / **4,092** |
| Google TCMalloc | 99 / 582 | 102 / 1,074 | 117 / 4,767 | 96 / 11,004 | 273 / 12,264 | 288 / 40,452 |
| snmalloc | **69** / 294 | 90 / 972 | 129 / 630 | **78** / 5,508 | 321 / 57,837 | 606 / 83,455 |
| rpmalloc | 75 / 549 | 84 / **627** | 108 / 675 | 81 / 4,554 | 300 / 5,097 | 312 / 152,575 |
| jemalloc | 81 / 558 | 84 / 1,923 | 108 / 621 | 84 / 4,518 | 267 / 31,860 | 279 / 17,076 |
| mimalloc | 117 / 429 | 84 / 804 | 204 / 897 | 96 / 14,532 | 360 / 17,898 | 357 / 169,471 |
| glibc | 78 / **267** | **81** / 747 | 186 / 954 | **78** / **2,406** | 276 / **3,915** | 5,607 / 679,935 |
| oneTBB | 159 / 642 | 186 / 1,122 | 252 / 1,296 | 162 / 12,033 | 543 / 15,909 | 429 / 11,121 |
| libumem | 156 / 390 | 186 / 1,875 | 180 / 726 | 156 / 8,448 | 372 / 26,625 | 354 / 9,231 |

### Worker CPU time in ns per pair

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | 55.0 | 67.2 | 66.1 | 141.6 | 215.8 | 323.7 |
| fibmalloc at `291e3af` | 54.1 | 65.4 | 64.5 | 162.2 | 251.6 | 461.8 |
| fibmalloc, 16 MiB | 54.5 | 74.5 | 74.4 | 146.6 | 241.8 | 332.3 |
| abcmalloc | 59.1 | 78.9 | 87.5 | 168.0 | 278.2 | 424.9 |
| gperftools TCMalloc | 43.0 | 52.0 | **52.5** | 89.9 | **180.6** | **171.9** |
| Google TCMalloc | 51.4 | 60.8 | 65.4 | 102.7 | 195.1 | 215.2 |
| snmalloc | **40.6** | 55.9 | 61.6 | 100.5 | 250.1 | 422.1 |
| rpmalloc | 43.0 | **50.0** | 55.5 | 95.4 | 195.4 | 297.5 |
| jemalloc | 44.4 | 52.3 | 60.4 | 94.5 | 198.3 | 188.1 |
| mimalloc | 57.3 | 51.4 | 87.5 | 108.9 | 277.1 | 350.7 |
| glibc | 42.6 | 50.6 | 81.8 | **86.2** | 187.3 | 2,395.6 |
| oneTBB | 71.7 | 87.0 | 112.3 | 137.3 | 329.6 | 379.1 |
| libumem | 69.2 | 91.5 | 80.5 | 121.9 | 252.7 | 208.1 |

### Elapsed time in ns per pair

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | 124.8 | 281.8 | 149.0 | 14,068.9 | 13,087.1 | 10,355.1 |
| fibmalloc at `291e3af` | 110.4 | 190.2 | 164.1 | 14,204.6 | 11,476.2 | 12,518.4 |
| fibmalloc, 16 MiB | 124.6 | 214.7 | 198.8 | 12,656.2 | 12,343.7 | 9,304.7 |
| abcmalloc | 268.9 | 377.9 | 191.0 | 11,686.2 | 13,715.2 | 12,694.0 |
| gperftools TCMalloc | 159.9 | 148.5 | 105.8 | 15,852.9 | 10,523.9 | 11,243.4 |
| Google TCMalloc | 167.3 | 184.5 | 195.9 | 10,338.1 | 14,904.6 | 10,847.6 |
| snmalloc | 210.2 | 251.2 | 151.6 | 13,372.5 | 9,838.5 | 12,241.6 |
| rpmalloc | 299.1 | 104.1 | 130.3 | 9,343.7 | 9,303.0 | 16,930.5 |
| jemalloc | 140.1 | 166.0 | 140.8 | 12,614.9 | 12,295.1 | 11,633.3 |
| mimalloc | 183.8 | 201.2 | 208.5 | 9,735.9 | 12,381.2 | 10,354.7 |
| glibc | 121.1 | 104.0 | 213.0 | 12,733.8 | 11,312.0 | 13,104.1 |
| oneTBB | 177.3 | 328.5 | 601.7 | 12,080.5 | 13,784.3 | 9,327.0 |
| libumem | 273.2 | 519.7 | 240.2 | 11,133.9 | 11,834.1 | 12,454.6 |

### Peak RSS in KiB

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | 5,408 | 6,976 | 11,752 | 5,816 | 8,016 | 16,644 |
| fibmalloc at `291e3af` | 5,408 | 7,008 | 11,756 | 5,824 | 7,924 | 17,320 |
| fibmalloc, 16 MiB | 44,448 | 44,456 | 44,452 | 44,476 | 44,492 | 44,500 |
| abcmalloc | 5,260 | 5,556 | 9,340 | 5,348 | 5,596 | 13,440 |
| gperftools TCMalloc | 9,012 | 9,384 | 11,232 | 9,028 | 9,700 | 11,252 |
| Google TCMalloc | 8,184 | 8,520 | 10,268 | 8,220 | 8,592 | 10,448 |
| snmalloc | 5,332 | 5,936 | 7,396 | 5,416 | 6,168 | 12,536 |
| rpmalloc | 5,004 | 5,452 | 6,996 | 5,292 | 5,548 | 9,264 |
| jemalloc | 6,004 | 6,052 | 7,356 | 6,012 | 6,372 | 7,484 |
| mimalloc | 7,208 | 7,580 | 9,192 | 7,280 | 7,796 | 11,516 |
| glibc | 4,872 | 5,120 | 5,936 | 4,880 | 5,152 | 8,640 |
| oneTBB | 5,180 | 5,624 | 6,476 | 5,228 | 5,972 | 9,344 |
| libumem | 6,596 | 7,092 | 8,716 | 6,672 | 7,504 | 8,748 |

### Worker provisioning and first writes

Each worker fills 256 objects before warmup. The time columns show the slower worker in each process. Faults are summed across both workers. The summary file includes the same measurements for every profile and trace.

| Two local workers | Build | Boot µs | Boot faults | Fill µs | Fill faults |
| --- | --- | ---: | ---: | ---: | ---: |
| Local 32 B | fibmalloc | 18,349.71 | 134 | 9.97 | 1 |
|  | fibmalloc at `291e3af` | 15,728.53 | 134 | 13.52 | 1 |
|  | abcmalloc | 182.06 | 81 | 30.05 | 13 |
| Local mixed | fibmalloc | 19,281.93 | 134 | 227.37 | 201 |
|  | fibmalloc at `291e3af` | 12,547.57 | 134 | 293.94 | 201 |
|  | abcmalloc | 209.81 | 81 | 58.08 | 42 |
| Local 4 KiB | fibmalloc | 13,495.39 | 134 | 1,502.72 | 1,587 |
|  | fibmalloc at `291e3af` | 13,502.29 | 134 | 4,488.79 | 1,587 |
|  | abcmalloc | 191.42 | 81 | 1,006.01 | 1,031 |

### Million-pair local repeat

The short hosted run showed a 10.8% increase in paired local 4 KiB p99.9. A [seven-round repeat](threads-remote-local.bbench) used the same two binaries, seeds and CPU assignments with one million pairs per process. The [84 raw samples](threads-remote-local.json) cover every solo and local trace.

| Trace | p50 | p99.9 | Worker CPU | Elapsed | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Solo 32 B | -2.7% | +6.2% | +0.5% | -0.5% | +0.2% |
| Solo mixed | +2.3% | +2.4% | +1.2% | +9.8% | -0.2% |
| Solo 4 KiB | 0.0% | -0.9% | +1.4% | -12.5% | 0.0% |
| Local 32 B | 0.0% | -1.0% | +1.4% | +6.4% | -0.1% |
| Local mixed | 0.0% | -3.2% | +1.5% | -4.0% | +0.1% |
| Local 4 KiB | 0.0% | +3.1% | +1.2% | +16.9% | 0.0% |

In the longer run the two-worker local p50 matched the previous build at all three sizes. Local 4 KiB p99.9 was still 3.1% higher by paired ratio. Across all six traces the CPU increases ranged from 0.5% to 1.5%. These runs do not establish unchanged local performance.

## Freestanding comparison

All 189 processes used static amd64 binaries. For 4 KiB handoffs, the median fell from 467.3 to 325.6 ns of thread CPU time per pair. Paired p50 fell by 55.1% and p99.9 by 37.1%. The paired elapsed time fell by 14.2%, while the process medians were 15,095 and 16,275 ns per pair. The direction depends on how the barrier waits are summarized. Peak and retained RSS came from a single read of the process status file after the workers joined.

[Raw samples and build records](threads-native.json) · [Medians, paired ratios and startup](threads-native.bbench)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../charts/threads-native.github.png">
  <img alt="Freestanding release and replacement costs relative to abcmalloc and fibmalloc at 291e3af" src="../charts/threads-native.light.png">
</picture>

### Change from `291e3af`

The median of the seven within-round percentage changes gives each pair equal weight. A negative value means lower cost.

| Trace | p50 | p99.9 | Worker CPU | Elapsed | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Solo 32 B | -5.3% | -30.4% | -4.9% | -34.4% | -0.5% |
| Solo mixed | 0.0% | -9.0% | -1.9% | +72.5% | +0.5% |
| Solo 4 KiB | -2.1% | -1.8% | -1.3% | +16.3% | 0.0% |
| Local 32 B | 0.0% | +9.5% | -3.4% | +45.9% | +0.3% |
| Local mixed | 0.0% | +10.9% | +1.5% | -11.9% | 0.0% |
| Local 4 KiB | -2.1% | -7.4% | -0.8% | -13.6% | 0.0% |
| Swap 32 B | -34.8% | -9.7% | -12.8% | -12.1% | -0.2% |
| Swap mixed | -17.6% | -8.7% | -15.9% | -15.4% | +3.2% |
| Swap 4 KiB | -55.1% | -37.1% | -30.4% | -14.2% | -5.4% |

### Latency in ticks

Each cell gives **p50 / p99.9** for a release and replacement. Bold marks the lowest median in each column, including ties.

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | **108** / **312** | **117** / **654** | **141** / **657** | **135** / **5,052** | **327** / **5,748** | **390** / **6,966** |
| fibmalloc at `291e3af` | **108** / 498 | 120 / 720 | **141** / 729 | 207 / 5,697 | 408 / 6,081 | 855 / 11,022 |
| abcmalloc | 132 / 393 | 165 / 813 | 213 / 1,218 | 162 / 75,519 | 348 / 150,015 | 396 / 334,847 |

### Worker CPU time in ns per pair

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | **53.8** | **63.1** | **67.0** | **140.2** | **225.7** | **325.6** |
| fibmalloc at `291e3af` | 55.3 | 63.9 | 68.4 | 161.9 | 261.4 | 467.3 |
| abcmalloc | 60.7 | 77.5 | 93.0 | 168.7 | 276.1 | 429.3 |

### Elapsed time in ns per pair

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | 216.0 | 120.7 | 137.5 | 14,911.0 | 18,412.5 | 16,275.2 |
| fibmalloc at `291e3af` | 223.7 | 199.8 | 214.6 | 15,082.6 | 19,898.3 | 15,095.0 |
| abcmalloc | 179.0 | 253.6 | 306.9 | 11,917.8 | 20,369.8 | 11,059.3 |

### Peak RSS in KiB

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | 1,284 | 2,888 | 7,632 | 1,696 | 3,896 | 12,540 |
| fibmalloc at `291e3af` | 1,280 | 2,892 | 7,628 | 1,700 | 3,800 | 13,256 |
| abcmalloc | 1,096 | 1,384 | 5,176 | 1,172 | 1,424 | 9,272 |

### Worker provisioning and first writes

Each worker fills 256 objects before warmup. The time columns show the slower worker in each process. Faults are summed across both workers. The summary file includes the same measurements for every profile and trace.

| Two local workers | Build | Boot µs | Boot faults | Fill µs | Fill faults |
| --- | --- | ---: | ---: | ---: | ---: |
| Local 32 B | fibmalloc | 173.75 | 122 | 13.69 | 1 |
|  | fibmalloc at `291e3af` | 170.94 | 122 | 15.85 | 1 |
|  | abcmalloc | 173.09 | 72 | 29.63 | 13 |
| Local mixed | fibmalloc | 187.35 | 122 | 226.57 | 201 |
|  | fibmalloc at `291e3af` | 186.44 | 122 | 255.67 | 201 |
|  | abcmalloc | 208.32 | 72 | 63.48 | 42 |
| Local 4 KiB | fibmalloc | 181.56 | 122 | 1,810.23 | 1,587 |
|  | fibmalloc at `291e3af` | 188.62 | 122 | 1,593.32 | 1,587 |
|  | abcmalloc | 159.93 | 72 | 1,035.47 | 1,031 |

## Correctness

All four 16-worker runs finished with zero hard errors and zero prefix errors. Elapsed time covers the test process alone. The reallocation test moved every block to another worker on each epoch, with zero allocation failures. Each program printed its pass marker and returned its expected success status of 1. The [soak records](threads-soaks.json) include the compiler options, allocator header digest, binary hashes, timing, verification counts and test output.

| Runtime | Rigor test | Operations | Seconds | Verifications | Peak KiB |
| --- | --- | ---: | ---: | ---: | ---: |
| freestanding | `abcmalloc_soak_mt` | 65,536,000 | 92.1 | 191,556,752 | 371,584 |
| freestanding | `abcmalloc_soak_mt_realloc` | 11,526,144 | 44.8 | 11,624,448 | 286,976 |
| hosted | `abcmalloc_soak_mt` | 65,536,000 | 93.4 | 191,556,752 | 375,428 |
| hosted | `abcmalloc_soak_mt_realloc` | 11,526,144 | 44.5 | 11,624,448 | 287,296 |

The initial capped freestanding churn run completed in 18.2 seconds. To exercise each mode for at least 30 seconds, the final churn tests used a full verification sweep and fragmentation cycle every 1,024 operations per thread. The reallocation tests rotated 512 slots per worker for 1,407 epochs, sweeping every 65,536 operations. One earlier hosted churn attempt was interrupted by the memory guard. Only complete, uninterrupted runs are shown.

The [queue test](../../tests/snapshot/queue.cpp) covers a delayed producer, reservation order, capacity, snapshot boundaries and wraparound. The [worker test](../../tests/snapshot/workers.cpp) counts all 8,192 releases from four concurrent producers, including sized, unsized, C-style and retired grants. It also checks that a free-only worker never claims a slot. The tests passed with both the default queue and sized scrubbing. Polling passed with two, 512 and 1,024 entries.

The native worker regression ran five times for each of the default and two-entry inboxes. Each process started two waves of two workers and checked 32,768 cross-thread releases, TLS isolation, slot return and reuse. The upstream `micron/abcmalloc_mt` and `rigor/abcmalloc_cross_sized` tests also passed.

`python3 scripts/inspect_live.py` read the stripped PIE fixtures through `/proc/795663/mem` with Doctor off and `/proc/796875/mem` with Doctor on. The reader found both arenas, eight occupied grants and four pending frees in each process. The workers cooperated at a barrier. The reader never stopped either target. Both targets and the reader exited 0.

A release build with `ABCMALLOC_DOCTOR_RESCUE`, `ABCMALLOC_DOCTOR_RESCUE_CONSERVATIVE` and `MICRON_ABC_INSPECT_HISTORY` defined without `ABCMALLOC_DOCTOR_HELP` produced byte-identical hosted driver instructions to the default build. The SHA-256 of both `.text` sections was `7c6890ce26f772e2fd93596102284917b526d614e5e50bac137c5f6f76a3da26`. Neither executable contained Doctor symbols or a detailed inspection section.

The C caller, cross-translation-unit ownership, shared-library linkage, symbol and interposition checks passed for pinned abcmalloc and both fibmalloc profiles. The [Doctor tests](../../tests/snapshot/doctor.cpp) passed in help-only, aggressive and conservative modes. The [offset tests](../../tests/snapshot/descriptor.cpp) passed for the default and detailed descriptors on amd64.

## Reproduction

Run from the repository root with GCC, binutils, Matplotlib and the [comparison providers](../../README.md#comparison-providers) installed. Select two different physical cores if CPUs 15 and 14 are unavailable. These commands use the standard guard. The separate include tree keeps the original allocator consistent across the native worker and startup translation units.

```sh
python3 scripts/prepare.py fib
base=$(mktemp -d "$PWD/.build/threads-control.XXXXXX")
git archive 291e3af src | tar -x -C "$base"
mkdir "$base/include"
cp -a .build/fib/src "$base/include/"
ln -s src "$base/include/micron"
ln -s "$PWD/.build/micron/external" "$base/include/external"
ln -sfn "$base/src" "$base/include/src/memory/allocation/abcmalloc"

scripts/guarded.sh g++ -std=c++23 -O3 -march=native -w -pthread -DABCMALLOC_DISABLE \
  -DMICRON_ABCMALLOC_STD=1 -I.build/fib -I"$base/src" \
  benches/fib_threads.cpp -o "$base/hosted"

scripts/guarded.sh g++ -std=c++23 -O3 -march=native -w -static -no-pie \
  -ffreestanding -nostdlib -fno-stack-protector -fno-exceptions -fno-rtti \
  -DMICRON_ABC_MT=1 -DMICRON_ABCMALLOC_STD=1 -I"$base/include" -I"$base/src" \
  benches/fib_threads.cpp .build/fib/start/start.s .build/fib/start/start.cpp \
  -lgcc -o "$base/native"

scripts/guarded.sh env GLIBC_TUNABLES=glibc.pthread.rseq=0 python3 scripts/run_vs.py threads \
  --hpc --quick --allocator abc --thread-trace dual-32 --cpu 15 --other-cpu 14

scripts/guarded.sh env GLIBC_TUNABLES=glibc.pthread.rseq=0 python3 scripts/run_vs.py threads \
  --exe 'fibmalloc (16 MiB)' bin/vs/fib_threads-fib-hpc --exe baseline "$base/hosted" \
  --allocator abc --allocator jemalloc --allocator mimalloc --allocator rpmalloc \
  --allocator snmalloc --allocator tcmalloc --allocator libumem --allocator glibc \
  --allocator gperftools --allocator tbbmalloc --cpu 15 --other-cpu 14 \
  --pairs 7 --samples 65536 --first-seed 902314 --save repeat-hosted

scripts/guarded.sh env GLIBC_TUNABLES=glibc.pthread.rseq=0 python3 scripts/run_vs.py threads \
  --no-build --exe baseline "$base/hosted" --cpu 15 --other-cpu 14 \
  --thread-trace solo-32 --thread-trace dual-32 --thread-trace solo-mixed \
  --thread-trace dual-mixed --thread-trace solo-4k --thread-trace dual-4k \
  --pairs 7 --samples 1000000 --first-seed 902314 --save repeat-local

scripts/guarded.sh python3 scripts/run_vs.py threads --freestanding \
  --exe baseline "$base/native" --allocator abc --cpu 15 --other-cpu 14 \
  --pairs 7 --samples 65536 --first-seed 902314 --save repeat-native

scripts/guarded.sh python3 scripts/thread_chart.py --file benches/results/repeat-hosted.json --baseline baseline
scripts/guarded.sh python3 scripts/thread_chart.py --file benches/results/repeat-native.json --baseline baseline
```
