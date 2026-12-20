// Distributed under the MIT License.
// See LICENSE for details.
#pragma once

#include "fib_region.hpp"
#include "metadata.hpp"
#include <micron/atomic/intrin.hpp>
#include <micron/bits.hpp>

namespace abc
{

inline constexpr usize __fib_max_run = usize(__fib_topology.sizes[__fib_topology.max_rank]) * __fib_unit;
inline constexpr usize __fib_direct_limit = micron::min(__fib_max_run, usize(__class_huge));
inline constexpr usize __fib_diagnostic = __fib_doctor ? __hdr_offset : 0;
inline constexpr usize __fib_rz = __default_redzone ? __default_redzone_size : 0;
inline constexpr usize __fib_head = __fib_diagnostic + __fib_rz;

inline constexpr auto __fib_classes_by_size = [] {
  struct table {
    struct entry {
      u8 cls, magazine;
    };
    entry entries[128]{};
    unsigned count{};
  } result;
  for ( usize i = 0; i < 128; ++i ) {
    const usize n = (i + 1) * 32;
    constexpr u16 medium[]{ 576, 768, 1024, 1280, 1536, 2048, 2560, 3072, 4096 };
    usize capacity = n;
    if ( n > 512 )
      for ( auto limit : medium )
        if ( limit >= n ) {
          capacity = limit;
          break;
        }
    const auto cls = u8(capacity / 32);
    if ( !i || result.entries[i - 1].cls != cls ) ++result.count;
    result.entries[i] = { cls, u8(result.count - 1) };
  }
  return result;
}();

static_assert(
    [] {
      for ( usize n = 1; n < __fib_unit; n += 32 )
        if ( usize(__fib_classes_by_size.entries[(n - 1) / 32].cls) * 32 - n > n / 2 + 31 ) return false;
      return true;
    }(),
    "the last-slot reuse interval must include the first request in each size class");

static_assert(
    [] {
      if ( __fib_class_demand[0] ) return false;
      for ( unsigned cls = 1; cls < __fib_classes; ++cls )
        if ( __fib_class_demand[cls] && __fib_classes_by_size.entries[cls - 1].cls != cls ) return false;
      return true;
    }(),
    "FIBMALLOC_CLASS_DEMAND must index supported slot sizes");

// NOTE: keep the spill bits with the run
// posting a remote free must still work with a full ring and no memory left
template<bool Scrub> struct __fib_claims {
  void
  put(unsigned, usize) noexcept
  {
  }

  usize
  get(unsigned) const noexcept
  {
    return 0;
  }
};

template<> struct __fib_claims<true> {
  usize sizes[128]{};

  void
  put(unsigned slot, usize size) noexcept
  {
    sizes[slot] = size;
  }

  usize
  get(unsigned slot) const noexcept
  {
    return sizes[slot];
  }
};

struct __fib_deferred {
  __fib_deferred *next{};
  byte *base{};
  u64 ready[2]{}, retire[2]{};
  u16 stride{};
  [[no_unique_address]] __fib_claims<__default_zero_on_free || __default_poison_on_free || __default_full_on_free> claimed;
};

struct __fib_window;

template<bool Enabled> struct __fib_lengths {
  void
  put(unsigned, usize) noexcept
  {
  }

  usize
  get(unsigned, usize capacity) const noexcept
  {
    return capacity;
  }
};

template<> struct __fib_lengths<true> {
  u16 requested[128]{};

  void
  put(unsigned slot, usize n) noexcept
  {
    micron::atom::store(&requested[slot], u16(n), micron::atomic_release);
  }

  usize
  get(unsigned slot, usize) const noexcept
  {
    return micron::atom::load(&requested[slot], micron::atomic_acquire);
  }
};

struct __fib_run {
  __fib_window *window{};
  __fib_run *next{}, *prev{};
  byte *address{};
  u32 capacity{}, reciprocal{};
  u16 node{}, stride{}, slots{}, used{}, retired{};
  u8 cls{}, tier{}, magazine{};
  bool listed{}, parked{}, temporal{}, trim{};
  u8 rank{};
  u8 live[128]{};
  u64 dead[2]{}, vacant_bits[2]{};
  __fib_deferred deferred{};
  [[no_unique_address]] __fib_lengths<__default_redzone> lengths{};

  u64
  allowed(unsigned word) const noexcept
  {
    const int n = int(slots) - int(word * 64);
    return n >= 64 ? ~u64{} : n > 0 ? (u64{ 1 } << n) - 1 : 0;
  }

  u64
  unused(unsigned word) const noexcept
  {
    return vacant_bits[word];
  }

  bool
  has(unsigned slot) const noexcept
  {
    return micron::atom::load(&live[slot], micron::atomic_acquire);
  }

  bool set(unsigned slot, bool on) noexcept;

