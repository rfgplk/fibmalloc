// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"

namespace
{
void
remove_other_windows(abc::__arena &arena, abc::__fib_window *keep)
{
  auto *w = keep;
  while ( w->prev ) w = w->prev;
  while ( w ) {
    auto *next = w->next;
    if ( w != keep ) arena.reset_page(w->base);
    w = next;
  }
}
}      // namespace

int
main()
{
  abc::__arena arena;
  auto anchor = arena.push(32);
  if ( !anchor.ptr ) return 1;
  auto *region = abc::__fib_lookup(anchor.ptr);
  if ( !region || region->direct ) return 1;
  auto *w = static_cast<abc::__fib_window *>(region);
  const auto first = w->start[static_cast<usize>(anchor.ptr - w->base) / abc::__fib_unit];
  if ( !first ) return 1;
  auto &anchor_run = w->runs[first - 1];
  const usize largest = usize(abc::__fib_topology.sizes[abc::__fib_layouts[w->layout].max_rank]) * abc::__fib_unit;
  const usize request = micron::min(largest, abc::__fib_direct_limit);
  const unsigned rank = abc::__fib_ranks.entries[(request + abc::__fib_unit - 1) / abc::__fib_unit];

  // split every large enough extent and hold the smaller grants
  // free them together to fill the parked lists
  byte *pages[abc::__fib_units]{};
  unsigned count = 0;
  while ( w->tree.mask & (~0u << rank) ) {
    remove_other_windows(arena, w);
    auto grant = arena.push(8 * abc::__fib_unit);
    if ( !grant.ptr || abc::__fib_lookup(grant.ptr) != w || count == abc::__fib_units ) return 2;
    pages[count++] = grant.ptr;
  }
  if ( !count ) return 3;
  for ( unsigned i = 0; i < count; ++i ) arena.pop(pages[i]);
  remove_other_windows(arena, w);

  // the grant stays live until the owner drains the queue
  anchor.ptr[0] = 91;
  auto *anchor_address = reinterpret_cast<addr_t *>(anchor.ptr);
  if ( !arena.__remote_push(anchor.ptr, 0) ) return 4;
  auto other = arena.push(request);
  if ( !other.ptr || !arena.present(anchor_address) || anchor.ptr[0] != 91 ) return 5;
  if ( !FIBMALLOC_SUBTREE_RECLAIM && abc::__fib_lookup(other.ptr) == w ) return 5;
  other.ptr[request - 1] = 37;
  if ( anchor.ptr[0] != 91 ) return 5;
  arena.pop(other.ptr);
  if ( arena.__remote_drain() != 1 || arena.present(anchor_address) ) return 6;
  remove_other_windows(arena, w);

  auto grant = arena.push(request);
  if ( !grant.ptr || grant.len < request ) return 7;
  const bool reused = abc::__fib_lookup(grant.ptr) == w;
  if ( !abc::__fib_class_demand[1] && !reused ) return 8;
  if ( abc::__fib_class_demand[1] && ((!FIBMALLOC_SUBTREE_RECLAIM && reused) || !anchor_run.node || anchor_run.cls != 1) ) return 8;
  grant.ptr[request - 1] = 43;
  arena.pop(grant.ptr);
  auto small = arena.push(32);
  if ( !small.ptr || small.len < 32 || !arena.present(reinterpret_cast<addr_t *>(small.ptr)) ) return 9;
  arena.pop(small.ptr);
}
