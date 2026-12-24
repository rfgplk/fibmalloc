// Distributed under the MIT License.
// See LICENSE for details.
#include "bench_common.hpp"
#include <cmalloc.hpp>

#include "hardware_counters.hpp"

namespace
{
// Keep this loop identifiable in the disassembly and compiler stack report.
[[gnu::noinline]] void
fill(abc::__arena &arena, byte **slots, const unsigned *sizes, unsigned count)
{
  for ( unsigned i = 0; i < count; ++i ) slots[i] = arena.push(sizes[i]).ptr;
}

bool
measure(const char *name, unsigned count, unsigned classes, unsigned size)
{
  abc::__arena arena;
  abcmalloc_bench::hardware_counters pmu;
  unsigned sizes[512]{};
  byte *slots[512]{};
  // Keep one live slot per requested class. For the fallback case only a larger run exists at startup.
  if ( !classes && !arena.push(160).ptr ) return false;
  for ( unsigned i = 1; i <= classes; ++i )
    if ( !arena.push(i * 32).ptr ) return false;
  for ( unsigned i = 0; i < count; ++i ) sizes[i] = size ? size : 32 * (1 + i % classes);
  unsigned state = 902314;
  for ( unsigned i = count - 1; i; --i ) {
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    std::swap(sizes[i], sizes[state % (i + 1)]);
  }
  constexpr unsigned warmup = 512, repeats = 3500;
  abcmalloc_bench::counters c{};
  for ( unsigned k = 0; k < repeats + warmup; ++k ) {
    if ( k >= warmup ) pmu.start();
    fill(arena, slots, sizes, count);
    if ( k >= warmup ) c = pmu.stop();
    // Return slots to the run directly. Regular dealloc would populate the per-class cache.
    for ( unsigned i = 0; i < count; ++i )
      if ( !slots[i] || !arena.pop(slots[i]) ) return false;
  }
  if ( pmu.error || !c.running_ns || !c.instructions || !c.cycles ) {
    std::fprintf(stderr, "User CPU counters unavailable (perf_event_open error %d)\n", pmu.error);
    return false;
  }
  const auto scale = double(c.enabled_ns) / c.running_ns / (count * repeats);
  std::printf("%s %.3f %.3f\n", name, c.cycles * scale, c.instructions * scale);
  return true;
}
}      // namespace

int
main()
{
  return measure("32B", 127, 1, 32) && measure("mixed", 112, 16, 0) && measure("128B-in-160B", 24, 0, 128) && measure("burst", 512, 16, 0)
             ? 0
             : 1;
}
