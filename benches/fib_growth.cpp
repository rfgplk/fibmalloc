// Distributed under the MIT License.
// See LICENSE for details.
#include "bench_common.hpp"
#include <cmalloc.hpp>
#include <sys/resource.h>

namespace
{
constexpr unsigned count = 1024, grant = 32768;
byte *blocks[count]{};

struct sample {
  unsigned long long ticks;
  usize backing;
  long switches;
};

sample recorded[count]{};
}      // namespace

int
main(int argc, char **argv)
{
  if ( argc != 2 || !abcmalloc_bench::pin_cpu(std::atoi(argv[1])) ) return 1;
  for ( unsigned i = 0; i < count; ++i ) {
    static_cast<volatile sample *>(recorded)[i].ticks = 0;
    static_cast<byte *volatile *>(blocks)[i] = nullptr;
  }
  abc::__boot_abcmalloc();
  const auto base = abc::musage();
  rusage usage[3]{};
  getrusage(RUSAGE_SELF, &usage[0]);
  for ( unsigned i = 0; i < count; ++i ) {
    rusage before{}, after{};
    getrusage(RUSAGE_THREAD, &before);
    const auto start = abcmalloc_bench::ticks();
    auto *p = abc::alloc(grant);
    if ( !p ) return 2;
    for ( unsigned j = 0; j < grant; j += 4096 ) static_cast<volatile byte *>(p)[j] = byte(i);
    const auto elapsed = abcmalloc_bench::ticks() - start;
    getrusage(RUSAGE_THREAD, &after);
    recorded[i] = { elapsed, abc::musage(), after.ru_nvcsw + after.ru_nivcsw - before.ru_nvcsw - before.ru_nivcsw };
    blocks[i] = p;
    if ( i + 1 == 256 ) getrusage(RUSAGE_SELF, &usage[1]);
  }
  getrusage(RUSAGE_SELF, &usage[2]);
  for ( auto *p : blocks ) abc::dealloc(p);
  std::printf("%zu %ld %ld\n", base, usage[1].ru_minflt - usage[0].ru_minflt, usage[2].ru_minflt - usage[1].ru_minflt);
  for ( auto s : recorded ) std::printf("%llu %zu %ld\n", s.ticks, s.backing, s.switches);
}
