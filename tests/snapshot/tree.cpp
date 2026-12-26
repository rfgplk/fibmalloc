// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/fib_tree.hpp"
#include <cstdio>
#include <cstdlib>

namespace
{
using namespace abc;

static_assert(!micron::is_copy_constructible_v<__fib_tree> && !micron::is_move_constructible_v<__fib_tree>);
static_assert(!micron::is_copy_assignable_v<__fib_tree> && !micron::is_move_assignable_v<__fib_tree>);

void
verify(bool value)
{
  if ( !value ) std::abort();
}

unsigned rng = 2654435761u;

unsigned
draw()
{
  rng ^= rng << 13;
  rng ^= rng >> 17;
  return rng ^= rng << 5;
}

void
verify_lists(const __fib_tree &tree, const usize *bins)
{
  bool seen[2 * __fib_units + 1]{};
  unsigned mask = 0;
  for ( unsigned rank = 0; rank < __fib_rank_count; ++rank ) {
    usize count = 0;
    u16 previous = 0;
    for ( auto id = tree.heads[rank]; id; id = tree.links[id].next ) {
      verify(id <= __fib_topology.count && !seen[id]);
      seen[id] = true;
      verify(__fib_topology.nodes[id].rank == rank && tree.links[id].prev == previous);
      previous = id;
      ++count;
    }
    if ( count ) mask |= 1u << rank;
    verify(count == bins[rank]);
  }
  verify(tree.mask == mask && tree.state[__fib_nil] == __fib_tree::inactive);
  for ( unsigned id = 1; id <= __fib_topology.count; ++id ) verify(seen[id] == (tree.state[id] == __fib_tree::available));
}

void
exercise(unsigned layout_id)
{
  const auto &layout = __fib_layouts[layout_id];
  __fib_tree tree{};
  usize bins[__fib_rank_count]{};
  if ( layout_id & 1 ) tree.track(bins);
  tree.init(layout_id);
  tree.track(bins);
  verify_lists(tree, bins);
  verify(!tree.take(__fib_rank_count) && !tree.take(32) && !tree.take(255));
  verify_lists(tree, bins);
  bool busy[__fib_units]{};
  u16 live[__fib_units]{};
  unsigned count = 0;
  auto take = [&](unsigned rank) {
    // check every interval at this rank against a flat occupancy map
    unsigned prefix[__fib_units + 1]{};
    for ( unsigned i = 0; i < __fib_units; ++i ) prefix[i + 1] = prefix[i] + busy[i];
    usize possible = 0;
    for ( unsigned i = 1; i <= __fib_topology.count; ++i ) {
      auto node = __fib_topology.nodes[i];
      if ( node.rank == rank && node.start + __fib_topology.sizes[rank] <= layout.pages
           && prefix[node.start] == prefix[node.start + __fib_topology.sizes[rank]] ) {
        ++possible;
      }
    }
    usize supply = 0;
    for ( unsigned i = rank; i <= __fib_topology.max_rank; ++i ) supply += bins[i] * __fib_yields.entries[i][rank];
    verify(supply == possible);
    // walk the child links independently of the preorder shortcut
    u16 expected = 0;
    for ( unsigned i = rank; i < __fib_rank_count && !expected; ++i ) expected = tree.heads[i];
    while ( expected && __fib_topology.nodes[expected].rank != rank ) {
      const auto left = __fib_topology.nodes[expected].child;
      const auto right = __fib_topology.nodes[left].sibling;
      expected = __fib_topology.nodes[right].rank >= rank ? right : left;
    }
    u16 id = tree.take(static_cast<u8>(rank));
    verify(id == expected);
    verify(bool(possible) == bool(id));
    if ( !id ) return;
    auto node = __fib_topology.nodes[id];
    verify(node.rank == rank && node.start + __fib_topology.sizes[rank] <= __fib_units);
    for ( unsigned i = node.start; i < node.start + __fib_topology.sizes[rank]; ++i ) {
      verify(!busy[i]);
      busy[i] = true;
    }
    live[count++] = id;
  };
  auto release = [&](unsigned i) {
    auto id = live[i];
    live[i] = live[--count];
    auto node = __fib_topology.nodes[id];
    for ( unsigned j = node.start; j < node.start + __fib_topology.sizes[node.rank]; ++j ) {
      verify(busy[j]);
      busy[j] = false;
    }
    tree.release(id);
  };
  for ( unsigned rank = 0; rank <= __fib_topology.max_rank; ++rank ) {
    for ( unsigned n = 0; n <= __fib_units / __fib_topology.sizes[rank]; ++n ) take(rank);
    while ( count ) release(draw() % count);
  }
  for ( unsigned step = 0; step < 50000; ++step ) {
    if ( !(step % 503) ) {
      usize other[__fib_rank_count]{};
      tree.track(other);
      for ( auto n : bins ) verify(!n);
      verify_lists(tree, other);
      tree.track(bins);
      for ( auto n : other ) verify(!n);
    }
    if ( count && draw() % 100 < 42 )
      release(draw() % count);
    else
      take(draw() % (__fib_topology.max_rank + 1));
  }
  while ( count ) release(draw() % count);
  verify_lists(tree, bins);
  for ( unsigned i = 0; i < layout.count; ++i ) {
    u16 root = layout.roots[i];
    verify(tree.state[root] == __fib_tree::available);
  }
  tree.track(nullptr);
  for ( auto n : bins ) verify(!n);
  std::printf("verified %zu pages, %u roots, %u nodes\n", usize(layout.pages), layout.count, __fib_topology.count);
}
}      // namespace

int
main()
{
  for ( unsigned i = 0; i < 4; ++i ) exercise(i);
}
