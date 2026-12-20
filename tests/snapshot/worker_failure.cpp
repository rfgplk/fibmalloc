// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"
#include <atomic>
#include <cstdlib>
#include <sys/resource.h>
#include <thread>

int
main()
{
  if ( !abc::__current_arena() ) return 1;
  rlimit old{};
  if ( getrlimit(RLIMIT_AS, &old) ) return 2;
  auto limit = old;
  limit.rlim_cur = 1;
  if ( setrlimit(RLIMIT_AS, &limit) ) return 3;
  abc::__boot_abcmalloc();
  if ( abc::warmup() || abc::musage() ) return 4;
  if ( setrlimit(RLIMIT_AS, &old) || !abc::warmup() ) return 5;
  const auto provisioned = abc::musage();
  if ( !provisioned || provisioned < abc::__fib_bytes_per_worker || !abc::warmup() || abc::musage() != provisioned ) return 6;

  byte *block = abc::alloc(64);
  if ( !block ) return 1;
  std::atomic<unsigned> stage{};
  std::thread worker([&] {
    while ( stage.load(std::memory_order_acquire) != 1 ) __cpu_pause();
    if ( abc::warmup() || abc::alloc(64) || abc::salloc(64) || abc::calloc(8, 8) || abc::query_size(block) < 64 ) std::abort();
    abc::free(block);
    stage.store(2, std::memory_order_release);
    while ( stage.load(std::memory_order_acquire) != 3 ) __cpu_pause();
    if ( !abc::warmup() ) std::abort();
    auto *p = abc::alloc(64);
    if ( !p ) std::abort();
    abc::dealloc(p);
  });
  if ( setrlimit(RLIMIT_AS, &limit) ) std::abort();
  stage.store(1, std::memory_order_release);
  while ( stage.load(std::memory_order_acquire) != 2 ) __cpu_pause();
  auto *owner = abc::__current_arena();
  owner->__maybe_drain();
  if ( abc::is_present(block) || setrlimit(RLIMIT_AS, &old) ) std::abort();
  stage.store(3, std::memory_order_release);
  worker.join();
}
