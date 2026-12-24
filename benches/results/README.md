# fibmalloc measurements

<!-- bench:date -->

## Allocation on 24 December 2026

<!-- /bench:date -->

The [comparison](../../README.md#comparison) starts with the main thread, first with locking enabled and then with locking disabled. The two- and eight-worker runs cover both local frees and exchanges of 256 pointers. The [latency ratios](../../README.md#latency-ratios) compare fibmalloc with each peer using matched rounds. The [measurement procedure](../../README.md#benchmark-results) explains the clocks, the CPU quota and the separate measurements of boot and first writes.

| Configuration | Summary | Individual rounds and builds |
| --- | --- | --- |
| Main thread, locking on and off | [Medians](single.bbench) | [JSON](single.json) |
| Two workers | [Medians](workers-2.bbench) | [JSON](workers-2.json) |
| Eight workers | [Medians](workers-8.bbench) | [JSON](workers-8.json) |
| Two freestanding workers | [Medians](workers-native.bbench) | [JSON](workers-native.json) |

The latency charts show medians and p99.9 times in nanoseconds. Each column uses the fastest allocator in that column as the color reference. Expand the [comparison tables](../../README.md#comparison) for the recorded TSC reference cycles.

![Latency on the main thread with locking enabled and disabled](../charts/single.svg)

<details>
<summary>Two- and eight-worker latency charts</summary>

![Local and cross-thread latency with two workers](../charts/workers-2.svg)

![Local and cross-thread latency with eight workers](../charts/workers-8.svg)

</details>

[Archived measurements](archive.md)
