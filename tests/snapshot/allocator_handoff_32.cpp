// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"
#include <barrier>
#include <cstdlib>
#include <thread>

namespace
{
constexpr unsigned workers = 32, slots = 128;
std::barrier phase(workers);

void
require(bool ok)
{
  if ( !ok ) std::abort();
}

struct grant {
  byte *original;
  byte *resized;
};

grant blocks[workers][slots]{};

byte
pattern(unsigned key, usize i)
{
  return static_cast<byte>((key >> (8 * (i % 4))) ^ (i * 37u));
}

void
fill(byte *p, usize n, unsigned key)
{
  for ( usize i = 0; i < n; ++i ) p[i] = pattern(key, i);
}

bool
intact(const byte *p, usize n, unsigned key)
{
  for ( usize i = 0; i < n; ++i )
    if ( p[i] != pattern(key, i) ) return false;
  return true;
}

void
worker(unsigned id)
{
  auto *arena = abc::__current_arena();
  require(arena != nullptr);
  constexpr usize sizes[] = { 17, 96, 257, 511, 1025, 4096, 4097, 16384 };
  constexpr unsigned count = sizeof(sizes) / sizeof(sizes[0]);
  for ( unsigned round = 0; round < 8; ++round ) {
    for ( unsigned i = 0; i < slots; ++i ) {
      const usize n = sizes[(round + i) % count];
      auto *p = abc::alloc(n);
      require(p && abc::query_size(p) >= n && abc::__query_arena(p) == arena);
      fill(p, n, (round * workers + id) * slots + i);
      blocks[id][i].original = p;
    }
    phase.arrive_and_wait();

    // Each column is a permutation. Fifteen other workers resize grants from each owner.
    for ( unsigned i = 0; i < slots; ++i ) {
      const unsigned source = (id + 1 + i % 15) % workers;
      auto &b = blocks[source][i];
      const unsigned key = (round * workers + source) * slots + i;
      const usize n = sizes[(round + i) % count];
      const usize next = sizes[(round + i + count / 2) % count];
      require(intact(b.original, n, key));
      auto *p = static_cast<byte *>(abc::realloc(b.original, next));
      require(p && abc::query_size(p) >= next && abc::__query_arena(p) == arena);
      require(intact(p, n < next ? n : next, key));
      fill(p, next, ~key);
      b.resized = p;
    }
    phase.arrive_and_wait();

    // The opposite worker is neither the original owner nor any of its resizers.
    const unsigned source = (id + workers / 2) % workers;
    for ( unsigned i = 0; i < slots; ++i ) {
      const auto &b = blocks[source][i];
      const usize n = sizes[(round + i + count / 2) % count];
      require(intact(b.resized, n, ~((round * workers + source) * slots + i)));
      abc::dealloc(b.resized);
    }
    phase.arrive_and_wait();

    while ( arena->__remote_drain() ) {
    }
    phase.arrive_and_wait();
    for ( const auto &b : blocks[id] ) require(!abc::is_present(b.original) && !abc::is_present(b.resized));
    // No address may be recycled before every worker has checked the previous round.
    phase.arrive_and_wait();
  }
}
}      // namespace

int
main()
{
  std::thread threads[workers];
  for ( unsigned i = 0; i < workers; ++i ) threads[i] = std::thread(worker, i);
  for ( auto &thread : threads ) thread.join();
}
