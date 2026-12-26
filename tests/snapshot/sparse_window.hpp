// Distributed under the MIT License.
// See LICENSE for details.
#pragma once
#include "../../src/cmalloc.hpp"

namespace fib_test
{
struct sparse_window {
  abc::__arena arena;
  abc::__fib_window *home{};
  byte *anchor{}, *quarantine{};

  void
  remove_other_windows()
  {
    auto *w = home;
    while ( w->prev ) w = w->prev;
    while ( w ) {
      auto *next = w->next;
      if ( w != home ) arena.reset_page(w->base);
      w = next;
    }
  }

  bool
  prepare()
  {
    constexpr usize size = 8 * abc::__fib_unit;
    const unsigned rank = abc::__fib_ranks.entries[8];
    byte *blocks[abc::__fib_units]{};
    unsigned count = 0;
    do {
      if ( home ) remove_other_windows();
      auto *p = arena.push(size).ptr;
      if ( !p || count == abc::__fib_units ) return false;
      auto *region = abc::__fib_lookup(p);
      if ( !region || region->direct ) return false;
      if ( !home ) home = static_cast<abc::__fib_window *>(region);
      if ( region != home ) return false;
      blocks[count++] = p;
      if ( !anchor || p > anchor ) {
        quarantine = anchor;
        anchor = p;
      } else if ( !quarantine || p > quarantine )
        quarantine = p;
    } while ( home->tree.mask & (~0u << rank) );
    if ( !quarantine ) return false;
    for ( unsigned i = 0; i < count; ++i )
      if ( blocks[i] != anchor && blocks[i] != quarantine ) arena.pop(blocks[i]);
    arena.ts_pop(quarantine);
    anchor[0] = 123;
    remove_other_windows();
    return arena.__remote_push(anchor, 0);
  }
};
}      // namespace fib_test
