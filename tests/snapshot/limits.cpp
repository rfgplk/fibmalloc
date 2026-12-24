// Distributed under the MIT License.
// See LICENSE for details.
#include <micron/cmalloc.hpp>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>

namespace
{
template<class Fn>
bool
faults(Fn fn, int expected)
{
  const auto pid = fork();
  if ( !pid ) {
    const rlimit limit{};
    if ( setrlimit(RLIMIT_CORE, &limit) ) _exit(1);
    fn();
    _exit(0);
  }
  int status{};
  if ( pid < 0 || waitpid(pid, &status, 0) != pid ) return false;
  return expected < 0 ? WIFSIGNALED(status) && WTERMSIG(status) == -expected : WIFEXITED(status) && WEXITSTATUS(status) == expected;
}
}      // namespace

int
main()
{
  using namespace abc;
  static_assert(__default_guard_arena_metadata);
  auto *p = alloc(32);
  if ( !p ) return 1;
  auto *w = static_cast<__fib_window *>(__fib_lookup(p));
  if ( !faults([&] { *reinterpret_cast<volatile byte *>(w + 1) = 1; }, -SIGSEGV) ) return 2;
  if constexpr ( __default_enforce_provenance ) {
    if ( !faults([&] { dealloc(p + 1); }, __MICRON_ABCMALLOC_CRITICAL_EXIT) ) return 3;
    if ( !is_present(p) ) return 4;
  }
  dealloc(p);
  if ( is_present(p) || w->runs[w->start[(p - w->base) / __fib_unit] - 1].used ) return 5;
  byte *pages[__fib_units + 1]{};
  usize count = 0;
  while ( count < __fib_units + 1 && (pages[count] = alloc(4096)) ) ++count;
  if ( !count || count > __fib_units ) return 6;
  auto *first = __fib_lookup(pages[0]);
  for ( usize i = 0; i < count; ++i ) {
    if ( __fib_lookup(pages[i]) != first ) return 7;
    dealloc(pages[i]);
  }
  auto *d = alloc(1 << 20);
  if ( !d || alloc(1 << 20) ) return 8;
  auto *region = static_cast<__fib_direct *>(__fib_lookup(d));
  if ( !faults([&] { *reinterpret_cast<volatile byte *>(region + 1) = 1; }, -SIGSEGV) ) return 9;
  dealloc(d);
  return 0;
}