  int
  index(const void *p) const noexcept
  {
    const usize d = reinterpret_cast<uintptr_t>(p) - reinterpret_cast<uintptr_t>(address);
    const u32 slot = (u32(d >> 5) * reciprocal) >> 16;
    // whole grants have a single slot with zero stride
    // check the exact offset since reciprocal multiplication rounds down
    return slot < slots && usize(slot) * stride == d ? int(slot) : -1;
  }
};

// only the owner can cache a slot and it stays charged to used until eviction
// the live byte stays clear until the next grant
struct __fib_cached_slot {
  byte *ptr;
  __fib_run *run;
  unsigned slot;
};

template<bool Batch> struct __fib_magazine;

template<> struct __fib_magazine<false> {
  static constexpr unsigned depth = 48;
  // keep the slot indices with the count to avoid padding each pair of pointers
  unsigned count{};
  u8 indices[depth]{};

  struct entry {
    byte *ptr;
    __fib_run *run;
  } slots[depth]{};

  [[gnu::always_inline]] bool
  put(byte *p, __fib_run &r, unsigned slot) noexcept
  {
    if ( count == depth ) return false;
    indices[count] = u8(slot);
    slots[count++] = { p, &r };
    return true;
  }

  [[gnu::always_inline]] bool
  empty() const noexcept
  {
    return !count;
  }

  [[gnu::always_inline]] __fib_cached_slot
  take() noexcept
  {
    const auto item = slots[--count];
    return { item.ptr, item.run, indices[count] };
  }

  [[gnu::always_inline]] void
  refill(__fib_run &r, unsigned word, u64 rest) noexcept
  {
    r.vacant_bits[word] = rest;
  }

  template<class Predicate>
  [[gnu::always_inline]] void
  evict(const Predicate &inside) noexcept
  {
    for ( unsigned i = count; i--; ) {
      const auto slot = slots[i];
      if ( !inside(slot.run) ) continue;
      --slot.run->used;
      const auto index = indices[i];
      slot.run->vacant_bits[index / 64] |= u64{ 1 } << (index % 64);
      slots[i] = slots[--count];
      indices[i] = indices[count];
    }
  }
};

template<> struct __fib_magazine<true> {
  __fib_run *run{};
  u64 bits{};
  unsigned word{};

  [[gnu::always_inline]] bool
  put(byte *, __fib_run &r, unsigned slot) noexcept
  {
    if ( bits && (run != &r || word != slot / 64) ) return false;
    run = &r;
    word = slot / 64;
    bits |= u64{ 1 } << (slot % 64);
    return true;
  }

  [[gnu::always_inline]] bool
  empty() const noexcept
  {
    return !bits;
  }

  [[gnu::always_inline]] __fib_cached_slot
  take() noexcept
  {
    const unsigned slot = unsigned(micron::countr_zero(bits)) + 64 * word;
    bits &= bits - 1;
    return { run->address + usize(slot) * run->stride, run, slot };
  }

  [[gnu::always_inline]] void
  refill(__fib_run &r, unsigned index, u64 rest) noexcept
  {
    if ( !bits ) {
      *this = { &r, rest, index };
      r.used += micron::popcount(rest);
      r.vacant_bits[index] = 0;
    } else
      r.vacant_bits[index] = rest;
  }

  template<class Predicate>
  [[gnu::always_inline]] void
  evict(const Predicate &inside) noexcept
  {
    if ( bits && inside(run) ) {
      run->vacant_bits[word] |= bits;
      run->used -= micron::popcount(bits);
      *this = {};
    }
  }
};

struct __fib_window: __fib_region {
  __fib_window *next{}, *prev{};
  __fib_window *next_rank[__fib_rank_count]{}, *prev_rank[__fib_rank_count]{};
  __fib_tree tree{};
  __fib_run runs[__fib_units]{};
  u16 start[__fib_units]{};
  u16 runs_in_use{}, pages_in_use{};
  usize touched{};
  unsigned layout{}, live_objects{};
  bool trim{}, retained{};      // retained windows count against the worker budget
};

inline bool
__fib_run::set(unsigned slot, bool on) noexcept
{
  micron::atom::store(&live[slot], u8(on), micron::atomic_release);
  if ( !trim ) return false;
  if ( on ) {
    ++window->live_objects;
    return false;
  }
  return --window->live_objects == 0;
}

struct __fib_direct: __fib_region {
  __fib_direct *next{}, *prev{};
  usize capacity{};
  unsigned cache_bin{};
  bool live{}, temporal{};
  __fib_deferred deferred{};
};

inline u8
__fib_tier(usize n) noexcept
{
  return n <= __class_small ? 0 : n < __class_medium ? 1 : n <= __class_large ? 2 : n <= __class_huge ? 3 : 4;
}

}      // namespace abc
