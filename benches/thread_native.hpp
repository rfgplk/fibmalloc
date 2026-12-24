// Distributed under the MIT License.
// See LICENSE for details.
#pragma once

#include <micron/thread/thread_types/auto_thread.hpp>

#include <micron/linux/sys/sched.hpp>
#include <micron/memory/cstring.hpp>
#include <micron/sync/latch.hpp>

static_assert(!__STDC_HOSTED__);

namespace abcmalloc_bench
{
using usage = micron::posix::rusage_t;

[[noreturn]] inline void
stop_worker()
{
  micron::sys_exit(6);
}

inline unsigned
number(const char *s)
{
  unsigned n = 0;
  while ( *s ) {
    const unsigned digit = *s++ - '0';
    if ( digit > 9 || n > (~0u - digit) / 10 ) stop_worker();
    n = 10 * n + digit;
  }
  return n;
}

inline bool
pin_cpu(int cpu)
{
  if ( cpu < 0 || cpu >= micron::posix::cpu_setsize ) return false;
  micron::posix::cpu_set_t set(cpu);
  return !micron::posix::sched_setaffinity(0, sizeof(set), set);
}

inline void
read_usage(usage &u)
{
  if ( micron::posix::getrusage(micron::posix::rusage_thread, u) ) stop_worker();
}

inline u64
stamp(i32 clock)
{
  micron::timespec_t ts{};
  if ( micron::clock_gettime(clock, ts) ) stop_worker();
  return ts.tv_sec * 1'000'000'000ULL + ts.tv_nsec;
}

inline u64
cpu_ns()
{
  return stamp(micron::clock_thread_cputime_id);
}

inline u64
monotonic_ns()
{
  return stamp(micron::clock_monotonic_raw);
}

struct resident_size {
  unsigned peak, retained;
};

inline resident_size
resident_kib()
{
  char data[4096];
  const long fd = micron::syscall(SYS_openat, -100, "/proc/self/status", 0, 0);
  if ( fd < 0 ) stop_worker();
  const long n = micron::syscall(SYS_read, fd, data, sizeof(data) - 1);
  micron::syscall(SYS_close, fd);
  if ( n <= 0 ) stop_worker();
  data[n] = '\0';
  // NOTE: a second read can count a page fault from the first one
  auto kib = [&](const char *field) {
    const usize length = micron::strlen(field);
    for ( auto *p = data; *p; ++p ) {
      if ( p != data && p[-1] != '\n' ) continue;
      if ( micron::strncmp(p, field, length) ) continue;
      p += length;
      while ( *p == ' ' || *p == '\t' ) ++p;
      unsigned value = 0;
      while ( *p >= '0' && *p <= '9' ) value = 10 * value + *p++ - '0';
      return value;
    }
    stop_worker();
  };
  return { kib("VmHWM:"), kib("VmRSS:") };
}
}      // namespace abcmalloc_bench
