// Distributed under the MIT License.
// See LICENSE for details.
#define _POSIX_C_SOURCE 200112L
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>

extern void __boot_abcmalloc(void);

static int
resize_in_place(unsigned char *p, size_t n)
{
  if ( !p ) return 0;
  const uintptr_t address = (uintptr_t)p;
  p[0] = 37;
  const size_t sizes[] = { n, n / 2, n + 1 };
  for ( unsigned i = 0; i < 3; ++i ) {
    p = realloc(p, sizes[i]);
    if ( !p || (uintptr_t)p != address || p[0] != 37 ) return 0;
  }
  p[n] = 81;
  p = realloc(p, 2u << 20);
  if ( !p || p[0] != 37 || p[n] != 81 ) return 0;
  free(p);
  return 1;
}

int
main(void)
{
  __boot_abcmalloc();
  unsigned char *p = calloc(32, 1);
  if ( !p || p[31] ) return 1;
  p[31] = 42;
  unsigned char *q = realloc(p, 8192);
  if ( !q ) {
    free(p);
    return 2;
  }
  if ( q[31] != 42 ) return 3;
  free(q);

  void *aligned = NULL;
  if ( posix_memalign(&aligned, 4096, 513) || !aligned || (uintptr_t)aligned % 4096 ) return 4;
  free(aligned);

  void *empty[] = { malloc(0), calloc(0, 7), calloc(7, 0), realloc(NULL, 0) };
  for ( unsigned i = 0; i < 4; ++i ) {
    if ( !empty[i] ) return 5;
    for ( unsigned j = 0; j < i; ++j )
      if ( empty[j] == empty[i] ) return 6;
  }
  errno = EDOM;
  for ( unsigned i = 0; i < 4; ++i ) free(empty[i]);
  if ( errno != EDOM ) return 7;
  volatile size_t count = SIZE_MAX;
  errno = 0;
  if ( calloc(count, 2) || errno != ENOMEM ) return 8;
  errno = 0;
  if ( aligned_alloc(24, 48) || errno != EINVAL ) return 9;
  const size_t sizes[] = { 100, 5000, 100000, 1000000 };
  for ( unsigned i = 0; i < 4; ++i )
    if ( !resize_in_place(malloc(sizes[i]), sizes[i]) ) return 10;
  if ( posix_memalign(&aligned, 256, 400) || !resize_in_place(aligned, 400) ) return 11;
  return 0;
}
