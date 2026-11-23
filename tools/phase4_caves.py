#!/usr/bin/env python3
"""Phase 4 code caves for SLPM_870.12: legacy-song title / artist / genre labels.

6thMIX draws the song title (select list + gameplay scroller), artist and genre labels as
sprite-bank-2 frames (`SYS6TH[6]`, resident font bank). Each such frame is just a list of 8x16
glyph parts that reference one shared font texture (no per-song VRAM), so labels for legacy songs
are *built offline* as new frames in the EXT area:

* frame record = u32 n_parts, u32 0, n_parts x 12 B `[0, glyph, clut, 0, w=8, h=16, u, v, s16 x, s16 y]`
  with `glyph = ((c >> 4) - 2) * 32 + (c & 15)`, `u = (glyph & 31) * 8`, `v = (glyph >> 5) * 16`
  (verified on all 3,315 glyph parts of the bank).
* the bank descriptor (`0x8007AD4C + 2*48`) resolves `frame -> base(+0x24) + table(+0x28)[frame]`.
  A copy of the original offset table extended by the legacy frames lives in EXT; the first call
  of a hooked label getter swaps `+0x28` to it, filling the legacy entries with
  `abs_addr - base` for the run-time base (bank 2 is never unloaded).
* hooked getters (first instruction `lui` -> `j cave`, the `addiu` stays in the delay slot):
  `+0x14` 0x80052408 / `+0x16` 0x8005242C / `+0x1C` 0x80052450 / `+0x2E` 0x800524BC.
"""

from __future__ import annotations

import collections
import struct

from mips_asm import Asm

BANK2_DESC = 0x8007AD4C + 2 * 48
SONG_TABLE = 0x80077CE4
GETTERS = {0x14: 0x80052408, 0x16: 0x8005242C, 0x1C: 0x80052450, 0x2E: 0x800524BC}
GETTER_FIRST = 0x3C028007  # lui v0, 0x8007
SPACE_ADV = 6


def glyph_index(c: str) -> int:
    o = ord(c)
    return ((o >> 4) - 2) * 32 + (o & 15)


class Bank2:
    def __init__(self, epd: bytes):
        self.epd = epd
        n_clut, n_page = struct.unpack_from("<2H", epd, 0)
        d = 4 + n_clut * 512 + n_page * 8192
        self.n_spr, self.n_anim = struct.unpack_from("<2H", epd, d)
        tot = self.n_spr + self.n_anim
        self.offsets = list(struct.unpack_from(f"<{tot}I", epd, d + 4))
        self.data = d + 4 + (tot + (tot & 1)) * 4
        self.adv: dict[str, int] = {}
        self.chars: set[str] = set()
        dx = collections.defaultdict(collections.Counter)
        for fr in range(self.n_spr):
            ps = self.parts(fr)
            for i, p in enumerate(ps):
                if p[4] == 8 and p[5] == 16:
                    ch = chr(((p[1] >> 5) + 2) * 16 + (p[1] & 15))
                    self.chars.add(ch)
                    if i + 1 < len(ps):
                        d_ = struct.unpack_from("<h", ps[i + 1], 8)[0] - struct.unpack_from("<h", p, 8)[0]
                        if 6 <= d_ <= 12:
                            dx[ch][d_] += 1
        self.adv = {c: v.most_common(1)[0][0] for c, v in dx.items()}

    def parts(self, fr: int) -> list[bytes]:
        r = self.epd[self.data + self.offsets[fr]:]
        n = struct.unpack_from("<I", r, 0)[0]
        return [r[8 + 12 * i: 20 + 12 * i] for i in range(n)]

    def make_frame(self, text: str, template_frame: int) -> bytes:
        """Glyph frame for `text`, copying CLUT / y / alignment from an existing 6th label frame."""
        tp = [p for p in self.parts(template_frame) if p[4] == 8 and p[5] == 16]
        clut = tp[0][2] if tp else 1
        y = struct.unpack_from("<h", tp[0], 10)[0] if tp else 0
        xs = [struct.unpack_from("<h", p, 8)[0] for p in tp] or [0]
        text = "".join(c if (c in self.chars or c == " ") else "-" for c in text)
        layout, x = [], 0
        for c in text:
            if c == " ":
                x += SPACE_ADV
                continue
            layout.append((c, x))
            x += self.adv.get(c, 9)
        if min(xs) < 0:  # right-aligned label (artist): keep the template's right edge
            shift = (max(xs) + 9) - x
        else:
            shift = min(xs)
        out = bytearray(struct.pack("<2I", len(layout), 0))
        for c, cx in layout:
            g = glyph_index(c)
            out += bytes([0, g, clut, 0, 8, 16, (g & 31) * 8, (g >> 5) * 16]) + struct.pack("<2h", cx + shift, y)
        return bytes(out)


