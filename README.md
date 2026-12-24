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

**User-mode core cycles and retired instructions per warm round trip.** Each iteration allocates one object, writes its first byte and frees it. The aligned case requests 4,096 bytes with 4,096-byte alignment. Lower is better in every column. Cycles rounded to nearest integer. Benchmarks have been run on a machine simulating a realistic workload.

| Allocator | 32 B cycles | 32 B inst | 4 KiB cycles | 4 KiB inst | Aligned cycles | Aligned inst |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 32 | 61.00 | 32 | 60.75 | 38 | 74.75 |
| fibmalloc, 16 MiB | 32 | 61.00 | 32 | 60.75 | 38 | 74.75 |
| abcmalloc | 108 | 215.00 | 127 | 256.00 | 168 | 270.00 |
| gperftools TCMalloc | 44 | 82 | 47 | 85.02 | 92 | 126.02 |
| Google TCMalloc | 63 | 103 | 75 | 113.75 | 118 | 145.75 |
| snmalloc | 30 | 50.16 | 51 | 76.67 | 101 | 112.67 |
| rpmalloc | 30 | 48.35 | 49 | 84.00 | 95 | 128.00 |
| jemalloc | 43 | 73.29 | 68 | 107.02 | 113 | 146.91 |
| mimalloc | 63 | 101.93 | 93 | 168.70 | 213 | 295.70 |
| glibc | 38 | 75.00 | 126 | 247.00 | 313 | 511.00 |
| oneTBB | 173 | 257.00 | 175 | 269.00 | 300 | 340.00 |
| libumem | 141 | 267.00 | 145 | 274.00 | 819 | 1,071.00 |

These are medians of 12 rotating rounds of 1,000,000 operations on one core of a shared Intel Core i7-5960X. The hardware counted both events together. Cycles retain the exact median of the per-round averages. Instructions are rounded to two decimals. Run-to-run variation exceeds the last digits. Google TCMalloc ran with per-CPU caching active.

