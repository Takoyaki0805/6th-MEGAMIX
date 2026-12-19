#!/usr/bin/env python3
"""Phase 4: lift the 62-song limit of SLPM_870.12 (one select list with every song).

Song id plan (u16 everywhere the main select path stores one):

    0..3   system entries          4..65  6thMIX + CORE REMIX (native)
    66     RANDOM (kept: ~25 code sites compare against the literal 66)
    67..   legacy songs (one per manifest song that is not 6th_core)

What is rewritten (docs/phase4_investigation.md sections 11-12 have the analysis). RAM is tight:
the boot already keeps BGA0 (0xA0000) + the sprite-bank buffer (0x3D400) resident in the heap, so
everything here is placed to cost as little heap as possible:

* song table (136 B/entry) -> EXT (every `lui/lo` base pair retargeted); MCH table (20 B/entry,
  433 rows) -> the old song table area 0x80077CE4 (9,112 B, free once the song table moved)
* zero-initialised work data lives in the old PAK TOC 0x80080D58 (12 KB, inside the startup BSS
  clear, unused since Phase 3 moved the TOC): candidate list, played list, label caches
* select candidate list 0x800B2040 (u8 x 67) -> u16; its 5 helpers become caves
* per-stage song rows: the loader 0x8001931C becomes a cave that reads the native u8 row and then
  appends every legacy id and RANDOM (no extra table)
* "already played this credit" list 0x800A94D0 (u8 x 5) -> u16 (init + 2 store sites)
* select work struct ([0x800AC418], malloc 1536): the 4 per-song / per-row arrays
  (+592 u32, +860 u16, +994 u16, +1128 u16) move behind the struct, malloc size grows
* RANDOM pool loop (ids 4..65) -> 4..N-1, with the availability check returning 0 for 66
* score table 0x800AADE0 ([2][3][63] x 12 B, saved on the memory card) stays for ids < 67; the 8
  accessors get a cave that rewrites a legacy id into an index landing in an EXT side table
  ([2][3][N-67] x 12 B, RAM only for now)
* title / artist / genre labels (sprite bank 2 glyph frames) are built at run time from the ASCII
  strings into small LRU slot caches (no per-song frame records)
* "not yet played" bit set (save +12, 96 bits): ids >= 67 read as 0 / writes ignored
* mode-2 song list (0x80037430) loop bound 66 -> N; `0x8004EA8C` id-valid bound 67 -> N
"""

from __future__ import annotations

import struct

from mips_asm import Asm, hi_lo, jal_word
from mips_scan import retarget_hi_lo, word_at

RANDOM_ID = 66
FIRST_LEGACY = 67
SONG_TABLE = 0x80077CE4
SONG_ENTRY = 136
MCH_TABLE = 0x8007A4AC
STAGE_ROWS = 0x80077BD8
STAGE_ROW_LEN = 67
CAND_COUNT_LO = 0x2084  # 0x800B2084
PLAYED_SONG = 0x800A94A4  # current song id (u32)
SCORE_TABLE = 0x800AADE0
SCORE_TABLE_SIZE = 2 * 3 * 511 * 12  # 36,792 B
WORK_OLD_SIZE = 1536
BSS_FREE = 0x80080D58  # old PAK TOC (2 x 6 KB): zeroed at boot, unused since the TOC moved
BSS_FREE_SIZE = 0x3000
BANK2_DESC = 0x8007AD4C + 2 * 48
LABEL_GETTERS = {0x14: 0x80052408, 0x16: 0x8005242C, 0x1C: 0x80052450, 0x2E: 0x800524BC}
# label slot groups: (name, fields, slots, max chars, string source)
LABEL_GROUPS = (("title", (0x2E,), 16, 40, 0x10), ("artist", (0x14, 0x1C), 3, 40, None),
                ("genre", (0x16,), 3, 40, 0x18))
RECORDS_TITLE_X, RECORDS_TITLE_DY = 122, 5  # legacy title text in the RECORDS banner slot (x = 227 vanilla)
LABEL_REC = 512  # 8 + 12 * 42 bytes per slot record
SAVE_DATA_LEN = 10600       # vanilla save data (0x800A9630..) behind the 520 B header + CRCs
SAVE_BUF_SIZE = 0x8000      # was malloc(0x6000)
SAVE_EXTRA_MAGIC = 0x3144_4F4D  # "MOD1": MOD settings block behind the legacy score table
SAVE_NAME_RAM = 0x80077B80  # "BISLPM-87012-6TH" (22 B copy)
SAVE_NAME = "BISLPM-87012-MEG"  # (-MGX: 2-block leftovers from the 29..31 test builds)
SAVE_TITLE_RAM = 0x80077B98  # Shift-JIS title (64 B copy) shown in the card manager
SAVE_TITLE = "ｂｅａｔｍａｎｉａ　６ｔｈ＆ＣＯＲＥ　ＭＥＧＡＭＩＸ"

J = lambda target: (2 << 26) | ((target >> 2) & 0x3FFFFFF)  # noqa: E731
NOP = 0


def _imm_patch(exe: bytes, ram: int, old_imm: int, new_imm: int, note: str):
    w = word_at(exe, ram)
    if (w & 0xFFFF) != (old_imm & 0xFFFF):
        raise RuntimeError(f"0x{ram:08X}: 0x{w:08X} has imm 0x{w & 0xFFFF:04X}, expected 0x{old_imm & 0xFFFF:04X}")
    if not -0x8000 <= new_imm <= 0x7FFF:
        raise RuntimeError(f"0x{ram:08X}: imm {new_imm} out of range")
    return (ram, w, (w & 0xFFFF0000) | (new_imm & 0xFFFF), note)


def _word_patch(exe: bytes, ram: int, vanilla: int, new: int, note: str):
    w = word_at(exe, ram)
    if w != vanilla:
        raise RuntimeError(f"0x{ram:08X}: 0x{w:08X}, expected vanilla 0x{vanilla:08X} [{note}]")
    return (ram, vanilla, new, note)


def _hook(exe: bytes, ram: int, v0: int, v1: int, cave: int, note: str):
    """`j cave` over the first two words of a function (the 2nd becomes the delay-slot nop)."""
    return [_word_patch(exe, ram, v0, J(cave), f"{note}: j cave"),
            _word_patch(exe, ram + 4, v1, NOP, f"{note}: (delay slot)")]


