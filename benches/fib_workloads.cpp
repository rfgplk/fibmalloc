// Distributed under the MIT License.
// See LICENSE for details.
#include "bench_common.hpp"
#include <atomic>
#include <micron/bits.hpp>
#ifdef FIBMALLOC_BENCH_EXTERNAL_C
#include <cstdlib>
#include <micron/bits/__pause.hpp>
using byte = unsigned char;
extern "C" void __boot_abcmalloc() __attribute__((weak));
#else
#include <cmalloc.hpp>
#endif
#include <sys/resource.h>
#include <thread>
#include <unistd.h>

namespace
{
using abcmalloc_bench::monotonic_ns;
using abcmalloc_bench::ticks;
using tick_count = unsigned long long;

struct histogram {
  unsigned counts[65536]{};
  unsigned high[48][256]{};
  tick_count maximum{}, count{};

  void
  add(tick_count v)
  {
    if ( v < 65536 )
      ++counts[v];
    else {
      unsigned exponent = micron::log2_floor(v);
      ++high[exponent - 16][(v >> (exponent - 8)) & 255];
    }
    if ( v > maximum ) maximum = v;
    ++count;
  }

  tick_count
  percentile(unsigned permille) const
  {
    const auto target = (count * permille + 999) / 1000;
    tick_count sum = 0;
    for ( unsigned i = 0; i < 65536; ++i )
      if ( (sum += counts[i]) >= target ) return i;
    for ( unsigned e = 16; e < 64; ++e )
      for ( unsigned i = 0; i < 256; ++i ) {
        if ( (sum += high[e - 16][i]) >= target ) return ((tick_count(256 + i) << (e - 8)) | ((tick_count(1) << (e - 8)) - 1));
      }
    return maximum;
  }
};

histogram latency;
unsigned random_state;

unsigned
next_random()
{
  unsigned x = random_state;
  x ^= x << 13;
  x ^= x >> 17;
  return random_state = x ^ (x << 5);
}
enum class pattern { fixed, mixed_small, medium, frame, server, compute, extension, remote };

struct trace {
  const char *name;
  pattern kind;
  unsigned size, slots, alignment;
};

constexpr trace traces[] = { { "tiny16", pattern::fixed, 16, 1, 0 },
                             { "tiny32", pattern::fixed, 32, 1, 0 },
                             { "tiny64", pattern::fixed, 64, 1, 0 },
                             { "tiny128", pattern::fixed, 128, 1, 0 },
                             { "tiny256", pattern::fixed, 256, 1, 0 },
                             { "tiny512", pattern::fixed, 512, 1, 0 },
                             { "small-churn", pattern::mixed_small, 0, 128, 0 },
                             { "medium", pattern::medium, 0, 64, 0 },
                             { "page4k", pattern::fixed, 4096, 1, 0 },
                             { "page8k", pattern::fixed, 8192, 1, 0 },
                             { "page16k", pattern::fixed, 16384, 1, 0 },
                             { "page32k", pattern::fixed, 32768, 1, 0 },
                             { "page64k", pattern::fixed, 65536, 1, 0 },
                             { "aligned4k", pattern::fixed, 4096, 1, 4096 },
                             { "aligned64k", pattern::fixed, 65536, 1, 65536 },
                             { "frame", pattern::frame, 0, 256, 0 },
                             { "server", pattern::server, 0, 128, 0 },
                             { "compute", pattern::compute, 0, 64, 0 },
                             { "extension", pattern::extension, 32768, 256, 0 },
                             { "remote", pattern::remote, 0, 64, 0 },
                             { "c-small", pattern::mixed_small, 0, 128, 0 },
                             { "posix4k", pattern::fixed, 4096, 1, 4096 } };

unsigned
request(const trace &t, unsigned r)
{
  switch ( t.kind ) {
  case pattern::mixed_small:
  case pattern::remote:
    return 1 + (r & 511);
  case pattern::medium:
    return 513 + r % 3583;
  case pattern::frame:
    return r % 16 ? 16 + (r & 255) : 1024 + (r & 3071);
  case pattern::server:
    return r % 8 ? 64 + (r & 1023) : 4096;
  case pattern::compute:
    return 4096u << (r % 5);
  default:
    return t.size;
  }
}

void *
obtain(const trace &t, unsigned n)
{
#if defined(FIBMALLOC_BENCH_C) || defined(FIBMALLOC_BENCH_EXTERNAL_C)
  void *p = nullptr;
  if ( t.alignment ) {
    if ( ::posix_memalign(&p, t.alignment, n) ) std::abort();
  } else
    p = ::malloc(n);
#else
  void *p = t.alignment ? abc::aligned_balloc(t.alignment, n).ptr : abc::alloc(n);
#endif
  if ( !p || (t.alignment && reinterpret_cast<std::uintptr_t>(p) % t.alignment) ) std::abort();
  *static_cast<volatile byte *>(p) = static_cast<byte>(n);
  return p;
}

void
release(const trace &t, void *p)
{
#if defined(FIBMALLOC_BENCH_C) || defined(FIBMALLOC_BENCH_EXTERNAL_C)
  ::free(p);
#else
  if ( t.alignment )
    abc::aligned_dealloc(static_cast<byte *>(p), t.alignment);
  else
    abc::dealloc(static_cast<byte *>(p));
#endif
}

alignas(64) std::atomic<unsigned> published{}, consumed{};
void *items[256]{};

void
workload(const trace &t, unsigned samples, int other, bool measure)
{
  if ( t.kind == pattern::remote ) {
    std::thread consumer([&] {
      if ( !abcmalloc_bench::pin_cpu(other) ) std::abort();
      for ( unsigned i = 0; i < samples; ++i ) {
        while ( published.load(std::memory_order_acquire) <= i ) __cpu_pause();
        release(t, items[i % t.slots]);
        consumed.store(i + 1, std::memory_order_release);
      }
    });
    for ( unsigned i = 0; i < samples; ++i ) {
      auto size = request(t, next_random());
      auto before = ticks();
      while ( i - consumed.load(std::memory_order_acquire) >= t.slots ) __cpu_pause();
      items[i % t.slots] = obtain(t, size);
      published.store(i + 1, std::memory_order_release);
      if ( measure ) latency.add(ticks() - before);
    }
    consumer.join();
    published.store(0);
    consumed.store(0);
    return;
  }
  if ( t.kind == pattern::frame || t.kind == pattern::extension ) {
    for ( unsigned i = 0; i < samples; ) {
      const auto count = std::min(t.slots, (samples - i + 1) / 2);
      for ( unsigned j = 0; j < count; ++j ) {
        unsigned size = request(t, next_random());
        auto before = ticks();
        items[j] = obtain(t, size);
        if ( measure ) latency.add(ticks() - before);
        ++i;
      }
      for ( unsigned j = 0; j < count; ++j ) {
        auto before = ticks();
        release(t, items[j]);
        if ( i < samples ) {
          if ( measure ) latency.add(ticks() - before);
          ++i;
        }
      }
    }
    return;
  }
  for ( unsigned i = 0; i < t.slots; ++i ) items[i] = obtain(t, request(t, next_random()));
  for ( unsigned i = 0; i < samples; ++i ) {
    unsigned r = next_random(), n = request(t, r), slot = (r >> 16) & (t.slots - 1);
    auto before = ticks();
    release(t, items[slot]);
    items[slot] = obtain(t, n);
    if ( measure ) latency.add(ticks() - before);
  }
  for ( unsigned i = 0; i < t.slots; ++i ) release(t, items[i]);
}

unsigned
status_kib(const char *field)
{
  FILE *in = std::fopen("/proc/self/status", "r");
  if ( !in ) std::abort();
  char line[256];
  unsigned n = 0;
  while ( std::fgets(line, sizeof(line), in) )
    if ( std::strncmp(field, line, std::strlen(field)) == 0 ) {
      if ( std::sscanf(line + std::strlen(field), "%u", &n) != 1 ) std::abort();
      break;
    }
  std::fclose(in);
  return n;
}
}      // namespace

