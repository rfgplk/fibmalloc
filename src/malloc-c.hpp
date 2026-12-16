// Copyright (c) 2025 David Lucius Severus
//
// Permission is hereby granted, free of charge, to any person obtaining
// a copy of this software and associated documentation files (the
// "Software"), to deal in the Software without restriction, including
// without limitation the rights to use, copy, modify, merge, publish,
// distribute, sublicense, and/or sell copies of the Software, and to
// permit persons to whom the Software is furnished to do so, subject to
// the following conditions:
//
// The above copyright notice and this permission notice shall be
// included in all copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
// EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
// MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
// NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
// LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
// OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
// WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
#pragma once

#include "malloc.hpp"

#include "tapi.hpp"
#include <micron/type_traits.hpp>
#include <micron/types.hpp>
#include <errno.h>

#if !defined(ABCMALLOC_DISABLE) && !defined(__micron_sanitizer_owns_heap)

// keep noexcept in sync with the libc declarations
// weak definitions let all translation units share the same entry points
#define __MICRON_C_ALLOC_INTERPOSE __attribute__((weak, used, retain))

extern "C" __MICRON_C_ALLOC_INTERPOSE __attribute__((malloc, alloc_size(1))) void *
malloc(usize size) noexcept
{
  // glibc returns a unique pointer for a zero-size request
  void *ptr = reinterpret_cast<void *>(abc::alloc(size == 0 ? 1 : size));
  if ( ptr == nullptr ) [[unlikely]]
    errno = ENOMEM;
  return ptr;
}

extern "C" __MICRON_C_ALLOC_INTERPOSE void *
calloc(usize num, usize size) noexcept
{
  // glibc returns a unique pointer when either argument is zero
  void *ptr = (num == 0 || size == 0) ? abc::calloc(1, 1) : abc::calloc(num, size);
  if ( ptr == nullptr ) [[unlikely]]
    errno = ENOMEM;
  return ptr;
}

extern "C" __MICRON_C_ALLOC_INTERPOSE void *
realloc(void *ptr, usize size) noexcept
{
  if ( !ptr ) return malloc(size);
  if ( size == 0 ) {
    abc::free(ptr);
    return nullptr;
  }

  // query_size includes the padding before an aligned pointer
  // only the bytes starting at ptr can be copied
  byte *const old = reinterpret_cast<byte *>(ptr);
  byte *const base = abc::__aligned_base_of(old);
  const usize block = abc::query_size(base ? base : old);
  const usize displacement = base != nullptr ? static_cast<usize>(old - base) : 0u;
  const usize old_size = block > displacement ? block - displacement : 0u;

  byte *new_block = abc::alloc(size);
  if ( !new_block ) [[unlikely]]
  {
    errno = ENOMEM;
    return nullptr;      // the old grant is still live
  }

  const usize copy_size = old_size < size ? old_size : size;
  if ( copy_size != 0 ) micron::memcpy(new_block, old, copy_size);

  abc::dealloc(base ? base : old);

  return new_block;
}

extern "C" __MICRON_C_ALLOC_INTERPOSE void
free(void *ptr) noexcept
{
  abc::free(ptr);
}

// WARNING: interpose the aligned functions together with free
// libraries can pass any of these results straight to free
// aligned_balloc also handles sizes that are not multiples of the alignment

extern "C" __MICRON_C_ALLOC_INTERPOSE void *
aligned_alloc(usize alignment, usize size) noexcept
{
  void *ptr = reinterpret_cast<void *>(abc::aligned_balloc(alignment, size).ptr);
  if ( ptr == nullptr ) [[unlikely]]
    errno = ENOMEM;
  return ptr;
}

extern "C" __MICRON_C_ALLOC_INTERPOSE int
posix_memalign(void **out, usize alignment, usize size) noexcept
{
  if ( out == nullptr ) return 22;      // invalid argument
  // posix requires a power of two and a multiple of the pointer size
  if ( alignment < sizeof(void *) || (alignment & (alignment - 1)) != 0 ) return 22;
  if ( size == 0 ) {
    *out = nullptr;
    return 0;
  }
  void *mem = reinterpret_cast<void *>(abc::aligned_balloc(alignment, size).ptr);
  if ( mem == nullptr ) return 12;      // out of memory
  *out = mem;
  return 0;
}

extern "C" __MICRON_C_ALLOC_INTERPOSE void *
memalign(usize alignment, usize size) noexcept
{
  void *ptr = reinterpret_cast<void *>(abc::aligned_balloc(alignment, size).ptr);
  if ( ptr == nullptr ) [[unlikely]]
    errno = ENOMEM;
  return ptr;
}

extern "C" __MICRON_C_ALLOC_INTERPOSE void *
valloc(usize size) noexcept
{
  void *ptr = reinterpret_cast<void *>(abc::aligned_balloc(abc::__system_pagesize, size).ptr);
  if ( ptr == nullptr ) [[unlikely]]
    errno = ENOMEM;
  return ptr;
}

extern "C" __MICRON_C_ALLOC_INTERPOSE void *
pvalloc(usize size) noexcept
{
  const usize rounded = (size + abc::__system_pagesize - 1) & ~(abc::__system_pagesize - 1);
  void *ptr = reinterpret_cast<void *>(abc::aligned_balloc(abc::__system_pagesize, rounded).ptr);
  if ( ptr == nullptr ) [[unlikely]]
    errno = ENOMEM;
  return ptr;
}

#undef __MICRON_C_ALLOC_INTERPOSE
#endif
