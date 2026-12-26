<img align="left" width="300" src="https://github.com/user-attachments/assets/3f659422-32b8-4491-b5de-d8fdd2a930c8" alt="fib_logo"/>

### *fibmalloc*

#### a low-latency, Fibonacci-based memory allocator

<div align="left">

**fibmalloc** is a standalone, header-only C++23 implementation of `malloc` for game engines, servers and compute workers with predictable memory demand. It builds on the *micron* core library and preserves the `abc` C++ API, weak C symbols and worker boot hook of **abcmalloc**. Fibmalloc uses per-worker size-class runs for small objects and a Fibonacci buddy allocator for page-sized grants.

</div>

<br clear="left"/>

[![Linux](https://img.shields.io/badge/Linux-FCC624?logo=linux&logoColor=black)](#)
![Version](https://img.shields.io/badge/version-1.0.0-blue)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![C++23](https://img.shields.io/badge/C++-23-blue.svg)](https://en.cppreference.com/w/cpp/23)

------

#### Comparison

<!-- bench:processor -->

**Intel Core i7-5960X** · **p50 and p99.9 in nanoseconds** · Expand each comparison for [CPU core cycles per pair](#benchmark-results).

<!-- /bench:processor -->

Each pair frees one object and allocates its replacement. **p50** is the median. About one pair in 1,000 takes longer than **p99.9**. Bright green marks the lowest latency in each column. Mixed requests range from 1 to 512 bytes.

The **64 KiB** test requests 65,536 bytes. The **65 MB** and **128 MB** tests request 65,000,000 and 128,000,000 bytes. Both keep one object per worker. The other tests keep 256. Timed pairs touch the first byte. The [allocation tests](tests/snapshot/workers.cpp) write and verify every byte at all three sizes.

##### Single Threaded (with locking)

The main thread runs the test. Fibmalloc and abcmalloc use their thread-safe builds. The other allocators use their standard settings.

<!-- bench:locked -->

At **32 B**, fibmalloc averages **184.7 core cycles** per pair and abcmalloc averages 226.2. Reusing a **128 MB** mapping takes **41 ns** at p50 and **77 ns** at p99.9 with fibmalloc.

![Single Threaded (with locking) · p50 and p99.9 latency in nanoseconds](benches/charts/single.svg)

<details>
<summary>CPU core cycles per pair</summary>

![Single Threaded (with locking) · user-mode CPU core cycles per pair](benches/charts/single-cycles.svg)

[TSC reference cycles, core cycles and memory use](benches/results/single.bbench)

</details>

<!-- /bench:locked -->

##### Single Threaded (locking OFF)

These two allocators support a single-threaded configuration in the [runner](scripts/bench.py). [Fibmalloc](#single-threaded-builds) compiles out its allocator locks. Abcmalloc skips the owner lookup on free but still locks its virtual address tables during growth.

<!-- bench:unlocked -->

For **mixed sizes**, fibmalloc measures **32 ns** at p50 and **108 ns** at p99.9.

![Single Threaded (locking OFF) · p50 and p99.9 latency in nanoseconds](benches/charts/single-no-locks.svg)

<details>
<summary>CPU core cycles per pair</summary>

![Single Threaded (locking OFF) · user-mode CPU core cycles per pair](benches/charts/single-no-locks-cycles.svg)

[TSC reference cycles, core cycles and memory use](benches/results/single.bbench)

</details>

<!-- /bench:unlocked -->

##### Two Worker

Each worker frees its own objects in the **local** tests. In the **cross-thread** tests, the two workers exchange batches and free each other's objects.

<!-- bench:two -->

For **4 KiB cross-thread pairs**, p99.9 is **3,917 ns** with fibmalloc, 33,708 ns with abcmalloc and 16,079 ns with snmalloc.

![Two Worker · p50 and p99.9 latency in nanoseconds](benches/charts/workers-2.svg)

<details>
<summary>CPU core cycles per pair</summary>

![Two Worker · user-mode CPU core cycles per pair](benches/charts/workers-2-cycles.svg)

[TSC reference cycles, core cycles and memory use](benches/results/workers-2.bbench)

</details>

<!-- /bench:two -->

##### 8 Worker

Each worker passes its batch to the next worker in a ring during the cross-thread tests. The eight workers run on distinct logical CPUs under a **shared two-core CPU quota**. Scheduling delays can affect tail latency.

<!-- bench:eight -->

For **32 B cross-thread pairs**, p99.9 is **1,127 ns** with fibmalloc, 19,000 ns with abcmalloc and 1,698 ns with snmalloc.

![8 Worker · p50 and p99.9 latency in nanoseconds](benches/charts/workers-8.svg)

<details>
<summary>CPU core cycles per pair</summary>

![8 Worker · user-mode CPU core cycles per pair](benches/charts/workers-8-cycles.svg)

[TSC reference cycles, core cycles and memory use](benches/results/workers-8.bbench)

</details>

<!-- /bench:eight -->

These are medians over seven rounds. The default fibmalloc worker starts with a 64 KiB window. The [16 MiB build](benches/bench_provision.hpp) provisions 16 MiB per worker and prepares at least 32 slots in every small size class during startup.

[Latency ratios](#latency-ratios) · [CPU and elapsed time](#cpu-and-elapsed-time) · [Startup and memory](#worker-boot-and-first-writes) · [Freestanding results](#freestanding-results) · [Reproduce the results](#reproduce-the-results)

------

#### Features

  - **fixed-stride runs** and per-class free caches for fast reuse of small objects
  - **Fibonacci buddy blocks** for page-sized grants and **dedicated mappings** for huge requests
  - **per-worker arenas** with an owner inbox and bitmap overflow for cross-thread frees
  - **write-prefaulted windows** with startup provisioning by byte budget or size-class demand
  - **guard pages and out-of-band metadata**, with temporal allocation (`launder`), retirement (`retire`) and read-only windows (`freeze_sheet`)
  - **heap inspection** through a read-only ELF descriptor
  - **libc drop-in symbols** alongside the `abc` C++ API and the `__boot_abcmalloc` hook
  - **freestanding support** on amd64, i386, ARMv7 and AArch64

------

##### Using the allocator

For a C++ project, include `<fibmalloc.hpp>` and call `abc::alloc` and `abc::dealloc`. For an existing C or C++ program that calls `malloc` and `free`, link `libfibmalloc`. Both come from the same headers.

##### Installation

###### 1. Get the source

On Linux, install a C++23 compiler (GCC and Clang are the only two supported compilers), GNU binutils, Python 3.12 or newer and Git. The examples use GCC. Install Ninja if you want to run the test targets.

Clone via HTTPS

```sh
git clone --depth=1 --branch release https://github.com/rfgplk/fibmalloc.git
cd fibmalloc
```

or SSH

```sh
git clone --depth=1 --branch release git@github.com:rfgplk/fibmalloc.git
cd fibmalloc
```

###### 2. Build the standalone allocator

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

You can move the entire directory into your project. Keep the `include/micron` tree intact. The installer puts fibmalloc in micron's allocator directory so relative includes and the public header select the same implementation.

To **install elsewhere**, use a dedicated directory. You can skip this step if the default location suits you.

```sh
prefix="$HOME/.local/opt/fibmalloc"
python3 scripts/standalone.py --prefix "$prefix"
```

For an **offline build**, pass the root of an existing micron source tree. This uses the files in that checkout, including local edits.

```sh
python3 scripts/standalone.py --micron ../micron --prefix "$prefix"
```

> [!NOTE]
> Add `--headers-only` to any of these commands to skip the library build. In that case you only need step 3.

###### 3. Try the C++ interface

Save this as `example.cpp`.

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

To leave the host's `malloc` and `free` in place, define `ABCMALLOC_DISABLE`. The explicit `abc::` functions remain available.

```sh
g++ -std=c++23 -O2 -pthread -DABCMALLOC_DISABLE -I"$prefix/include" example.cpp -o example
./example
```

Omit `-DABCMALLOC_DISABLE` to supply the weak C allocation symbols from the header as well. The header-only build needs no `-lfibmalloc` flag. Use the same include tree and configuration for every translation unit that compiles allocator code.

The standalone libraries use initial-exec TLS as required by [glibc for malloc replacements](https://sourceware.org/glibc/manual/latest/html_node/Replacing-malloc.html). If you build your own shared replacement, compile every translation unit containing allocator code with `-ftls-model=initial-exec` and load it at program startup.

> [!WARNING]
> Keep each allocation with its allocator. In explicit mode pair `abc::alloc` with `abc::dealloc` and the host's `malloc` with the host's `free`. Choose one provider for the process when replacing the C functions. fibmalloc and abcmalloc export the same names.

###### 4. Link an existing program

The [included example](tests/smoke/abi/standalone.c) calls the boot hook and exercises zeroed, resized and aligned allocations. Existing applications can keep using `<stdlib.h>` without including a C++ header. Workers initialize on first use. Call `__boot_abcmalloc()` on each worker to do that work during startup.

```sh
gcc -std=c11 -O2 -fno-builtin -c tests/smoke/abi/standalone.c -o caller.o
gcc caller.o -L"$prefix/lib" -lfibmalloc -Wl,-rpath,"$prefix/lib" -o shared
./shared
```

Put the library after the objects that reference it. This example records the absolute library directory in the executable. If you move the installation, update the run path or set `LD_LIBRARY_PATH`.

To link the archive, use the C++ driver for the final link.

```sh
g++ caller.o "$prefix/lib/libfibmalloc.a" -pthread -o linked
./linked
```

You can also try the shared library with a dynamically linked Linux program that uses the standard allocation functions.

```sh
LD_PRELOAD="$prefix/lib/libfibmalloc.so" ./your_program
```

Check any additional allocator entry points your program uses before preloading. In particular, fibmalloc does not provide glibc's `malloc_usable_size`. Leave interposition to the sanitizer when running a heap sanitizer.

###### 5. Check the installation

Both examples exit with status `0` on success. To rebuild the default installation and test both C++ modes and both links with one C object, run

```sh
ninja test_standalone
```

Set `CXX`, `CXXFLAGS` and `AR` to select the compiler, target flags and archiver for the libraries. For a cross build, you can also install only the headers and compile the C++ example with your target compiler.

###### Using fibmalloc with micron

If your project already includes `<micron/cmalloc.hpp>`, put `$prefix/include` first on its include path. To work directly from a fibmalloc checkout, change the include in `example.cpp` to `#include <micron/cmalloc.hpp>` and run the following from the fibmalloc root.

```sh
python3 scripts/prepare.py fib
g++ -std=c++23 -O2 -pthread -I.build/fib -DMICRON_ABCMALLOC_STD=1 example.cpp -o hosted
./hosted
```

The generated `.build/fib` tree refers back to this checkout. Only micron is needed for this step. Edit `src/` and rebuild every translation unit that uses the allocator. For the standalone installation, rerun the installer after editing the headers.

The [ABC compatibility review](COMPATIBILITY.md) for micron 1.11 covers Doctor repair and quarantine, sheet operations, configuration differences and [how to read Fibonacci windows](COMPATIBILITY.md#reading-a-fibmalloc-heap). Leave `ABCMALLOC_DOCTOR_HELP` undefined for ordinary builds. Defining it, even as `0`, enables Doctor. Rescue and history flags alone leave Doctor off. `MICRON_ABC_INSPECT_DETAILS` independently publishes inspection offsets and selects full inbox records.

###### Single-threaded builds

Hosted builds enable thread safety by default. For a program that allocates and frees on just one thread throughout its lifetime, define `MICRON_ABC_SINGLE_THREADED` when compiling every translation unit that includes the allocator, including any startup code. This removes the arena guards, shared mapping and registry locks, and cross-thread free handling. The optional Doctor diagnostics keep a separate ledger lock for signal handling. `FIBMALLOC_WORKERS=1` only changes the inline pool size.

```sh
g++ -std=c++23 -O2 -I.build/fib -DMICRON_ABCMALLOC_STD=1 \
  -DMICRON_ABC_SINGLE_THREADED example.cpp -o single
./single
```

For the standalone C libraries, build a separate installation with `CXXFLAGS=-DMICRON_ABC_SINGLE_THREADED python3 scripts/standalone.py --prefix .build/single`. Keep the default build if another thread, including a library or runtime thread, can call the allocator. Defining both `MICRON_ABC_SINGLE_THREADED` and `MICRON_ABC_MT` is a compile error.

###### Freestanding Linux

Prepare the integration tree above first. On amd64, use micron's startup files and its include tree together.

```sh
g++ -std=c++23 -O2 -static -no-pie -ffreestanding -nostdlib -fno-stack-protector \
  -fno-exceptions -fno-rtti -DMICRON_ABCMALLOC_STD=1 -I.build/fib \
  tests/smoke/abi/freestanding.cpp .build/fib/start/start.s .build/fib/start/start.cpp \
  -lgcc -o freestanding
./freestanding
```

For i386, ARMv7 and AArch64, [the freestanding runner](scripts/freestanding.py) lists the target flags, startup assembly and QEMU commands. Adjust the toolchain paths for your installation. For threaded programs, define `MICRON_ABC_MT=1` for every translation unit, including startup. The amd64 profile already enables it. The [native threading test](tests/smoke/abi/freestanding_threads.cpp) uses micron's `auto_thread`, TLS and barriers. It checks cross-thread frees, retirement, thread exit and arena reuse with both the default inbox and a two-entry inbox.

------

##### Design

Each worker owns an **arena** that manages memory in regions called **windows**.

###### Allocation and lifetime

In the default 64-bit build, the worker chooses how to allocate memory based on the request size.

| Request size | What the worker does |
| --- | --- |
| Below 4 KiB | Takes a slot from a **run**, a block divided into equal-sized slots. |
| 4 KiB through 256 KiB | Takes the smallest Fibonacci block that fits the request. |
| Above 256 KiB | Uses a [dedicated mapping](#dedicated-mappings). The OS supplies pages as the application touches them. |

**Local reuse.** When a freed slot belongs to the most recently allocated size class, the worker can keep it ready for the next request. It checks the size before reuse. It also caches up to 48 slots in each of 25 size classes. When that cache is empty, the worker takes a free slot from a run of the requested size. If none is available, a bitmap identifies the smallest larger class with space. The extra capacity is limited to half the request plus 31 bytes. If no class fits, the worker starts a new run.

**Page allocation.** The worker rounds the number of 4 KiB units up to a Fibonacci number (1, 2, 3, 5, 8, …). A 16 KiB request takes a 20 KiB block. A 64 KiB request takes 21 pages, or 84 KiB. The worker can split a 32 KiB block into 20 KiB and 12 KiB, then merge the two parts when both are free.

**Growth.** Each window initializes run metadata only for its usable pages. As space runs low, the worker prepares the next window in batches. It asks Linux to [prefault pages for writing](https://man7.org/linux/man-pages/man2/madvise.2.html) or writes to each page itself. Allocations can use the window only once all usable pages are ready, so a sudden increase in demand can delay a request.

**Cross-thread frees.** When another thread frees an object, it sends the pointer to the owner's inbox. The pointer queue caches the last observed read position beside the write position. A sender checks the owner's read position again when the queue appears full. If the queue is full, the sender records the free in a bitmap without allocating memory. The owner can reuse the memory once it processes the free. At thread exit, the owner drains pending frees. Later frees may wait until another worker takes over the arena.

**Memory use.** Fibmalloc keeps [metadata](COMPATIBILITY.md#reading-a-fibmalloc-heap) outside the caller's memory. One byte per slot records whether it is in use. `abc::musage()` counts the capacity of published windows and dedicated mappings. Process RSS measures resident memory, including metadata, pages being prepared and any spare window the worker keeps for reuse.

###### Dedicated mappings

The default 64-bit build uses dedicated mappings above 256 KiB. Each arena can keep one freed mapping per power-of-two size bin, up to 128 MiB of capacity per entry. On a cache miss the owner checks for pending cross-thread frees. With only a few pointers queued, it handles one free so a second return to the same bin cannot evict the first mapping before reuse. This cache survives worker exit and is independent of `FIBMALLOC_RETAIN_BYTES_PER_WORKER`. A workload that repeatedly fills several same-bin buffers can therefore pay mapping costs and first-write faults on every cycle. Keeping reusable buffers in the application can avoid that churn.

On 64-bit builds, windows and dedicated mappings share a 256 GiB virtual address reservation. Slices round up to multiples of 2 MiB including the guard, so the reservation holds at most 131,072 single-slice allocations. On 32-bit builds the defaults are 1 GiB and 64 KiB. Set `MICRON_ABC_VA_RESERVE_SIZE` in bytes to a positive multiple of the slice size to change the reservation. Larger reservations also grow the lookup tables. When the reservation cannot supply a range, the allocator can map it separately and update the outside index. Thread-safe builds protect that update with a process-wide lock.

The writable part of a guarded slice and the inaccessible tail typically cost two Linux virtual memory areas. Check `/proc/self/maps` and `/proc/sys/vm/max_map_count` when sizing workloads with many live buffers. The kernel can refuse a mapping or protection change with `ENOMEM` even with physical memory available. Increasing the reservation does not raise this kernel limit.

###### Provisioning a worker

Call `abc::warmup()` on the worker to check readiness before accepting work. It returns `true` once the configured windows and class demand are ready. If claiming an arena or preparing a window fails, it returns `false`. Retry on the same thread once resources are available. Calling it again after success reuses the provisioned arena. The existing `__boot_abcmalloc()` hook performs the same setup and discards the result.

On Linux kernels that support expedited private barriers, fibmalloc registers the barrier when a thread first requests exclusive access for `freeze_sheet` or `relinquish`. That first operation can take longer. On kernels without this support, both sides use hardware fences.

With `FIBMALLOC_BYTES_PER_WORKER` set, the owner maps and write-prefaults enough ordinary windows to cover the configured byte count. The byte count measures mapped capacity. Fibonacci rounding and partially occupied runs affect the live payload that fits in it. On 64-bit targets a full window spans 2 MiB, including its configured guard. The 32-bit window spans 64 KiB. Known class demand can be supplied as counts indexed by granted bytes divided by 32. For example, the following configuration provisions a 16 MiB working set and prepares slots for 1,536 simultaneous 32-byte objects and 512 simultaneous 64-byte objects per worker.

```cpp
#define FIBMALLOC_WORKERS 8
#define FIBMALLOC_BYTES_PER_WORKER (16u << 20)
#define FIBMALLOC_CLASS_DEMAND {0, 1536, 512}
#include <fibmalloc.hpp>
```

`FIBMALLOC_WORKERS` sizes the inline worker pool. Additional concurrent workers use overflow shards. An x86-64 worker with neither a byte budget nor class counts starts by write-prefaulting every usable page of a 64 KiB window. Later windows grow through 256 KiB and 1 MiB to 2 MiB. A byte budget or any positive class count selects 2 MiB windows immediately on x86-64. On AArch64 the first window accommodates micron’s 64 KiB system-page setting. Allocations beyond the working set can synchronously complete an extension. Dedicated huge allocations use demand-paged mappings. A caller that needs predictable first-write latency for one of those allocations should touch its working set during initialization.

###### Tuning worker reuse

| Compile-time setting | Default | Effect |
| --- | --- | --- |
| `FIBMALLOC_RETAIN_BYTES_PER_WORKER` | 24 MiB on amd64, zero elsewhere | Lets an ordinary cache-enabled worker keep additional full windows that it actually needed. Set to `0` to release extra windows when they become idle. |
| `FIBMALLOC_BITMAP_REUSE` | `1` | Use a bitmap to find a larger compatible run on a small allocation miss. Set to `0` to skip this search. Explicit class demand, tier limits and builds without the fast cache skip it automatically. |
| `FIBMALLOC_RUN_BATCH` | `0` | Set to `1` to replace each small-class slot cache with a bitmap covering up to 64 slots in one run. |
| `FIBMALLOC_SUBTREE_RECLAIM` | `0` | Set to `1` to let a large rank request reclaim an empty Fibonacci subtree when a live or protected run prevents reclaiming the whole window. |
| `FIBMALLOC_RUN_HINT_COUNT` | `256` | Sets the number of direct-mapped page-to-run hints per worker. Use a positive power of two. The tested value `1024` costs 12 KiB extra per amd64 shard and reduces collisions on randomized frees. |
| `FIBMALLOC_INBOX_SIZE` | `512` or `64` | Remote frees per worker before overflow. Use a power of two of at least 2. The default 64-bit threaded build stores 512 pointers. 32-bit builds and builds with sized scrubbing, Doctor or detailed inspection store 64 full records by default. |

The retention budget rounds down to full windows and applies only to extra published capacity above the ordinary high-water threshold. The amd64 default permits twelve extra 2 MiB windows. Each guarded window has 511 usable 4 KiB pages. Provisioning, the single spare, metadata and the application's live working set have separate costs. A sleeping worker keeps its cache. At normal worker exit the shard releases the spare and eligible extra backing. Queued or live grants, frozen windows, temporal or quarantined runs and explicitly provisioned classes retain their protections.

On AArch64, workloads that repeatedly grow and shrink can test `-DFIBMALLOC_RETAIN_BYTES_PER_WORKER=25165824u` for the amd64 budget. Retaining those windows can reduce repeated prefaulting and raise resident memory across the worker pool. Compare first-write faults, latency and peak RSS at the expected worker count.

To enable run batches, subtree reclamation and a wider hint table, compile with `-DFIBMALLOC_RUN_BATCH=1 -DFIBMALLOC_SUBTREE_RECLAIM=1 -DFIBMALLOC_RUN_HINT_COUNT=1024`. This uses the architecture's default retention budget. To select the tested 32 MiB configuration, also pass `-DFIBMALLOC_RETAIN_BYTES_PER_WORKER=33554432u`. Apply the same definitions to all translation units containing inline allocator code.

------

##### API

The `abc` C++ interface uses *micron*’s `byte` and `usize` types. A `micron::__chunk<byte>` holds an allocation pointer in `ptr` and its usable capacity in bytes in `len`. [C++ header](src/malloc.hpp) · [C exports](src/malloc-c.hpp)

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

Pass a power-of-two alignment to the aligned allocation functions. `abc::aligned_alloc` also requires the size to be a multiple of the alignment. Release its result with `abc::aligned_free`. Pass the original alignment to `abc::aligned_dealloc` when releasing a chunk from `abc::aligned_balloc`.

`freeze` and `freeze_sheet` protect the entire backing window, including neighboring allocations. `relinquish` invalidates every grant in the window. If `realloc` fails for a nonzero size, the original allocation remains live.

The weak C exports are `malloc`, `calloc`, `realloc`, `free`, `aligned_alloc`, `posix_memalign`, `memalign`, `valloc` and `pvalloc`. C callers release the returned pointers with `free`, including those from the aligned variants.

Hosted C allocation failures set `errno` to `ENOMEM`. Invalid alignments for `aligned_alloc` and `memalign` set `EINVAL`. `posix_memalign` returns the error number directly. Successful zero-size calls to `malloc`, `calloc` and `realloc(NULL, 0)` return distinct pointers that can be freed. For a live pointer, `realloc(p, 0)` frees it and returns null. The C++ calls `abc::alloc(0)` and `abc::calloc` with a zero argument return null.

##### Benchmarks

[Latency ratios against each allocator](#latency-ratios) · [CPU and elapsed time](#cpu-and-elapsed-time) · [Worker boot and first writes](#worker-boot-and-first-writes)

[Install fibmalloc](INSTALL) or work directly from a checkout. The two Python runners use the same workloads, CPU selection and output formats. Regular local runs use fibmalloc and the pinned micron headers. The optional legacy programs also use bbench headers from the pinned abcmalloc export. The comparison runner adds pinned abcmalloc and external allocators. Both work without Duck.

```sh
python3 scripts/run_benches.py --list
python3 scripts/run_vs.py --list

scripts/guarded.sh python3 scripts/run_benches.py --quick
scripts/guarded.sh python3 scripts/run_benches.py tree tiny32 page4k
scripts/guarded.sh --small python3 scripts/run_vs.py single --allocator abc --save single-comparison
scripts/guarded.sh --small python3 scripts/run_vs.py threads --workers 2 --allocator abc --save worker-comparison
scripts/guarded.sh --small python3 scripts/run_vs.py threads --workers 8 --allocator abc --save eight-comparison
scripts/guarded.sh --small python3 scripts/run_vs.py threads --freestanding --allocator abc --save native-comparison
scripts/guarded.sh python3 scripts/run_vs.py tiny32 page4k --allocator abc --allocator rpmalloc
scripts/guarded.sh python3 scripts/run_vs.py --quick allocations --case 32 --case 4096 --save small-pages
scripts/guarded.sh python3 scripts/run_vs.py --no-build allocations --quick --json --output logs/short.jsonl
```

With no names, the runners cover the regular groups below. Use `--quick` to try the workflow with 2,000 warm samples, one repeat, one allocation block and a 1 MiB burst budget. Use full runs on a quiet machine for timing comparisons. The guard serializes runs, limits CPU and memory and can return 75 if the host is busy.

| Group | Measurements |
| --- | --- |
| `tree` | Local Fibonacci tree initialization, split/coalesce and fill/drain |
| `workloads` or individual trace names | Warm p50, p99 and p99.9 in reference ticks, elapsed ns/sample, peak and retained RSS, separate startup and warmup. Use `--pairs`, `--samples`, `--first-seed` or `--hpc` for the 16 MiB worker. |
| `single` (opt-in) | Runs on the main thread with locking enabled and disabled. Select `solo-32`, `solo-mixed`, `solo-4k`, `solo-64k`, `solo-65m` or `solo-128m` with `--thread-trace`. |
| `threads` (opt-in) | Use `--workers 2` or `--workers 8` for local frees and cross-thread swaps. Without a count, it runs the original one- and two-worker traces. Each worker needs a distinct logical CPU. `--cpu` and `--other-cpu` select the first two. The runner prefers separate cores for the rest. |
| `allocations` | Per-size allocation, free and round-trip latency, first writes, fragmented refill and fresh fill. Use repeatable `--case`, `--blocks`, `--budget-mib` and `--resume`. |
| `growth` | First writes to 1,024 live 32 KiB grants, split into the first 8 MiB and next 24 MiB. Use `--repeats`. |
| `legacy` (opt-in) | Four original allocator programs locally. Comparison mode also runs both original pathways programs with their fixed system libraries. |

Use `--list` to see the traces for each worker count. Repeat `--thread-trace` to restrict the run. The sample count must divide evenly among workers. Use `--large-samples` to cap the sample count for 65 MB and 128 MB. The comparison uses 4,096 pairs per size. Add `--include-hpc` to run the default and 16 MiB configurations together.

The `bench_single`, `bench_threads` and `bench_eight` Ninja targets and their variants use `scripts/guarded.sh --small`. This profile limits the job to 768 MiB. It starts or resumes with 2 GiB available on the host, pauses below 1,792 MiB and stops below 1,536 MiB. Repeat any timing run interrupted by a pause.

On amd64, `threads --freestanding` links the driver with micron startup and uses `micron::auto_thread`, TLS and `micron::barrier`. The runner checks the ELF file for a dynamic loader and shared dependencies. The same loop, counters, sample sizes and output tables work in both modes. Keep these runs separate because barrier and thread costs differ. For a freestanding comparison use `--allocator abc` or pass a static build of the same driver with `--exe`. Preloaded libraries require the hosted driver.

###### Profiling small allocations

The [bitmap probe](benches/fib_bitmap.cpp) compares small allocations with the larger-class search enabled and disabled. It returns slots directly to their runs between batches so the next allocation has to consult the run bitmap. The 32-byte case spans both bitmap words. The mixed cases cover 16 classes. The fallback case starts with a 160-byte run and requests 128 bytes.

<!-- bench:bitmap -->

The [hardware counters](benches/hardware_counters.hpp) measured **user-mode CPU core cycles per allocation** on logical CPU 15. These [medians](benches/results/bitmap.bbench) cover 7 runs per setting of `FIBMALLOC_BITMAP_REUSE`. Each run averages cycles over allocation batches and excludes frees.

| Workload | Search on (default) | Search off |
| --- | ---: | ---: |
| 32 B | 31.84 | 32.10 |
| Mixed, 112 allocations | 32.34 | 33.58 |
| 128 B with a 160 B run available | 52.13 | 42.21 |
| Mixed, 512 allocations | 44.62 | 45.80 |

<!-- /bench:bitmap -->

Run `ninja bench_bitmap` on Linux with access to user-space hardware performance counters. Set `ABCMALLOC_BENCH_CPU` to pin the probe. The compiler stack reports and disassembly are in `bin/bitmap/`.

###### Comparison providers

The default source root is `/code/Git`. Set `FIBMALLOC_DEPS` to another directory with the same checkout names. The runner exports each selected Git HEAD to `bin/external/` and builds there. It leaves local edits in those repositories alone. To prepare the libraries ahead of a run, use `scripts/guarded.sh python3 scripts/build_vs.py` with optional allocator names.

| `--allocator` | Source or dependency |
| --- | --- |
| `abc` | Pinned abcmalloc from `../abcmalloc` or GitHub |
| `jemalloc` | Local jemalloc, Autoconf and Make |
| `mimalloc`, `snmalloc` | Local checkouts, CMake and Ninja |
| `rpmalloc` | Local rpmalloc and a C compiler |
| `tcmalloc` | Local Google TCMalloc, CMake 3.24+, Ninja and pinned Abseil. Set `ABSEIL_SOURCE_DIR` to an unpacked Abseil tree for offline builds. |
| `libumem` | Local libumem malloc interposer, Autoconf and Make. Missing Automake and Libtool are downloaded from GNU, checksum-verified and built under `bin/external/tools`. |
| `glibc`, `gperftools`, `tbbmalloc` | System libc, gperftools TCMalloc and the oneTBB malloc proxy |

Repeat `--allocator` to restrict the comparison. For custom warm workload builds, pass `--exe NAME PATH` once per extra `fib_workloads` binary. The default run announces missing optional providers on stderr. Requesting an unavailable provider explicitly fails. Every peer runs in a fresh process. For external libraries the runner checks the dynamic loader's bindings for the calls in that driver and records the library path and SHA-256. A missing or misbound symbol fails the comparison. The regular micron builds use the allocator API directly, with separate C entry-point traces `c-small` and `posix4k`.

Each matched block rotates provider order. Warm runs that include abcmalloc save paired observations and bootstrap bounds under `logs/vs/`. The `single` group writes separate reports for locking on and off, such as `single-default.json` and `single-default-no-locks.json`. Growth runs save `growth.csv` and `growth.json` under `logs/local/` or `logs/vs/`. The raw allocation capture lives in `logs/local/allocation-profile.json` or `logs/vs/allocation-profile.json`. Set `--capture PATH` to keep multiple experiments. The allocation-profile chart generator requires NumPy and Matplotlib. The comparison charts use only the Python standard library.

```sh
python3 scripts/allocation_analysis.py logs/vs/allocation-profile.json --charts logs/vs/charts
```

###### Optional Duck builds

**Duck is optional and is not supplied by default.** Its source lives in [`micron.cpp/tools/src`](https://github.com/rfgplk/micron.cpp/tree/365ab8b452939a9e04c5a804eca9885c61e275dd/tools/src). Follow the build instructions in micron.cpp and put `duck` on your PATH. Add `--duck` to either Python runner to build selected drivers with the matching manifest. The `single` group and `--freestanding` use the runner’s compiler commands directly. External allocator libraries still use their own build tools.

```sh
scripts/guarded.sh python3 scripts/run_benches.py --duck --quick tiny32
scripts/guarded.sh python3 scripts/run_vs.py --duck --quick page4k --allocator abc
```

To build the complete driver sets directly from the repository root, prepare the corresponding include trees first. The comparison build requires both trees.

```sh
python3 scripts/prepare.py fib
scripts/guarded.sh duck batch duckfiles/benches.duck
python3 scripts/prepare.py abc
scripts/guarded.sh duck batch duckfiles/benches_vs.duck
```

Use `duck splat duckfiles/benches.duck` to inspect the compiler commands. [duckfiles/test.duck](duckfiles/test.duck) and the tier manifests under `tests/` provide compile-only coverage. Use the Ninja targets below for execution and grading, including the intentional faults and leak observation.

##### Benchmark results

The [driver](benches/fib_threads.cpp) fills 256 slots per worker and runs 8,192 warmup pairs per worker for sizes through 64 KiB. It measures 1,000,000 pairs on the main thread or splits 65,536 pairs evenly among two or eight workers. Each pair checks the old object's first byte, frees the object, allocates a replacement and writes its first byte.

For **65 MB** and **128 MB**, each worker fills one slot and runs 32 warmup pairs. The process measures 4,096 pairs per size. Cross-thread workers exchange one pointer at each barrier. Fibmalloc can reuse one [dedicated mapping](#dedicated-mappings) per size bin. A warm pair can therefore avoid both a system call and a page fault. With 4,096 samples, the fifth slowest pair determines p99.9.

The [timer](benches/bench_common.hpp) uses fenced `RDTSC` reads around each pair. The **TSC reference cycles** in the [raw results](benches/results/README.md) measure elapsed time at a fixed reference rate.

The [hardware counters](benches/hardware_counters.hpp) count **user-mode CPU core cycles** on each worker during the measured loop. The driver scales each count by the time the event was enabled divided by the time it ran, sums the workers' counts and divides by the number of pairs. These averages include timestamps, histogram updates, barrier work and the final drain for the micron allocators. External allocators manage their own pending frees. The charts show the median of seven process averages. The [bitmap probe](#profiling-small-allocations) measures allocation separately.

The driver merges each process's latency histograms before computing p50 and p99.9. The charts show the median of each percentile over seven processes. The runner converts ticks to nanoseconds using the median of five measurements against `CLOCK_MONOTONIC_RAW` and rounds to the nearest nanosecond for display. For latencies above 65,535 ticks (about 22 µs here), the histogram reports the upper edge of each bin. The per-pair timers exclude batch barriers and the final drain of cross-thread frees.

###### Latency ratios

Each cell gives **p50 / p99.9** for default fibmalloc divided by the peer in that row. **0.80×** means fibmalloc took 20% less time, **1.00×** means equal time and **1.20×** means 20% more. Each ratio is the median of seven ratios computed within rounds that used the same seed. Dividing the rounded times in the [comparison](#comparison) can give a different result.

<!-- bench:ratios -->

<details open>
<summary>Single Threaded (with locking)</summary>

| Peer | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 | 64 KiB<br>p50 / p99.9 | 65 MB<br>p50 / p99.9 | 128 MB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.00× / 0.88× | 0.74× / 0.69× | 0.82× / 0.76× | 0.98× / 0.99× | 1.02× / 1.03× | 0.98× / 0.96× |
| abcmalloc | 0.71× / 0.58× | 0.67× / 0.56× | 0.66× / 0.78× | 0.73× / 0.77× | 0.011× / 0.000052× | 0.011× / 0.000063× |
| gperftools TCMalloc | 1.12× / 1.21× | 1.25× / 0.98× | 1.17× / 1.00× | 1.34× / 1.25× | 0.27× / 0.017× | 0.26× / 0.013× |
| Google TCMalloc | 0.91× / 0.71× | 1.03× / 0.51× | 1.08× / 0.074× | 1.23× / 0.21× | 0.029× / 0.0076× | 0.028× / 0.0060× |
| snmalloc | 1.25× / 0.98× | 1.17× / 0.52× | 1.00× / 1.15× | 1.23× / 1.28× | 0.0036× / 0.000070× | 0.0018× / 0.00022× |
| rpmalloc | 1.12× / 1.44× | 1.29× / 1.08× | 1.19× / 0.54× | 1.55× / 1.28× | 0.28× / 0.46× | 0.26× / 0.36× |
| jemalloc | 1.11× / 0.40× | 1.25× / 0.20× | 1.24× / 0.68× | 0.13× / 0.22× | 0.0070× / 0.00013× | 0.0068× / 0.000087× |
| mimalloc | 0.77× / 0.78× | 1.30× / 0.72× | 0.63× / 0.82× | 0.88× / 1.03× | 0.010× / 0.0021× | 0.0055× / 0.000065× |
| glibc | 1.15× / 1.19× | 1.25× / 0.64× | 0.93× / 0.96× | 1.07× / 1.17× | 0.0048× / 0.000045× | 0.0048× / 0.00011× |
| oneTBB | 0.57× / 0.60× | 0.56× / 0.49× | 0.50× / 0.48× | 0.60× / 0.81× | 0.22× / 0.036× | 0.0028× / 0.000066× |
| libumem | 0.55× / 0.57× | 0.59× / 0.69× | 0.70× / 0.68× | 0.18× / 0.42× | 0.0041× / 0.000066× | 0.0037× / 0.00014× |

</details>

<details>
<summary>Single Threaded (locking OFF)</summary>

| Peer | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 | 64 KiB<br>p50 / p99.9 | 65 MB<br>p50 / p99.9 | 128 MB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.04× / 0.92× | 0.74× / 0.70× | 0.85× / 0.95× | 1.00× / 0.99× | 1.03× / 0.96× | 1.03× / 1.04× |
| abcmalloc | 0.84× / 0.93× | 0.73× / 0.70× | 0.68× / 0.81× | 0.76× / 0.75× | 0.0094× / 0.000028× | 0.0095× / 0.00012× |

</details>

<details>
<summary>Two Worker</summary>

**Local frees**

| Peer | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 | 64 KiB<br>p50 / p99.9 | 65 MB<br>p50 / p99.9 | 128 MB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.03× / 1.02× | 0.77× / 0.83× | 0.82× / 0.90× | 1.00× / 1.03× | 0.98× / 0.91× | 1.00× / 1.17× |
| abcmalloc | 0.70× / 0.80× | 0.66× / 0.80× | 0.68× / 0.64× | 0.82× / 0.78× | 0.012× / 0.000034× | 0.012× / 0.000077× |
| gperftools TCMalloc | 1.07× / 0.95× | 1.28× / 0.30× | 1.26× / 1.11× | 1.61× / 1.61× | 0.27× / 0.014× | 0.25× / 0.0091× |
| Google TCMalloc | 0.88× / 0.92× | 1.03× / 0.46× | 1.13× / 0.12× | 1.31× / 0.19× | 0.028× / 0.0015× | 0.029× / 0.0010× |
| snmalloc | 1.20× / 1.11× | 1.17× / 0.80× | 1.05× / 1.57× | 1.35× / 1.29× | 0.0032× / 0.000043× | 0.0017× / 0.00011× |
| rpmalloc | 1.11× / 1.76× | 1.28× / 1.22× | 1.25× / 0.81× | 1.62× / 1.29× | 0.045× / 0.058× | 0.22× / 0.059× |
| jemalloc | 1.07× / 0.42× | 1.28× / 0.32× | 1.29× / 0.94× | 0.13× / 0.19× | 0.0066× / 0.00016× | 0.0046× / 0.00015× |
| mimalloc | 0.75× / 0.77× | 1.28× / 0.85× | 0.64× / 1.06× | 0.87× / 1.32× | 0.0098× / 0.00060× | 0.0058× / 0.00062× |
| glibc | 1.11× / 1.27× | 1.28× / 0.97× | 0.70× / 0.94× | 0.83× / 1.18× | 0.0041× / 0.000041× | 0.0032× / 0.00010× |
| oneTBB | 0.57× / 0.74× | 0.60× / 0.55× | 0.53× / 0.76× | 0.65× / 0.14× | 0.22× / 0.033× | 0.0028× / 0.000041× |
| libumem | 0.54× / 0.62× | 0.56× / 0.32× | 0.73× / 0.71× | 0.19× / 0.45× | 0.0037× / 0.000029× | 0.0033× / 0.000044× |

**Cross-thread frees**

| Peer | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 | 64 KiB<br>p50 / p99.9 | 65 MB<br>p50 / p99.9 | 128 MB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.02× / 0.95× | 0.94× / 0.92× | 1.03× / 6.22× | 1.11× / 16.03× | 0.99× / 0.93× | 0.99× / 1.06× |
| abcmalloc | 0.87× / 0.032× | 1.00× / 0.022× | 0.94× / 0.12× | 0.12× / 0.094× | 0.036× / 0.072× | 0.035× / 0.044× |
| gperftools TCMalloc | 1.64× / 1.47× | 1.20× / 0.53× | 1.82× / 17.06× | 2.15× / 45.09× | 0.51× / 1.56× | 0.46× / 1.12× |
| Google TCMalloc | 1.32× / 0.94× | 1.28× / 0.51× | 1.44× / 0.83× | 1.68× / 6.13× | 0.077× / 0.68× | 0.066× / 0.66× |
| snmalloc | 1.65× / 0.69× | 0.93× / 0.12× | 0.59× / 0.24× | 0.40× / 2.90× | 0.012× / 0.049× | 0.0067× / 0.021× |
| rpmalloc | 1.70× / 1.59× | 1.04× / 1.11× | 1.33× / 0.30× | 1.47× / 1.38× | 0.66× / 20.92× | 0.65× / 8.80× |
| jemalloc | 1.64× / 0.74× | 1.30× / 0.24× | 1.81× / 16.25× | 0.15× / 4.47× | 0.014× / 0.090× | 0.013× / 0.058× |
| mimalloc | 1.26× / 0.20× | 0.82× / 0.25× | 1.03× / 0.32× | 1.15× / 0.79× | 0.0073× / 0.0069× | 0.0039× / 0.0044× |
| glibc | 1.70× / 1.90× | 1.20× / 0.39× | 0.050× / 0.023× | 0.089× / 0.094× | 0.010× / 0.082× | 0.0081× / 0.023× |
| oneTBB | 0.72× / 0.30× | 0.59× / 0.31× | 0.27× / 0.96× | 0.93× / 16.56× | 0.50× / 4.17× | 0.0049× / 0.012× |
| libumem | 0.83× / 0.82× | 0.85× / 0.13× | 1.03× / 7.07× | 0.41× / 9.92× | 0.0053× / 0.014× | 0.0059× / 0.016× |

</details>

<details>
<summary>8 Worker</summary>

**Local frees**

| Peer | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 | 64 KiB<br>p50 / p99.9 | 65 MB<br>p50 / p99.9 | 128 MB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.00× / 0.99× | 0.88× / 0.90× | 0.81× / 0.80× | 1.00× / 1.02× | 0.98× / 1.00× | 0.98× / 1.00× |
| abcmalloc | 0.70× / 0.92× | 0.64× / 0.96× | 0.68× / 0.82× | 0.80× / 0.90× | 0.011× / 0.000094× | 0.011× / 0.000082× |
| gperftools TCMalloc | 1.07× / 0.85× | 1.20× / 0.38× | 1.22× / 1.16× | 1.56× / 1.42× | 0.26× / 0.0035× | 0.26× / 0.046× |
| Google TCMalloc | 0.88× / 1.08× | 1.03× / 0.74× | 1.13× / 0.24× | 1.31× / 0.25× | 0.027× / 0.00067× | 0.028× / 0.00075× |
| snmalloc | 1.20× / 1.00× | 1.12× / 0.98× | 1.02× / 1.13× | 1.31× / 1.34× | 0.0025× / 0.00039× | 0.0016× / 0.00027× |
| rpmalloc | 1.11× / 2.05× | 1.24× / 1.08× | 1.22× / 1.18× | 1.64× / 1.35× | 0.25× / 0.26× | 0.26× / 0.15× |
| jemalloc | 1.07× / 0.88× | 1.24× / 0.52× | 1.26× / 1.13× | 0.13× / 0.25× | 0.0029× / 0.00030× | 0.0031× / 0.00016× |
| mimalloc | 0.75× / 0.93× | 1.20× / 1.00× | 0.64× / 0.96× | 0.84× / 1.21× | 0.0094× / 0.037× | 0.0055× / 0.00049× |
| glibc | 1.11× / 0.99× | 1.24× / 1.04× | 0.68× / 1.01× | 0.82× / 1.17× | 0.0043× / 0.00010× | 0.0030× / 0.000096× |
| oneTBB | 0.57× / 0.73× | 0.57× / 0.85× | 0.52× / 0.79× | 0.63× / 0.19× | 0.22× / 0.11× | 0.0029× / 0.000078× |
| libumem | 0.55× / 0.84× | 0.56× / 0.42× | 0.71× / 1.07× | 0.18× / 0.61× | 0.0038× / 0.000082× | 0.0037× / 0.000081× |

**Cross-thread frees**

| Peer | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 | 64 KiB<br>p50 / p99.9 | 65 MB<br>p50 / p99.9 | 128 MB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.00× / 0.92× | 0.94× / 0.88× | 1.02× / 2.09× | 1.05× / 3.38× | 0.99× / 0.99× | 0.98× / 0.77× |
| abcmalloc | 0.85× / 0.061× | 0.93× / 0.049× | 1.29× / 0.057× | 0.13× / 0.033× | 0.14× / 0.13× | 0.14× / 0.096× |
| gperftools TCMalloc | 1.64× / 1.75× | 1.16× / 0.44× | 1.82× / 5.40× | 1.80× / 74.44× | 0.74× / 4.01× | 0.74× / 0.22× |
| Google TCMalloc | 1.29× / 0.80× | 1.15× / 0.73× | 1.72× / 0.70× | 1.71× / 9.48× | 0.17× / 0.080× | 0.17× / 0.12× |
| snmalloc | 1.64× / 0.69× | 0.99× / 0.15× | 0.80× / 0.15× | 0.59× / 3.39× | 0.058× / 0.37× | 0.038× / 0.20× |
| rpmalloc | 1.62× / 0.98× | 1.07× / 1.35× | 1.64× / 0.14× | 1.41× / 1.50× | 0.95× / 15.91× | 0.97× / 8.11× |
| jemalloc | 1.61× / 1.07× | 1.19× / 0.19× | 1.80× / 1.43× | 0.24× / 4.30× | 0.068× / 0.39× | 0.064× / 0.55× |
| mimalloc | 1.29× / 0.35× | 0.69× / 0.34× | 1.41× / 0.13× | 1.46× / 1.12× | 0.048× / 0.0036× | 0.030× / 0.0076× |
| glibc | 1.67× / 1.61× | 1.05× / 1.33× | 0.094× / 0.022× | 0.15× / 0.26× | 0.054× / 0.061× | 0.054× / 0.087× |
| oneTBB | 0.76× / 0.30× | 0.59× / 0.38× | 0.74× / 1.90× | 1.00× / 9.97× | 0.85× / 0.037× | 0.040× / 0.036× |
| libumem | 0.82× / 1.00× | 0.83× / 0.11× | 1.41× / 3.14× | 0.62× / 20.82× | 0.047× / 0.059× | 0.046× / 0.047× |

</details>

<details>
<summary>Freestanding results</summary>

**Local frees**

| Peer | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 | 64 KiB<br>p50 / p99.9 | 65 MB<br>p50 / p99.9 | 128 MB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| abcmalloc | 0.69× / 0.64× | 0.62× / 0.71× | 0.65× / 0.61× | 0.73× / 0.79× | 0.012× / 0.000037× | 0.013× / 0.000024× |

**Cross-thread frees**

| Peer | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 | 64 KiB<br>p50 / p99.9 | 65 MB<br>p50 / p99.9 | 128 MB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| abcmalloc | 0.77× / 0.054× | 0.95× / 0.037× | 0.98× / 0.020× | 0.12× / 0.024× | 0.13× / 0.19× | 0.13× / 0.11× |

</details>

<!-- /bench:ratios -->

###### CPU and elapsed time

Each group shows **CPU / elapsed time** in nanoseconds per pair, followed by the [paired ratios](#latency-ratios) for the same two metrics. CPU time adds the workers' CPU times. Elapsed time runs from the first worker's start to the last worker's finish and includes time spent off CPU. Both cover batch exchanges and the final drain. The shared host and two-core quota particularly affected waits at the barriers. The worker runs fall below the [runner's](scripts/bench.py) one-million-pair threshold for performance claims.

<!-- bench:timing -->

<details>
<summary>Single Threaded (with locking)</summary>

| Allocator | 32 B | Mixed | 4 KiB | 64 KiB | 65 MB | 128 MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 46.7 / 88.0 | 56.2 / 76.3 | 59.5 / 67.6 | 78.5 / 97.1 | 69.2 / 63.9 | 67.7 / 62.9 |
| fibmalloc, 16 MiB | 46.0 / 86.6 | 69.2 / 77.8 | 69.0 / 84.9 | 79.8 / 90.7 | 67.6 / 62.1 | 70.3 / 65.2 |
| abcmalloc | 57.3 / 81.4 | 72.0 / 90.1 | 82.9 / 93.2 | 100.7 / 127.9 | 12,361.1 / 20,433.6 | 12,822.3 / 16,336.1 |
| gperftools TCMalloc | 42.5 / 57.8 | 47.9 / 86.5 | 52.1 / 67.8 | 62.0 / 72.5 | 234.6 / 249.8 | 258.8 / 255.4 |
| Google TCMalloc | 49.5 / 79.8 | 57.4 / 83.3 | 61.2 / 88.6 | 102.2 / 139.7 | 1,522.4 / 2,855.3 | 1,541.1 / 3,711.1 |
| snmalloc | 40.0 / 46.6 | 51.4 / 70.7 | 59.6 / 78.8 | 67.1 / 74.9 | 11,883.6 / 19,129.3 | 22,186.1 / 25,580.3 |
| rpmalloc | 42.6 / 51.4 | 48.4 / 59.7 | 53.2 / 83.3 | 59.9 / 76.9 | 176.3 / 170.8 | 178.3 / 174.1 |
| jemalloc | 43.3 / 80.0 | 49.5 / 65.4 | 56.5 / 62.3 | 508.2 / 562.3 | 6,403.2 / 9,797.2 | 6,623.7 / 9,436.2 |
| mimalloc | 55.1 / 88.6 | 48.9 / 69.1 | 84.1 / 104.0 | 85.1 / 113.6 | 4,276.7 / 6,223.3 | 7,685.1 / 11,760.5 |
| glibc | 41.7 / 52.0 | 48.4 / 68.2 | 61.2 / 92.0 | 72.8 / 94.8 | 9,235.0 / 18,277.7 | 9,188.1 / 12,096.5 |
| oneTBB | 66.8 / 99.1 | 84.8 / 104.2 | 108.5 / 139.6 | 119.3 / 137.0 | 259.2 / 257.6 | 15,360.3 / 20,357.5 |
| libumem | 70.1 / 96.5 | 78.8 / 102.0 | 77.0 / 111.8 | 354.5 / 374.6 | 10,810.4 / 15,637.7 | 11,495.6 / 13,591.5 |

**CPU / elapsed time relative to each peer**

| Peer | 32 B | Mixed | 4 KiB | 64 KiB | 65 MB | 128 MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.00× / 1.11× | 0.81× / 0.87× | 0.87× / 0.87× | 0.97× / 0.99× | 1.02× / 1.04× | 0.95× / 0.97× |
| abcmalloc | 0.80× / 0.80× | 0.78× / 0.76× | 0.72× / 0.71× | 0.77× / 0.74× | 0.0057× / 0.0031× | 0.0053× / 0.0038× |
| gperftools TCMalloc | 1.09× / 1.52× | 1.17× / 0.99× | 1.15× / 1.02× | 1.26× / 1.28× | 0.30× / 0.27× | 0.26× / 0.25× |
| Google TCMalloc | 0.94× / 1.36× | 0.98× / 0.91× | 0.97× / 0.83× | 0.77× / 0.62× | 0.046× / 0.024× | 0.044× / 0.017× |
| snmalloc | 1.16× / 1.72× | 1.09× / 0.88× | 1.00× / 0.92× | 1.16× / 1.21× | 0.0059× / 0.0045× | 0.0030× / 0.0026× |
| rpmalloc | 1.07× / 1.73× | 1.16× / 1.03× | 1.12× / 0.79× | 1.32× / 1.10× | 0.40× / 0.38× | 0.37× / 0.35× |
| jemalloc | 1.08× / 1.02× | 1.14× / 1.09× | 1.06× / 1.09× | 0.16× / 0.16× | 0.011× / 0.0087× | 0.010× / 0.0069× |
| mimalloc | 0.85× / 1.01× | 1.15× / 1.01× | 0.71× / 0.65× | 0.94× / 0.77× | 0.016× / 0.013× | 0.0088× / 0.0053× |
| glibc | 1.12× / 1.83× | 1.15× / 0.99× | 0.97× / 0.74× | 1.08× / 1.04× | 0.0074× / 0.0036× | 0.0073× / 0.0054× |
| oneTBB | 0.69× / 1.00× | 0.67× / 0.65× | 0.55× / 0.51× | 0.66× / 0.66× | 0.27× / 0.25× | 0.0044× / 0.0032× |
| libumem | 0.66× / 1.03× | 0.71× / 0.76× | 0.77× / 0.60× | 0.22× / 0.25× | 0.0064× / 0.0043× | 0.0058× / 0.0045× |

</details>

<details>
<summary>Single Threaded (locking OFF)</summary>

| Allocator | 32 B | Mixed | 4 KiB | 64 KiB | 65 MB | 128 MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 43.4 / 50.9 | 53.4 / 72.5 | 56.5 / 84.5 | 74.4 / 87.0 | 60.6 / 55.6 | 60.8 / 56.2 |
| fibmalloc, 16 MiB | 42.2 / 70.9 | 64.0 / 85.4 | 63.1 / 77.1 | 73.2 / 83.0 | 60.1 / 54.2 | 60.1 / 53.6 |
| abcmalloc | 50.3 / 75.8 | 65.4 / 93.0 | 76.9 / 86.9 | 95.1 / 112.5 | 12,240.1 / 17,487.2 | 12,525.9 / 15,454.1 |

**CPU / elapsed time relative to each peer**

| Peer | 32 B | Mixed | 4 KiB | 64 KiB | 65 MB | 128 MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.03× / 0.97× | 0.84× / 0.85× | 0.90× / 0.89× | 1.01× / 1.04× | 1.01× / 1.04× | 1.00× / 1.02× |
| abcmalloc | 0.87× / 0.88× | 0.82× / 0.86× | 0.73× / 0.70× | 0.78× / 0.79× | 0.0050× / 0.0032× | 0.0049× / 0.0037× |

</details>

<details>
<summary>Two Worker</summary>

**Local frees**

| Allocator | 32 B | Mixed | 4 KiB | 64 KiB | 65 MB | 128 MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 48.4 / 30.3 | 57.6 / 44.1 | 64.1 / 44.5 | 85.9 / 53.2 | 76.9 / 127.1 | 78.6 / 190.8 |
| fibmalloc, 16 MiB | 47.4 / 40.9 | 68.1 / 37.1 | 73.7 / 38.7 | 85.1 / 51.2 | 79.5 / 229.8 | 79.0 / 484.6 |
| abcmalloc | 58.6 / 30.5 | 76.4 / 40.9 | 84.8 / 62.8 | 101.5 / 78.4 | 15,594.8 / 27,745.0 | 16,689.4 / 17,052.9 |
| gperftools TCMalloc | 45.0 / 33.0 | 52.4 / 37.0 | 53.9 / 53.7 | 59.6 / 31.8 | 258.9 / 435.5 | 471.6 / 711.3 |
| Google TCMalloc | 54.4 / 60.5 | 62.5 / 57.2 | 64.5 / 76.3 | 110.4 / 133.3 | 1,886.7 / 1,998.9 | 1,764.7 / 1,759.4 |
| snmalloc | 43.0 / 26.3 | 54.1 / 28.8 | 61.9 / 55.0 | 69.1 / 36.5 | 13,438.4 / 10,711.6 | 24,224.8 / 15,914.0 |
| rpmalloc | 45.5 / 26.5 | 51.3 / 42.6 | 55.7 / 29.6 | 62.8 / 37.2 | 926.9 / 529.7 | 614.0 / 417.1 |
| jemalloc | 46.3 / 27.9 | 52.7 / 26.8 | 59.6 / 33.4 | 523.1 / 322.1 | 8,131.3 / 7,135.4 | 9,106.7 / 6,961.3 |
| mimalloc | 58.7 / 31.7 | 53.2 / 71.0 | 89.7 / 62.8 | 98.6 / 51.7 | 4,604.1 / 3,983.2 | 7,797.5 / 5,128.5 |
| glibc | 44.3 / 27.9 | 50.7 / 47.4 | 83.4 / 86.4 | 100.8 / 61.5 | 12,411.9 / 13,828.5 | 13,140.6 / 10,917.5 |
| oneTBB | 70.5 / 42.3 | 85.1 / 61.2 | 112.8 / 123.2 | 128.9 / 102.5 | 272.2 / 1,162.7 | 21,967.6 / 35,332.7 |
| libumem | 75.6 / 59.5 | 90.6 / 60.6 | 80.8 / 80.9 | 329.4 / 241.6 | 14,427.8 / 27,575.3 | 17,218.2 / 23,582.2 |

**Cross-thread frees**

| Allocator | 32 B | Mixed | 4 KiB | 64 KiB | 65 MB | 128 MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 116.2 / 745.4 | 126.3 / 185.0 | 172.0 / 378.1 | 477.9 / 2,067.7 | 3,156.5 / 59,837.7 | 4,150.6 / 5,797.4 |
| fibmalloc, 16 MiB | 126.8 / 1,403.9 | 140.7 / 195.7 | 147.1 / 162.1 | 321.7 / 1,357.9 | 5,186.1 / 141,745.1 | 4,145.1 / 15,915.3 |
| abcmalloc | 160.5 / 2,129.4 | 216.7 / 2,705.2 | 216.6 / 348.2 | 3,687.0 / 3,902.7 | 24,963.3 / 367,821.0 | 29,650.5 / 504,392.2 |
| gperftools TCMalloc | 94.9 / 2,512.3 | 92.3 / 259.4 | 79.8 / 85.2 | 171.6 / 2,186.4 | 6,207.4 / 142,661.2 | 2,918.0 / 40,746.4 |
| Google TCMalloc | 76.1 / 419.2 | 110.2 / 976.8 | 139.6 / 1,243.1 | 278.2 / 2,865.6 | 7,783.0 / 22,234.7 | 18,085.3 / 550,111.7 |
| snmalloc | 111.4 / 2,851.8 | 219.9 / 2,549.0 | 294.5 / 700.7 | 746.4 / 3,459.7 | 21,181.6 / 43,655.3 | 35,195.1 / 172,005.8 |
| rpmalloc | 67.8 / 161.6 | 120.4 / 330.7 | 203.9 / 2,820.8 | 279.0 / 2,548.0 | 2,336.1 / 1,869.8 | 4,147.5 / 141,203.0 |
| jemalloc | 106.3 / 2,555.1 | 97.7 / 504.3 | 80.0 / 72.4 | 1,432.6 / 2,489.3 | 19,993.5 / 44,571.3 | 19,687.6 / 124,668.0 |
| mimalloc | 123.6 / 2,373.9 | 153.2 / 288.0 | 189.9 / 335.8 | 376.7 / 2,211.7 | 80,921.3 / 374,584.8 | 103,683.8 / 714,249.7 |
| glibc | 95.0 / 2,957.3 | 107.7 / 70.4 | 1,953.7 / 3,278.5 | 2,344.7 / 3,808.6 | 29,454.3 / 345,928.8 | 28,766.7 / 121,120.5 |
| oneTBB | 140.9 / 267.6 | 178.9 / 122.1 | 312.9 / 319.9 | 229.8 / 1,248.5 | 3,048.5 / 104,009.4 | 40,713.5 / 254,896.2 |
| libumem | 110.3 / 2,024.8 | 154.3 / 807.9 | 127.5 / 1,459.0 | 462.1 / 1,950.6 | 41,551.2 / 586,659.4 | 37,796.8 / 54,783.4 |

**CPU / elapsed time relative to each peer**

**Local frees**

| Peer | 32 B | Mixed | 4 KiB | 64 KiB | 65 MB | 128 MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.02× / 0.99× | 0.86× / 0.86× | 0.87× / 0.94× | 1.00× / 1.01× | 0.99× / 0.86× | 0.99× / 1.16× |
| abcmalloc | 0.83× / 0.94× | 0.76× / 0.86× | 0.77× / 0.76× | 0.83× / 0.90× | 0.0050× / 0.0062× | 0.0047× / 0.014× |
| gperftools TCMalloc | 1.07× / 1.08× | 1.14× / 1.10× | 1.17× / 0.97× | 1.41× / 1.56× | 0.29× / 0.15× | 0.16× / 0.50× |
| Google TCMalloc | 0.89× / 0.55× | 0.96× / 0.93× | 0.99× / 0.97× | 0.75× / 0.52× | 0.043× / 0.073× | 0.042× / 0.11× |
| snmalloc | 1.11× / 0.96× | 1.10× / 1.16× | 1.03× / 0.87× | 1.23× / 1.29× | 0.0057× / 0.013× | 0.0034× / 0.015× |
| rpmalloc | 1.07× / 1.19× | 1.15× / 1.11× | 1.14× / 1.56× | 1.37× / 1.42× | 0.086× / 0.50× | 0.14× / 0.61× |
| jemalloc | 1.04× / 1.22× | 1.13× / 1.13× | 1.09× / 1.31× | 0.17× / 0.17× | 0.0097× / 0.021× | 0.0089× / 0.029× |
| mimalloc | 0.81× / 0.85× | 1.15× / 0.94× | 0.71× / 0.73× | 0.89× / 0.97× | 0.017× / 0.032× | 0.0099× / 0.044× |
| glibc | 1.09× / 1.09× | 1.16× / 1.23× | 0.80× / 0.63× | 0.85× / 0.87× | 0.0063× / 0.0053× | 0.0062× / 0.017× |
| oneTBB | 0.69× / 0.69× | 0.69× / 0.63× | 0.57× / 0.60× | 0.66× / 0.68× | 0.28× / 0.12× | 0.0038× / 0.0064× |
| libumem | 0.66× / 0.48× | 0.64× / 0.63× | 0.80× / 0.81× | 0.24× / 0.23× | 0.0055× / 0.0049× | 0.0049× / 0.011× |

**Cross-thread frees**

| Peer | 32 B | Mixed | 4 KiB | 64 KiB | 65 MB | 128 MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 0.94× / 0.94× | 0.90× / 1.17× | 1.12× / 1.34× | 1.23× / 1.46× | 0.94× / 0.68× | 0.95× / 1.00× |
| abcmalloc | 0.75× / 0.81× | 0.76× / 0.84× | 0.82× / 0.68× | 0.12× / 0.34× | 0.15× / 0.79× | 0.13× / 0.11× |
| gperftools TCMalloc | 1.41× / 0.84× | 1.34× / 0.98× | 2.19× / 2.31× | 2.78× / 1.44× | 1.27× / 1.48× | 1.04× / 1.01× |
| Google TCMalloc | 1.29× / 0.86× | 1.29× / 1.25× | 1.59× / 0.90× | 1.85× / 0.96× | 0.44× / 0.76× | 0.31× / 0.20× |
| snmalloc | 1.22× / 0.72× | 0.85× / 0.61× | 0.58× / 0.65× | 0.62× / 0.64× | 0.14× / 0.87× | 0.099× / 0.073× |
| rpmalloc | 1.62× / 1.53× | 1.07× / 0.73× | 1.17× / 0.85× | 1.59× / 0.96× | 1.28× / 2.08× | 0.96× / 0.60× |
| jemalloc | 1.24× / 0.67× | 1.24× / 1.39× | 2.20× / 2.68× | 0.33× / 0.66× | 0.17× / 0.57× | 0.13× / 0.17× |
| mimalloc | 0.94× / 0.57× | 0.81× / 0.76× | 0.95× / 1.26× | 1.15× / 0.91× | 0.039× / 0.13× | 0.029× / 0.027× |
| glibc | 1.39× / 0.81× | 1.12× / 1.51× | 0.096× / 0.14× | 0.20× / 0.42× | 0.13× / 0.12× | 0.14× / 0.071× |
| oneTBB | 0.86× / 1.12× | 0.70× / 0.97× | 0.54× / 0.72× | 1.65× / 1.66× | 2.12× / 2.10× | 0.10× / 0.073× |
| libumem | 1.10× / 1.55× | 0.88× / 0.96× | 1.56× / 1.21× | 0.93× / 0.65× | 0.076× / 0.17× | 0.12× / 0.084× |

</details>

<details>
<summary>8 Worker</summary>

**Local frees**

| Allocator | 32 B | Mixed | 4 KiB | 64 KiB | 65 MB | 128 MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 50.2 / 108.2 | 64.3 / 81.2 | 68.7 / 86.9 | 92.2 / 53.5 | 117.4 / 1,395.3 | 120.9 / 2,689.6 |
| fibmalloc, 16 MiB | 49.6 / 67.2 | 70.7 / 62.6 | 78.9 / 137.0 | 91.6 / 122.5 | 121.6 / 1,604.4 | 118.1 / 1,122.9 |
| abcmalloc | 61.7 / 56.8 | 83.6 / 75.2 | 90.3 / 54.0 | 112.3 / 102.1 | 18,682.6 / 21,746.4 | 18,365.2 / 22,229.2 |
| gperftools TCMalloc | 48.3 / 101.2 | 61.9 / 70.9 | 59.1 / 109.1 | 66.9 / 70.2 | 602.2 / 1,007.7 | 490.9 / 3,098.2 |
| Google TCMalloc | 56.0 / 144.6 | 67.4 / 256.4 | 68.9 / 71.3 | 130.7 / 122.2 | 2,775.0 / 2,475.7 | 2,514.9 / 2,507.9 |
| snmalloc | 45.8 / 238.7 | 67.9 / 177.1 | 67.4 / 85.7 | 75.5 / 74.3 | 17,060.1 / 5,239.9 | 26,741.6 / 9,640.2 |
| rpmalloc | 47.4 / 117.3 | 56.7 / 67.9 | 60.9 / 91.9 | 68.6 / 69.6 | 650.6 / 1,969.4 | 622.3 / 1,798.6 |
| jemalloc | 48.8 / 124.3 | 58.1 / 83.3 | 64.6 / 68.3 | 534.4 / 232.3 | 14,828.2 / 6,333.4 | 14,004.4 / 8,140.8 |
| mimalloc | 61.8 / 87.7 | 60.4 / 90.1 | 93.9 / 64.0 | 103.4 / 108.0 | 5,405.2 / 1,898.1 | 8,531.9 / 5,146.7 |
| glibc | 47.1 / 59.0 | 58.9 / 99.1 | 88.4 / 48.1 | 105.9 / 83.4 | 12,688.2 / 18,202.0 | 15,226.3 / 18,003.2 |
| oneTBB | 72.7 / 124.3 | 93.5 / 120.3 | 117.3 / 76.2 | 154.9 / 88.0 | 382.7 / 2,127.7 | 18,276.7 / 33,839.7 |
| libumem | 75.7 / 97.8 | 97.0 / 90.2 | 84.5 / 62.7 | 384.3 / 179.6 | 16,092.8 / 23,065.3 | 16,208.9 / 21,555.5 |

**Cross-thread frees**

| Allocator | 32 B | Mixed | 4 KiB | 64 KiB | 65 MB | 128 MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 194.5 / 2,053.6 | 286.1 / 2,044.4 | 408.0 / 1,929.8 | 882.8 / 1,917.7 | 25,448.0 / 444,808.0 | 26,543.1 / 539,429.9 |
| fibmalloc, 16 MiB | 189.9 / 1,969.0 | 316.9 / 2,321.7 | 399.1 / 1,971.6 | 679.2 / 2,154.3 | 25,580.6 / 508,552.7 | 26,049.0 / 450,154.7 |
| abcmalloc | 238.4 / 1,616.8 | 328.6 / 1,930.8 | 455.1 / 1,897.3 | 5,224.1 / 3,470.6 | 50,737.5 / 626,582.5 | 48,721.5 / 481,045.5 |
| gperftools TCMalloc | 131.7 / 1,670.4 | 259.5 / 2,350.5 | 225.1 / 2,247.4 | 294.7 / 1,980.1 | 24,626.8 / 490,581.4 | 24,317.5 / 448,206.3 |
| Google TCMalloc | 184.6 / 2,631.8 | 244.0 / 2,170.6 | 253.3 / 1,650.1 | 377.9 / 1,765.1 | 30,920.4 / 430,782.0 | 33,245.8 / 472,058.3 |
| snmalloc | 151.2 / 2,140.6 | 320.9 / 2,987.6 | 516.1 / 1,959.7 | 919.6 / 1,631.1 | 49,155.7 / 478,211.7 | 64,078.0 / 442,810.2 |
| rpmalloc | 147.1 / 2,242.7 | 247.7 / 1,721.7 | 331.5 / 2,307.7 | 474.6 / 2,226.7 | 25,637.4 / 655,058.2 | 21,853.6 / 408,571.2 |
| jemalloc | 158.0 / 2,892.5 | 259.7 / 2,535.7 | 255.8 / 2,188.1 | 1,619.0 / 1,958.1 | 46,322.7 / 477,529.5 | 46,305.6 / 428,527.5 |
| mimalloc | 189.9 / 3,307.8 | 323.1 / 1,528.5 | 389.0 / 1,990.4 | 626.5 / 1,874.8 | 451,142.1 / 810,158.2 | 487,646.5 / 674,130.4 |
| glibc | 143.3 / 2,241.3 | 274.9 / 1,868.2 | 1,890.8 / 2,043.5 | 2,175.4 / 2,306.2 | 56,587.5 / 477,599.2 | 56,553.4 / 481,428.9 |
| oneTBB | 195.5 / 1,952.8 | 377.3 / 2,056.9 | 435.1 / 1,826.9 | 441.4 / 1,713.4 | 24,068.1 / 515,229.0 | 70,207.7 / 589,858.2 |
| libumem | 179.0 / 1,955.4 | 321.3 / 2,084.3 | 245.2 / 1,510.1 | 600.6 / 1,621.6 | 66,742.1 / 464,446.6 | 63,275.2 / 517,486.7 |

**CPU / elapsed time relative to each peer**

**Local frees**

| Peer | 32 B | Mixed | 4 KiB | 64 KiB | 65 MB | 128 MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 0.99× / 1.34× | 0.93× / 1.57× | 0.87× / 0.70× | 1.01× / 0.75× | 0.95× / 1.00× | 1.02× / 1.62× |
| abcmalloc | 0.82× / 1.70× | 0.77× / 1.13× | 0.76× / 1.19× | 0.83× / 0.75× | 0.0064× / 0.058× | 0.0066× / 0.11× |
| gperftools TCMalloc | 1.05× / 0.89× | 1.04× / 0.89× | 1.16× / 0.50× | 1.39× / 0.75× | 0.21× / 0.89× | 0.25× / 1.00× |
| Google TCMalloc | 0.89× / 0.79× | 0.95× / 0.34× | 0.99× / 1.26× | 0.71× / 0.70× | 0.044× / 0.57× | 0.048× / 0.54× |
| snmalloc | 1.11× / 0.51× | 0.95× / 0.46× | 1.01× / 0.57× | 1.23× / 1.12× | 0.0070× / 0.22× | 0.0045× / 0.23× |
| rpmalloc | 1.06× / 1.11× | 1.15× / 1.66× | 1.12× / 1.10× | 1.37× / 0.88× | 0.19× / 0.73× | 0.19× / 0.60× |
| jemalloc | 1.03× / 0.93× | 1.11× / 1.02× | 1.06× / 1.20× | 0.17× / 0.29× | 0.0080× / 0.18× | 0.0086× / 0.31× |
| mimalloc | 0.81× / 1.23× | 1.06× / 0.95× | 0.73× / 1.47× | 0.89× / 1.06× | 0.023× / 0.74× | 0.014× / 0.53× |
| glibc | 1.06× / 1.56× | 1.11× / 0.73× | 0.77× / 1.02× | 0.87× / 0.97× | 0.0088× / 0.082× | 0.0072× / 0.13× |
| oneTBB | 0.69× / 0.85× | 0.69× / 0.63× | 0.58× / 0.99× | 0.60× / 1.03× | 0.31× / 0.27× | 0.0067× / 0.075× |
| libumem | 0.67× / 1.78× | 0.66× / 0.90× | 0.82× / 0.96× | 0.24× / 0.32× | 0.0070× / 0.057× | 0.0071× / 0.070× |

**Cross-thread frees**

| Peer | 32 B | Mixed | 4 KiB | 64 KiB | 65 MB | 128 MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.02× / 1.07× | 0.94× / 0.98× | 1.01× / 1.06× | 1.33× / 1.03× | 1.04× / 1.15× | 1.03× / 1.02× |
| abcmalloc | 0.86× / 0.94× | 0.87× / 1.04× | 0.87× / 0.98× | 0.17× / 0.55× | 0.53× / 0.97× | 0.54× / 1.06× |
| gperftools TCMalloc | 1.37× / 0.97× | 1.07× / 0.75× | 1.82× / 1.11× | 3.05× / 0.92× | 1.02× / 0.97× | 1.05× / 1.05× |
| Google TCMalloc | 1.04× / 0.81× | 1.20× / 1.27× | 1.61× / 1.17× | 2.34× / 1.32× | 0.78× / 1.02× | 0.79× / 1.08× |
| snmalloc | 1.28× / 1.09× | 0.89× / 0.76× | 0.81× / 1.10× | 0.98× / 0.96× | 0.54× / 1.01× | 0.42× / 1.06× |
| rpmalloc | 1.31× / 0.96× | 1.15× / 1.13× | 1.19× / 1.12× | 1.96× / 0.94× | 0.99× / 0.84× | 1.12× / 1.04× |
| jemalloc | 1.22× / 0.82× | 1.06× / 1.06× | 1.68× / 1.13× | 0.54× / 0.99× | 0.55× / 1.16× | 0.56× / 1.10× |
| mimalloc | 1.02× / 0.60× | 0.85× / 1.20× | 1.04× / 1.05× | 1.47× / 1.02× | 0.059× / 0.54× | 0.050× / 0.74× |
| glibc | 1.45× / 0.95× | 1.04× / 1.13× | 0.22× / 1.01× | 0.41× / 0.87× | 0.46× / 1.01× | 0.47× / 0.95× |
| oneTBB | 0.95× / 1.01× | 0.76× / 1.11× | 0.94× / 1.07× | 1.96× / 1.03× | 1.02× / 0.86× | 0.38× / 0.91× |
| libumem | 1.09× / 0.90× | 0.89× / 1.14× | 1.66× / 1.28× | 1.48× / 1.07× | 0.42× / 0.90× | 0.42× / 1.04× |

</details>

<!-- /bench:timing -->

###### Worker boot and first writes

For the local 4 KiB test, **boot** measures arena setup, including any [provisioning](#provisioning-a-worker). **Fill** measures the first 256 allocations and first-byte writes per worker, before warmup. Each phase reports the slowest worker's time and the total minor page faults. Peak RSS covers the whole process, including the benchmark's storage.

<!-- bench:boot -->

| Workers | Allocator | Boot µs | Boot faults | Fill µs | Fill faults | Peak RSS (KiB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1, locking on | **fibmalloc** | 105.3 | 37 | 1,323.7 | 746 | 7,568 |
| 1, locking on | fibmalloc, 16 MiB | 7,560.7 | 4,950 | 32.2 | 0 | 24,188 |
| 1, locking on | abcmalloc | 161.9 | 44 | 933.2 | 515 | 6,720 |
| 1, locking off | **fibmalloc** | 95.7 | 35 | 1,260.7 | 746 | 7,528 |
| 1, locking off | fibmalloc, 16 MiB | 7,052.2 | 4,948 | 31.3 | 0 | 24,208 |
| 1, locking off | abcmalloc | 150.8 | 45 | 951.2 | 515 | 6,716 |
| 2 | **fibmalloc** | 215.0 | 68 | 1,941.8 | 1,493 | 11,112 |
| 2 | fibmalloc, 16 MiB | 18,464.8 | 9,895 | 41.4 | 2 | 44,404 |
| 2 | abcmalloc | 230.0 | 88 | 1,053.8 | 1,031 | 9,348 |
| 8 | **fibmalloc** | 1,014.5 | 241 | 18,086.9 | 5,972 | 29,808 |
| 8 | fibmalloc, 16 MiB | 91,722.4 | 39,552 | 50.9 | 5 | 163,164 |
| 8 | abcmalloc | 474.6 | 306 | 1,132.1 | 4,124 | 22,708 |

<!-- /bench:boot -->

The full tables include p50, p99.9, core cycles, instructions, CPU and elapsed time, peak and retained RSS, and startup costs for every allocator. The [small allocation and cross-thread analysis](benches/results/snmalloc.md) covers the gap to snmalloc and the cost of several senders freeing into one arena.

[Single-threaded results](benches/results/single.bbench) · [Two-worker results](benches/results/workers-2.bbench) · [Eight-worker results](benches/results/workers-8.bbench)

###### Freestanding results

The [static amd64 comparison](benches/results/workers-native.json) uses two micron threads and a micron barrier. It uses the same sizes and sample counts as the hosted two-worker comparison.

<!-- bench:native -->

![Freestanding results · p50 and p99.9 latency in nanoseconds](benches/charts/workers-native.svg)

<details>
<summary>CPU core cycles per pair</summary>

![Freestanding results · user-mode CPU core cycles per pair](benches/charts/workers-native-cycles.svg)

[TSC reference cycles, core cycles and memory use](benches/results/workers-native.bbench)

</details>

<!-- /bench:native -->

###### Reproduce the results

<!-- bench:host -->

The 24 December 2026 measurements used Intel Core i7-5960X CPU @ 3.00GHz and `g++ (GCC) 16.2.1 20261029 (Red Hat 16.2.1-3)`. The eight workers used logical CPUs 15, 14, 13, 12, 11, 10, 9, 8. The smaller runs used the first one or two of these CPUs. All fibmalloc builds used the same [headers](src) (SHA-256 prefix `16868d2721cc`). Fibmalloc and [pinned abcmalloc](https://github.com/rfgplk/abcmalloc/tree/08b137fa36f75c73cf1ff38b4bf1e899bd855aad) used their inline C++ APIs. The runner verified the `malloc` and `free` bindings for all nine external allocators.

<!-- /bench:host -->

The single-threaded driver checks the locking mode at compile time. For abcmalloc the [runner](scripts/bench.py) generates a configuration header that sets `__default_multithread_safe` to `false`. Fibmalloc accepts `-DMICRON_ABC_SINGLE_THREADED` directly.

Install the [comparison providers](#comparison-providers) and build their libraries with `ninja build_vs`. The comparison needs an amd64 host with eight available logical CPUs and access to user-mode hardware counters through `perf_event_open`. Run the following command from the repository root.

```sh
python3 scripts/rebake_benches.py
```

The [script](scripts/rebake_benches.py) rebuilds the drivers, runs each group, the bitmap probe and the [contention test](benches/results/README.md#many-senders-one-owner) under the small benchmark guard, and checks the paired samples and counter coverage before replacing the captures, charts and README sections. It sets `GLIBC_TUNABLES=glibc.pthread.rseq=0` for Google TCMalloc's per-CPU caches. Each round uses the same seed across allocators and rotates their order. Add `--cpu 15 --other-cpu 14` to select the first two CPUs explicitly. If a run stops, reuse the `--resume` directory and CPU arguments printed at startup. The script reuses completed groups from the same day and validates the full set before publishing. Use `--render-only` to rebuild the reports from the saved measurements without running the benchmarks. To render just the GitHub dark-mode SVGs, run `python3 scripts/thread_chart.py`.

[Single-threaded rounds](benches/results/single.json) · [Two-worker rounds](benches/results/workers-2.json) · [Eight-worker rounds](benches/results/workers-8.json) · [Freestanding rounds](benches/results/workers-native.json)

##### Testing & validation

Run the following targets from the repository root. The standalone build and its smoke tests need no systemd session. The larger test and benchmark targets use `scripts/guarded.sh` and require a systemd user session with cgroup v2, `flock`, GCC and binutils. The scripts export pinned inputs under `.build`, fetching missing revisions from GitHub. Comparisons and tests using the original compiler flags also use [abcmalloc](https://github.com/rfgplk/abcmalloc/tree/08b137fa36f75c73cf1ff38b4bf1e899bd855aad). A shared lock serializes compilation, tests and benchmarks. The scope limits resident memory, disables swap for the tests and caps CPU use at two cores. If the guard reports insufficient memory, wait for the host to recover and retry the target.

| Command | Coverage |
| --- | --- |
| `ninja abi` | Separate C caller, two C++ translation units, weak exports, tree oracles, worker policy fixtures, provisioning, remote free, owner-only repair and hardened profiles |
| `ninja inspect_live` | Read a stripped PIE through procfs with a cooperating worker pair, with and without Doctor history |
| `ninja check` | Original standalone tests and micron's native configuration matrix with shared-host endurance parameters |
| `ninja soak` | Four long soaks at 65,536,000 operations each, including all ten random seeds and both 16-worker tests |
| `ninja abcmalloc_tests` | Original standalone core, rigor and Doctor target groups. The single-thread soak uses the operation cap |
| `ninja cross` | Original ARMv7 and AArch64 matrix, Fibonacci oracles, slot batches and inspection offsets under QEMU |
| `ninja freestanding` | Static executables using micron startup on amd64, i386, ARMv7 and AArch64, including single-threaded builds and two native amd64 threading runs |
| `ninja bench` | Regular local benchmarks |
| `ninja rebake_benches` | Rebuild and rerun every published comparison and refresh the README and charts |
| `ninja bench_bitmap` | Profile bitmap retrieval and generate stack reports and disassembly |
| `ninja bench_vs` | Matched comparisons with available peers |
| `ninja bench_single`, `ninja bench_single_vs` | Main-thread allocation with and without locking, locally or with the available peers |
| `ninja bench_threads`, `ninja bench_threads_vs` | One- and two-worker traces locally or with the available peers |
| `ninja bench_eight`, `ninja bench_eight_vs` | Eight workers freeing locally and exchanging batches, locally or with the available peers |
| `ninja bench_threads_freestanding` | The same nine traces with native amd64 micron threads and static startup |
| `ninja build_vs` | Build all six local allocator checkouts without running benchmarks |
| `ninja bench_allocations`, `ninja bench_allocations_vs` | Local or comparison allocation profiles |
| `ninja legacy` | All six original benchmark programs against each allocator |
| `ninja growth`, `ninja growth_vs` | Local or comparison first-write measurements through 32 MiB |
| `scripts/guarded.sh --bulk python3 scripts/check.py fib soak_serial_bulk --profile full` | The original 8 GiB, four-million-operation test, with live host-headroom monitoring |

The upstream `core/abcmalloc_leak` intentionally loops forever. The runner records CPU progress and resident pages during a timed observation. The other endurance tests accept their original default settings through `--profile full`. The benchmark sources live in `benches/general` and `benches`.

Run the private sheet, buddy and TLSF fixtures in Micron with `--def MICRON_MALLOC_IMPL_LEGACY`. The fibmalloc suite covers its own page tree, runs and arena operations.

##### License

Fibmalloc is distributed under the [MIT License](LICENSE). The installed micron headers retain their [Boost Software License](https://github.com/rfgplk/micron.cpp/blob/e9d603dae6c27f52ae223e9c85fdaf2657fd4b0f/LICENSE_1_0.txt).
