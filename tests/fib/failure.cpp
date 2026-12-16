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
  // the C boundary matches glibc for zero-size requests
  void *zero = ::malloc(0);
  void *zero_calloc = ::calloc(0, 7);
  if ( !zero || !zero_calloc || zero == zero_calloc ) return 8;
  ::free(zero);
  ::free(zero_calloc);
  rlimit old{};
  if ( getrlimit(RLIMIT_AS, &old) ) return 2;
  rlimit low = old;
  low.rlim_cur = 128u << 20;
  if ( setrlimit(RLIMIT_AS, &low) ) return 3;
  if ( abc::realloc(p, 512u << 20) || !abc::is_present(p) || p[542] != 73 ) return 4;
  errno = 0;
  if ( ::realloc(p, 512u << 20) || errno != ENOMEM || !abc::is_present(p) || p[542] != 73 ) return 5;
  errno = 0;
  if ( ::malloc(512u << 20) || errno != ENOMEM ) return 9;
  errno = 0;
  if ( ::calloc(1, 512u << 20) || errno != ENOMEM ) return 10;
  if ( setrlimit(RLIMIT_AS, &old) ) return 6;
  auto *again = abc::alloc(4u << 20);
  if ( !again ) return 7;
  abc::dealloc(again);
  abc::dealloc(p);
}
