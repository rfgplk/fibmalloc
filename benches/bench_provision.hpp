// Distributed under the MIT License.
// See LICENSE for details.
#pragma once

#define FIBMALLOC_BYTES_PER_WORKER 16777216
// 32 slots per supported small class, indexed by size / 32
#define FIBMALLOC_CLASS_DEMAND                                                                                                             \
  { 0, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 0, 32, 0, 0, 0, 0, 0, 32, 0, 0, 0, 0, 0, 0,  0,  32,                \
    0, 0,  0,  0,  0,  0,  0,  32, 0,  0,  0,  0,  0,  0,  0,  32, 0,  0, 0,  0, 0, 0, 0, 0, 0,  0, 0, 0, 0, 0, 0,  32, 0,                 \
    0, 0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  32, 0,  0,  0, 0,  0, 0, 0, 0, 0, 0,  0, 0, 0, 0, 0, 32, 0,  0,                 \
    0, 0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0, 0,  0, 0, 0, 0, 0, 0,  0, 0, 0, 0, 32 }
