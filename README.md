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

**Intel Core i7-5960X** · Latencies are in **nanoseconds**. Expand the section below each table for [TSC reference cycles](#benchmark-results).

<!-- /bench:processor -->

Each cell shows **p50 / p99.9** for one free and replacement allocation. The first number is the median. About one pair in 1,000 took longer than the second number. Mixed requests range from 1 to 512 bytes. Lower is better.

##### Single Threaded (with locking)

The main thread runs the test. Fibmalloc and abcmalloc use their thread-safe builds. The other allocators use their standard settings.

<!-- bench:locked -->

| Allocator | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: |
| **fibmalloc** | 27 / 50 | 27 / 61 | 36 / 78 |
| fibmalloc, 16 MiB | 27 / 58 | 36 / 74 | 39 / 76 |
| abcmalloc | 29 / 44 | 35 / 74 | 46 / 77 |
| gperftools TCMalloc | 21 / 28 | 22 / 35 | 31 / 40 |
| Google TCMalloc | 25 / 35 | 25 / 101 | 32 / 750 |
| snmalloc | 19 / 34 | 21 / 45 | 34 / 51 |
| rpmalloc | 21 / 28 | 23 / 40 | 32 / 145 |
| jemalloc | 23 / 55 | 23 / 228 | 31 / 115 |
| mimalloc | 28 / 45 | 21 / 49 | 45 / 78 |
| glibc | 21 / 37 | 21 / 62 | 29 / 50 |
| oneTBB | 34 / 55 | 41 / 93 | 54 / 113 |
| libumem | 35 / 58 | 42 / 61 | 41 / 69 |

<details>
<summary>p50 / p99.9 in TSC reference cycles</summary>

| Allocator | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: |
| **fibmalloc** | 81 / 150 | 81 / 183 | 108 / 234 |
| fibmalloc, 16 MiB | 81 / 174 | 108 / 222 | 117 / 228 |
| abcmalloc | 87 / 132 | 105 / 222 | 138 / 231 |
| gperftools TCMalloc | 63 / 84 | 66 / 105 | 93 / 120 |
| Google TCMalloc | 75 / 105 | 75 / 303 | 96 / 2,250 |
| snmalloc | 57 / 102 | 63 / 135 | 102 / 153 |
| rpmalloc | 63 / 84 | 69 / 120 | 96 / 435 |
| jemalloc | 69 / 165 | 69 / 684 | 93 / 345 |
| mimalloc | 84 / 135 | 63 / 147 | 135 / 234 |
| glibc | 63 / 111 | 63 / 186 | 87 / 150 |
| oneTBB | 102 / 165 | 123 / 279 | 162 / 339 |
| libumem | 105 / 174 | 126 / 183 | 123 / 207 |

</details>

<!-- /bench:locked -->

##### Single Threaded (locking OFF)

These two allocators support a single-threaded configuration in the [runner](scripts/bench.py). [Fibmalloc](#single-threaded-builds) compiles out its allocator locks. Abcmalloc skips the owner lookup on free but still locks its virtual address tables during growth.

<!-- bench:unlocked -->

| Allocator | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: |
| **fibmalloc** | 26 / 42 | 26 / 48 | 33 / 61 |
| fibmalloc, 16 MiB | 26 / 42 | 35 / 68 | 36 / 71 |
| abcmalloc | 27 / 36 | 34 / 73 | 45 / 63 |

<details>
<summary>p50 / p99.9 in TSC reference cycles</summary>

| Allocator | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: |
| **fibmalloc** | 78 / 126 | 78 / 144 | 99 / 183 |
| fibmalloc, 16 MiB | 78 / 126 | 105 / 204 | 108 / 213 |
| abcmalloc | 81 / 108 | 102 / 219 | 135 / 189 |

</details>

<!-- /bench:unlocked -->

##### Two Worker

Each worker frees its own objects in the **local** tests. In the **swap** tests, the two workers exchange batches of 256 pointers and free each other's objects.

<!-- bench:two -->

| Allocator | Local 32 B<br>p50 / p99.9 | Local mixed<br>p50 / p99.9 | Local 4 KiB<br>p50 / p99.9 | Swap 32 B<br>p50 / p99.9 | Swap mixed<br>p50 / p99.9 | Swap 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 31 / 76 | 35 / 79 | 42 / 114 | 86 / 499 | 74 / 397 | 65 / 381 |
| fibmalloc, 16 MiB | 31 / 80 | 41 / 99 | 45 / 113 | 81 / 488 | 92 / 435 | 83 / 405 |
| abcmalloc | 35 / 58 | 46 / 139 | 56 / 98 | 51 / 11,717 | 70 / 14,057 | 73 / 13,235 |
| gperftools TCMalloc | 24 / 54 | 24 / 334 | 34 / 151 | 23 / 82 | 50 / 640 | 35 / 106 |
| Google TCMalloc | 27 / 57 | 28 / 223 | 35 / 1,053 | 27 / 92 | 52 / 272 | 36 / 1,289 |
| snmalloc | 22 / 51 | 24 / 58 | 40 / 76 | 23 / 258 | 52 / 2,116 | 70 / 7,282 |
| rpmalloc | 23 / 35 | 25 / 52 | 34 / 186 | 23 / 96 | 83 / 225 | 41 / 1,873 |
| jemalloc | 26 / 83 | 25 / 291 | 33 / 104 | 25 / 87 | 50 / 1,080 | 33 / 175 |
| mimalloc | 32 / 61 | 24 / 60 | 57 / 87 | 126 / 1,798 | 90 / 1,501 | 59 / 4,355 |
| glibc | 24 / 46 | 24 / 98 | 52 / 96 | 23 / 109 | 52 / 1,256 | 378 / 44,887 |
| oneTBB | 42 / 75 | 48 / 106 | 64 / 141 | 90 / 1,578 | 99 / 1,614 | 245 / 620 |
| libumem | 42 / 97 | 48 / 321 | 47 / 89 | 43 / 110 | 73 / 3,598 | 57 / 158 |

<details>
<summary>p50 / p99.9 in TSC reference cycles</summary>

| Allocator | Local 32 B<br>p50 / p99.9 | Local mixed<br>p50 / p99.9 | Local 4 KiB<br>p50 / p99.9 | Swap 32 B<br>p50 / p99.9 | Swap mixed<br>p50 / p99.9 | Swap 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 93 / 228 | 105 / 237 | 126 / 342 | 258 / 1,497 | 222 / 1,192 | 195 / 1,143 |
| fibmalloc, 16 MiB | 93 / 240 | 123 / 297 | 135 / 339 | 243 / 1,464 | 276 / 1,305 | 249 / 1,216 |
| abcmalloc | 105 / 174 | 138 / 417 | 168 / 294 | 152 / 35,151 | 210 / 42,168 | 218 / 39,702 |
| gperftools TCMalloc | 72 / 162 | 72 / 1,002 | 102 / 453 | 69 / 246 | 150 / 1,920 | 105 / 318 |
| Google TCMalloc | 81 / 171 | 84 / 669 | 105 / 3,159 | 81 / 276 | 156 / 816 | 108 / 3,868 |
| snmalloc | 66 / 153 | 72 / 174 | 120 / 228 | 69 / 774 | 156 / 6,348 | 210 / 21,846 |
| rpmalloc | 69 / 105 | 75 / 156 | 102 / 558 | 69 / 288 | 249 / 675 | 123 / 5,619 |
| jemalloc | 78 / 249 | 75 / 873 | 99 / 312 | 75 / 261 | 150 / 3,240 | 99 / 525 |
| mimalloc | 96 / 183 | 72 / 180 | 172 / 260 | 378 / 5,394 | 270 / 4,503 | 177 / 13,065 |
| glibc | 72 / 138 | 72 / 294 | 156 / 288 | 69 / 327 | 156 / 3,768 | 1,134 / 134,655 |
| oneTBB | 126 / 225 | 144 / 318 | 192 / 424 | 270 / 4,734 | 297 / 4,842 | 735 / 1,860 |
| libumem | 126 / 291 | 144 / 963 | 141 / 267 | 129 / 330 | 220 / 10,794 | 172 / 474 |

</details>

<!-- /bench:two -->

##### 8 Worker

All eight workers run the same loop. In the swap tests, each worker passes its batch to the next worker in a ring. The eight workers run on distinct logical CPUs under a **shared two-core CPU quota**. Scheduling delays can affect the tail latencies.

<!-- bench:eight -->

| Allocator | Local 32 B<br>p50 / p99.9 | Local mixed<br>p50 / p99.9 | Local 4 KiB<br>p50 / p99.9 | Swap 32 B<br>p50 / p99.9 | Swap mixed<br>p50 / p99.9 | Swap 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 36 / 96 | 37 / 115 | 48 / 137 | 83 / 565 | 85 / 429 | 81 / 693 |
| fibmalloc, 16 MiB | 40 / 237 | 48 / 179 | 61 / 237 | 101 / 737 | 115 / 640 | 127 / 668 |
| abcmalloc | 44 / 79 | 56 / 210 | 62 / 193 | 77 / 7,657 | 114 / 9,228 | 119 / 8,060 |
| gperftools TCMalloc | 27 / 72 | 29 / 769 | 36 / 144 | 27 / 101 | 55 / 1,679 | 43 / 144 |
| Google TCMalloc | 33 / 75 | 35 / 350 | 41 / 1,537 | 33 / 160 | 57 / 438 | 45 / 1,834 |
| snmalloc | 27 / 64 | 28 / 75 | 44 / 85 | 29 / 360 | 59 / 2,411 | 95 / 9,273 |
| rpmalloc | 27 / 40 | 29 / 74 | 39 / 219 | 29 / 156 | 87 / 251 | 48 / 2,587 |
| jemalloc | 31 / 103 | 31 / 437 | 37 / 164 | 31 / 143 | 55 / 2,121 | 41 / 226 |
| mimalloc | 39 / 79 | 29 / 105 | 64 / 116 | 96 / 1,919 | 99 / 1,432 | 68 / 5,154 |
| glibc | 27 / 52 | 28 / 145 | 61 / 104 | 27 / 147 | 59 / 1,958 | 370 / 68,440 |
| oneTBB | 47 / 95 | 59 / 167 | 75 / 172 | 99 / 1,773 | 105 / 1,625 | 281 / 2,310 |
| libumem | 53 / 115 | 61 / 587 | 57 / 109 | 56 / 165 | 81 / 7,094 | 65 / 236 |

<details>
<summary>p50 / p99.9 in TSC reference cycles</summary>

| Allocator | Local 32 B<br>p50 / p99.9 | Local mixed<br>p50 / p99.9 | Local 4 KiB<br>p50 / p99.9 | Swap 32 B<br>p50 / p99.9 | Swap mixed<br>p50 / p99.9 | Swap 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 108 / 288 | 112 / 345 | 144 / 412 | 248 / 1,695 | 256 / 1,287 | 243 / 2,080 |
| fibmalloc, 16 MiB | 120 / 710 | 144 / 537 | 184 / 710 | 303 / 2,210 | 344 / 1,920 | 380 / 2,004 |
| abcmalloc | 132 / 236 | 168 / 630 | 186 / 580 | 232 / 22,971 | 342 / 27,684 | 356 / 24,180 |
| gperftools TCMalloc | 81 / 216 | 88 / 2,307 | 108 / 432 | 81 / 303 | 164 / 5,037 | 128 / 432 |
| Google TCMalloc | 100 / 224 | 104 / 1,050 | 124 / 4,611 | 100 / 480 | 171 / 1,314 | 136 / 5,502 |
| snmalloc | 80 / 192 | 84 / 224 | 132 / 256 | 88 / 1,080 | 176 / 7,232 | 284 / 27,819 |
| rpmalloc | 81 / 120 | 88 / 222 | 116 / 656 | 88 / 468 | 261 / 752 | 144 / 7,761 |
| jemalloc | 92 / 309 | 92 / 1,312 | 112 / 492 | 92 / 429 | 164 / 6,364 | 124 / 678 |
| mimalloc | 116 / 236 | 88 / 315 | 192 / 348 | 288 / 5,756 | 296 / 4,296 | 204 / 15,462 |
| glibc | 80 / 156 | 84 / 435 | 184 / 312 | 81 / 440 | 176 / 5,874 | 1,110 / 205,311 |
| oneTBB | 140 / 284 | 176 / 500 | 225 / 516 | 296 / 5,319 | 316 / 4,876 | 844 / 6,930 |
| libumem | 159 / 344 | 184 / 1,761 | 172 / 328 | 168 / 495 | 244 / 21,280 | 196 / 708 |

</details>

<!-- /bench:eight -->

These are medians over seven rounds. The default fibmalloc worker starts with a 64 KiB window. The [16 MiB build](benches/bench_provision.hpp) provisions 16 MiB per worker and prepares at least 32 slots in every small size class during startup.

**Latency charts** &nbsp; [Main thread](benches/charts/single.svg) · [Two workers](benches/charts/workers-2.svg) · [Eight workers](benches/charts/workers-8.svg)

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

`ninja standalone` runs the same command. The installer uses [micron 1.11 at `4db7f6d3`](https://github.com/rfgplk/micron.cpp/tree/4db7f6d3d4315a66c47e5a6dc6b9cf1a7ec12121) from a sibling `../micron` repository when it contains that commit. Otherwise it fetches the commit over HTTPS. The headers check for **`MICRON_ABI == 9`** at compile time. No system installation of micron is needed.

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

The [ABC compatibility review](COMPATIBILITY.md) for micron 1.11 covers Doctor repair and quarantine, sheet operations, configuration differences and [how to read Fibonacci windows](COMPATIBILITY.md#reading-a-fibmalloc-heap). Diagnostic checks require `ABCMALLOC_DOCTOR_HELP`. Add `MICRON_ABC_INSPECT_DETAILS` to publish additional inspection offsets.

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

**Local reuse.** A worker can reuse the last freed slot or block immediately if the next request fits. It also caches up to 48 slots in each of 25 size classes. When that cache is empty, the worker takes a free slot from a run of the requested size. If none is available, a bitmap identifies the smallest larger class with space. The extra capacity is limited to half the request plus 31 bytes. If no class fits, the worker starts a new run.

**Page allocation.** The worker rounds the number of 4 KiB units up to a Fibonacci number (1, 2, 3, 5, 8, …). For example, a 16 KiB request takes a 20 KiB block. The worker can split a 32 KiB block into 20 KiB and 12 KiB, then merge the two parts when both are free.

**Growth.** Each window initializes run metadata only for its usable pages. As space runs low, the worker prepares the next window in batches. It asks Linux to [prefault pages for writing](https://man7.org/linux/man-pages/man2/madvise.2.html) or writes to each page itself. Allocations can use the window only once all usable pages are ready, so a sudden increase in demand can delay a request.

**Cross-thread frees.** When another thread frees an object, it sends the pointer to the owner's inbox. If the inbox is full, the thread records the free in a bitmap without allocating memory. The owner can reuse the memory once it processes the free. At thread exit, the owner drains pending frees. Later frees may wait until another worker takes over the arena.

**Memory use.** Fibmalloc keeps [metadata](COMPATIBILITY.md#reading-a-fibmalloc-heap) outside the caller's memory. One byte per slot records whether it is in use. `abc::musage()` counts the capacity of published windows and dedicated mappings. Process RSS measures resident memory, including metadata, pages being prepared and any spare window the worker keeps for reuse.

###### Dedicated mappings

The default 64-bit build uses dedicated mappings above 256 KiB. Each arena can keep one freed mapping per power-of-two size bin, up to 128 MiB of capacity per entry. This cache survives worker exit and is independent of `FIBMALLOC_RETAIN_BYTES_PER_WORKER`. A workload that repeatedly fills several same-bin buffers can therefore pay mapping costs and first-write faults on every cycle. Keeping reusable buffers in the application can avoid that churn.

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
| `single` (opt-in) | Runs on the main thread with locking enabled and disabled. Select `solo-32`, `solo-mixed` or `solo-4k` with `--thread-trace`. |
| `threads` (opt-in) | Use `--workers 2` or `--workers 8` for local frees and cross-thread swaps. Without a count, it runs the original one- and two-worker traces. Each worker needs a distinct logical CPU. `--cpu` and `--other-cpu` select the first two. The runner prefers separate cores for the rest. |
| `allocations` | Per-size allocation, free and round-trip latency, first writes, fragmented refill and fresh fill. Use repeatable `--case`, `--blocks`, `--budget-mib` and `--resume`. |
| `growth` | First writes to 1,024 live 32 KiB grants, split into the first 8 MiB and next 24 MiB. Use `--repeats`. |
| `legacy` (opt-in) | Four original allocator programs locally. Comparison mode also runs both original pathways programs with their fixed system libraries. |

Use `--list` to see the traces for each worker count. Repeat `--thread-trace` to restrict the run. The sample count must divide evenly among workers. Both drivers report p50 and p99.9 in nanoseconds alongside the raw counter ticks. Add `--include-hpc` to run the default and 16 MiB configurations together.

The `bench_single`, `bench_threads` and `bench_eight` Ninja targets and their variants use `scripts/guarded.sh --small`. This profile limits the job to 768 MiB. It starts or resumes with 2 GiB available on the host, pauses below 1,792 MiB and stops below 1,536 MiB. Repeat any timing run interrupted by a pause.

On amd64, `threads --freestanding` links the driver with micron startup and uses `micron::auto_thread`, TLS and `micron::barrier`. The runner checks the ELF file for a dynamic loader and shared dependencies. The same loop, counters, sample sizes and output tables work in both modes. Keep these runs separate because barrier and thread costs differ. For a freestanding comparison use `--allocator abc` or pass a static build of the same driver with `--exe`. Preloaded libraries require the hosted driver.

###### Profiling small allocations

The [bitmap probe](benches/fib_bitmap.cpp) compares small allocations with the larger-class search enabled and disabled. It returns slots directly to their runs between batches so the next allocation has to consult the run bitmap. The 32-byte case spans both bitmap words. The mixed cases cover 16 classes. The fallback case starts with a 160-byte run and requests 128 bytes.

<!-- bench:bitmap -->

The [hardware counters](benches/hardware_counters.hpp) measured **user-mode CPU core cycles per allocation** on logical CPU 15. These [medians](benches/results/bitmap.bbench) cover 7 runs per setting of `FIBMALLOC_BITMAP_REUSE`. Each run averages cycles over allocation batches and excludes frees.

| Workload | Search on (default) | Search off |
| --- | ---: | ---: |
| 32 B | 21.30 | 21.17 |
| Mixed, 112 allocations | 21.82 | 21.74 |
| 128 B with a 160 B run available | 34.78 | 29.89 |
| Mixed, 512 allocations | 29.43 | 30.60 |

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

**Duck is optional and is not supplied by default.** Its source lives in [`micron.cpp/tools/src`](https://github.com/rfgplk/micron.cpp/tree/4db7f6d3d4315a66c47e5a6dc6b9cf1a7ec12121/tools/src). Follow the build instructions in micron.cpp and put `duck` on your PATH. Add `--duck` to either Python runner to build selected drivers with the matching manifest. The `single` group and `--freestanding` use the runner’s compiler commands directly. External allocator libraries still use their own build tools.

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

The [driver](benches/fib_threads.cpp) fills 256 slots per worker and runs 8,192 warmup pairs per worker. Each timed pair checks the first byte of the old object, frees it, allocates a replacement and writes its first byte. A single-threaded process measures 1,000,000 pairs on the main thread. The two- and eight-worker processes split 65,536 pairs evenly among the workers.

The [timer](benches/bench_common.hpp) reads the processor's timestamp counter (TSC) with a fenced `RDTSC` around each pair. The **TSC reference cycles** in the [comparison](#comparison) come directly from the recorded percentiles. They measure elapsed time at a fixed reference rate. The comparison driver does not record CPU core cycles. The [bitmap probe](#profiling-small-allocations) measures those separately.

The driver merges each process's latency histograms before computing p50 and p99.9. The tables show the median of each percentile over seven processes. The runner converts ticks to nanoseconds using the median of five measurements against `CLOCK_MONOTONIC_RAW` and rounds to the nearest nanosecond for display. For latencies above 65,535 ticks (about 22 µs here), the histogram reports the upper edge of each bin. The per-pair timers exclude batch barriers and the final drain of cross-thread frees.

###### Latency ratios

Each cell gives **p50 / p99.9** for default fibmalloc divided by the peer in that row. **0.80×** means fibmalloc took 20% less time, **1.00×** means equal time and **1.20×** means 20% more. Each ratio is the median of seven ratios computed within rounds that used the same seed. Dividing the rounded times in the [comparison](#comparison) can give a different result.

<!-- bench:ratios -->

<details open>
<summary>Single Threaded (with locking)</summary>

| Peer | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.00× / 0.98× | 0.75× / 0.84× | 0.92× / 1.01× |
| abcmalloc | 0.93× / 1.19× | 0.77× / 0.81× | 0.78× / 0.94× |
| gperftools TCMalloc | 1.29× / 1.85× | 1.23× / 1.71× | 1.16× / 1.95× |
| Google TCMalloc | 1.08× / 1.45× | 1.08× / 0.60× | 1.12× / 0.10× |
| snmalloc | 1.42× / 1.44× | 1.29× / 1.33× | 1.06× / 1.50× |
| rpmalloc | 1.29× / 1.81× | 1.17× / 1.52× | 1.12× / 0.54× |
| jemalloc | 1.17× / 0.93× | 1.17× / 0.27× | 1.16× / 0.70× |
| mimalloc | 0.96× / 1.09× | 1.29× / 1.27× | 0.80× / 0.95× |
| glibc | 1.29× / 1.32× | 1.29× / 1.00× | 1.24× / 1.50× |
| oneTBB | 0.79× / 0.91× | 0.66× / 0.66× | 0.67× / 0.62× |
| libumem | 0.77× / 0.92× | 0.64× / 1.00× | 0.88× / 1.13× |

</details>

<details>
<summary>Single Threaded (locking OFF)</summary>

| Peer | 32 B<br>p50 / p99.9 | Mixed<br>p50 / p99.9 | 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.00× / 1.00× | 0.74× / 0.71× | 0.92× / 0.86× |
| abcmalloc | 0.96× / 1.17× | 0.76× / 0.67× | 0.73× / 0.95× |

</details>

<details>
<summary>Two Worker</summary>

| Peer | Local 32 B<br>p50 / p99.9 | Local mixed<br>p50 / p99.9 | Local 4 KiB<br>p50 / p99.9 | Swap 32 B<br>p50 / p99.9 | Swap mixed<br>p50 / p99.9 | Swap 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.00× / 1.00× | 0.85× / 0.80× | 0.93× / 1.08× | 0.99× / 1.03× | 0.78× / 0.91× | 0.82× / 0.93× |
| abcmalloc | 0.91× / 1.30× | 0.79× / 0.77× | 0.79× / 1.16× | 1.70× / 0.04× | 0.98× / 0.03× | 0.92× / 0.03× |
| gperftools TCMalloc | 1.32× / 1.45× | 1.38× / 0.25× | 1.24× / 1.16× | 3.91× / 5.84× | 1.48× / 0.64× | 1.82× / 3.51× |
| Google TCMalloc | 1.15× / 1.37× | 1.17× / 0.35× | 1.17× / 0.11× | 3.30× / 5.77× | 1.42× / 1.46× | 1.81× / 0.31× |
| snmalloc | 1.43× / 1.42× | 1.46× / 1.36× | 1.08× / 1.43× | 3.74× / 1.96× | 1.35× / 0.19× | 0.94× / 0.05× |
| rpmalloc | 1.38× / 2.22× | 1.35× / 1.58× | 1.21× / 0.63× | 3.74× / 4.78× | 0.87× / 1.74× | 1.60× / 0.21× |
| jemalloc | 1.22× / 1.09× | 1.30× / 0.28× | 1.24× / 0.90× | 3.62× / 5.60× | 1.48× / 0.37× | 1.97× / 2.30× |
| mimalloc | 0.97× / 1.23× | 1.38× / 1.17× | 0.77× / 0.98× | 0.65× / 0.28× | 0.78× / 0.26× | 1.21× / 0.10× |
| glibc | 1.32× / 1.65× | 1.40× / 0.82× | 0.79× / 1.00× | 3.71× / 4.61× | 1.42× / 0.30× | 0.17× / 0.01× |
| oneTBB | 0.78× / 1.08× | 0.69× / 0.73× | 0.69× / 0.77× | 0.96× / 0.29× | 0.77× / 0.24× | 0.29× / 0.64× |
| libumem | 0.76× / 0.82× | 0.67× / 0.23× | 0.89× / 1.19× | 2.00× / 4.61× | 1.03× / 0.11× | 1.19× / 2.97× |

</details>

<details>
<summary>8 Worker</summary>

| Peer | Local 32 B<br>p50 / p99.9 | Local mixed<br>p50 / p99.9 | Local 4 KiB<br>p50 / p99.9 | Swap 32 B<br>p50 / p99.9 | Swap mixed<br>p50 / p99.9 | Swap 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 0.90× / 0.41× | 0.78× / 0.56× | 0.77× / 0.66× | 0.79× / 0.77× | 0.73× / 0.72× | 0.71× / 1.04× |
| abcmalloc | 0.84× / 1.33× | 0.67× / 0.47× | 0.74× / 0.96× | 0.98× / 0.09× | 0.77× / 0.05× | 0.72× / 0.09× |
| gperftools TCMalloc | 1.33× / 1.33× | 1.25× / 0.15× | 1.30× / 1.29× | 3.06× / 5.59× | 1.60× / 0.27× | 1.93× / 4.81× |
| Google TCMalloc | 1.08× / 1.32× | 1.08× / 0.30× | 1.16× / 0.09× | 2.48× / 3.53× | 1.52× / 0.99× | 1.79× / 0.38× |
| snmalloc | 1.38× / 1.55× | 1.30× / 1.64× | 1.09× / 1.31× | 2.82× / 1.46× | 1.43× / 0.17× | 0.86× / 0.07× |
| rpmalloc | 1.33× / 2.71× | 1.27× / 1.53× | 1.23× / 0.63× | 2.82× / 3.54× | 0.98× / 1.72× | 1.75× / 0.22× |
| jemalloc | 1.22× / 0.93× | 1.22× / 0.29× | 1.26× / 0.72× | 2.70× / 3.44× | 1.60× / 0.19× | 2.00× / 2.36× |
| mimalloc | 0.93× / 1.35× | 1.25× / 1.06× | 0.73× / 1.03× | 0.84× / 0.29× | 0.86× / 0.30× | 1.20× / 0.10× |
| glibc | 1.35× / 1.89× | 1.30× / 0.70× | 0.77× / 1.35× | 2.95× / 3.85× | 1.49× / 0.21× | 0.23× / 0.01× |
| oneTBB | 0.77× / 1.20× | 0.62× / 0.73× | 0.63× / 0.82× | 0.84× / 0.31× | 0.82× / 0.27× | 0.29× / 0.80× |
| libumem | 0.68× / 0.84× | 0.60× / 0.20× | 0.81× / 1.20× | 1.48× / 3.42× | 1.05× / 0.06× | 1.25× / 3.54× |

</details>

<details>
<summary>Freestanding results</summary>

| Peer | Local 32 B<br>p50 / p99.9 | Local mixed<br>p50 / p99.9 | Local 4 KiB<br>p50 / p99.9 | Swap 32 B<br>p50 / p99.9 | Swap mixed<br>p50 / p99.9 | Swap 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| abcmalloc | 0.90× / 1.88× | 0.76× / 0.78× | 0.75× / 0.97× | 1.27× / 0.05× | 1.01× / 0.04× | 1.10× / 0.02× |

</details>

<!-- /bench:ratios -->

###### CPU and elapsed time

Each group shows **CPU / elapsed time** in nanoseconds per pair, followed by the [paired ratios](#latency-ratios) for the same two metrics. CPU time adds the workers' CPU times. Elapsed time runs from the first worker's start to the last worker's finish and includes time spent off CPU. Both cover batch exchanges and the final drain. The shared host and two-core quota particularly affected waits at the barriers. The worker runs fall below the [runner's](scripts/bench.py) one-million-pair threshold for performance claims.

<!-- bench:timing -->

<details>
<summary>Single Threaded (with locking)</summary>

| Allocator | 32 B | Mixed | 4 KiB |
| --- | ---: | ---: | ---: |
| **fibmalloc** | 42.0 / 42.2 | 44.3 / 44.5 | 50.3 / 50.4 |
| fibmalloc, 16 MiB | 42.7 / 42.8 | 53.0 / 53.2 | 54.4 / 54.6 |
| abcmalloc | 43.7 / 43.8 | 51.4 / 51.5 | 60.6 / 60.8 |
| gperftools TCMalloc | 33.7 / 33.8 | 37.9 / 38.0 | 44.4 / 44.6 |
| Google TCMalloc | 37.9 / 38.0 | 42.9 / 43.0 | 47.7 / 47.8 |
| snmalloc | 32.5 / 32.6 | 37.6 / 37.7 | 47.7 / 47.9 |
| rpmalloc | 34.0 / 34.1 | 39.7 / 39.8 | 45.4 / 45.6 |
| jemalloc | 36.3 / 36.5 | 40.1 / 40.2 | 46.6 / 46.8 |
| mimalloc | 41.7 / 41.8 | 38.4 / 38.5 | 59.0 / 59.2 |
| glibc | 34.5 / 34.6 | 37.1 / 37.2 | 42.7 / 42.8 |
| oneTBB | 46.9 / 47.1 | 58.5 / 58.7 | 71.5 / 71.7 |
| libumem | 48.2 / 48.3 | 56.1 / 56.3 | 54.0 / 54.2 |

**CPU / elapsed time relative to each peer**

| Peer | 32 B | Mixed | 4 KiB |
| --- | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 0.99× / 0.99× | 0.84× / 0.84× | 0.93× / 0.93× |
| abcmalloc | 0.97× / 0.97× | 0.86× / 0.86× | 0.84× / 0.84× |
| gperftools TCMalloc | 1.25× / 1.25× | 1.17× / 1.17× | 1.13× / 1.13× |
| Google TCMalloc | 1.11× / 1.11× | 1.03× / 1.03× | 1.05× / 1.05× |
| snmalloc | 1.29× / 1.29× | 1.18× / 1.18× | 1.05× / 1.05× |
| rpmalloc | 1.24× / 1.24× | 1.12× / 1.11× | 1.11× / 1.11× |
| jemalloc | 1.16× / 1.16× | 1.10× / 1.10× | 1.08× / 1.08× |
| mimalloc | 1.01× / 1.01× | 1.15× / 1.15× | 0.85× / 0.85× |
| glibc | 1.22× / 1.22× | 1.19× / 1.19× | 1.18× / 1.18× |
| oneTBB | 0.90× / 0.90× | 0.76× / 0.76× | 0.70× / 0.70× |
| libumem | 0.87× / 0.87× | 0.79× / 0.79× | 0.93× / 0.93× |

</details>

<details>
<summary>Single Threaded (locking OFF)</summary>

| Allocator | 32 B | Mixed | 4 KiB |
| --- | ---: | ---: | ---: |
| **fibmalloc** | 39.4 / 39.6 | 42.5 / 42.7 | 47.0 / 47.2 |
| fibmalloc, 16 MiB | 39.6 / 39.7 | 52.3 / 52.5 | 50.4 / 50.6 |
| abcmalloc | 41.3 / 41.4 | 50.2 / 50.4 | 60.2 / 60.3 |

**CPU / elapsed time relative to each peer**

| Peer | 32 B | Mixed | 4 KiB |
| --- | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.00× / 1.00× | 0.81× / 0.81× | 0.93× / 0.93× |
| abcmalloc | 0.95× / 0.95× | 0.85× / 0.85× | 0.78× / 0.78× |

</details>

<details>
<summary>Two Worker</summary>

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 47.3 / 25.4 | 54.2 / 28.6 | 58.2 / 32.2 | 138.7 / 74.5 | 132.9 / 72.1 | 123.1 / 66.3 |
| fibmalloc, 16 MiB | 46.2 / 25.3 | 61.0 / 34.3 | 63.7 / 36.1 | 133.3 / 72.0 | 151.9 / 79.4 | 143.9 / 79.2 |
| abcmalloc | 53.9 / 31.7 | 66.4 / 36.1 | 71.0 / 42.9 | 128.4 / 78.8 | 150.3 / 94.3 | 171.5 / 105.6 |
| gperftools TCMalloc | 39.4 / 22.0 | 46.4 / 25.0 | 50.3 / 26.4 | 44.7 / 23.1 | 82.6 / 44.1 | 56.3 / 28.6 |
| Google TCMalloc | 45.8 / 26.3 | 51.2 / 29.1 | 54.2 / 29.2 | 54.1 / 28.7 | 84.3 / 43.6 | 65.7 / 34.9 |
| snmalloc | 38.1 / 21.0 | 43.7 / 24.6 | 56.0 / 31.1 | 46.1 / 24.3 | 105.3 / 56.9 | 193.3 / 121.7 |
| rpmalloc | 40.6 / 22.6 | 45.4 / 25.2 | 50.5 / 27.2 | 47.7 / 25.6 | 110.4 / 56.7 | 112.5 / 59.1 |
| jemalloc | 42.0 / 23.2 | 46.5 / 26.1 | 52.4 / 28.6 | 46.7 / 23.7 | 77.1 / 39.7 | 60.7 / 31.0 |
| mimalloc | 50.5 / 28.7 | 44.4 / 25.1 | 71.6 / 40.3 | 142.5 / 72.8 | 151.3 / 80.4 | 136.5 / 76.2 |
| glibc | 39.6 / 21.6 | 44.2 / 24.4 | 67.8 / 37.3 | 44.0 / 22.4 | 96.9 / 50.1 | 960.9 / 562.3 |
| oneTBB | 59.3 / 32.9 | 67.3 / 37.5 | 84.4 / 50.8 | 126.7 / 65.8 | 156.1 / 81.2 | 270.5 / 142.3 |
| libumem | 60.4 / 31.4 | 69.8 / 40.0 | 64.9 / 40.3 | 67.6 / 35.0 | 116.7 / 64.1 | 81.8 / 41.9 |

**CPU / elapsed time relative to each peer**

| Peer | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 1.02× / 1.01× | 0.90× / 0.85× | 0.93× / 0.92× | 1.02× / 1.04× | 0.89× / 0.92× | 0.86× / 0.84× |
| abcmalloc | 0.95× / 0.95× | 0.90× / 0.81× | 0.86× / 0.78× | 1.12× / 0.96× | 0.83× / 0.77× | 0.68× / 0.59× |
| gperftools TCMalloc | 1.21× / 1.21× | 1.17× / 1.14× | 1.15× / 1.16× | 3.08× / 3.25× | 1.62× / 1.68× | 2.18× / 2.25× |
| Google TCMalloc | 1.06× / 1.04× | 1.05× / 1.01× | 1.06× / 1.05× | 2.67× / 2.72× | 1.58× / 1.67× | 1.84× / 1.79× |
| snmalloc | 1.24× / 1.22× | 1.25× / 1.23× | 1.05× / 1.05× | 2.94× / 3.05× | 1.24× / 1.32× | 0.63× / 0.52× |
| rpmalloc | 1.19× / 1.15× | 1.20× / 1.15× | 1.15× / 1.11× | 2.87× / 2.91× | 1.15× / 1.32× | 1.09× / 1.12× |
| jemalloc | 1.16× / 1.13× | 1.18× / 1.13× | 1.10× / 1.10× | 2.97× / 3.09× | 1.72× / 1.83× | 2.05× / 2.01× |
| mimalloc | 0.97× / 0.95× | 1.22× / 1.18× | 0.84× / 0.83× | 0.98× / 1.03× | 0.83× / 0.89× | 0.90× / 0.87× |
| glibc | 1.19× / 1.22× | 1.25× / 1.21× | 0.83× / 0.81× | 3.12× / 3.28× | 1.38× / 1.47× | 0.13× / 0.12× |
| oneTBB | 0.86× / 0.85× | 0.81× / 0.77× | 0.71× / 0.66× | 1.11× / 1.15× | 0.88× / 0.91× | 0.46× / 0.44× |
| libumem | 0.85× / 0.84× | 0.78× / 0.72× | 0.92× / 0.84× | 2.14× / 2.23× | 1.14× / 1.12× | 1.44× / 1.45× |

</details>

<details>
<summary>8 Worker</summary>

| Allocator | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 54.5 / 8.3 | 60.9 / 8.7 | 67.4 / 10.0 | 147.9 / 24.3 | 152.6 / 22.3 | 164.2 / 27.2 |
| fibmalloc, 16 MiB | 78.5 / 18.5 | 82.5 / 16.7 | 98.2 / 17.1 | 180.6 / 38.4 | 198.3 / 36.3 | 232.0 / 40.6 |
| abcmalloc | 64.8 / 10.4 | 88.0 / 16.5 | 82.7 / 16.5 | 186.2 / 31.1 | 234.0 / 38.4 | 243.4 / 40.3 |
| gperftools TCMalloc | 46.9 / 7.2 | 57.7 / 8.7 | 55.2 / 8.8 | 61.5 / 8.9 | 110.3 / 17.1 | 77.9 / 10.8 |
| Google TCMalloc | 54.7 / 7.8 | 61.4 / 8.8 | 67.5 / 9.3 | 74.8 / 11.8 | 101.9 / 15.2 | 93.0 / 15.2 |
| snmalloc | 45.4 / 6.7 | 52.2 / 7.4 | 64.3 / 9.3 | 64.4 / 9.3 | 128.3 / 19.1 | 250.9 / 68.1 |
| rpmalloc | 44.5 / 7.0 | 52.1 / 7.8 | 59.5 / 9.1 | 66.5 / 10.5 | 126.6 / 18.3 | 144.3 / 22.0 |
| jemalloc | 48.9 / 7.7 | 54.9 / 8.5 | 60.7 / 8.7 | 64.3 / 8.8 | 101.8 / 16.3 | 80.4 / 11.2 |
| mimalloc | 58.2 / 8.7 | 53.0 / 7.8 | 83.8 / 11.7 | 152.0 / 21.2 | 173.9 / 25.8 | 171.0 / 26.6 |
| glibc | 44.1 / 6.3 | 51.0 / 7.4 | 82.3 / 11.4 | 62.4 / 8.9 | 131.6 / 20.0 | 1,294.5 / 362.0 |
| oneTBB | 67.3 / 10.5 | 81.1 / 11.8 | 102.8 / 14.9 | 149.2 / 22.1 | 174.6 / 27.2 | 337.1 / 64.8 |
| libumem | 75.0 / 12.0 | 87.8 / 13.0 | 77.5 / 12.5 | 98.0 / 15.4 | 151.6 / 30.2 | 103.8 / 19.2 |

**CPU / elapsed time relative to each peer**

| Peer | Local 32 B | Local mixed | Local 4 KiB | Swap 32 B | Swap mixed | Swap 4 KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fibmalloc, 16 MiB | 0.69× / 0.43× | 0.74× / 0.49× | 0.71× / 0.56× | 0.81× / 0.70× | 0.77× / 0.63× | 0.76× / 0.70× |
| abcmalloc | 0.86× / 0.71× | 0.70× / 0.58× | 0.78× / 0.61× | 0.79× / 0.82× | 0.67× / 0.58× | 0.72× / 0.79× |
| gperftools TCMalloc | 1.17× / 1.26× | 1.04× / 1.04× | 1.20× / 1.03× | 2.48× / 2.76× | 1.37× / 1.26× | 2.09× / 2.38× |
| Google TCMalloc | 1.01× / 1.08× | 0.99× / 0.98× | 1.02× / 1.01× | 1.97× / 2.33× | 1.48× / 1.45× | 1.82× / 1.91× |
| snmalloc | 1.23× / 1.26× | 1.17× / 1.21× | 1.06× / 1.05× | 2.28× / 2.67× | 1.20× / 1.19× | 0.65× / 0.46× |
| rpmalloc | 1.21× / 1.20× | 1.16× / 1.17× | 1.12× / 1.08× | 2.30× / 2.33× | 1.20× / 1.24× | 1.22× / 1.21× |
| jemalloc | 1.10× / 1.12× | 1.11× / 1.09× | 1.11× / 1.08× | 2.33× / 2.82× | 1.47× / 1.27× | 2.05× / 2.32× |
| mimalloc | 0.94× / 1.03× | 1.15× / 1.08× | 0.78× / 0.79× | 0.99× / 1.16× | 0.88× / 0.85× | 1.01× / 1.06× |
| glibc | 1.23× / 1.21× | 1.17× / 1.18× | 0.84× / 0.89× | 2.37× / 2.82× | 1.18× / 1.08× | 0.14× / 0.07× |
| oneTBB | 0.81× / 0.78× | 0.74× / 0.74× | 0.66× / 0.67× | 1.02× / 1.18× | 0.87× / 0.85× | 0.46× / 0.46× |
| libumem | 0.73× / 0.69× | 0.69× / 0.63× | 0.88× / 0.80× | 1.53× / 1.65× | 1.00× / 0.71× | 1.59× / 1.71× |

</details>

<!-- /bench:timing -->

###### Worker boot and first writes

For the local 4 KiB test, **boot** measures arena setup, including any [provisioning](#provisioning-a-worker). **Fill** measures the first 256 allocations and first-byte writes per worker, before warmup. Each phase reports the slowest worker's time and the total minor page faults. Peak RSS covers the whole process, including the benchmark's storage.

<!-- bench:boot -->

| Workers | Allocator | Boot µs | Boot faults | Fill µs | Fill faults | Peak RSS (KiB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1, locking on | **fibmalloc** | 72.4 | 37 | 885.8 | 746 | 7,512 |
| 1, locking on | fibmalloc, 16 MiB | 4,279.2 | 4,950 | 21.5 | 0 | 24,192 |
| 1, locking on | abcmalloc | 100.5 | 44 | 674.8 | 515 | 6,664 |
| 1, locking off | **fibmalloc** | 60.9 | 35 | 880.9 | 746 | 7,484 |
| 1, locking off | fibmalloc, 16 MiB | 4,270.9 | 4,948 | 21.0 | 0 | 24,176 |
| 1, locking off | abcmalloc | 104.3 | 45 | 669.8 | 515 | 6,604 |
| 2 | **fibmalloc** | 119.8 | 73 | 1,150.2 | 1,493 | 11,104 |
| 2 | fibmalloc, 16 MiB | 8,749.2 | 9,898 | 28.2 | 1 | 44,448 |
| 2 | abcmalloc | 174.7 | 88 | 952.7 | 1,031 | 9,336 |
| 8 | **fibmalloc** | 487.1 | 274 | 3,476.9 | 5,972 | 29,768 |
| 8 | fibmalloc, 16 MiB | 44,810.3 | 39,570 | 68.3 | 4 | 163,124 |
| 8 | abcmalloc | 643.8 | 329 | 1,358.3 | 4,124 | 22,616 |

<!-- /bench:boot -->

The full tables include p50, p99.9, CPU and elapsed time, peak and retained RSS, and startup costs for every allocator.

[Single-threaded results](benches/results/single.bbench) · [Two-worker results](benches/results/workers-2.bbench) · [Eight-worker results](benches/results/workers-8.bbench)

###### Freestanding results

The [static amd64 comparison](benches/results/workers-native.json) uses two micron threads and a micron barrier. These cells show **p50 / p99.9 latency in nanoseconds** using the same local and swap tests.

<!-- bench:native -->

| Allocator | Local 32 B<br>p50 / p99.9 | Local mixed<br>p50 / p99.9 | Local 4 KiB<br>p50 / p99.9 | Swap 32 B<br>p50 / p99.9 | Swap mixed<br>p50 / p99.9 | Swap 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 35 / 80 | 35 / 84 | 44 / 108 | 85 / 507 | 91 / 413 | 72 / 371 |
| abcmalloc | 39 / 43 | 45 / 108 | 59 / 120 | 67 / 10,619 | 92 / 9,894 | 66 / 19,439 |

<details>
<summary>p50 / p99.9 in TSC reference cycles</summary>

| Allocator | Local 32 B<br>p50 / p99.9 | Local mixed<br>p50 / p99.9 | Local 4 KiB<br>p50 / p99.9 | Swap 32 B<br>p50 / p99.9 | Swap mixed<br>p50 / p99.9 | Swap 4 KiB<br>p50 / p99.9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **fibmalloc** | 104 / 240 | 104 / 252 | 132 / 324 | 255 / 1,520 | 273 / 1,240 | 216 / 1,113 |
| abcmalloc | 116 / 128 | 136 / 324 | 176 / 360 | 200 / 31,854 | 276 / 29,680 | 198 / 58,311 |

</details>

<!-- /bench:native -->

###### Reproduce the results

<!-- bench:host -->

The 24 December 2026 measurements used Intel Core i7-5960X CPU @ 3.00GHz and `g++ (GCC) 16.2.1 20261029 (Red Hat 16.2.1-3)`. The eight workers used logical CPUs 15, 14, 13, 12, 11, 10, 9, 8. The smaller runs used the first one or two of these CPUs. All fibmalloc builds used the same [headers](src) (SHA-256 prefix `41436ce81d1d`). Fibmalloc and [pinned abcmalloc](https://github.com/rfgplk/abcmalloc/tree/08b137fa36f75c73cf1ff38b4bf1e899bd855aad) used their inline C++ APIs. The runner verified the `malloc` and `free` bindings for all nine external allocators.

<!-- /bench:host -->

The single-threaded driver checks the locking mode at compile time. For abcmalloc the [runner](scripts/bench.py) generates a configuration header that sets `__default_multithread_safe` to `false`. Fibmalloc accepts `-DMICRON_ABC_SINGLE_THREADED` directly.

Install the [comparison providers](#comparison-providers) and build their libraries with `ninja build_vs`. On an amd64 host with at least eight available logical CPUs, run the following command from the repository root.

```sh
python3 scripts/rebake_benches.py
```

The [script](scripts/rebake_benches.py) rebuilds the drivers, runs each group under the small benchmark guard, and checks the paired samples before replacing the captures, charts and README tables. It sets `GLIBC_TUNABLES=glibc.pthread.rseq=0` for Google TCMalloc's per-CPU caches. Each round uses the same seed across allocators and rotates their order. Add `--cpu 15 --other-cpu 14` to select the first two CPUs explicitly. Use `--render-only` to rebuild the reports from the saved measurements without running the benchmarks.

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

The test runners define `FIBMALLOC_LEGACY_SHEETS` for the upstream sheet, buddy and TLSF fixtures that instantiate those allocators directly.

##### License

Fibmalloc is distributed under the [MIT License](LICENSE). The installed micron headers retain their [Boost Software License](https://github.com/rfgplk/micron.cpp/blob/e9d603dae6c27f52ae223e9c85fdaf2657fd4b0f/LICENSE_1_0.txt).
