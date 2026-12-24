// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"

namespace
{
template<class T>
T
field(const void *p, usize offset)
{
  T value{};
  micron::memcpy(reinterpret_cast<byte *>(&value), static_cast<const byte *>(p) + offset, sizeof(value));
  return value;
}

// NOTE: existing readers skip from the root ids to the counts and max rank
// keep those offsets and the 70 byte stride intact
bool
layouts_match()
{
  const auto *layouts = static_cast<const byte *>(abc::__fib_roots.layouts.ptr);
  for ( const auto &layout : abc::__fib_layouts ) {
    if ( field<u16>(layouts, 64) != layout.count || field<u16>(layouts, 66) != layout.pages || field<u8>(layouts, 68) != layout.max_rank )
      return false;
    for ( unsigned i = 0; i < layout.count; ++i )
      if ( field<u16>(layouts, 2 * i) != layout.roots[i] ) return false;
    layouts += 70;
  }
  return true;
}

int
live_slot(byte *p)
{
  const auto &d = abc::__abc_inspect;
  const auto &roots = abc::__fib_roots;
  const auto nil = static_cast<const byte *>(nullptr);
  const u32 count = field<u32>(roots.arena_count.ptr, 0);
  for ( unsigned i = 0; i < count; ++i ) {
    auto *arena = field<const byte *>(roots.arena_pool.ptr, d.pointer_bytes * i);
    if ( arena == nil ) continue;
    for ( auto *w = field<const byte *>(arena, d.off_windows); w; w = field<const byte *>(w, d.off_window_next) ) {
      auto *base = field<const byte *>(w, d.off_region_base);
      const usize offset = reinterpret_cast<uintptr_t>(p) - reinterpret_cast<uintptr_t>(base);
      if ( offset >= field<usize>(w, d.off_region_size) ) continue;
      const auto first = field<u16>(w, d.off_first_unit + sizeof(u16) * (offset / d.unit));
      if ( !first ) return -1;
      auto *r = w + d.off_runs + (first - 1) * d.run_size;
      const auto *tree = w + d.off_tree;
      const auto node = field<u16>(r, d.off_run_node);
      if ( !node || node > d.node_count || field<u8>(tree, d.off_node_states + node) != abc::__fib_tree::occupied ) return -1;
      const auto mask = field<u16>(tree, d.off_tree_mask);
      for ( unsigned rank = 0; rank < abc::__fib_rank_count; ++rank ) {
        const auto head = field<u16>(tree, d.off_tree_heads + rank * sizeof(u16));
        if ( bool(head) != bool(mask & (1u << rank)) ) return -1;
      }
      auto *address = field<const byte *>(r, d.off_address);
      const auto stride = field<u16>(r, d.off_stride);
      if ( p < address || (!stride && p != address) ) return -1;
      const usize slot = stride ? usize(p - address) / stride : 0;
      if ( slot >= field<u16>(r, d.off_slots) ) return -1;
      return field<u8>(r, d.off_live + slot * d.live_slot_bytes);
    }
  }
  return -1;
}
}      // namespace

int
main()
{
  if ( !abc::abc_inspect_valid(&abc::__abc_inspect) || !layouts_match() ) return 1;
  auto *a = abc::alloc(32), *b = abc::alloc(32);
  if ( !a || !b || a == b || live_slot(a) != 1 || live_slot(b) != 1 ) return 2;
#if defined(MICRON_ABC_INSPECT_DETAILS)
  const auto &detail = abc::__fib_details;
  const auto &roots = abc::__fib_detail_roots;
  static_assert(sizeof(abc::inspection::detail_roots) == 40);
  if ( detail.magic != 0x44424946u || detail.version != 1 || detail.size != sizeof(detail) || detail.pointer_bytes != sizeof(void *)
       || detail.roots_size != sizeof(roots) || detail.arena_size != sizeof(abc::__arena) || detail.layout_size != 70
       || roots.owners.ptr != abc::__arena_owner || roots.doctor.ptr )
    return 9;
  auto *w = static_cast<abc::__fib_window *>(abc::__fib_lookup(a));
  auto *tree = reinterpret_cast<const byte *>(w) + abc::__abc_inspect.off_tree;
  if ( field<bool>(w, detail.region_frozen) || field<bool>(w, detail.window_trim) != w->trim || detail.rank_count != abc::__fib_rank_count
       || detail.link_size != sizeof(abc::__fib_tree::link) || tree + detail.tree_links != reinterpret_cast<const byte *>(w->tree.links) )
    return 10;
  constexpr auto threaded = abc::inspection::pending | abc::inspection::quiescence;
  if constexpr ( abc::__default_multithread_safe ) {
    if ( (detail.features & threaded) != threaded || detail.remote_capacity != abc::__fib_inbox_size
         || detail.remote_tail_bytes != sizeof(u64) || field<usize>(w->owner, detail.remote_head) )
      return 11;
  } else if ( (detail.features & threaded) || detail.remote_capacity || detail.arena_busy || detail.arena_requested )
    return 12;
#endif
  abc::dealloc(a);
  if ( live_slot(a) != 0 || live_slot(b) != 1 ) return 3;
  abc::dealloc(b);

  // the link follows the arena so the cache sizes change its offset
  abc::__arena_node node;
  node.next = &node;
  const auto &d = abc::__abc_inspect;
  if ( d.off_overflow_next > sizeof(node) - sizeof(node.next) || field<abc::__arena_node *>(&node, d.off_overflow_next) != &node ) return 4;
  if ( reinterpret_cast<uintptr_t>(&node) + d.off_overflow_arena != reinterpret_cast<uintptr_t>(&node.arena) ) return 5;

  if constexpr ( abc::__default_per_class_free_cache ) {
    auto *page = abc::alloc(4096);
    if ( !page || live_slot(page) != 1 ) return 6;
    abc::dealloc(page);
    if ( live_slot(page) != 0 ) return 7;
    auto *again = abc::alloc(4096);
    if ( again != page || live_slot(again) != 1 ) return 8;
    abc::dealloc(again);
  }
}
