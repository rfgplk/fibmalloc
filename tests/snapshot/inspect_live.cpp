// Distributed under the MIT License.
// See LICENSE for details.
#include <barrier>
#include <cstdio>
#include <micron/cmalloc.hpp>
#include <thread>

int
main()
{
  auto *slot = abc::alloc(45), *dead = abc::alloc(45);
  auto *page = abc::alloc(4096), *large = abc::alloc(1 << 20);
  if ( !slot || !dead || !page || !large ) return 1;
  abc::dealloc(dead);
  abc::freeze_sheet(slot);
  byte *pending[4]{};
  for ( auto &p : pending )
    if ( !(p = abc::alloc(70)) ) return 2;
  byte external[123]{};
  if ( !abc::mark_at(external, sizeof(external)) ) return 5;
  byte *peer{};
  std::barrier ready(2);
  std::thread worker([&] {
    peer = abc::alloc(33);
    for ( unsigned i = 0; i < 3; ++i ) abc::dealloc(pending[i]);
    abc::retire(pending[3]);
    ready.arrive_and_wait();
    ready.arrive_and_wait();
    abc::dealloc(peer);
  });
  ready.arrive_and_wait();
  // WARNING: both workers must stay out of the allocator until the reader finishes
  for ( auto *p : { slot, dead, page, large, peer, pending[0], pending[1], pending[2], pending[3] } )
    std::printf("%p ", static_cast<void *>(p));
  std::printf("%p\n", static_cast<void *>(external));
  std::fflush(stdout);
  const int ack = std::getchar();
  ready.arrive_and_wait();
  worker.join();
  while ( abc::__tls_arena->__remote_drain() ) {
  }
  for ( auto *p : pending )
    if ( abc::is_present(p) ) return 3;
  abc::dealloc(slot);
  abc::dealloc(page);
  abc::dealloc(large);
  if ( !abc::unmark_at(external, sizeof(external)) ) return 6;
  return ack == 'y' ? 0 : 4;
}
