// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"
#include <cstdio>
#include <cstdlib>
#include <sys/resource.h>
#include <thread>

namespace
{
void
require(bool v)
{
  if ( !v ) std::abort();
}

long
faults()
{
  rusage r{};
  getrusage(RUSAGE_SELF, &r);
  return r.ru_minflt;
}

byte *small[1536];
}      // namespace

int
main()
{
  abc::__boot_abcmalloc();
  // touch the test buffers before counting allocator faults
  for ( auto &p : small ) p = reinterpret_cast<byte *>(1);
  faults();
  const long before = faults();
  for ( auto &p : small ) {
    p = abc::alloc(32);
    require(p);
    p[31] = 17;
  }
  const long after = faults();
  require(after == before);
  auto *owner = abc::__current_arena();
  std::thread consumer([&] {
    for ( unsigned i = 0; i < 1536; ++i ) {
      require(abc::query_size(small[i]) >= 32);
      if ( i % 2 )
        abc::dealloc(small[i], 32);
      else
        abc::dealloc(small[i]);
    }
  });
  consumer.join();
  unsigned drained = 0;
  for ( unsigned i = 0; i < 1536 && drained < 1536; ++i ) {
    const unsigned n = owner->__remote_drain();
    require(n <= 64);
    drained += n;
  }
  require(drained == 1536);
  for ( auto p : small ) require(!abc::is_present(p));
  auto *p = abc::alloc(97);
  p[96] = 91;
  const auto failed = abc::resize_chunk({ p, 97 }, ~usize{}, 97);
  require(!failed.ptr && p[96] == 91 && abc::is_present(p));
  abc::dealloc(p);
  // one reserved granule forces both kinds of mapping into the outside index
  byte *span[6]{};
  for ( auto &s : span ) {
    s = abc::alloc(5u << 20);
    require(s && abc::within(s + (4u << 20)));
    s[0] = 4;
  }
  for ( auto s : span ) abc::dealloc(s);
  // borrow the shard while the owner allocates from unrelated runs
  // use a dedicated mapping so freezing it cannot catch those runs
  auto *sealed = abc::alloc(5u << 20);
  auto *discarded = abc::alloc(6u << 20);
  require(sealed && discarded);
  std::thread admin([&] {
    abc::freeze_sheet(sealed);
    abc::relinquish(discarded);
  });
  for ( unsigned i = 0; i < 20000; ++i ) {
    auto *q = abc::alloc(48 + i % 127);
    require(q);
    q[0] = 42;
    abc::dealloc(q);
  }
  admin.join();
  require(!abc::is_present(discarded) && abc::is_present(sealed));
  abc::dealloc(sealed);
  std::printf("prefaulted run allocation faults %ld, remote frees %u\n", after - before, drained);
}
