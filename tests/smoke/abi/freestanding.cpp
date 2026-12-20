// Distributed under the MIT License.
// See LICENSE for details.
#include "../../../src/cmalloc.hpp"

int
main(int, char **, char **)
{
  abc::__boot_abcmalloc();
  auto small = abc::balloc(97);
  auto pages = abc::balloc(8192);
  if ( !small.ptr || small.len < 97 || !pages.ptr || pages.len < 8192 ) return 1;
  small.ptr[96] = 21;
  auto moved = abc::resize_chunk(small, 16384, 97);
  if ( !moved.ptr || moved.ptr[96] != 21 ) return 2;
  abc::dealloc(pages.ptr);
  abc::dealloc(moved.ptr);
  return 0;
}
