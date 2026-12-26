// Distributed under the MIT License.
// See LICENSE for details.
#include "latency.hpp"
#if __STDC_HOSTED__
#include <sys/resource.h>
#ifndef FIBMALLOC_BENCH_SINGLE
#include <barrier>
#include <thread>
#endif
#endif
#ifndef FIBMALLOC_BENCH_EXTERNAL_C
#include <cmalloc.hpp>
#ifdef MICRON_ABC_SINGLE_THREADED
static_assert(!abc::__default_multithread_safe);
#ifndef FIBMALLOC_BENCH_SINGLE
#error "the threaded driver requires cross-thread frees"
#endif
#else
static_assert(abc::__default_multithread_safe);
#endif
#endif

// The hosted Linux syscall macros must follow micron's syscall declarations.
#include "hardware_counters.hpp"

namespace
{
using namespace abcmalloc_bench;
#if __STDC_HOSTED__
namespace runtime = std;
using usage = rusage;

void
read_usage(usage &u)
{
  if ( getrusage(RUSAGE_THREAD, &u) ) std::abort();
}

unsigned
number(const char *s)
{
  return std::strtoul(s, nullptr, 10);
}

tick_count
cpu_ns()
{
  timespec ts{};
  clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts);
  return ts.tv_sec * 1'000'000'000ULL + ts.tv_nsec;
}

[[noreturn]] void
stop_worker()
{
  std::abort();
}
#else
namespace runtime = micron;
#endif

constexpr unsigned max_batch = 256;

struct alignas(64) lane {
  void *items[max_batch]{};
  histogram latency{};
  counters pmu{};
  tick_count boot{}, cold{}, start{}, finish{}, cpu{};
  long boot_faults{}, cold_faults{}, faults{}, switches{};
};

#if defined(FIBMALLOC_BENCH_SINGLE)
constexpr unsigned capacity = 1;
#elif __STDC_HOSTED__
constexpr unsigned capacity = 16;
#else
constexpr unsigned capacity = 2;
#endif
lane lanes[capacity];

void *
obtain(unsigned n)
{
#ifdef FIBMALLOC_BENCH_EXTERNAL_C
  auto *p = std::malloc(n);
#else
  auto *p = abc::alloc(n);
#endif
  if ( !p ) stop_worker();
  *static_cast<volatile unsigned char *>(p) = 42;
  return p;
}

void
release(void *p)
{
  if ( *static_cast<volatile unsigned char *>(p) != 42 ) stop_worker();
#ifdef FIBMALLOC_BENCH_EXTERNAL_C
  std::free(p);
#else
  abc::dealloc(static_cast<byte *>(p));
#endif
}

#if __STDC_HOSTED__ && !defined(FIBMALLOC_BENCH_SINGLE)
constexpr unsigned bulk_workers = 8, block_bytes = 4096, chunk_bytes = 256u << 20;
constexpr unsigned chunks = 4, chunk_slots = chunk_bytes / block_bytes / bulk_workers;
constexpr unsigned bulk_slots = chunks * chunk_slots;
static_assert(bulk_slots * block_bytes * bulk_workers == 1u << 30);

struct alignas(64) bulk_lane {
  void *items[bulk_slots];
  tick_count start[chunks + 1], finish[chunks + 1];
};

bulk_lane bulk_lanes[bulk_workers];
unsigned rss[chunks + 1];

