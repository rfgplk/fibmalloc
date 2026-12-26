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
  unsigned char bits{};
  if ( !::mincore(page, abc::__fib_unit, &bits) ) return bits & 1;
  if ( errno != ENOMEM ) std::abort();
  return false;
}
}      // namespace

int
main()
{
  constexpr auto full = abc::__fib_units * abc::__fib_unit;
  constexpr auto allowed = FIBMALLOC_RETAIN_BYTES_PER_WORKER / full;
  static_assert(allowed == 0 || allowed == 3);
  byte *backing[3]{}, *survivor{};
  abc::__arena *owner{};
  int result = 0;
  std::thread first([&] {
    auto *arena = abc::__current_arena();
    owner = arena;
    byte *held[2048]{};
    unsigned n = 0, found = 0;
    for ( ; n < 2048; ) {
      auto *p = arena->push(32768).ptr;
      if ( !p ) {
        result = 1;
        return;
      }
      held[n++] = p;
      auto *region = abc::__fib_lookup(p);
      if ( !region || region->direct ) {
        result = 2;
        return;
      }
      auto *w = static_cast<abc::__fib_window *>(region);
      if ( n == 1 && w->layout != 0 ) {
        result = 2;
        return;
      }
      if ( w->trim ) break;
      if ( !w->retained ) continue;
      bool known = false;
      for ( unsigned i = 0; i < found; ++i ) known |= backing[i] == w->base;
      if ( known ) continue;
      if ( found == allowed || w->bytes != full || !resident(w->base + full - abc::__fib_unit) ) {
        result = 3;
        return;
      }
      backing[found++] = w->base;
      if ( found == 1 ) survivor = p;
    }
    if ( n == 2048 || found != allowed ) {
      result = 4;
      return;
    }
    if ( survivor ) survivor[0] = 79;
    for ( unsigned i = 0; i < n; ++i )
      if ( held[i] != survivor ) arena->pop(held[i]);
    if constexpr ( allowed ) {
      if ( !abc::__fib_lookup(backing[1]) || !resident(backing[1]) ) {
        result = 5;
        return;
      }
      arena->reset_page(backing[2]);
      if ( abc::__fib_lookup(backing[2]) || resident(backing[2]) ) result = 6;
    }
  });
  first.join();
  if ( result || !allowed ) return result;
  if ( !abc::__fib_lookup(survivor) || survivor[0] != 79 || abc::__fib_lookup(backing[1]) || resident(backing[1]) ) return 7;
  std::thread reused([&] {
    // A free alone posts to the idle owner's inbox. Claim the shard to exercise worker-exit cleanup.
    if ( abc::__current_arena() != owner ) {
      result = 10;
      return;
    }
    if ( !abc::is_present(survivor) || survivor[0] != 79 ) result = 8;
    abc::dealloc(survivor);
  });
  reused.join();
  return result ? result : (abc::__fib_lookup(backing[0]) || resident(backing[0])) ? 9 : 0;
}
