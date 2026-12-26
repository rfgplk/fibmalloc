// Distributed under the MIT License.
// See LICENSE for details.
#include <micron/cmalloc.hpp>
#include <thread>

namespace
{
using namespace abc;
constexpr bool repairs = __default_doctor_rescue && !__default_doctor_rescue_conservative;

int
audit()
{
  byte *p = alloc(41), *q = alloc(41), *page = alloc(8192), *large = alloc(1 << 20);
  if ( !p || !q || !page || !large || doctor::fsck() ) return 1;
  auto *region = __fib_lookup(p);
  if ( !region || region->direct ) return 1;
  auto &w = *static_cast<__fib_window *>(region);
  const usize index = (p - w.base) / __fib_unit;
  if ( !w.start[index] ) return 1;
  auto &r = w.runs[w.start[index] - 1];
  auto &tree = w.tree;
  if ( !tree.mask || !r.node || r.used != 2 ) return 2;
  const auto rank = micron::countr_zero(tree.mask);
  const u16 id = tree.heads[rank], mask = tree.mask;
  const auto saved = tree.links[id];
  tree.links[id].next = id;
  tree.mask = 0;
  ++r.used;
  // a foreign sweep cannot repair an idle arena
  std::thread observer([] { static_cast<void>(doctor::fsck()); });
  observer.join();
  if ( tree.mask || r.used != 3 || tree.links[id].next != id ) return 3;
  // an ambiguous slot partition must block every structural write
  r.dead[0] |= 1;
  if ( !doctor::audit() || tree.mask || r.used != 3 || tree.links[id].next != id ) return 4;
  r.dead[0] = 0;
  if ( !doctor::fsck() || (tree.mask == mask) != repairs || (r.used == 2) != repairs ) return 5;
  if ( !repairs ) {
    tree.mask = mask;
    tree.links[id] = saved;
    --r.used;
  }
  if ( doctor::fsck() ) return 6;
  for ( auto *grant : { p, page, large } ) {
    byte *h = grant == p ? grant - __hdr_offset : grant + query_size(grant);
    const auto value = doctor::__read_field<u32>(h);
    doctor::__write_field(h, ~value);
    if ( !doctor::fsck() || (doctor::__read_field<u32>(h) == value) != repairs ) return 7;
    doctor::__write_field(h, value);
  }
  dealloc(page);
  dealloc(large);
  if ( doctor::fsck() ) return 8;
  freeze_sheet(p);
  dealloc(q);
  if ( !is_present(p) || doctor::fsck() ) return 9;
  relinquish(p);
  if ( doctor::is_tracked(p) || is_present(p) || doctor::fsck() ) return 10;

  if constexpr ( __default_doctor_rescue ) {
    auto *bad = alloc(41);
    if ( !bad ) return 11;
    // damage one byte of the redzone or diagnostic slack
    auto *tail = reinterpret_cast<volatile byte *>(reinterpret_cast<uintptr_t>(bad) + 41);
    *tail = 0;
    if ( !doctor::fsck() ) return 12;
    dealloc(bad);
    if ( !doctor::quarantined(bad) || doctor::is_tracked(bad) ) return 13;
    dealloc(bad);
    auto *fresh = alloc(41);
    if ( !fresh || fresh == bad ) return 14;
    dealloc(fresh, 500);
    if ( is_present(fresh) ) return 15;
    dealloc(fresh);
    relinquish(bad);
  }
  auto *zeroed = salloc(33);
  auto *shorter = static_cast<byte *>(abc::realloc(zeroed, 25));
  if ( !shorter || *shorter != 0 || doctor::fsck() ) return 18;
  abc::free(shorter);
  auto expanded = resize_chunk(balloc(24), 73, 24);
  if ( !expanded.ptr || expanded.len < 73 ) return 19;
  expanded.ptr[expanded.len - 1] = 4;
  if ( doctor::fsck() ) return 20;
  dealloc(expanded.ptr);
  auto *again = alloc(128);
  if ( !again || !doctor::is_tracked(again) ) return 16;
  std::thread remote([&] {
    dealloc(again);
    if constexpr ( __default_doctor_rescue ) dealloc(again);
  });
  remote.join();
  if ( __tls_arena->__remote_drain() != 1 ) return 21;
  if ( is_present(again) || doctor::is_tracked(again) || doctor::fsck() ) return 17;
  return 0;
}
}      // namespace

int
main()
{
  return audit();
}
