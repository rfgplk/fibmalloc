// Distributed under the MIT License.
// See LICENSE for details.
#pragma once

#include <cstddef>
#include <cstdlib>

#if defined(FIBMALLOC_BENCH_EXTERNAL_C)
#include <malloc.h>
#else
#define FIBMALLOC_PROFILE_MICRON
#include <cmalloc.hpp>
#endif

namespace allocation_profile
{

using usize = std::size_t;
using byte = unsigned char;

struct chunk {
  byte *ptr;
  usize returned_size;      // balloc returns the usable capacity with the pointer
};

template<bool Aligned>
inline chunk
allocate(usize size, usize align)
{
#if defined(FIBMALLOC_BENCH_EXTERNAL_C)
  void *p = nullptr;
  if constexpr ( Aligned ) {
    if ( posix_memalign(&p, align, size) != 0 ) p = nullptr;
  } else
    p = std::malloc(size);
  return { static_cast<byte *>(p), 0 };
#else
  const auto block = Aligned ? abc::aligned_balloc(align, size) : abc::balloc(size);
  return { block.ptr, block.len };
#endif
}

template<bool Aligned>
inline void
release(chunk memory, [[maybe_unused]] usize align)
{
#if defined(FIBMALLOC_BENCH_EXTERNAL_C)
  std::free(memory.ptr);
#else
  if constexpr ( Aligned )
    abc::aligned_dealloc(memory.ptr, align);
  else
    abc::dealloc(memory.ptr);
#endif
}

inline usize
usable_size(chunk memory)
{
#if defined(FIBMALLOC_BENCH_EXTERNAL_C)
  return malloc_usable_size(memory.ptr);
#else
  return memory.returned_size;
#endif
}

}      // namespace allocation_profile
