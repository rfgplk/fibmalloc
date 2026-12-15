// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"
#include <cerrno>
#include <cstdlib>
#include <sys/mman.h>
#include <thread>

namespace
{
bool
resident(byte *page)
{
  unsigned char state{};
  if ( ::mincore(page, abc::__fib_unit, &state) == 0 ) return state & 1;
  if ( errno != ENOMEM ) std::abort();
  return false;
}

int
exercise(abc::__arena &arena, bool reuse, byte *&backing)
{
  byte *held[2048]{};
  unsigned n = 0;
  while ( n < 2048 ) {
    auto c = arena.push(8 * abc::__fib_unit);
    if ( !c.ptr ) return 1;
    auto *w = static_cast<abc::__fib_window *>(abc::__fib_lookup(c.ptr));
    if ( !w || w->direct ) return 2;
    if ( !backing && w->trim ) {
      backing = w->base;
      arena.pop(c.ptr);
      if ( abc::__fib_lookup(backing) || !resident(backing) ) return 3;
      if ( !reuse ) break;
    } else if ( backing && w->base == backing ) {
      if ( !arena.present(reinterpret_cast<addr_t *>(c.ptr)) || !resident(backing + w->bytes - abc::__fib_unit) ) return 4;
      // relinquish must also release recycled mappings
      arena.reset_page(c.ptr);
      if ( abc::__fib_lookup(backing) || resident(backing) ) return 5;
      break;
    } else
      held[n++] = c.ptr;
  }
  if ( !backing || n == 2048 ) return 6;
  while ( n ) arena.pop(held[--n]);
  return 0;
}
}      // namespace

int
main()
{
  abc::__arena arena;
  byte *backing = nullptr;
  if ( int result = exercise(arena, true, backing) ) return result;

  backing = nullptr;
  int result = 0;
  std::thread worker([&] { result = exercise(*abc::__current_arena(), false, backing); });
  worker.join();
  if ( result ) return result;
  return abc::__fib_lookup(backing) || resident(backing) ? 7 : 0;
}
