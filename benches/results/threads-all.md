# Two-worker allocator comparison

This is the 64-entry inbox comparison at `291e3af`. The [follow-up measurements](threads-remote.md) repeat the competition with the updated inbox.

[Raw rounds and build records](threads-all.json) · [Medians, paired ratios and startup](threads-all.bbench) · [Driver](../fib_threads.cpp) · [ABC and internal controls](threads.md)

Two workers pinned to separate physical cores ran seven rounds of 65,536 free-and-replace pairs per process, split equally between workers. Each round rotated allocator order and reused the same seed across builds. Local workers freed their own allocations. Swap workers traded batches of 256 pointers and freed each other's allocations. Mixed requests ranged from 1 to 512 bytes.

## Latency in timestamp-counter ticks

Each cell gives **p50 / p99.9**. The workers' histograms were merged in each process, then each percentile was summarized by its median across rounds. Bold marks the lowest value for each percentile, including ties. The timed pair includes checking a byte, freeing, allocating and writing a byte. Barriers and queue drains fall outside those timestamps.

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | 108 / 294 | 123 / 612 | 138 / 591 | 204 / 5,763 | 405 / 6,261 | 828 / 9,717 |
| fibmalloc, 16 MiB | 108 / 306 | 150 / 702 | 162 / 690 | 207 / 6,075 | 420 / 6,906 | 885 / 9,924 |
| abcmalloc | 129 / 405 | 168 / 798 | 198 / 957 | 162 / 72,191 | 354 / 146,431 | 402 / 320,511 |
| gperftools TCMalloc | 78 / 207 | 84 / 1,422 | **108** / **549** | **78** / 3,879 | **267** / 9,924 | **279** / **4,071** |
| Google TCMalloc | 99 / 276 | 102 / 840 | 117 / 4,719 | 99 / 11,241 | 276 / 12,321 | 291 / 41,118 |
| snmalloc | **72** / 264 | 84 / 933 | 129 / 558 | 81 / 5,460 | 324 / 58,956 | 621 / 80,895 |
| rpmalloc | 78 / **144** | **81** / **513** | **108** / 651 | 81 / 4,464 | 306 / 4,680 | 321 / 153,599 |
| jemalloc | 84 / 435 | 84 / 1,809 | 111 / 645 | 84 / 4,566 | **267** / 31,443 | 285 / 17,424 |
| mimalloc | 114 / 336 | 84 / 630 | 204 / 849 | 99 / 14,823 | 372 / 17,391 | 357 / 167,423 |
| glibc | 78 / 165 | 84 / 591 | 192 / 801 | **78** / **2,574** | 282 / **3,765** | 5,604 / 571,391 |
| oneTBB | 156 / 606 | 183 / 1,077 | 249 / 1,116 | 162 / 12,135 | 543 / 15,189 | 429 / 10,815 |
| libumem | 159 / 462 | 183 / 1,746 | 180 / 738 | 159 / 8,562 | 372 / 22,641 | 360 / 9,207 |

## Worker CPU time in ns per pair

This sums both thread clocks and divides by the aggregate pair count. The interval includes loop bookkeeping, histogram updates, handoffs and final queue drains. Bold marks the lowest median for each workload.

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | 53.3 | 63.9 | 64.9 | 159.0 | 258.1 | 454.8 |
| fibmalloc, 16 MiB | 53.5 | 71.6 | 71.9 | 164.9 | 262.7 | 484.6 |
| abcmalloc | 60.2 | 77.6 | 86.2 | 167.5 | 277.3 | 428.4 |
| gperftools TCMalloc | 43.8 | 50.8 | **54.3** | 91.1 | **180.3** | **175.5** |
| Google TCMalloc | 50.1 | 59.1 | 63.8 | 107.8 | 195.3 | 224.4 |
| snmalloc | **42.3** | 54.1 | 62.3 | 99.6 | 251.7 | 419.2 |
| rpmalloc | 43.2 | **48.6** | 55.2 | 101.5 | 207.4 | 304.8 |
| jemalloc | 45.6 | 51.4 | 62.0 | 93.9 | 202.9 | 198.8 |
| mimalloc | 56.8 | 50.5 | 88.4 | 108.9 | 284.1 | 346.7 |
| glibc | 43.4 | 50.0 | 83.6 | **89.5** | 192.9 | 2,377.1 |
| oneTBB | 69.1 | 85.6 | 110.7 | 138.2 | 321.2 | 386.8 |
| libumem | 71.4 | 89.6 | 79.8 | 121.8 | 248.3 | 210.6 |

## Wall time in ns per pair

