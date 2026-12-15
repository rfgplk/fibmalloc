#!/usr/bin/env python3
"""stop this run before it consumes the memory left on the host"""

import os
from pathlib import Path
import signal
import subprocess
import sys
import time

limit = int(sys.argv[1]) * 1024 * 1024
group = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().strip().split(
    "::"
)[-1].lstrip("/")
proc = subprocess.Popen(sys.argv[2:], start_new_session=True)
paused = False
try:
    while proc.poll() is None:
        usage = int((group / "memory.current").read_text())
        available = (
            int(
                next(
                    x.split()[1]
                    for x in Path("/proc/meminfo").read_text().splitlines()
                    if x.startswith("MemAvailable:")
                )
            )
            * 1024
        )
        if (
            usage > limit - (384 << 20)
            or available < (4 << 30)
            or (available < (6 << 30) and usage >= (256 << 20))
            or (available < (8 << 30) and usage >= (1 << 30))
        ):
            print(
                f"Stopped for shared-host headroom: scope {usage >> 20} MiB, host available {available >> 20} MiB",
                file=sys.stderr,
                flush=True,
            )
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
            sys.exit(75)
        if not paused and available < (8 << 30):
            os.killpg(proc.pid, signal.SIGSTOP)
            paused = True
            print(
                "Paused a small validation process while other jobs use memory",
                file=sys.stderr,
                flush=True,
            )
        elif paused and available >= (9 << 30):
            os.killpg(proc.pid, signal.SIGCONT)
            paused = False
            print(
                "Resumed validation after host memory recovered",
                file=sys.stderr,
                flush=True,
            )
        time.sleep(0.25)
    sys.exit(proc.returncode)
finally:
    if proc.poll() is None:
        if paused:
            os.killpg(proc.pid, signal.SIGCONT)
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait()
