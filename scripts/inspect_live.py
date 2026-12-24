#!/usr/bin/env python3
"""check the published fibi and fibd offsets on a stripped test executable"""

import os
import struct
import subprocess
from pathlib import Path
from types import SimpleNamespace

from prepare import BIN, ROOT, prepare

# NOTE: keep the wire order independent of the headers, including unused fields
BASE = """
size tiers unit window_bytes guard_bytes node_count pointer_bytes pool_slots region_size window_size direct_size run_size shape_node_size
windows large base bytes owner window_next layout tree first runs heads mask states direct_next direct_live direct_capacity
node cls used live capacity address stride slots overflow_next overflow_arena live_slot_bytes roots_size
"""
DETAIL = """
pointer_bytes roots_size arena_size arena_busy arena_requested overflow_owner
region_frozen region_outside window_prev window_live window_trim run_tier run_dead run_vacant run_parked
tree_links link_size link_next link_prev rank_count layout_size layout_pages
redzone_size redzone_byte run_requested
remote_cells remote_capacity remote_cell_size remote_seq remote_payload remote_payload_ptr remote_payload_size
remote_head remote_tail remote_tail_bytes remote_pending remote_busy remote_overflow
deferred_next deferred_base deferred_stride deferred_ready deferred_retire deferred_claimed claimed_bytes
external_next external_high_water external_ranges range_size range_base range_length range_provenance
doctor_busy doctor_slots doctor_cap doctor_mask doctor_occupied doctor_live doctor_freed doctor_events doctor_event_total
doctor_corruption doctor_remote doctor_record_losses doctor_event_losses doctor_canary doctor_canary_byte bt_depth event_capacity
record_size record_key record_requested record_granted record_owner record_state record_flags record_alloc_op record_free_op
record_alloc_tid record_free_tid record_alloc_bt record_free_bt record_shadow record_free_len
event_size event_op event_key event_length event_tid event_kind event_bt
"""


def fields(names, data, start):
    keys = names.split()
    values = struct.unpack_from(f"<{len(keys)}I", data, start)
    return SimpleNamespace(**dict(zip(keys, values, strict=True)))


