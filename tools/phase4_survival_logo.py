#!/usr/bin/env python3
"""SURVIVAL logo on the main menu: the DISC CHANGE item (tools/phase4_survival.py) shows the SURVIVAL
lettering of beatmania APPEND 5thMIX instead, and its description line is left out.

6th main menu = sprite bank 48 (SYS6TH[52], 1 CLUT block of 16 rows, 7 pages of 128x128 4bpp).
DISC CHANGE = frames 8 (white, not selected) / 16 (1P) / 24 (2P), two parts each on pages 1 and 2
(u0 v48, 128x24 and 72x24); its description = frame 35 (3 parts). The bank uses CLUT rows 0..2 only;
page 6 v112..127 is unused and all zero (colour 0 = transparent).

5thMIX SYSDATA.PAK (TOC at sector 1500) entry 9, same EPD layout: SURVIVAL = frames 21 (silver, CLUT
row 2) / 22 (yellow, row 3), 160x16 in two 80x16 parts on page 1 (u48 v72, u0 v112).

The 160 texels go to 6th page 1 u0..127 and page 2 u0..31 (v48..63, inside the DISC CHANGE area), 5th
CLUT rows 2 / 3 to 6th rows 3 / 4. Frame 8 = silver, 16 and 24 = yellow, centred on DISC CHANGE.
Frame 35's parts point at the empty band. The part counts stay, so the bank keeps its size.
EPD: [u16 n_clut, u16 n_page][n_clut x 512 B][n_page x 8192 B][u16 n_spr, u16 n_anim][u32 offsets,
padded to even][frames: u32 count, u32 0, count x 12 B parts [page, cell, clut, 0, w, h, u, v, s16 x,
s16 y], cell = 2v + u/8].
"""

from __future__ import annotations

import struct

BANK = 52                    # SYS6TH entry of sprite bank 48
FRAMES = {8: 3, 16: 4, 24: 4}   # DISC CHANGE frame -> 6th CLUT row (3 = silver, 4 = yellow)
DESC_FRAME = 35
SRC_ENTRY = 9                # 5thMIX SYSDATA.PAK (TOC sector 1500)
SRC_TOC = 1500
SRC_FRAMES = (21, 22)        # silver, yellow
SRC_ROWS = {2: 3, 3: 4}      # 5th CLUT row -> 6th CLUT row
PAGE = 8192


class Epd:
    def __init__(self, data: bytes):
        self.b = bytearray(data)
        self.n_clut, self.n_page = struct.unpack_from("<2H", data, 0)
        d = 4 + self.n_clut * 512 + self.n_page * PAGE
        n_spr, n_anim = struct.unpack_from("<2H", data, d)
        tot = n_spr + n_anim
        self.n_spr = n_spr
        self.offsets = struct.unpack_from(f"<{tot}I", data, d + 4)
        self.data = d + 4 + (tot + (tot & 1)) * 4

    def frame(self, fr: int) -> tuple[int, int]:
        o = self.data + self.offsets[fr]
        return o + 8, struct.unpack_from("<I", self.b, o)[0]

    def parts(self, fr: int) -> list[list[int]]:
        o, n = self.frame(fr)
        return [list(self.b[o + 12 * i: o + 12 * i + 8]) + list(struct.unpack_from("<2h", self.b, o + 12 * i + 8))
                for i in range(n)]

    def set_parts(self, fr: int, parts: list[list[int]]) -> None:
        o, n = self.frame(fr)
        assert len(parts) == n
        for i, p in enumerate(parts):
            self.b[o + 12 * i: o + 12 * i + 8] = bytes(p[:8])
            struct.pack_into("<2h", self.b, o + 12 * i + 8, p[8], p[9])

    def texel(self, page: int, u: int, v: int) -> int:
        x = self.b[4 + self.n_clut * 512 + page * PAGE + v * 64 + u // 2]
        return x >> 4 if u & 1 else x & 15

    def put(self, page: int, u: int, v: int, c: int) -> None:
        o = 4 + self.n_clut * 512 + page * PAGE + v * 64 + u // 2
        self.b[o] = (self.b[o] & 0x0F) | (c << 4) if u & 1 else (self.b[o] & 0xF0) | c

    def clut_row(self, row: int) -> bytes:
        return bytes(self.b[4 + row * 32: 4 + row * 32 + 32])


def survival_logo(bank48: bytes, src: bytes) -> bytes:
    """Bank 48 (SYS6TH[52]) with the 5thMIX SURVIVAL lettering on the DISC CHANGE frames."""
    dst, s = Epd(bank48), Epd(src)
    old = [dst.parts(f) for f in FRAMES]
    # what this was written against; anything else = a different disc revision: stop
    for ps in old:
        assert [(p[0], p[4], p[5], p[6], p[7]) for p in ps] == [(1, 128, 24, 0, 48), (2, 72, 24, 0, 48)], ps
    sp = [s.parts(f) for f in SRC_FRAMES]
    assert all(len(ps) == 2 and [(p[4], p[5]) for p in ps] == [(80, 16), (80, 16)] for ps in sp), sp
    assert {p[2] for p in sp[0]} == {2} and {p[2] for p in sp[1]} == {3}
    assert [p[:2] + p[3:] for p in sp[0]] == [p[:2] + p[3:] for p in sp[1]]
    used = {p[2] for f in range(dst.n_spr) for p in dst.parts(f)}
    assert not used & set(SRC_ROWS.values()), f"bank 48 CLUT rows in use: {sorted(used)}"
    # 160 x 16 strip, left to right as drawn
    left = min(p[8] for p in sp[0])
    strip = [[0] * 160 for _ in range(16)]
    for page, _cell, _clut, _z, w, h, u, v, x, y in sp[0]:
        for yy in range(h):
            for xx in range(w):
                strip[yy][x - left + xx] = s.texel(page, u + xx, v + yy)
    for yy in range(24):          # clear the old lettering, then write the strip
        for xx in range(128):
            dst.put(1, xx, 48 + yy, strip[yy][xx] if yy < 16 else 0)
        for xx in range(72):
            dst.put(2, xx, 48 + yy, strip[yy][128 + xx] if yy < 16 and xx < 32 else 0)
    for src_row, row in SRC_ROWS.items():
        o = 4 + row * 32
        dst.b[o:o + 32] = s.clut_row(src_row)
    # centre on DISC CHANGE (x 162..361, y 169..192)
    x0 = old[0][0][8] + (200 - 160) // 2
    y0 = old[0][0][9] + (24 - 16) // 2
    for f, row in FRAMES.items():
        dst.set_parts(f, [[1, 96, row, 0, 128, 16, 0, 48, x0, y0],
                          [2, 96, row, 0, 32, 16, 0, 48, x0 + 128, y0]])
    # description: point every part at the empty band (page 6, v112..127)
    assert all(dst.texel(6, u, v) == 0 for v in range(112, 128) for u in range(128))
    desc = dst.parts(DESC_FRAME)
    dst.set_parts(DESC_FRAME, [[6, 224, p[2], 0, min(p[4], 128), min(p[5], 16), 0, 112, p[8], p[9]]
                               for p in desc])
    assert len(dst.b) == len(bank48)
    return bytes(dst.b)


def patch_sys6th(sys6: bytes, src_entry: bytes, form1: int = 2048) -> bytes:
    """SYS6TH.PAK with entry 52 (bank 48) replaced in place (same size)."""
    so, sz = struct.unpack_from("<2I", sys6, (BANK + 1) * 8)
    new = survival_logo(sys6[so * form1: so * form1 + sz], src_entry)
    return sys6[:so * form1] + new + sys6[so * form1 + sz:]
