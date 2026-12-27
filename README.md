<img align="left" width="300" src="https://github.com/user-attachments/assets/3f659422-32b8-4491-b5de-d8fdd2a930c8" alt="fib_logo"/>

### *fibmalloc*

#### a low-latency, Fibonacci-based memory allocator

<div align="left">

**fibmalloc** is a standalone, header-only C++23 implementation of `malloc` for game engines, servers and compute workers with predictable memory demand. It builds on the *micron* core library and preserves the `abc` C++ API, weak C symbols and worker boot hook of **abcmalloc**. Fibmalloc uses per-worker size-class runs for small objects and a Fibonacci buddy allocator for page-sized grants.

</div>

<br clear="left"/>

[![Linux](https://img.shields.io/badge/Linux-FCC624?logo=linux&logoColor=black)](#)
[![FreeBSD](https://img.shields.io/badge/FreeBSD-14.5%20%7C%2015.2-AB2B28?logo=freebsd&logoColor=white)](#freebsd-and-netbsd)
[![NetBSD](https://img.shields.io/badge/NetBSD-11.1-FF6600?logo=netbsd&logoColor=white)](#freebsd-and-netbsd)
![Version](https://img.shields.io/badge/version-1.1.1-blue)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![C++23](https://img.shields.io/badge/C++-23-blue.svg)](https://en.cppreference.com/w/cpp/23)

------

#### Features

- **Small allocations** use fixed-stride runs, per-class caches and a fast path for reuse in the most recently allocated class.
- **Bitmap lookup** tracks vacant slots within each run. On an exact-class miss, `FIBMALLOC_BITMAP_REUSE` allows a bounded search for the smallest larger class with space.
- **Page allocation** uses a compile-time Fibonacci tree with rank-based splitting and sibling coalescing. Large requests use dedicated mappings cached by size bin.
- **Worker arenas** accept cross-thread frees through a bounded MPSC inbox with an allocation-free bitmap overflow path.
- **Provisioning** supports per-worker byte budgets and per-class slot counts. Ordinary windows become available only after write-prefaulting.
- **Memory protection** includes guard pages, out-of-band metadata, temporal allocation (`launder`), retirement (`retire`) and read-only windows (`freeze_sheet`).
- **Hardening** options include provenance checks, redzone canaries and poisoning or zeroing on free.
- **Diagnostics** include tier usage (`abc::which()`) and optional atomic counters for requests, grants and releases (`MICRON_ABC_STATS`, [`abc::stats()`](src/stats.hpp)).
- **[Doctor](COMPATIBILITY.md#doctor-and-recovery)** records allocation events, reports leaks and diagnoses invalid frees. Rescue can quarantine damaged grants. In aggressive rescue mode, the owner can also rebuild free indexes with `abc::doctor::fsck()` or `abc::doctor::audit()`.
- **[Heap inspection](COMPATIBILITY.md#reading-a-fibmalloc-heap)** exposes a read-only ELF descriptor with optional metadata offsets and Doctor history.
- **Integration** preserves the `abc` C++ API, weak C allocation symbols and `__boot_abcmalloc` worker hook. Freestanding Linux targets include amd64, i386, ARMv7 and AArch64. [FreeBSD and NetBSD](#freebsd-and-netbsd) support hosted and freestanding builds on i386, amd64 and AArch64.

------

#### Comparison

<!-- bench:processor -->

**Intel Core i7-5960X** - **p50 and p99.9 in nanoseconds** - [CPU core cycles per warm pair](#benchmark-results)

<!-- /bench:processor -->

Warm latency measures one free and one replacement allocation per pair. The charts report the median (p50) and 99.9th percentile (p99.9). Bold green cells identify column minima before rounding. Mixed requests span 1–512 bytes.

The **64 KiB**, **65 MB** and **128 MB** workloads request 65,536, 65,000,000 and 128,000,000 bytes respectively. The 65 MB and 128 MB workloads maintain one live object per worker. All other warm workloads maintain 256. Timed pairs access only the first byte. The [allocation tests](tests/snapshot/workers.cpp) write and verify every byte at all three sizes.

##### Single thread, locking on

The main thread runs the test. Fibmalloc and abcmalloc use their thread-safe builds. The other allocators use their standard settings.

<!-- bench:locked -->

At **32 B**, fibmalloc averages **156.5 core cycles** per pair and abcmalloc averages 200.7. Reusing a **128 MB** mapping takes **31 ns** at p50 and **70 ns** at p99.9 with fibmalloc.

![Single thread, locking on - p50 and p99.9 latency in nanoseconds](benches/charts/single.svg)

<details>
<summary>CPU core cycles per pair</summary>

![Single thread, locking on - CPU core cycles per pair](benches/charts/single-cycles.svg)

[TSC reference cycles, core cycles and memory use](benches/results/single.bbench)

</details>

<!-- /bench:locked -->

##### Single thread, locking off

These two allocators support a single-threaded configuration in the [runner](scripts/bench.py). [Fibmalloc](#single-threaded-builds) compiles out its allocator locks. Abcmalloc skips the owner lookup on free but still locks its virtual address tables during growth.

<!-- bench:unlocked -->

For **mixed sizes**, fibmalloc measures **26 ns** at p50 and **72 ns** at p99.9.

![Single thread, locking off - p50 and p99.9 latency in nanoseconds](benches/charts/single-no-locks.svg)

<details>
<summary>CPU core cycles per pair</summary>

![Single thread, locking off - CPU core cycles per pair](benches/charts/single-no-locks-cycles.svg)

[TSC reference cycles, core cycles and memory use](benches/results/single.bbench)

</details>

<!-- /bench:unlocked -->

##### 2 threads

Each worker frees its own objects in the **local** tests. In the **cross-thread** tests, the two workers exchange batches and free each other's objects.

<!-- bench:two -->

For **4 KiB cross-thread pairs**, p99.9 is **493 ns** with fibmalloc, 22,443 ns with abcmalloc and 8,524 ns with snmalloc.

![2 threads - p50 and p99.9 latency in nanoseconds](benches/charts/workers-2.svg)

<details>
<summary>CPU core cycles per pair</summary>

![2 threads - CPU core cycles per pair](benches/charts/workers-2-cycles.svg)

[TSC reference cycles, core cycles and memory use](benches/results/workers-2.bbench)

</details>

<!-- /bench:two -->

##### 8 threads

Each worker passes its batch to the next worker in a ring during the cross-thread tests. The eight workers run on distinct logical CPUs under a **shared two-core CPU quota**. Scheduling delays can affect tail latency.

<!-- bench:eight -->

For **32 B cross-thread pairs**, p99.9 is **483 ns** with fibmalloc, 12,981 ns with abcmalloc and 497 ns with snmalloc.

![8 threads - p50 and p99.9 latency in nanoseconds](benches/charts/workers-8.svg)

<details>
<summary>CPU core cycles per pair</summary>

![8 threads - CPU core cycles per pair](benches/charts/workers-8-cycles.svg)

[TSC reference cycles, core cycles and memory use](benches/results/workers-8.bbench)

</details>

<!-- /bench:eight -->

##### 16 threads

The same local and ring tests run on 16 distinct logical CPUs. These workers share the same two-core quota as the smaller groups. The results include scheduling delays and contention between hardware threads on the same core.

<!-- bench:sixteen -->

For **32 B cross-thread pairs**, p99.9 is **1,007 ns** with fibmalloc, 15,855 ns with abcmalloc and 1,629 ns with snmalloc.

![16 threads - p50 and p99.9 latency in nanoseconds](benches/charts/workers-16.svg)

<details>
<summary>CPU core cycles per pair</summary>

![16 threads - CPU core cycles per pair](benches/charts/workers-16-cycles.svg)

[TSC reference cycles, core cycles and memory use](benches/results/workers-16.bbench)

</details>

<!-- /bench:sixteen -->

##### 8 threads, serial/bulk

Each worker allocates and touches **128 MiB** in 4 KiB blocks. All eight reach a barrier with **1 GiB live**. They then free their own blocks in four consecutive batches of **256 MiB** across the process. Each batch must finish before the next starts. The [timing procedure](#serialbulk-measurements) explains which costs are included.

<!-- bench:bulk -->

Fibmalloc filled **1 GiB in 286.1 ms**. The four releases took **187.9 ms** in total. Median RSS went from **1,131 MiB** after filling to **110 MiB** after the last release, before the workers exited.

![8 threads, serial/bulk - Fill and release times, latency and core cycles per free](benches/charts/serial-bulk.svg)

<details>
<summary>Resident memory after each 256 MiB release</summary>

![8 threads, serial/bulk - Resident memory after each 256 MiB release](benches/charts/serial-bulk-memory.svg)

[TSC reference cycles, core cycles and memory use](benches/results/serial-bulk.bbench)

</details>

<!-- /bench:bulk -->

These are medians over seven rounds. The default fibmalloc worker starts with a 64 KiB window. The [16 MiB build](benches/bench_provision.hpp) provisions 16 MiB per worker and prepares at least 32 slots in every small size class during startup.

[Latency ratios](#latency-ratios) - [CPU and elapsed time](#cpu-and-elapsed-time) - [Startup and memory](#worker-boot-and-first-writes) - [Freestanding results](#freestanding-results) - [Benchmark reproduction](#benchmark-reproduction)

------

##### Integration

`<fibmalloc.hpp>` exposes the inline C++ API, including `abc::alloc` and `abc::dealloc`. The shared and static `libfibmalloc` builds expose the C allocation functions from the same headers.

##### Installation

###### Source and dependencies

Linux builds require a C++23 compiler (GCC or Clang), GNU binutils, Python 3.12 or later and Git. The examples use GCC. Test targets require Ninja.

**HTTPS**

```sh
git clone --depth=1 --branch release https://github.com/rfgplk/fibmalloc.git
cd fibmalloc
```

**SSH**

```sh
git clone --depth=1 --branch release git@github.com:rfgplk/fibmalloc.git
cd fibmalloc
```

###### Standalone build

```sh
python3 scripts/standalone.py
prefix="$PWD/.build/standalone"
```

`ninja standalone` runs the same command. The installer uses [micron 1.11 at `365ab8b4`](https://github.com/rfgplk/micron.cpp/tree/365ab8b452939a9e04c5a804eca9885c61e275dd) from a sibling `../micron` repository when it contains that commit. Otherwise it fetches the commit over HTTPS. The headers check for **`MICRON_ABI == 9`** at compile time. No system installation of micron is needed.

| File under `$prefix` | Use |
| --- | --- |
| `include/fibmalloc.hpp` | Header-only C++23 interface |
| `lib/libfibmalloc.so` | Shared library for the C allocation functions |
| `lib/libfibmalloc.a` | Archive for linking the same functions into an executable |
| `LICENSE` and `LICENSE_1_0.txt` | Allocator and micron licenses |

The installation is relocatable as a unit. Relative includes within `include/micron` and the public header resolve to the same allocator implementation through the installed directory layout.

**Custom installation prefix**

```sh
prefix="$HOME/.local/opt/fibmalloc"
python3 scripts/standalone.py --prefix "$prefix"
```

**Offline build** with a local micron source tree, including uncommitted changes

```sh
python3 scripts/standalone.py --micron ../micron --prefix "$prefix"
```

> [!NOTE]
> `--headers-only` skips both libraries. The inline C++ interface remains available.

###### Header-only C++

`example.cpp`

```cpp
#include <fibmalloc.hpp>

int
main()
{
  auto *p = abc::alloc(128);
  if ( !p ) return 1;
  p[127] = 42;
  abc::dealloc(p);
  return 0;
}
```

`ABCMALLOC_DISABLE` preserves the host’s `malloc` and `free` alongside the explicit `abc::` API.

```sh
g++ -std=c++23 -O2 -pthread -DABCMALLOC_DISABLE -I"$prefix/include" example.cpp -o example
./example
```

Without `ABCMALLOC_DISABLE`, the header also supplies the weak C allocation symbols. Neither header-only mode requires `-lfibmalloc`. All translation units containing inline allocator code must share the same headers and configuration.

The standalone libraries use initial-exec TLS as required by [glibc for malloc replacements](https://sourceware.org/glibc/manual/latest/html_node/Replacing-malloc.html). Custom shared replacements require `-ftls-model=initial-exec` in every allocator translation unit and loading at process startup.

> [!WARNING]
> Allocation and release must use the same provider. In explicit mode, `abc::dealloc` releases `abc::alloc` grants and the host’s `free` releases host `malloc` grants. Process-wide C interposition requires a single provider because fibmalloc and abcmalloc export the same symbols.

**Temporal reuse and retirement**

Consecutive `launder` calls of the same size on one worker return the same live grant. The pointers alias, so a single `retire` ends both accesses and leaves a tombstone in the run.

```cpp
#include <fibmalloc.hpp>

int
main()
{
  auto *scratch = abc::launder(128);
  if ( !scratch ) return 1;
  scratch[0] = 42;

  auto *alias = abc::launder(128);
  const bool reused = alias == scratch && alias[0] == 42;
  abc::retire(scratch);
  return reused ? 0 : 2;
}
```

**Resizing a frozen mapping**

In the default 64-bit build, a 1 MiB request gets a dedicated mapping, so `freeze_sheet` affects only that grant. Even a shrink requires `realloc` to copy the retained bytes into writable storage. Failure leaves the original mapping live and read-only.

```cpp
#include <fibmalloc.hpp>

int
main()
{
  auto *snapshot = abc::alloc(1u << 20);
  if ( !snapshot ) return 1;
  snapshot[0] = 42;
  abc::freeze_sheet(snapshot);

  auto *edit = static_cast<decltype(snapshot)>(abc::realloc(snapshot, 4096));
  if ( !edit ) {
    abc::dealloc(snapshot);
    return 2;
  }
  edit[1] = edit[0] + 1;
  const bool preserved = edit[1] == 43;
  abc::dealloc(edit);
  return preserved ? 0 : 3;
}
```

###### C ABI and linkage

Existing C objects compiled against `<stdlib.h>` link directly to either library. Worker initialization occurs on first use or explicitly at startup via `__boot_abcmalloc()` on each worker. The [C linkage fixture](tests/smoke/abi/standalone.c) exercises the hook and zeroed, resized and aligned allocations.

```sh
gcc -std=c11 -O2 -fno-builtin -c tests/smoke/abi/standalone.c -o caller.o
gcc caller.o -L"$prefix/lib" -lfibmalloc -Wl,-rpath,"$prefix/lib" -o shared
./shared
```

The shared link places `-lfibmalloc` after the referencing objects and embeds the absolute library directory in the executable. Relocation requires an updated run path or `LD_LIBRARY_PATH`.

The archive link uses the C++ driver.

```sh
g++ caller.o "$prefix/lib/libfibmalloc.a" -pthread -o linked
./linked
```

**Dynamic interposition on Linux**

```sh
LD_PRELOAD="$prefix/lib/libfibmalloc.so" ./your_program
```

Preload compatibility depends on the application’s allocator entry points. Fibmalloc omits glibc’s `malloc_usable_size`. Heap sanitizers require control of allocator interposition.

###### Installation tests

Both examples return `0` on success. The standalone test rebuilds the default installation, exercises both C++ modes and links the same C object against each library.

```sh
ninja test_standalone
```

`CXX`, `CXXFLAGS` and `AR` select the compiler, target flags and archiver for library builds. Header-only cross builds use the target C++ compiler directly.

###### Micron integration

For projects including `<micron/cmalloc.hpp>`, `$prefix/include` takes precedence over other micron include paths. The checkout build below uses the same include directive in `example.cpp` in place of `<fibmalloc.hpp>`.

```sh
python3 scripts/prepare.py fib
g++ -std=c++23 -O2 -pthread -I.build/fib -DMICRON_ABCMALLOC_STD=1 example.cpp -o hosted
./hosted
```

The generated `.build/fib` tree references `src/` in this checkout and requires only micron. Header changes require recompilation of every allocator translation unit. Standalone installations also require regeneration.

The [ABC compatibility review](COMPATIBILITY.md) for micron 1.11 covers Doctor repair and quarantine, sheet operations, configuration differences and [Fibonacci window layout](COMPATIBILITY.md#reading-a-fibmalloc-heap). Doctor is disabled by default. Any definition of `ABCMALLOC_DOCTOR_HELP`, including `0`, enables it. Rescue and history flags alone leave Doctor off. `MICRON_ABC_INSPECT_DETAILS` independently publishes inspection offsets and selects full inbox records.

###### FreeBSD and NetBSD

Fibmalloc supports the following targets through Micron's native BSD ports. The table lists the combinations tested in full-system QEMU guests with Clang and LLD.

| System | Architectures tested | Micron branch |
| --- | --- | --- |
| FreeBSD 14.5 | i386 (SSE2), amd64 | [`bsd`](https://github.com/rfgplk/micron.cpp/tree/bsd) |
| FreeBSD 15.2 | amd64, AArch64 | [`bsd`](https://github.com/rfgplk/micron.cpp/tree/bsd) |
| NetBSD 11.1 | i386 (SSE2), amd64, AArch64 | [`netbsd`](https://github.com/rfgplk/micron.cpp/tree/netbsd) |

Use the matching Micron branch and set the compiler target to the guest release. Micron selects Fibmalloc by default. Hosted programs use the target C runtime and pthreads. For freestanding programs, Duck links Micron's CRT with `-k` (exceptions disabled) or `-ke` (Micron exception runtime). For multithreaded freestanding builds, define `MICRON_ABC_MT=1` consistently, including when compiling the CRT.

To install standalone headers from this checkout, set `MICRON_BSD` to the root of a provisioned Micron checkout on the matching branch. Set `prefix` to an empty installation directory for that system.

```sh
python3 scripts/standalone.py --headers-only --micron "$MICRON_BSD" --prefix "$prefix"
```

Include `<fibmalloc.hpp>` with `-I"$prefix/include"`. Hosted cross-builds also need the target sysroot. The guest tests cover allocation from C and C++, cross-thread frees and resizing, queue overflow, zeroing and poisoning on free, worker TLS and teardown. Doctor's guarded fault recovery is specific to amd64.

###### Single-threaded builds

Hosted builds enable thread safety by default. `MICRON_ABC_SINGLE_THREADED` restricts allocator calls to one thread for the process lifetime and must be consistent across all allocator translation units, including startup code. This removes the arena guards, shared mapping and registry locks, and cross-thread free handling. The optional Doctor diagnostics keep a separate ledger lock for signal handling. `FIBMALLOC_WORKERS=1` only changes the inline pool size.

```sh
g++ -std=c++23 -O2 -I.build/fib -DMICRON_ABCMALLOC_STD=1 \
  -DMICRON_ABC_SINGLE_THREADED example.cpp -o single
./single
```

A separate single-threaded C library build uses `CXXFLAGS=-DMICRON_ABC_SINGLE_THREADED python3 scripts/standalone.py --prefix .build/single`. Allocator calls from additional threads, including library and runtime threads, require the default thread-safe build. Defining both `MICRON_ABC_SINGLE_THREADED` and `MICRON_ABC_MT` is a compile error.

###### Freestanding Linux

The amd64 freestanding build uses startup files and headers from the same `.build/fib` integration tree.

```sh
g++ -std=c++23 -O2 -static -no-pie -ffreestanding -nostdlib -fno-stack-protector \
  -fno-exceptions -fno-rtti -DMICRON_ABCMALLOC_STD=1 -I.build/fib \
  tests/smoke/abi/freestanding.cpp .build/fib/start/start.s .build/fib/start/start.cpp \
  -lgcc -o freestanding
./freestanding
```

For i386, ARMv7 and AArch64, [the freestanding runner](scripts/freestanding.py) lists the target flags, startup assembly and QEMU commands. Toolchain paths are host-specific. Threaded builds require `MICRON_ABC_MT=1` across all translation units, including startup. The amd64 profile already enables it. The [native threading test](tests/smoke/abi/freestanding_threads.cpp) uses micron's `auto_thread`, TLS and barriers. It checks cross-thread frees, retirement, thread exit and arena reuse with both the default inbox and a two-entry inbox.

------

##### Design

Each worker owns an **arena** that manages memory in regions called **windows**.

###### Allocation and lifetime

The default 64-bit build selects the allocation path by request size.

| Request size | Allocation path |
| --- | --- |
| Below 4 KiB | Fixed-stride slot in a size-class run |
| 4 KiB through 256 KiB | Smallest Fibonacci block that covers the request |
| Above 256 KiB | Demand-paged [dedicated mapping](#dedicated-mappings) |

**Local reuse.** When a freed slot belongs to the most recently allocated size class, the worker can keep it ready for the next request. It checks the size before reuse. It also caches up to 48 slots in each of 25 size classes. When that cache is empty, the worker takes a free slot from a run of the requested size. If none is available, a bitmap identifies the smallest larger class with space. The extra capacity is limited to half the request plus 31 bytes. If no class fits, the worker starts a new run.

**Page allocation.** The worker rounds the number of 4 KiB units up to a Fibonacci number (1, 2, 3, 5, 8, …). A 16 KiB request takes a 20 KiB block. A 64 KiB request takes 21 pages, or 84 KiB. The worker can split a 32 KiB block into 20 KiB and 12 KiB, then merge the two parts when both are free.

**Growth.** Each window initializes run metadata only for its usable pages. As space runs low, the worker prepares the next window in batches. It asks Linux to [prefault pages for writing](https://man7.org/linux/man-pages/man2/madvise.2.html) or writes to each page itself. Allocations can use the window only once all usable pages are ready, so a sudden increase in demand can delay a request.

**Cross-thread frees.** When another thread frees an object, it sends the pointer to the owner's inbox. The pointer queue caches the last observed read position beside the write position. A sender checks the owner's read position again when the queue appears full. If the queue is full, the sender records the free in a bitmap without allocating memory. The owner can reuse the memory once it processes the free. At thread exit, the owner drains pending frees. Later frees may wait until another worker takes over the arena.

**Memory use.** Fibmalloc keeps [metadata](COMPATIBILITY.md#reading-a-fibmalloc-heap) outside the caller's memory. One byte per slot records whether it is in use. `abc::musage()` counts the capacity of published windows and dedicated mappings. Process RSS measures resident memory, including metadata, pages being prepared and any spare window the worker keeps for reuse.

###### Dedicated mappings

The default 64-bit build uses dedicated mappings above 256 KiB. Each arena can keep one freed mapping per power-of-two size bin, up to 128 MiB of capacity per entry. On a cache miss the owner checks for pending cross-thread frees. With only a few pointers queued, it handles one free so a second return to the same bin cannot evict the first mapping before reuse. This cache survives worker exit and is independent of `FIBMALLOC_RETAIN_BYTES_PER_WORKER`. A workload that repeatedly fills several same-bin buffers can therefore pay mapping costs and first-write faults on every cycle. Keeping reusable buffers in the application can avoid that churn.

On 64-bit builds, windows and dedicated mappings share a 256 GiB virtual address reservation. Slices round up to multiples of 2 MiB including the guard, so the reservation holds at most 131,072 single-slice allocations. On 32-bit builds the defaults are 1 GiB and 64 KiB. `MICRON_ABC_VA_RESERVE_SIZE` specifies the reservation in bytes and must be a positive multiple of the slice size. Larger reservations also grow the lookup tables. When the reservation cannot supply a range, the allocator can map it separately and update the outside index. Thread-safe builds protect that update with a process-wide lock.

The writable part of a guarded slice and the inaccessible tail typically cost two Linux virtual memory areas. `/proc/self/maps` lists the process mappings and `/proc/sys/vm/max_map_count` sets the per-process limit. The kernel can refuse a mapping or protection change with `ENOMEM` even with physical memory available. Increasing the reservation does not raise this kernel limit.

###### Provisioning a worker

`abc::warmup()` returns `true` when the calling worker’s configured windows and class demand are ready. Failure to claim an arena or prepare a window returns `false` and permits a retry on the same thread. Subsequent calls reuse the provisioned arena. `__boot_abcmalloc()` performs the same setup and discards the result.

On Linux kernels that support expedited private barriers, fibmalloc registers the barrier when a thread first requests exclusive access for `freeze_sheet` or `relinquish`. That first operation can take longer. On kernels without this support, both sides use hardware fences.

With `FIBMALLOC_BYTES_PER_WORKER` set, the owner maps and write-prefaults enough ordinary windows to cover the configured byte count. The byte count measures mapped capacity. Fibonacci rounding and partially occupied runs affect the live payload that fits in it. On 64-bit targets a full window spans 2 MiB, including its configured guard. The 32-bit window spans 64 KiB. Known class demand can be supplied as counts indexed by granted bytes divided by 32. For example, the following configuration provisions a 16 MiB working set and prepares slots for 1,536 simultaneous 32-byte objects and 512 simultaneous 64-byte objects per worker.

```cpp
#define FIBMALLOC_WORKERS 8
#define FIBMALLOC_BYTES_PER_WORKER (16u << 20)
#define FIBMALLOC_CLASS_DEMAND {0, 1536, 512}
#include <fibmalloc.hpp>
```

`FIBMALLOC_WORKERS` sizes the inline worker pool. Additional concurrent workers use overflow shards. An x86-64 worker with neither a byte budget nor class counts starts by write-prefaulting every usable page of a 64 KiB window. Later windows grow through 256 KiB and 1 MiB to 2 MiB. A byte budget or any positive class count selects 2 MiB windows immediately on x86-64. On AArch64 the first window accommodates micron’s 64 KiB system-page setting. Allocations beyond the working set can synchronously complete an extension. Dedicated huge allocations use demand-paged mappings. Touching the working set during initialization moves first-write faults into startup.

###### Tuning worker reuse

| Compile-time setting | Default | Effect |
| --- | --- | --- |
| `FIBMALLOC_RETAIN_BYTES_PER_WORKER` | 24 MiB on amd64, zero elsewhere | Additional full windows retained by an ordinary cache-enabled worker after use. At `0`, idle extra windows are released. |
| `FIBMALLOC_BITMAP_REUSE` | `1` | A small allocation miss triggers a bitmap search for a larger compatible run. A value of `0` disables the search. Explicit class demand, tier limits and builds without the fast cache skip it automatically. |
| `FIBMALLOC_RUN_BATCH` | `0` | At `1`, replaces each small-class slot cache with a bitmap covering up to 64 slots in one run. |
| `FIBMALLOC_SUBTREE_RECLAIM` | `0` | At `1`, lets a large rank request reclaim an empty Fibonacci subtree when a live or protected run prevents reclaiming the whole window. |
| `FIBMALLOC_RUN_HINT_COUNT` | `256` | Number of direct-mapped page-to-run hints per worker. Must be a positive power of two. The tested value `1024` costs 12 KiB extra per amd64 shard and reduces collisions on randomized frees. |
| `FIBMALLOC_INBOX_SIZE` | `512` or `64` | Remote frees per worker before overflow. Capacity must be a power of two ≥ 2. The default 64-bit threaded build stores 512 pointers. 32-bit builds and builds with sized scrubbing, Doctor or detailed inspection store 64 full records by default. |

The retention budget rounds down to full windows and applies only to extra published capacity above the ordinary high-water threshold. The amd64 default permits twelve extra 2 MiB windows. Each guarded window has 511 usable 4 KiB pages. Provisioning, the single spare, metadata and the application's live working set have separate costs. A sleeping worker keeps its cache. At normal worker exit the shard releases the spare and eligible extra backing. Queued or live grants, frozen windows, temporal or quarantined runs and explicitly provisioned classes retain their protections.

On AArch64, `-DFIBMALLOC_RETAIN_BYTES_PER_WORKER=25165824u` matches the amd64 budget. Retention can reduce repeated prefaulting and first-write latency during growth cycles at the cost of higher peak RSS across the worker pool.

The combination `-DFIBMALLOC_RUN_BATCH=1 -DFIBMALLOC_SUBTREE_RECLAIM=1 -DFIBMALLOC_RUN_HINT_COUNT=1024` enables run batches, subtree reclamation and a wider hint table with the architecture’s default retention budget. The tested 32 MiB configuration also defines `-DFIBMALLOC_RETAIN_BYTES_PER_WORKER=33554432u`. All translation units containing inline allocator code require identical definitions.

------

##### API

The `abc` C++ interface uses *micron*’s `byte` and `usize` types. A `micron::__chunk<byte>` holds an allocation pointer in `ptr` and its usable capacity in bytes in `len`. [C++ header](src/malloc.hpp) - [C exports](src/malloc-c.hpp)

```cpp
namespace abc {

// allocation and resizing
byte *alloc(usize size);
byte *salloc(usize size);  // zeroes the grant
void dealloc(byte *ptr);
void dealloc(byte *ptr, usize len);
void *realloc(void *ptr, usize size);

micron::__chunk<byte> balloc(usize size);
micron::__chunk<byte> fetch(usize size);
template <typename T>
  requires(micron::is_trivial_v<T>)
T *fetch();
micron::__chunk<byte> resize_chunk(micron::__chunk<byte> old, usize size, usize preserve_bytes);

// aligned allocation and resizing
void *aligned_alloc(usize alignment, usize size);
void aligned_free(void *ptr);
micron::__chunk<byte> aligned_balloc(usize alignment, usize size);
void aligned_dealloc(micron::__chunk<byte> memory, usize alignment);
micron::__chunk<byte> aligned_resize(micron::__chunk<byte> old, usize size, usize preserve_bytes, usize alignment);

// temporal allocation and window protection
byte *launder(usize size);
micron::__chunk<byte> launder_chunk(usize size);
void retire(byte *ptr);
void freeze(byte *ptr);
void freeze_sheet(byte *ptr);
void relinquish(byte *ptr);

// inspection and external memory registration
template <typename T> usize query_size(T *ptr);
bool is_present(byte *ptr);
bool within(byte *ptr);
usize musage();
template <u64 Sz> usize musage();
void which();
byte *mark_at(byte *ptr, usize size);
byte *unmark_at(byte *ptr, usize size);

// worker startup
[[nodiscard]] bool warmup() noexcept;
extern "C" void __boot_abcmalloc() noexcept;

} // namespace abc
```

Aligned allocations require power-of-two alignment. `abc::aligned_alloc` also requires a size divisible by the alignment and pairs with `abc::aligned_free`. Chunks from `abc::aligned_balloc` pair with `abc::aligned_dealloc`, which requires the original alignment.

`freeze` and `freeze_sheet` protect the entire backing window, including neighboring allocations. `relinquish` invalidates every grant in the window. If `realloc` fails for a nonzero size, the original allocation remains live.

The weak C exports are `malloc`, `calloc`, `realloc`, `free`, `aligned_alloc`, `posix_memalign`, `memalign`, `valloc` and `pvalloc`. C callers release the returned pointers with `free`, including those from the aligned variants.

Hosted C allocation failures set `errno` to `ENOMEM`. Invalid alignments for `aligned_alloc` and `memalign` set `EINVAL`. `posix_memalign` returns the error number directly. Successful zero-size calls to `malloc`, `calloc` and `realloc(NULL, 0)` return distinct pointers that can be freed. For a live pointer, `realloc(p, 0)` frees it and returns null. The C++ calls `abc::alloc(0)` and `abc::calloc` with a zero argument return null.

##### Benchmarks

[Latency ratios against each allocator](#latency-ratios) - [CPU and elapsed time](#cpu-and-elapsed-time) - [Worker boot and first writes](#worker-boot-and-first-writes)

Both runners support an [installed build](INSTALL) or a source checkout. The two Python runners use the same workloads, CPU selection and output formats. Regular local runs use fibmalloc and the pinned micron headers. The optional legacy programs also use bbench headers from the pinned abcmalloc export. The comparison runner adds pinned abcmalloc and external allocators. Both work without Duck.

```sh
python3 scripts/run_benches.py --list
python3 scripts/run_vs.py --list

scripts/guarded.sh python3 scripts/run_benches.py --quick
scripts/guarded.sh python3 scripts/run_benches.py tree tiny32 page4k
scripts/guarded.sh --small python3 scripts/run_vs.py single --allocator abc --save single-comparison
scripts/guarded.sh --small python3 scripts/run_vs.py threads --workers 2 --allocator abc --save worker-comparison
scripts/guarded.sh --small python3 scripts/run_vs.py threads --workers 8 --allocator abc --save eight-comparison
scripts/guarded.sh python3 scripts/run_vs.py threads --workers 16 --samples 65536 --include-hpc --save sixteen-comparison
scripts/guarded.sh python3 scripts/run_vs.py serial-bulk --include-hpc --save bulk-comparison
scripts/guarded.sh --small python3 scripts/run_vs.py threads --freestanding --allocator abc --save native-comparison
scripts/guarded.sh python3 scripts/run_vs.py tiny32 page4k --allocator abc --allocator rpmalloc
scripts/guarded.sh python3 scripts/run_vs.py --quick allocations --case 32 --case 4096 --save small-pages
scripts/guarded.sh python3 scripts/run_vs.py --no-build allocations --quick --json --output logs/short.jsonl
```

With no group names, the runners cover the regular groups below. `--quick` limits the run to 2,000 warm samples, one repeat, one allocation block and a 1 MiB burst budget. Timing comparisons assume full runs on an idle host. The guard serializes runs, limits CPU and memory and can return 75 under host pressure.

| Group | Measurements |
| --- | --- |
| `tree` | Local Fibonacci tree initialization, split/coalesce and fill/drain |
| `workloads` or individual trace names | Warm p50, p99 and p99.9 in reference ticks, elapsed ns/sample, peak and retained RSS, separate startup and warmup. Options include `--pairs`, `--samples`, `--first-seed` and `--hpc` (16 MiB per worker). |
| `single` (opt-in) | Runs on the main thread with locking enabled and disabled. `--thread-trace` accepts `solo-32`, `solo-mixed`, `solo-4k`, `solo-64k`, `solo-65m` or `solo-128m`. |
| `threads` (opt-in) | `--workers 2`, `--workers 8` and `--workers 16` select local frees and cross-thread swaps. The default covers the original one- and two-worker traces. Each worker needs a distinct logical CPU. `--cpu` and `--other-cpu` select the first two. The runner prefers separate cores for the rest. |
| `serial-bulk` (opt-in) | Eight hosted workers allocate 1 GiB, then release 256 MiB at a time. Equivalent to `threads --workers 8 --thread-trace serial-bulk`. The live set stays fixed with `--quick`, which runs one round. |
| `allocations` | Per-size allocation, free and round-trip latency, first writes, fragmented refill and fresh fill. Options include repeatable `--case`, `--blocks`, `--budget-mib` and `--resume`. |
| `growth` | First writes to 1,024 live 32 KiB grants, split into the first 8 MiB and next 24 MiB. `--repeats` controls the repetition count. |
| `legacy` (opt-in) | Four original allocator programs locally. Comparison mode also runs both original pathways programs with their fixed system libraries. |

`--list` enumerates traces by worker count. Repeated `--thread-trace` arguments restrict the selection. The sample count must divide evenly among workers. `--large-samples` caps the 65 MB and 128 MB workloads at a separate sample count (4,096 pairs per size in the published comparison). `--include-hpc` includes both default and 16 MiB worker configurations.

The `bench_single`, `bench_threads` and `bench_eight` Ninja targets and their variants use `scripts/guarded.sh --small`. This profile limits the job to 768 MiB. It starts or resumes with 2 GiB available on the host, pauses below 1,792 MiB and stops below 1,536 MiB. A pause invalidates the timing sample.

`ninja bench_sixteen` and `ninja bench_serial_bulk` measure fibmalloc alone. Their `_vs` variants compare all available providers. These targets use the standard guard because the 16-worker exchanges and the 1 GiB fill can exceed the small profile's memory limit.

On amd64, `threads --freestanding` links the driver with micron startup and uses `micron::auto_thread`, TLS and `micron::barrier`. The runner checks the ELF file for a dynamic loader and shared dependencies. The same loop, counters, sample sizes and output tables work in both modes. Hosted and freestanding results differ in barrier and thread costs. Freestanding comparisons accept `--allocator abc` or a static build of the same driver via `--exe`. Preloaded libraries require the hosted driver.

###### Profiling small allocations

The [bitmap probe](benches/fib_bitmap.cpp) compares small allocations with the larger-class search enabled and disabled. It returns slots directly to their runs between batches so the next allocation has to consult the run bitmap. The 32-byte case spans both bitmap words. The mixed cases cover 16 classes. The fallback case starts with a 160-byte run and requests 128 bytes.

<!-- bench:bitmap -->

The [hardware counters](benches/hardware_counters.hpp) measured **user-mode CPU core cycles per allocation** on logical CPU 15. These [medians](benches/results/bitmap.bbench) cover 7 runs per setting of `FIBMALLOC_BITMAP_REUSE`. Each run averages cycles over allocation batches and excludes frees.

| Workload | Search on (default) | Search off |
| --- | ---: | ---: |
| 32 B | 31.76 | 30.72 |
| Mixed, 112 allocations | 32.47 | 31.76 |
| 128 B with a 160 B run available | 51.59 | 40.09 |
| Mixed, 512 allocations | 43.86 | 44.36 |

<!-- /bench:bitmap -->

`ninja bench_bitmap` requires Linux user-space hardware counter access. `ABCMALLOC_BENCH_CPU` sets CPU affinity. The default compiler writes stack reports and disassembly to `bin/bitmap/`. With `--chef`, the probe writes disassembly only.

###### Comparison providers

The default source root is `/code/Git`. `FIBMALLOC_DEPS` overrides the root while preserving checkout names. The runner exports each selected Git HEAD to `bin/external/` and builds there. It leaves local edits in those repositories alone. `scripts/guarded.sh python3 scripts/build_vs.py` prebuilds the libraries and accepts optional allocator names.

| `--allocator` | Source or dependency |
| --- | --- |
| `abc` | Pinned abcmalloc from `../abcmalloc` or GitHub |
| `jemalloc` | Local jemalloc, Autoconf and Make |
| `mimalloc`, `snmalloc` | Local checkouts, CMake and Ninja |
| `rpmalloc` | Local rpmalloc and a C compiler |
| `tcmalloc` | Local Google TCMalloc, CMake 3.24+, Ninja and pinned Abseil. Offline builds resolve the unpacked Abseil tree via `ABSEIL_SOURCE_DIR`. |
| `libumem` | Local libumem malloc interposer, Autoconf and Make. Missing Automake and Libtool are downloaded from GNU, checksum-verified and built under `bin/external/tools`. |
| `glibc`, `gperftools`, `tbbmalloc` | System libc, gperftools TCMalloc and the oneTBB malloc proxy |

Repeated `--allocator` arguments restrict provider selection. Each `--exe NAME PATH` adds a custom `fib_workloads` binary to warm comparisons. The default run announces missing optional providers on stderr. Requesting an unavailable provider explicitly fails. Every peer runs in a fresh process. For external libraries the runner checks the dynamic loader's bindings for the calls in that driver and records the library path and SHA-256. A missing or misbound symbol fails the comparison. The regular micron builds use the allocator API directly, with separate C entry-point traces `c-small` and `posix4k`.

Each matched block rotates provider order. Warm runs that include abcmalloc save paired observations and bootstrap bounds under `logs/vs/`. The `single` group writes separate reports for locking on and off, such as `single-default.json` and `single-default-no-locks.json`. Growth runs save `growth.csv` and `growth.json` under `logs/local/` or `logs/vs/`. The raw allocation capture lives in `logs/local/allocation-profile.json` or `logs/vs/allocation-profile.json`. `--capture PATH` overrides the capture path for separate experiments. The allocation-profile chart generator requires NumPy and Matplotlib. The comparison charts use only the Python standard library.

```sh
python3 scripts/allocation_analysis.py logs/vs/allocation-profile.json --charts logs/vs/charts
```

###### Optional Chef and Duck builds

Both Python runners and the full comparison refresh support `--chef`, which queues driver builds through `chefd` and waits for each result. `chef stats` reports queue status. The original legacy suite and provisioned freestanding builds require separate compiler flags.

**Duck is optional and is not supplied by default.** Its source lives in [`micron.cpp/tools/src`](https://github.com/rfgplk/micron.cpp/tree/365ab8b452939a9e04c5a804eca9885c61e275dd/tools/src). Both runners accept `--duck` to build selected drivers from the matching manifest. This requires a micron.cpp build of `duck` on `PATH`. The `single` group and `--freestanding` use the runner’s compiler commands directly. External allocator libraries still use their own build tools.

```sh
scripts/guarded.sh python3 scripts/run_benches.py --duck --quick tiny32
scripts/guarded.sh python3 scripts/run_vs.py --duck --quick page4k --allocator abc
```

Direct manifest builds from the repository root require the fibmalloc include tree for local drivers and both include trees for comparisons.

```sh
python3 scripts/prepare.py fib
scripts/guarded.sh duck batch duckfiles/benches.duck
python3 scripts/prepare.py abc
scripts/guarded.sh duck batch duckfiles/benches_vs.duck
```

`duck splat duckfiles/benches.duck` prints the compiler commands. [duckfiles/test.duck](duckfiles/test.duck) and the tier manifests under `tests/` provide compile-only coverage. The Ninja targets handle execution and grading, including intentional faults and leak observation.

##### Benchmark results

The [driver](benches/fib_threads.cpp) fills 256 slots per worker and runs 8,192 warmup pairs per worker for sizes through 64 KiB. It measures 1,000,000 pairs on the main thread or splits 65,536 pairs evenly among 2, 8 or 16 workers. Each pair checks the old object's first byte, frees the object, allocates a replacement and writes its first byte.

For **65 MB** and **128 MB**, each worker fills one slot and runs 32 warmup pairs. The process measures 4,096 pairs per size. Cross-thread workers exchange one pointer at each barrier. Fibmalloc can reuse one [dedicated mapping](#dedicated-mappings) per size bin. A warm pair can therefore avoid both a system call and a page fault. With 4,096 samples, the fifth slowest pair determines p99.9.

The [timer](benches/bench_common.hpp) uses fenced `RDTSC` reads around each pair. The **TSC reference cycles** in the [raw results](benches/results/README.md) measure elapsed time at a fixed reference rate.

The [hardware counters](benches/hardware_counters.hpp) count **user-mode CPU core cycles** on each worker during the measured loop. The driver scales each count by the time the event was enabled divided by the time it ran, sums the workers' counts and divides by the number of pairs. These averages include timestamps, histogram updates, barrier work and the final drain for the micron allocators. External allocators manage their own pending frees. The charts show the median of seven process averages. The [bitmap probe](#profiling-small-allocations) measures allocation separately.

The driver merges each process's latency histograms before computing p50 and p99.9. The charts show the median of each percentile over seven processes. The runner converts ticks to nanoseconds using the median of five measurements against `CLOCK_MONOTONIC_RAW` and rounds to the nearest nanosecond for display. For latencies above 65,535 ticks (about 22 µs here), the histogram reports the upper edge of each bin. The per-pair timers exclude batch barriers and the final drain of cross-thread frees.

###### Serial/bulk measurements

Each worker fills 32,768 blocks without warmup, writing the first and last byte of each block. The fill time includes first writes and excludes worker boot. Each release covers 8,192 blocks per worker. The driver checks the last byte, then times the first-byte check and free. It collects **262,144 free latencies** per process. CPU time and core cycles cover the release loops, including the checks and histogram updates.

Each phase runs from the earliest worker start to the latest finish. **All four** is the median of the four release times summed within each process. The individual column medians can add up to a different total.

Workers pause between phases for an RSS reading outside the timers. The 0 MiB column includes memory retained by live workers. The driver reads RSS again after the workers exit. Peak RSS is the largest of these observations and Linux’s final `VmHWM` reading, which can fall slightly below an earlier snapshot. The [individual rounds](benches/results/serial-bulk.json) preserve that reading as `hwm_kib`. [Phase times and RSS](benches/results/serial-bulk.bbench)

###### Latency ratios

Warm pair cells show **p50** above p99.9 for default fibmalloc divided by the peer in that row. Serial/bulk compares individual frees. **0.80×** means fibmalloc took 20% less time, **1.00×** means equal time and **1.20×** means 20% more. Each ratio is the median of seven ratios computed within rounds that used the same seed. Dividing the rounded times in the [comparison](#comparison) can give a different result.

<!-- bench:ratios -->

<details open>
<summary>Single thread, locking on</summary>

| Peer | 32 B<br><sub>p50 / p99.9</sub> | Mixed<br><sub>p50 / p99.9</sub> | 4 KiB<br><sub>p50 / p99.9</sub> | 64 KiB<br><sub>p50 / p99.9</sub> | 65 MB<br><sub>p50 / p99.9</sub> | 128 MB<br><sub>p50 / p99.9</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **1.00×**<br>0.96× | **0.73×**<br>0.75× | **0.88×**<br>0.86× | **1.00×**<br>0.98× | **1.00×**<br>1.17× | **1.00×**<br>1.44× |
| abcmalloc | **0.77×**<br>0.93× | **0.73×**<br>0.55× | **0.73×**<br>0.66× | **0.80×**<br>0.72× | **0.010×**<br>0.00086× | **0.011×**<br>0.00071× |
| gperftools TCMalloc | **1.11×**<br>1.46× | **1.23×**<br>1.33× | **1.13×**<br>1.15× | **1.12×**<br>1.20× | **0.30×**<br>0.017× | **0.33×**<br>0.014× |
| Google TCMalloc | **0.91×**<br>1.29× | **0.96×**<br>0.47× | **1.07×**<br>0.10× | **1.19×**<br>0.16× | **0.029×**<br>0.014× | **0.030×**<br>0.020× |
| snmalloc | **1.25×**<br>1.02× | **1.29×**<br>1.21× | **0.98×**<br>1.04× | **1.15×**<br>1.08× | **0.0038×**<br>0.0030× | **0.0021×**<br>0.0024× |
| rpmalloc | **1.11×**<br>1.53× | **1.17×**<br>1.27× | **1.13×**<br>0.52× | **1.41×**<br>1.35× | **0.34×**<br>0.35× | **0.35×**<br>0.55× |
| jemalloc | **1.00×**<br>0.61× | **1.17×**<br>0.24× | **1.16×**<br>0.62× | **0.18×**<br>0.17× | **0.0072×**<br>0.0036× | **0.0072×**<br>0.0039× |
| mimalloc | **0.80×**<br>0.76× | **1.23×**<br>0.99× | **0.76×**<br>0.75× | **0.93×**<br>0.72× | **0.0080×**<br>0.0050× | **0.0052×**<br>0.0048× |
| glibc | **1.14×**<br>1.09× | **1.29×**<br>0.75× | **1.21×**<br>1.22× | **1.19×**<br>1.21× | **0.0051×**<br>0.00031× | **0.0048×**<br>0.00023× |
| oneTBB | **0.56×**<br>0.66× | **0.64×**<br>0.58× | **0.60×**<br>0.48× | **0.57×**<br>0.64× | **0.21×**<br>0.035× | **0.0031×**<br>0.00031× |
| libumem | **0.53×**<br>0.65× | **0.64×**<br>0.63× | **0.80×**<br>0.78× | **0.25×**<br>0.31× | **0.0041×**<br>0.00083× | **0.0038×**<br>0.0010× |

</details>

<details>
<summary>Single thread, locking off</summary>

| Peer | 32 B<br><sub>p50 / p99.9</sub> | Mixed<br><sub>p50 / p99.9</sub> | 4 KiB<br><sub>p50 / p99.9</sub> | 64 KiB<br><sub>p50 / p99.9</sub> | 65 MB<br><sub>p50 / p99.9</sub> | 128 MB<br><sub>p50 / p99.9</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **1.00×**<br>0.98× | **0.74×**<br>0.70× | **0.89×**<br>0.90× | **0.98×**<br>0.88× | **1.00×**<br>0.93× | **1.00×**<br>0.98× |
| abcmalloc | **0.82×**<br>1.00× | **0.74×**<br>0.63× | **0.73×**<br>0.90× | **0.80×**<br>0.69× | **0.0098×**<br>0.00044× | **0.0097×**<br>0.00033× |

</details>

<details>
<summary>2 threads</summary>

**Local frees**

| Peer | 32 B<br><sub>p50 / p99.9</sub> | Mixed<br><sub>p50 / p99.9</sub> | 4 KiB<br><sub>p50 / p99.9</sub> | 64 KiB<br><sub>p50 / p99.9</sub> | 65 MB<br><sub>p50 / p99.9</sub> | 128 MB<br><sub>p50 / p99.9</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **1.00×**<br>0.74× | **0.77×**<br>0.82× | **0.90×**<br>0.84× | **0.98×**<br>1.07× | **1.00×**<br>0.81× | **1.00×**<br>1.11× |
| abcmalloc | **0.82×**<br>0.73× | **0.77×**<br>0.82× | **0.75×**<br>0.84× | **0.80×**<br>0.60× | **0.011×**<br>0.00060× | **0.011×**<br>0.00058× |
| gperftools TCMalloc | **1.14×**<br>0.93× | **1.23×**<br>0.26× | **1.12×**<br>1.27× | **1.28×**<br>1.38× | **0.037×**<br>0.0049× | **0.078×**<br>0.0049× |
| Google TCMalloc | **0.96×**<br>0.75× | **1.08×**<br>0.41× | **1.09×**<br>0.074× | **1.19×**<br>0.10× | **0.018×**<br>0.0058× | **0.017×**<br>0.0032× |
| snmalloc | **1.21×**<br>1.02× | **1.33×**<br>1.32× | **1.03×**<br>1.36× | **1.19×**<br>1.09× | **0.0032×**<br>0.0033× | **0.0019×**<br>0.0014× |
| rpmalloc | **1.14×**<br>1.48× | **1.23×**<br>1.47× | **1.09×**<br>0.49× | **1.42×**<br>1.02× | **0.035×**<br>0.014× | **0.034×**<br>0.012× |
| jemalloc | **1.04×**<br>0.52× | **1.17×**<br>0.29× | **1.16×**<br>0.61× | **0.17×**<br>0.12× | **0.0040×**<br>0.00055× | **0.0039×**<br>0.00056× |
| mimalloc | **0.80×**<br>0.69× | **1.29×**<br>1.36× | **0.75×**<br>0.93× | **0.88×**<br>1.16× | **0.0079×**<br>0.0018× | **0.0045×**<br>0.0016× |
| glibc | **1.14×**<br>1.08× | **1.33×**<br>0.82× | **0.78×**<br>0.75× | **0.76×**<br>0.97× | **0.0028×**<br>0.00055× | **0.0014×**<br>0.00045× |
| oneTBB | **0.73×**<br>0.73× | **0.66×**<br>0.73× | **0.69×**<br>0.66× | **0.55×**<br>0.091× | **0.16×**<br>0.022× | **0.00095×**<br>0.00039× |
| libumem | **0.66×**<br>0.44× | **0.65×**<br>0.26× | **0.88×**<br>0.83× | **0.24×**<br>0.25× | **0.0012×**<br>0.00044× | **0.0012×**<br>0.00034× |

**Cross-thread frees**

| Peer | 32 B<br><sub>p50 / p99.9</sub> | Mixed<br><sub>p50 / p99.9</sub> | 4 KiB<br><sub>p50 / p99.9</sub> | 64 KiB<br><sub>p50 / p99.9</sub> | 65 MB<br><sub>p50 / p99.9</sub> | 128 MB<br><sub>p50 / p99.9</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **1.02×**<br>0.93× | **1.00×**<br>0.84× | **0.85×**<br>1.15× | **1.03×**<br>0.91× | **0.99×**<br>0.97× | **1.00×**<br>0.96× |
| abcmalloc | **1.49×**<br>0.021× | **1.00×**<br>0.018× | **0.90×**<br>0.022× | **0.21×**<br>0.0048× | **0.039×**<br>0.13× | **0.038×**<br>0.17× |
| gperftools TCMalloc | **2.52×**<br>3.52× | **1.31×**<br>0.60× | **1.55×**<br>5.87× | **1.90×**<br>4.51× | **0.42×**<br>1.31× | **0.42×**<br>1.06× |
| Google TCMalloc | **2.07×**<br>2.94× | **1.24×**<br>1.17× | **1.73×**<br>0.37× | **1.67×**<br>0.30× | **0.078×**<br>0.92× | **0.076×**<br>1.09× |
| snmalloc | **2.29×**<br>1.10× | **1.24×**<br>0.10× | **0.72×**<br>0.055× | **0.28×**<br>0.15× | **0.013×**<br>0.42× | **0.0074×**<br>0.26× |
| rpmalloc | **2.35×**<br>2.16× | **0.77×**<br>1.34× | **1.29×**<br>0.14× | **1.13×**<br>0.066× | **0.59×**<br>7.62× | **0.62×**<br>10.93× |
| jemalloc | **2.39×**<br>3.00× | **1.31×**<br>0.27× | **1.56×**<br>4.36× | **0.087×**<br>0.067× | **0.017×**<br>0.11× | **0.017×**<br>0.33× |
| mimalloc | **0.45×**<br>0.14× | **0.74×**<br>0.20× | **0.99×**<br>0.069× | **1.16×**<br>0.042× | **0.0068×**<br>0.011× | **0.0036×**<br>0.012× |
| glibc | **2.62×**<br>2.83× | **1.26×**<br>0.26× | **0.15×**<br>0.0055× | **0.21×**<br>0.010× | **0.011×**<br>0.074× | **0.0082×**<br>0.12× |
| oneTBB | **0.65×**<br>0.16× | **0.68×**<br>0.21× | **0.21×**<br>0.64× | **0.54×**<br>0.28× | **0.38×**<br>2.05× | **0.0046×**<br>0.075× |
| libumem | **1.53×**<br>2.82× | **0.93×**<br>0.077× | **1.30×**<br>4.36× | **0.40×**<br>0.90× | **0.0054×**<br>0.073× | **0.0057×**<br>0.11× |

</details>

<details>
<summary>8 threads</summary>

**Local frees**

| Peer | 32 B<br><sub>p50 / p99.9</sub> | Mixed<br><sub>p50 / p99.9</sub> | 4 KiB<br><sub>p50 / p99.9</sub> | 64 KiB<br><sub>p50 / p99.9</sub> | 65 MB<br><sub>p50 / p99.9</sub> | 128 MB<br><sub>p50 / p99.9</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **1.00×**<br>1.01× | **0.90×**<br>0.88× | **0.80×**<br>0.82× | **1.07×**<br>1.35× | **0.98×**<br>0.93× | **1.00×**<br>1.02× |
| abcmalloc | **0.78×**<br>0.97× | **0.71×**<br>0.96× | **0.65×**<br>0.90× | **0.87×**<br>1.39× | **0.011×**<br>0.000084× | **0.011×**<br>0.000087× |
| gperftools TCMalloc | **1.12×**<br>1.03× | **1.25×**<br>0.29× | **1.24×**<br>1.12× | **1.64×**<br>1.62× | **0.022×**<br>0.0039× | **0.029×**<br>0.0022× |
| Google TCMalloc | **0.91×**<br>1.00× | **1.06×**<br>0.55× | **1.13×**<br>0.19× | **1.31×**<br>0.035× | **0.0063×**<br>0.00088× | **0.0060×**<br>0.0012× |
| snmalloc | **1.26×**<br>1.07× | **1.21×**<br>1.02× | **1.00×**<br>1.03× | **1.47×**<br>1.68× | **0.0022×**<br>0.00031× | **0.0014×**<br>0.00030× |
| rpmalloc | **1.16×**<br>1.48× | **1.33×**<br>1.04× | **1.19×**<br>1.17× | **1.86×**<br>1.79× | **0.0055×**<br>0.00094× | **0.0061×**<br>0.00069× |
| jemalloc | **1.07×**<br>0.91× | **1.29×**<br>0.38× | **1.24×**<br>1.12× | **0.15×**<br>0.31× | **0.0022×**<br>0.000084× | **0.0019×**<br>0.00018× |
| mimalloc | **0.78×**<br>0.95× | **1.29×**<br>1.04× | **0.65×**<br>0.93× | **0.96×**<br>1.38× | **0.0084×**<br>0.0058× | **0.0049×**<br>0.0028× |
| glibc | **1.14×**<br>1.02× | **1.30×**<br>1.04× | **0.69×**<br>1.18× | **0.88×**<br>1.41× | **0.0015×**<br>0.000050× | **0.0028×**<br>0.000064× |
| oneTBB | **0.58×**<br>0.90× | **0.61×**<br>0.80× | **0.54×**<br>0.86× | **0.63×**<br>0.21× | **0.022×**<br>0.010× | **0.00064×**<br>0.000053× |
| libumem | **0.57×**<br>0.83× | **0.58×**<br>0.35× | **0.73×**<br>1.11× | **0.21×**<br>0.59× | **0.0021×**<br>0.000056× | **0.0019×**<br>0.000047× |

**Cross-thread frees**

| Peer | 32 B<br><sub>p50 / p99.9</sub> | Mixed<br><sub>p50 / p99.9</sub> | 4 KiB<br><sub>p50 / p99.9</sub> | 64 KiB<br><sub>p50 / p99.9</sub> | 65 MB<br><sub>p50 / p99.9</sub> | 128 MB<br><sub>p50 / p99.9</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **0.83×**<br>0.98× | **0.92×**<br>0.76× | **0.88×**<br>3.63× | **1.03×**<br>1.13× | **1.01×**<br>1.09× | **0.94×**<br>1.03× |
| abcmalloc | **0.84×**<br>0.046× | **0.83×**<br>0.030× | **0.84×**<br>0.12× | **0.089×**<br>0.072× | **0.058×**<br>0.13× | **0.053×**<br>0.24× |
| gperftools TCMalloc | **1.86×**<br>1.86× | **1.28×**<br>0.23× | **1.56×**<br>11.45× | **2.56×**<br>176.79× | **0.20×**<br>1.10× | **0.20×**<br>0.49× |
| Google TCMalloc | **1.47×**<br>1.22× | **1.22×**<br>0.75× | **1.46×**<br>1.26× | **2.45×**<br>3.75× | **0.035×**<br>0.61× | **0.026×**<br>0.098× |
| snmalloc | **1.81×**<br>0.82× | **1.19×**<br>0.15× | **0.67×**<br>0.30× | **0.39×**<br>4.54× | **0.019×**<br>0.50× | **0.010×**<br>0.23× |
| rpmalloc | **1.81×**<br>1.59× | **0.80×**<br>1.22× | **1.33×**<br>0.57× | **1.81×**<br>3.66× | **0.73×**<br>3.15× | **0.64×**<br>3.25× |
| jemalloc | **1.74×**<br>1.52× | **1.22×**<br>0.17× | **1.61×**<br>3.97× | **0.11×**<br>3.62× | **0.016×**<br>0.19× | **0.014×**<br>0.34× |
| mimalloc | **0.68×**<br>0.23× | **0.71×**<br>0.25× | **0.99×**<br>0.56× | **1.25×**<br>1.84× | **0.012×**<br>0.00099× | **0.0062×**<br>0.0011× |
| glibc | **1.88×**<br>1.90× | **1.17×**<br>0.22× | **0.18×**<br>0.047× | **0.35×**<br>0.61× | **0.0043×**<br>0.041× | **0.0031×**<br>0.027× |
| oneTBB | **0.62×**<br>0.27× | **0.58×**<br>0.29× | **0.28×**<br>1.53× | **0.94×**<br>13.94× | **0.55×**<br>3.59× | **0.0023×**<br>0.017× |
| libumem | **0.85×**<br>1.20× | **0.86×**<br>0.045× | **1.09×**<br>9.30× | **0.48×**<br>33.34× | **0.0031×**<br>0.017× | **0.0024×**<br>0.023× |

</details>

<details>
<summary>16 threads</summary>

**Local frees**

| Peer | 32 B<br><sub>p50 / p99.9</sub> | Mixed<br><sub>p50 / p99.9</sub> | 4 KiB<br><sub>p50 / p99.9</sub> | 64 KiB<br><sub>p50 / p99.9</sub> | 65 MB<br><sub>p50 / p99.9</sub> | 128 MB<br><sub>p50 / p99.9</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **1.04×**<br>0.82× | **0.90×**<br>0.84× | **0.82×**<br>0.79× | **1.01×**<br>1.04× | **0.97×**<br>0.81× | **0.98×**<br>0.96× |
| abcmalloc | **0.78×**<br>1.12× | **0.73×**<br>1.05× | **0.63×**<br>0.84× | **0.80×**<br>0.74× | **0.011×**<br>0.000087× | **0.011×**<br>0.000090× |
| gperftools TCMalloc | **1.16×**<br>1.67× | **1.25×**<br>0.27× | **1.22×**<br>1.12× | **1.62×**<br>1.36× | **0.089×**<br>0.0012× | **0.017×**<br>0.0011× |
| Google TCMalloc | **0.91×**<br>1.09× | **1.06×**<br>0.56× | **1.10×**<br>0.25× | **1.20×**<br>0.025× | **0.0065×**<br>0.00035× | **0.0058×**<br>0.00035× |
| snmalloc | **1.25×**<br>1.03× | **1.19×**<br>1.22× | **1.02×**<br>1.07× | **1.28×**<br>1.07× | **0.0019×**<br>0.00041× | **0.0012×**<br>0.00036× |
| rpmalloc | **1.15×**<br>1.93× | **1.29×**<br>1.09× | **1.22×**<br>1.06× | **1.68×**<br>1.62× | **0.027×**<br>0.00041× | **0.021×**<br>0.00046× |
| jemalloc | **1.07×**<br>0.82× | **1.30×**<br>0.47× | **1.24×**<br>1.04× | **0.13×**<br>0.16× | **0.0019×**<br>0.00027× | **0.0020×**<br>0.00027× |
| mimalloc | **0.77×**<br>0.96× | **1.30×**<br>1.17× | **0.63×**<br>0.88× | **0.84×**<br>1.09× | **0.0057×**<br>0.026× | **0.0033×**<br>0.00091× |
| glibc | **1.16×**<br>1.72× | **1.35×**<br>1.14× | **0.67×**<br>0.93× | **0.86×**<br>1.48× | **0.0034×**<br>0.000076× | **0.0029×**<br>0.000092× |
| oneTBB | **0.54×**<br>0.90× | **0.56×**<br>0.83× | **0.49×**<br>0.83× | **0.59×**<br>0.17× | **0.034×**<br>0.00022× | **0.0028×**<br>0.000078× |
| libumem | **0.56×**<br>0.88× | **0.57×**<br>0.40× | **0.74×**<br>1.11× | **0.18×**<br>0.47× | **0.0023×**<br>0.000081× | **0.0024×**<br>0.00010× |

**Cross-thread frees**

| Peer | 32 B<br><sub>p50 / p99.9</sub> | Mixed<br><sub>p50 / p99.9</sub> | 4 KiB<br><sub>p50 / p99.9</sub> | 64 KiB<br><sub>p50 / p99.9</sub> | 65 MB<br><sub>p50 / p99.9</sub> | 128 MB<br><sub>p50 / p99.9</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **0.92×**<br>0.97× | **0.95×**<br>0.97× | **0.93×**<br>3.85× | **0.97×**<br>1.11× | **0.99×**<br>0.84× | **0.96×**<br>1.04× |
| abcmalloc | **0.87×**<br>0.070× | **1.01×**<br>0.063× | **1.14×**<br>0.12× | **0.12×**<br>0.018× | **0.12×**<br>0.53× | **0.11×**<br>0.61× |
| gperftools TCMalloc | **1.81×**<br>1.99× | **1.35×**<br>0.33× | **1.56×**<br>11.08× | **1.76×**<br>147.92× | **0.42×**<br>0.30× | **0.47×**<br>0.71× |
| Google TCMalloc | **1.48×**<br>0.95× | **1.16×**<br>0.91× | **1.44×**<br>1.45× | **1.70×**<br>4.90× | **0.060×**<br>0.27× | **0.032×**<br>0.34× |
| snmalloc | **1.85×**<br>0.63× | **0.98×**<br>0.18× | **0.76×**<br>0.25× | **0.55×**<br>5.52× | **0.030×**<br>0.69× | **0.017×**<br>0.62× |
| rpmalloc | **1.68×**<br>1.03× | **1.05×**<br>1.21× | **1.37×**<br>0.31× | **1.83×**<br>8.10× | **0.77×**<br>4.77× | **0.69×**<br>23.70× |
| jemalloc | **1.71×**<br>1.14× | **1.19×**<br>0.20× | **1.57×**<br>3.04× | **0.18×**<br>5.30× | **0.028×**<br>0.27× | **0.030×**<br>0.26× |
| mimalloc | **1.20×**<br>0.35× | **0.89×**<br>0.37× | **1.14×**<br>0.27× | **1.41×**<br>2.90× | **0.0063×**<br>0.014× | **0.0033×**<br>0.015× |
| glibc | **1.85×**<br>1.68× | **1.08×**<br>0.62× | **0.10×**<br>0.044× | **0.18×**<br>0.47× | **0.0071×**<br>0.18× | **0.0065×**<br>0.17× |
| oneTBB | **0.77×**<br>0.34× | **0.58×**<br>0.33× | **0.56×**<br>2.97× | **1.07×**<br>14.56× | **0.67×**<br>0.17× | **0.0031×**<br>0.13× |
| libumem | **0.87×**<br>1.05× | **0.84×**<br>0.090× | **1.25×**<br>6.55× | **0.63×**<br>21.98× | **0.0040×**<br>0.15× | **0.0036×**<br>0.14× |

</details>

<details>
<summary>8 threads, serial/bulk</summary>

| Peer | p50 | p99.9 |
| --- | ---: | ---: |
| fibmalloc, 16 MiB | 0.96× | 1.16× |
| abcmalloc | 0.68× | 0.59× |
| gperftools TCMalloc | 1.58× | 4.83× |
| Google TCMalloc | 1.52× | 3.52× |
| snmalloc | 1.56× | 1.08× |
| rpmalloc | 1.60× | 1373.61× |
| jemalloc | 1.59× | 134.74× |
| mimalloc | 1.61× | 1186.62× |
| glibc | 1.10× | 1245.30× |
| oneTBB | 0.72× | 19.87× |
| libumem | 1.22× | 11.41× |

</details>

<details>
<summary>Freestanding results</summary>

**Local frees**

| Peer | 32 B<br><sub>p50 / p99.9</sub> | Mixed<br><sub>p50 / p99.9</sub> | 4 KiB<br><sub>p50 / p99.9</sub> | 64 KiB<br><sub>p50 / p99.9</sub> | 65 MB<br><sub>p50 / p99.9</sub> | 128 MB<br><sub>p50 / p99.9</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| abcmalloc | **0.70×**<br>0.85× | **0.64×**<br>0.57× | **0.64×**<br>0.81× | **0.78×**<br>0.82× | **0.012×**<br>0.00033× | **0.012×**<br>0.00023× |

**Cross-thread frees**

| Peer | 32 B<br><sub>p50 / p99.9</sub> | Mixed<br><sub>p50 / p99.9</sub> | 4 KiB<br><sub>p50 / p99.9</sub> | 64 KiB<br><sub>p50 / p99.9</sub> | 65 MB<br><sub>p50 / p99.9</sub> | 128 MB<br><sub>p50 / p99.9</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| abcmalloc | **1.02×**<br>0.018× | **1.03×**<br>0.015× | **0.96×**<br>0.098× | **0.13×**<br>0.085× | **0.036×**<br>0.16× | **0.035×**<br>0.12× |

</details>

<!-- /bench:ratios -->

###### CPU and elapsed time

Warm pair cells show **CPU time** above elapsed time in nanoseconds per pair, followed by the [paired ratios](#latency-ratios) for the same two metrics. CPU time adds the workers' CPU times. Elapsed time runs from the first worker's start to the last worker's finish and includes time spent off CPU. Both cover batch exchanges and the final drain. Serial/bulk reports nanoseconds per free across the four release phases. The shared host and two-core quota particularly affected waits at the barriers. The worker runs fall below the [runner's](scripts/bench.py) one-million-pair threshold for performance claims.

<!-- bench:timing -->

<details>
<summary>Single thread, locking on</summary>

| Allocator | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | **39.3**<br>39.5 | **46.4**<br>46.6 | **50.8**<br>51.2 | **62.2**<br>62.5 | **47.7**<br>43.9 | **49.6**<br>47.1 |
| fibmalloc, 16 MiB | **39.6**<br>39.8 | **56.2**<br>56.5 | **55.8**<br>56.1 | **62.8**<br>63.1 | **65.5**<br>59.9 | **48.9**<br>44.2 |
| abcmalloc | **50.4**<br>50.6 | **56.1**<br>56.4 | **73.2**<br>73.6 | **74.2**<br>74.7 | **7,784.8**<br>8,026.7 | **8,614.2**<br>8,857.2 |
| gperftools TCMalloc | **42.9**<br>43.8 | **38.6**<br>38.8 | **46.6**<br>46.8 | **54.4**<br>54.9 | **133.3**<br>139.8 | **153.8**<br>165.6 |
| Google TCMalloc | **49.0**<br>49.3 | **47.5**<br>47.8 | **50.8**<br>51.1 | **77.1**<br>77.4 | **1,109.5**<br>1,113.4 | **1,085.6**<br>1,090.2 |
| snmalloc | **38.8**<br>39.0 | **39.3**<br>39.8 | **51.4**<br>51.7 | **54.5**<br>54.8 | **7,643.6**<br>7,682.6 | **13,594.3**<br>13,664.0 |
| rpmalloc | **38.2**<br>38.9 | **40.9**<br>41.2 | **48.0**<br>48.4 | **47.1**<br>47.3 | **103.6**<br>101.5 | **100.3**<br>98.0 |
| jemalloc | **38.3**<br>38.4 | **43.0**<br>43.2 | **48.2**<br>48.5 | **292.8**<br>294.6 | **4,110.5**<br>4,302.9 | **4,327.8**<br>4,437.3 |
| mimalloc | **45.5**<br>45.7 | **40.3**<br>40.6 | **63.5**<br>63.9 | **62.4**<br>62.7 | **3,542.1**<br>3,722.8 | **6,245.3**<br>6,359.7 |
| glibc | **42.6**<br>43.1 | **39.1**<br>39.3 | **45.3**<br>45.5 | **51.8**<br>52.0 | **6,137.6**<br>6,559.8 | **6,479.2**<br>6,829.8 |
| oneTBB | **69.9**<br>72.7 | **61.0**<br>61.3 | **77.8**<br>78.2 | **98.4**<br>98.9 | **182.8**<br>181.0 | **9,652.7**<br>10,129.6 |
| libumem | **72.4**<br>73.1 | **60.6**<br>61.0 | **62.9**<br>63.2 | **203.8**<br>204.9 | **7,367.1**<br>7,622.0 | **8,348.2**<br>8,693.3 |

**CPU / elapsed time relative to each peer**

| Peer | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **1.00×**<br>1.00× | **0.82×**<br>0.82× | **0.91×**<br>0.92× | **1.00×**<br>1.00× | **0.97×**<br>1.00× | **1.00×**<br>1.02× |
| abcmalloc | **0.80×**<br>0.86× | **0.82×**<br>0.82× | **0.74×**<br>0.80× | **0.84×**<br>0.84× | **0.0060×**<br>0.0055× | **0.0056×**<br>0.0052× |
| gperftools TCMalloc | **1.08×**<br>1.00× | **1.19×**<br>1.20× | **1.13×**<br>1.14× | **1.14×**<br>1.13× | **0.35×**<br>0.33× | **0.33×**<br>0.28× |
| Google TCMalloc | **0.94×**<br>0.99× | **1.00×**<br>1.00× | **1.00×**<br>1.00× | **0.80×**<br>0.79× | **0.044×**<br>0.041× | **0.047×**<br>0.044× |
| snmalloc | **1.14×**<br>1.14× | **1.18×**<br>1.17× | **1.02×**<br>1.02× | **1.13×**<br>1.12× | **0.0061×**<br>0.0057× | **0.0036×**<br>0.0034× |
| rpmalloc | **1.06×**<br>1.06× | **1.16×**<br>1.16× | **1.09×**<br>1.08× | **1.28×**<br>1.27× | **0.45×**<br>0.43× | **0.49×**<br>0.46× |
| jemalloc | **1.05×**<br>1.05× | **1.13×**<br>1.13× | **1.05×**<br>1.05× | **0.21×**<br>0.21× | **0.011×**<br>0.010× | **0.011×**<br>0.010× |
| mimalloc | **0.86×**<br>0.86× | **1.15×**<br>1.15× | **0.79×**<br>0.83× | **1.00×**<br>0.99× | **0.013×**<br>0.012× | **0.0080×**<br>0.0074× |
| glibc | **1.09×**<br>1.09× | **1.20×**<br>1.20× | **1.11×**<br>1.13× | **1.18×**<br>1.18× | **0.0077×**<br>0.0069× | **0.0074×**<br>0.0067× |
| oneTBB | **0.66×**<br>0.74× | **0.75×**<br>0.75× | **0.65×**<br>0.66× | **0.64×**<br>0.63× | **0.27×**<br>0.25× | **0.0050×**<br>0.0044× |
| libumem | **0.64×**<br>0.69× | **0.76×**<br>0.76× | **0.81×**<br>0.84× | **0.30×**<br>0.30× | **0.0064×**<br>0.0058× | **0.0060×**<br>0.0056× |

</details>

<details>
<summary>Single thread, locking off</summary>

| Allocator | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | **42.3**<br>42.7 | **45.9**<br>46.4 | **48.9**<br>49.2 | **57.2**<br>57.5 | **43.1**<br>40.2 | **44.1**<br>41.3 |
| fibmalloc, 16 MiB | **36.9**<br>37.0 | **53.9**<br>54.3 | **53.3**<br>53.6 | **59.0**<br>59.3 | **49.7**<br>45.5 | **47.2**<br>44.2 |
| abcmalloc | **49.2**<br>49.6 | **51.6**<br>51.8 | **60.9**<br>61.3 | **67.3**<br>67.7 | **7,975.0**<br>8,269.0 | **8,021.5**<br>8,253.6 |

**CPU / elapsed time relative to each peer**

| Peer | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **1.00×**<br>1.00× | **0.83×**<br>0.84× | **0.91×**<br>0.91× | **0.97×**<br>0.97× | **0.95×**<br>0.99× | **0.94×**<br>0.96× |
| abcmalloc | **0.87×**<br>0.89× | **0.83×**<br>0.84× | **0.78×**<br>0.78× | **0.84×**<br>0.84× | **0.0053×**<br>0.0049× | **0.0054×**<br>0.0048× |

</details>

<details>
<summary>2 threads</summary>

**Local frees**

| Allocator | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | **38.7**<br>19.6 | **47.3**<br>24.1 | **50.9**<br>26.0 | **70.8**<br>38.0 | **53.1**<br>24.6 | **52.9**<br>24.8 |
| fibmalloc, 16 MiB | **42.1**<br>23.4 | **54.4**<br>28.4 | **55.6**<br>28.0 | **74.3**<br>37.5 | **54.4**<br>23.9 | **55.2**<br>25.1 |
| abcmalloc | **47.5**<br>25.4 | **52.8**<br>26.4 | **66.2**<br>33.7 | **80.9**<br>43.2 | **12,850.9**<br>6,806.1 | **13,187.0**<br>7,043.8 |
| gperftools TCMalloc | **37.9**<br>20.5 | **42.0**<br>21.2 | **45.6**<br>22.9 | **57.4**<br>29.7 | **1,026.4**<br>531.8 | **1,024.4**<br>540.7 |
| Google TCMalloc | **44.2**<br>23.2 | **49.6**<br>26.6 | **51.2**<br>26.1 | **108.2**<br>56.3 | **1,941.7**<br>1,001.9 | **2,232.1**<br>1,209.5 |
| snmalloc | **36.9**<br>20.3 | **38.6**<br>19.3 | **49.7**<br>25.3 | **61.4**<br>33.2 | **9,345.0**<br>4,884.5 | **15,746.5**<br>8,292.3 |
| rpmalloc | **35.9**<br>19.0 | **39.9**<br>20.4 | **48.4**<br>24.6 | **55.2**<br>29.2 | **1,000.4**<br>507.0 | **1,055.7**<br>538.8 |
| jemalloc | **40.0**<br>20.6 | **41.4**<br>20.7 | **49.0**<br>24.8 | **340.3**<br>174.9 | **7,400.0**<br>4,056.0 | **7,415.1**<br>4,210.6 |
| mimalloc | **47.8**<br>25.6 | **38.8**<br>19.5 | **62.8**<br>31.4 | **77.7**<br>39.3 | **3,936.9**<br>2,143.7 | **6,725.2**<br>3,496.1 |
| glibc | **37.5**<br>19.8 | **38.5**<br>19.4 | **62.7**<br>32.0 | **84.5**<br>43.5 | **10,684.6**<br>6,008.4 | **18,289.5**<br>11,504.9 |
| oneTBB | **48.3**<br>24.9 | **60.1**<br>30.4 | **74.5**<br>38.0 | **116.2**<br>58.5 | **501.2**<br>250.4 | **24,684.0**<br>16,145.1 |
| libumem | **61.3**<br>35.2 | **63.2**<br>32.5 | **57.7**<br>29.5 | **261.9**<br>161.6 | **20,666.1**<br>12,908.3 | **20,733.5**<br>12,320.6 |

**Cross-thread frees**

| Allocator | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | **94.5**<br>51.2 | **114.4**<br>61.6 | **120.2**<br>62.2 | **170.4**<br>94.5 | **1,561.1**<br>1,028.4 | **1,670.5**<br>1,066.5 |
| fibmalloc, 16 MiB | **101.6**<br>54.0 | **116.6**<br>63.3 | **128.6**<br>66.9 | **162.4**<br>89.5 | **2,042.3**<br>1,339.2 | **1,731.7**<br>1,104.9 |
| abcmalloc | **105.0**<br>70.8 | **134.6**<br>89.0 | **166.5**<br>109.0 | **1,632.9**<br>960.1 | **12,093.0**<br>10,811.3 | **12,351.1**<br>11,214.7 |
| gperftools TCMalloc | **45.3**<br>24.8 | **78.4**<br>41.6 | **59.0**<br>31.1 | **64.3**<br>34.1 | **1,790.8**<br>1,202.2 | **1,404.2**<br>820.7 |
| Google TCMalloc | **49.4**<br>27.3 | **81.0**<br>44.0 | **61.9**<br>32.9 | **112.5**<br>61.5 | **4,254.6**<br>2,768.9 | **4,414.1**<br>2,845.9 |
| snmalloc | **47.3**<br>24.2 | **99.8**<br>56.3 | **180.1**<br>107.6 | **333.0**<br>182.4 | **12,926.1**<br>7,375.4 | **20,450.7**<br>11,175.1 |
| rpmalloc | **50.5**<br>28.3 | **109.1**<br>57.2 | **114.0**<br>64.6 | **140.4**<br>83.8 | **768.2**<br>382.7 | **799.1**<br>450.0 |
| jemalloc | **46.8**<br>25.1 | **74.7**<br>39.2 | **60.5**<br>31.9 | **988.8**<br>503.4 | **10,536.5**<br>6,291.3 | **11,033.1**<br>6,718.0 |
| mimalloc | **124.8**<br>68.1 | **147.1**<br>80.3 | **143.9**<br>84.3 | **177.2**<br>107.1 | **51,204.5**<br>30,633.6 | **67,534.8**<br>40,246.1 |
| glibc | **45.3**<br>24.6 | **95.6**<br>51.5 | **1,262.3**<br>830.4 | **1,019.6**<br>654.2 | **13,846.2**<br>7,952.3 | **19,920.8**<br>12,919.3 |
| oneTBB | **117.7**<br>66.1 | **144.3**<br>76.4 | **302.9**<br>155.7 | **171.6**<br>91.3 | **1,372.7**<br>852.9 | **26,273.1**<br>16,765.8 |
| libumem | **66.1**<br>36.1 | **110.4**<br>61.6 | **71.5**<br>36.9 | **223.8**<br>120.5 | **22,747.6**<br>15,211.7 | **23,648.5**<br>14,674.1 |

**CPU / elapsed time relative to each peer**

**Local frees**

| Peer | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **0.99×**<br>0.89× | **0.87×**<br>0.86× | **0.91×**<br>0.93× | **0.99×**<br>0.98× | **0.96×**<br>1.01× | **0.96×**<br>1.00× |
| abcmalloc | **0.84×**<br>0.81× | **0.90×**<br>0.91× | **0.80×**<br>0.82× | **0.85×**<br>0.83× | **0.0041×**<br>0.0038× | **0.0042×**<br>0.0037× |
| gperftools TCMalloc | **1.11×**<br>1.10× | **1.13×**<br>1.14× | **1.11×**<br>1.11× | **1.26×**<br>1.23× | **0.050×**<br>0.049× | **0.051×**<br>0.044× |
| Google TCMalloc | **0.93×**<br>0.88× | **1.00×**<br>1.00× | **0.99×**<br>1.02× | **0.68×**<br>0.63× | **0.028×**<br>0.026× | **0.023×**<br>0.020× |
| snmalloc | **1.16×**<br>1.16× | **1.23×**<br>1.24× | **1.03×**<br>1.02× | **1.15×**<br>1.14× | **0.0057×**<br>0.0050× | **0.0032×**<br>0.0030× |
| rpmalloc | **1.09×**<br>1.08× | **1.17×**<br>1.20× | **1.05×**<br>1.06× | **1.35×**<br>1.36× | **0.054×**<br>0.049× | **0.052×**<br>0.049× |
| jemalloc | **1.03×**<br>1.04× | **1.12×**<br>1.13× | **1.07×**<br>1.10× | **0.21×**<br>0.20× | **0.0073×**<br>0.0062× | **0.0071×**<br>0.0062× |
| mimalloc | **0.84×**<br>0.83× | **1.21×**<br>1.24× | **0.82×**<br>0.82× | **0.94×**<br>0.91× | **0.014×**<br>0.012× | **0.0079×**<br>0.0071× |
| glibc | **1.10×**<br>1.10× | **1.23×**<br>1.24× | **0.82×**<br>0.82× | **0.83×**<br>0.81× | **0.0050×**<br>0.0042× | **0.0028×**<br>0.0021× |
| oneTBB | **0.80×**<br>0.79× | **0.80×**<br>0.78× | **0.69×**<br>0.70× | **0.61×**<br>0.60× | **0.11×**<br>0.10× | **0.0021×**<br>0.0015× |
| libumem | **0.65×**<br>0.63× | **0.75×**<br>0.75× | **0.88×**<br>0.87× | **0.27×**<br>0.24× | **0.0026×**<br>0.0019× | **0.0025×**<br>0.0020× |

**Cross-thread frees**

| Peer | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **1.00×**<br>0.96× | **0.96×**<br>0.97× | **0.90×**<br>0.84× | **0.90×**<br>0.85× | **0.88×**<br>0.87× | **0.85×**<br>0.86× |
| abcmalloc | **0.93×**<br>0.75× | **0.83×**<br>0.69× | **0.68×**<br>0.54× | **0.096×**<br>0.098× | **0.13×**<br>0.098× | **0.14×**<br>0.100× |
| gperftools TCMalloc | **2.08×**<br>2.15× | **1.49×**<br>1.50× | **1.84×**<br>1.73× | **2.61×**<br>2.85× | **0.84×**<br>0.76× | **1.27×**<br>1.43× |
| Google TCMalloc | **1.95×**<br>1.94× | **1.44×**<br>1.48× | **1.91×**<br>1.83× | **1.47×**<br>1.46× | **0.38×**<br>0.37× | **0.39×**<br>0.38× |
| snmalloc | **1.98×**<br>2.03× | **1.15×**<br>1.10× | **0.69×**<br>0.62× | **0.51×**<br>0.52× | **0.12×**<br>0.15× | **0.084×**<br>0.096× |
| rpmalloc | **1.92×**<br>1.87× | **1.05×**<br>1.06× | **0.97×**<br>0.90× | **1.22×**<br>1.10× | **2.04×**<br>2.50× | **2.30×**<br>2.39× |
| jemalloc | **2.24×**<br>2.27× | **1.49×**<br>1.52× | **1.91×**<br>1.96× | **0.17×**<br>0.19× | **0.15×**<br>0.16× | **0.15×**<br>0.16× |
| mimalloc | **0.77×**<br>0.78× | **0.78×**<br>0.75× | **0.83×**<br>0.73× | **0.99×**<br>0.90× | **0.033×**<br>0.036× | **0.025×**<br>0.027× |
| glibc | **2.23×**<br>2.15× | **1.21×**<br>1.19× | **0.098×**<br>0.079× | **0.15×**<br>0.13× | **0.11×**<br>0.13× | **0.093×**<br>0.091× |
| oneTBB | **0.81×**<br>0.80× | **0.77×**<br>0.79× | **0.40×**<br>0.40× | **1.02×**<br>1.04× | **1.10×**<br>1.08× | **0.064×**<br>0.067× |
| libumem | **1.54×**<br>1.57× | **1.04×**<br>1.00× | **1.68×**<br>1.66× | **0.73×**<br>0.79× | **0.066×**<br>0.065× | **0.077×**<br>0.080× |

</details>

<details>
<summary>8 threads</summary>

**Local frees**

| Allocator | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | **49.6**<br>8.6 | **62.4**<br>9.9 | **66.5**<br>24.2 | **105.5**<br>26.8 | **95.2**<br>13.1 | **99.3**<br>12.7 |
| fibmalloc, 16 MiB | **50.7**<br>16.5 | **71.0**<br>21.2 | **80.5**<br>23.2 | **90.3**<br>20.0 | **112.4**<br>54.1 | **103.4**<br>32.2 |
| abcmalloc | **59.8**<br>19.0 | **76.5**<br>20.7 | **90.9**<br>13.5 | **102.8**<br>17.4 | **28,935.7**<br>11,369.3 | **31,866.5**<br>12,738.5 |
| gperftools TCMalloc | **46.2**<br>10.2 | **58.8**<br>10.0 | **56.6**<br>8.7 | **64.9**<br>26.0 | **4,347.1**<br>798.1 | **4,058.7**<br>884.7 |
| Google TCMalloc | **53.6**<br>47.4 | **64.5**<br>14.5 | **64.7**<br>37.2 | **206.7**<br>36.8 | **9,693.1**<br>2,332.1 | **10,305.5**<br>2,401.1 |
| snmalloc | **42.7**<br>6.2 | **53.3**<br>19.1 | **64.8**<br>41.4 | **69.9**<br>13.8 | **17,280.3**<br>12,309.9 | **28,575.1**<br>9,635.9 |
| rpmalloc | **45.1**<br>17.9 | **51.2**<br>25.6 | **58.9**<br>9.5 | **61.7**<br>15.7 | **13,056.3**<br>1,865.3 | **11,483.5**<br>2,154.8 |
| jemalloc | **47.3**<br>27.0 | **54.4**<br>8.9 | **61.8**<br>9.0 | **504.9**<br>120.5 | **19,750.6**<br>7,313.8 | **21,674.3**<br>5,271.1 |
| mimalloc | **59.8**<br>8.6 | **52.8**<br>32.4 | **90.9**<br>23.2 | **98.3**<br>34.0 | **5,729.4**<br>909.5 | **9,405.8**<br>1,555.5 |
| glibc | **44.9**<br>10.6 | **52.1**<br>9.3 | **82.8**<br>13.4 | **103.5**<br>25.1 | **33,432.8**<br>10,600.6 | **18,239.3**<br>13,992.2 |
| oneTBB | **72.2**<br>12.9 | **85.0**<br>18.6 | **108.1**<br>47.7 | **159.0**<br>24.7 | **2,200.4**<br>718.5 | **40,901.4**<br>27,385.0 |
| libumem | **74.3**<br>45.6 | **87.4**<br>17.8 | **77.0**<br>38.1 | **320.2**<br>69.9 | **29,633.2**<br>18,919.4 | **29,186.8**<br>18,834.3 |

**Cross-thread frees**

| Allocator | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | **133.5**<br>93.3 | **143.5**<br>40.0 | **176.2**<br>40.2 | **568.1**<br>397.3 | **10,184.0**<br>9,822.1 | **8,784.4**<br>3,532.3 |
| fibmalloc, 16 MiB | **152.3**<br>32.6 | **213.6**<br>126.5 | **252.0**<br>241.5 | **434.7**<br>218.3 | **12,124.2**<br>10,268.2 | **9,524.2**<br>6,831.4 |
| abcmalloc | **203.5**<br>65.2 | **223.1**<br>281.0 | **279.0**<br>170.9 | **4,775.5**<br>2,629.6 | **38,628.0**<br>18,328.3 | **36,719.8**<br>24,001.6 |
| gperftools TCMalloc | **72.5**<br>25.3 | **115.7**<br>23.8 | **98.8**<br>21.6 | **95.9**<br>15.3 | **9,917.3**<br>6,241.5 | **9,538.9**<br>4,560.2 |
| Google TCMalloc | **79.2**<br>22.0 | **109.9**<br>29.4 | **126.3**<br>87.4 | **259.0**<br>87.6 | **18,243.9**<br>16,180.7 | **20,587.2**<br>18,149.0 |
| snmalloc | **70.7**<br>10.8 | **134.1**<br>22.6 | **328.6**<br>124.9 | **561.5**<br>125.0 | **32,489.7**<br>23,378.9 | **41,923.2**<br>24,681.5 |
| rpmalloc | **76.0**<br>24.7 | **134.0**<br>65.6 | **202.0**<br>207.5 | **216.0**<br>471.1 | **7,082.1**<br>5,788.0 | **6,798.4**<br>2,344.8 |
| jemalloc | **71.8**<br>17.8 | **115.3**<br>39.7 | **103.0**<br>41.0 | **1,688.9**<br>1,178.0 | **33,238.6**<br>14,356.0 | **32,530.5**<br>15,311.1 |
| mimalloc | **148.9**<br>44.4 | **180.4**<br>47.3 | **220.6**<br>87.2 | **445.4**<br>845.4 | **418,978.7**<br>226,162.5 | **408,622.2**<br>225,481.5 |
| glibc | **69.4**<br>24.5 | **143.7**<br>88.4 | **1,224.9**<br>879.4 | **1,331.3**<br>915.8 | **88,517.0**<br>70,556.7 | **97,404.1**<br>56,964.4 |
| oneTBB | **152.9**<br>48.0 | **210.8**<br>116.8 | **346.9**<br>132.6 | **232.9**<br>83.1 | **6,375.8**<br>2,431.7 | **109,260.3**<br>53,943.0 |
| libumem | **106.9**<br>42.7 | **194.6**<br>97.8 | **132.3**<br>158.9 | **406.2**<br>94.0 | **113,863.1**<br>57,442.4 | **126,936.1**<br>68,620.1 |

**CPU / elapsed time relative to each peer**

**Local frees**

| Peer | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **0.97×**<br>0.81× | **0.92×**<br>0.86× | **0.81×**<br>1.11× | **1.05×**<br>1.04× | **0.91×**<br>0.91× | **0.96×**<br>0.97× |
| abcmalloc | **0.84×**<br>0.86× | **0.81×**<br>0.64× | **0.73×**<br>1.11× | **1.04×**<br>1.34× | **0.0034×**<br>0.0013× | **0.0032×**<br>0.0014× |
| gperftools TCMalloc | **1.08×**<br>0.86× | **1.09×**<br>1.04× | **1.18×**<br>1.55× | **1.52×**<br>1.16× | **0.023×**<br>0.018× | **0.023×**<br>0.014× |
| Google TCMalloc | **0.91×**<br>0.99× | **0.98×**<br>0.90× | **1.01×**<br>1.21× | **0.50×**<br>0.69× | **0.011×**<br>0.0061× | **0.0093×**<br>0.0046× |
| snmalloc | **1.17×**<br>1.27× | **1.13×**<br>1.13× | **1.01×**<br>1.37× | **1.51×**<br>1.59× | **0.0055×**<br>0.0016× | **0.0034×**<br>0.0021× |
| rpmalloc | **1.11×**<br>0.84× | **1.19×**<br>1.19× | **1.13×**<br>1.36× | **1.81×**<br>1.45× | **0.0073×**<br>0.0070× | **0.0083×**<br>0.0059× |
| jemalloc | **1.05×**<br>0.90× | **1.15×**<br>1.13× | **1.06×**<br>1.47× | **0.22×**<br>0.23× | **0.0050×**<br>0.0024× | **0.0045×**<br>0.0027× |
| mimalloc | **0.85×**<br>0.90× | **1.16×**<br>0.92× | **0.74×**<br>1.09× | **1.11×**<br>0.82× | **0.017×**<br>0.016× | **0.010×**<br>0.0081× |
| glibc | **1.11×**<br>1.10× | **1.17×**<br>1.06× | **0.79×**<br>0.93× | **1.05×**<br>0.89× | **0.0030×**<br>0.0014× | **0.0052×**<br>0.00089× |
| oneTBB | **0.70×**<br>0.63× | **0.74×**<br>0.80× | **0.60×**<br>0.70× | **0.64×**<br>0.97× | **0.043×**<br>0.045× | **0.0023×**<br>0.00062× |
| libumem | **0.67×**<br>0.58× | **0.68×**<br>0.58× | **0.85×**<br>1.37× | **0.30×**<br>0.35× | **0.0033×**<br>0.00084× | **0.0034×**<br>0.00058× |

**Cross-thread frees**

| Peer | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **0.94×**<br>1.32× | **0.85×**<br>0.61× | **0.90×**<br>0.29× | **1.29×**<br>1.02× | **1.05×**<br>1.15× | **0.90×**<br>1.02× |
| abcmalloc | **0.63×**<br>1.11× | **0.66×**<br>0.50× | **0.75×**<br>0.78× | **0.13×**<br>0.15× | **0.27×**<br>0.56× | **0.23×**<br>0.21× |
| gperftools TCMalloc | **1.65×**<br>2.06× | **1.23×**<br>1.18× | **1.82×**<br>1.49× | **4.03×**<br>7.54× | **1.03×**<br>1.24× | **0.99×**<br>1.21× |
| Google TCMalloc | **1.47×**<br>1.66× | **1.28×**<br>0.91× | **1.60×**<br>1.17× | **2.32×**<br>1.72× | **0.56×**<br>0.94× | **0.45×**<br>0.52× |
| snmalloc | **1.69×**<br>1.77× | **1.06×**<br>1.09× | **0.61×**<br>0.42× | **0.92×**<br>1.09× | **0.34×**<br>0.80× | **0.21×**<br>0.16× |
| rpmalloc | **1.52×**<br>1.69× | **1.09×**<br>0.90× | **1.15×**<br>0.60× | **2.22×**<br>1.02× | **1.15×**<br>0.97× | **1.26×**<br>1.51× |
| jemalloc | **1.70×**<br>1.58× | **1.22×**<br>1.12× | **1.85×**<br>1.21× | **0.32×**<br>0.31× | **0.31×**<br>0.92× | **0.27×**<br>0.34× |
| mimalloc | **0.95×**<br>0.92× | **0.83×**<br>0.85× | **1.02×**<br>0.87× | **1.24×**<br>0.72× | **0.024×**<br>0.044× | **0.022×**<br>0.018× |
| glibc | **1.67×**<br>1.93× | **1.01×**<br>0.69× | **0.15×**<br>0.082× | **0.41×**<br>0.68× | **0.12×**<br>0.13× | **0.090×**<br>0.067× |
| oneTBB | **0.83×**<br>1.16× | **0.74×**<br>0.82× | **0.53×**<br>0.74× | **1.96×**<br>1.21× | **1.39×**<br>2.50× | **0.081×**<br>0.073× |
| libumem | **1.17×**<br>1.30× | **0.84×**<br>0.57× | **1.60×**<br>1.27× | **1.45×**<br>1.53× | **0.089×**<br>0.20× | **0.069×**<br>0.062× |

</details>

<details>
<summary>16 threads</summary>

**Local frees**

| Allocator | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | **52.6**<br>42.6 | **73.6**<br>57.2 | **79.0**<br>39.0 | **103.1**<br>46.9 | **155.7**<br>978.4 | **157.7**<br>735.9 |
| fibmalloc, 16 MiB | **55.2**<br>38.8 | **75.5**<br>74.0 | **99.0**<br>42.2 | **103.3**<br>58.0 | **174.5**<br>503.4 | **184.1**<br>495.4 |
| abcmalloc | **61.9**<br>70.2 | **86.5**<br>46.6 | **103.3**<br>45.2 | **127.8**<br>35.1 | **21,803.9**<br>11,284.9 | **26,024.5**<br>13,493.5 |
| gperftools TCMalloc | **49.0**<br>52.2 | **69.7**<br>58.6 | **63.9**<br>48.9 | **73.9**<br>59.2 | **3,498.0**<br>1,758.1 | **6,725.2**<br>1,285.9 |
| Google TCMalloc | **57.2**<br>72.8 | **73.1**<br>116.9 | **78.8**<br>46.8 | **204.7**<br>58.4 | **11,185.4**<br>2,696.6 | **14,142.6**<br>3,229.6 |
| snmalloc | **46.8**<br>67.4 | **69.6**<br>43.6 | **74.4**<br>43.4 | **82.1**<br>56.4 | **21,031.7**<br>3,513.8 | **33,745.4**<br>5,083.4 |
| rpmalloc | **48.9**<br>44.8 | **61.4**<br>45.9 | **64.6**<br>44.6 | **73.4**<br>42.8 | **6,645.4**<br>2,941.0 | **7,433.1**<br>2,003.5 |
| jemalloc | **51.1**<br>94.3 | **63.5**<br>120.7 | **70.9**<br>58.0 | **564.0**<br>146.8 | **23,352.5**<br>4,442.6 | **23,131.8**<br>4,224.0 |
| mimalloc | **64.9**<br>67.8 | **63.3**<br>75.0 | **99.9**<br>45.9 | **110.4**<br>58.8 | **8,523.7**<br>1,981.5 | **14,009.0**<br>3,046.5 |
| glibc | **46.9**<br>80.1 | **63.2**<br>79.9 | **104.3**<br>57.0 | **106.3**<br>48.3 | **17,284.9**<br>16,362.5 | **17,719.1**<br>14,786.6 |
| oneTBB | **78.9**<br>65.8 | **101.4**<br>57.8 | **143.5**<br>55.9 | **171.2**<br>58.1 | **4,785.4**<br>3,183.1 | **21,687.0**<br>27,890.5 |
| libumem | **78.2**<br>74.3 | **103.3**<br>57.4 | **88.7**<br>49.5 | **369.7**<br>73.6 | **21,311.2**<br>17,964.3 | **21,663.2**<br>16,988.5 |

**Cross-thread frees**

| Allocator | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | **191.2**<br>732.0 | **257.2**<br>679.9 | **401.6**<br>686.4 | **1,052.8**<br>716.2 | **20,778.5**<br>166,586.8 | **20,966.4**<br>153,947.1 |
| fibmalloc, 16 MiB | **191.1**<br>732.0 | **278.8**<br>692.2 | **390.6**<br>665.9 | **914.1**<br>817.6 | **21,428.5**<br>167,357.4 | **20,921.0**<br>167,467.0 |
| abcmalloc | **279.8**<br>741.4 | **305.9**<br>716.7 | **421.0**<br>692.2 | **7,015.6**<br>3,349.9 | **49,264.2**<br>156,250.5 | **56,099.0**<br>168,449.2 |
| gperftools TCMalloc | **125.1**<br>810.9 | **229.9**<br>719.5 | **216.2**<br>752.4 | **271.3**<br>710.6 | **22,277.2**<br>161,127.4 | **21,167.8**<br>171,109.8 |
| Google TCMalloc | **147.1**<br>766.4 | **243.9**<br>773.6 | **251.0**<br>727.6 | **426.9**<br>659.9 | **37,924.5**<br>180,876.6 | **38,065.8**<br>166,138.0 |
| snmalloc | **173.8**<br>812.6 | **285.8**<br>741.6 | **473.6**<br>738.0 | **906.7**<br>716.8 | **58,120.1**<br>164,806.7 | **74,613.5**<br>162,246.8 |
| rpmalloc | **177.5**<br>686.7 | **250.2**<br>757.1 | **317.6**<br>693.0 | **347.8**<br>716.6 | **21,936.3**<br>160,859.1 | **24,388.9**<br>165,201.9 |
| jemalloc | **150.6**<br>686.3 | **251.4**<br>716.8 | **228.7**<br>702.3 | **1,706.3**<br>900.6 | **46,294.4**<br>161,657.9 | **47,746.8**<br>165,651.9 |
| mimalloc | **188.1**<br>777.9 | **294.8**<br>701.4 | **389.5**<br>690.8 | **607.6**<br>715.5 | **1,019,658.1**<br>560,455.2 | **808,511.8**<br>505,306.1 |
| glibc | **134.4**<br>770.5 | **234.9**<br>671.0 | **1,787.8**<br>854.4 | **1,970.4**<br>1,073.5 | **103,439.1**<br>175,633.1 | **103,321.1**<br>188,931.9 |
| oneTBB | **219.2**<br>783.3 | **353.4**<br>784.8 | **417.7**<br>690.6 | **418.3**<br>661.7 | **47,474.3**<br>173,206.6 | **115,851.2**<br>209,381.2 |
| libumem | **183.9**<br>745.3 | **301.6**<br>747.6 | **234.3**<br>669.0 | **564.4**<br>643.7 | **198,924.7**<br>193,350.9 | **188,581.3**<br>187,000.6 |

**CPU / elapsed time relative to each peer**

**Local frees**

| Peer | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **0.97×**<br>1.09× | **0.94×**<br>1.16× | **0.89×**<br>0.92× | **1.03×**<br>0.96× | **0.83×**<br>1.25× | **0.89×**<br>1.00× |
| abcmalloc | **0.85×**<br>0.32× | **0.83×**<br>0.99× | **0.73×**<br>1.43× | **0.82×**<br>1.48× | **0.0074×**<br>0.087× | **0.0066×**<br>0.049× |
| gperftools TCMalloc | **1.09×**<br>0.95× | **1.04×**<br>1.50× | **1.16×**<br>1.06× | **1.44×**<br>1.11× | **0.046×**<br>0.41× | **0.025×**<br>0.57× |
| Google TCMalloc | **0.95×**<br>0.39× | **0.98×**<br>0.65× | **0.96×**<br>0.48× | **0.49×**<br>0.94× | **0.014×**<br>0.26× | **0.012×**<br>0.23× |
| snmalloc | **1.13×**<br>0.20× | **1.00×**<br>0.85× | **1.03×**<br>0.65× | **1.22×**<br>1.13× | **0.0072×**<br>0.23× | **0.0047×**<br>0.10× |
| rpmalloc | **1.08×**<br>1.06× | **1.18×**<br>0.94× | **1.14×**<br>1.22× | **1.51×**<br>1.08× | **0.023×**<br>0.38× | **0.024×**<br>0.37× |
| jemalloc | **1.05×**<br>0.14× | **1.12×**<br>0.74× | **1.09×**<br>0.62× | **0.17×**<br>0.40× | **0.0066×**<br>0.25× | **0.0069×**<br>0.18× |
| mimalloc | **0.82×**<br>0.24× | **1.20×**<br>1.20× | **0.75×**<br>0.82× | **0.90×**<br>0.73× | **0.019×**<br>0.42× | **0.011×**<br>0.29× |
| glibc | **1.12×**<br>0.51× | **1.13×**<br>1.14× | **0.81×**<br>0.68× | **0.90×**<br>1.07× | **0.0084×**<br>0.070× | **0.0086×**<br>0.050× |
| oneTBB | **0.70×**<br>0.43× | **0.72×**<br>1.57× | **0.59×**<br>0.85× | **0.60×**<br>1.06× | **0.034×**<br>0.38× | **0.0068×**<br>0.027× |
| libumem | **0.67×**<br>0.63× | **0.68×**<br>1.20× | **0.85×**<br>0.71× | **0.29×**<br>0.87× | **0.0074×**<br>0.059× | **0.0065×**<br>0.043× |

**Cross-thread frees**

| Peer | 32 B<br><sub>CPU / elapsed</sub> | Mixed<br><sub>CPU / elapsed</sub> | 4 KiB<br><sub>CPU / elapsed</sub> | 64 KiB<br><sub>CPU / elapsed</sub> | 65 MB<br><sub>CPU / elapsed</sub> | 128 MB<br><sub>CPU / elapsed</sub> |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | **0.96×**<br>1.04× | **0.98×**<br>1.01× | **1.02×**<br>1.02× | **1.17×**<br>0.92× | **1.01×**<br>1.03× | **0.98×**<br>0.93× |
| abcmalloc | **0.73×**<br>0.99× | **0.91×**<br>1.07× | **0.94×**<br>1.00× | **0.15×**<br>0.23× | **0.42×**<br>1.04× | **0.38×**<br>0.99× |
| gperftools TCMalloc | **1.52×**<br>0.92× | **1.12×**<br>1.00× | **1.88×**<br>0.93× | **4.21×**<br>1.07× | **0.95×**<br>1.02× | **0.91×**<br>0.89× |
| Google TCMalloc | **1.31×**<br>1.03× | **1.18×**<br>0.88× | **1.58×**<br>0.98× | **2.70×**<br>1.08× | **0.56×**<br>0.93× | **0.61×**<br>0.93× |
| snmalloc | **1.15×**<br>0.90× | **0.92×**<br>0.93× | **0.89×**<br>0.95× | **1.20×**<br>1.03× | **0.38×**<br>1.06× | **0.30×**<br>1.03× |
| rpmalloc | **1.07×**<br>0.99× | **1.17×**<br>0.93× | **1.27×**<br>0.99× | **3.10×**<br>1.00× | **0.94×**<br>1.03× | **1.04×**<br>1.17× |
| jemalloc | **1.27×**<br>1.00× | **1.10×**<br>0.96× | **1.69×**<br>0.96× | **0.60×**<br>0.81× | **0.46×**<br>1.02× | **0.45×**<br>0.96× |
| mimalloc | **0.98×**<br>0.94× | **0.90×**<br>1.00× | **1.07×**<br>0.96× | **2.02×**<br>1.06× | **0.020×**<br>0.31× | **0.026×**<br>0.35× |
| glibc | **1.44×**<br>0.87× | **1.09×**<br>1.02× | **0.22×**<br>0.80× | **0.53×**<br>0.76× | **0.20×**<br>0.97× | **0.21×**<br>0.81× |
| oneTBB | **0.87×**<br>0.94× | **0.73×**<br>0.99× | **0.96×**<br>0.98× | **2.66×**<br>1.09× | **0.43×**<br>0.96× | **0.20×**<br>0.72× |
| libumem | **1.07×**<br>1.02× | **0.89×**<br>0.97× | **1.65×**<br>1.00× | **1.94×**<br>1.07× | **0.12×**<br>0.89× | **0.11×**<br>0.81× |

</details>

<details>
<summary>8 threads, serial/bulk</summary>

| Allocator | CPU / free | Elapsed / free |
| --- | ---: | ---: |
| **fibmalloc** | 1,461.3 | 716.6 |
| fibmalloc, 16 MiB | 1,446.2 | 673.9 |
| abcmalloc | 1,955.9 | 1,127.1 |
| gperftools TCMalloc | 560.9 | 200.2 |
| Google TCMalloc | 811.2 | 395.3 |
| snmalloc | 1,448.2 | 688.8 |
| rpmalloc | 211.2 | 85.3 |
| jemalloc | 345.7 | 128.7 |
| mimalloc | 215.9 | 90.2 |
| glibc | 469.9 | 332.5 |
| oneTBB | 560.0 | 274.1 |
| libumem | 335.6 | 119.7 |

**CPU / elapsed time relative to each peer**

| Peer | CPU / free | Elapsed / free |
| --- | ---: | ---: |
| fibmalloc, 16 MiB | 1.14× | 1.08× |
| abcmalloc | 0.69× | 0.67× |
| gperftools TCMalloc | 2.62× | 3.30× |
| Google TCMalloc | 1.71× | 1.82× |
| snmalloc | 1.14× | 1.38× |
| rpmalloc | 6.72× | 7.41× |
| jemalloc | 4.23× | 5.33× |
| mimalloc | 6.64× | 8.63× |
| glibc | 2.94× | 2.65× |
| oneTBB | 2.74× | 2.33× |
| libumem | 4.14× | 5.99× |

</details>

<!-- /bench:timing -->

###### Worker boot and first writes

For the local 4 KiB test, **boot** measures arena setup, including any [provisioning](#provisioning-a-worker). **Fill** measures the first 256 allocations and first-byte writes per worker, before warmup. Each phase reports the slowest worker's time and the total minor page faults. Peak RSS covers the whole process, including the benchmark's storage.

<!-- bench:boot -->

| Workers | Allocator | Boot µs | Boot faults | Fill µs | Fill faults | Peak RSS (KiB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1, locking on | **fibmalloc** | 84.9 | 37 | 990.6 | 746 | 7,504 |
| 1, locking on | fibmalloc, 16 MiB | 4,442.6 | 4,950 | 29.3 | 0 | 24,176 |
| 1, locking on | abcmalloc | 146.1 | 44 | 923.2 | 515 | 6,640 |
| 1, locking off | **fibmalloc** | 78.5 | 35 | 930.1 | 746 | 7,480 |
| 1, locking off | fibmalloc, 16 MiB | 6,533.6 | 4,948 | 31.8 | 0 | 24,156 |
| 1, locking off | abcmalloc | 140.7 | 45 | 901.9 | 515 | 6,628 |
| 2 | **fibmalloc** | 117.4 | 75 | 928.8 | 1,494 | 11,104 |
| 2 | fibmalloc, 16 MiB | 6,936.4 | 9,903 | 26.3 | 2 | 44,440 |
| 2 | abcmalloc | 168.3 | 89 | 734.8 | 1,032 | 9,352 |
| 8 | **fibmalloc** | 552.4 | 272 | 9,076.9 | 5,973 | 29,824 |
| 8 | fibmalloc, 16 MiB | 47,031.6 | 39,577 | 49.4 | 5 | 163,192 |
| 8 | abcmalloc | 1,119.2 | 324 | 1,171.2 | 4,124 | 22,728 |
| 16 | **fibmalloc** | 6,238.5 | 513 | 29,067.4 | 11,945 | 54,672 |
| 16 | fibmalloc, 16 MiB | 118,160.7 | 79,116 | 114.5 | 9 | 321,372 |
| 16 | abcmalloc | 5,460.4 | 624 | 1,455.7 | 8,248 | 40,452 |

<!-- /bench:boot -->

The full tables include p50, p99.9, core cycles, instructions, CPU and elapsed time, peak and retained RSS, and startup costs for every allocator. The [small allocation and cross-thread analysis](benches/results/snmalloc.md) covers the gap to snmalloc and the cost of several senders freeing into one arena.

[Single thread](benches/results/single.bbench) - [2 threads](benches/results/workers-2.bbench) - [8 threads](benches/results/workers-8.bbench) - [16 threads](benches/results/workers-16.bbench) - [Serial/bulk](benches/results/serial-bulk.bbench)

###### Freestanding results

The [static amd64 comparison](benches/results/workers-native.json) uses two micron threads and a micron barrier. It uses the same sizes and sample counts as the hosted two-worker comparison.

<!-- bench:native -->

![Freestanding results - p50 and p99.9 latency in nanoseconds](benches/charts/workers-native.svg)

<details>
<summary>CPU core cycles per pair</summary>

![Freestanding results - CPU core cycles per pair](benches/charts/workers-native-cycles.svg)

[TSC reference cycles, core cycles and memory use](benches/results/workers-native.bbench)

</details>

<!-- /bench:native -->

###### Benchmark reproduction

<!-- bench:host -->

The 26 December 2026 measurements used Intel Core i7-5960X CPU @ 3.00GHz and `g++ (GCC) 16.2.1 20261029 (Red Hat 16.2.1-3)`. Queued builds used `--chef` with `--perf --fp --no-ssp --no-lto`. The 16 workers used logical CPUs 15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0. Smaller runs used the first one, two or eight CPUs in that order. All fibmalloc builds used the same [headers](src) (SHA-256 prefix `0985c2d1496c`). Fibmalloc and [pinned abcmalloc](https://github.com/rfgplk/abcmalloc/tree/08b137fa36f75c73cf1ff38b4bf1e899bd855aad) used their inline C++ APIs. The runner verified the `malloc` and `free` bindings for all nine external allocators.

<!-- /bench:host -->

The single-threaded driver checks the locking mode at compile time. For abcmalloc the [runner](scripts/bench.py) generates a configuration header that sets `__default_multithread_safe` to `false`. Fibmalloc accepts `-DMICRON_ABC_SINGLE_THREADED` directly.

The full comparison requires the [comparison providers](#comparison-providers) built with `ninja build_vs`, an amd64 host with 16 available logical CPUs and access to user-mode hardware counters through `perf_event_open`. The refresh command runs from the repository root.

```sh
python3 scripts/rebake_benches.py
```

The [script](scripts/rebake_benches.py) rebuilds the drivers and runs the groups, the bitmap probe and the [contention test](benches/results/README.md#many-senders-one-owner) under the guards described above. It sets `GLIBC_TUNABLES=glibc.pthread.rseq=0` for Google TCMalloc's per-CPU caches. Each round uses the same seed across allocators and rotates their order. `--cpu 15 --other-cpu 14` pins the first two workers explicitly. Interrupted runs resume with the `--resume` directory and CPU arguments printed at startup.

The script reuses completed groups from the same day and checks the paired samples, bulk phases and counter coverage before publishing. `--render-only` regenerates reports from saved measurements. `python3 scripts/thread_chart.py` renders only the SVG tables for GitHub light and dark themes.

`python3 tests/snapshot/benchmarks.py` checks worker placement, bulk accounting, provider coverage and table formatting against the saved results.

[Single-thread rounds](benches/results/single.json) - [2-thread rounds](benches/results/workers-2.json) - [8-thread rounds](benches/results/workers-8.json) - [16-thread rounds](benches/results/workers-16.json) - [Serial/bulk rounds](benches/results/serial-bulk.json) - [Freestanding rounds](benches/results/workers-native.json)

##### Testing & validation

All Ninja targets assume the repository root as the working directory. The standalone build and its smoke tests need no systemd session. The larger test and benchmark targets use `scripts/guarded.sh` and require a systemd user session with cgroup v2, `flock`, GCC and binutils. The scripts export pinned inputs under `.build`, fetching missing revisions from GitHub. Comparisons and tests using the original compiler flags also use [abcmalloc](https://github.com/rfgplk/abcmalloc/tree/08b137fa36f75c73cf1ff38b4bf1e899bd855aad). A shared lock serializes compilation, tests and benchmarks. The scope limits resident memory, disables swap for the tests and caps CPU use at two cores. Exit status 75 indicates insufficient host memory and requires a retry after recovery.

| Command | Coverage |
| --- | --- |
| `ninja abi` | Separate C caller, two C++ translation units, weak exports, tree oracles, worker policy fixtures, provisioning, remote free, owner-only repair and hardened profiles |
| `ninja inspect_live` | Live inspection of a stripped PIE through procfs with a cooperating worker pair, with and without Doctor history |
| `ninja check` | Original standalone tests and micron's native configuration matrix with shared-host endurance parameters |
| `ninja soak` | Four long soaks at 65,536,000 operations each, including all ten random seeds and both 16-worker tests |
| `ninja abcmalloc_tests` | Original standalone core, rigor and Doctor target groups. The single-thread soak uses the operation cap |
| `ninja cross` | Original ARMv7 and AArch64 matrix, Fibonacci oracles, slot batches and inspection offsets under QEMU |
| `ninja freestanding` | Static executables using micron startup on amd64, i386, ARMv7 and AArch64, including single-threaded builds and two native amd64 threading runs |
| `ninja bench` | Regular local benchmarks |
| `ninja rebake_benches` | Full comparison suite with regenerated README tables and charts |
| `ninja bench_bitmap` | Bitmap retrieval profiles, stack reports and disassembly |
| `ninja bench_vs` | Matched comparisons with available peers |
| `ninja bench_single`, `ninja bench_single_vs` | Main-thread allocation with and without locking, locally or with the available peers |
| `ninja bench_threads`, `ninja bench_threads_vs` | One- and two-worker traces locally or with the available peers |
| `ninja bench_eight`, `ninja bench_eight_vs` | Eight workers freeing locally and exchanging batches, locally or with the available peers |
| `ninja bench_threads_freestanding` | The same nine traces with native amd64 micron threads and static startup |
| `ninja build_vs` | Library builds for all six local allocator checkouts without benchmark execution |
| `ninja bench_allocations`, `ninja bench_allocations_vs` | Local or comparison allocation profiles |
| `ninja legacy` | All six original benchmark programs against each allocator |
| `ninja growth`, `ninja growth_vs` | Local or comparison first-write measurements through 32 MiB |
| `scripts/guarded.sh --bulk python3 scripts/check.py fib soak_serial_bulk --profile full` | The original 8 GiB, four-million-operation test, with live host-headroom monitoring |

The upstream `core/abcmalloc_leak` intentionally loops forever. The runner records CPU progress and resident pages during a timed observation. The other endurance tests accept their original default settings through `--profile full`. The benchmark sources live in `benches/general` and `benches`.

Micron’s private sheet, buddy and TLSF fixtures require `--def MICRON_MALLOC_IMPL_LEGACY`. The fibmalloc suite covers its own page tree, runs and arena operations.

##### License

Fibmalloc is distributed under the [MIT License](LICENSE). The installed micron headers retain their [Boost Software License](https://github.com/rfgplk/micron.cpp/blob/e9d603dae6c27f52ae223e9c85fdaf2657fd4b0f/LICENSE_1_0.txt).