def inspect(exe, pid, addresses, doctor):
    target = Path(f"/proc/{pid}")
    sections = {}
    for line in subprocess.check_output(
        ["readelf", "-SW", exe], text=True
    ).splitlines():
        if ".micron.fibmalloc" in line:
            name, _, addr, _, size, _, flags, *_ = line.split("]", 1)[1].split()
            sections[name.removeprefix(".micron.fibmalloc")] = (
                int(addr, 16),
                int(size, 16),
            )
            if not name.endswith(".roots"):
                assert "W" not in flags
    bias = next(
        int(line.split("-")[0], 16)
        for line in (target / "maps").read_text().splitlines()
        if line.endswith(str(exe)) and int(line.split()[2], 16) == 0
    )
    with (target / "mem").open("rb", buffering=0) as mem:

        def read(p, n):
            data = os.pread(mem.fileno(), n, p)
            assert len(data) == n
            return data

        def section(name):
            address, length = sections[name]
            return read(bias + address, length)

        base, detail = section(""), section(".details")
        assert struct.unpack_from("<4sHH", base) == (b"FIBI", 2, 9)
        assert struct.unpack_from("<4sHHQ", detail) == (
            b"FIBD",
            1,
            len(detail),
            127 if doctor else 113,
        )
        b, d = fields(BASE, base, 8), fields(DETAIL, detail, 16)
        assert b.size == len(base) and b.pointer_bytes == d.pointer_bytes == 8
        assert b.roots_size == len(section(".roots")) == 56
        assert d.roots_size == len(section(".details.roots")) == 40
        pool, count, overflow, *_ = struct.unpack("<7Q", section(".roots"))
        owners, registry, busy, _, ledger = struct.unpack(
            "<5Q", section(".details.roots")
        )

        def word(p, n=8):
            return int.from_bytes(read(p, n), "little")

        def chain(p, link):
            seen = set()
            while p:
                assert p not in seen and len(seen) < 64
                seen.add(p)
                yield p
                p = word(p + link)

        external = addresses.pop()
        block = word(registry)
        assert block and not word(busy, 1) and word(block + d.external_high_water) == 1
        entry = block + d.external_ranges
        assert word(entry + d.range_base) == external
        assert (
            word(entry + d.range_length) == 123
            and word(entry + d.range_provenance, 1) == 1
        )
        assert word(count, 4) == b.pool_slots == 1 and word(owners, 4) == pid
        arenas = [
            word(pool),
            *(p + b.overflow_arena for p in chain(word(overflow), b.overflow_next)),
        ]
        assert len(arenas) == 2
        live, frozen, direct = {}, set(), set()
        for a in arenas:
            assert word(a + d.arena_busy, 1) == word(a + d.arena_requested, 1) == 0
            for w in chain(word(a + b.windows), b.window_next):
                assert word(w + b.owner) == a
                tree = w + b.tree
                mask = word(tree + b.mask, 2)
                for rank in range(d.rank_count):
                    head = word(tree + b.heads + rank * 2, 2)
                    assert bool(head) == bool(mask & (1 << rank))
                    previous, seen = 0, set()
                    while head:
                        assert head not in seen and head <= b.node_count
                        seen.add(head)
                        link = tree + d.tree_links + head * d.link_size
                        assert word(tree + b.states + head, 1) == 1
                        assert word(link + d.link_prev, 2) == previous
                        previous, head = head, word(link + d.link_next, 2)
                units = word(w + b.bytes) // b.unit
                starts = struct.unpack(f"<{units}H", read(w + b.first, units * 2))
                for first in set(starts) - {0}:
                    assert 0 < first <= units
                    run = w + b.runs + (first - 1) * b.run_size
                    assert word(w + b.tree + b.states + word(run + b.node, 2), 1) == 3
                    for i in range(word(run + b.slots, 2)):
                        if not word(run + b.live + i * b.live_slot_bytes, 1):
                            continue
                        address = word(run + b.address) + i * word(run + b.stride, 2)
                        capacity = word(run + b.capacity, 4)
                        if d.redzone_size and word(run + b.cls, 1):
                            capacity = word(run + d.run_requested + 2 * i, 2)
                            assert word(address + capacity, 1) == d.redzone_byte
                        assert address not in live
                        live[address] = (a, capacity)
                        if word(w + d.region_frozen, 1):
                            frozen.add(address)
            for p in chain(word(a + b.large), b.direct_next):
                assert word(p + b.owner) == a and word(p + b.direct_live, 1)
                direct.add(word(p + b.base))
                live[word(p + b.base)] = (a, word(p + b.direct_capacity))

        slot, dead, page, large, peer, *queued = addresses
        assert set(live) == set(addresses) - {dead} and slot in frozen
        assert direct == {large} and page not in direct
        for address, size in zip(
            addresses, [45, 0, 4096, 1 << 20, 33, 70, 70, 70, 70], strict=True
        ):
            if size:
                owner, capacity = live[address]
                assert owner == arenas[int(address == peer)] and capacity >= size
        a = arenas[0]
        head, tail = (
            word(a + d.remote_head),
            word(a + d.remote_tail, d.remote_tail_bytes),
        )
        assert tail - head == d.remote_capacity == 2
        pending = set()
        for pos in range(head, tail):
            cell = a + d.remote_cells + pos % d.remote_capacity * d.remote_cell_size
            assert word(cell + d.remote_seq) == pos + 1
            pending.add(word(cell + d.remote_payload + d.remote_payload_ptr))
        assert word(a + d.remote_pending) == 2 and not word(a + d.remote_busy, 1)
        retired = set()
        for node in chain(word(a + d.remote_overflow), d.deferred_next):
            bits = word(node + d.deferred_ready, 16)
            for i in range(128):
                if bits & (1 << i):
                    address = word(node + d.deferred_base) + i * word(
                        node + d.deferred_stride, 2
                    )
                    pending.add(address)
                    if word(node + d.deferred_retire, 16) & (1 << i):
                        retired.add(address)
        assert retired == {queued[-1]}
        assert pending == set(queued)
        assert bool(ledger) == doctor
        if doctor:
            assert (
                not word(ledger + d.doctor_busy, 1)
                and word(ledger + d.doctor_live) == 4
                and word(ledger + d.doctor_remote) == 4
            )
            records = read(
                word(ledger + d.doctor_slots),
                word(ledger + d.doctor_cap) * d.record_size,
            )
            states = {
                struct.unpack_from("<Q", records, i + d.record_key)[0]: records[
                    i + d.record_state
                ]
                for i in range(0, len(records), d.record_size)
                if records[i + d.record_state]
            }
            assert {k for k, v in states.items() if v == 1} == set(live) - pending
            assert all(states[p] == (3 if p in retired else 2) for p in pending)
            events = word(ledger + d.doctor_events)
            last = (word(ledger + d.doctor_event_total) - 1) % d.event_capacity
            assert word(events + last * d.event_size + d.event_key) == queued[-1]
    print(
        f"PID {pid} read-only live walk through {target}/mem, {len(arenas)} arenas, {len(live)} live slots and mappings, {len(pending)} pending, Doctor {doctor}",
        flush=True,
    )


def main():
    directory = BIN / "compat"
    directory.mkdir(exist_ok=True, parents=True)
    for doctor in (False, True):
        exe = directory / ("live-doctor" if doctor else "live")
        flags = (
            [
                "-DABCMALLOC_DOCTOR_HELP",
                "-DMICRON_ABC_INSPECT_HISTORY",
                "-DMICRON_ABC_REDZONE=true",
            ]
            if doctor
            else []
        )
        subprocess.run(
            [
                os.environ.get("CXX", "g++"),
                "-std=c++23",
                "-O2",
                "-w",
                "-pthread",
                "-march=native",
                "-fPIE",
                "-pie",
                "-s",
                "-I" + str(prepare("fib")),
                "-DMICRON_ABCMALLOC_STD=1",
                "-DABCMALLOC_DISABLE",
                "-DMICRON_ABC_INSPECT_DETAILS",
                "-DFIBMALLOC_WORKERS=1",
                "-DFIBMALLOC_INBOX_SIZE=2",
                *flags,
                ROOT / "tests/snapshot/inspect_live.cpp",
                "-o",
                exe,
            ],
            check=True,
        )
        with subprocess.Popen(
            [exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE
        ) as child:
            try:
                addresses = [int(x, 16) for x in child.stdout.readline().split()]
                assert len(addresses) == 10
                inspect(exe, child.pid, addresses, doctor)
            finally:
                child.communicate(b"y", timeout=10)
            assert child.returncode == 0


if __name__ == "__main__":
    main()
