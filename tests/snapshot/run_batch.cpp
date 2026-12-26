// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"

int
main()
{
  byte *slots[256]{};
  auto *owner = abc::__current_arena();
  for ( unsigned i = 0; i < 256; ++i ) {
    auto *p = slots[i] = abc::alloc(32);
    if ( !p ) return 1;
    p[0] = byte(i);
    p[31] = byte(~i);
    if ( !i ) {
      auto *region = abc::__fib_lookup(p);
      if ( !region || region->direct ) return 2;
      auto *w = static_cast<abc::__fib_window *>(region);
      const auto page = static_cast<usize>(p - w->base) / abc::__fib_unit;
      if ( !w->start[page] ) return 2;
      auto &r = w->runs[w->start[page] - 1];
      constexpr bool cached = abc::__default_per_class_free_cache;
      if ( r.slots != 128 || !r.has(0) || r.used != (cached ? 64 : 1) || r.vacant_bits[0] != (cached ? 0 : ~u64{ 1 }) ) return 2;
      for ( unsigned j = 1; j < 64; ++j )
        if ( r.has(j) || abc::is_present(r.address + j * 32) ) return 3;
    }
  }
  for ( unsigned i = 0; i < 256; ++i )
    if ( slots[i][0] != byte(i) || slots[i][31] != byte(~i) ) return 4;
  for ( unsigned i = 0; i < 128; ++i ) {
    if ( abc::__route_dealloc(slots[i] + 1, 0) ) return 5;
    abc::dealloc(slots[i]);
    if ( abc::__route_dealloc(slots[i], 0) ) return 6;
  }
  // the other run has pending frees in both queues
  for ( unsigned i = 128; i < 248; ++i )
    if ( !owner->__remote_push(slots[i], 0) ) return 7;
  while ( owner->__remote_drain() ) {
  }
  for ( unsigned i = 128; i < 248; ++i )
    if ( abc::is_present(slots[i]) ) return 8;
  auto *w = abc::__fib_lookup(slots[255]);
  abc::freeze_sheet(slots[255]);
  auto *next = abc::alloc(32);
  if ( !next || abc::__fib_lookup(next) == w ) return 9;
  for ( unsigned i = 248; i < 256; ++i ) {
    if ( !abc::is_present(slots[i]) || slots[i][0] != byte(i) ) return 10;
    abc::dealloc(slots[i]);
  }
  abc::relinquish(next);
  return abc::is_present(next) ? 11 : 0;
}
