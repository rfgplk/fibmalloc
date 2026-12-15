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
}
