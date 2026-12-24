// Distributed under the MIT License.
// See LICENSE for details.
#include "latency.hpp"
#include <barrier>
#include <sys/resource.h>
#include <thread>
#ifndef FIBMALLOC_BENCH_EXTERNAL_C
#include <cmalloc.hpp>
static_assert(abc::__default_multithread_safe);
#endif

namespace
{
using namespace abcmalloc_bench;
constexpr unsigned batch = 256;

struct alignas(64) lane {
  void *items[batch]{};
  histogram latency{};
  tick_count boot{}, cold{}, start{}, finish{}, cpu{};
  long boot_faults{}, cold_faults{}, faults{}, switches{};
};

lane lanes[2];

void *
obtain(unsigned n)
{
#ifdef FIBMALLOC_BENCH_EXTERNAL_C
  auto *p = std::malloc(n);
#else
  auto *p = abc::alloc(n);
#endif
  if ( !p ) std::abort();
  *static_cast<volatile unsigned char *>(p) = 42;
  return p;
}

void
release(void *p)
{
  if ( *static_cast<volatile unsigned char *>(p) != 42 ) std::abort();
#ifdef FIBMALLOC_BENCH_EXTERNAL_C
  std::free(p);
#else
  abc::dealloc(static_cast<byte *>(p));
#endif
}

tick_count
cpu_ns()
{
  timespec ts{};
  clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts);
  return ts.tv_sec * 1'000'000'000ULL + ts.tv_nsec;
}
}      // namespace

int
main(int argc, char **argv)
{
  if ( argc == 2 && !std::strcmp(argv[1], "--probe") ) return 0;
  if ( argc != 6 ) return 2;
  const char *trace = argv[1];
  const bool exchange = !std::strncmp(trace, "swap-", 5);
  const unsigned workers = !std::strncmp(trace, "solo-", 5) ? 1 : 2;
  if ( !exchange && workers == 2 && std::strncmp(trace, "dual-", 5) ) return 2;
  const char *size = trace + 5;
  const unsigned fixed = !std::strcmp(size, "32") ? 32 : !std::strcmp(size, "4k") ? 4096 : 0;
  const unsigned total = std::strtoul(argv[2], nullptr, 10);
  if ( (!fixed && std::strcmp(size, "mixed")) || !total || total % workers ) return 2;
  const unsigned seed = std::strtoul(argv[3], nullptr, 10);
  const int cpus[]{ std::atoi(argv[4]), std::atoi(argv[5]) };
  if ( workers == 2 && cpus[0] == cpus[1] ) return 2;
  std::barrier sync(workers);
  auto worker = [&](unsigned id) {
    if ( !pin_cpu(cpus[id]) ) std::abort();
    auto &local = lanes[id];
    unsigned state = seed + id * 0x9e3779b9u;
    auto request = [&] {
      if ( fixed ) return fixed;
      state ^= state << 13;
      state ^= state >> 17;
      state ^= state << 5;
      return 1 + (state & 511);
    };
    rusage before{}, boot{}, cold{}, start{}, end{};
    sync.arrive_and_wait();
    getrusage(RUSAGE_THREAD, &before);
    const auto t = monotonic_ns();
#ifndef FIBMALLOC_BENCH_EXTERNAL_C
    abc::__boot_abcmalloc();
    if ( !abc::__current_arena() ) std::abort();
#endif
    local.boot = monotonic_ns() - t;
    getrusage(RUSAGE_THREAD, &boot);
    sync.arrive_and_wait();
    const auto fill = monotonic_ns();
    for ( auto &p : local.items ) p = obtain(request());
    local.cold = monotonic_ns() - fill;
    getrusage(RUSAGE_THREAD, &cold);
    local.boot_faults = boot.ru_minflt - before.ru_minflt;
    local.cold_faults = cold.ru_minflt - boot.ru_minflt;

    unsigned bank = id;
    auto run = [&](unsigned count, bool measure) {
      for ( unsigned i = 0; i < count; ) {
        // each worker owns one pointer array until the next barrier
        if ( exchange ) bank ^= 1;
        const unsigned n = std::min(batch, count - i);
        for ( unsigned j = 0; j < n; ++j ) {
          auto &p = lanes[bank].items[j];
          const auto bytes = request();
          const auto begin = ticks();
          release(p);
          p = obtain(bytes);
          if ( measure ) local.latency.add(ticks() - begin);
        }
        i += n;
        if ( exchange ) sync.arrive_and_wait();
      }
#ifndef FIBMALLOC_BENCH_EXTERNAL_C
      // include the final drain and any bitmap overflow in the exchange time
      if ( exchange )
        while ( abc::__tls_arena->__remote_drain() ) {
        }
#endif
    };
    sync.arrive_and_wait();
    run(8192, false);
    getrusage(RUSAGE_THREAD, &start);
    sync.arrive_and_wait();
    const auto cpu = cpu_ns();
    local.start = monotonic_ns();
    run(total / workers, true);
    local.finish = monotonic_ns();
    local.cpu = cpu_ns() - cpu;
    getrusage(RUSAGE_THREAD, &end);
    local.faults = end.ru_minflt - start.ru_minflt;
    local.switches = end.ru_nivcsw - start.ru_nivcsw;
    sync.arrive_and_wait();
    for ( auto p : lanes[bank].items ) release(p);
    sync.arrive_and_wait();
#ifndef FIBMALLOC_BENCH_EXTERNAL_C
    while ( abc::__tls_arena->__remote_drain() ) {
    }
#endif
  };
  std::thread threads[2];
  for ( unsigned i = 0; i < workers; ++i ) threads[i] = std::thread(worker, i);
  for ( unsigned i = 0; i < workers; ++i ) threads[i].join();
  auto &a = lanes[0], &b = lanes[1];
  auto &h = a.latency;
  if ( workers == 2 ) h.merge(b.latency);
  const auto elapsed = std::max(a.finish, b.finish) - std::min(a.start, lanes[workers - 1].start);
  std::printf("{\"n\":%llu,\"workers\":%u,\"p50\":%llu,\"p99\":%llu,\"p999\":%llu,\"max\":%llu,\"ns\":%.3f,\"cpu_ns\":%.3f,"
              "\"peak_kib\":%u,\"retained_kib\":%u,\"minflt\":%ld,\"involuntary\":%ld,\"boot_ns\":%llu,\"boot_minflt\":%ld,"
              "\"cold_ns\":%llu,\"cold_minflt\":%ld}\n",
              h.count, workers, h.percentile(500), h.percentile(990), h.percentile(999), h.maximum, double(elapsed) / total,
              double(a.cpu + b.cpu) / total, status_kib("VmHWM:"), status_kib("VmRSS:"), a.faults + b.faults, a.switches + b.switches,
              std::max(a.boot, b.boot), a.boot_faults + b.boot_faults, std::max(a.cold, b.cold), a.cold_faults + b.cold_faults);
  return h.count == total ? 0 : 4;
}
