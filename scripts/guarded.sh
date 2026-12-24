#!/bin/sh
# limit the process group without restricting the virtual address reservation
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
mkdir -p "$root/.build"
exec 9>"$root/.build/verification.lock"
flock 9
available=$(awk '/^MemAvailable:/ {print int($2/1024)}' /proc/meminfo)
budget=$((available / 3))
[ "$budget" -le 6144 ] || budget=6144
if [ "${1:-}" = --small ]; then
  # The supervisor also needs --small to select the worker benchmark thresholds.
  budget=768
  [ "$available" -ge 2048 ] || { echo "Worker benchmarks need 2 GiB available ($available MiB available)" >&2; exit 75; }
elif [ "${1:-}" = --bulk ]; then
  shift
  budget=$((available - 9216))
  [ "$budget" -le 12288 ] || budget=12288
  [ "$budget" -ge 11264 ] || { echo "Insufficient headroom for the upstream 8 GiB workload ($available MiB available)" >&2; exit 75; }
elif [ "$budget" -lt 1024 ]; then
  echo "Insufficient available memory for validation" >&2
  exit 75
fi
exec systemd-run --user --scope --quiet -p "MemoryMax=$budget"M -p MemorySwapMax=0 -p CPUWeight=10 -p CPUQuota=200% nice -n 12 python3 "$root/scripts/supervise.py" "$budget" "$@"
