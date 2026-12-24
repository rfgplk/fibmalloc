// Distributed under the MIT License.
// See LICENSE for details.
#include <micron/errno.hpp>

#include <micron/cmalloc.hpp>

#ifdef MICRON_ABC_SINGLE_THREADED
static_assert(!abc::__default_multithread_safe);
#endif

namespace
{
// use only micron headers here so errno expands to micron's own TLS slot
bool
explicit_errors(usize huge)
{
  micron::set_errno<micron::error::interrupted>();
  if ( &errno != __micron_errno_location() || abc::alloc(0) || abc::calloc(0, 7) ) return false;
  if ( abc::calloc(huge, 2) || abc::aligned_balloc(24, 64).ptr ) return false;
  return errno == micron::error::interrupted;
}

bool
c_errors(usize huge)
{
  micron::set_errno(micron::error::no_entry);
#if !defined(__micron_freestanding)
  auto *host = __errno_location();
  if ( host == &errno ) return false;
  *host = 0;
#endif
  if ( ::calloc(huge, 2) || errno != micron::error::no_entry ) return false;
#if !defined(__micron_freestanding)
  if ( *host != micron::error::out_of_memory ) return false;
#endif
  auto *p = static_cast<byte *>(::malloc(64));
  if ( !p ) return false;
  p[63] = 91;
  if ( ::realloc(p, huge) || p[63] != 91 || errno != micron::error::no_entry ) return false;
  ::free(p);
  return errno == micron::error::no_entry;
}

bool
aligned_errors(usize huge)
{
  micron::set_errno(micron::error::try_again);
  byte marker{};
  void *p = &marker;
  if ( ::posix_memalign(&p, 24, 64) != micron::error::invalid_arg || p != &marker ) return false;
  if ( ::aligned_alloc(24, 64) ) return false;
#if !defined(__micron_freestanding)
  if ( *__errno_location() != micron::error::invalid_arg ) return false;
#endif
  if ( ::pvalloc(huge) ) return false;
  return errno == micron::error::try_again;
}
}      // namespace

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
  volatile usize huge = ~usize{};
  if ( !explicit_errors(huge) ) return 3;
  if ( !c_errors(huge) ) return 4;
  if ( !aligned_errors(huge) ) return 5;
  return 0;
}
