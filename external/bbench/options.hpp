
//          Copyright David Lucius Severus 2024-.
// Distributed under the MIT License.
// See LICENSE for details.

#pragma once

#include <micron/types.hpp>

namespace bbench
{

struct benchmark_opts {
  u32 detail = 1;
  u32 delay_ms = 0;
  u32 timeout_ms = 0;
  bool inherit = true;
  bool scale = true;
  bool pinned = false;
  bool excl_kernel = true;
  bool excl_user = false;
  const char *event_csv = nullptr;
  const char *pre = nullptr;
  const char *post = nullptr;
};

};      // namespace bbench
