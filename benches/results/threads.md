# Threaded allocation on 24 December 2026

These measurements describe the 64-entry inbox at `291e3af`. See the [follow-up comparison](threads-remote.md) for the current queue and native micron threads.

[Process medians](threads.bbench) · [Raw rounds, flags and build hashes](threads.json) · [Driver](../fib_threads.cpp) · [Chart code](../../scripts/thread_chart.py)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../charts/threads.github.png">
  <img alt="Median paired ratios for one worker, two local workers and two exchanging workers against abcmalloc and original fibmalloc" src="../charts/threads.light.png">
</picture>

## Results

The local two-worker tests spent 11–24% less worker CPU time per pair than pinned abcmalloc. Exchange medians were 15–123% higher, while p99.9 was 92–97% lower by the paired ratios. At 4 KiB the exchange cost 10% more CPU time and 29% more peak RSS than ABC. These costs matter when a worker frees large numbers of objects allocated by its peers.

| Two workers | Build | p50 ticks | p99.9 ticks | CPU ns/pair | Wall ns/pair | Peak KiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Local 32 B | fibmalloc | 108 | 321 | 52.86 | 115.29 | 5,396 |
| | abcmalloc | 132 | 396 | 59.73 | 235.71 | 5,276 |
| Local mixed | fibmalloc | 120 | 795 | 64.94 | 257.73 | 7,064 |
| | abcmalloc | 168 | 768 | 76.90 | 229.32 | 5,560 |
| Local 4 KiB | fibmalloc | 138 | 696 | 65.41 | 201.18 | 11,772 |
| | abcmalloc | 198 | 1,065 | 86.27 | 442.61 | 9,316 |
| Exchange 32 B | fibmalloc | 201 | 5,751 | 162.55 | 15,673.28 | 5,792 |
| | abcmalloc | 162 | 72,703 | 166.79 | 13,557.49 | 5,388 |
| Exchange mixed | fibmalloc | 405 | 6,429 | 255.54 | 15,661.69 | 8,052 |
| | abcmalloc | 351 | 146,431 | 280.47 | 15,139.50 | 5,664 |
| Exchange 4 KiB | fibmalloc | 885 | 10,674 | 472.10 | 12,320.80 | 17,424 |
| | abcmalloc | 396 | 323,583 | 426.28 | 14,235.77 | 13,476 |

Compared with the original build, handoff p50 fell by 7%, 5% and 2% for 32 B, mixed and 4 KiB. Handoff CPU time fell by 5%, 3% and 2%. Mixed p99.9 rose by 8%. Wall time fell by 2% for 32 B and rose by 22% and 23% for mixed and 4 KiB. The one-worker mixed trace also rose 10% at p50 and 7% in CPU time. The data do not establish performance neutrality across all traces.

### Million-pair local repeat

The shorter run's single-worker mixed regression prompted a [second measurement](threads-local.bbench) with seven rounds of **1,000,000 pairs** for each of the six local traces. [All 168 process samples](threads-local.json) use the same four binaries, CPUs and seeds. Each value below is the median paired ratio of the final build to the indicated control.

| Trace | p50 vs original | p99.9 vs original | CPU vs original | p50 vs tuning | p99.9 vs tuning | CPU vs tuning |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Solo 32 B | 1.00 | 0.94 | 1.01 | 1.00 | 0.99 | 1.00 |
| Dual 32 B | 1.00 | 0.99 | 1.00 | 1.00 | 0.88 | 1.00 |
| Solo mixed | 1.02 | 1.14 | 1.01 | 1.00 | 1.07 | 1.00 |
| Dual mixed | 0.98 | 1.04 | 0.99 | 1.00 | 1.03 | 0.99 |
| Solo 4 KiB | 1.00 | 0.96 | 1.00 | 1.00 | 1.05 | 1.00 |
| Dual 4 KiB | 1.00 | 0.95 | 1.00 | 1.00 | 1.01 | 1.00 |

