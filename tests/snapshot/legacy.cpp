// Distributed under the MIT License.
// See LICENSE for details.

// LEGACY

/*#include "../../src/cmalloc.hpp"

#include "../../src/book.hpp"
#include "../../src/cache_list.hpp"
#include "../../src/free_list.hpp"

template<class Sheet>
bool
move_sheet(abc::__arena *owner)
{
  static_assert(!micron::is_copy_constructible_v<Sheet> && !micron::is_copy_assignable_v<Sheet>);
  static_assert(micron::is_move_constructible_v<Sheet> && micron::is_move_assignable_v<Sheet>);
  Sheet dest(owner, abc::__get_kernel_chunk(abc::__sheet_align));
  auto *original = dest.addr();
  auto *kept = original;
  {
    Sheet source(owner, abc::__get_kernel_chunk(abc::__sheet_align));
    kept = source.addr();
    auto block = source.mark(64);
    if ( !block.ptr ) return false;
    Sheet moved(micron::move(source));
    if ( !source.empty() || !moved.find(block.ptr) ) return false;
    dest = micron::move(moved);
    if ( !moved.empty() || abc::__owner_of(original) || !dest.find(block.ptr) ) return false;
    dest = micron::move(dest);
    if ( !dest.try_unmark(block) ) return false;
  }
  if ( dest.addr() != kept || abc::__owner_of(kept) != owner ) return false;
  dest.release();
  return !abc::__owner_of(kept);
}

template<class Pool>
bool
retired(Pool &pool)
{
  const auto first = pool.temporal_allocate(128);
  if ( !first.ptr || pool.tombstone(first.ptr) != abc::__flag_tombstoned || pool.used() ) return false;
  const auto next = pool.temporal_allocate(128);
  if ( !next.ptr || next.ptr == first.ptr ) return false;
  const auto used = pool.used();
  return pool.deallocate(first.ptr) == abc::__flag_ok && pool.used() == used && pool.deallocate(next.ptr) == abc::__flag_ok && !pool.used();
}

int
main()
{
  // a low address still needs the outside index before the first reservation
  auto *low = reinterpret_cast<byte *>(abc::__sheet_align);
  abc::__fib_region region{ nullptr, low, 4096, abc::__sheet_align, true, false, true };
  if ( !abc::__fib_publish(region, true) || abc::__fib_lookup(low) != &region ) return 6;
  if ( !abc::__fib_publish(region, false) || abc::__fib_lookup(low) ) return 7;

  alignas(4096) static byte storage[65536];
  byte tags[16]{};
  abc::__tlsf_list<micron::__chunk<byte>, 64, 64> tlsf({ storage, sizeof(storage) });
  if ( !retired(tlsf) ) return 1;
  const auto left = tlsf.allocate(64);
  const auto right = tlsf.allocate(64);
  if ( !left.ptr || !right.ptr ) return 8;
  tlsf.deallocate(left.ptr);
  tlsf.deallocate(right.ptr);
  if ( tlsf.is_allocated(right.ptr) ) return 9;
  const auto small = tlsf.temporal_allocate(1985);
  const auto larger = tlsf.temporal_allocate(2112);
  if ( !small.ptr || !larger.ptr || larger.len < 2112 ) return 2;
  abc::__buddy_list<micron::__chunk<byte>, 4096, 64> buddy({ storage, sizeof(storage) }, tags);
  if ( !retired(buddy) ) return 3;

  auto *owner = abc::__current_arena();
  abc::__oor_insert(owner, storage, sizeof(storage));
  abc::__oor_retire(storage, sizeof(storage));
  abc::__oor_insert(owner, storage, 4096);
  abc::__oor_retire(storage, 4096);
  abc::__oor_insert(owner, storage, sizeof(storage));
  if ( abc::__oor_owner_of(storage + 32) != owner ) return 4;
  abc::__oor_retire(storage, sizeof(storage));
  if ( abc::__oor_owner_of(storage + 32) ) return 5;
  if ( !move_sheet<abc::sheet<4096>>(owner) || !move_sheet<abc::tlsf_sheet<64>>(owner) ) return 10;
}
*/
