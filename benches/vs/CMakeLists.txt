# Build only Google's allocator and its Abseil dependency. The upstream
# top-level project also fetches the test, fuzzing and profiling toolchains.
cmake_minimum_required(VERSION 3.24)
project(tcmalloc C CXX ASM)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
add_compile_options(-fno-omit-frame-pointer)

include(FetchContent)
set(ABSL_ENABLE_INSTALL OFF)
FetchContent_Declare(abseil
  URL https://codeload.github.com/abseil/abseil-cpp/tar.gz/refs/tags/20260526.0
  URL_HASH SHA256=6e1aee535473414164bf83e4ebc40240dec71a4701f8a642d906e95bea1aea0c)
FetchContent_MakeAvailable(abseil)
include(tcmalloc/tcmalloc_helpers.cmake)
include(tcmalloc/tcmalloc_variants.cmake)
add_subdirectory(tcmalloc/internal EXCLUDE_FROM_ALL)
add_subdirectory(tcmalloc EXCLUDE_FROM_ALL)

# The upstream alias links all replacement symbols with WHOLE_ARCHIVE.
add_library(google_tcmalloc SHARED tcmalloc/tcmalloc.h)
set_target_properties(google_tcmalloc PROPERTIES LINKER_LANGUAGE CXX)
target_link_libraries(google_tcmalloc PRIVATE tcmalloc::tcmalloc)
target_link_options(google_tcmalloc PRIVATE -Wl,-z,defs)
