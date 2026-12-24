<img align="left" width="300" src="https://github.com/user-attachments/assets/3f659422-32b8-4491-b5de-d8fdd2a930c8" alt="fib_logo"/>

### *fibmalloc*

#### a low-latency, Fibonacci-based memory allocator

<div align="left">

**fibmalloc** is a standalone, header-only C++23 implementation of `malloc` for game engines, servers and compute workers with predictable memory demand. It builds on the *micron* core library and preserves the `abc` C++ API, weak C symbols and worker boot hook of **abcmalloc**, *micron*’s previous default allocator. Fibmalloc uses per-worker size-class runs for small objects and a Fibonacci buddy allocator for page-sized grants.

</div>

<br clear="left"/>

[![Linux](https://img.shields.io/badge/Linux-FCC624?logo=linux&logoColor=black)](#)
![Version](https://img.shields.io/badge/version-1.0.0-blue)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![C++23](https://img.shields.io/badge/C++-23-blue.svg)](https://en.cppreference.com/w/cpp/23)

------

#### Comparison

**Two workers, CPU nanoseconds per pair.** Each pair frees one object and allocates its replacement. In the **local** tests, each worker frees its own objects. In the **swap** tests, the workers exchange batches of 256 pointers and free each other's objects. Mixed requests range from 1 to 512 bytes. Lower is better.

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 55.0 | 67.2 | 66.1 | 141.6 | 215.8 | 323.7 |
| fibmalloc, 16 MiB | 54.5 | 74.5 | 74.4 | 146.6 | 241.8 | 332.3 |
| abcmalloc | 59.1 | 78.9 | 87.5 | 168.0 | 278.2 | 424.9 |
| gperftools TCMalloc | 43.0 | 52.0 | 52.5 | 89.9 | 180.6 | 171.9 |
| Google TCMalloc | 51.4 | 60.8 | 65.4 | 102.7 | 195.1 | 215.2 |
| snmalloc | 40.6 | 55.9 | 61.6 | 100.5 | 250.1 | 422.1 |
| rpmalloc | 43.0 | 50.0 | 55.5 | 95.4 | 195.4 | 297.5 |
| jemalloc | 44.4 | 52.3 | 60.4 | 94.5 | 198.3 | 188.1 |
| mimalloc | 57.3 | 51.4 | 87.5 | 108.9 | 277.1 | 350.7 |
| glibc | 42.6 | 50.6 | 81.8 | 86.2 | 187.3 | 2,395.6 |
| oneTBB | 71.7 | 87.0 | 112.3 | 137.3 | 329.6 | 379.1 |
| libumem | 69.2 | 91.5 | 80.5 | 121.9 | 252.7 | 208.1 |

The [benchmark](benches/fib_threads.cpp) adds both workers' CPU times and divides by 65,536 pairs per process. The table shows medians across seven rounds on a heavily loaded Intel Core i7-5960X. Each fibmalloc worker started with a 64 KiB window by default or a [16 MiB budget](benches/bench_provision.hpp) in the provisioned build.

[Two-worker latency and memory](#multithreaded-allocation) · [One worker](#one-worker) · [Freestanding results](#freestanding-results) · [Hosted measurements at `c9dc2de`](benches/results/threads-remote.json)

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

`ninja standalone` runs the same command. The installer uses [micron 1.10.2](https://github.com/rfgplk/micron.cpp/tree/b0a8e79867e2974f406c44ce04318a7e9d2af65b) from a sibling `../micron` repository when it contains that commit. Otherwise it fetches the commit over HTTPS. The headers check for **`MICRON_ABI == 9`** at compile time. No system installation of micron is needed.

| File under `$prefix` | Use |
| --- | --- |
| `include/fibmalloc.hpp` | Header-only C++23 interface |
| `lib/libfibmalloc.so` | Shared library for the C allocation functions |
| `lib/libfibmalloc.a` | Archive for linking the same functions into an executable |
| `LICENSE` and `LICENSE_1_0.txt` | Allocator and micron licenses |

You can move the entire directory into your project. Keep `include/micron` and `include/external` together. The installer puts fibmalloc in micron's allocator directory so relative includes and the public header select the same implementation.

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

For the micron 1.11 migration, see the [ABC compatibility review](COMPATIBILITY.md). It covers Doctor repair and quarantine, sheet operations, configuration differences and [how to read Fibonacci windows](COMPATIBILITY.md#reading-a-fibmalloc-heap). Diagnostic checks require `ABCMALLOC_DOCTOR_HELP`. Add `MICRON_ABC_INSPECT_DETAILS` to publish additional inspection offsets.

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

The default 64-bit build uses windows for requests up to 256 KiB. This limit varies by platform and configuration.

| Request size | What the worker does |
| --- | --- |
| Below 4 KiB | Takes a slot from a **run**, a block divided into equal-sized slots. |
| 4 KiB through 256 KiB | Takes the smallest Fibonacci block that fits the request. |
| Above 256 KiB | Uses a [dedicated mapping](#dedicated-mappings). The OS supplies pages as the application touches them. |

**Local reuse.** Each worker caches up to 48 free slots in each of 25 size classes by default. It can reuse the last freed slot or block immediately if the next request fits the same size range.

**Page allocation.** The worker rounds the number of 4 KiB units up to a Fibonacci number (1, 2, 3, 5, 8, …). For example, a 16 KiB request takes a 20 KiB block. The worker can split a 32 KiB block into 20 KiB and 12 KiB, then merge the two parts when both are free.

**Growth.** As space runs low, the worker prepares the next window in batches. It asks Linux to [prefault pages for writing](https://man7.org/linux/man-pages/man2/madvise.2.html) or writes to each page itself. Allocations can use the window only once all usable pages are ready, so a sudden increase in demand can delay a request.

**Cross-thread frees.** When another thread frees an object, it sends the pointer to the owner's inbox. If the inbox is full, the thread records the free in a bitmap without allocating memory. The owner can reuse the memory once it processes the free. At thread exit, the owner drains pending frees. Later frees may wait until another worker takes over the arena.

**Memory use.** Fibmalloc keeps [metadata](COMPATIBILITY.md#reading-a-fibmalloc-heap) outside the caller's memory. One byte per slot records whether it is in use. `abc::musage()` counts the capacity of published windows and dedicated mappings. Process RSS measures resident memory, including metadata, pages being prepared and any spare window the worker keeps for reuse.

###### Dedicated mappings

The default 64-bit build uses dedicated mappings above 256 KiB. Each arena can keep one freed mapping per power-of-two size bin, up to 128 MiB of capacity per entry. This cache survives worker exit and is independent of `FIBMALLOC_RETAIN_BYTES_PER_WORKER`. Freeing a second mapping in the same bin evicts the previous one. A workload that repeatedly fills several same-bin buffers can therefore pay mapping costs and first-write faults on every cycle. Keeping reusable buffers in the application can avoid that churn.

On 64-bit builds, windows and dedicated mappings share a 256 GiB virtual address reservation. Slices round up to multiples of 2 MiB including the guard, so the reservation holds at most 131,072 single-slice allocations. On 32-bit builds the defaults are 1 GiB and 64 KiB. Set `MICRON_ABC_VA_RESERVE_SIZE` in bytes to a positive multiple of the slice size to change the reservation. Larger reservations also grow the lookup tables. When the reservation cannot supply a range, the allocator can map it separately and update the outside index under a process-wide lock.

The writable part of a guarded slice and the inaccessible tail typically cost two Linux virtual memory areas. Check `/proc/self/maps` and `/proc/sys/vm/max_map_count` when sizing workloads with many live buffers. The kernel can refuse a mapping or protection change with `ENOMEM` even with physical memory available. Increasing the reservation does not raise this kernel limit.

###### Provisioning a worker

Call `abc::warmup()` on the worker to check readiness before accepting work. It returns `true` once the configured windows and class demand are ready. If claiming an arena or preparing a window fails, it returns `false`. Retry on the same thread once resources are available. Calling it again after success reuses the provisioned arena. The existing `__boot_abcmalloc()` hook performs the same setup and discards the result.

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
| `FIBMALLOC_RETAIN_BYTES_PER_WORKER` | 24 MiB on amd64, zero elsewhere | Lets an ordinary cache-enabled worker keep additional full windows that it actually needed. Set to `0` for the previous trim policy. |
| `FIBMALLOC_RUN_BATCH` | `0` | Set to `1` to replace each small-class slot cache with a bitmap covering up to 64 slots in one run. |
| `FIBMALLOC_SUBTREE_RECLAIM` | `0` | Set to `1` to let a large rank request reclaim an empty Fibonacci subtree when a live or protected run prevents reclaiming the whole window. |
| `FIBMALLOC_RUN_HINT_COUNT` | `256` | Sets the number of direct-mapped page-to-run hints per worker. Use a positive power of two. The tested value `1024` costs 12 KiB extra per amd64 shard and reduces collisions on randomized frees. |
| `FIBMALLOC_INBOX_SIZE` | `512` or `64` | Remote frees per worker before overflow. Use a power of two of at least 2. The default 64-bit threaded build stores 512 pointers. 32-bit builds and builds with sized scrubbing, Doctor or detailed inspection store 64 full records by default. |

The retention budget rounds down to full windows and applies only to extra published capacity above the ordinary high-water threshold. The amd64 default permits twelve extra 2 MiB windows. Each guarded window has 511 usable 4 KiB pages. Provisioning, the single spare, metadata and the application's live working set have separate costs. An unconfigured amd64 worker still starts at 64 KiB. A sleeping worker keeps its cache. At normal worker exit the shard releases the spare and eligible extra backing. Queued or live grants, frozen windows, temporal or quarantined runs and explicitly provisioned classes retain their protections.

On AArch64, workloads that repeatedly grow and shrink can test `-DFIBMALLOC_RETAIN_BYTES_PER_WORKER=25165824u` for the amd64 budget. Retaining those windows can reduce repeated prefaulting and raise resident memory across the worker pool. Compare first-write faults, latency and peak RSS at the expected worker count.

The switches, hint count and byte limit are independent. To enable both algorithms and the wider hint table, compile with `-DFIBMALLOC_RUN_BATCH=1 -DFIBMALLOC_SUBTREE_RECLAIM=1 -DFIBMALLOC_RUN_HINT_COUNT=1024`. This uses the architecture's default retention budget. To select the tested 32 MiB configuration, also pass `-DFIBMALLOC_RETAIN_BYTES_PER_WORKER=33554432u`. Apply the same definitions to all translation units containing inline allocator code.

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

Hosted C allocation failures set `errno` to `ENOMEM`. Invalid alignments for `aligned_alloc` and `memalign` set `EINVAL`. `posix_memalign` returns the error number directly. Successful zero-size calls to `malloc`, `calloc` and `realloc(NULL, 0)` return distinct pointers that can be freed. For a live pointer, `realloc(p, 0)` frees it and returns null. The explicit `abc::alloc(0)` and `abc::calloc` with a zero argument still return null.

##### Benchmarks

[Install fibmalloc](INSTALL) or work directly from a checkout. The two Python runners use the same workloads, CPU selection and output formats. Regular local runs use fibmalloc and the pinned micron headers. The optional legacy programs also use bbench headers from the pinned abcmalloc export. The comparison runner adds pinned abcmalloc and external allocators. Both work without Duck.

```sh
python3 scripts/run_benches.py --list
python3 scripts/run_vs.py --list

scripts/guarded.sh python3 scripts/run_benches.py --quick
scripts/guarded.sh python3 scripts/run_benches.py tree tiny32 page4k
scripts/guarded.sh python3 scripts/run_vs.py threads --allocator abc --save worker-comparison
scripts/guarded.sh python3 scripts/run_vs.py threads --freestanding --allocator abc --save native-comparison
scripts/guarded.sh python3 scripts/run_vs.py tiny32 page4k --allocator abc --allocator rpmalloc
scripts/guarded.sh python3 scripts/run_vs.py --quick allocations --case 32 --case 4096 --save small-pages
scripts/guarded.sh python3 scripts/run_vs.py --no-build allocations --quick --json --output logs/short.jsonl
```

With no names, the runners cover the regular groups below. Use `--quick` to try the workflow with 2,000 warm samples, one repeat, one allocation block and a 1 MiB burst budget. Use full runs on a quiet machine for timing comparisons. The guard serializes runs, limits CPU and memory and can return 75 if the host is busy.

| Group | Measurements |
| --- | --- |
| `tree` | Local Fibonacci tree initialization, split/coalesce and fill/drain |
| `workloads` or individual trace names | Warm p50, p99 and p99.9 in reference ticks, elapsed ns/sample, peak and retained RSS, separate startup and warmup. Use `--pairs`, `--samples`, `--first-seed` or `--hpc` for the 16 MiB worker. |
| `threads` (opt-in) | One worker, two local workers and two workers exchanging batches. Each tests 32 B, mixed 1–512 B and 4 KiB requests. Choose individual cases with repeatable `--thread-trace`. Set two distinct CPUs with `--cpu` and `--other-cpu` or allow automatic selection. |
| `allocations` | Per-size allocation, free and round-trip latency, first writes, fragmented refill and fresh fill. Use repeatable `--case`, `--blocks`, `--budget-mib` and `--resume`. |
| `growth` | First writes to 1,024 live 32 KiB grants, split into the first 8 MiB and next 24 MiB. Use `--repeats`. |
| `legacy` (opt-in) | Four original allocator programs locally. Comparison mode also runs both original pathways programs with their fixed system libraries. |

On amd64, `threads --freestanding` links the driver with micron startup and uses `micron::auto_thread`, TLS and `micron::barrier`. The runner checks the ELF file for a dynamic loader and shared dependencies. The same loop, counters, sample sizes and output tables work in both modes. Keep these runs separate because barrier and thread costs differ. For a freestanding comparison use `--allocator abc` or pass a static build of the same driver with `--exe`. Preloaded libraries require the hosted driver.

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

Each matched block rotates provider order. Warm runs that include abcmalloc save paired observations and bootstrap bounds under `logs/vs/default.json` or `logs/vs/provisioned.json`. Growth runs save `growth.csv` and `growth.json` under `logs/local/` or `logs/vs/`. The raw allocation capture lives in `logs/local/allocation-profile.json` or `logs/vs/allocation-profile.json`. Set `--capture PATH` to keep multiple experiments. The chart generator requires NumPy and Matplotlib.

```sh
python3 scripts/allocation_analysis.py logs/vs/allocation-profile.json --charts logs/vs/charts
```

###### Optional Duck builds

**Duck is optional and is not supplied by default.** Its source lives in [`micron.cpp/tools/src`](https://github.com/rfgplk/micron.cpp/tree/b0a8e79867e2974f406c44ce04318a7e9d2af65b/tools/src). Follow the build instructions in micron.cpp and put `duck` on your PATH. Add `--duck` to either Python runner to build just the selected drivers with the matching manifest. External allocator libraries still use their own build tools.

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

###### Multithreaded allocation

The [hosted run](benches/results/threads-remote.json) used two workers on separate cores. Each worker filled 256 slots, warmed up with 8,192 operations and measured 32,768 pairs per round. Each pair checks the first byte of an object, frees it, allocates a replacement and writes its first byte.

Each cell shows **p50 / p99.9 latency in timestamp counter ticks**. The driver merges both workers' samples before calculating each percentile. The table gives the median of each percentile over seven rounds. The [CPU times](#comparison) include the work of exchanging pointers and draining pending frees. The per-pair timestamps exclude the batch barriers and final drain.

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 108 / 321 | 123 / 822 | 138 / 678 | 138 / 5,322 | 327 / 5,829 | 378 / 7,143 |
| fibmalloc, 16 MiB | 108 / 318 | 150 / 933 | 159 / 1,020 | 138 / 5,274 | 348 / 6,900 | 393 / 6,768 |
| abcmalloc | 129 / 612 | 168 / 870 | 198 / 1,200 | 162 / 72,191 | 351 / 146,431 | 393 / 322,559 |
| gperftools TCMalloc | 78 / 279 | 84 / 1,518 | 105 / 609 | 78 / 3,813 | 264 / 10,530 | 273 / 4,092 |
| Google TCMalloc | 99 / 582 | 102 / 1,074 | 117 / 4,767 | 96 / 11,004 | 273 / 12,264 | 288 / 40,452 |
| snmalloc | 69 / 294 | 90 / 972 | 129 / 630 | 78 / 5,508 | 321 / 57,837 | 606 / 83,455 |
| rpmalloc | 75 / 549 | 84 / 627 | 108 / 675 | 81 / 4,554 | 300 / 5,097 | 312 / 152,575 |
| jemalloc | 81 / 558 | 84 / 1,923 | 108 / 621 | 84 / 4,518 | 267 / 31,860 | 279 / 17,076 |
| mimalloc | 117 / 429 | 84 / 804 | 204 / 897 | 96 / 14,532 | 360 / 17,898 | 357 / 169,471 |
| glibc | 78 / 267 | 81 / 747 | 186 / 954 | 78 / 2,406 | 276 / 3,915 | 5,607 / 679,935 |
| oneTBB | 159 / 642 | 186 / 1,122 | 252 / 1,296 | 162 / 12,033 | 543 / 15,909 | 429 / 11,121 |
| libumem | 156 / 390 | 186 / 1,875 | 180 / 726 | 156 / 8,448 | 372 / 26,625 | 354 / 9,231 |

For 4 KiB swaps, gperftools TCMalloc had the lowest median and p99.9 latency. Default fibmalloc used 323.7 ns of worker CPU per pair and peaked at 16,644 KiB RSS. Pinned abcmalloc used 424.9 ns and peaked at 13,440 KiB.

Host load affected how long workers waited for each other during swaps. These runs used fewer than the one million pairs per process required by the [runner's timing check](scripts/bench.py).

<details>
<summary>Elapsed time and peak memory for all 12 hosted configurations</summary>

**Elapsed nanoseconds per pair** include time spent waiting at barriers and time the workers spent off CPU.

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 124.8 | 281.8 | 149.0 | 14,068.9 | 13,087.1 | 10,355.1 |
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

**Peak process RSS in KiB** includes both workers, startup, the initial fill and benchmark storage.

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 5,408 | 6,976 | 11,752 | 5,816 | 8,016 | 16,644 |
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

</details>

###### Worker boot and first writes

For the local 4 KiB test, each worker allocated 256 objects and wrote the first byte of each one before warmup. The driver recorded the slower worker's time for each phase and summed minor page faults across both workers. The [16 MiB profile](benches/bench_provision.hpp) also prepares 32 slots per small size class at startup.

| Allocator | Boot µs | Boot faults | Fill µs | Fill faults | Peak RSS (KiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 13,495.4 | 134 | 1,502.7 | 1,587 | 11,752 |
| fibmalloc, 16 MiB | 71,201.9 | 9,894 | 44.8 | 1 | 44,452 |
| abcmalloc | 191.4 | 81 | 1,006.0 | 1,031 | 9,340 |

###### One worker

The same [hosted benchmark](benches/results/threads-remote.json) ran 65,536 pairs per round on one core. The first three columns show **p50 / p99.9 latency in ticks**. The last three show **worker CPU time in nanoseconds per pair**.

| Allocator | 32 B ticks | Mixed ticks | 4 KiB ticks | 32 B ns | Mixed ns | 4 KiB ns |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 111 / 357 | 138 / 696 | 141 / 924 | 55.0 | 69.7 | 68.6 |
| fibmalloc, 16 MiB | 111 / 588 | 156 / 1,110 | 162 / 1,074 | 54.9 | 75.6 | 75.3 |
| abcmalloc | 129 / 357 | 165 / 717 | 198 / 1,095 | 59.0 | 76.7 | 86.8 |
| gperftools TCMalloc | 78 / 204 | 84 / 1,131 | 105 / 612 | 43.9 | 51.7 | 54.3 |
| Google TCMalloc | 99 / 294 | 99 / 1,143 | 117 / 4,779 | 51.7 | 61.2 | 63.4 |
| snmalloc | 69 / 324 | 90 / 891 | 129 / 639 | 41.6 | 54.5 | 62.3 |
| rpmalloc | 78 / 225 | 81 / 594 | 108 / 672 | 43.3 | 49.6 | 54.7 |
| jemalloc | 81 / 519 | 87 / 1,980 | 111 / 717 | 44.3 | 52.8 | 62.3 |
| mimalloc | 117 / 597 | 84 / 735 | 204 / 861 | 58.2 | 51.8 | 89.5 |
| glibc | 78 / 282 | 84 / 768 | 189 / 711 | 43.3 | 50.1 | 81.6 |
| oneTBB | 159 / 648 | 186 / 1,107 | 249 / 1,158 | 71.1 | 87.8 | 112.1 |
| libumem | 156 / 474 | 183 / 1,512 | 180 / 717 | 70.8 | 88.6 | 79.4 |

###### Freestanding results

The [static amd64 run](benches/results/threads-native.json) used micron threads and barriers. Only fibmalloc and pinned abcmalloc ran in this configuration. The table shows **worker CPU time in nanoseconds per pair** for the same two-worker tests.

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 53.8 | 63.1 | 67.0 | 140.2 | 225.7 | 325.6 |
| abcmalloc | 60.7 | 77.5 | 93.0 | 168.7 | 276.1 | 429.3 |

Both hosted and freestanding fibmalloc passed the [16-worker allocation and reallocation soaks](benches/results/threads-soaks.json).

###### Reproduce the results

The 24 December 2026 runs used the allocator headers at `c9dc2de`, GCC 16.2.1 and CPUs 15 and 14. The runner rotated allocator order and used the same seed for every allocator in a round. Fibmalloc and abcmalloc called the inline C++ API. The runner verified `malloc` and `free` for the nine external libraries. Google TCMalloc used per-CPU caching.

With the [comparison providers](#comparison-providers) installed, build the provisioned driver first, then include it in the hosted comparison. Choose two separate physical cores if these CPU numbers are unavailable.

```sh
scripts/guarded.sh env GLIBC_TUNABLES=glibc.pthread.rseq=0 python3 scripts/run_vs.py threads \
  --hpc --quick --allocator abc --thread-trace dual-32 --cpu 15 --other-cpu 14

scripts/guarded.sh env GLIBC_TUNABLES=glibc.pthread.rseq=0 python3 scripts/run_vs.py threads \
  --exe 'fibmalloc (16 MiB)' bin/vs/fib_threads-fib-hpc \
  --allocator abc --allocator jemalloc --allocator mimalloc --allocator rpmalloc \
  --allocator snmalloc --allocator tcmalloc --allocator libumem --allocator glibc \
  --allocator gperftools --allocator tbbmalloc --cpu 15 --other-cpu 14 \
  --pairs 7 --samples 65536 --first-seed 902314 --save repeat-hosted

scripts/guarded.sh python3 scripts/run_vs.py threads --freestanding \
  --allocator abc --cpu 15 --other-cpu 14 \
  --pairs 7 --samples 65536 --first-seed 902314 --save repeat-native
```

[Archived cycle counts](benches/results/unaligned/README.md#cycles-and-retired-instructions) · [Archived size and memory graphs](benches/results/unaligned/README.md#size-sweep)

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
| `ninja freestanding` | Static executables using micron startup on amd64, i386, ARMv7 and AArch64, plus two native amd64 threading runs |
| `ninja bench` | Regular local benchmarks |
| `ninja bench_vs` | Matched comparisons with available peers |
| `ninja bench_threads`, `ninja bench_threads_vs` | Worker scaling and remote handoffs locally or against pinned abcmalloc |
| `ninja bench_threads_freestanding` | The same nine traces with native amd64 micron threads and static startup |
| `ninja build_vs` | Build all six local allocator checkouts without running benchmarks |
| `ninja bench_allocations`, `ninja bench_allocations_vs` | Local or comparison allocation profiles |
| `ninja legacy` | All six original benchmark programs against each allocator |
| `ninja growth`, `ninja growth_vs` | Local or comparison first-write measurements through 32 MiB |
| `scripts/guarded.sh --bulk python3 scripts/check.py fib soak_serial_bulk --profile full` | The original 8 GiB, four-million-operation test, with live host-headroom monitoring |

The upstream `core/abcmalloc_leak` intentionally loops forever. The runner records CPU progress and resident pages during a timed observation. The other endurance tests accept their original default settings through `--profile full`. The benchmark sources live in `benches/general` and `benches`.

The test runners define `FIBMALLOC_LEGACY_SHEETS` for the upstream sheet, buddy and TLSF fixtures that instantiate those allocators directly.

##### License

Fibmalloc is distributed under the [MIT License](LICENSE). The installed micron headers retain their [Boost Software License](https://github.com/rfgplk/micron.cpp/blob/e9d603dae6c27f52ae223e9c85fdaf2657fd4b0f/LICENSE_1_0.txt).
