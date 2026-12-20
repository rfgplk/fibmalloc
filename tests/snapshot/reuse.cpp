// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"

int
main()
{
  // a 768 byte slot can span two pages and hit either hint
  // only the exact start can release it
  byte *slots[48]{};
  for ( auto &p : slots ) {
    p = abc::alloc(700);
    if ( !p ) return 1;
  }
  for ( auto *p : slots ) {
    if ( abc::__route_dealloc(p + 32, 0) || abc::__route_dealloc(p + 699, 0) || abc::query_size(p) < 700 ) return 2;
    abc::dealloc(p);
    if ( abc::__route_dealloc(p, 0) ) return 3;
  }

  auto a = abc::balloc(4096), b = abc::balloc(8192);
  if ( !a.ptr || !b.ptr || abc::__route_dealloc(b.ptr + 4096, 0) ) return 4;
  abc::dealloc(b.ptr);
  if ( abc::__route_dealloc(b.ptr, 0) ) return 5;
  auto *again = abc::alloc(6000);
  if ( again != b.ptr || !abc::is_present(a.ptr) ) return 6;
  abc::dealloc(a.ptr);
  abc::dealloc(again);

  // freezing or recycling a window must clear its hints
  // a cached neighbour must never come back from a frozen window
  auto *first = abc::alloc(96), *second = abc::alloc(96);
  if ( !first || !second || abc::__fib_lookup(first) != abc::__fib_lookup(second) ) return 7;
  abc::dealloc(second);
  abc::freeze_sheet(first);
  auto *fresh = abc::alloc(96);
  if ( !fresh || abc::__fib_lookup(fresh) == abc::__fib_lookup(first) || abc::__route_dealloc(second, 0) ) return 8;
  if ( !abc::is_present(first) ) return 9;
  abc::dealloc(first);
  abc::relinquish(fresh);
  if ( abc::__route_dealloc(fresh, 0) ) return 10;

  // the largest small class and a whole page have the same capacity
  auto *anchor = abc::alloc(4095);
  auto *page = abc::alloc(4096);
  if ( !anchor || !page ) return 11;
  abc::dealloc(page);
  auto *slot = abc::alloc(4095);
  if ( !slot || slot == page || abc::is_present(page) ) return 12;
  abc::dealloc(slot);
  auto *whole = abc::alloc(4096);
  if ( whole != page || abc::is_present(slot) ) return 13;

  // a queued free must clear the live byte before reuse
  auto *owner = abc::__current_arena();
  if ( !owner->__remote_push(whole, 0) || owner->__remote_drain() != 1 ) return 14;
  if ( abc::is_present(whole) || abc::__route_dealloc(whole, 0) ) return 15;
  if ( abc::alloc(4096) != whole || !abc::is_present(whole) ) return 16;
  abc::dealloc(anchor);
  abc::dealloc(whole);
  abc::relinquish(whole);
  if ( abc::__fib_lookup(whole) ) return 17;

  // the prefix fits in the first page even when the payload fills the second
  auto aligned = abc::aligned_balloc(4096, 4096);
  if ( !aligned.ptr || aligned.len < 4096 || reinterpret_cast<uintptr_t>(aligned.ptr) % 4096 ) return 18;
  auto *raw = abc::__aligned_base_of(aligned.ptr);
  if ( !raw || raw + 4096 != aligned.ptr || abc::query_size(raw) != 8192 ) return 19;
  aligned.ptr[4095] = 77;
  abc::free(aligned.ptr);
  if ( abc::is_present(raw) || abc::__route_dealloc(raw, 0) ) return 20;

  // spill the last page when its rank list is full
  byte *pages[257]{};
  for ( auto &p : pages )
    if ( !(p = abc::alloc(4096)) ) return 21;
  for ( auto *p : pages ) abc::dealloc(p);
  if ( abc::__route_dealloc(pages[256], 0) ) return 22;
  // the small allocation can reuse the released page
  auto *small = abc::alloc(32);
  if ( !small ) return 22;
  small[0] = 123;
  for ( auto &p : pages )
    if ( !(p = abc::alloc(4096)) ) return 23;
  for ( auto *p : pages )
    if ( !abc::__route_dealloc(p, 0) ) return 24;
  if ( !abc::is_present(small) || small[0] != 123 ) return 24;
  abc::dealloc(small);

  // moving the last entry into a hole must move its slot index too
  abc::__fib_magazine<false> cache{};
  abc::__fib_run removed{}, kept{};
  removed.used = kept.used = 1;
  byte discarded{}, saved{};
  if ( !cache.put(&discarded, removed, 65) || !cache.put(&saved, kept, 127) ) return 25;
  cache.evict([&](auto *run) { return run == &removed; });
  if ( cache.empty() || removed.used || removed.vacant_bits[1] != 2 || kept.used != 1 ) return 26;
  auto item = cache.take();
  if ( !cache.empty() || item.ptr != &saved || item.run != &kept || item.slot != 127 ) return 27;
}