class Bss:
    """Bump allocator for zero-initialised data in a region cleared at boot (no EXE bytes)."""

    def __init__(self, base: int, size: int):
        self.base, self.size, self.used = base, size, 0

    def alloc(self, n: int, align: int = 4) -> int:
        self.used += -self.used % align
        addr = self.base + self.used
        self.used += n
        if self.used > self.size:
            raise RuntimeError(f"BSS area overflow ({self.used} > {self.size})")
        return addr


class Phase4:
    def __init__(self, exe: bytes, ext, n_ids: int):
        self.exe, self.ext, self.n = exe, ext, n_ids
        self.cap = n_ids + 2  # candidate list capacity (zero-terminated)
        self.patches: list[tuple[int, int, int, str]] = []
        self.bss = Bss(BSS_FREE, BSS_FREE_SIZE)
        self.data_writes: list[tuple[int, bytes]] = []  # (ram, bytes) to write into the EXE image

    # ---------------- helpers ----------------
    def _cave(self, build) -> int:
        """Assemble `build(asm)` at the next aligned EXT address and return its entry."""
        self.ext.alloc(b"", 4)
        base = self.ext.base + len(self.ext.data)
        a = Asm(base)
        build(a)
        got = self.ext.alloc(a.assemble(), 4)
        assert got == base
        return base

    # ---------------- tables ----------------
    def relocate_tables(self, song_tab: bytes, mch_tab: bytes) -> tuple[int, int]:
        assert len(song_tab) == self.n * SONG_ENTRY
        self.song_base = self.ext.alloc(song_tab, 4)
        if len(mch_tab) > FIRST_LEGACY * SONG_ENTRY:
            raise RuntimeError(f"MCH table {len(mch_tab)} B does not fit the old song table area")
        self.mch_base = SONG_TABLE
        self.data_writes.append((SONG_TABLE, mch_tab))
        self.patches += retarget_hi_lo(self.exe, SONG_TABLE, self.song_base, "phase4: song table -> EXT", expect=30)
        self.patches += retarget_hi_lo(self.exe, MCH_TABLE, self.mch_base, "phase4: MCH table -> old song table area",
                                       expect=2)
        return self.song_base, self.mch_base

    # ---------------- candidate list ----------------
    def candidate_list(self) -> None:
        cap = self.cap
        self.cand = self.bss.alloc(2 * cap)
        cand = self.cand

        def clear(a):
            a.lui("t0", 0x800B); a.sw("zero", CAND_COUNT_LO, "t0")
            a.la("t1", cand); a.li("t2", cap)
            a.label("l"); a.sh("zero", 0, "t1"); a.addiu("t2", "t2", -1)
            a.bne("t2", "zero", "l"); a.addiu("t1", "t1", 2)
            a.jr("ra"); a.nop()

        def add(a):
            a.lui("t0", 0x800B); a.lw("t1", CAND_COUNT_LO, "t0"); a.nop()
            a.slti("t4", "t1", cap - 1)
            a.beq("t4", "zero", "ret"); a.nop()
            a.la("t2", cand); a.sll("t3", "t1", 1); a.addu("t2", "t2", "t3"); a.sh("a0", 0, "t2")
            a.addiu("t1", "t1", 1); a.sw("t1", CAND_COUNT_LO, "t0")
            a.label("ret"); a.jr("ra"); a.nop()

        def remove(a):
            a.lui("t0", 0x800B); a.lw("t1", CAND_COUNT_LO, "t0"); a.nop()
            a.slti("t2", "t1", 2)
            a.beq("t2", "zero", "go"); a.nop()
            a.sw("zero", CAND_COUNT_LO, "t0"); a.jr("ra"); a.nop()
            a.label("go"); a.la("t3", cand); a.li("t4", cap)
            a.label("l"); a.lhu("t5", 0, "t3"); a.nop()
            a.bne("t5", "a0", "next"); a.nop()
            a.addiu("t1", "t1", -1); a.sw("t1", CAND_COUNT_LO, "t0")
            a.la("t6", cand); a.sll("t7", "t1", 1); a.addu("t6", "t6", "t7")
            a.lhu("t5", 0, "t6"); a.nop(); a.sh("t5", 0, "t3"); a.sh("zero", 0, "t6")
            a.jr("ra"); a.nop()
            a.label("next"); a.addiu("t3", "t3", 2); a.addiu("t4", "t4", -1)
            a.bne("t4", "zero", "l"); a.nop()
            a.jr("ra"); a.nop()

        def contains(a):
            a.la("t0", cand); a.li("t1", cap)
            a.label("l"); a.lhu("t2", 0, "t0"); a.nop()
            a.beq("t2", "a0", "yes"); a.addiu("t0", "t0", 2)
            a.addiu("t1", "t1", -1)
            a.bne("t1", "zero", "l"); a.nop()
            a.jr("ra"); a.addiu("v0", "zero", 0)
            a.label("yes"); a.jr("ra"); a.addiu("v0", "zero", 1)

        def get(a):
            a.la("t0", cand); a.sll("t1", "a0", 1); a.addu("t0", "t0", "t1")
            a.lhu("v0", 0, "t0"); a.jr("ra"); a.nop()

        self.c_clear = self._cave(clear)
        self.c_add = self._cave(add)
        self.c_remove = self._cave(remove)
        c_contains = self._cave(contains)
        c_get = self._cave(get)
        e = self.exe
        self.patches += _hook(e, 0x8004EFE0, 0x3C02800B, 0xAC402084, self.c_clear, "phase4: cand clear")
        self.patches += _hook(e, 0x8004F010, 0x3C02800B, 0x3C05800B, self.c_add, "phase4: cand add")
        self.patches += _hook(e, 0x8004F034, 0x3C03800B, 0x8C622084, self.c_remove, "phase4: cand remove")
        self.patches += _hook(e, 0x8004F0B4, 0x00002821, 0x3C02800B, c_contains, "phase4: cand contains")
        self.patches += _hook(e, 0x8004F0F0, 0x3C02800B, 0x24422040, c_get, "phase4: cand get")

    # ---------------- played-this-credit list ----------------
    def played_list(self) -> None:
        self.pl = self.bss.alloc(10)
        pl = self.pl
        e = self.exe
        a = Asm(0x80019500)
        a.addiu("v1", "zero", -1); a.addiu("a1", "zero", 4); a.la("v0", pl + 8); a.nop()
        a.label("l"); a.sh("v1", 0, "v0"); a.addiu("a1", "a1", -1)
        a.word(0)  # bgez placeholder
        a.addiu("v0", "v0", -2)
        code = a.assemble()
        words = list(struct.unpack(f"<{len(code) // 4}I", code))
        words[7] = (1 << 26) | (5 << 21) | (1 << 16) | ((-3) & 0xFFFF)  # bgez a1, l (0x80019514)
        vanilla = [0x240300FF, 0x24050004, 0x3C02800B, 0x244294D0, 0x24420004, 0xA0430000,
                   0x24A5FFFF, 0x04A1FFFD, 0x2442FFFF]
        for i, (v, w) in enumerate(zip(vanilla, words)):
            self.patches.append(_word_patch(e, 0x80019500 + 4 * i, v, w, "phase4: played list init (u16 x5)"))

        def store(a):
            a.lui("t0", 0x800B); a.lhu("t1", PLAYED_SONG - 0x800B0000, "t0")
            a.la("t2", pl); a.sll("t3", "v0", 1); a.addu("t2", "t2", "t3"); a.sh("t1", 0, "t2")
            a.jr("ra"); a.nop()

        c = self._cave(store)
        jal = lambda t: (3 << 26) | ((t >> 2) & 0x3FFFFFF)  # noqa: E731
        for site, vl, vd, vs in ((0x80019728, 0x928594A4, 0x00431021, 0xA0450000),
                                 (0x80037BBC, 0x926594A4, 0x00431021, 0xA0450000)):
            self.patches += [
                _word_patch(e, site, vl, jal(c), "phase4: played list store (u16)"),
                _word_patch(e, site + 4, vd, NOP, "phase4: played list store (delay)"),
                _word_patch(e, site + 12, vs, NOP, "phase4: played list store (was sb)"),
            ]

    # ---------------- stage rows ----------------
    def stage_rows(self) -> None:
        """0x8001931C(row, played): native u8 row (0xFF end / 0xFE end + final stage), then every
        legacy id and RANDOM, then drop the songs already played this credit.
        The native part always comes from the final-stage row 3 (every native song); the real row is
        kept in `self.stage_row` and the select list filter (phase4_mod.build_list_filter) drops the
        songs of other stages unless UNLOCK ALL is on. Only row 3 sets the final-stage flag."""
        c_add, c_clear, c_remove, pl, n = self.c_add, self.c_clear, self.c_remove, self.pl, self.n
        self.stage_row = self.bss.alloc(1, 1)
        cur_row = self.stage_row

        def loader(a):
            a.addiu("sp", "sp", -32); a.sw("ra", 28, "sp"); a.sw("s0", 24, "sp"); a.sw("s1", 20, "sp")
            a.sw("s2", 16, "sp")
            a.jal(c_clear); a.addu("s0", "a0", "zero")
            a.la("t1", cur_row); a.sb("s0", 0, "t1")
            a.addu("s2", "zero", "zero")  # 0 / 1 final stage / 2 not final (row 3 read for row < 3)
            a.slti("t0", "s0", 3)
            a.beq("t0", "zero", "row"); a.nop()
            a.addiu("s2", "zero", 2); a.addiu("s0", "zero", 3)
            a.label("row")
            a.sll("t0", "s0", 6); a.sll("t1", "s0", 1); a.addu("t0", "t0", "t1"); a.addu("t0", "t0", "s0")
            a.la("s1", STAGE_ROWS); a.addu("s1", "s1", "t0")
            a.label("l"); a.lbu("a0", 0, "s1"); a.addiu("t0", "zero", 0xFF)
            a.beq("a0", "t0", "legacy"); a.addiu("t0", "zero", 0xFE)
            a.beq("a0", "t0", "fin"); a.addiu("t0", "zero", RANDOM_ID)
            a.beq("a0", "t0", "skip"); a.nop()
            a.beq("a0", "zero", "skip"); a.nop()
            a.jal(c_add); a.nop()
            a.label("skip"); a.addiu("s1", "s1", 1)
            a.beq("zero", "zero", "l"); a.nop()
            a.label("fin")
            a.bne("s2", "zero", "legacy"); a.nop()
            a.addiu("s2", "zero", 1)
            a.label("legacy"); a.addiu("s0", "zero", FIRST_LEGACY)
            a.label("ll"); a.slti("t0", "s0", n)
            a.beq("t0", "zero", "rnd"); a.nop()
            a.jal(c_add); a.addu("a0", "s0", "zero")
            a.addiu("s0", "s0", 1)
            a.beq("zero", "zero", "ll"); a.nop()
            a.label("rnd"); a.jal(c_add); a.addiu("a0", "zero", RANDOM_ID)
            a.addiu("t0", "zero", 1)
            a.bne("s2", "t0", "rem"); a.nop()
            a.jal(0x80038160); a.addiu("a0", "zero", 1)
            a.label("rem"); a.la("s1", pl); a.addiu("s0", "zero", 4)
            a.label("r"); a.lhu("a0", 0, "s1"); a.ori("t0", "zero", 0xFFFF)
            a.beq("a0", "t0", "rskip"); a.nop()
            a.beq("a0", "zero", "rskip"); a.nop()
            a.jal(c_remove); a.nop()
            a.label("rskip"); a.addiu("s1", "s1", 2); a.addiu("s0", "s0", -1)
            a.bne("s0", "zero", "r"); a.nop()
            a.addu("v0", "zero", "zero")
            a.lw("ra", 28, "sp"); a.lw("s0", 24, "sp"); a.lw("s1", 20, "sp"); a.lw("s2", 16, "sp")
            a.jr("ra"); a.addiu("sp", "sp", 32)

        c = self._cave(loader)
        self.patches += _hook(self.exe, 0x8001931C, 0x27BDFFD8, 0xAFB40020, c, "phase4: stage song rows (+legacy)")

    # ---------------- select work struct ----------------
    def select_work(self, mod_bytes: int = 0) -> int:
        """`mod_bytes` extra zeroed bytes at the end for the MOD menu (`self.work_mod` = their offset)."""
        n1 = self.n + 1
        off_l = WORK_OLD_SIZE
        off_f = off_l + 4 * n1
        off_g = off_f + 2 * n1
        off_r = off_g + 2 * n1
        size = (off_r + 2 * n1 + 15) & ~15
        self.work_mod = size
        size = (size + mod_bytes + 15) & ~15
        self.off_f, self.off_g = off_f, off_g
        remap = {592: off_l, 860: off_f, 992: off_f + 2 * RANDOM_ID, 994: off_g,
                 1126: off_g + 2 * RANDOM_ID, 1128: off_r}
        from mips_scan import iter_words, s16
        hits = 0
        for ram, w in iter_words(self.exe, 0x8001B000, 0x8001F000):
            op = w >> 26
            if op in (9, 0x20, 0x21, 0x23, 0x24, 0x25, 0x28, 0x29, 0x2B):
                imm = s16(w & 0xFFFF)
                rs = (w >> 21) & 31
                if imm in remap and rs != 0:
                    self.patches.append((ram, w, (w & 0xFFFF0000) | remap[imm],
                                         f"phase4: select work +{imm} -> +{remap[imm]}"))
                    hits += 1
        if hits != 33:
            raise RuntimeError(f"select work: expected 33 array references, found {hits}")
        self.patches.append(_imm_patch(self.exe, 0x8001E6CC, 1536, size, "phase4: select work malloc size"))
        self.patches.append(_imm_patch(self.exe, 0x8001E6D4, 1536, size, "phase4: select work memset size"))
        return size

    # ---------------- RECORDS > MUSIC HIGH SCORE ----------------
    def records_list(self) -> int:
        """The records screen lists played songs by scanning ids 4..65 (0x800486A0 `slti 66`) into a u32
        list at +0x3C of its 1,132 B work struct ([0x800B1E28], malloc 0x8004A094). Scan every id and
        move the list to the struct end (all 8 list references use the immediate 60)."""
        old = 1132
        size = old + 4 * self.n
        self.patches.append(_imm_patch(self.exe, 0x8004A094, old, size, "phase4: records work malloc size"))
        self.patches.append(_imm_patch(self.exe, 0x8004A0A8, old, size, "phase4: records work memset size"))
        self.patches.append(_imm_patch(self.exe, 0x800486A0, 66, self.n, "phase4: records list scans every id"))
        for ram in (0x80048588, 0x80048688, 0x800486E4, 0x80048718, 0x800491B8, 0x80049264, 0x800496A8,
                    0x800498B4):
            self.patches.append(_imm_patch(self.exe, ram, 60, old, "phase4: records list +0x3C -> struct end"))
        return size

    def records_panel(self, rank_tbl: int, tag_frame0: int) -> None:
        """RECORDS top panel = category logo (bank 2, 0x800524E0 via 0x800487C0) + title banner (bank 13,
        song +0x20, set by 0x80057D1C at 0x800492D8). Legacy ids have no banner (empty frame): show the
        version tag frame (`tag_frame0 + rank_tbl[id]`, bank 2) as the logo and the title text frame
        (0x800524BC, bank 2) in the banner slot."""
        def logo(a):  # replaces jal 0x800524E0 (a0 = id)
            a.slti("t0", "a0", FIRST_LEGACY)
            a.beq("t0", "zero", "leg"); a.nop()
            a.j(0x800524E0); a.nop()
            a.label("leg")
            a.addiu("sp", "sp", -24); a.sw("ra", 20, "sp"); a.sw("a0", 16, "sp")
            a.jal(self.c_ensure); a.nop()
            a.lw("a0", 16, "sp"); a.la("t1", rank_tbl); a.addu("t1", "t1", "a0"); a.lbu("t1", 0, "t1")
            a.lw("ra", 20, "sp")
            a.addiu("v0", "t1", tag_frame0)
            a.jr("ra"); a.addiu("sp", "sp", 24)

        def banner(a):  # replaces jal 0x80057D1C (a0 = obj, a1 = 13, a2 = banner frame); s3 = id
            a.slti("t0", "s3", FIRST_LEGACY)
            a.bne("t0", "zero", "orig"); a.nop()
            a.addiu("sp", "sp", -24); a.sw("ra", 20, "sp"); a.sw("a0", 16, "sp")
            a.jal(0x800524BC); a.addu("a0", "s3", "zero")
            a.lw("a0", 16, "sp"); a.lw("ra", 20, "sp"); a.addiu("sp", "sp", 24)
            a.addiu("a1", "zero", 2); a.andi("a2", "v0", 0xFFFF)
            a.label("orig")
            a.j(0x80057D1C); a.nop()

        self.patches.append((0x800487C0, jal_word(0x800524E0), jal_word(self._cave(logo)),
                             "phase4: records logo -> version tag (legacy)"))
        self.patches.append((0x800492D8, jal_word(0x80057D1C), jal_word(self._cave(banner)),
                             "phase4: records banner -> title text (legacy)"))

        def banner_pos(a):  # replaces jal 0x800522C0 at 0x8004930C; a3 = banner object (x/y just set)
            a.slti("t0", "s3", FIRST_LEGACY)
            a.bne("t0", "zero", "orig"); a.nop()
            a.addiu("t1", "zero", RECORDS_TITLE_X); a.sh("t1", 32, "a3")
            a.lh("t1", 34, "a3"); a.nop(); a.addiu("t1", "t1", RECORDS_TITLE_DY); a.sh("t1", 34, "a3")
            a.label("orig")
            a.j(0x800522C0); a.nop()

        self.patches.append((0x8004930C, jal_word(0x800522C0), jal_word(self._cave(banner_pos)),
                             "phase4: records title text under the version tag (legacy)"))

    # ---------------- difficulty mask ----------------
    def diff_mask(self) -> None:
        """Per-song difficulty mask (select work +860[id], bit0 N / bit1 H / bit2 A). Vanilla stores 3
        (N and H always present) and ORs 4 when 0x8001EF34 finds an ANOTHER chart. The difficulty
        switch 0x8001C64C only moves songs whose bit is set, so a song without HARD stays on NORMAL
        and its HARD icon is hidden. Replaces `jal 0x8001EF34` at 0x8001E610: its delay slot has just
        stored 3 at v0 + 860 (v0 = work + 2 * id, a0 = id); the cave rewrites the mask from the chart
        slots (chart index -1 = empty) and returns 0x8001EF34's result. No stack, no calls.

        Initial difficulty: the select work was just zeroed (+994[id] = 0 = NORMAL) and right after
        this pass 0x8001E79C.. calls 0x8001C64C(d) for d = 0..current, which only moves songs having d.
        A song without NORMAL (HARD / ANOTHER only) is preset here to its lowest difficulty, so it
        never stays on an empty slot."""
        off_f, off_g = self.off_f, self.off_g
        chart0 = self.song_base + 0x3E  # 1P_N chart index (+42 per side, +14 per diff)

        def cave(a):
            a.addiu("t0", "zero", RANDOM_ID)
            a.beq("a0", "t0", "rnd"); a.nop()
            a.lui("t1", 0x800A); a.lw("t1", 7304, "t1"); a.nop()   # side (1 single / 2 battle), as 0x8001EF34
            a.addiu("t1", "t1", -1)
            a.sll("t2", "a0", 7); a.sll("t3", "a0", 3); a.addu("t2", "t2", "t3")   # id * 136
            a.sll("t3", "t1", 5); a.sll("t4", "t1", 3); a.addu("t3", "t3", "t4")
            a.sll("t4", "t1", 1); a.addu("t3", "t3", "t4"); a.addu("t2", "t2", "t3")  # + side * 42
            a.la("t3", chart0); a.addu("t2", "t2", "t3")
            a.lh("t3", 0, "t2"); a.lh("t4", 14, "t2"); a.lh("t5", 28, "t2")
            a.addiu("t6", "zero", -1); a.addu("t7", "zero", "zero")
            a.beq("t3", "t6", "n1"); a.nop()
            a.ori("t7", "t7", 1)
            a.label("n1")
            a.beq("t4", "t6", "n2"); a.nop()
            a.ori("t7", "t7", 2)
            a.label("n2")
            a.beq("t5", "t6", "n3"); a.nop()
            a.ori("t7", "t7", 4)
            a.label("n3")
            a.bne("t7", "zero", "st"); a.nop()
            a.ori("t7", "t7", 1)   # never leave a song with no bit (vanilla value had N)
            a.label("st")
            a.sh("t7", off_f, "v0")
            a.andi("t0", "t7", 1)
            a.bne("t0", "zero", "ret"); a.nop()       # has NORMAL: keep 0
            a.andi("t0", "t7", 2)
            a.bne("t0", "zero", "set"); a.addiu("t1", "zero", 1)   # lowest = HARD
            a.addiu("t1", "zero", 2)                  # ANOTHER only
            a.label("set")
            a.sh("t1", off_g, "v0")
            a.label("ret")
            a.xor("v0", "t5", "t6")
            a.jr("ra"); a.sltu("v0", "zero", "v0")   # ANOTHER present (as 0x8001EF34)
            a.label("rnd"); a.jr("ra"); a.addu("v0", "zero", "zero")

        self.patches.append(_word_patch(self.exe, 0x8001E610, jal_word(0x8001EF34), jal_word(self._cave(cave)),
                                        "phase4: difficulty mask from chart slots (N/H)"))

    # ---------------- RANDOM pool / availability ----------------
    def random_pool(self) -> None:
        self.patches.append(_imm_patch(self.exe, 0x8001EBCC, 66, self.n, "phase4: RANDOM pool loop 4..N-1"))

        def avail(a):
            a.addiu("t0", "zero", RANDOM_ID)
            a.beq("a0", "t0", "zero_"); a.nop()
            a.addiu("sp", "sp", -24)
            a.j(0x8001EA08); a.sw("s0", 16, "sp")
            a.label("zero_"); a.jr("ra"); a.addiu("v0", "zero", 0)

        c = self._cave(avail)
        self.patches += _hook(self.exe, 0x8001EA00, 0x27BDFFE8, 0xAFB00010, c, "phase4: song available (66 -> 0)")

    # ---------------- score table ----------------
    def score_table(self) -> int:
        """Legacy ids are rewritten so the vanilla address formula
        `TB + side*2268 + diff*756 + id*12 - 48` lands in an EXT side table [2][3][n_leg] x 12 B."""
        n_leg = self.n - FIRST_LEGACY
        while (self.ext.base + len(self.ext.data) + (-len(self.ext.data) % 4) - SCORE_TABLE) % 12:
            self.ext.alloc(b"\0\0\0\0", 4)
        tb = self.ext.alloc(b"\0" * (2 * 3 * n_leg * 12), 4)
        assert (tb - SCORE_TABLE) % 12 == 0
        c = (tb - SCORE_TABLE) // 12
        k0 = c - (FIRST_LEGACY - 4)        # id' = c + (id - 67) + 4 + side*(3*n_leg - 189) + diff*(n_leg - 63)
        k_side = 3 * n_leg - 189
        k_diff = n_leg - 63
        funcs = [  # (entry, song reg, diff reg, side: reg name or 'stack')
            (0x800525D4, "a0", "a1", "a2"), (0x8005263C, "a0", "a1", "a2"), (0x80052690, "a0", "a1", "a2"),
            (0x80052720, "a0", "a1", "a2"), (0x800527C0, "a0", "a1", "a2"), (0x8005281C, "a0", "a1", "a2"),
            (0x80052B4C, "a0", "a1", "a2"), (0x80052870, "a1", "a2", "stack"),
        ]
        for f, sr, dr, side in funcs:
            w0, w1 = word_at(self.exe, f), word_at(self.exe, f + 4)

            def cave(a, f=f, sr=sr, dr=dr, side=side, w0=w0, w1=w1):
                a.slti("t0", sr, FIRST_LEGACY)
                a.bne("t0", "zero", "orig"); a.nop()
                a.li("t1", k0); a.addu(sr, sr, "t1")
                if side == "stack":
                    a.lw("t3", 16, "sp"); a.nop(); a.sra("t3", "t3", 1); a.andi("t3", "t3", 1)
                else:
                    a.addu("t3", side, "zero")
                a.beq("t3", "zero", "d"); a.nop()
                a.li("t1", k_side); a.addu(sr, sr, "t1")
                a.label("d"); a.addu("t2", dr, "zero")
                a.label("dl"); a.beq("t2", "zero", "orig"); a.nop()
                a.addiu(sr, sr, k_diff); a.addiu("t2", "t2", -1)
                a.beq("zero", "zero", "dl"); a.nop()
                a.label("orig"); a.word(w0)
                a.j(f + 8); a.word(w1)

            cv = self._cave(cave)
            self.patches += _hook(self.exe, f, w0, w1, cv, f"phase4: score accessor 0x{f:08X} (legacy -> EXT)")
        return tb

    # ---------------- misc bounds ----------------
    def misc(self) -> None:
        e = self.exe

        def bit_test(a):
            a.slti("t0", "a0", FIRST_LEGACY)
            a.bne("t0", "zero", "orig"); a.nop()
            a.jr("ra"); a.addiu("v0", "zero", 0)
            a.label("orig"); a.lui("a1", 0x800B)
            a.j(0x80035654); a.addiu("a1", "a1", -27088)

        def bit_set(a):
            a.slti("t0", "a0", FIRST_LEGACY)
            a.bne("t0", "zero", "orig"); a.nop()
            a.jr("ra"); a.nop()
            a.label("orig"); a.addu("a3", "a0", "zero")
            a.j(0x800355F0); a.lui("v0", 0x800B)

        self.patches += _hook(e, 0x8003564C, 0x3C05800B, 0x24A59630, self._cave(bit_test), "phase4: played-bit test")
        self.patches += _hook(e, 0x800355E8, 0x00803821, 0x3C02800B, self._cave(bit_set), "phase4: played-bit set")
        self.patches.append(_imm_patch(e, 0x8004EA8C, 67, self.n, "phase4: song id valid < N"))
        self.patches.append(_imm_patch(e, 0x80037458, 66, self.n, "phase4: mode-2 list loop 4..N-1"))
        self.patches.append(_word_patch(e, 0x80037474, 0x0C013C04, NOP, "phase4: mode-2 list (66 added in loop)"))

    # ---------------- memory card save ----------------
    def card_save(self, tbl: int, tbl_len: int, stage: int = 3, extra: tuple[int, int] | None = None) -> dict:
        """Append the legacy score table to the memory card save.

        Vanilla file: [512 B header][u32 crc(header)][u32 crc(data)][10600 B from 0x800A9630], written as
        11136 B into a malloc(0x6000) buffer; libmcrd sizes the file as (size + 8191) >> 13 blocks. New file:
        + [u32 crc32(legacy)][legacy table] at buffer +11120, 0x8000 buffer, 4 blocks. Own file name, so a
        vanilla 6th save on the same card is never touched; the load copies the legacy part back only when
        its CRC matches (the vanilla load ignores its own CRCs).
        `extra` = (addr, n): n bytes (MOD settings) saved behind the table as [u32 SAVE_EXTRA_MAGIC][n B];
        loaded back only when the magic is there (older saves keep their scores, settings stay default)."""
        e = self.exe
        memcpy, crc = 0x80059A1C, 0x8001BB7C
        assert tbl_len < 0x8000
        off = SAVE_DATA_LEN + 4  # legacy table offset from buffer+520
        x_addr, x_n = extra if extra else (0, 0)
        size = 520 + off + tbl_len + (4 + x_n if x_n else 0)
        size += -size % 128
        if size > 0x7FFF or size > SAVE_BUF_SIZE:
            raise RuntimeError(f"save size {size} does not fit")

        # The buffer is a fixed EXT area instead of malloc(0x6000): writing past the vanilla 0x6000 into a
        # heap block crashed the autosave on hardware (29/30_P4_SAVE*), so nothing here touches the heap.
        buf = self.ext.alloc(b"\0" * SAVE_BUF_SIZE, 4)
        legacy = buf + 520 + off
        sum_at = buf + 520 + SAVE_DATA_LEN
        x_at = legacy + tbl_len
        assert x_at % 4 == 0

        def extra_copy(a, to_buf):  # t2..t5 only (t9 holds the return address)
            a.la("t2", x_at + 4); a.la("t3", x_addr); a.li("t4", x_n)
            a.label("xl" if to_buf else "xr")
            src, dst = ("t3", "t2") if to_buf else ("t2", "t3")
            a.lbu("t5", 0, src); a.addiu("t4", "t4", -1)
            a.sb("t5", 0, dst); a.addiu("t2", "t2", 1)
            a.bne("t4", "zero", "xl" if to_buf else "xr"); a.addiu("t3", "t3", 1)

        def alloc(a):  # replaces malloc(0x6000)
            a.lui("v0", hi_lo(buf)[0]); a.jr("ra"); a.addiu("v0", "v0", hi_lo(buf)[1])

        # Stackless: the return address lives in t9 (memcpy uses v0-v1/a0-a3, the CRC also t0-t1). A
        # 24-byte stack frame here crashed the autosave (stage 1/2 builds without these caves were fine) --
        # the card code seems to run on a nearly full stack, so these use none at all.
        def save(a):  # replaces memcpy(buf+520, 0x800A9630, 10600)
            a.move("t9", "ra")
            a.jal(memcpy); a.nop()
            a.la("a0", legacy); a.la("a1", tbl); a.jal(memcpy); a.li("a2", tbl_len)
            a.la("a0", tbl); a.jal(crc); a.li("a1", tbl_len)
            a.la("t0", sum_at); a.sw("v0", 0, "t0")
            if x_n:
                a.la("t2", x_at); a.li("t3", SAVE_EXTRA_MAGIC); a.sw("t3", 0, "t2")
                extra_copy(a, True)
            a.jr("t9"); a.nop()

        def load(a):  # replaces memcpy(0x800A9630, buf+520, 10600)
            a.move("t9", "ra")
            a.jal(memcpy); a.nop()
            a.la("a0", legacy); a.jal(crc); a.li("a1", tbl_len)
            a.la("t0", sum_at); a.lw("t0", 0, "t0"); a.nop()
            a.bne("v0", "t0", "skip"); a.nop()
            a.la("a0", tbl); a.la("a1", legacy); a.jal(memcpy); a.li("a2", tbl_len)
            a.label("skip")
            if x_n:
                a.la("t2", x_at); a.lw("t2", 0, "t2"); a.li("t3", SAVE_EXTRA_MAGIC)
                a.bne("t2", "t3", "nox"); a.nop()
                extra_copy(a, False)
                a.label("nox")
            a.jr("t9"); a.nop()

        blocks = (size + 8191) >> 13
        name = SAVE_NAME.encode("ascii")
        title = SAVE_TITLE.encode("shift_jis")
        assert len(name) <= 21 and len(title) <= 63
        assert e[0x8007643F - 0x80010000 + 0x800] == 2, "save header block count"
        # Diagnostic stages (bisecting the autosave crash): 1 = name/title only, 2 = + 4-block file / size /
        # static buffer (legacy part left zero), 3 = + the legacy save/load caves.
        self.data_writes += [(SAVE_NAME_RAM, name.ljust(22, b"\0")), (SAVE_TITLE_RAM, title.ljust(64, b"\0"))]
        if stage < 2:
            return {"save_stage": stage, "save_name": SAVE_NAME}
        self.data_writes.append((0x8007643F, bytes([blocks])))
        self.patches += [
            # The file is created with a FIXED block count (vanilla 2: 11136 B); writing 28288 B into a
            # 2-block file crashed the autosave (29..31_P4_SAVE*).
            _word_patch(e, 0x8001AB44, 0x24060002, 0x24060000 | blocks, "phase4 save: create file with N blocks"),
            _word_patch(e, 0x8001A5F0, jal_word(0x8005FC54), jal_word(self._cave(alloc)),
                        "phase4 save: static EXT buffer instead of malloc(0x6000)"),
            _word_patch(e, 0x8001A800, jal_word(0x800608B4), NOP, "phase4 save: (no free for the static buffer)"),
            _word_patch(e, 0x8001A610, 0x24056000, 0x34050000 | SAVE_BUF_SIZE, "phase4 save: clear buffer"),
            _word_patch(e, 0x8001A718, 0x24022B80, 0x24020000 | size, "phase4 save: file size (blocks follow)"),
        ]
        if stage < 3:
            return {"save_stage": stage, "save_buf": buf, "save_size": size, "save_blocks": blocks,
                    "save_name": SAVE_NAME}
        self.patches += [
            _word_patch(e, 0x8001A774, jal_word(memcpy), jal_word(self._cave(save)), "phase4 save: + legacy scores"),
            _word_patch(e, 0x8001A5B8, jal_word(memcpy), jal_word(self._cave(load)), "phase4 load: + legacy scores"),
        ]
        return {"save_stage": stage, "save_buf": buf, "save_size": size, "save_blocks": blocks, "save_name": SAVE_NAME,
                "save_extra": x_at if x_n else None}

    # ---------------- version sort ----------------
    def version_sort(self, ranks: bytes) -> int:
        """Sort mode 2 (0x80076684 == 2, comparator 0x8001C478) groups by song +0x0C (0 6th / 1 CORE /
        2 CS) via getter 0x8005239C. Its two calls get a rank table (u8 per song id) instead, so each
        legacy disc forms its own group; +0x0C itself stays (it also picks default BGAs)."""
        assert len(ranks) == self.n
        tbl = self.ext.alloc(ranks, 4)
        hi, lo = hi_lo(tbl)

        def key(a):
            a.lui("v0", hi)
            a.addu("v0", "v0", "a0")
            a.jr("ra")
            a.lbu("v0", lo, "v0")

        cave = self._cave(key)
        for ram in (0x8001C4BC, 0x8001C4C8):
            self.patches.append(_word_patch(self.exe, ram, 0x0C0148E7, jal_word(cave),
                                            "phase4: version sort key (rank table)"))
        return tbl

    # ---------------- run-time labels ----------------
    def labels(self, bank2, params: dict[str, tuple[int, int, int, int]], artist_ptrs: list[int],
               extra_slots: int = 0, extra_rec: int = 256) -> None:
        """Hook the 4 bank-2 label getters. Legacy ids build their glyph frame on demand into an LRU
        slot (per group) whose virtual frame number is fixed: n_orig + global slot index.

        `params[group] = (clut, y, right_aligned, xref)`; `artist_ptrs[id - 67]` = ASCII pointer.
        `extra_slots` fixed frames (EXT records of `extra_rec` B) follow the label slots for the MOD
        menu: frame numbers `self.extra_frame0 ..`, records `self.extra_bufs`.
        """
        n_orig = len(bank2.offsets)
        adv = bytes((6 if c == 32 else bank2.adv.get(chr(c), 9)) for c in range(32, 128))
        adv_tab = self.ext.alloc(adv, 4)
        art_tab = self.ext.alloc(struct.pack(f"<{len(artist_ptrs)}I", *artist_ptrs), 4)
        counter = self.bss.alloc(4)
        groups = []
        gi = 0
        for name, fields, nslot, _maxc, src in LABEL_GROUPS:
            keys = self.bss.alloc(2 * nslot)
            stamps = self.bss.alloc(4 * nslot)
            bufs = self.bss.alloc(LABEL_REC * nslot, 4)
            clut, y, right, xref = params[name]
            prm = self.ext.alloc(struct.pack("<4h", clut, y, right, xref), 4)
            groups.append((name, fields, nslot, src, keys, stamps, bufs, prm, gi))
            gi += nslot
        slot_abs = [g[6] + LABEL_REC * k for g in groups for k in range(g[2])]
        self.extra_frame0 = n_orig + gi
        self.extra_bufs = [self.ext.alloc(b"\0" * extra_rec, 4) for _ in range(extra_slots)]
        slot_abs += self.extra_bufs
        n_virt = gi + extra_slots
        tbl = self.ext.alloc(struct.pack(f"<{n_orig}I", *bank2.offsets) + b"\0" * (4 * n_virt), 4)
        abs_tbl = self.ext.alloc(struct.pack(f"<{n_virt}I", *slot_abs), 4)

        def ensure(a):
            a.la("t0", BANK2_DESC)
            a.lw("t1", 40, "t0"); a.nop()
            a.beq("t1", "zero", "ret"); a.nop()
            a.la("t2", tbl)
            a.beq("t1", "t2", "ret"); a.nop()
            a.lw("t3", 36, "t0")
            a.la("t4", abs_tbl)
            a.la("t5", tbl + 4 * n_orig)
            a.li("t6", n_virt)
            a.label("l"); a.beq("t6", "zero", "set"); a.nop()
            a.lw("t7", 0, "t4"); a.nop()
            a.subu("t7", "t7", "t3"); a.sw("t7", 0, "t5")
            a.addiu("t4", "t4", 4); a.addiu("t5", "t5", 4); a.addiu("t6", "t6", -1)
            a.beq("zero", "zero", "l"); a.nop()
            a.label("set"); a.sw("t2", 40, "t0")
            a.label("ret"); a.jr("ra"); a.nop()

        def build(a):  # a1 = ASCII, a2 = record, a3 = params (clut, y, right, xref)
            a.la("t9", adv_tab - 32)
            a.addu("t0", "a1", "zero"); a.addu("t1", "zero", "zero")
            a.label("w"); a.lbu("t2", 0, "t0"); a.nop()
            a.beq("t2", "zero", "wend"); a.addiu("t0", "t0", 1)
            a.addu("t3", "t9", "t2"); a.lbu("t3", 0, "t3"); a.nop()
            a.addu("t1", "t1", "t3")
            a.beq("zero", "zero", "w"); a.nop()
            a.label("wend"); a.lh("t4", 6, "a3"); a.lh("t5", 4, "a3"); a.nop()
            a.beq("t5", "zero", "left"); a.nop()
            a.subu("t4", "t4", "t1")
            a.label("left"); a.lbu("t6", 0, "a3"); a.lh("t7", 2, "a3")
            a.addiu("t8", "a2", 8); a.addu("t0", "a1", "zero"); a.addu("t1", "zero", "zero")
            a.label("p"); a.lbu("t2", 0, "t0"); a.nop()
            a.beq("t2", "zero", "pend"); a.addiu("t0", "t0", 1)
            a.addiu("t3", "zero", 32)
            a.beq("t2", "t3", "padv"); a.nop()
            a.sra("t3", "t2", 4); a.addiu("t3", "t3", -2); a.sll("t3", "t3", 5)
            a.andi("t5", "t2", 15); a.addu("t3", "t3", "t5")
            a.sb("zero", 0, "t8"); a.sb("t3", 1, "t8"); a.sb("t6", 2, "t8"); a.sb("zero", 3, "t8")
            a.addiu("t5", "zero", 8); a.sb("t5", 4, "t8"); a.addiu("t5", "zero", 16); a.sb("t5", 5, "t8")
            a.andi("t5", "t3", 31); a.sll("t5", "t5", 3); a.sb("t5", 6, "t8")
            a.sra("t5", "t3", 5); a.sll("t5", "t5", 4); a.sb("t5", 7, "t8")
            a.sh("t4", 8, "t8"); a.sh("t7", 10, "t8")
            a.addiu("t8", "t8", 12); a.addiu("t1", "t1", 1)
            a.label("padv"); a.addu("t3", "t9", "t2"); a.lbu("t3", 0, "t3"); a.nop()
            a.addu("t4", "t4", "t3")
            a.beq("zero", "zero", "p"); a.nop()
            a.label("pend"); a.sw("t1", 0, "a2"); a.sw("zero", 4, "a2")
            a.jr("ra"); a.nop()

        c_ensure = self._cave(ensure)
        c_build = self._cave(build)
        self.c_ensure, self.c_build = c_ensure, c_build
        song_base = self.song_base
        hooks = {}
        for name, fields, nslot, src, keys, stamps, bufs, prm, gbase in groups:
            for field in fields:
                def getter(a, field=field, nslot=nslot, src=src, keys=keys, stamps=stamps, bufs=bufs, prm=prm,
                           gbase=gbase):
                    a.la("v1", song_base)
                    a.sll("v0", "a0", 4); a.addu("v0", "v0", "a0"); a.sll("v0", "v0", 3); a.addu("v1", "v1", "v0")
                    a.lh("v0", field, "v1")
                    a.slti("t0", "a0", FIRST_LEGACY)
                    a.beq("t0", "zero", "leg"); a.nop()
                    a.jr("ra"); a.nop()
                    a.label("leg")
                    a.addiu("sp", "sp", -40); a.sw("ra", 36, "sp"); a.sw("s0", 32, "sp"); a.sw("s1", 28, "sp")
                    a.sw("s3", 24, "sp")
                    a.addu("s0", "a0", "zero"); a.addu("s3", "v1", "zero")
                    a.jal(c_ensure); a.nop()
                    a.la("t0", keys); a.la("t4", stamps)
                    a.addu("t1", "zero", "zero"); a.addiu("t2", "zero", 0); a.addiu("t3", "zero", -1)
                    a.label("s"); a.lhu("t5", 0, "t0"); a.lw("t6", 0, "t4"); a.nop()
                    a.beq("t5", "s0", "hit"); a.nop()
                    a.sltu("t7", "t6", "t3")
                    a.beq("t7", "zero", "nx"); a.nop()
                    a.addu("t3", "t6", "zero"); a.addu("t2", "t1", "zero")
                    a.label("nx"); a.addiu("t0", "t0", 2); a.addiu("t4", "t4", 4); a.addiu("t1", "t1", 1)
                    a.slti("t7", "t1", nslot)
                    a.bne("t7", "zero", "s"); a.nop()
                    # miss: rebuild victim slot t2
                    a.addu("s1", "t2", "zero")
                    a.la("t0", keys); a.sll("t1", "s1", 1); a.addu("t0", "t0", "t1"); a.sh("s0", 0, "t0")
                    if src is None:
                        a.la("t0", art_tab - 4 * FIRST_LEGACY); a.sll("t1", "s0", 2); a.addu("t0", "t0", "t1")
                        a.lw("a1", 0, "t0")
                    else:
                        a.lw("a1", src, "s3")
                    a.la("a2", bufs); a.sll("t1", "s1", 9); a.addu("a2", "a2", "t1")
                    a.la("a3", prm)
                    a.jal(c_build); a.nop()
                    a.beq("zero", "zero", "stamp"); a.nop()
                    a.label("hit"); a.addu("s1", "t1", "zero")
                    a.label("stamp")
                    a.la("t0", counter); a.lw("t1", 0, "t0"); a.nop()
                    a.addiu("t1", "t1", 1); a.sw("t1", 0, "t0")
                    a.la("t4", stamps); a.sll("t5", "s1", 2); a.addu("t4", "t4", "t5"); a.sw("t1", 0, "t4")
                    a.addiu("v0", "s1", n_orig + gbase)
                    a.lw("ra", 36, "sp"); a.lw("s0", 32, "sp"); a.lw("s1", 28, "sp"); a.lw("s3", 24, "sp")
                    a.jr("ra"); a.addiu("sp", "sp", 40)

                hooks[field] = self._cave(getter)
        for field, cave in hooks.items():
            g = LABEL_GETTERS[field]
            van = word_at(self.exe, g)
            self.patches = [p for p in self.patches if p[0] != g]
            self.patches.append((g, van, J(cave), f"phase4: label getter +0x{field:02X} -> run-time frames"))
        self.label_info = {"n_orig": n_orig, "slots": gi, "tbl": tbl}
