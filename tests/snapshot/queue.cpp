// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/mpsc_free.hpp"
#include <thread>

namespace abc
{
struct __ins_probe {
  static int
  delayed_producer()
  {
    __mpsc_free_queue<4> queue;
    byte items[3]{};
    // producer one publishes while producer zero still holds the first cell
    queue.__tail.store(1);
    if ( !queue.push(items + 1, 1) ) return 5;
    __mpsc_free_payload out;
    if ( queue.pop(out) ) return 6;
    std::thread producer([&] {
      auto &cell = queue.__cells[0];
      cell.payload = { items, 0 };
      cell.seq.store(1, micron::memory_order_release);
    });
    unsigned n = 0;
    bool ok = true;
    queue.drain_snapshot([&](byte *ptr, usize size) {
      if ( ptr != items + n || size != n ) ok = false;
      if ( !n && !queue.push(items + 2, 2) ) ok = false;
      ++n;
    });
    producer.join();
    return ok && n == 2 && queue.pop(out) && out.ptr == items + 2 && out.size == 2 ? 0 : 7;
  }

  static int
  wrap(usize start)
  {
    __mpsc_free_queue<4> queue;
    queue.__head = start;
    queue.__tail.store(start);
    for ( usize i = 0; i < 4; ++i ) queue.__cells[(start + i) & 3].seq.store(start + i);

    byte items[4]{};
    for ( usize round = 0; round < 3; ++round ) {
      for ( usize i = 0; i < 4; ++i )
        if ( !queue.push(items + i, round + i) ) return 1;
      if ( queue.push(items, 0) ) return 2;
      __mpsc_free_payload out;
      for ( usize i = 0; i < 4; ++i )
        if ( !queue.pop(out) || out.ptr != items + i || out.size != round + i ) return 3;
      if ( queue.maybe_nonempty() || queue.pop(out) ) return 4;
    }
    return 0;
  }
};
}      // namespace abc

int
main()
{
  if ( int result = abc::__ins_probe::wrap((~usize{} >> 1) - 3) ) return result;
  if ( int result = abc::__ins_probe::wrap(~usize{} - 3) ) return result;
  return abc::__ins_probe::delayed_producer();
}