[Raw counts for all 432 loops](benches/results/unaligned/counters.csv) · [Mixed workloads](#benchmarks) · [Size and memory graphs](#benchmark-results) · [Disassembly and profiling](benches/results/unaligned/README.md#instructions-on-an-ordinary-32-b-hit)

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

Each worker serves ordinary allocations from its own windows. A compile-time Fibonacci forest describes the usable part of each window. A block splits into two smaller Fibonacci blocks, and when both siblings are free they coalesce into their parent.

| Request size | Allocation strategy |
| --- | --- |
| Below 4 KiB | Fixed-stride slots in a size-class run |
| 4 KiB through the ordinary allocation limit | Smallest sufficient Fibonacci rank |
| Above the ordinary allocation limit | Dedicated, demand-paged mapping |

The ordinary allocation limit depends on the target and configuration.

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


###### Allocation and lifetime

Each of the 25 small-object classes can cache up to 48 released slots per worker by default. A worker can immediately regrant its last small slot if it holds the requested class, or if its capacity is between the request and 1.5 times the request plus 31 bytes. The same cache can hold the last whole grant for another request of the same Fibonacci rank. The worker caches the request interval and the address of the live byte for an eligible grant. For a slot taken from a magazine it defers filling that entry until the slot comes back. Trimmed windows and temporal allocations use run accounting. A cached grant has a clear live byte until the worker reissues it. Guards, liveness flags, mapping metadata and remote-free state live outside the returned grant.

The shard tracks free nodes at each rank. A compile-time table tells it how many more requests of the current rank those nodes can satisfy. As that count falls, it prefaults a share of the next window on each new run. It publishes the window once all usable pages have been write-prefaulted. On Linux, batches can use `MADV_POPULATE_WRITE`. Older kernels use explicit first writes. An unexpected request that exhausts its rank can still pay for synchronous growth. [Linux madvise(2)](https://man7.org/linux/man-pages/man2/madvise.2.html)

On the ordinary cache-enabled path, an exhausted rank above eight pages can reclaim a retained window with no live slots. The search visits up to eight window links and examines up to two candidate windows. It preserves frozen windows, temporal and quarantined runs, and runs for explicitly provisioned slot classes. Returning cached runs to the Fibonacci tree lets their siblings coalesce on already prefaulted pages.

A remote free normally posts to the owner's inbox. The ordinary 64-bit threaded configuration fits 512 pointers into 4 KiB of cells. Each producer reserves a position and publishes a pointer. Only the owner can release a position for reuse. A producer that reserves a position and stalls leaves a gap that the owner must wait for during a snapshot drain. Ordinary polls can return immediately at that gap.

The bitmap in each run or dedicated mapping handles overflow without allocating. The pointer-only inbox also sends retirements through the bitmap to preserve the tombstone. Builds with sized scrubbing, Doctor or detailed inspection keep the full records, as do 32-bit builds. Those records include the pointer, claimed size and cell sequence number.

An explicit drain handles up to 64 releases. On the cache-enabled path a shallow poll handles one or two. With a deeper pointer backlog and no spills, the owner drains up to four entries every four arena lookups. Each outgoing remote free can defer one lookup, up to the number drained. This gives a worker time to reuse returned grants while exchanging objects with a peer. A worker that only allocates still polls every four lookups. With at least eight spills the owner handles up to four entries every second lookup.

At normal thread exit the owner drains pending frees before returning the shard to the pool. A thread that only frees other workers' grants can post directly without claiming a shard. This also handles micron's cleanup of thread arguments after the arena exit hook. Releases posted after the owner's drain can stay queued until another worker adopts the shard. Work on unrelated shards cannot drain them. When shrinking a pool, finish cross-thread releases before shutting down the owning workers if prompt reclamation matters.

Once a worker reaches its retention limit, empty high-water windows are unpublished when their live objects leave them. An active owner can also keep one full prefaulted backing for its next window. Explicit relinquish returns the specified window’s backing immediately. Each build publishes a read-only version 2 `FIBI` descriptor in the `.micron.fibmalloc` ELF section. It describes the offsets needed to inspect byte-per-slot liveness, runs, windows and dedicated mappings. The companion `.micron.fibmalloc.roots` section holds the process addresses relocated by the loader.

On a guarded x86-64 window, the live flags occupy 65,408 bytes of side metadata. Each grant changes one byte and leaves the neighboring slots independently readable. The public `abc::musage()` counter covers the mapped capacity of published windows and dedicated mappings. Process RSS also includes side metadata, pages touched while preparing the next window, and up to 2,093,056 bytes of unpublished spare backing per active owner on guarded x86-64.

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
| `FIBMALLOC_INBOX_SIZE` | `512` or `64` | Remote frees per worker before overflow. Use a power of two of at least 2. The 64-bit pointer inbox defaults to 512 entries of 8 bytes. Full records default to 64 entries of one cache line each. |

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

The [remote-free comparison](benches/results/threads-remote.md) covers 12 configurations and the previous fibmalloc build. In seven hosted rounds of 65,536 pairs per process, the 4 KiB exchange took **323.7 ns of worker CPU per pair**, down from 461.8 ns. Gperftools TCMalloc used 171.9 ns and pinned abcmalloc used 424.9 ns. The fibmalloc median fell from 834 to 378 ticks and p99.9 fell from 10,650 to 7,143 ticks. Peak RSS fell from 17,320 to 16,644 KiB.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/threads-remote.github.png">
  <img alt="Hosted release and replacement costs relative to abcmalloc and fibmalloc at 291e3af" src="benches/charts/threads-remote.light.png">
</picture>

The chart compares the new queue against abcmalloc and the 64-entry inbox at `291e3af`. Negative percentage changes in the [paired tables](benches/results/threads-remote.md#hosted-comparison) mean a lower cost. The host was heavily loaded. Small and mixed exchanges used less worker CPU time. Paired elapsed times rose by 6.7% and 8.4% respectively. In the [million-pair repeat](benches/results/threads-remote.md#million-pair-local-repeat), local CPU time rose by 0.5–1.5% and two-worker local 4 KiB p99.9 rose by 3.1%.

In the [freestanding comparison](benches/results/threads-remote.md#freestanding-comparison) with micron's own threading runtime, the median CPU cost of a 4 KiB exchange fell from 467.3 to 325.6 ns per pair. Pinned abcmalloc took 429.3 ns. The [16-worker rigor soaks](benches/results/threads-remote.md#correctness) passed in both runtimes.

Earlier results cover the [original 12 configurations](benches/results/threads-all.md), [optional diagnostics and polling controls](benches/results/threads.md) and a [million-pair local repeat](benches/results/threads.md#million-pair-local-repeat).

###### Latency and cycles

Each warm round trip allocates one object, writes its first byte and frees it. This broader sweep uses 100,000 samples per warm phase and a separate cycle-only run. The [main comparison](#comparison) counts cycles and instructions together over 1,000,000 round trips per process. The p99.9 column times allocation alone, including the fenced timestamp overhead. The two memory columns cover a separate cold fill holding 32 MiB of ordinary 4 KiB requests.

| Allocator | 64 KiB cycles | 4 KiB alloc p99.9 (ns) | Full RSS (MiB) | Payload / RSS |
| --- | ---: | ---: | ---: | ---: |
| fibmalloc | 31.6 | 36.0 | 42.5 | 75.3% |
| fibmalloc, 16 MiB | 31.6 | 36.0 | 43.1 | 74.3% |
| abcmalloc | 181.1 | 42.0 | 68.8 | 46.5% |
| gperftools TCMalloc | 47.2 | 29.0 | 40.7 | 78.6% |
| Google TCMalloc | 178.7 | 1367.0 | 40.0 | 79.9% |
| snmalloc | 58.0 | 51.0 | 37.1 | 86.4% |
| rpmalloc | 58.4 | 29.0 | 36.7 | 87.2% |
| jemalloc | 2646.2 | 94.0 | 38.4 | 83.2% |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-cycle-ratios.github.png">
  <img alt="User-mode core cycles per warm round trip for each fibmalloc configuration divided by each reference allocator at 18 sizes and alignments" src="benches/charts/allocation-cycle-ratios.light.png">
</picture>

Each cell shows the median of eight ratios, one per matched block. A value of 0.80 means fibmalloc used 20% fewer user-mode core cycles. Blue and amber mark cases where both one-sided 95% bootstrap bounds fell on the same side of 1 after 5,000 resamples. Gray means the bounds included 1. [Ratios and bounds for every request](benches/results/unaligned/size-sweep/paired.csv)

Default fibmalloc used fewer cycles than abcmalloc, gperftools, Google TCMalloc and jemalloc on **18 of 18 cases**. It led rpmalloc on 13 and snmalloc on 12. The loop reuses one object. With 128 live objects in the [mixed small trace](benches/results/unaligned/README.md#warm-workloads), median latency reached 117 ticks for fibmalloc, 102 for Google and 87 for both gperftools and snmalloc.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-cycles.github.png">
  <img alt="User-mode core cycles and elapsed nanoseconds per warm round trip across all 18 request cases" src="benches/charts/allocation-cycles.light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-latency.github.png">
  <img alt="Warm allocation, free and round-trip p50 and p99.9 latency for each allocator and request size" src="benches/charts/allocation-latency.light.png">
</picture>

The [round-trip table](benches/results/unaligned/size-sweep/roundtrip.csv) reports counter coverage, elapsed time and context switches. The [latency table](benches/results/unaligned/size-sweep/latency.csv) includes the empty timestamp bracket, warm allocation and free, and cold first writes.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-comparison.github.png">
  <img alt="Paired warm elapsed time for each fibmalloc configuration divided by each of six reference allocators over all 18 cases" src="benches/charts/allocation-comparison.light.png">
</picture>

The elapsed-time ratios use the same matched blocks and bootstrap procedure. Elapsed time includes kernel work and time spent descheduled. Scheduling delays on this shared host affected the short loops in particular.

###### Memory use, occupation and fragmentation

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-memory.github.png">
  <img alt="Full, peak and post-release RSS and requested bytes as a share of RSS for all eight configurations, plus published backing and occupation for the micron builds" src="benches/charts/allocation-memory.light.png">
</picture>

At 32 MiB live in ordinary 4 KiB requests, the payload occupied **96.3%** of fibmalloc's published user backing and **19.1%** of abcmalloc's. Whole-process RSS also includes metadata, the runtime and measurement buffers. With 4 KiB alignment, peak RSS through refill and release reached **98.4 MiB** for fibmalloc, **108.8 MiB** for abcmalloc and **56.8 MiB** for gperftools. [Memory snapshots](benches/results/unaligned/size-sweep/memory.csv)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-fragmentation.github.png">
  <img alt="Unused grant capacity and extra published backing and RSS growth after fragmented refill" src="benches/charts/allocation-fragmentation.light.png">
</picture>

Internal fragmentation is the unused fraction of live grant bytes. To measure the effect of reuse, one process frees alternating objects and refills with half as many requests of twice the size. A fresh process builds the same live size mix. The graphs compare RSS growth relative to each process's starting RSS. With 32 KiB requests, fragmented refill grew RSS by **23.9 MiB** more than fresh fill for fibmalloc and **16.0 MiB** more for gperftools. [Matched refill measurements](benches/results/unaligned/size-sweep/fragmentation.csv)

###### Worker boot and first writes

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benches/charts/allocation-cold.github.png">
  <img alt="Explicit worker boot time, median cold allocation with page writes, and cold-fill minor faults by request size" src="benches/charts/allocation-cold.light.png">
</picture>

The cold fill writes one byte on every system page that intersects a request. At 4 KiB, default fibmalloc recorded **67** minor faults during explicit boot and **9,635** during fill. Provisioning moved work to startup, with **4,947** faults at boot and **4,909** at fill. Pinned abcmalloc initializes on its first allocation. The other allocators start the cold workload after the loader and benchmark harness have initialized. [Boot and first-write measurements](benches/results/unaligned/size-sweep/memory.csv)

###### Reproduce the figures

The size sweep ran **3,456 processes** on CPU 6 of a shared Core i7-5960X. Each configuration ran in every order position once per case. Warm timing, fragmented refill and fresh fill each ran in a separate process. Each warm phase took 100,000 samples at every size. The cold burst targets 32 MiB with a cap of 32,768 live allocations and a minimum of four. The [22-workload comparison](#benchmarks) used a separate run with 1,000,000 samples per process.

Run these commands from the repository root with NumPy and Matplotlib installed. The [capture](benches/results/unaligned/size-sweep/raw.json.gz) includes process results, build commands and library identities. The [December 10 archive](research/benchmarks/allocation-profile/) retains the earlier measurements.

```sh
python3 scripts/workload_chart.py benches/results/unaligned/workloads.json \
  benches/results/unaligned/peers.json benches/results/unaligned/percpu.json
python3 scripts/allocation_analysis.py benches/results/unaligned/size-sweep/raw.json.gz \
  --results benches/results/unaligned/size-sweep
```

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
