// Distributed under the MIT License.
// See LICENSE for details.
#include "sparse_window.hpp"

int
main()
{
  fib_test::sparse_window fixture;
  if ( !fixture.prepare() ) return 1;
  auto &arena = fixture.arena;
  auto &w = *fixture.home;
  auto *anchor = fixture.anchor;
  const auto page = usize(fixture.quarantine - w.base) / abc::__fib_unit;
  auto &quarantined = w.runs[w.start[page] - 1];
  const auto node = quarantined.node;
  auto grant = arena.push(262144);
  if ( !grant.ptr || (abc::__fib_lookup(grant.ptr) == &w) != bool(FIBMALLOC_SUBTREE_RECLAIM) ) return 2;
  for ( usize offset = 0; offset < grant.len; offset += abc::__fib_unit ) grant.ptr[offset] = 79;
  if ( !arena.present(reinterpret_cast<addr_t *>(anchor)) || anchor[0] != 123 || !node || quarantined.node != node ) return 3;
  unsigned runs = 0, pages = 0;
  for ( unsigned i = 0; i < abc::__fib_layouts[w.layout].pages; ++i )
    if ( const auto &r = w.runs[i]; r.node ) {
      auto shape = abc::__fib_topology.nodes[r.node];
      if ( w.tree.state[r.node] != abc::__fib_tree::occupied ) return 4;
      ++runs;
      pages += abc::__fib_topology.sizes[shape.rank];
      for ( unsigned i = 0; i < abc::__fib_topology.sizes[shape.rank]; ++i )
        if ( w.start[shape.start + i] != shape.start + 1 ) return 5;
    }
  if ( pages != w.pages_in_use || runs != w.runs_in_use ) return 6;
  if ( arena.__remote_drain() != 1 || arena.present(reinterpret_cast<addr_t *>(anchor)) ) return 7;
  if ( !arena.pop(grant.ptr) || arena.pop(grant.ptr) ) return 8;
}
