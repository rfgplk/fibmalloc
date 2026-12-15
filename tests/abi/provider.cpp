// Distributed under the MIT License.
// See LICENSE for details.
#include <cmalloc.hpp>

extern "C" byte *second_fib_alloc(usize);

extern "C" int
fib_client_owns(void *p)
{
  return abc::is_present(static_cast<byte *>(p));
}

extern "C" int
fib_client()
{
  auto p = abc::balloc(97);
  if ( !p.ptr || abc::query_size(p.ptr) != p.len ) return 0;
  abc::dealloc(p.ptr, p.len);
  auto *other = second_fib_alloc(97);
  if ( !other || abc::query_size(other) < 97 ) return 0;
  abc::dealloc(other);
  return 1;
}
