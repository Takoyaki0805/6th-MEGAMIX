#!/usr/bin/env python3
"""DIAGNOSTIC (--measure): record how deep the heap and the sprite-bank buffer are really used.

For the 2 MB RAM port: an 8 MB build with these hooks is played through the heaviest scenes, a
DuckStation save state is taken, and the record is read back from its RAM image
(scratchpad tool / `read_measure()` below). Nothing here changes the game's behaviour.

Record (EXT, 32 B, found by its magic):
    +0  b"MEASURE1"
    +8  (ra save of the malloc wrapper)
    +12 lowest block malloc ever returned (heap grows down from the top; init 0xFFFFFFFF)
    +16 sprite-bank buffer high-water: bytes used past its base (0x3D400 available)
    +20 (a0 of the current malloc call)
    +24 size requested by the call that set +12
    +28 return address of the call that set +12

* malloc 0x8005FC54: `j wrapper` over its first two words. The wrapper keeps the caller's ra in the
  record (malloc does not recurse and is not called from interrupts), runs the two displaced
  instructions, `jal`s the rest of malloc and then compares v0. No stack of its own.
* sprite-bank bump allocator (0x80057560..): `sw v0, -10672(t5)` at 0x80057688 stores the new cursor
  [0x800BD650]; its next instruction `subu v0, v0, a1` (a1 = buffer base) becomes the delay slot of
  `j cave`, so the cave sees v0 = bytes used and re-creates the cursor as v0 + a1 (t7..t9 are free there).
"""

from __future__ import annotations

import struct

from mips_asm import hi_lo

MAGIC = b"MEASURE1"
MALLOC = 0x8005FC54
SPRITE_CURSOR_STORE = 0x80057688  # sw v0, -10672(t5)
SPRITE_NEXT = 0x80057690


def build_measure(p4) -> dict:
    from phase4_songs import J, NOP, _word_patch
    rec = p4.ext.alloc(MAGIC + struct.pack("<6I", 0, 0xFFFFFFFF, 0, 0, 0, 0), 8)

    def mwrap(a):
        a.la("t8", rec); a.sw("ra", 8, "t8"); a.sw("a0", 20, "t8")
        a.addiu("sp", "sp", -32); a.sw("s0", 16, "sp")      # displaced
        a.jal(MALLOC + 8); a.nop()
        a.la("t8", rec); a.lw("ra", 8, "t8"); a.lw("t9", 12, "t8")
        a.beq("v0", "zero", "done"); a.sltu("t7", "v0", "t9")
        a.beq("t7", "zero", "done"); a.nop()
        a.sw("v0", 12, "t8"); a.lw("t9", 20, "t8"); a.sw("ra", 28, "t8"); a.sw("t9", 24, "t8")
        a.label("done")
        a.jr("ra"); a.nop()

    def sprite(a):  # entered with v0 = used bytes, a1 = buffer base
        a.addu("t8", "v0", "a1"); a.sw("t8", -10672, "t5")
        a.la("t8", rec); a.lw("t9", 16, "t8"); a.nop()
        a.sltu("t7", "t9", "v0")
        a.beq("t7", "zero", "back"); a.nop()
        a.sw("v0", 16, "t8")
        a.label("back")
        a.j(SPRITE_NEXT); a.nop()

    e = p4.exe
    c_m, c_s = p4._cave(mwrap), p4._cave(sprite)
    p4.patches += [
        _word_patch(e, MALLOC, 0x27BDFFE0, J(c_m), "measure: malloc wrapper"),
        _word_patch(e, MALLOC + 4, 0xAFB00010, NOP, "measure: (delay slot)"),
        _word_patch(e, SPRITE_CURSOR_STORE, 0xADA2D650, J(c_s), "measure: sprite cursor high-water"),
    ]
    assert hi_lo(rec)  # address only
    return {"measure_record": f"0x{rec:08X}"}


def read_measure(ram: bytes, ram_base: int = 0x80000000) -> dict | None:
    """Parse the record out of a RAM image (2 or 8 MB)."""
    """(Other copies of the EXE image, e.g. a stale CD sector, still hold the initial values.)"""
    best, i = None, ram.find(MAGIC)
    while i >= 0:
        _ra, low, spr, _a0, size, caller = struct.unpack_from("<6I", ram, i + 8)
        r = {"record": ram_base + i, "heap_low": low, "sprite_used": spr, "low_size": size, "low_caller": caller}
        if best is None or low != 0xFFFFFFFF:
            best = r
        i = ram.find(MAGIC, i + 1)
    return best
