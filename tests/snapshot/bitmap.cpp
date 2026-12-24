// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"

int
main()
{
  using namespace abc;
  // Check both ends of each request bucket against the capacity and slack rules.
  constexpr auto &table = __fib_classes_by_size;
  for ( unsigned i = 0; i < 128; ++i ) {
    const unsigned low = i * 32 + 1, high = (i + 1) * 32;
    u32 expected = 0;
    for ( auto entry : table.entries ) {
      const auto bytes = unsigned(entry.cls) * 32;
      if ( bytes >= high && bytes <= low + low / 2 + 31 ) expected |= 1u << entry.magazine;
    }
    if ( expected != table.compatible[i] || micron::countr_zero(expected) != table.entries[i].magazine ) return 1;
    if ( i < 16 && table.entries[i].magazine != i ) return 2;
  }

  __arena arena;
  auto first = arena.push(128);
  if ( !first.ptr || first.len != 128 ) return 3;
  // A 96-byte request can use a spare 128-byte slot. Provisioned classes stay separate.
  constexpr bool reuse = __fib_bitmap_reuse && !__fib_has_class_demand && !__fib_run_batch;
  auto next = arena.push(96);
  if ( !next.ptr || next.ptr == first.ptr || next.len != (reuse ? 128 : 96) ) return 4;
  if ( !arena.ts_pop(next) ) return 5;
  for ( unsigned i = 0; i < 30; ++i ) {
    auto item = arena.push(128);
    if ( !item.ptr || item.ptr == next.ptr || item.len != 128 ) return 6;
  }
  // The retired slot cannot supply the next request, even after the run fills.
  auto exact = arena.push(96);
  if ( !exact.ptr || exact.len != 96 || exact.ptr == next.ptr ) return 7;
  if ( !arena.freeze(first.ptr) ) return 8;
  auto fresh = arena.push(96);
  if ( !fresh.ptr || __fib_lookup(fresh.ptr) == __fib_lookup(first.ptr) ) return 9;
  arena.reset_page(fresh.ptr);
  auto again = arena.push(96);
  if ( !again.ptr || again.len != 96 || !arena.pop(again) ) return 10;

  // Exhaust both vacancy words, then return one slot to each word.
  byte *items[128];
  for ( auto &p : items ) {
    p = arena.push(32).ptr;
    if ( !p ) return 11;
  }
  if ( !arena.pop(items[127]) || !arena.pop(items[63]) ) return 12;
  if ( arena.push(32).ptr != items[63] || arena.push(32).ptr != items[127] ) return 13;
}
