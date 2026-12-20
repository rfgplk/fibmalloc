<img align="left" width="300" src="https://github.com/user-attachments/assets/3f659422-32b8-4491-b5de-d8fdd2a930c8" alt="fib_logo"/>

### *fibmalloc*

#### a low-latency, Fibonacci-based memory allocator

<div align="left">

**fibmalloc** is a standalone, header-only C++23 implementation of `malloc` for game engines, servers and compute workers with predictable memory demand. It builds on the *micron* core library and preserves the `abc` C++ API, weak C symbols and worker boot hook of **abcmalloc**, *micron*’s previous default allocator. Abcmalloc uses Two-Level Segregated Fit (TLSF) for small objects and a binary buddy allocator for larger blocks. Fibmalloc uses per-worker size-class runs for small objects and a Fibonacci buddy allocator for page-sized grants.

</div>

<br clear="left"/>

[![Linux](https://img.shields.io/badge/Linux-FCC624?logo=linux&logoColor=black)](#)
![Version](https://img.shields.io/badge/version-1.0.0-blue)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![C++23](https://img.shields.io/badge/C++-23-blue.svg)](https://en.cppreference.com/w/cpp/23)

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

On Linux, install a C++23 compiler, GNU binutils, Python 3.12 or newer and Git. The examples use GCC. Install Ninja if you want to run the test targets.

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

###### Freestanding Linux

Prepare the integration tree above first. On amd64, use micron's startup files and its include tree together.

```sh
g++ -std=c++23 -O2 -static -no-pie -ffreestanding -nostdlib -fno-stack-protector \
  -fno-exceptions -fno-rtti -DMICRON_ABCMALLOC_STD=1 -I.build/fib \
  tests/smoke/abi/freestanding.cpp .build/fib/start/start.s .build/fib/start/start.cpp \
  -lgcc -o freestanding
./freestanding
```

For i386, ARMv7 and AArch64, [the freestanding runner](scripts/freestanding.py) lists the target flags, startup assembly and QEMU commands. Adjust the toolchain paths for your installation. Freestanding builds default to single-threaded operation. Define `MICRON_ABC_MT` when supplying the threading runtime.

------

##### Design

Each worker serves ordinary allocations from its own windows. A compile-time Fibonacci forest describes the usable part of each window. A block splits into two smaller Fibonacci blocks, and when both siblings are free they coalesce into their parent.

| Request size | Allocation strategy |
| --- | --- |
| Below 4 KiB | Fixed-stride slots in a size-class run |
| 4 KiB through the ordinary allocation limit | Smallest sufficient Fibonacci rank |
| Above the ordinary allocation limit | Dedicated, demand-paged mapping |

The ordinary allocation limit depends on the target and configuration.

###### Allocation and lifetime

Each of the 25 small-object classes can cache up to 48 released slots per worker by default. A worker can immediately regrant its last slot if it holds the requested class, or if its capacity is between the request and 1.5 times the request plus 31 bytes. Guards, liveness flags, mapping metadata and remote-free state live outside the returned grant.

The shard tracks free nodes at each rank. A compile-time table tells it how many more requests of the current rank those nodes can satisfy. As that count falls, it prefaults a share of the next window on each new run. It publishes the window once all usable pages have been write-prefaulted. On Linux, batches can use `MADV_POPULATE_WRITE`. Older kernels use explicit first writes. An unexpected request that exhausts its rank can still pay for synchronous growth. [Linux madvise(2)](https://man7.org/linux/man-pages/man2/madvise.2.html)

On the ordinary cache-enabled path, an exhausted rank above eight pages can reclaim a retained window with no live slots. The search visits up to eight window links and examines up to two candidate windows. It preserves frozen windows, temporal and quarantined runs, and runs for explicitly provisioned slot classes. Returning cached runs to the Fibonacci tree lets their siblings coalesce on already prefaulted pages.

A remote free normally posts to a 64-entry owner inbox. Overflow uses bitmaps embedded in the run or dedicated mapping. The owner processes at most 64 items per drain. Once a worker reaches its retention limit, empty high-water windows are unpublished when their live objects leave them. An active owner can also keep one full prefaulted backing for its next window. Explicit relinquish returns the specified window’s backing immediately. Each build publishes a read-only version 2 `FIBI` descriptor in the `.micron.fibmalloc` ELF section. It describes the offsets needed to inspect byte-per-slot liveness, runs, windows and dedicated mappings. The companion `.micron.fibmalloc.roots` section holds the process addresses relocated by the loader.

On a guarded x86-64 window, the live flags occupy 65,408 bytes of side metadata. Each grant changes one byte and leaves the neighboring slots independently readable. The public `abc::musage()` counter covers the mapped capacity of published windows and dedicated mappings. Process RSS also includes side metadata, pages touched while preparing the next window, and up to 2,093,056 bytes of unpublished spare backing per active owner on guarded x86-64.

###### Provisioning a worker

Call `abc::__boot_abcmalloc()` on each worker during engine startup. With `FIBMALLOC_BYTES_PER_WORKER` set, the owner maps and write-prefaults enough ordinary windows to cover the configured byte count. The byte count measures mapped capacity. Fibonacci rounding and partially occupied runs affect the live payload that fits in it. On 64-bit targets a full window spans 2 MiB, including its configured guard. The 32-bit window spans 64 KiB. Known class demand can be supplied as counts indexed by granted bytes divided by 32. For example, the following configuration provisions a 16 MiB working set and prepares slots for 1,536 simultaneous 32-byte objects and 512 simultaneous 64-byte objects per worker.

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

The retention budget rounds down to full windows and applies only to extra published capacity above the ordinary high-water threshold. The amd64 default permits twelve extra 2 MiB windows. Each guarded window has 511 usable 4 KiB pages. Provisioning, the single spare, metadata and the application's live working set have separate costs. An unconfigured amd64 worker still starts at 64 KiB. A sleeping worker keeps its cache. At normal worker exit the shard releases the spare and eligible extra backing. Queued or live grants, frozen windows, temporal or quarantined runs and explicitly provisioned classes retain their protections.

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
extern "C" void __boot_abcmalloc() noexcept;

} // namespace abc
```

Pass a power-of-two alignment to the aligned allocation functions. `abc::aligned_alloc` also requires the size to be a multiple of the alignment. Release its result with `abc::aligned_free`. Pass the original alignment to `abc::aligned_dealloc` when releasing a chunk from `abc::aligned_balloc`.

`freeze` and `freeze_sheet` protect the entire backing window, including neighboring allocations. `relinquish` invalidates every grant in the window. If `realloc` fails for a nonzero size, the original allocation remains live.

The weak C exports are `malloc`, `calloc`, `realloc`, `free`, `aligned_alloc`, `posix_memalign`, `memalign`, `valloc` and `pvalloc`. C callers release the returned pointers with `free`, including those from the aligned variants.

##### Benchmarks

[Install fibmalloc](INSTALL) or work directly from a checkout. The two Python runners use the same workloads, CPU selection and output formats. Regular local runs use fibmalloc and the pinned micron headers. The optional legacy programs also use bbench headers from the pinned abcmalloc export. The comparison runner adds pinned abcmalloc and external allocators. Both work without Duck.

```sh
python3 scripts/run_benches.py --list
python3 scripts/run_vs.py --list

scripts/guarded.sh python3 scripts/run_benches.py --quick
scripts/guarded.sh python3 scripts/run_benches.py tree tiny32 page4k
scripts/guarded.sh python3 scripts/run_vs.py tiny32 page4k --allocator abc --allocator rpmalloc
scripts/guarded.sh python3 scripts/run_vs.py --quick allocations --case 32 --case 4096 --save small-pages
scripts/guarded.sh python3 scripts/run_vs.py --no-build allocations --quick --json --output logs/short.jsonl
```

With no names, the runners cover the regular groups below. Use `--quick` to try the workflow with 2,000 warm samples, one repeat, one allocation block and a 1 MiB burst budget. Use full runs on a quiet machine for timing comparisons. The guard serializes runs, limits CPU and memory and can return 75 if the host is busy.

| Group | Measurements |
| --- | --- |
| `tree` | Local Fibonacci tree initialization, split/coalesce and fill/drain |
| `workloads` or individual trace names | Warm p50, p99 and p99.9 in reference ticks, elapsed ns/sample, peak and retained RSS, separate startup and warmup. Use `--pairs`, `--samples`, `--first-seed` or `--hpc` for the 16 MiB worker. |
| `allocations` | Per-size allocation, free and round-trip latency, first writes, fragmented refill and fresh fill. Use repeatable `--case`, `--blocks`, `--budget-mib` and `--resume`. |
| `growth` | First writes to 1,024 live 32 KiB grants, split into the first 8 MiB and next 24 MiB. Use `--repeats`. |
| `legacy` (opt-in) | Four original allocator programs locally. Comparison mode also runs both original pathways programs with their fixed system libraries. |

Tables follow micron's maps benchmarks. Each section starts with `op`, `impl` and `N`. Use `--json` for one JSON object per line, `--output PATH` for either format, or `--save NAME` for a JSON array and matching human-readable `.bbench` file in `benches/results/` from the same measurements. Progress goes to stderr. Binaries live in `bin/benches/` and `bin/vs/`. Use `--no-build` after a runner build to reuse them. Set `--cpu` and `--other-cpu` to override automatic pinning. The second CPU handles remote frees.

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

##### Archived measurements

The hosted sweep compares **eight configurations at 18 request sizes and alignments**. It covers the pinned abcmalloc sweep and fibmalloc's fixed sizes from 16 B through 16 MiB, including 4 KiB and 64 KiB with matching alignment. The external allocators are glibc (system malloc), mimalloc, jemalloc, gperftools TCMalloc and oneTBB. Default fibmalloc, fibmalloc with a 16 MiB worker budget and 32 slots per supported small class, and abcmalloc `08b137fa36f7` use micron `e9d603dae6c2`. [Raw process results, build commands and library identities](research/benchmarks/allocation-profile/raw.json.gz)

###### Latency and cycles

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-comparison.github.png">
  <img alt="Paired warm elapsed time for each fibmalloc configuration divided by each of six reference allocators over all 18 cases" src="benches/charts/allocation-comparison.light.png">
</picture>

Each cell is the median of eight ratios, one per block, dividing fibmalloc's elapsed time by the reference allocator's time. Values below 1 favor fibmalloc. Blue and amber mark comparisons whose one-sided 95% bootstrap bounds both fall on the same side of parity. The bounds use 5,000 resamples of the matched blocks. [Per-size paired comparisons](research/benchmarks/allocation-profile/paired.csv)

Default fibmalloc's paired upper bound on elapsed time was below parity in **18 of 18** cases against both abcmalloc and oneTBB, **17** against jemalloc, **16** against mimalloc and **10** against glibc. TCMalloc led default fibmalloc in **13 cases**. Fibmalloc led TCMalloc for 64 KiB-aligned requests and ordinary 1, 4 and 16 MiB requests. The 32 B bounds included parity. [Elapsed-time ratios and bounds for every request](research/benchmarks/allocation-profile/paired.csv)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-cycles.github.png">
  <img alt="User-mode core cycles and elapsed nanoseconds per warm round trip across all 18 request cases" src="benches/charts/allocation-cycles.light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-latency.github.png">
  <img alt="Warm allocation, free and round-trip p50 and p99.9 latency for each allocator and request size" src="benches/charts/allocation-latency.light.png">
</picture>

Each warm round trip allocates one object, writes its first byte and frees it. The throughput loop records elapsed ns and hardware user-mode core cycles without per-call timers. Elapsed time includes kernel work and time spent descheduled. Separate fenced timestamp passes measure allocation, free and the complete round trip. Their tables report p1, p10, p50, p90, p95, p99, p99.5, p99.9, p99.99, and both median and observed maxima in reference ticks and calibrated ns. The empty timestamp bracket records the timer overhead. [Round-trip cycles and elapsed time](research/benchmarks/allocation-profile/roundtrip.csv) · [Per-call and cold percentiles](research/benchmarks/allocation-profile/latency.csv)

The 32 B and 4 KiB columns time one warm allocation/free pair. The p99.9 column times allocation alone. The memory columns show the cold process holding 32 MiB of ordinary 4 KiB requests.

| Allocator | 32 B pair (ns) | 4 KiB pair (ns) | 4 KiB pair (core cycles) | 4 KiB alloc p99.9 (ns) | Full RSS (MiB) | Payload / RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc | 9.87 | 18.77 | 49.7 | 40.5 | 42.2 | 75.9% |
| fibmalloc, 16 MiB budget | 12.34 | 13.54 | 50.2 | 32.5 | 42.7 | 74.9% |
| abcmalloc | 22.10 | 21.78 | 72.0 | 33.0 | 68.5 | 46.7% |
| glibc 2.43 | 9.43 | 26.66 | 79.4 | 40.5 | 36.3 | 88.2% |
| mimalloc 2.2.3 | 18.04 | 28.97 | 87.2 | 65.5 | 38.3 | 83.5% |
| jemalloc 5.3.0 | 21.56 | 22.62 | 64.2 | 94.7 | 38.0 | 84.3% |
| gperftools TCMalloc 2.18.1 | 9.67 | 10.90 | 29.4 | 36.7 | 40.3 | 79.4% |
| oneTBB 2022.3.0 | 24.66 | 26.12 | 72.8 | 47.3 | 47.4 | 67.5% |

###### Memory use, occupation and fragmentation

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-memory.github.png">
  <img alt="Full, peak and post-release RSS and requested bytes as a share of RSS for all eight configurations, plus published backing and occupation for the micron builds" src="benches/charts/allocation-memory.light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-fragmentation.github.png">
  <img alt="Unused grant capacity and extra published backing and RSS growth after fragmented refill" src="benches/charts/allocation-fragmentation.light.png">
</picture>

**Resident occupation** is live requested bytes divided by whole-process RSS. It includes the cost of the allocator, runtime and measurement buffers in the denominator. The three micron builds also report requested and granted bytes as percentages of the user backing returned by `abc::musage()`. **Internal fragmentation** is the unused fraction of live grant bytes that the provider reports as usable by its caller. The harness reads usable sizes outside the timed phases. Peak observed RSS is the largest kernel high-water mark or sampled `smaps_rollup` RSS through release. The snapshot table includes anonymous RSS, private dirty memory and virtual size. [Memory snapshots and occupation](research/benchmarks/allocation-profile/memory.csv)

The burst targets 32 MiB of requested payload, with a cap of 32,768 live allocations. The 16 MiB case uses four allocations for a 64 MiB burst. One run frees alternating blocks and refills with half as many requests of twice the size. A fresh process builds the same live size mix without the intervening frees. The table subtracts the fresh process's RSS growth from the refill process's RSS growth, using each process's own starting RSS. A negative delta means the fragmented history ended with less resident growth. [Fragmented and fresh-fill results](research/benchmarks/allocation-profile/fragmentation.csv)

At 32 MiB live in ordinary 4 KiB requests, the payload occupied **96.3%** of fibmalloc's published backing and **19.1%** of abcmalloc's. Alignment changed the resident cost. With 4 KiB-aligned requests, peak observed RSS reached **151.6 MiB** for default fibmalloc, **108.5 MiB** for abcmalloc and **54.3 MiB** for both mimalloc and jemalloc. At 32 KiB, default fibmalloc's RSS grew **23.9 MiB** more after fragmented refill than after fresh fill. The corresponding deltas were **18.0 MiB** for abcmalloc and **16.0 MiB** for glibc, mimalloc and TCMalloc. [Phase measurements](research/benchmarks/allocation-profile/memory.csv) · [Matched refill deltas](research/benchmarks/allocation-profile/fragmentation.csv)

###### Worker boot and first writes

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-cold.github.png">
  <img alt="Explicit worker boot time, median cold allocation with page writes, and cold-fill minor faults by request size" src="benches/charts/allocation-cold.light.png">
</picture>

The cold fill writes one byte on every system page intersecting each request. At 4 KiB, default fibmalloc recorded **67** minor faults during explicit boot and **9,635** during fill. Provisioning moved those counts to **4,947** and **4,909**. The glibc fill recorded **8,224** faults and mimalloc recorded **17**. The explicit boot panel covers the three micron builds. Pinned abcmalloc initializes on its first allocation. Each peer starts its cold workload after the loader and benchmark harness have initialized. [Boot and first-write measurements](research/benchmarks/allocation-profile/memory.csv)

###### Reproduce the figures

The figures show medians from **3,456 measured processes** across eight matched blocks on 10 December 2026. All ran on CPU 10 of a shared Core i7-5960X with Linux `7.3.6-200.fc44.x86_64` and GCC 16.2.1. Every provider ran once in each order position for each case. The host guard briefly suspended the 4 MiB group in block seven. All eight configurations and three modes were rerun for that group.

Warm timing, fragmented refill and fresh fill each start a new process. Each warm phase takes 1,000,000 samples through 64 KiB and 100,000 from 256 KiB through 16 MiB. The cold tables give the sample count and report tail percentiles when the burst contains observations beyond the requested rank.

These archived measurements used native provider entry points and the installed libraries from the original capture. The label TCMalloc in these figures refers to **gperftools**. To regenerate the figures from those measurements, use the [analysis script](scripts/allocation_analysis.py) with the archived input. It also reads the [earlier seven-block micron-only capture](research/benchmarks/allocation-profile/micron-only-7-blocks.json.gz).

```sh
python3 scripts/allocation_analysis.py research/benchmarks/allocation-profile/raw.json.gz
```

##### Testing & validation

Run the following targets from the repository root. The standalone build and its smoke tests need no systemd session. The larger test and benchmark targets use `scripts/guarded.sh` and require a systemd user session with cgroup v2, `flock`, GCC and binutils. The scripts export pinned inputs under `.build`, fetching missing revisions from GitHub. Comparisons and tests using the original compiler flags also use [abcmalloc](https://github.com/rfgplk/abcmalloc/tree/08b137fa36f75c73cf1ff38b4bf1e899bd855aad). A shared lock serializes compilation, tests and benchmarks. The scope limits resident memory, disables swap for the tests and caps CPU use at two cores. If the guard reports insufficient memory, wait for the host to recover and retry the target.

| Command | Coverage |
| --- | --- |
| `ninja abi` | Separate C caller, two C++ translation units, weak exports, tree oracles, worker policy fixtures, provisioning and remote free |
| `ninja check` | Original standalone tests and micron's native configuration matrix with shared-host endurance parameters |
| `ninja soak` | Four long soaks at 65,536,000 operations each, including all ten random seeds and both 16-worker tests |
| `ninja abcmalloc_tests` | Original standalone core, rigor and Doctor target groups. The single-thread soak uses the operation cap |
| `ninja cross` | Original ARMv7 and AArch64 matrix, Fibonacci oracles, slot batches and inspection offsets under QEMU |
| `ninja freestanding` | Default and all-options static executables using micron startup on amd64, i386, ARMv7 and AArch64 |
| `ninja bench` | Regular local benchmarks |
| `ninja bench_vs` | Matched comparisons with available peers |
| `ninja build_vs` | Build all six local allocator checkouts without running benchmarks |
| `ninja bench_allocations`, `ninja bench_allocations_vs` | Local or comparison allocation profiles |
| `ninja legacy` | All six original benchmark programs against each allocator |
| `ninja growth`, `ninja growth_vs` | Local or comparison first-write measurements through 32 MiB |
| `scripts/guarded.sh --bulk python3 scripts/check.py fib soak_serial_bulk --profile full` | The original 8 GiB, four-million-operation test, with live host-headroom monitoring |

The upstream `core/abcmalloc_leak` intentionally loops forever. The runner records CPU progress and resident pages during a timed observation. The other endurance tests accept their original default settings through `--profile full`. The benchmark sources live in `benches/general` and `benches`.

The test runners define `FIBMALLOC_LEGACY_SHEETS` for the upstream sheet, buddy and TLSF fixtures that instantiate those allocators directly.

##### Commit messages

Write one entry per line with a prefix, a space and a lowercase description. Use `+` for additions, `-` for removals, `*` for changes, `!` for fixes, `~` for refactors, `^` for performance work, `?` for tests, `=` for style, `@` for builds, `$` for CI and `%` for repository metadata. The `&` prefix accepts raw Git text. To enable the [commit checker](scripts/commit_msg.py) in a fresh checkout with the default Git hooks directory, run `ln -s ../../scripts/commit_msg.py .git/hooks/commit-msg`.

##### License

Fibmalloc is distributed under the [MIT License](LICENSE). The installed micron headers retain their [Boost Software License](https://github.com/rfgplk/micron.cpp/blob/e9d603dae6c27f52ae223e9c85fdaf2657fd4b0f/LICENSE_1_0.txt).
