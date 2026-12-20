// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"
#include <cerrno>
#include <cstdlib>
#include <sys/resource.h>

int
main()
{
  abc::__boot_abcmalloc();
  byte *p = abc::alloc(543);
  if ( !p ) return 1;
  p[542] = 73;
  void *aligned = nullptr;
  if ( ::posix_memalign(&aligned, 256, 400) || !aligned ) return 12;
  static_cast<byte *>(aligned)[399] = 91;
  rlimit old{};
  if ( getrlimit(RLIMIT_AS, &old) ) return 2;
  rlimit low = old;
  low.rlim_cur = 128u << 20;
  if ( setrlimit(RLIMIT_AS, &low) ) return 3;
  if ( abc::realloc(p, 512u << 20) || !abc::is_present(p) || p[542] != 73 ) return 4;
  errno = 0;
  if ( ::realloc(p, 512u << 20) || errno != ENOMEM || !abc::is_present(p) || p[542] != 73 ) return 5;
  errno = 0;
  if ( ::malloc(512u << 20) || errno != ENOMEM ) return 8;
  errno = 0;
  if ( ::calloc(1, 512u << 20) || errno != ENOMEM ) return 9;
  errno = 0;
  if ( ::aligned_alloc(4096, 512u << 20) || errno != ENOMEM ) return 10;
  void *out = p;
  errno = EDOM;
  if ( ::posix_memalign(&out, 4096, 512u << 20) != ENOMEM || out != p || errno != EDOM ) return 11;
  errno = 0;
  if ( ::realloc(aligned, 512u << 20) || errno != ENOMEM || static_cast<byte *>(aligned)[399] != 91 ) return 13;
  ::free(aligned);
  if ( setrlimit(RLIMIT_AS, &old) ) return 6;
  auto *again = abc::alloc(4u << 20);
  if ( !again ) return 7;
  abc::dealloc(again);
  abc::dealloc(p);
}
