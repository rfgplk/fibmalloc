// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"

namespace
{
bool
poll(abc::__arena &owner, unsigned count, unsigned expected)
{
  byte *items[65]{};
  for ( unsigned i = 0; i < count; ++i ) {
    items[i] = owner.push(96).ptr;
    if ( !items[i] ) return false;
  }
  for ( unsigned i = 0; i < count; ++i )
    if ( !owner.__remote_push(items[i], 0) ) return false;

  owner.__poll_remote();
  if ( owner.present(reinterpret_cast<addr_t *>(items[0])) ) return false;
  // post 65 spills into overflow
  // this poll must service it alongside the oldest ring entry
  if ( count == 65 && owner.present(reinterpret_cast<addr_t *>(items[64])) ) return false;
  return owner.__remote_drain() == count - expected;
}
}      // namespace

int
main()
{
  abc::__arena owner;
  if ( !poll(owner, 2, 1) ) return 1;
  if ( !poll(owner, 12, 2) ) return 2;
  if ( !poll(owner, 65, 2) ) return 3;
}
