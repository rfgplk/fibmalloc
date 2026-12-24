// Distributed under the MIT License.
// See LICENSE for details.
#include <micron/thread/thread_types/auto_thread.hpp>

#include <micron/cmalloc.hpp>
#include <micron/sync/latch.hpp>

static_assert(!__STDC_HOSTED__ && abc::__default_multithread_safe);

namespace
{
constexpr unsigned count = 1024;
byte *items[2][count];
abc::__arena *arenas[2];
micron::barrier handoff{ 2 };
thread_local unsigned marker;

unsigned
size_of(unsigned i)
{
  return i % 4 ? 1 + (i * 73) % 512 : 4096;
}

void
worker(unsigned id)
{
  if ( marker ) micron::sys_exit(1);
  marker = id + 1;
  auto *owner = abc::__current_arena();
  if ( !owner ) micron::sys_exit(2);
  arenas[id] = owner;
  for ( unsigned round = 0; round < 8; ++round ) {
    for ( unsigned i = 0; i < count; ++i ) {
      auto *p = items[id][i] = abc::alloc(size_of(i));
      if ( !p ) micron::sys_exit(3);
      p[size_of(i) - 1] = byte(i + id + round);
    }
    handoff.arrive_and_wait();
    for ( unsigned i = 0; i < count; ++i ) {
      auto *p = items[1 - id][i];
      const auto size = size_of(i);
      if ( p[size - 1] != byte(i + 1 - id + round) || abc::query_size(p) < size ) micron::sys_exit(4);
      if ( !(i % 127) )
        abc::retire(p);
      else if ( i & 1 )
        abc::dealloc(p, size);
      else
        abc::dealloc(p);
    }
    handoff.arrive_and_wait();
    while ( owner->__remote_drain() ) {
    }
    for ( auto *p : items[id] )
      if ( abc::is_present(p) ) micron::sys_exit(5);
    if ( marker != id + 1 || abc::__tls_arena != owner ) micron::sys_exit(6);
    handoff.arrive_and_wait();
  }
}

bool
released(abc::__arena *arena)
{
  for ( unsigned i = 0; i < abc::__max_arenas; ++i )
    if ( abc::__arena_pool[i] == arena ) return abc::__arena_owner[i].get(micron::memory_order_acquire) == abc::__arena_slot_free;
  return false;
}
}      // namespace

int
main(int, char **, char **)
{
  auto *main_arena = abc::__current_arena();
  if ( !main_arena ) return 7;
  for ( unsigned wave = 0; wave < 2; ++wave ) {
    auto *first = arenas[0], *second = arenas[1];
    {
      micron::auto_thread<> a{ worker, 0u }, b{ worker, 1u };
    }
    if ( marker ) return 8;
    if ( !arenas[0] || !arenas[1] || arenas[0] == arenas[1] ) return 11;
    if ( !released(arenas[0]) ) return 12;
    if ( !released(arenas[1]) ) return 13;
    if ( wave )
      for ( auto *arena : arenas )
        if ( arena != first && arena != second ) return 9;
  }
  return abc::__tls_arena != main_arena ? 10 : 0;
}
