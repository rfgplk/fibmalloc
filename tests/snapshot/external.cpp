// Distributed under the MIT License.
// See LICENSE for details.
#include "../../src/cmalloc.hpp"
#include <thread>
#include <unistd.h>

namespace
{
bool
empty_lookup(byte *p)
{
  // a regression that waits on the registry lock must fail within a bounded time
  alarm(5);
  abc::__external_guard guard;
  bool ok = abc::query_size(p) >= 64 && abc::is_present(p) && abc::within(p + 1)
            && abc::external_query_provenance(p) == abc::external_provenance::none;
  alarm(0);
  return ok;
}
}      // namespace

int
main()
{
  auto *p = abc::alloc(64);
  if ( !p || !empty_lookup(p) ) return 1;
  byte a[16]{}, b[32]{};
  for ( unsigned round = 0; round < 2; ++round ) {
    if ( !abc::register_external(a, sizeof(a)) || !abc::register_external(b, sizeof(b)) ) return 2;
    if ( abc::register_external(b + 1, 4) || abc::unregister_external(a, 1) ) return 3;
    if ( !abc::unregister_external(a, sizeof(a)) ) return 4;
    bool visible = false;
    std::thread reader([&] {
      visible = abc::query_size(b) == sizeof(b) && abc::is_present(b) && abc::within(b + 1)
                && abc::external_query_provenance(b) == abc::external_provenance::caller;
    });
    reader.join();
    if ( !visible || !abc::unregister_external(b, sizeof(b)) || abc::query_size(b) || !empty_lookup(p) ) return 5;
  }
  abc::dealloc(p);
}
