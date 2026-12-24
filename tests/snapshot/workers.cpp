// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"
#include <atomic>
#include <barrier>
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

void
whole_grants(abc::__arena &owner)
{
  constexpr usize size = 65536;
  byte *items[16]{};
  for ( unsigned round = 0; round < 2; ++round ) {
    for ( unsigned i = 0; i < 16; ++i ) {
      auto *p = items[i] = abc::alloc(size);
      require(p && abc::query_size(p) >= size);
      for ( usize j = 0; j < size; ++j ) p[j] = byte(i + j + round);
    }
    std::thread consumer([&] {
      for ( unsigned i = 0; i < 16; ++i ) {
        for ( usize j = 0; j < size; ++j ) require(items[i][j] == byte(i + j + round));
        abc::dealloc(items[i], size);
      }
    });
    consumer.join();
    unsigned drained = 0;
    while ( unsigned n = owner.__remote_drain() ) drained += n;
    require(drained == 16);
    for ( auto *p : items ) require(!abc::is_present(p));
  }
}

void
large_grant(abc::__arena &owner, usize size)
{
  auto *p = abc::alloc(size);
  require(p && abc::query_size(p) >= size);
  for ( usize i = 0; i < size; ++i ) p[i] = byte(i ^ (i >> 12));
  std::thread consumer([&] {
    for ( usize i = 0; i < size; ++i ) require(p[i] == byte(i ^ (i >> 12)));
    abc::dealloc(p);
  });
  consumer.join();
  require(owner.__remote_drain() == 1 && !abc::is_present(p));
  auto *next = abc::alloc(size);
  require(next && abc::query_size(next) >= size);
  next[size - 1] = 42;
  abc::dealloc(next);
}

void
concurrent_releases(abc::__arena &owner)
{
  constexpr unsigned producers = 4, count = 2048;
  byte *items[producers * count];
  for ( unsigned i = 0; i < producers * count; ++i ) {
    items[i] = abc::alloc(i % 17 ? 96 : 4096);
    require(items[i]);
    items[i][0] = byte(i);
  }
  std::barrier start(producers + 1);
  std::atomic<unsigned> done{};
  std::thread workers[producers];
  for ( unsigned id = 0; id < producers; ++id ) {
    workers[id] = std::thread([&, id] {
      require(!abc::__tls_arena);
      start.arrive_and_wait();
      for ( unsigned i = id; i < producers * count; i += producers ) {
        require(items[i][0] == byte(i));
        if ( i % 127 == 0 )
          abc::retire(items[i]);
        else if ( i % 5 == 0 )
          abc::free(items[i]);
        else if ( i % 3 )
          abc::dealloc(items[i]);
        else
          abc::dealloc(items[i], i % 17 ? 96 : 4096);
      }
      require(!abc::__tls_arena);
      done.fetch_add(1, std::memory_order_release);
    });
  }
  start.arrive_and_wait();
  unsigned drained = 0;
  while ( done.load(std::memory_order_acquire) != producers ) {
    if ( unsigned n = owner.__remote_drain() )
      drained += n;
    else
      std::this_thread::yield();
  }
  for ( auto &worker : workers ) worker.join();
  while ( unsigned n = owner.__remote_drain() ) drained += n;
  require(drained == producers * count);
  for ( auto *p : items ) require(!abc::is_present(p));
}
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
  concurrent_releases(*owner);
  whole_grants(*owner);
  large_grant(*owner, 65'000'000);
  large_grant(*owner, 128'000'000);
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
