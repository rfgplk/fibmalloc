// Distributed under the MIT License.
// See LICENSE for details.
#pragma once
#include "config.hpp"
#include <micron/atomic/flag.hpp>
#include <micron/atomic/intrin.hpp>
#include <micron/bits/__pause.hpp>
#include <micron/linux/sys/system.hpp>
#include <micron/mutex/locks/guard_lock.hpp>

namespace abc
{
// freeze_sheet and relinquish can borrow a shard while the owner sleeps
// membarrier lets the borrower pay for the hardware fence
// fall back to fencing on both sides if registration fails
class __fib_gate
{
  friend struct __fib_detail_builder;
  static constexpr int private_expedited = 1 << 3, register_expedited = 1 << 4;
  micron::atomic_flag borrowers{};
  u8 active{}, requested{};
  const bool expedited = __default_multithread_safe && micron::posix::membarrier(register_expedited, 0, 0) == 0;

  [[gnu::always_inline]] u8
  request_on_entry() noexcept
  {
    micron::atom::store(&active, u8{ 1 }, micron::atomic_release);
    if ( expedited ) [[likely]]
      micron::atom::signal_fence(micron::atomic_seq_cst);
    else
      micron::atom::thread_fence(micron::atomic_seq_cst);
    return micron::atom::load(&requested, micron::atomic_acquire);
  }

  [[gnu::cold, gnu::noinline]] void
  yield_to_borrower() noexcept
  {
    do {
      micron::atom::store(&active, u8{}, micron::atomic_release);
      while ( micron::atom::load(&requested, micron::atomic_acquire) ) __cpu_pause();
    } while ( request_on_entry() );
  }

public:
  class owner
  {
    __fib_gate &g;
    u8 nested{};

  public:
    [[gnu::always_inline]] explicit owner(__fib_gate &gate) noexcept : g(gate)
    {
      if constexpr ( __default_multithread_safe ) {
        // only the outer guard can hand the arena to a waiting borrower
        nested = micron::atom::load(&g.active, micron::atomic_relaxed);
        if ( g.request_on_entry() > nested ) [[unlikely]]
          g.yield_to_borrower();
      }
    }

    [[gnu::always_inline]] ~owner()
    {
      if constexpr ( __default_multithread_safe ) micron::atom::store(&g.active, nested, micron::atomic_release);
    }

    owner(const owner &) = delete;
    owner &operator=(const owner &) = delete;
    owner(owner &&) = delete;
    owner &operator=(owner &&) = delete;
  };

  class exclusive
  {
    __fib_gate &g;
    micron::free_guard<> lock;
    bool acquired{ true };

  public:
    explicit exclusive(__fib_gate &gate) noexcept : g(gate), lock(&g.borrowers)
    {
      if constexpr ( __default_multithread_safe ) {
        micron::atom::store(&g.requested, u8{ 1 }, micron::atomic_release);
        if ( !g.expedited )
          micron::atom::thread_fence(micron::atomic_seq_cst);
        else if ( micron::posix::membarrier(private_expedited, 0, 0) != 0 ) {
          acquired = false;
          return;
        }
        while ( micron::atom::load(&g.active, micron::atomic_acquire) ) __cpu_pause();
      }
    }

    explicit
    operator bool() const noexcept
    {
      return acquired;
    }

    ~exclusive() { micron::atom::store(&g.requested, u8{}, micron::atomic_release); }

    exclusive(const exclusive &) = delete;
    exclusive &operator=(const exclusive &) = delete;
    exclusive(exclusive &&) = delete;
    exclusive &operator=(exclusive &&) = delete;
  };
};
}      // namespace abc
