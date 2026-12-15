// Distributed under the MIT License.
// See LICENSE for details.
#pragma once

#include <cstddef>
#include <cstdlib>

#if defined(FIBMALLOC_PROFILE_GLIBC)
#include <malloc.h>
#elif defined(FIBMALLOC_PROFILE_MIMALLOC)
#include <mimalloc.h>
#elif defined(FIBMALLOC_PROFILE_JEMALLOC)
#include <jemalloc/jemalloc.h>
#elif defined(FIBMALLOC_PROFILE_TCMALLOC)
// the runtime exports the c entry points without the gperftools headers
extern "C" void *tc_malloc(std::size_t) noexcept;
extern "C" void *tc_memalign(std::size_t, std::size_t) noexcept;
extern "C" void tc_free(void *) noexcept;
extern "C" std::size_t tc_malloc_size(void *) noexcept;
#elif defined(FIBMALLOC_PROFILE_TBBMALLOC)
#include <oneapi/tbb/scalable_allocator.h>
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
#if defined(FIBMALLOC_PROFILE_GLIBC)
  void *p = nullptr;
  if constexpr ( Aligned ) {
    if ( posix_memalign(&p, align, size) != 0 ) p = nullptr;
  } else
    p = std::malloc(size);
#elif defined(FIBMALLOC_PROFILE_MIMALLOC)
  void *p = Aligned ? mi_malloc_aligned(size, align) : mi_malloc(size);
#elif defined(FIBMALLOC_PROFILE_JEMALLOC)
  void *p = mallocx(size, Aligned ? MALLOCX_ALIGN(align) : 0);
#elif defined(FIBMALLOC_PROFILE_TCMALLOC)
  void *p = Aligned ? tc_memalign(align, size) : tc_malloc(size);
#elif defined(FIBMALLOC_PROFILE_TBBMALLOC)
  void *p = Aligned ? scalable_aligned_malloc(size, align) : scalable_malloc(size);
#else
  const auto block = Aligned ? abc::aligned_balloc(align, size) : abc::balloc(size);
  return { block.ptr, block.len };
#endif
#ifndef FIBMALLOC_PROFILE_MICRON
  return { static_cast<byte *>(p), 0 };
#endif
}

template<bool Aligned>
inline void
release(chunk memory, [[maybe_unused]] usize align)
{
#if defined(FIBMALLOC_PROFILE_GLIBC)
  std::free(memory.ptr);
#elif defined(FIBMALLOC_PROFILE_MIMALLOC)
  mi_free(memory.ptr);
#elif defined(FIBMALLOC_PROFILE_JEMALLOC)
  dallocx(memory.ptr, 0);
#elif defined(FIBMALLOC_PROFILE_TCMALLOC)
  tc_free(memory.ptr);
#elif defined(FIBMALLOC_PROFILE_TBBMALLOC)
  if constexpr ( Aligned )
    scalable_aligned_free(memory.ptr);
  else
    scalable_free(memory.ptr);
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
#if defined(FIBMALLOC_PROFILE_GLIBC)
  return malloc_usable_size(memory.ptr);
#elif defined(FIBMALLOC_PROFILE_MIMALLOC)
  return mi_usable_size(memory.ptr);
#elif defined(FIBMALLOC_PROFILE_JEMALLOC)
  return sallocx(memory.ptr, 0);
#elif defined(FIBMALLOC_PROFILE_TCMALLOC)
  return tc_malloc_size(memory.ptr);
#elif defined(FIBMALLOC_PROFILE_TBBMALLOC)
  return scalable_msize(memory.ptr);
#else
  return memory.returned_size;
#endif
}

}      // namespace allocation_profile
