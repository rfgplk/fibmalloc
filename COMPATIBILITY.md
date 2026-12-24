# Micron 1.11 allocator migration

Fibmalloc implements the public ABC allocation interface. Its physical allocation units, recovery rules, inspection format and provisioning model differ. Replace the allocator as a unit and rebuild every translation unit that emits inline C++ code. A pointer belongs to the provider that created it. Do not mix allocators in one process or carry live heaps across the replacement.

The [prepared integration tree](scripts/prepare.py) uses a clean export of [micron 1.11](https://github.com/rfgplk/micron.cpp/tree/4db7f6d3d4315a66c47e5a6dc6b9cf1a7ec12121) at `4db7f6d3`. The [ABI check](src/version.hpp) requires ABI 9. Measurements and the C linkage comparison use standalone abcmalloc `08b137fa`.

Micron's `__heap_range` uses `within` for provenance and `query_size` for an exact base. For interior pointers it checks both endpoints. A successful endpoint check alone cannot establish that both addresses belong to the same live grant.

## Caller compatibility

| ABC use in micron | Fibmalloc contract |
| --- | --- |
| `<micron/cmalloc.hpp>`, `abc::__abc_allocator`, allocation policy and advanced allocator adapters | Keep the micron umbrella and replace its allocator headers together. Native and aligned allocation, bounded resize, typed fetch, sized and unsized release, temporal grants and retirement remain available. Match the configuration across translation units, including shared libraries. |
| C allocation and startup | The weak C entry points are `malloc`, `calloc`, `realloc`, `free`, `aligned_alloc`, `posix_memalign`, `memalign`, `valloc` and `pvalloc`. Keep `__boot_abcmalloc`. Failed growth preserves the old grant. `ABCMALLOC_DISABLE` and sanitizer ownership suppress C interposition. Use `abc::warmup()` if the caller needs a readiness result. |
| `within`, `is_present`, `query_size`, `mark_at`, `unmark_at` | Containment accepts interior addresses in registered ranges. Presence and size need a live grant base or an external registration base. The external registry also supports the dedicated mappings used by fixed, guarded, huge, secure and immutable allocators. Release aligned grants with their matching API. A posted remote free can remain physically present until drain. |
| `balloc`, `fetch`, `resize_chunk`, `launder_chunk` | The caller may write the returned length. Class rounding and reuse mean this length can differ between providers. Use the requested length for byte APIs. Temporal reuse, retirement and persistent mode have distinct lifetimes. |
| `which`, `musage`, `musage<Sz>`, `stats` | Total mapped capacity, tier charges for runs and dedicated mappings, and available ordinary pages have different meanings. Their sum need not equal RSS or outstanding requests. `MICRON_ABC_STATS` is separate from micron's adapter statistics. |
| `freeze`, `freeze_sheet`, `relinquish` | Freeze protects an entire ordinary window or dedicated mapping. A window may contain several sizes and tiers. Release is still possible with read-only payload pages. Relinquish unpublishes the whole region, invalidates **all** siblings and forgets their live Doctor records. Persistent mode forbids this reset. Quiesce clients, including producers of remote frees, before invalidating their addresses. |
| Private ABC book, sheet, buddy, TLSF and cache types | No layout compatibility. `FIBMALLOC_LEGACY_SHEETS` builds the legacy test fixtures. They do not operate on Fibonacci windows. No separate public surgery entry point was found in the reviewed micron headers. |

## Doctor and recovery

Build with `-DABCMALLOC_DOCTOR_HELP -fno-omit-frame-pointer` for the diagnostic headers, ledger, leak reports, backtraces where supported, guarded probes, `abc::doctor::report`, `stats`, `is_tracked`, `fsck` and `audit`. The ordinary allocator compiles out these checks, the diagnostic header space and the ledger. The [ABI test](scripts/compat.py) checks ordinary binaries for Doctor symbols and optional ELF sections.

| Mode | On a detected fault |
| --- | --- |
| Help only | Report structural damage. A corrupt release uses the configured failure path. The ordinary invalid unsized free remains diagnostic. |
| Also define `ABCMALLOC_DOCTOR_RESCUE` | An explicit owner `fsck()` or `audit()` can rebuild free-rank heads, links, masks, arena rank inventory and used counts. The sweep returns the sum of anomaly and repair counts. Run it again to verify. |
| Also define `ABCMALLOC_DOCTOR_RESCUE_CONSERVATIVE` | Report, drop invalid operations and quarantine damaged releases. Skip in-place repairs. |

A manual sweep takes the owner gate before the ledger lock. It skips foreign shards, validates the immutable forest partition against the page index and run geometry, and checks the live, retired and vacant sets and mapping totals before rebuilding any index. A broken partition, inconsistent geometry or unreadable mapping stops repair. It cannot infer lost allocations, restore payloads or repair another worker's shard. Run the sweep on each owning worker. Automatic reports do not rebuild the forest.

Aggressive rescue can also restore a duplicate diagnostic header during audit or local release when the live record, shadow, owner, size, bounds and canaries agree. It never writes a frozen grant. Corrupt slack or redzones and unrepairable releases are quarantined. A quarantined address remains physically occupied and unavailable for reuse. It is excluded from Doctor's live count. Release it only by safely relinquishing the entire region. Duplicate remote releases are rejected while the first recorded free awaits drain. The posting thread's ID and event are preserved.

## Configuration migration

| Control | Effect or replacement |
| --- | --- |
| `__ABC_AMD64`, `__ABC_EMBED`, `__ABC_ENTERPRISE`, `ABCMALLOC_CONFIG_HEADER` | Select one profile. A custom header supplies the complete set of constants. The embedded profile keeps per-class caching disabled. |
| `MICRON_ABC_SINGLE_THREADED` | Define in every allocator translation unit for a single-threaded process. Disables allocator locks and remote frees. Cannot be combined with `MICRON_ABC_MT`. The detail descriptor omits the pending and quiescence flags. |
| `MICRON_ABC_MT`, `MICRON_ABC_MAX_ARENAS`, `MICRON_ABC_VA_RESERVE_SIZE` | Hosted builds support multiple workers by default. Define `MICRON_ABC_MT=1` throughout a threaded freestanding build, including startup. The amd64 profile already defines it. The arena count sets the primary pool. Further workers use overflow nodes. Exhausting the aligned VA reservation falls back to separately indexed mappings. |
| `FIBMALLOC_BITMAP_REUSE` | Defaults to `1`. On an exact-class miss, a cache-enabled worker can use a larger run within the ordinary slack limit. Set it to `0` for exact-class run selection. Class demand and explicit tier limits disable the search. |
| `MICRON_ABC_GUARD_PAGES`, `FIBMALLOC_GUARD_PAGES` | Protect payload mappings. The native switch overrides the ABC default. |
| `MICRON_ABC_GUARD_ARENA_METADATA` | A trailing inaccessible page protects each dynamically mapped window descriptor, dedicated descriptor and overflow arena node. The fixed primary pool, radix directory and ledger have separate storage. Enabled by default with Doctor. Set explicitly to `true` for an ordinary hardened build, or `false` to opt out. The old unused default did not allocate a guard. |
| `MICRON_ABC_ENFORCE_PROVENANCE`, `MICRON_ABC_REDZONE` | Strict admission checks exact live bases before release or remote posting and disables the hot path. Redzones protect both ends of small slots and preserve their requested size. Whole page grants and dedicated mappings have different geometry. Doctor additionally shadows a diagnostic header. |
| `MICRON_ABC_ZERO_ON_ALLOC`, `MICRON_ABC_ZERO_ON_FREE`, `MICRON_ABC_POISON_ON_FREE`, `MICRON_ABC_PERSISTENT` | Select at most one free-time fill policy. Frozen pages skip writes. Persistent mode prevents recycling freed addresses. |
| `MICRON_ABC_CACHE_SLOTS_{PRECISE,SMALL,MEDIUM,LARGE}` | Explicit overrides select profile limits for all four tiers. Small slots use a limit per size-class magazine or run batch. Whole grants use a limit per parked rank. Zero disables that cache. The single-entry fast reuse path is bypassed with these overrides. The native bitmap batch holds at most 64 slots. |
| `MICRON_ABC_MAX_SHEETS_{PRECISE,SMALL,MEDIUM,LARGE,HUGE}` | An explicit override selects the profile limits for all five tiers. Each worker counts a window once per resident tier, including cached runs. Dedicated mappings count against huge. At a limit, allocation can still reuse existing capacity. A count is neither a byte budget nor a way to isolate classes. |
| `MICRON_ABC_CACHE_SIZE_FACTOR`, `MICRON_ABC_EAGER_HOT_TIERS`, `MICRON_ABC_PREALLOC_FACTOR`, `MICRON_ABC_ARENA_PAGE_BUF` | Legacy sizing inputs have no runtime effect. Supply measured per-worker bytes via `FIBMALLOC_BYTES_PER_WORKER` and per-class counts via `FIBMALLOC_CLASS_DEMAND`. There is no separate fixed sheet metadata buffer or automatic percentage of host RAM. |

Supply tier overrides before including the allocator. With no override, native cache depth and window growth are unchanged. The compatibility tiers on amd64 cover small classes up to 512 B, larger slots below 4 KiB, page requests through 32 KiB, larger whole grants and direct mappings. A rank or class is charged when the run is created. For an unconfigured amd64 worker the initial window is 64 KiB. A positive byte budget or class demand selects 2 MiB windows. See [worker provisioning](README.md#provisioning-a-worker) for a complete example.

Threaded builds query Linux barrier support at worker startup. If private expedited barriers are available, the first exclusive operation registers them for the process. A failure to issue an advertised barrier prevents the operation from modifying the window. Kernels without that feature use fences on both sides.

## Reading a fibmalloc heap

[inspect.hpp](src/inspect.hpp) is the base FIBI v2 contract. [inspect_detail.hpp](src/inspect_detail.hpp) adds an optional FIBD v1 section without changing the existing base. The following sections are independent of debug symbols. Read geometry from the ELF file and relocated pointers from the target image at its load bias. Reject unknown versions, ABI mismatches and truncated sections before chasing any pointers.

| ELF section | Reader contract |
| --- | --- |
| `.micron.fibmalloc` | Read-only FIBI magic, version, micron ABI, sizes and byte offsets. Use the target's pointer width and endianness. |
| `.micron.fibmalloc.roots` | Seven 8-byte slots for the arena pointer array, arena count, overflow head, topology, region index, layouts and VA base. Each slot contains a native pointer at its start, including on ILP32. |
| `.micron.fibmalloc.details` | With `MICRON_ABC_INSPECT_DETAILS`, read FIBD magic, 16-bit version and size, 64-bit feature mask and ordered 32-bit offsets and constants. Fields are relative to the named containing object. Zero is a valid offset. Use the feature bits. |
| `.micron.fibmalloc.details.roots` | Five more 8-byte slots for primary owner IDs, external page head, external registry lock, statistics and Doctor state. The final two addresses are null when disabled. |

1. Read the primary count as a 32-bit value bounded by `pool_slots`. Skip null entries. Follow the overflow list using `off_overflow_next` and add `off_overflow_arena` to each node. A returned worker slot can retain a heap. Walk both the ordinary window and dedicated lists. Check owner, bounds, alignment, cycle limits and mapped ranges.
2. Use each window's actual usable bytes divided by `unit`. The start map contains 16-bit indices. Zero denotes a free unit. Visit each distinct positive index once at `off_runs + (index - 1) * run_size`. Cross-check the node ID against the occupied state and layout. The first window need not be full size.
3. For each slot with a set live byte, read `address + slot * stride`. Class zero denotes a whole grant with one slot. Use the stored capacity, or the per-slot 16-bit length for a redzoned small run. Cached slots have a clear live byte even when charged to `used`. The tier counts and `used` cannot enumerate allocations. The window live-object counter is maintained only when `window_trim` is set. Dedicated entries have a separate live flag, base and capacity. Aligned clients may have a prefix inside the raw grant.
4. FIBD uses the ABC feature bit assignments. Bit 0 describes Fibonacci free lists, bit 1 redzones, bit 2 Doctor, bit 3 history, bit 4 pending frees, bit 5 quiescence signals and bit 6 frozen regions. Rank heads and links use 16-bit node IDs with zero as the terminator. Per-run dead and vacant bitmaps each contain two 64-bit words. Frozen state belongs to the region. There is no separate buddy, TLSF or in-payload frozen bitmap.
5. A build with FIBD retains full inbox records, even on amd64. Read the capacity and stride from the descriptor. The inbox head and cell sequence use native words. Read the producer tail with `remote_tail_bytes`. Compare positions modulo native word width and only accept a published sequence matching position plus one. Follow overflow descriptors separately. For each set bit in the two ready words, recover the pointer from the descriptor base and stride. The retire bitmap distinguishes tombstones. Claimed sizes are optional. A queued address can still have a live byte after its Doctor free event. Report it as pending.
6. Doctor metadata is available only with `ABCMALLOC_DOCTOR_HELP`. With `MICRON_ABC_INSPECT_HISTORY`, free and event backtraces and loss counters are also available. Scan the record table up to `doctor_cap`. States 0–4 are empty, live, freed, tombstoned and quarantined. For the event ring, the next position is total events modulo capacity. Distinguish dropped records from an empty heap.

An owner's active flag, borrower request, queue lock, cell sequences and ledger lock are observations. Reading zero once cannot guarantee a coherent snapshot or exclude a producer halfway through a post. Prefer a cooperating safepoint or a fully stopped target with consistent flags. Bound every read and retry or flag incomplete observations. The format does not authorize an inspector to mutate the process.

### Reader verification

Run `ninja inspect_live` on native Linux amd64 with procfs access to child processes. [The independent reader](scripts/inspect_live.py) decodes both stripped PIE builds using only ELF offsets and read-only process memory. [The fixture](tests/snapshot/inspect_live.cpp) parks two workers cooperatively, reports the expected addresses and checks that queued grants disappear after drain. It includes a primary and overflow shard, an already released slot, a frozen live slot, a page grant, a dedicated mapping and four pending grants split equally across ring and spill, including one retirement, and an external registration. A reader should see eight physically occupied grants, four pending, and four logical live records when Doctor is enabled.

The live run of `python3 scripts/inspect_live.py` read `/proc/307783/mem` without Doctor and `/proc/309027/mem` with Doctor history and redzones. Both processes stayed running at the cooperative barrier. Both readers and children exited 0. Both walks recovered the expected two arenas, eight occupied grants, four pending addresses and external range. The Doctor run finished with no tracked live records.

The installed ABC reader still requires the separate `abcdump` update. In the 24 December comparison the following read-only commands ran without stopping either target. Both target programs exited 0 after acknowledgement.

| Command | Result |
| --- | --- |
| `abcdump -L sheets -m 20 211512` and `abcdump -L allocs -m 20 211512` | Both exited 0 against the micron working copy and found the ABC section. |
| `abcdump -L sheets -m 20 211574` and `abcdump -L allocs -m 20 211574` | Both exited 1 against fibmalloc at descriptor discovery. This failure says nothing about whether the process allocated memory. |

## Validation scope

The 24 December runs passed the C caller, cross-translation-unit, weak symbol, shared-library and interposition checks for the ABC reference and both fibmalloc profiles. The new snapshot tests passed in help-only, aggressive and conservative rescue, hardened, cache-limited and bitmap batch builds. The poll regression passed with 2, 64 and 1,024 inbox entries. The extended descriptor offset test passed on amd64 and under QEMU on ARMv7 and AArch64. Only native amd64 used the independent procfs reader.

The six original Doctor fixtures and three micron matrix cases passed with the runner's expected exit conventions, including the deliberate signal in `doctor/wild`. Reproduce the targeted upstream cases with the following command.

```sh
scripts/guarded.sh python3 scripts/check.py fib doctor/ matrix/harden_rz_prov \
  matrix/x64/allocator_advanced matrix/x64/abcmalloc_c_aligned --matrix
```

The [original benchmark report](benches/results/threads.md#controlling-for-optional-features) includes the disabled-Doctor machine-code comparison. The [follow-up](benches/results/threads-remote.md#correctness) covers the 512-pointer inbox, the repeat machine-code and live inspection checks, native micron threads and 16-worker soaks. These targeted checks leave the full native, cross-platform, freestanding and endurance matrices for upstream qualification.
