// Distributed under the MIT License.
// See LICENSE for details.
#include "bench_common.hpp"
#include <fib_tree.hpp>
#include <micron/memory/placement_new.hpp>

namespace
{
using namespace abc;
using abcmalloc_bench::clobber;
using abcmalloc_bench::median;
using abcmalloc_bench::monotonic_ns;

constexpr unsigned batch = 256;
__fib_tree fresh[batch];

struct timings {
  double wall, cpu;
};

u64
thread_ns()
{
  timespec ts{};
  if ( clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts) ) std::abort();
  return u64(ts.tv_sec) * 1'000'000'000 + ts.tv_nsec;
}

// read both clocks outside the loop
// thread time excludes the time spent waiting to run
template<class Kernel>
timings
measure_pairs(Kernel kernel, unsigned pairs)
{
  constexpr unsigned trials = 5;
  double wall[trials], cpu[trials];
  for ( unsigned i = 0; i < 2; ++i ) kernel();
  for ( unsigned i = 0; i < trials; ++i ) {
    const auto start_cpu = thread_ns();
    const auto start_wall = monotonic_ns();
    kernel();
    wall[i] = double(monotonic_ns() - start_wall) / pairs;
    cpu[i] = double(thread_ns() - start_cpu) / pairs;
  }
  return { median(wall, trials), median(cpu, trials) };
}

double
initialize()
{
  // window metadata is zeroed before init
  return abcmalloc_bench::measure_lifecycle(
             [] {
               for ( auto &tree : fresh ) new (&tree) __fib_tree{};
             },
             [] {
               for ( unsigned i = 0; i < batch; ++i ) fresh[i].init(i % 4);
               clobber(fresh);
             },
             [] { }, batch, 9)
      .ns_per_op;
}

timings
split()
{
  __fib_tree tree{};
  usize bins[16]{};
  tree.init();
  tree.track(bins);
  // leave one root so each pair has to split and coalesce
  for ( unsigned i = 0; i < __fib_topology.max_rank; ++i )
    if ( tree.heads[i] ) tree.take(i);
  constexpr unsigned pairs = 250000;
  return measure_pairs(
      [&] {
        for ( unsigned i = 0; i < pairs; ++i ) {
          auto id = tree.take(i % 3);
          clobber(&tree);
          tree.release(id);
        }
        clobber(bins);
      },
      pairs);
}

timings
fill()
{
  __fib_tree tree{};
  usize bins[16]{};
  tree.init();
  tree.track(bins);
  u16 ids[__fib_units];
  constexpr unsigned rounds = 250000 / __fib_units;
  return measure_pairs(
      [&] {
        for ( unsigned r = 0; r < rounds; ++r ) {
          for ( auto &id : ids ) id = tree.take(0);
          clobber(ids);
          for ( auto id : ids ) tree.release(id);
        }
        clobber(bins);
      },
      rounds * __fib_units);
}
}      // namespace

int
main()
{
  abcmalloc_bench::pin_from_environment();
  const double init_ns = initialize();
  const auto split_ns = split(), fill_ns = fill();
  std::printf("init %.3f ns/tree, split %.3f ns/pair, fill %.3f ns/pair, split-cpu %.3f ns/pair, fill-cpu %.3f ns/pair\n", init_ns,
              split_ns.wall, fill_ns.wall, split_ns.cpu, fill_ns.cpu);
}
