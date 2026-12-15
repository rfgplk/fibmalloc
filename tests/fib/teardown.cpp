// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"

namespace
{
struct record {
  byte *p;
  usize id;
};

constexpr usize count = 4096, sizes[] = { 64, 384, 1500, 8192 };
record live[count];

byte
pattern(usize id, usize offset) noexcept
{
  u64 x = u64(id) * 0x9e3779b97f4a7c15ull ^ u64(offset) * 0x94d049bb133111ebull;
  x = (x ^ (x >> 33)) * 0xff51afd7ed558ccdull;
  return byte(x ^ (x >> 33));
}
}      // namespace

int
main()
{
  for ( usize i = 0; i < count; ++i ) {
    auto *p = abc::alloc(sizes[i % 4]);
    if ( !p ) return 1;
    for ( usize j = 0; j < sizes[i % 4]; ++j ) p[j] = pattern(i, j);
    live[i] = { p, i };
  }
  u32 random = 0x12345678;
  for ( usize n = count; n; --n ) {
    random ^= random << 13;
    random ^= random >> 17;
    random ^= random << 5;
    const auto at = random % n;
    const auto block = live[at];
    for ( usize j = 0; j < sizes[block.id % 4]; ++j )
      if ( block.p[j] != pattern(block.id, j) ) return 2;
    abc::dealloc(block.p);
    live[at] = live[n - 1];
  }
}