void
serial_bulk(unsigned id, std::barrier<> &sync, hardware_counters &pmu, const usage &boot)
{
  auto &local = lanes[id];
  auto &bulk = bulk_lanes[id];
  usage start{}, end{};
  // Phase zero fills the entire live set. Snapshot RSS with all owners still alive
  // and parked between phases, outside both the wall and CPU timers.
  for ( unsigned phase = 0; phase <= chunks; ++phase ) {
    if ( phase ) {
      read_usage(start);
      pmu.start();
    }
    const auto cpu = cpu_ns();
    bulk.start[phase] = monotonic_ns();
    if ( !phase ) {
      for ( unsigned i = 0; i < bulk_slots; ++i ) {
        auto *p = static_cast<volatile unsigned char *>(bulk.items[i] = obtain(block_bytes));
        p[block_bytes - 1] = static_cast<unsigned char>(i + id);
      }
    } else {
      for ( unsigned i = (phase - 1) * chunk_slots; i < phase * chunk_slots; ++i ) {
        void *p = bulk.items[i];
        if ( static_cast<volatile unsigned char *>(p)[block_bytes - 1] != static_cast<unsigned char>(i + id) ) stop_worker();
        const auto begin = ticks();
        release(p);
        local.latency.add(ticks() - begin);
      }
    }
    bulk.finish[phase] = monotonic_ns();
    if ( phase ) {
      local.cpu += cpu_ns() - cpu;
      // Re-enabling the event group accumulates counts across all four frees.
      local.pmu = pmu.stop();
      read_usage(end);
      local.faults += end.ru_minflt - start.ru_minflt;
      local.switches += end.ru_nivcsw - start.ru_nivcsw;
    } else {
      read_usage(end);
      local.cold = bulk.finish[0] - bulk.start[0];
      local.cold_faults = end.ru_minflt - boot.ru_minflt;
    }
    sync.arrive_and_wait();
    if ( !id ) rss[phase] = status_kib("VmRSS:");
    sync.arrive_and_wait();
  }
}

tick_count
phase_ns(unsigned phase)
{
  auto start = bulk_lanes[0].start[phase], finish = bulk_lanes[0].finish[phase];
  for ( const auto &worker : bulk_lanes ) {
    start = std::min(start, worker.start[phase]);
    finish = std::max(finish, worker.finish[phase]);
  }
  return finish - start;
}
#endif

}      // namespace