The large solo mixed p50 difference shrank on repeat. Its p99.9 remained a concern. Against the tuning-only control, p50 matched at the displayed precision and CPU costs stayed within about 1%. The wall ratios still ranged from 0.78 to 1.10. This host could not resolve small elapsed-time differences reliably.

### Startup and first writes

Each worker claimed its arena and filled 256 live grants before warmup. These are medians for the two local workers. Times use the slower worker in each process. Minor faults are summed across the workers. Fibmalloc used its default 64 KiB starting window, ordinary growth and a 64-entry inbox. The ABC boot hook and arena claim perform different work. Both are included.

| Size | Build | Boot µs | Boot faults | Fill µs | Fill faults |
| --- | --- | ---: | ---: | ---: | ---: |
| 32 B | fibmalloc | 16,976.42 | 134 | 9.66 | 1 |
| | abcmalloc | 186.67 | 81 | 27.57 | 13 |
| Mixed | fibmalloc | 19,056.29 | 134 | 231.49 | 201 |
| | abcmalloc | 201.30 | 81 | 60.99 | 42 |
| 4 KiB | fibmalloc | 12,027.30 | 134 | 1,423.92 | 1,587 |
| | abcmalloc | 196.64 | 81 | 956.47 | 1,031 |

## Experiment

The run used GCC 16.2.1, Linux 7.3.9, CPUs 15 and 14 of a Core i7-5960X, and seven rounds of 200,000 pairs per process. All 252 processes ran under a temporary shared-host profile with two cores, a 768 MiB memory limit and swap disabled. The host reported a one-minute load average of about 71 on 16 logical CPUs at the end. Completed processes were checkpointed across memory guard retries. Interrupted samples were rerun. This shared-host run is below the million-pair threshold for formal timing claims.

Each process pins one or two workers to distinct physical cores. The solo and dual traces replace their own allocations. In the swap trace, both workers exchange arrays of 256 pointers at a barrier and free the other worker's objects. This exercises the 64-entry inbox and the overflow path when the owner falls behind. Every operation checks the outgoing first byte, releases the object, allocates a replacement and writes its first byte. The mixed trace draws sizes from 1 through 512 B. The fixed traces request 32 B or 4 KiB.

Each worker warms up for 8,192 operations after the cold fill. Both workers share the sample budget equally. Per-worker histograms are merged before computing percentiles. Fenced counter ticks cover one release and replacement. The wall interval runs from the first worker's start to the last worker's finish. CPU time is the sum of both thread clocks. Both include the loop, histogram, handoff barriers and final queue drain. Startup, cold fill, worker creation, final live-set cleanup and thread exit are outside the warm interval. Peak and retained RSS include the process and benchmark storage.

Each build runs in a fresh process. Rounds rotate build order and share a seed. The chart takes the median of within-round ratios. The tables take the median of each build's process measurements. Dividing two table cells need not reproduce the chart.

## Controlling for optional features

The `original` build uses unchanged headers from `28b719a`. The `tuning` control applies [only the remote queue changes](threads-poll.patch) to those headers. Both use the same new driver as the ordinary final build. Compare final versus tuning to isolate changes to diagnostics, hardening, configuration and inspection. Compare final versus original to include the new polling policy.

In the GCC amd64 release builds the tuning control and final driver both had 940 bytes of initialized data and 6,513,944 bytes of BSS. GNU `size` reported 82,643 and 82,471 bytes of text respectively. Their instruction streams differ. The ordinary executable carries FIBI v2 and no extended inspection section. Against the tuning control, the final build's nine median paired CPU ratios ranged from 0.97 to 1.02 and p50 ranged from 0.97 to 1.03. P99.9 ranged from 0.83 to 1.08. Elapsed ratios ranged from 0.72 to 1.34.

Adding `-DABCMALLOC_DOCTOR_RESCUE -DABCMALLOC_DOCTOR_RESCUE_CONSERVATIVE -DMICRON_ABC_INSPECT_HISTORY` **without** `ABCMALLOC_DOCTOR_HELP` to the final driver produced byte-identical `.text` (SHA-256 `55b13d2c2c8a4694cabaff7e533a9b67241020435fe3fa6a5b39690288ff0af4`). Neither binary had Doctor symbols or a FIBD section. Enabled diagnostics intentionally change allocation geometry and cost.

