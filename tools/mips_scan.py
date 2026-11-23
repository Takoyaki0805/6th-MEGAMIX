#!/usr/bin/env python3
"""Tiny MIPS R3000A decoder helpers for locating `lui` + low-16 address pairs in SLPM_870.12.

Used by the Phase 4 patch builders to retarget absolute table addresses (song table, MCH table, ...)
and to verify the exact vanilla instruction words before patching.
"""

from __future__ import annotations

import struct

REG_NAMES = "zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra".split()
EXE_HDR = 0x800
LOAD_STORE = {0x20, 0x21, 0x23, 0x24, 0x25, 0x28, 0x29, 0x2B, 0x22, 0x26, 0x2A, 0x2E}


def s16(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v


def word_at(exe: bytes, ram: int) -> int:
    t_addr = struct.unpack_from("<I", exe, 0x18)[0]
    return struct.unpack_from("<I", exe, EXE_HDR + ram - t_addr)[0]


def iter_words(exe: bytes, start: int, end: int):
    t_addr = struct.unpack_from("<I", exe, 0x18)[0]
    for ram in range(start, end, 4):
        yield ram, struct.unpack_from("<I", exe, EXE_HDR + ram - t_addr)[0]


def find_hi_lo(exe: bytes, target: int, start: int = 0x80011000, end: int = 0x80070000
               ) -> list[tuple[int, int, int]]:
    """Return [(lui_ram, lo_ram, lo_word)] whose `lui r, hi` + `addiu/load/store x, lo(r)` == target.

    Linear, per-function tracking (state reset at `addiu sp, sp, -N`; kept across `jr` so delay slots and
    branch-over tails are seen). Each returned
    `lui` is checked to have no other low-16 user before the register is redefined, so rewriting
    both halves cannot disturb another address.
    """
    lui: dict[int, tuple[int, int]] = {}  # reg -> (hi value, lui ram)
    uses: dict[int, list[tuple[int, int, int]]] = {}  # lui ram -> [(lo ram, word, computed)]
    for ram, w in iter_words(exe, start, end):
        op = w >> 26
        rs, rt, imm = (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFF
        if op == 9 and rs == 29 and rt == 29 and imm & 0x8000:
            lui.clear()
            continue
        if op == 0x0F:
            lui[rt] = (imm << 16, ram)
            uses.setdefault(ram, [])
            continue
        if op == 9 or op in LOAD_STORE:  # addiu / loads / stores: base = rs
            if rs in lui:
                hi, lram = lui[rs]
                uses[lram].append((ram, w, (hi + s16(imm)) & 0xFFFFFFFF))
            if op == 9 or op in (0x20, 0x21, 0x23, 0x24, 0x25, 0x22, 0x26):  # writes rt
                lui.pop(rt, None)
            continue
        # any other instruction writing a tracked register kills it
        if op == 0:
            rd = (w >> 11) & 31
            lui.pop(rd, None)
        elif op in (0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x08):
            lui.pop(rt, None)
        elif op == 3:
            lui.pop(31, None)
    out = []
    for lram, us in uses.items():
        hits = [u for u in us if u[2] == target]
        if not hits:
            continue
        if len(us) != len(hits):
            others = ", ".join(f"0x{r:08X}->0x{c:08X}" for r, _, c in us if c != target)
            raise RuntimeError(f"lui @0x{lram:08X} for 0x{target:08X} is shared with other addresses: {others}")
        for r, w, _ in hits:
            out.append((lram, r, w))
    return out


def retarget_hi_lo(exe: bytes, target: int, new: int, note: str, expect: int | None = None,
                   start: int = 0x80011000, end: int = 0x80070000) -> list[tuple[int, int, int, str]]:
    """Patches rewriting every `lui/lo` pair that forms `target` so that it forms `new`."""
    pairs = find_hi_lo(exe, target, start, end)
    if expect is not None and len(pairs) != expect:
        raise RuntimeError(f"0x{target:08X}: expected {expect} lui/lo pairs, found {len(pairs)}")
    lo = new & 0xFFFF
    hi = ((new - s16(lo)) >> 16) & 0xFFFF
    patches: dict[int, tuple[int, int, int, str]] = {}
    for lram, r, w in pairs:
        lw_ = word_at(exe, lram)
        patches[lram] = (lram, lw_, (lw_ & 0xFFFF0000) | hi, f"{note}: lui")
        patches[r] = (r, w, (w & 0xFFFF0000) | lo, f"{note}: lo")
    return list(patches.values())
