from pathlib import Path
import subprocess
import time


def observe_leak(exe, stream, seconds=12):
    """check progress and resident memory after warmup since the producer never exits"""
    with subprocess.Popen([exe], stdout=stream, stderr=subprocess.STDOUT) as proc:
        try:
            samples = []
            for _ in range(seconds):
                time.sleep(1)
                if proc.poll() is not None:
                    return False
                fields = (
                    Path(f"/proc/{proc.pid}/stat").read_text().rsplit(")", 1)[1].split()
                )
                samples.append((int(fields[11]) + int(fields[12]), int(fields[21])))
            stream.write(f"\nobserved cpu ticks and RSS pages {samples}\n".encode())
            return (
                samples[-1][0] > samples[2][0]
                and max(r for _, r in samples[3:]) <= samples[2][1] + 256
            )
        finally:
            proc.terminate()
            proc.wait()