#if __STDC_HOSTED__
int
main(int argc, char **argv)
#else
int
main(int argc, char **argv, char **)
#endif
{
  if ( argc == 2 && !runtime::strcmp(argv[1], "--probe") ) return 0;
  if ( argc == 3 && !runtime::strcmp(argv[1], "--clock") ) {
    if ( !pin_cpu(number(argv[2])) ) return 2;
#if __STDC_HOSTED__
    const timespec interval{ 0, 20'000'000 };
#else
    const micron::timespec_t interval{ 0, 20'000'000 };
#endif
    const auto start = monotonic_ns();
    const auto begin = ticks();
#if __STDC_HOSTED__
    if ( nanosleep(&interval, nullptr) ) return 2;
    const auto elapsed = ticks() - begin;
    std::printf("%llu %llu\n", tick_count(monotonic_ns() - start), tick_count(elapsed));
#else
    if ( micron::nanosleep(interval) ) return 2;
    const auto elapsed = ticks() - begin;
    const u64 results[]{ monotonic_ns() - start, elapsed };
    if ( micron::syscall(SYS_write, 1, results, sizeof(results)) != sizeof(results) ) return 5;
#endif
    return 0;
  }
  if ( argc != 6 && !(capacity == 16 && (argc == 12 || argc == 20)) ) return 2;
  const char *trace = argv[1];
  const bool bulk = capacity == 16 && argc == 12 && !runtime::strcmp(trace, "serial-bulk");
#ifdef FIBMALLOC_BENCH_SINGLE
  if ( runtime::strncmp(trace, "solo-", 5) ) return 2;
  constexpr bool exchange = false;
  constexpr unsigned workers = 1;
#else
  const bool exchange = !runtime::strncmp(trace, "swap-", 5);
  const unsigned workers = argc > 6 ? unsigned(argc - 4) : !runtime::strncmp(trace, "solo-", 5) ? 1 : 2;
  if ( !bulk && !exchange && workers > 1 && runtime::strncmp(trace, workers > 2 ? "many-" : "dual-", 5) ) return 2;
#endif
  const char *size = bulk ? "4k" : trace + 5;
  const unsigned fixed = !runtime::strcmp(size, "32")     ? 32
                         : !runtime::strcmp(size, "4k")   ? 4096
                         : !runtime::strcmp(size, "64k")  ? 65536
                         : !runtime::strcmp(size, "65m")  ? 65'000'000
                         : !runtime::strcmp(size, "128m") ? 128'000'000
                                                          : 0;
  const unsigned batch = fixed > (1u << 20) ? 1 : max_batch;
  const unsigned total = number(argv[2]);
  if ( (!fixed && runtime::strcmp(size, "mixed")) || !total || total % workers ) return 2;
#if __STDC_HOSTED__ && !defined(FIBMALLOC_BENCH_SINGLE)
  if ( bulk && total != bulk_slots * bulk_workers ) return 2;
#endif
  const unsigned seed = number(argv[3]);
  int cpus[capacity]{};
  for ( unsigned i = 0; i < workers; ++i ) {
    cpus[i] = number(argv[4 + i]);
    for ( unsigned j = 0; j < i; ++j )
      if ( cpus[j] == cpus[i] ) return 2;
  }
#ifdef FIBMALLOC_BENCH_SINGLE
  // The main thread runs the same loop without creating a worker or a barrier.
  struct {
    void
    arrive_and_wait() const
    {
    }
  } sync;
#else
  runtime::barrier sync(workers);
#endif
  auto worker = [&](unsigned id) {
    if ( !pin_cpu(cpus[id]) ) stop_worker();
    auto &local = lanes[id];
    hardware_counters pmu;
    unsigned state = seed + id * 0x9e3779b9u;
    auto request = [&] {
      if ( fixed ) return fixed;
      state ^= state << 13;
      state ^= state >> 17;
      state ^= state << 5;
      return 1 + (state & 511);
    };
    usage before{}, boot{}, cold{}, start{}, end{};
    sync.arrive_and_wait();
    read_usage(before);
    const auto t = monotonic_ns();
#ifndef FIBMALLOC_BENCH_EXTERNAL_C
    abc::__boot_abcmalloc();
    if ( !abc::__current_arena() ) stop_worker();
#endif
    local.boot = monotonic_ns() - t;
    read_usage(boot);
    local.boot_faults = boot.ru_minflt - before.ru_minflt;
    sync.arrive_and_wait();
#if __STDC_HOSTED__ && !defined(FIBMALLOC_BENCH_SINGLE)
    if ( bulk ) return serial_bulk(id, sync, pmu, boot);
#endif
    const auto fill = monotonic_ns();
    for ( unsigned i = 0; i < batch; ++i ) local.items[i] = obtain(request());
    local.cold = monotonic_ns() - fill;
    read_usage(cold);
    local.cold_faults = cold.ru_minflt - boot.ru_minflt;

    unsigned bank = id;
    auto run = [&](unsigned count, bool measure) {
      for ( unsigned i = 0; i < count; ) {
        // Rotate the pointer arrays by one worker after each barrier.
        if ( exchange && ++bank == workers ) bank = 0;
        const unsigned n = runtime::min(batch, count - i);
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
    run(batch == 1 ? 32 : 8192, false);
    read_usage(start);
    sync.arrive_and_wait();
    const auto cpu = cpu_ns();
    pmu.start();
    local.start = monotonic_ns();
    run(total / workers, true);
    local.finish = monotonic_ns();
    local.pmu = pmu.stop();
    local.cpu = cpu_ns() - cpu;
    read_usage(end);
    local.faults = end.ru_minflt - start.ru_minflt;
    local.switches = end.ru_nivcsw - start.ru_nivcsw;
    sync.arrive_and_wait();
    for ( unsigned i = 0; i < batch; ++i ) release(lanes[bank].items[i]);
    sync.arrive_and_wait();
#ifndef FIBMALLOC_BENCH_EXTERNAL_C
    while ( abc::__tls_arena->__remote_drain() ) {
    }
#endif
  };
#if defined(FIBMALLOC_BENCH_SINGLE)
  worker(0);
#elif __STDC_HOSTED__
  std::thread threads[capacity];
  for ( unsigned i = 0; i < workers; ++i ) threads[i] = std::thread(worker, i);
  for ( unsigned i = 0; i < workers; ++i ) threads[i].join();
#else
  {
    micron::auto_thread<> first{ worker, 0u };
    if ( workers == 2 ) {
      micron::auto_thread<> second{ worker, 1u };
    }
  }
#endif
  auto &a = lanes[0];
  auto &h = a.latency;
  for ( unsigned i = 1; i < workers; ++i ) {
    const auto &b = lanes[i];
    h.merge(b.latency);
    a.start = runtime::min(a.start, b.start);
    a.finish = runtime::max(a.finish, b.finish);
    a.cpu += b.cpu;
    a.faults += b.faults;
    a.switches += b.switches;
    a.boot = runtime::max(a.boot, b.boot);
    a.boot_faults += b.boot_faults;
    a.cold = runtime::max(a.cold, b.cold);
    a.cold_faults += b.cold_faults;
  }
  // Scale each event on its own worker. One missing event invalidates the process total.
  tick_count cycles = 0, instructions = 0, coverage = 1'000'000;
  bool have_instructions = true;
  for ( unsigned i = 0; i < workers; ++i ) {
    const auto &c = lanes[i].pmu;
    if ( !c.cycles || !c.running_ns || c.running_ns > c.enabled_ns ) {
      cycles = instructions = coverage = 0;
      break;
    }
    const double scale = double(c.enabled_ns) / c.running_ns;
    coverage = runtime::min(coverage, tick_count(1'000'000 / scale));
    cycles += tick_count(c.cycles * scale + 0.5);
    instructions += tick_count(c.instructions * scale + 0.5);
    have_instructions &= c.instructions != 0;
  }
  if ( !have_instructions ) instructions = 0;
  auto elapsed = a.finish - a.start;
#if __STDC_HOSTED__
  std::printf("{");
#ifndef FIBMALLOC_BENCH_SINGLE
  if ( bulk ) {
    std::printf("\"block_bytes\":%u,\"chunk_bytes\":%u,\"fill_ns\":%llu,\"chunk_ns\":[", block_bytes, chunk_bytes, phase_ns(0));
    for ( unsigned i = 1; i <= chunks; ++i ) {
      const auto duration = phase_ns(i);
      elapsed += duration;
      std::printf("%s%llu", i == 1 ? "" : ",", duration);
    }
    std::printf("],\"rss_kib\":[%u", rss[0]);
    for ( unsigned i = 1; i <= chunks; ++i ) std::printf(",%u", rss[i]);
    std::printf("],");
  }
#endif
  std::printf("\"n\":%llu,\"workers\":%u,\"p50\":%llu,\"p99\":%llu,\"p999\":%llu,\"max\":%llu,\"ns\":%.3f,\"cpu_ns\":%.3f,"
              "\"peak_kib\":%u,\"retained_kib\":%u,\"minflt\":%ld,\"involuntary\":%ld,\"boot_ns\":%llu,\"boot_minflt\":%ld,"
              "\"cold_ns\":%llu,\"cold_minflt\":%ld,\"cycles\":%llu,\"instructions\":%llu,\"coverage_ppm\":%llu}\n",
              h.count, workers, h.percentile(500), h.percentile(990), h.percentile(999), h.maximum, double(elapsed) / total,
              double(a.cpu) / total, status_kib("VmHWM:"), status_kib("VmRSS:"), a.faults, a.switches, a.boot, a.boot_faults, a.cold,
              a.cold_faults, cycles, instructions, coverage);
#else
  const auto rss = resident_kib();
  const u64 results[]{ h.count,
                       workers,
                       h.percentile(500),
                       h.percentile(990),
                       h.percentile(999),
                       h.maximum,
                       elapsed,
                       a.cpu,
                       rss.peak,
                       rss.retained,
                       u64(a.faults),
                       u64(a.switches),
                       a.boot,
                       u64(a.boot_faults),
                       a.cold,
                       u64(a.cold_faults),
                       cycles,
                       instructions,
                       coverage };
  if ( micron::syscall(SYS_write, 1, results, sizeof(results)) != sizeof(results) ) return 5;
#endif
  return h.count == total ? 0 : 4;
}
