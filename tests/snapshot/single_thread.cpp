// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"

static_assert(!abc::__default_multithread_safe);
static_assert(!abc::__fib_pointer_inbox);

int
main()
{
  micron::atomic_flag flag{};
  {
    abc::__fib_lock_guard guard{ &flag };
    abc::__external_guard registry;
    if ( flag.test() || abc::__external_lock.test() ) return 1;
  }
  auto hook = micron::__thread_exit_hook;
  if ( !abc::warmup() || micron::__thread_exit_hook != hook ) return 2;
  auto *arena = abc::__current_arena();
  if ( !arena || abc::__arena_pool[0] != arena || abc::__arena_pool_next.get() != 1 || abc::__overflow_head.get() ) return 3;

  auto *p = abc::alloc(32);
  if ( !p || arena->__remote_push(p, 0) || arena->__remote_drain() || !abc::is_present(p) ) return 4;
  p[31] = 42;
  p = static_cast<byte *>(abc::realloc(p, 4096));
  if ( !p || p[31] != 42 || abc::query_size(p) < 4096 ) return 5;
  if ( abc::realloc(p, ~usize{}) || !abc::is_present(p) || p[31] != 42 ) return 6;
  abc::dealloc(p);

  // With one reserved slice the dedicated mapping must use the outside directory.
  auto *large = abc::alloc(3u << 20);
  auto *range = large ? abc::__fib_lookup(large) : nullptr;
  if ( !range || !range->outside || !arena->freeze(large) ) return 7;
  abc::relinquish(large);
  if ( abc::is_present(large) || !abc::musage() ) return 8;

  byte external[32]{};
  if ( !abc::register_external(external, sizeof(external)) || !abc::within(external + 1) ) return 9;
  if ( !abc::unregister_external(external, sizeof(external)) || abc::is_present(external) ) return 10;
  return 0;
}
