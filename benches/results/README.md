# fibmalloc measurements

<!-- bench:date -->

## Allocation on 24 December 2026

<!-- /bench:date -->

The [comparison](../../README.md#comparison) starts with the main thread, first with locking enabled and then with locking disabled. Workers free their own objects or exchange batches of 256 pointers through 64 KiB. At 65 MB and 128 MB they exchange one pointer at a time. The [latency ratios](../../README.md#latency-ratios) compare fibmalloc with each peer using matched rounds. The [measurement procedure](../../README.md#benchmark-results) explains the clocks, the CPU quota and the separate measurements of boot and first writes.

| Configuration | Summary | Individual rounds and builds |
| --- | --- | --- |
| Main thread, locking on and off | [Medians](single.bbench) | [JSON](single.json) |
| Two workers | [Medians](workers-2.bbench) | [JSON](workers-2.json) |
| Eight workers | [Medians](workers-8.bbench) | [JSON](workers-8.json) |
| Two freestanding workers | [Medians](workers-native.bbench) | [JSON](workers-native.json) |

The latency charts show medians and p99.9 times in nanoseconds. Each column uses the fastest allocator in that column as the color reference. Expand each [comparison](../../README.md#comparison) for hardware core cycles per pair. The summaries include the raw TSC percentiles.

![Latency on the main thread with locking enabled](../charts/single.svg)

![Latency on the main thread with locking disabled](../charts/single-no-locks.svg)

<details>
<summary>Two- and eight-worker latency charts</summary>

![Local and cross-thread latency with two workers](../charts/workers-2.svg)

![Local and cross-thread latency with eight workers](../charts/workers-8.svg)

</details>

## Many senders, one owner

In the [contention test](../fib_contention.cpp), three or seven threads free 32-byte objects from a single arena while the owner drains its inbox. The batch of 512 fits the inbox. The batch of 8,192 can reach the overflow bitmap. Each process runs one warmup batch and eight measured batches. The owner checks that every pointer has been released.

<!-- bench:contention -->

| Senders | Objects | p50 TSC | p99.9 TSC | Sender cycles/free | Instructions/free | Elapsed ns/free |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 8,192 | 123 | 1,443 | 330.3 | 170.4 | 2,398.4 |
| 7 | 8,192 | 126 | 7,482 | 465.8 | 173.5 | 16,482.6 |
| 7 | 512 | 93 | 3,426 | 456.7 | 117.3 | 485,894.5 |

<!-- /bench:contention -->

The table shows medians across [seven processes](contention.json). The p50 and p99.9 columns use TSC reference cycles around each free. The hardware counters include the sender loop, payload check and histogram update. Elapsed time includes barriers and the owner’s drain. All threads share the same two-core quota as the comparison. Run `scripts/guarded.sh --small python3 scripts/profile_contention.py` to repeat just this test.

[Small allocations, snmalloc and contention](snmalloc.md) · [Archived measurements](archive.md)
