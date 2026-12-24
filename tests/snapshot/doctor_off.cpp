// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"

static_assert(!abc::__fib_doctor);
static_assert(abc::__fib_diagnostic == 0 && abc::__fib_head == 0);
static_assert(!abc::__default_guard_arena_metadata);
static_assert(abc::__fib_pointer_inbox == (sizeof(usize) == sizeof(u64) && abc::__default_multithread_safe));

int
main()
{
  auto chunk = abc::balloc(32);
  if ( !chunk.ptr || chunk.len < 32 ) return 1;
  chunk.ptr[31] = 42;
  chunk = abc::resize_chunk(chunk, 4096, 32);
  if ( !chunk.ptr || chunk.len < 4096 || chunk.ptr[31] != 42 ) return 2;
  auto *p = static_cast<byte *>(abc::realloc(chunk.ptr, 8192));
  if ( !p || p[31] != 42 ) return 3;
  abc::dealloc(p);
  return 0;
}