Wall time includes barrier waits and descheduling. The shared host had a one-minute load average of 60.5 across 16 logical CPUs at the end of the run. The shorter sample budget and host contention limit precision, especially for handoffs. The [benchmark runner](../../scripts/bench.py) requires a million pairs per process for its formal timing check.

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | 90.5 | 90.8 | 287.1 | 14,696.4 | 15,020.7 | 10,550.1 |
| fibmalloc, 16 MiB | 121.8 | 163.0 | 119.6 | 15,051.5 | 10,820.3 | 10,588.8 |
| abcmalloc | 438.5 | 385.4 | 213.4 | 13,316.4 | 13,052.6 | 10,019.0 |
| gperftools TCMalloc | 89.6 | 108.8 | 120.5 | 17,802.7 | 11,091.0 | 14,830.9 |
| Google TCMalloc | 177.8 | 262.9 | 146.6 | 12,770.0 | 13,415.9 | 16,131.7 |
| snmalloc | 291.6 | 220.1 | 98.4 | 18,231.1 | 9,621.7 | 10,663.6 |
| rpmalloc | 203.8 | 62.2 | 86.4 | 14,161.4 | 15,263.8 | 14,705.4 |
| jemalloc | 174.8 | 131.1 | 150.7 | 17,942.9 | 12,344.7 | 11,355.2 |
| mimalloc | 135.0 | 207.2 | 219.0 | 12,840.5 | 13,312.9 | 12,527.4 |
| glibc | 152.5 | 70.7 | 254.0 | 17,832.7 | 12,269.7 | 11,561.6 |
| oneTBB | 156.7 | 450.6 | 257.9 | 9,838.4 | 11,021.6 | 14,213.9 |
| libumem | 204.4 | 330.8 | 229.5 | 15,305.3 | 9,384.2 | 13,014.5 |

## Peak process RSS in KiB

The peak includes both workers, benchmark storage, cold fill and startup. The 16 MiB configuration provisions that amount per worker. See the [startup table](threads-all.bbench) for boot and cold-fill times and minor faults.

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | 5,408 | 7,024 | 11,760 | 5,820 | 7,916 | 17,376 |
| fibmalloc, 16 MiB | 44,448 | 44,404 | 44,456 | 44,480 | 44,484 | 44,516 |
| abcmalloc | 5,264 | 5,548 | 9,292 | 5,340 | 5,592 | 13,436 |
| gperftools TCMalloc | 9,016 | 9,380 | 11,236 | 8,968 | 9,672 | 11,256 |
| Google TCMalloc | 8,164 | 8,500 | 10,272 | 8,212 | 8,600 | 10,468 |
| snmalloc | 5,324 | 5,932 | 7,328 | 5,416 | 6,184 | 12,568 |
| rpmalloc | 5,004 | 5,432 | 7,044 | 5,296 | 5,600 | 9,272 |
| jemalloc | 6,004 | 6,048 | 7,228 | 6,028 | 6,320 | 7,484 |
| mimalloc | 7,208 | 7,584 | 9,176 | 7,228 | 7,800 | 12,236 |
| glibc | 4,828 | 5,112 | 5,936 | 4,876 | 5,128 | 8,488 |
| oneTBB | 5,176 | 5,620 | 6,476 | 5,288 | 5,916 | 9,352 |
| libumem | 6,648 | 7,092 | 8,716 | 6,680 | 7,488 | 8,744 |

## Environment and reproduction

The run on 24 December 2026 used CPUs 15 and 14 of a Core i7-5960X, Linux 7.3.9 and GCC 16.2.1. The temporary shared-host profile allowed two CPUs, capped memory at 768 MiB and disabled swap. Each process warmed up with 8,192 operations per worker after filling 256 slots. Only completed samples were retained across guard retries. Any process interrupted by a memory pause was repeated.

Fibmalloc started at 64 KiB by default. The other fibmalloc build used the benchmark's 16 MiB per-worker budget and class demand. Both used the inline C++ API, as did pinned abcmalloc. Doctor was disabled. The other nine builds used C malloc and free. Loader probes verified both symbols for every provider. All runs used `GLIBC_TUNABLES=glibc.pthread.rseq=0`. A separate probe of the same Google TCMalloc library reported active per-CPU caches.

To repeat the comparison, first build the provisioned driver and run a short smoke test. Then include it as a separate executable in the full run. Use the same CPUs for both commands, choosing different physical cores if these CPU numbers are unavailable. The commands use the repository's standard guard.

```sh
scripts/guarded.sh env GLIBC_TUNABLES=glibc.pthread.rseq=0 python3 scripts/run_vs.py threads \
  --hpc --quick --allocator abc --thread-trace dual-32 --cpu 15 --other-cpu 14

scripts/guarded.sh env GLIBC_TUNABLES=glibc.pthread.rseq=0 python3 scripts/run_vs.py threads \
  --exe 'fibmalloc (16 MiB)' bin/vs/fib_threads-fib-hpc \
  --allocator abc --allocator jemalloc --allocator mimalloc --allocator rpmalloc \
  --allocator snmalloc --allocator tcmalloc --allocator libumem --allocator glibc \
  --allocator gperftools --allocator tbbmalloc \
  --thread-trace dual-32 --thread-trace swap-32 --thread-trace dual-mixed \
  --thread-trace swap-mixed --thread-trace dual-4k --thread-trace swap-4k \
  --cpu 15 --other-cpu 14 --pairs 7 --samples 65536 --first-seed 902314 --save threads-all-repeat
```
