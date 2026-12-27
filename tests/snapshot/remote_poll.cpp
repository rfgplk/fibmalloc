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
  // the embedded profile drains a full batch on each poll
  if constexpr ( !abc::__default_per_class_free_cache ) expected = micron::min(count, 64u);
  return drained == count - expected;
}

bool
idle()
{
  abc::__arena owner;
  auto *p = owner.push(32).ptr;
  if ( !p ) return false;
  owner.__poll_remote();
  if ( !owner.__remote_push(p, 0) ) return false;
  for ( unsigned i = 0; i < 16; ++i ) owner.__poll_remote();
  return !owner.present(reinterpret_cast<addr_t *>(p)) && !owner.__remote_drain();
}

bool
direct_reuse()
{
  abc::__arena owner;
  constexpr usize size = 1u << 20;
  auto *a = owner.push(size).ptr;
  auto *b = owner.push(size).ptr;
  if ( !a || !b || a == b ) return false;
  if ( !owner.__remote_push(a, 0) || !owner.__remote_push(b, 0) ) return false;
  if constexpr ( !abc::__default_per_class_free_cache ) {
    // both frees are consumed together and the last mapping stays in the bin
    owner.__poll_remote();
    if ( owner.__remote_drain() || owner.push(size).ptr != b ) return false;
    auto *next = owner.push(size).ptr;
    return next && next != b && owner.pop(next) && owner.pop(b);
  }
  if ( owner.push(size).ptr != a || owner.push(size).ptr != b || owner.__remote_drain() ) return false;
  return owner.pop(a) && owner.pop(b);
}

bool
backlog(unsigned posts)
{
  abc::__arena owner;
  byte *items[32];
  for ( auto &p : items ) {
    p = owner.push(4096).ptr;
    if ( !p || !owner.__remote_push(p, 0) ) return false;
  }
  owner.__poll_remote();
  for ( unsigned i = 0; i < posts; ++i ) owner.__posted_remote();
  for ( unsigned i = 1; i < 4 + micron::min(posts, 4u); ++i ) owner.__poll_remote();
  auto *next = reinterpret_cast<addr_t *>(items[4]);
  if ( !owner.present(next) ) return false;
  owner.__poll_remote();
  return !owner.present(next) && owner.__remote_drain() == 24;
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
  if constexpr ( abc::__fib_pointer_inbox && abc::__fib_inbox_size >= 32 )
    if ( !backlog(0) || !backlog(2) || !backlog(8) ) return 5;
  if ( !idle() ) return 6;
  if ( !direct_reuse() ) return 7;
  return 0;
}
