// Distributed under the MIT License.
// See LICENSE for details.
#include "latency.hpp"
#include <barrier>
#include <cmalloc.hpp>
#include <thread>

// The hosted Linux syscall macros must follow micron's syscall declarations.
#include "hardware_counters.hpp"

namespace
{
using namespace abcmalloc_bench;
constexpr unsigned max_senders = 7, slots = 8192, batches = 8;
byte *blocks[slots];

struct alignas(64) sender {
  histogram latency{};
  tick_count cycles{}, instructions{};
};

sender senders[max_senders];
}      // namespace

int
main(int argc, char **argv)
{
  if ( argc < 4 || argc > int(max_senders + 3) ) return 2;
  const unsigned n = unsigned(argc - 3);
  const unsigned count = std::strtoul(argv[1], nullptr, 10);
  if ( !count || count > slots || !pin_cpu(std::atoi(argv[2])) ) return 2;
  auto *owner = abc::__current_arena();
  if ( !owner ) return 3;
  std::barrier sync(n + 1);
  std::thread workers[max_senders];
  for ( unsigned id = 0; id < n; ++id ) {
    workers[id] = std::thread([&, id] {
      if ( !pin_cpu(std::atoi(argv[3 + id])) || !abc::__current_arena() ) std::abort();
      auto &local = senders[id];
      hardware_counters pmu;
      counters counts{};
      for ( unsigned round = 0; round <= batches; ++round ) {
        sync.arrive_and_wait();
        if ( round ) pmu.start();
        for ( unsigned i = count * id / n; i < count * (id + 1) / n; ++i ) {
          byte *p = blocks[i];
          if ( p[31] != byte(i + round) ) std::abort();
          const auto start = ticks();
          abc::dealloc(p);
          if ( round ) local.latency.add(ticks() - start);
        }
        if ( round ) {
          counts = pmu.stop();
          if ( !counts.running_ns || !counts.cycles || !counts.instructions || counts.running_ns > counts.enabled_ns ) std::abort();
        }
        sync.arrive_and_wait();
      }
      // Disabling a perf group between batches preserves its cumulative counts.
      const auto scale = double(counts.enabled_ns) / counts.running_ns;
      local.cycles = tick_count(counts.cycles * scale + 0.5);
      local.instructions = tick_count(counts.instructions * scale + 0.5);
    });
  }
  tick_count elapsed = 0;
  for ( unsigned round = 0; round <= batches; ++round ) {
    for ( unsigned i = 0; i < count; ++i ) {
      auto *p = blocks[i] = abc::alloc(32);
      if ( !p ) std::abort();
      p[31] = byte(i + round);
    }
    const auto start = monotonic_ns();
    sync.arrive_and_wait();
    for ( unsigned left = count; left; ) {
      const auto drained = owner->__remote_drain();
      if ( drained > left ) std::abort();
      left -= drained;
      if ( !drained ) std::this_thread::yield();
    }
    sync.arrive_and_wait();
    if ( round ) elapsed += monotonic_ns() - start;
    for ( unsigned i = 0; i < count; ++i )
      if ( abc::is_present(blocks[i]) ) std::abort();
  }
  for ( unsigned id = 0; id < n; ++id ) {
    workers[id].join();
    if ( !id ) continue;
    senders[0].latency.merge(senders[id].latency);
    senders[0].cycles += senders[id].cycles;
    senders[0].instructions += senders[id].instructions;
  }
  const auto &s = senders[0];
  const auto &h = s.latency;
  std::printf("{\"senders\":%u,\"batch\":%u,\"n\":%llu,\"p50\":%llu,\"p999\":%llu,\"cycles\":%.3f,\"insn\":%.3f,\"ns\":%.3f}\n", n, count,
              h.count, h.percentile(500), h.percentile(999), double(s.cycles) / h.count, double(s.instructions) / h.count,
              double(elapsed) / h.count);
  return h.count == batches * count ? 0 : 4;
}
