// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"

namespace
{
bool
poll(abc::__arena &owner, unsigned count, unsigned expected)
{
  byte *items[abc::__fib_inbox_size + 8]{};
  for ( unsigned i = 0; i < count; ++i ) {
    items[i] = owner.push(96).ptr;
    if ( !items[i] ) return false;
  }
  for ( unsigned i = 0; i < count; ++i )
    if ( !owner.__remote_push(items[i], 0) ) return false;

  owner.__poll_remote();
  if ( owner.present(reinterpret_cast<addr_t *>(items[0])) ) return false;
  // the first spill must be serviced alongside the oldest ring entry
  if ( count > abc::__fib_inbox_size && owner.present(reinterpret_cast<addr_t *>(items[abc::__fib_inbox_size])) ) return false;
  unsigned drained = 0;
  while ( unsigned n = owner.__remote_drain() ) {
    if ( n > 64 ) return false;
    drained += n;
  }
  return drained == count - expected;
}
}      // namespace

int
main()
{
  abc::__arena owner;
  if ( !poll(owner, 2, 1) ) return 1;
  if ( abc::__fib_inbox_size >= 12 && !poll(owner, 12, 2) ) return 2;
  if ( !poll(owner, abc::__fib_inbox_size + 1, 2) ) return 3;
  if ( !poll(owner, abc::__fib_inbox_size + 8, 4) ) return 4;
}
