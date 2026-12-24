// Distributed under the MIT License.
// See LICENSE for details.
#pragma once

#include <cerrno>
#include <linux/perf_event.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <unistd.h>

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
    fd = static_cast<int>(syscall(SYS_perf_event_open, &attr, 0, -1, -1, PERF_FLAG_FD_CLOEXEC));
    if ( fd < 0 ) {
      error = errno;
      return;
    }

    // count both events over the same loop and keep cycles if instructions are unavailable
    attr.config = PERF_COUNT_HW_INSTRUCTIONS;
    attr.disabled = 0;
    attr.read_format = 0;
    instructions = static_cast<int>(syscall(SYS_perf_event_open, &attr, 0, -1, fd, PERF_FLAG_FD_CLOEXEC));
  }

  ~hardware_counters()
  {
    if ( instructions >= 0 ) close(instructions);
    if ( fd >= 0 ) close(fd);
  }

  void
  start()
  {
    if ( fd >= 0 && ioctl(fd, PERF_EVENT_IOC_ENABLE, PERF_IOC_FLAG_GROUP) ) error = errno;
  }

  counters
  stop()
  {
    counters counts{};
    if ( fd >= 0 && !error ) {
      counter leader[3]{};
      if ( ioctl(fd, PERF_EVENT_IOC_DISABLE, PERF_IOC_FLAG_GROUP) || read(fd, leader, sizeof(leader)) != sizeof(leader) ) {
        error = errno ? errno : EIO;
        return {};
      }
      counts = { leader[0], leader[1], leader[2] };
      if ( instructions >= 0 && read(instructions, &counts.instructions, sizeof(counter)) != sizeof(counter) ) counts.instructions = 0;
    }
    return counts;
  }
};

}      // namespace abcmalloc_bench