## Tuning decision

A first three-round, 100,000-pair trial exposed a median of 882 ticks for the original polling policy on 4 KiB handoffs versus 390 for abcmalloc. P99.9 was 9,855 versus 316,415 ticks. The owner was acquiring the overflow lock for one release at a time. The revised path reuses the already resolved region and updates the spill count under the existing lock. No queue capacity or worker budget changed.

In a second comparison of three rounds of 60,000 handoffs each, a backlog of at least eight spills triggered either a four-entry poll every second lookup or an eight-entry poll every fourth lookup. The table shows the original build and both candidates.

| Request | Poll budget | p50 ticks | p99.9 ticks | CPU ns/pair | Wall ns/pair |
| --- | ---: | ---: | ---: | ---: | ---: |
| 32 B | 2 | 219 | 6,105 | 174.3 | 22,315 |
| | 4 | 201 | 6,027 | 165.1 | 26,047 |
| | 8 | 174 | 5,895 | 168.1 | 26,816 |
| Mixed | 2 | 447 | 5,931 | 275.5 | 19,222 |
| | 4 | 399 | 6,078 | 259.0 | 20,102 |
| | 8 | 363 | 6,747 | 256.3 | 15,588 |
| 4 KiB | 2 | 957 | 10,479 | 498.3 | 14,118 |
| | 4 | 882 | 10,029 | 471.5 | 17,261 |
| | 8 | 681 | 11,022 | 482.5 | 20,843 |

The four-entry poll reduced worker CPU time for all three sizes and kept p99.9 closer to the original on mixed sizes and pages. Eight improved p50 further but increased p99.9 on those two traces. The four-entry trial also had higher elapsed medians. Wall time is especially sensitive to descheduling at the barriers.

## Reproduction

Run `ninja bench_threads` for fibmalloc alone or `ninja bench_threads_vs` for a fresh comparison with the pinned ABC build. These targets default to seven rounds of a million pairs per process. For the four builds in this report, run the following from the repository root with GCC, binutils and Matplotlib available.

```sh
python3 scripts/prepare.py fib
mkdir -p .build/mt-base .build/mt-control
git archive 28b719af2647e389e05ef27d36682671dd3ca845 src | tar -x -C .build/mt-base
scripts/guarded.sh g++ -std=c++23 -O3 -march=native -w -pthread -DABCMALLOC_DISABLE \
  -DMICRON_ABCMALLOC_STD=1 -I.build/fib -I.build/mt-base/src \
  benches/fib_threads.cpp -o .build/mt-base/threads
cp -R .build/mt-base/src .build/mt-control/
git apply --unidiff-zero --directory=.build/mt-control benches/results/threads-poll.patch
scripts/guarded.sh g++ -std=c++23 -O3 -march=native -w -pthread -DABCMALLOC_DISABLE \
  -DMICRON_ABCMALLOC_STD=1 -I.build/fib -I.build/mt-control/src \
  benches/fib_threads.cpp -o .build/mt-control/mt-control.threads
scripts/guarded.sh python3 scripts/run_vs.py threads --allocator abc \
  --exe original .build/mt-base/threads --exe tuning .build/mt-control/mt-control.threads \
  --pairs 7 --samples 200000 --save threads
python3 scripts/thread_chart.py
scripts/guarded.sh python3 scripts/run_vs.py threads --no-build --allocator abc \
  --exe original .build/mt-base/threads --exe tuning .build/mt-control/mt-control.threads \
  --thread-trace solo-32 --thread-trace dual-32 --thread-trace solo-mixed \
  --thread-trace dual-mixed --thread-trace solo-4k --thread-trace dual-4k \
  --pairs 7 --samples 1000000 --save threads-local
```

Use the same `--cpu` and `--other-cpu` on both runs to fix the affinity. The driver also accepts `--quick` through the Python runner. Use `--hpc` for the separate 16 MiB per-worker configuration. Keep load, affinity and provisioning comparable when measuring changes.
