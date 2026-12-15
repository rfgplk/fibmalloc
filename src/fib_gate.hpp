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
  static constexpr int private_expedited = 1 << 3, register_expedited = 1 << 4;
  micron::atomic_flag borrowers{};
  bool active{}, requested{};
  const bool expedited = __default_multithread_safe && micron::posix::membarrier(register_expedited, 0, 0) == 0;

public:
  class owner
  {
    __fib_gate &g;
    bool outer{};

  public:
    [[gnu::always_inline]] explicit owner(__fib_gate &gate) noexcept : g(gate)
    {
      if constexpr ( __default_multithread_safe ) {
        if ( micron::atom::load(&g.active, micron::atomic_relaxed) ) return;
        outer = true;
        for ( ;; ) {
          micron::atom::store(&g.active, true, micron::atomic_release);
          if ( !g.expedited )
            micron::atom::thread_fence(micron::atomic_seq_cst);
          else
            micron::atom::signal_fence(micron::atomic_seq_cst);
          if ( !micron::atom::load(&g.requested, micron::atomic_acquire) ) [[likely]]
            break;
          micron::atom::store(&g.active, false, micron::atomic_release);
          while ( micron::atom::load(&g.requested, micron::atomic_acquire) ) __cpu_pause();
        }
      }
    }

    [[gnu::always_inline]] ~owner()
    {
      if constexpr ( __default_multithread_safe )
        if ( outer ) micron::atom::store(&g.active, false, micron::atomic_release);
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
        micron::atom::store(&g.requested, true, micron::atomic_release);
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

    ~exclusive() { micron::atom::store(&g.requested, false, micron::atomic_release); }

    exclusive(const exclusive &) = delete;
    exclusive &operator=(const exclusive &) = delete;
    exclusive(exclusive &&) = delete;
    exclusive &operator=(exclusive &&) = delete;
  };
};
}      // namespace abc
