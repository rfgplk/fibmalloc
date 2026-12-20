// Distributed under the MIT License.
// See LICENSE for details.
#include "bench_common.hpp"

#include "vs/allocation_provider.hpp"
#include <initializer_list>
#include <linux/perf_event.h>
#include <memory>
#include <span>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>

namespace
{

using abcmalloc_bench::monotonic_ns;
using abcmalloc_bench::ticks;
using allocation_profile::allocate;
using allocation_profile::byte;
using allocation_profile::chunk;
using allocation_profile::release;
using allocation_profile::usize;
using counter = unsigned long long;

[[noreturn]] void
fail(const char *message)
{
  std::fprintf(stderr, "allocation profile: %s\n", message);
  std::exit(2);
}

usize
number(const char *text, usize limit)
{
  char *end = nullptr;
  errno = 0;
  const auto n = std::strtoull(text, &end, 10);
  if ( *text < '0' || *text > '9' || *end || errno || n > limit ) fail("invalid numeric argument");
  return static_cast<usize>(n);
}

rusage
usage()
{
  rusage value{};
  if ( getrusage(RUSAGE_THREAD, &value) ) fail("getrusage failed");
  return value;
}

double
calibrate()
{
  const auto ns = monotonic_ns();
  const auto begin = ticks();
  const timespec interval{ 0, 20'000'000 };
  if ( nanosleep(&interval, nullptr) ) fail("clock calibration was interrupted");
  const auto counts = ticks() - begin;
  if ( !counts ) fail("clock calibration did not advance");
  return double(monotonic_ns() - ns) / counts;
}

struct proc_field {
  const char *name;
  counter &value;
};

void
read_proc(const char *path, std::initializer_list<proc_field> fields)
{
  FILE *file = std::fopen(path, "r");
  if ( !file ) fail(path);
  usize found = 0;
  char line[256];
  while ( std::fgets(line, sizeof(line), file) ) {
    for ( const auto &field : fields ) {
      const auto len = std::strlen(field.name);
      if ( !std::strncmp(field.name, line, len) ) {
        if ( std::sscanf(line + len, "%llu", &field.value) != 1 ) fail("invalid procfs counter");
        ++found;
      }
    }
    if ( found == fields.size() ) break;
  }
  std::fclose(file);
  if ( found != fields.size() ) fail("missing procfs counter");
}

// prefault the measurement buffers before starting the allocator
template<class T> struct scratch {
  std::span<T> values;

  explicit scratch(usize n)
  {
    auto *p = mmap(nullptr, n * sizeof(T), PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if ( p == MAP_FAILED ) fail("cannot map measurement buffers");
    values = { static_cast<T *>(p), n };
    std::uninitialized_value_construct_n(values.data(), n);
  }

  scratch(const scratch &) = delete;
  scratch &operator=(const scratch &) = delete;

  ~scratch()
  {
    static_assert(std::is_trivially_destructible_v<T>);
    munmap(values.data(), values.size_bytes());
  }
};

inline void
verify(chunk memory, usize align)
{
  if ( !memory.ptr || (align && reinterpret_cast<uintptr_t>(memory.ptr) % align) )
    fail("allocation failed or returned a misaligned pointer");
}

void
latency(const char *phase, std::span<counter> samples)
{
  struct percentile {
    const char *name;
    usize rank;
  };

  constexpr percentile ranks[]{
    { "p01", 100 },  { "p10", 1000 },  { "p50", 5000 },  { "p90", 9000 },   { "p95", 9500 },
    { "p99", 9900 }, { "p995", 9950 }, { "p999", 9990 }, { "p9999", 9999 },
  };

  std::sort(samples.begin(), samples.end());
  const auto n = samples.size();
  double sum = 0;
  for ( auto value : samples ) sum += value;
  std::printf("{\"type\":\"latency\",\"phase\":\"%s\",\"samples\":%zu,\"mean\":%.6f,\"min\":%llu", phase, n, sum / n, samples.front());
  for ( auto [name, rank] : ranks ) {
    // leave at least one observation above the tail percentile
    if ( rank > 5000 && n * (10000 - rank) < 10000 )
      std::printf(",\"%s\":null", name);
    else
      std::printf(",\"%s\":%llu", name, samples[(n * rank + 9999) / 10000 - 1]);
  }
  std::printf(",\"max\":%llu}\n", samples.back());
}

struct counters {
  counter cycles{}, enabled_ns{}, running_ns{}, instructions{};
};

class hardware_counters
{
  int fd = -1;
  int instructions = -1;

public:
  int error{};

  hardware_counters()
  {
    perf_event_attr attr{};
    attr.type = PERF_TYPE_HARDWARE;
    attr.size = sizeof(attr);
    attr.config = PERF_COUNT_HW_CPU_CYCLES;
    attr.disabled = attr.exclude_kernel = attr.exclude_hv = 1;
    attr.read_format = PERF_FORMAT_TOTAL_TIME_ENABLED | PERF_FORMAT_TOTAL_TIME_RUNNING;
    fd = static_cast<int>(syscall(SYS_perf_event_open, &attr, 0, -1, -1, PERF_FLAG_FD_CLOEXEC));
    if ( fd < 0 ) {
      error = errno;
      return;
    }

    // count both events over the same loop and keep cycles if instructions are unavailable
    attr.config = PERF_COUNT_HW_INSTRUCTIONS;
    attr.disabled = 0;
    attr.read_format = 0;
    instructions = static_cast<int>(syscall(SYS_perf_event_open, &attr, 0, -1, fd, PERF_FLAG_FD_CLOEXEC));
  }

  ~hardware_counters()
  {
    if ( instructions >= 0 ) close(instructions);
    if ( fd >= 0 ) close(fd);
  }

  void
  start()
  {
    if ( fd >= 0 && ioctl(fd, PERF_EVENT_IOC_ENABLE, PERF_IOC_FLAG_GROUP) ) error = errno;
  }

  counters
  stop()
  {
    counters counts{};
    if ( fd >= 0 && !error ) {
      counter leader[3]{};
      if ( ioctl(fd, PERF_EVENT_IOC_DISABLE, PERF_IOC_FLAG_GROUP) || read(fd, leader, sizeof(leader)) != sizeof(leader) ) {
        error = errno ? errno : EIO;
        return {};
      }
      counts = { leader[0], leader[1], leader[2] };
      if ( instructions >= 0 && read(instructions, &counts.instructions, sizeof(counter)) != sizeof(counter) ) counts.instructions = 0;
    }
    return counts;
  }
};

enum class phase { alloc, free, roundtrip };

template<bool Aligned>
void
roundtrip(usize size, usize align)
{
  const auto block = allocate<Aligned>(size, align);
  verify(block, align);
  *static_cast<volatile byte *>(block.ptr) = 1;
  release<Aligned>(block, align);
}

template<bool Aligned, phase P>
void
timed_calls(usize size, usize align, std::span<counter> samples)
{
  for ( auto &record : samples ) {
    counter begin;
    if constexpr ( P != phase::free ) begin = ticks();
    const auto block = allocate<Aligned>(size, align);
    if constexpr ( P == phase::alloc ) record = ticks() - begin;
    verify(block, align);
    *static_cast<volatile byte *>(block.ptr) = 1;
    if constexpr ( P == phase::free ) begin = ticks();
    release<Aligned>(block, align);
    if constexpr ( P != phase::alloc ) record = ticks() - begin;
  }
}

template<bool Aligned>
void
hot(usize size, usize align, usize n)
{
  scratch<counter> buffer(n);
  auto samples = buffer.values;
#ifdef FIBMALLOC_PROFILE_MICRON
  abc::__boot_abcmalloc();
#endif
  for ( usize i = 0; i < std::min(n, usize{ 8192 }); ++i ) roundtrip<Aligned>(size, align);

  hardware_counters pmu;
  const auto before = usage();
  pmu.start();
  const auto wall = monotonic_ns();
  const auto begin = ticks();
  for ( usize i = 0; i < n; ++i ) roundtrip<Aligned>(size, align);
  const counter counts = ticks() - begin;
  const counter elapsed = monotonic_ns() - wall;
  const auto measured = pmu.stop();
  const auto after = usage();
  std::printf(
      "{\"type\":\"roundtrip\",\"samples\":%zu,\"elapsed_ns\":%llu,\"ticks\":%llu,\"core_cycles\":%llu,"
      "\"instructions\":%llu,\"enabled_ns\":%llu,\"running_ns\":%llu,\"perf_errno\":%d,\"minor_faults\":%ld,\"context_switches\":%ld}\n",
      n, elapsed, counts, measured.cycles, measured.instructions, measured.enabled_ns, measured.running_ns, pmu.error,
      after.ru_minflt - before.ru_minflt, after.ru_nvcsw + after.ru_nivcsw - before.ru_nvcsw - before.ru_nivcsw);

  timed_calls<Aligned, phase::alloc>(size, align, samples);
  latency("alloc", samples);
  timed_calls<Aligned, phase::free>(size, align, samples);
  latency("free", samples);
  timed_calls<Aligned, phase::roundtrip>(size, align, samples);
  latency("roundtrip", samples);

  for ( auto &record : samples ) {
    const auto start = ticks();
    record = ticks() - start;
  }
  latency("clock", samples);
}

struct object {
  chunk memory{};
  usize requested{};
};

void
snapshot(const char *stage, std::span<const object> slots, counter elapsed = 0, long faults = 0, long switches = 0, bool measured = false)
{
  usize requested = 0, granted = 0, objects = 0;
  for ( auto &slot : slots ) {
    if ( !slot.memory.ptr ) continue;
    const auto capacity = usable_size(slot.memory);
    if ( capacity < slot.requested ) fail("usable size smaller than request");
    requested += slot.requested;
    granted += capacity;
    ++objects;
  }
  counter rss{}, anonymous{}, dirty{}, peak{}, virtual_size{};
  read_proc("/proc/self/smaps_rollup", { { "Rss:", rss }, { "Anonymous:", anonymous }, { "Private_Dirty:", dirty } });
  read_proc("/proc/self/status", { { "VmHWM:", peak }, { "VmSize:", virtual_size } });
  std::printf("{\"type\":\"memory\",\"phase\":\"%s\",\"live_objects\":%zu,\"requested_bytes\":%zu,\"granted_bytes\":%zu,"
              "\"rss_kib\":%llu,\"peak_rss_kib\":%llu,\"anonymous_kib\":%llu,\"private_dirty_kib\":%llu,\"virtual_kib\":%llu,",
              stage, objects, requested, granted, rss, peak, anonymous, dirty, virtual_size);
#ifdef FIBMALLOC_PROFILE_MICRON
  const auto backing = abc::musage();
  if ( granted > backing ) fail("live grants exceed published backing");
  std::printf("\"backing_bytes\":%zu,", backing);
#else
  std::printf("\"backing_bytes\":null,");
#endif
  if ( measured )
    std::printf("\"ticks\":%llu,\"minor_faults\":%ld,\"context_switches\":%ld}\n", elapsed, faults, switches);
  else
    std::puts("\"ticks\":null,\"minor_faults\":null,\"context_switches\":null}");
}

template<class Work>
void
memory_phase(const char *stage, std::span<const object> slots, Work work)
{
  const auto before = usage();
  const auto begin = ticks();
  work();
  const counter elapsed = ticks() - begin;
  const auto after = usage();
  snapshot(stage, slots, elapsed, after.ru_minflt - before.ru_minflt, after.ru_nvcsw + after.ru_nivcsw - before.ru_nvcsw - before.ru_nivcsw,
           true);
}

void
first_write(byte *p, usize size, usize page)
{
  auto *data = static_cast<volatile byte *>(p);
  data[0] = 1;
  const auto first_boundary = page - (reinterpret_cast<uintptr_t>(p) % page);
  for ( usize offset = first_boundary; offset < size; offset += page ) data[offset] = 1;
}

template<bool Aligned>
void
memory(usize size, usize align, usize page, usize budget, bool fragmented)
{
  const auto count = std::clamp((budget / size) & ~usize{ 3 }, usize{ 4 }, usize{ 32768 });
  scratch<object> ledger(count);
  scratch<counter> buffer(count);
  auto blocks = ledger.values;
  auto samples = buffer.values;
  snapshot("start", blocks);
#ifdef FIBMALLOC_PROFILE_MICRON
  memory_phase("boot", blocks, [] { abc::__boot_abcmalloc(); });
#endif

  const auto fill = [&](const char *name, usize n, usize requested, usize first, usize stride) {
    memory_phase(name, blocks, [&] {
      for ( usize i = 0; i < n; ++i ) {
        const auto begin = ticks();
        const auto block = allocate<Aligned>(requested, align);
        verify(block, align);
        first_write(block.ptr, requested, page);
        samples[i] = ticks() - begin;
        auto &slot = blocks[first + i * stride];
        slot = { block, requested };
      }
    });
    latency(name, samples.first(n));
  };
  const auto free_slot = [&](object &slot) {
    release<Aligned>(slot.memory, align);
    slot = {};
  };

  if ( fragmented ) {
    fill("full", count, size, 0, 1);
    memory_phase("holes", blocks, [&] {
      for ( usize i = 1; i < count; i += 2 ) free_slot(blocks[i]);
    });
    fill("refilled", count / 4, 2 * size, 1, 2);
  } else {
    fill("half", count / 2, size, 0, 1);
    fill("packed", count / 4, 2 * size, count / 2, 1);
  }
  memory_phase("released", blocks, [&] {
    for ( auto &slot : blocks )
      if ( slot.memory.ptr ) free_slot(slot);
  });
}

}      // namespace

int
main(int argc, char **argv)
{
  if ( argc == 2 && std::strcmp(argv[1], "--probe") == 0 ) return 0;
  if ( argc != 7 ) fail("usage: allocation_profile hot|fragmented|packed SIZE ALIGN CPU SAMPLES BUDGET");
  const bool warm = std::strcmp(argv[1], "hot") == 0;
  const bool fragmented = std::strcmp(argv[1], "fragmented") == 0;
  if ( !warm && !fragmented && std::strcmp(argv[1], "packed") ) fail("unknown workload");
  const usize size = number(argv[2], 16u << 20), align = number(argv[3], 1u << 20);
  const int cpu = static_cast<int>(number(argv[4], CPU_SETSIZE - 1));
  const usize samples = number(argv[5], 4'000'000), budget = number(argv[6], 64u << 20);
  if ( !size || !samples || !budget || (align & (align - 1)) ) fail("invalid workload dimensions");
  if ( !abcmalloc_bench::pin_cpu(cpu) || abcmalloc_bench::current_cpu() != cpu ) fail("CPU affinity failed");
  const long page = sysconf(_SC_PAGESIZE);
  if ( page <= 0 ) fail("cannot get the host page size");
  std::printf("{\"type\":\"clock\",\"cpu\":%d,\"ns_per_tick\":%.9f,\"page_bytes\":%ld}\n", cpu, calibrate(), page);
  if ( warm ) {
    if ( align )
      hot<true>(size, align, samples);
    else
      hot<false>(size, align, samples);
  } else {
    if ( align )
      memory<true>(size, align, page, budget, fragmented);
    else
      memory<false>(size, align, page, budget, fragmented);
  }
  if ( abcmalloc_bench::current_cpu() != cpu ) fail("CPU changed during the benchmark");
}
