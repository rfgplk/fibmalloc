// Distributed under the MIT License.
// See LICENSE for details.
#include "bench_common.hpp"
#ifdef FIBMALLOC_BENCH_EXTERNAL_C
using byte = unsigned char;
using usize = std::size_t;
#else
#include <cmalloc.hpp>
#endif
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
  if ( argc == 2 && std::strcmp(argv[1], "--probe") == 0 ) return 0;
  if ( argc != 2 || !abcmalloc_bench::pin_cpu(std::atoi(argv[1])) ) return 1;
  for ( unsigned i = 0; i < count; ++i ) {
    static_cast<volatile sample *>(recorded)[i].ticks = 0;
    static_cast<byte *volatile *>(blocks)[i] = nullptr;
  }
#ifdef FIBMALLOC_BENCH_EXTERNAL_C
  constexpr auto backing = [] { return usize{}; };
#else
  abc::__boot_abcmalloc();
  constexpr auto backing = [] { return abc::musage(); };
#endif
  const auto base = backing();
  rusage usage[3]{};
  getrusage(RUSAGE_SELF, &usage[0]);
  for ( unsigned i = 0; i < count; ++i ) {
    rusage before{}, after{};
    getrusage(RUSAGE_THREAD, &before);
    const auto start = abcmalloc_bench::ticks();
#ifdef FIBMALLOC_BENCH_EXTERNAL_C
    auto *p = static_cast<byte *>(std::malloc(grant));
#else
    auto *p = abc::alloc(grant);
#endif
    if ( !p ) return 2;
    for ( unsigned j = 0; j < grant; j += 4096 ) static_cast<volatile byte *>(p)[j] = byte(i);
    const auto elapsed = abcmalloc_bench::ticks() - start;
    getrusage(RUSAGE_THREAD, &after);
    recorded[i] = { elapsed, backing(), after.ru_nvcsw + after.ru_nivcsw - before.ru_nvcsw - before.ru_nivcsw };
    blocks[i] = p;
    if ( i + 1 == 256 ) getrusage(RUSAGE_SELF, &usage[1]);
  }
  getrusage(RUSAGE_SELF, &usage[2]);
  for ( auto *p : blocks ) {
#ifdef FIBMALLOC_BENCH_EXTERNAL_C
    std::free(p);
#else
    abc::dealloc(p);
#endif
  }
  std::printf("%zu %ld %ld\n", base, usage[1].ru_minflt - usage[0].ru_minflt, usage[2].ru_minflt - usage[1].ru_minflt);
  for ( auto s : recorded ) std::printf("%llu %zu %ld\n", s.ticks, s.backing, s.switches);
}
