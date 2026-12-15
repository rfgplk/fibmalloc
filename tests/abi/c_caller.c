// Distributed under the MIT License.
// See LICENSE for details.
#define _DEFAULT_SOURCE
#include <malloc.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
extern void __boot_abcmalloc(void);
extern int fib_client(void);
extern int fib_client_owns(void *);

int
main(void)
{
  __boot_abcmalloc();
  if ( !fib_client() ) return 1;
  unsigned char *p = calloc(8, 16);
  if ( !p || p[127] || !fib_client_owns(p) ) return 2;
  p[7] = 19;
  p = realloc(p, 8192);
  if ( !p || p[7] != 19 ) return 3;
  free(p);
  void *a = 0;
  if ( posix_memalign(&a, 4096, 513) || ((uintptr_t)a & 4095) ) return 4;
  free(a);
  void *blocks[] = { malloc(13), aligned_alloc(128, 256), memalign(256, 345), valloc(17), pvalloc(8193) };
  for ( unsigned i = 0; i < 5; ++i ) {
    if ( !blocks[i] ) return 5;
    memset(blocks[i], 7, 8);
    free(blocks[i]);
  }
  return 0;
}
