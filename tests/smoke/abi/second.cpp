// Distributed under the MIT License.
// See LICENSE for details.
#include <cmalloc.hpp>

extern "C" byte *
second_fib_alloc(usize n)
{
  return abc::alloc(n);
}
