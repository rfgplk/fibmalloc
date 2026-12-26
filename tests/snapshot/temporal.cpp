// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"
#include <thread>

namespace
{
int
handoff()
{
  constexpr usize sizes[]{ 96, 8192, 512 * 1024 };
  byte *held[3]{};
  abc::__arena *owner{};
  int result = 0;
  std::thread first([&] {
    owner = abc::__current_arena();
    for ( unsigned i = 0; i < 3; ++i ) {
      auto *p = held[i] = abc::launder(sizes[i]);
      if ( !p || abc::launder(sizes[i]) != p ) {
        result = 1;
        return;
      }
      p[sizes[i] - 1] = 77;
    }
  });
  first.join();
  if ( result ) return result;

  std::thread successor([&] {
    if ( abc::__current_arena() != owner ) {
      result = 2;
      return;
    }
    for ( unsigned i = 0; i < 3; ++i ) {
      auto *p = abc::launder(sizes[i]);
      if ( !p || p == held[i] || !abc::is_present(held[i]) || held[i][sizes[i] - 1] != 77 ) {
        result = 3;
        return;
      }
      abc::dealloc(held[i]);
      abc::dealloc(p);
    }
  });
  successor.join();
  return result;
}

int
backlog(usize size, bool retire)
{
  auto *owner = abc::__current_arena();
  byte *others[192];
  for ( auto &p : others )
    if ( !(p = abc::alloc(32)) ) return 4;
  auto *old = abc::launder(size);
  if ( !old ) return 5;
  std::thread producer([&] {
    for ( auto p : others ) abc::dealloc(p);
    if ( retire )
      abc::retire(old);
    else
      abc::dealloc(old);
  });
  producer.join();
  auto *fresh = abc::launder(size);
  if ( !fresh || (retire && fresh == old) ) return 6;
  fresh[size - 1] = 19;
  while ( owner->__remote_drain() ) {
  }
  if ( !abc::is_present(fresh) || fresh[size - 1] != 19 ) return 7;
  for ( auto p : others )
    if ( abc::is_present(p) ) return 8;
  abc::dealloc(fresh);
  return 0;
}
}      // namespace

int
main()
{
  // hold the inline slot on the main thread to force the next worker into overflow
  if ( int result = handoff() ) return result;
  abc::__boot_abcmalloc();
  if ( int result = handoff() ) return result;
  if ( int result = backlog(128, false) ) return result;
  if ( int result = backlog(8192, true) ) return result;
  if ( int result = backlog(1u << 20, true) ) return result;

  byte *posted[256]{};
  std::thread exiting([&] {
    for ( auto &p : posted ) p = abc::alloc(32);
    std::thread producer([&] {
      for ( auto *p : posted ) abc::dealloc(p);
    });
    producer.join();
  });
  exiting.join();
  for ( auto *p : posted )
    if ( !p || abc::is_present(p) ) return 14;

  auto *frozen = abc::launder(1u << 20);
  if ( !frozen ) return 9;
  std::thread admin([&] { abc::freeze(frozen); });
  admin.join();
  auto *p = abc::launder(1u << 20);
  if ( !p || p == frozen || !abc::is_present(frozen) ) return 10;
  p[0] = 42;
  abc::dealloc(frozen);
  abc::dealloc(p);

  // A successful shrink must be writable, even when it would fit in a frozen grant.
  constexpr usize sizes[]{ 96, 8192, 1u << 20 };
  for ( auto size : sizes ) {
    auto *old = abc::alloc(size);
    if ( !old ) return 15;
    old[size - 2] = 77;
    abc::freeze(old);
    auto *copy = static_cast<byte *>(abc::realloc(old, size - 1));
    if ( !copy || copy == old || copy[size - 2] != 77 || abc::is_present(old) ) return 16;
    static_cast<volatile byte *>(copy)[size - 2] = 33;
    abc::dealloc(copy);
  }

  if constexpr ( abc::__default_redzone && abc::__default_collect_stats ) {
    const auto before = abc::stats();
    auto block = abc::balloc(125);
    if ( !block.ptr ) return 17;
    auto shrunk = abc::resize_chunk(block, 100, 100);
    if ( shrunk.ptr != block.ptr || shrunk.len != 100 || abc::stats().current_memory_usage != before.current_memory_usage + 100 ) return 18;
    abc::dealloc(shrunk.ptr);
    const auto after = abc::stats();
    if ( after.current_memory_usage != before.current_memory_usage || after.total_memory_freed != before.total_memory_freed + 125 )
      return 19;
  }

  if constexpr ( abc::__default_redzone ) {
    auto *small = abc::launder(125);
    if ( abc::realloc(small, 100) != small ) return 11;
    auto c = abc::launder_chunk(125);
    if ( !c.ptr || c.ptr == small || c.len < 125 || abc::query_size(c.ptr) != c.len ) return 12;
    abc::dealloc(c.ptr);
    small[63] = 29;
    abc::freeze(small);
    auto *copy = static_cast<byte *>(abc::realloc(small, 64));
    if ( !copy || copy[63] != 29 || abc::query_size(copy) != 64 ) return 13;
    abc::dealloc(copy);
  }
}
