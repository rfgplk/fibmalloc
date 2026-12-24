// Distributed under the MIT License.
// See LICENSE for details.
#pragma once
#include "bench_common.hpp"
#include <micron/bits.hpp>

namespace abcmalloc_bench
{
using tick_count = unsigned long long;

struct histogram {
  unsigned counts[65536]{};
  unsigned high[48][256]{};
  tick_count maximum{}, count{};

  void
  add(tick_count v)
  {
    if ( v < 65536 )
      ++counts[v];
    else {
      unsigned exponent = micron::log2_floor(v);
      ++high[exponent - 16][(v >> (exponent - 8)) & 255];
    }
    if ( v > maximum ) maximum = v;
    ++count;
  }

  void
  merge(const histogram &other)
  {
    for ( unsigned i = 0; i < 65536; ++i ) counts[i] += other.counts[i];
    for ( unsigned i = 0; i < 48; ++i )
      for ( unsigned j = 0; j < 256; ++j ) high[i][j] += other.high[i][j];
    if ( other.maximum > maximum ) maximum = other.maximum;
    count += other.count;
  }

  tick_count
  percentile(unsigned permille) const
  {
    const auto target = (count * permille + 999) / 1000;
    tick_count sum = 0;
    for ( unsigned i = 0; i < 65536; ++i )
      if ( (sum += counts[i]) >= target ) return i;
    for ( unsigned e = 16; e < 64; ++e )
      for ( unsigned i = 0; i < 256; ++i ) {
        if ( (sum += high[e - 16][i]) >= target ) return ((tick_count(256 + i) << (e - 8)) | ((tick_count(1) << (e - 8)) - 1));
      }
    return maximum;
  }
};

#if __STDC_HOSTED__
inline unsigned
status_kib(const char *field)
{
  FILE *in = std::fopen("/proc/self/status", "r");
  if ( !in ) std::abort();
  char line[256];
  unsigned n = 0;
  while ( std::fgets(line, sizeof(line), in) )
    if ( std::strncmp(field, line, std::strlen(field)) == 0 ) {
      if ( std::sscanf(line + std::strlen(field), "%u", &n) != 1 ) std::abort();
      break;
    }
  std::fclose(in);
  return n;
}
#endif
}      // namespace abcmalloc_bench
