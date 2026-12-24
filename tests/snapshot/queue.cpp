// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/mpsc_free.hpp"
#include <thread>

namespace abc
{
struct __ins_probe {
  static int
  reserved_cell()
  {
    __mpsc_free_queue<4, true> queue;
    byte items[5]{};
    if ( queue.push(nullptr, 0) || queue.push(items, ~usize{}) ) return 8;
    // a producer stalled after reserving the first cell must block reuse on wrap
    queue.__tail.store(1);
    for ( unsigned i = 1; i < 4; ++i )
      if ( !queue.push(items + i, 0) ) return 9;
    __mpsc_free_payload out;
    if ( queue.pop(out) || queue.maybe_nonempty() || !queue.ready_at(3) || queue.push(items + 4, 0) ) return 10;
    std::thread producer([&] { queue.__cells[0].store(items, micron::memory_order_release); });
    bool ok = true;
    unsigned n = 0;
    queue.drain_snapshot([&](byte *ptr, usize size) {
      if ( ptr != items + n || size ) ok = false;
      if ( !n && !queue.push(items + 4, 0) ) ok = false;
      ++n;
    });
    producer.join();
    return ok && n == 4 && queue.pop(out) && out.ptr == items + 4 && !queue.pop(out) ? 0 : 11;
  }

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

  template<bool PointersOnly = false>
  static int
  wrap(usize start)
  {
    __mpsc_free_queue<4, PointersOnly> queue;
    queue.__head = start;
    queue.__tail.store(start);
    if constexpr ( !PointersOnly )
      for ( usize i = 0; i < 4; ++i ) queue.__cells[(start + i) & 3].seq.store(start + i);

    byte items[4]{};
    for ( usize round = 0; round < 3; ++round ) {
      for ( usize i = 0; i < 4; ++i )
        if ( !queue.push(items + i, round + i) ) return 1;
      if ( queue.push(items, 0) || queue.ready_at(4) ) return 2;
      __mpsc_free_payload out;
      for ( usize i = 0; i < 4; ++i )
        if ( !queue.pop(out) || out.ptr != items + i || out.size != (PointersOnly ? 0 : round + i) ) return 3;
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
  if constexpr ( sizeof(usize) == sizeof(u64) ) {
    static_assert(sizeof(abc::__mpsc_free_queue<512, true>) <= sizeof(abc::__mpsc_free_queue<64>));
    if ( int result = abc::__ins_probe::wrap<true>(~usize{} - 3) ) return result;
    if ( int result = abc::__ins_probe::reserved_cell() ) return result;
  }
  return abc::__ins_probe::delayed_producer();
}