def build_label_caves(ext, bank2_epd: bytes, legacy: dict[int, dict[str, tuple[str, int]]],
                      song_table: int = SONG_TABLE, getter_words: dict[int, int] | None = None
                      ) -> tuple[dict[int, dict[int, int]], list[tuple[int, int, int, str]]]:
    """`legacy[song] = {field: (text, template_frame)}` for fields 0x14/0x16/0x2E.

    `song_table` is the (possibly relocated) song table base; `getter_words[addr]` the current
    first word of each hooked getter (defaults to the vanilla `lui v0, 0x8007`).
    Identical (text, template) labels share one frame record.
    Returns (`frames[song][field] = new virtual frame`, checked getter patches).
    """
    b2 = Bank2(bank2_epd)
    n_orig = len(b2.offsets)
    recs: list[int] = []
    frames: dict[int, dict[int, int]] = {}
    seen: dict[bytes, int] = {}
    for song, fields in sorted(legacy.items()):
        frames[song] = {}
        for field, (text, tmpl) in fields.items():
            rec = b2.make_frame(text, tmpl)
            if rec not in seen:
                seen[rec] = n_orig + len(recs)
                recs.append(ext.alloc(rec))
            frames[song][field] = seen[rec]
    tbl = ext.alloc(struct.pack(f"<{n_orig}I", *b2.offsets) + b"\0" * (4 * len(recs)))
    abs_tbl = ext.alloc(struct.pack(f"<{len(recs)}I", *recs) if recs else b"")

    a = Asm(ext.base + len(ext.data) + (-len(ext.data) % 4))
    ensure = a.label("ensure")
    a.la("t0", BANK2_DESC)
    a.lw("t1", 40, "t0"); a.nop()
    a.beq("t1", "zero", "ens_ret"); a.nop()
    a.la("t2", tbl)
    a.beq("t1", "t2", "ens_ret"); a.nop()
    a.lw("t3", 36, "t0")
    a.la("t4", abs_tbl)
    a.la("t5", tbl + 4 * n_orig)
    a.li("t6", len(recs))
    a.label("ens_loop")
    a.beq("t6", "zero", "ens_set"); a.nop()
    a.lw("t7", 0, "t4"); a.nop()
    a.subu("t7", "t7", "t3")
    a.sw("t7", 0, "t5")
    a.addiu("t4", "t4", 4); a.addiu("t5", "t5", 4); a.addiu("t6", "t6", -1)
    a.beq("zero", "zero", "ens_loop"); a.nop()
    a.label("ens_set")
    a.sw("t2", 40, "t0")
    a.label("ens_ret")
    a.jr("ra"); a.nop()

    entries = {}
    for field in GETTERS:
        entries[field] = a.label(f"get_{field:x}")
        a.addiu("sp", "sp", -24); a.sw("ra", 16, "sp"); a.sw("a0", 20, "sp")
        a.jal(ensure); a.nop()
        a.lw("a0", 20, "sp"); a.lw("ra", 16, "sp"); a.addiu("sp", "sp", 24)
        a.la("v1", song_table)
        a.sll("v0", "a0", 4); a.addu("v0", "v0", "a0"); a.sll("v0", "v0", 3); a.addu("v1", "v1", "v0")
        a.lh("v0", field, "v1")
        a.jr("ra"); a.nop()
    code = a.assemble()
    got = ext.alloc(code)
    assert got == a.base
    gw = getter_words or {}
    patches = [(GETTERS[f], gw.get(GETTERS[f], GETTER_FIRST), (2 << 26) | ((entries[f] >> 2) & 0x3FFFFFF),
                f"phase4: song +0x{f:02X} label getter -> bank-2 legacy frames") for f in GETTERS]
    return frames, patches
