// Distributed under the MIT License.
// See LICENSE for details.
#pragma once

#include <linux/perf_event.h>
#if __STDC_HOSTED__
#include <cerrno>
#include <sys/syscall.h>
#include <unistd.h>
#else
#include <micron/syscall.hpp>
#endif

namespace abcmalloc_bench
{
using counter = unsigned long long;

struct counters {
  counter cycles{}, enabled_ns{}, running_ns{}, instructions{};
};

class hardware_counters
{
  int fd = -1;
  int instructions = -1;

  template<class... Args>
  static long
  call(long nr, Args... args)
  {
#if __STDC_HOSTED__
    const auto rc = ::syscall(nr, args...);
    return rc < 0 ? -errno : rc;
#else
    return micron::syscall(nr, args...);
#endif
  }

public:
  int error{};

  hardware_counters()
  {
    perf_event_attr attr{};
    attr.type = PERF_TYPE_HARDWARE;
    attr.size = sizeof(attr);
    attr.config = PERF_COUNT_HW_CPU_CYCLES;
    attr.disabled = attr.exclude_kernel = attr.exclude_hv = 1;
    attr.read_format = PERF_FORMAT_TOTAL_TIME_ENABLED | PERF_FORMAT_TOTAL_TIME_RUNNING;
    fd = static_cast<int>(call(SYS_perf_event_open, &attr, 0, -1, -1, PERF_FLAG_FD_CLOEXEC));
    if ( fd < 0 ) {
      error = -fd;
      return;
    }

    // count both events over the same loop and keep cycles if instructions are unavailable
    attr.config = PERF_COUNT_HW_INSTRUCTIONS;
    attr.disabled = 0;
    attr.read_format = 0;
    instructions = static_cast<int>(call(SYS_perf_event_open, &attr, 0, -1, fd, PERF_FLAG_FD_CLOEXEC));
  }

  ~hardware_counters()
  {
    if ( instructions >= 0 ) call(SYS_close, instructions);
    if ( fd >= 0 ) call(SYS_close, fd);
  }

  void
  start()
  {
    if ( fd >= 0 ) error = -call(SYS_ioctl, fd, PERF_EVENT_IOC_ENABLE, PERF_IOC_FLAG_GROUP);
  }

  counters
  stop()
  {
    counters counts{};
    if ( fd >= 0 && !error ) {
      counter leader[3]{};
      const auto rc = call(SYS_ioctl, fd, PERF_EVENT_IOC_DISABLE, PERF_IOC_FLAG_GROUP);
      if ( rc || call(SYS_read, fd, leader, sizeof(leader)) != sizeof(leader) ) {
        error = rc ? -rc : 1;
        return {};
      }
      counts = { leader[0], leader[1], leader[2] };
      if ( instructions >= 0 && call(SYS_read, instructions, &counts.instructions, sizeof(counter)) != sizeof(counter) )
        counts.instructions = 0;
    }
    return counts;
  }
};

}      // namespace abcmalloc_bench