int
main(int argc, char **argv)
{
  if ( argc == 2 && std::strcmp(argv[1], "--probe") == 0 ) return 0;
  if ( argc != 6 ) return 2;
  for ( auto &t : traces )
    if ( std::strcmp(t.name, argv[1]) == 0 ) {
      if ( !abcmalloc_bench::pin_cpu(std::atoi(argv[4])) ) return 3;
      unsigned samples = std::strtoul(argv[2], nullptr, 10);
      random_state = std::strtoul(argv[3], nullptr, 10);
      int other = std::atoi(argv[5]);
      rusage before_boot{}, after_boot{};
      getrusage(RUSAGE_SELF, &before_boot);
      auto boot_start = ticks();
#ifdef FIBMALLOC_BENCH_EXTERNAL_C
      if ( ::__boot_abcmalloc ) ::__boot_abcmalloc();
#else
      abc::__boot_abcmalloc();
#endif
      auto boot_ticks = ticks() - boot_start;
      getrusage(RUSAGE_SELF, &after_boot);
      auto warm_start = monotonic_ns();
      workload(t, 8192, other, false);
      auto warm_ns = monotonic_ns() - warm_start;
      rusage start{}, end{};
      getrusage(RUSAGE_SELF, &start);
      auto before = monotonic_ns();
      workload(t, samples, other, true);
      auto elapsed = monotonic_ns() - before;
      getrusage(RUSAGE_SELF, &end);
      std::printf("{\"n\":%llu,\"p50\":%llu,\"p99\":%llu,\"p999\":%llu,\"max\":%llu,\"ns\":%.3f,\"peak_kib\":%u,\"retained_kib\":%u,"
                  "\"minflt\":%ld,\"boot_ticks\":%llu,\"boot_minflt\":%ld,\"warm_ns\":%llu,\"warm_minflt\":%ld}\n",
                  latency.count, latency.percentile(500), latency.percentile(990), latency.percentile(999), latency.maximum,
                  double(elapsed) / samples, status_kib("VmHWM:"), status_kib("VmRSS:"), end.ru_minflt - start.ru_minflt,
                  tick_count(boot_ticks), after_boot.ru_minflt - before_boot.ru_minflt, tick_count(warm_ns),
                  start.ru_minflt - after_boot.ru_minflt);
      return latency.count == samples ? 0 : 4;
    }
  return 2;
}
