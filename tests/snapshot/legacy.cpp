// Distributed under the MIT License.
// See LICENSE for details.

#include "../../src/cmalloc.hpp"

int
main()
{
  // a low address still needs the outside index before the first reservation
  auto *low = reinterpret_cast<byte *>(abc::__sheet_align);
  abc::__fib_region region{ nullptr, low, 4096, abc::__sheet_align, true, false, true };
  if ( !abc::__fib_publish(region, true) || abc::__fib_lookup(low) != &region ) return 6;
  if ( !abc::__fib_publish(region, false) || abc::__fib_lookup(low) ) return 7;

  alignas(4096) static byte storage[65536];
  auto *owner = abc::__current_arena();
  abc::__oor_insert(owner, storage, sizeof(storage));
  abc::__oor_retire(storage, sizeof(storage));
  abc::__oor_insert(owner, storage, 4096);
  abc::__oor_retire(storage, 4096);
  abc::__oor_insert(owner, storage, sizeof(storage));
  if ( abc::__oor_owner_of(storage + 32) != owner ) return 4;
  abc::__oor_retire(storage, sizeof(storage));
  if ( abc::__oor_owner_of(storage + 32) ) return 5;
}
