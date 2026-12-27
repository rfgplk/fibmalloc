// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"

int
main()
{
  static_assert(abc::__default_zero_on_free || abc::__default_poison_on_free);
  constexpr byte expected = abc::__default_zero_on_free ? 0 : abc::__default_poison_byte;
  constexpr usize size = 96;
  constexpr usize count = abc::__fib_inbox_size + 33;
  abc::__arena owner;
  byte *items[count];
  for ( auto &p : items ) {
    p = owner.push(size).ptr;
    if ( !p ) return 1;
    for ( usize i = 0; i < size; ++i ) p[i] = 0xa7;
  }
  for ( usize i = 0; i < count; ++i )
    if ( !owner.__remote_push(items[i], i % 2 ? size : 0) ) return 2;

  owner.__poll_remote();
  for ( auto *p : items )
    for ( usize i = 0; i < size; ++i )
      if ( p[i] != expected ) return 3;
  return owner.__remote_drain() ? 4 : 0;
}
