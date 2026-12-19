#!/usr/bin/env python3
"""Phase 4 MOD menu for SLPM_870.12 (select screen, opened with SELECT after the OPTION panel).

Vanilla select flow (select work = [0x800AC418], state = work+0x200, jump table 0x80010550):
  SELECT cycles work+0x228 (0..2); on 2 it enters state 6 (OPTION panel, handler 0x8001DB54).
  In state 6, SELECT sets s0 = 1 (0x8001DC98) and the exit path at 0x8001DD24 hides the panel
  (0x8001D754) and steps work+0x228 back to 0.
Input fields of the select work: +4 trigger / +8 repeat (raw pad, libetc layout: 0x1000 up,
0x4000 down, 0x100 SELECT, 0x800 START), +0x0C decide, +0x10 back.

MOD flow (START toggles OPTION <-> MOD inside state 6; START is unused there):
  * state 6 jump-table entry -> state cave: OPTION page + START -> hide OPTION, open the MOD page;
    MOD page open -> MOD input (up/down cursor, decide / back = value +1 / -1, START = close it and
    let state 6 redraw OPTION (0x8001D5E8 every frame), SELECT = close everything via the exit path).
  * 0x8001DD24 `jal 0x8001D754` -> exit cave: closes the MOD page first when it is open.
Text rows are sprite-bank-2 frames built at run time by the label builder (phase4_songs.labels,
extra slots); the OPTION panel box object (work+204, rect: +0x20 x, +0x22 y, +0x28 w, +0x2A h) is
reused as the background.

Settings live in BSS (zeroed at boot, value 0 = default) -- `self.mod_settings`; the menu itself
does not change the game yet (each item gets wired separately).
"""

from __future__ import annotations

import struct

from mips_asm import Asm, jal_word
from phase4_selbgm import VALUES as SELBGM_VALUES

WORK_PTR = 0x800AC418
SPR_NEW = 0x80057D70      # (bank, frame) -> sprite object (0 when the pool is full)
HIDE_OPTION = 0x8001D754  # hides the OPTION box / title / rows
SE = 0x8005B350           # sound effect (a0 = id)
STATE6 = 0x8001DB54
STATE_TABLE = 0x80010550
TAIL = 0x8001DE60
EXIT_CALL = 0x8001DD24
SEL_S0 = 0x8001DC98
OPT_BOX = 204
BOX = (12, 73, 207, 80)   # vanilla OPTION box x, y, w, h
PRIO = 33                 # same draw priority as the OPTION rows
ROW_H = 16
SE_MOVE, SE_VALUE, SE_SELECT = 137, 140, 139
DIM, LIT = (72, 72, 72), (160, 150, 24)  # row tint: other rows grey, cursor row yellow


HISPEED_STEPS = [f"x{1 + i / 4:.2f}" for i in range(1, 29)]  # x1.25 .. x8.00 (speed value 16 + 4 i)
GAUGES = ["OFF", "A-EASY", "EASY", "HARD", "EX-HARD", "HAZARD"]
COVER_PCT = list(range(5, 95, 5))  # SUDDEN+ / HIDDEN+ cover, % of the 208 px lane (no % glyph)


PAGES = ["MOD MENU", "UI CUSTOMIZE"]  # START cycles OPTION -> each page -> OPTION
MAX_ROWS = 8  # rows per page that fit above the OPTION box (the box grows upwards to y = 1)


def mod_rows(disc_tags: dict[str, str], selbgm_values: list[str] = SELBGM_VALUES) -> list[tuple[str, list[str], str, int]]:
    """(label, values, key, page); value index 0 is the default (BSS starts zeroed). The settings are
    saved in this order (memory card), so new rows go at the end; a page is a contiguous run."""
    return [
        ("VERSION", ["ALL", *disc_tags.values(), "6th&CORE"], "version", 0),
        ("UNLOCK ALL", ["OFF", "ON"], "unlock", 0),
        ("RANDOM", ["OFF", "MIRROR", "RANDOM", "R-RANDOM", "S-RANDOM"], "random", 0),
        ("HI-SPEED", ["OFF", *HISPEED_STEPS], "hispeed", 0),
        ("GAUGE", GAUGES, "gauge", 0),
        ("SUDDEN+", ["OFF", *map(str, COVER_PCT)], "sudden", 0),
        ("HIDDEN+", ["OFF", *map(str, COVER_PCT)], "hidden", 0),
        ("SELECT BGM", selbgm_values, "selbgm", 1),
    ]


def page_ranges(rows) -> list[tuple[int, int]]:
    """(first row, row count) per page."""
    out = []
    for p in range(len(PAGES)):
        idx = [i for i, r in enumerate(rows) if r[3] == p]
        assert idx and idx == list(range(idx[0], idx[-1] + 1)), f"page {p} rows must be contiguous"
        assert len(idx) <= MAX_ROWS, f"page {p}: {len(idx)} rows > {MAX_ROWS}"
        out.append((idx[0], len(idx)))
    return out


def n_slots(rows) -> int:
    return 1 + 2 * max(n for _, n in page_ranges(rows))


def work_bytes(rows) -> int:
    return 4 + 4 * n_slots(rows)


def alloc_mod_settings(p4, rows) -> None:
    """BSS: settings (one byte per row, saved), a cursor per page, the current page, then the VERSION /
    UNLOCK ALL / SELECT BGM values seen when the menu opened -- before anything that reads them is built."""
    n, np_ = len(rows), len(PAGES)
    base = p4.bss.alloc(n + np_ + 6, 1)
    p4.mod_settings_base = base
    p4.mod_setting = {r[2]: base + i for i, r in enumerate(rows)}
    p4.mod_cursors = base + n
    p4.mod_page = base + n + np_
    p4.mod_snapshot = base + n + np_ + 1


def build_mod_menu(p4, rows, clut: int) -> dict:
    """Needs alloc_mod_settings, p4.select_work(work_bytes(rows)) and p4.labels(..., extra_slots=n_slots(rows)).
    Closing the menu calls `p4.mod_on_close` (if set) after hiding it."""
    ext = p4.ext
    k_obj = n_slots(rows)
    assert len(p4.extra_bufs) >= k_obj
    rec = p4.extra_bufs[1] - p4.extra_bufs[0]
    assert all(b == p4.extra_bufs[0] + rec * i for i, b in enumerate(p4.extra_bufs[:k_obj]))
    moff = p4.work_mod
    settings = p4.mod_settings_base
    page_b = p4.mod_page
    ranges = page_ranges(rows)
    n_pages = len(PAGES)

    bx, _, bw, _ = BOX
    pagetab = bytearray()
    boxes = []
    for p, (first, n) in enumerate(ranges):
        rowtab = bytearray()
        for label, values, _key, _pg in rows[first:first + n]:
            vptrs = [ext.cstr(v) for v in values]
            vtab = ext.alloc(struct.pack(f"<{len(vptrs)}I", *vptrs), 4)
            rowtab += struct.pack("<3I", ext.cstr(label), vtab, len(values))
        bh = max(BOX[3], ROW_H * (n + 1) + 8)
        by = BOX[1] if bh == BOX[3] else BOX[1] + BOX[3] - bh
        pos = [(bx + 8, by + 4)]
        for i in range(n):
            y = by + 4 + ROW_H * (i + 1)
            pos += [(bx + 8, y), (bx + bw - 8, y)]
        pos += [(0, 0)] * (k_obj - len(pos))
        postab = ext.alloc(b"".join(struct.pack("<2h", x, y) for x, y in pos), 4)
        # page entry: title, rowtab, rows, &settings[first], postab, box y, box h, &cursor
        pagetab += struct.pack("<8I", ext.cstr(PAGES[p]), ext.alloc(bytes(rowtab), 4), n, settings + first,
                               postab, by, bh, p4.mod_cursors + p)
        boxes.append((bx, by, bw, bh))
    pagetab_a = ext.alloc(bytes(pagetab), 4)
    p_left = ext.alloc(struct.pack("<4h", clut, 0, 0, 0), 4)
    p_right = ext.alloc(struct.pack("<4h", clut, 0, 1, 0), 4)
    buf0 = p4.extra_bufs[0]

    def page_entry(a, dst, tmp):
        a.la(tmp, page_b); a.lbu(tmp, 0, tmp); a.la(dst, pagetab_a); a.sll(tmp, tmp, 5); a.addu(dst, dst, tmp)

    def refresh(a):  # rebuild the current page's text frames + row colours
        a.addiu("sp", "sp", -32); a.sw("ra", 28, "sp"); a.sw("s0", 24, "sp"); a.sw("s1", 20, "sp")
        a.sw("s3", 16, "sp"); a.sw("s4", 12, "sp")
        page_entry(a, "s1", "t0")
        a.lw("a1", 0, "s1"); a.la("a2", buf0); a.la("a3", p_left)
        a.jal(p4.c_build); a.nop()
        a.lw("s0", 4, "s1"); a.addu("s3", "zero", "zero"); a.addu("s4", "zero", "zero")
        a.label("row")
        a.lw("a1", 0, "s0"); a.la("a2", buf0 + rec); a.addu("a2", "a2", "s4"); a.la("a3", p_left)
        a.jal(p4.c_build); a.nop()
        a.lw("t0", 12, "s1"); a.nop()
        a.addu("t0", "t0", "s3"); a.lbu("t0", 0, "t0")
        a.lw("t1", 4, "s0")
        a.sll("t0", "t0", 2); a.addu("t1", "t1", "t0"); a.lw("a1", 0, "t1")
        a.la("a2", buf0 + 2 * rec); a.addu("a2", "a2", "s4"); a.la("a3", p_right)
        a.jal(p4.c_build); a.nop()
        # row colour: +0x12 = 0 enables the +0x38.. RGB tint (the OPTION cursor row does the same)
        a.lw("t0", 28, "s1"); a.nop()
        a.lbu("t0", 0, "t0")
        a.addiu("t1", "zero", DIM[0]); a.addiu("t6", "zero", DIM[1]); a.addiu("t7", "zero", DIM[2])
        a.bne("t0", "s3", "col"); a.nop()
        a.addiu("t1", "zero", LIT[0]); a.addiu("t6", "zero", LIT[1]); a.addiu("t7", "zero", LIT[2])
        a.label("col")
        a.la("t2", WORK_PTR); a.lw("t2", 0, "t2"); a.sll("t3", "s3", 3)
        a.addu("t2", "t2", "t3")
        a.lw("t4", moff + 8, "t2"); a.lw("t5", moff + 12, "t2"); a.nop()
        for r, lab in (("t4", "nl"), ("t5", "nv")):
            a.beq(r, "zero", lab); a.nop()
            a.sh("zero", 18, r); a.sb("t1", 56, r); a.sb("t6", 57, r); a.sb("t7", 58, r)
            a.label(lab)
        a.addiu("s0", "s0", 12); a.addiu("s3", "s3", 1); a.addiu("s4", "s4", 2 * rec)
        a.lw("t0", 8, "s1"); a.nop()
        a.slt("t0", "s3", "t0")
        a.bne("t0", "zero", "row"); a.nop()
        a.lw("ra", 28, "sp"); a.lw("s0", 24, "sp"); a.lw("s1", 20, "sp"); a.lw("s3", 16, "sp")
        a.lw("s4", 12, "sp")
        a.jr("ra"); a.addiu("sp", "sp", 32)

    c_refresh = p4._cave(refresh)

    def open_fn(a):  # show the current page (also used to switch pages)
        a.addiu("sp", "sp", -24); a.sw("ra", 20, "sp"); a.sw("s0", 16, "sp"); a.sw("s1", 12, "sp")
        a.la("t0", WORK_PTR); a.lw("s0", 0, "t0"); a.nop()
        a.addiu("t1", "zero", 1); a.sw("t1", moff, "s0")
        a.jal(p4.c_ensure); a.nop()
        a.lw("t1", moff + 4, "s0"); a.nop()
        a.bne("t1", "zero", "made"); a.nop()
        a.addu("s1", "zero", "zero")
        a.label("mk")
        a.addiu("a0", "zero", 2)
        a.jal(SPR_NEW); a.addiu("a1", "s1", p4.extra_frame0)
        a.sll("t0", "s1", 2); a.addu("t0", "t0", "s0"); a.sw("v0", moff + 4, "t0")
        a.beq("v0", "zero", "mkn"); a.nop()
        a.addiu("t1", "zero", PRIO); a.sh("t1", 30, "v0")
        a.label("mkn")
        a.addiu("s1", "s1", 1); a.slti("t0", "s1", k_obj)
        a.bne("t0", "zero", "mk"); a.nop()
        a.label("made")
        a.jal(c_refresh); a.nop()
        page_entry(a, "t6", "t0")
        a.lw("t2", 16, "t6"); a.lw("t7", 8, "t6"); a.nop()
        a.sll("t7", "t7", 1); a.addiu("t7", "t7", 1)  # visible sprites: title + 2 per row
        a.addu("s1", "zero", "zero")
        a.label("pl")
        a.sll("t0", "s1", 2); a.addu("t0", "t0", "s0"); a.lw("t3", moff + 4, "t0")
        a.lh("t4", 0, "t2"); a.lh("t5", 2, "t2")
        a.beq("t3", "zero", "pn"); a.nop()
        a.slt("t8", "s1", "t7")
        a.beq("t8", "zero", "hide"); a.nop()
        a.sh("t4", 32, "t3"); a.sh("t5", 34, "t3"); a.sh("zero", 8, "t3")
        a.beq("zero", "zero", "pn"); a.nop()
        a.label("hide")
        a.addiu("t8", "zero", 1); a.sh("t8", 8, "t3")
        a.label("pn")
        a.addiu("t2", "t2", 4); a.addiu("s1", "s1", 1); a.slti("t0", "s1", k_obj)
        a.bne("t0", "zero", "pl"); a.nop()
        a.lw("t3", OPT_BOX, "s0"); a.nop()
        a.beq("t3", "zero", "nb"); a.nop()
        a.lw("t4", 20, "t6"); a.lw("t5", 24, "t6")
        a.addiu("t8", "zero", bx); a.sh("t8", 32, "t3"); a.sh("t4", 34, "t3")
        a.addiu("t8", "zero", bw); a.sh("t8", 40, "t3"); a.sh("t5", 42, "t3")
        a.sh("zero", 8, "t3")
        a.label("nb")
        a.lw("ra", 20, "sp"); a.lw("s0", 16, "sp"); a.lw("s1", 12, "sp")
        a.jr("ra"); a.addiu("sp", "sp", 24)

    c_open = p4._cave(open_fn)

    def close_fn(a):  # leaf
        a.la("t0", WORK_PTR); a.lw("t0", 0, "t0"); a.nop()
        a.sw("zero", moff, "t0")
        a.addu("t1", "zero", "zero"); a.addu("t2", "t0", "zero")
        a.label("h")
        a.lw("t3", moff + 4, "t2"); a.addiu("t4", "zero", 1)
        a.beq("t3", "zero", "hn"); a.nop()
        a.sh("t4", 8, "t3")
        a.label("hn")
        a.addiu("t2", "t2", 4); a.addiu("t1", "t1", 1); a.slti("t5", "t1", k_obj)
        a.bne("t5", "zero", "h"); a.nop()
        a.lw("t3", OPT_BOX, "t0"); a.nop()
        a.beq("t3", "zero", "nb"); a.nop()
        for off, v in zip((32, 34, 40, 42), BOX):
            a.addiu("t4", "zero", v); a.sh("t4", off, "t3")
        a.label("nb")
        a.jr("ra"); a.nop()

    c_close = p4._cave(close_fn)

    def exit_cave(a):  # replaces `jal 0x8001D754` at 0x8001DD24 (ra = 0x8001DD2C)
        a.la("t0", WORK_PTR); a.lw("t0", 0, "t0"); a.nop()
        a.lw("t1", moff, "t0"); a.nop()
        a.beq("t1", "zero", "orig"); a.nop()
        a.addiu("sp", "sp", -8); a.sw("ra", 0, "sp")
        a.jal(c_close); a.nop()
        if getattr(p4, "mod_on_close", None):
            a.jal(p4.mod_on_close); a.nop()
        a.lw("ra", 0, "sp"); a.addiu("sp", "sp", 8)
        a.label("orig")
        a.j(HIDE_OPTION); a.nop()

    c_exit = p4._cave(exit_cave)

    def state_cave(a):  # select state 6 entry (a0 = work after the first load)
        a.la("t0", WORK_PTR); a.lw("a0", 0, "t0"); a.nop()
        a.lw("t1", moff, "a0"); a.nop()
        a.bne("t1", "zero", "mod"); a.nop()
        # OPTION page: START switches to the first MOD page
        a.lw("t1", 4, "a0"); a.nop()
        a.andi("t1", "t1", 0x800)
        a.bne("t1", "zero", "open"); a.nop()
        a.j(STATE6); a.nop()
        a.label("open")
        a.jal(SE); a.addiu("a0", "zero", SE_SELECT)
        a.jal(HIDE_OPTION); a.nop()
        a.la("t0", page_b); a.sb("zero", 0, "t0")
        a.jal(c_open); a.nop()
        snap = p4.mod_snapshot
        for i, key in enumerate(("version", "unlock", "selbgm")):
            if key in p4.mod_setting:
                a.la("t0", p4.mod_setting[key]); a.lbu("t1", 0, "t0"); a.la("t0", snap + i); a.sb("t1", 0, "t0")
        a.j(TAIL); a.nop()
        a.label("mod")
        a.addiu("sp", "sp", -32); a.sw("ra", 24, "sp"); a.sw("s0", 20, "sp"); a.sw("s1", 16, "sp")
        a.addu("s0", "a0", "zero"); a.addu("s1", "zero", "zero")
        a.lw("t1", 4, "s0"); a.nop()
        a.andi("t1", "t1", 0x100)
        a.beq("t1", "zero", "nosel"); a.nop()
        a.jal(SE); a.addiu("a0", "zero", SE_SELECT)  # SELECT: close everything (vanilla OPTION exit)
        a.lw("ra", 24, "sp"); a.lw("s0", 20, "sp"); a.lw("s1", 16, "sp"); a.addiu("sp", "sp", 32)
        a.j(EXIT_CALL); a.nop()
        a.label("nosel")
        a.lw("t1", 4, "s0"); a.nop()
        a.andi("t1", "t1", 0x800)
        a.beq("t1", "zero", "nostart"); a.nop()
        a.jal(SE); a.addiu("a0", "zero", SE_SELECT)
        a.la("t0", page_b); a.lbu("t1", 0, "t0"); a.nop()
        a.addiu("t1", "t1", 1); a.slti("t2", "t1", n_pages)
        a.beq("t2", "zero", "last"); a.nop()
        a.sb("t1", 0, "t0")  # START: next page
        a.jal(c_open); a.nop()
        a.beq("zero", "zero", "back"); a.nop()
        a.label("last")  # START on the last page: back to the OPTION page (state 6 redraws it)
        a.jal(c_close); a.nop()
        if getattr(p4, "mod_on_close", None):
            a.jal(p4.mod_on_close); a.nop()
        a.label("back")
        a.lw("ra", 24, "sp"); a.lw("s0", 20, "sp"); a.lw("s1", 16, "sp"); a.addiu("sp", "sp", 32)
        a.j(TAIL); a.nop()
        a.label("nostart")
        # a2 = rows, a3 = rowtab, v1 = &settings[first], t2 = &cursor of the current page
        page_entry(a, "t0", "t2")
        a.lw("a2", 8, "t0"); a.lw("a3", 4, "t0"); a.lw("v1", 12, "t0"); a.lw("t2", 28, "t0"); a.nop()
        a.lbu("t3", 0, "t2"); a.lw("t1", 8, "s0"); a.nop()
        a.andi("t4", "t1", 0x1000)
        a.beq("t4", "zero", "nup"); a.nop()
        a.beq("t3", "zero", "uw"); a.nop()
        a.addiu("t3", "t3", -1)
        a.beq("zero", "zero", "ust"); a.nop()
        a.label("uw"); a.addiu("t3", "a2", -1)
        a.label("ust"); a.sb("t3", 0, "t2"); a.addiu("s1", "zero", SE_MOVE)
        a.label("nup")
        a.andi("t4", "t1", 0x4000)
        a.beq("t4", "zero", "ndn"); a.nop()
        a.addiu("t3", "t3", 1); a.slt("t4", "t3", "a2")
        a.bne("t4", "zero", "dst"); a.nop()
        a.addu("t3", "zero", "zero")
        a.label("dst"); a.sb("t3", 0, "t2"); a.addiu("s1", "zero", SE_MOVE)
        a.label("ndn")
        # t5 = &settings[cursor], t6 = value, t7 = count
        a.addu("t5", "v1", "t3"); a.lbu("t6", 0, "t5")
        a.sll("t8", "t3", 2); a.sll("t9", "t3", 3); a.addu("t8", "t8", "t9")
        a.addu("t7", "a3", "t8"); a.lw("t7", 8, "t7")
        a.lw("t1", 12, "s0"); a.nop()
        a.beq("t1", "zero", "nde"); a.nop()
        a.addiu("t6", "t6", 1); a.slt("t8", "t6", "t7")
        a.bne("t8", "zero", "ok1"); a.nop()
        a.addu("t6", "zero", "zero")
        a.label("ok1"); a.sb("t6", 0, "t5"); a.addiu("s1", "zero", SE_VALUE)
        a.beq("zero", "zero", "nbk"); a.nop()
        a.label("nde")
        a.lw("t1", 16, "s0"); a.nop()
        a.beq("t1", "zero", "nbk"); a.nop()
        a.bne("t6", "zero", "dec"); a.nop()
        a.addu("t6", "t7", "zero")
        a.label("dec"); a.addiu("t6", "t6", -1)
        a.sb("t6", 0, "t5"); a.addiu("s1", "zero", SE_VALUE)
        a.label("nbk")
        a.beq("s1", "zero", "done"); a.nop()
        a.jal(SE); a.addu("a0", "s1", "zero")
        a.jal(c_refresh); a.nop()
        a.label("done")
        a.lw("ra", 24, "sp"); a.lw("s0", 20, "sp"); a.lw("s1", 16, "sp"); a.addiu("sp", "sp", 32)
        a.j(TAIL); a.nop()

    c_state = p4._cave(state_cave)

    exe = p4.exe

    def word(ram):
        return struct.unpack_from("<I", exe, ram - 0x80010000 + 0x800)[0]

    patches = [
        (EXIT_CALL, jal_word(HIDE_OPTION), jal_word(c_exit), "mod: OPTION exit -> open / close MOD page"),
        (STATE_TABLE + 4 * 6, STATE6, c_state, "mod: select state 6 -> MOD pages / OPTION"),
    ]
    for ram, van, _new, note in patches:
        if word(ram) != van:
            raise RuntimeError(f"{note}: 0x{ram:08X} = 0x{word(ram):08X}, expected 0x{van:08X}")
    p4.patches += patches
    return {"mod_settings": settings, "mod_cursors": p4.mod_cursors, "mod_page": page_b,
            "mod_rows": [r[0] for r in rows], "mod_pages": PAGES, "mod_work_off": moff,
            "mod_frame0": p4.extra_frame0, "mod_boxes": boxes}


# ---------------------------------------------------------------------------------------------
# Play options
# ---------------------------------------------------------------------------------------------
LANE_INIT = 0x8003CAE4     # (mode 0 identity / 1 MIRROR / 2 RANDOM) -> lane map 0x800B0208
LANE_INIT_CALLS = (0x8003CDE0, 0x8003CE00, 0x8003CE10)
LANE_MAP = 0x800B0208      # u16 x 12: chart lane (2 key + side, 10/11 = turntable) -> shown lane
LANE_MODE = 0x800B01F8     # s16: 0 = map unused
RAND = 0x8004E9C8          # rand(n) -> 0..n-1
HS_GET_CALL = 0x8003CCF8   # jal 0x80038AA4 (option bits & 0x180) in the speed setup 0x8003CCEC
HS_GET = 0x80038AA4
HS_APPLY = 0x8003CD50      # s0 = speed value (16 = x1) -> 0x80094C64
# Play chart: fixed buffer 0x80094C68 (0x4800 B): two event lists, each ending with time 0x7FFF.
# Running the rewrite inside the play setup 0x8003CD94 (lane init, deep in the call chain, with a
# 48 B stack frame) hung the game even when the result was byte-identical; the game task stack is
# nearly full (see card_save). Hooking the load state machine 0x80027244 had no effect: normal play
# loads the chart synchronously in 0x80040054 (0x8003FC10 -> 0x8003F5E4) and then calls the play
# setup 0x8003FFD0. So the rewrite runs right before each `jal 0x8003FFD0` (0x80040088 and the state
# machine's 0x800273BC), at the shallowest point, and uses no stack at all.
SRAN_HOOKS = (0x80040088, 0x800273BC)
PLAY_SETUP = 0x8003FFD0
CHART = 0x80094C68
CHART_CAP = 0x4800
SRAN_EARLY = 24            # added keysound change: midpoint after the lane's previous note, <= 24 ticks early


F_SHUF = 1


def build_play_options(p4, scratch: int | None = None, sran_diag: bool = False, sran_ident: bool = False) -> dict:
    """`scratch`: >= CHART_CAP bytes not in use while a chart loads (the card save buffer).
    `sran_diag`: S-RANDOM moves notes only (keysound events kept as they are, chart size unchanged).
    `sran_ident`: DIAGNOSTIC: every note keeps its key (rand still drawn) -> with sran_diag the chart is unchanged.

    The chart rewrite serves S-RANDOM (RANDOM row 4). Lanes: state index = side * 6 + key (key 5 =
    scratch, never moved)."""
    st = p4.mod_setting
    # LIVE HI-SPEED is on for a song when the HI-SPEED row was on as it started (latched here, so that
    # going down to x1.00 = OFF during the song keeps it on)
    p4.live_hs_on = p4.ext.alloc(b"\0" * 4, 4)
    if scratch is None:
        scratch = p4.ext.alloc(b"\0" * CHART_CAP, 4)
    # state: lastT[12] (s32) +0, laneS[12] (s16) +48, curS[12] (s16) +72, cand[6] +96,
    # failed +108, flags +109, saved ra / s0..s7 +112, hook ra / a0 +148
    end = CHART + CHART_CAP - 4  # keep one slot for the end marker
    sregs = ("s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7")
    state = p4.ext.alloc(b"\0" * 160, 4)
    failed = state + 108
    sav = state + 112
    hook_sav = state + 148

    def sran(a):  # rewrites the chart at CHART in place
        a.la("t0", sav); a.sw("ra", 0, "t0")
        for i, r in enumerate(sregs):
            a.sw(r, 4 + 4 * i, "t0")
        a.la("s3", state); a.sb("zero", 108, "s3")
        # s2 = flags
        a.addu("s2", "zero", "zero")
        a.la("t0", st["random"]); a.lbu("t0", 0, "t0")
        a.addiu("t2", "zero", 4)
        a.bne("t0", "t2", "nsr"); a.nop()
        a.ori("s2", "s2", F_SHUF)
        a.label("nsr")
        a.sb("s2", 109, "s3")
        a.beq("s2", "zero", "ret"); a.nop()
        # copy the chart (2 lists, each ending with time 0x7FFF) to the scratch buffer
        a.la("t0", CHART); a.la("t1", scratch); a.li("t2", CHART_CAP // 4); a.li("t5", 0x7FFF)
        a.addiu("t6", "zero", 2)
        a.label("cp"); a.lw("t3", 0, "t0"); a.addiu("t0", "t0", 4)
        a.sw("t3", 0, "t1"); a.addiu("t1", "t1", 4); a.andi("t4", "t3", 0xFFFF)
        a.bne("t4", "t5", "cpn"); a.nop()
        a.addiu("t6", "t6", -1)
        a.beq("t6", "zero", "cpd"); a.nop()
        a.label("cpn")
        a.addiu("t2", "t2", -1)
        a.bne("t2", "zero", "cp"); a.nop()
        a.beq("zero", "zero", "ret"); a.nop()  # no end marker: leave the chart alone
        a.label("cpd")
        a.addu("t1", "s3", "zero"); a.addu("t6", "s3", "zero"); a.li("t0", 12)
        a.li("t2", -1000); a.li("t3", -1)
        a.label("in"); a.sw("t2", 0, "t1"); a.sh("t3", 48, "t6"); a.sh("t3", 72, "t6")
        a.addiu("t1", "t1", 4); a.addiu("t6", "t6", 2); a.addiu("t0", "t0", -1)
        a.bne("t0", "zero", "in"); a.nop()
        a.la("s0", scratch); a.la("s1", CHART)
        a.label("loop")
        a.lw("s6", 0, "s0"); a.addiu("s0", "s0", 4); a.li("t0", 0x7FFF)
        a.andi("s4", "s6", 0xFFFF)
        a.beq("s4", "t0", "term"); a.nop()
        a.srl("t1", "s6", 16); a.andi("t1", "t1", 0xFF)
        a.andi("t2", "t1", 15); a.srl("t3", "t1", 4)
        a.slti("t4", "t3", 12)
        a.beq("t4", "zero", "emit"); a.nop()
        a.slti("t4", "t2", 2)
        a.beq("t4", "zero", "emit"); a.nop()
        a.bne("s4", "zero", "tpos"); a.nop()
        a.beq("t2", "zero", "emit"); a.nop()  # time-0 type-0 events are chart settings, not notes
        a.label("tpos")
        a.andi("t5", "t3", 1); a.srl("s7", "t3", 1)
        a.sll("t6", "t5", 2); a.sll("t7", "t5", 1); a.addu("s5", "t6", "t7")  # side * 6
        a.beq("t2", "zero", "note"); a.nop()
        if sran_diag:
            a.beq("zero", "zero", "emit"); a.nop()
        # keysound change: remember it for the chart lane, drop the event
        a.addu("t7", "s5", "s7"); a.sll("t7", "t7", 1); a.addu("t7", "t7", "s3")
        a.srl("t8", "s6", 24); a.sh("t8", 72, "t7")
        a.beq("zero", "zero", "loop"); a.nop()
        a.label("note")
        a.addu("t0", "s7", "zero")  # new key, default = the chart's
        a.slti("t1", "s7", 5)
        a.beq("t1", "zero", "have"); a.nop()  # scratch notes stay
        a.addu("t0", "zero", "zero"); a.addu("t1", "zero", "zero")
        a.label("ch")
        a.addu("t3", "s5", "t0"); a.sll("t3", "t3", 2); a.addu("t3", "t3", "s3"); a.lw("t3", 0, "t3"); a.nop()
        a.beq("t3", "s4", "chn"); a.nop()  # chord: lane already has a note at this time
        a.addu("t4", "s3", "t1"); a.sb("t0", 96, "t4"); a.addiu("t1", "t1", 1)
        a.label("chn"); a.addiu("t0", "t0", 1); a.slti("t4", "t0", 5)
        a.bne("t4", "zero", "ch"); a.nop()
        a.addu("t0", "s7", "zero")
        a.beq("t1", "zero", "have"); a.nop()  # (cannot happen with <= 5 keys per time) keep the key
        a.jal(RAND); a.addu("a0", "t1", "zero")
        a.addu("t4", "s3", "v0"); a.lbu("t0", 96, "t4"); a.nop()
        a.label("have")  # t0 = new key
        if sran_ident:
            a.addu("t0", "s7", "zero")
        a.srl("t5", "s6", 20); a.andi("t5", "t5", 1)
        a.sll("t8", "t0", 1); a.addu("t8", "t8", "t5")  # new chart lane (2 key + side)
        a.addu("t1", "s5", "t0")  # new lane state index
        a.addu("t2", "s5", "s7"); a.sll("t2", "t2", 1); a.addu("t2", "t2", "s3"); a.lh("t2", 72, "t2")
        a.sll("t3", "t1", 1); a.addu("t3", "t3", "s3"); a.lh("t4", 48, "t3")
        a.addiu("t6", "zero", -1)
        if sran_diag:
            a.beq("zero", "zero", "noks"); a.nop()
        a.beq("t2", "t6", "noks"); a.nop()
        a.beq("t2", "t4", "noks"); a.nop()
        a.sh("t2", 48, "t3")
        a.sll("t6", "t1", 2); a.addu("t6", "t6", "s3"); a.lw("t7", 0, "t6"); a.nop()
        a.subu("t9", "s4", "t7"); a.sra("t9", "t9", 1); a.addu("t9", "t7", "t9")
        a.addiu("t6", "s4", -SRAN_EARLY); a.slt("t7", "t9", "t6")
        a.beq("t7", "zero", "tc1"); a.nop()
        a.addu("t9", "t6", "zero")
        a.label("tc1"); a.slt("t7", "t9", "zero")
        a.beq("t7", "zero", "tc2"); a.nop()
        a.addu("t9", "zero", "zero")
        a.label("tc2")
        a.sll("t6", "t8", 4); a.ori("t6", "t6", 1); a.sll("t6", "t6", 16); a.or_("t6", "t6", "t9")
        a.sll("t7", "t2", 24); a.or_("t6", "t6", "t7")
        a.la("t7", end); a.sltu("t7", "s1", "t7")
        a.beq("t7", "zero", "ovf"); a.nop()
        a.addu("t7", "s1", "zero"); a.la("a1", CHART)
        a.label("ins")
        a.beq("t7", "a1", "insd"); a.nop()
        a.lw("a2", -4, "t7"); a.nop()
        a.andi("a3", "a2", 0xFFFF); a.slt("a3", "t9", "a3")
        a.beq("a3", "zero", "insd"); a.nop()
        a.sw("a2", 0, "t7"); a.addiu("t7", "t7", -4)
        a.beq("zero", "zero", "ins"); a.nop()
        a.label("insd"); a.sw("t6", 0, "t7"); a.addiu("s1", "s1", 4)
        a.label("noks")
        a.sll("t6", "t1", 2); a.addu("t6", "t6", "s3"); a.sw("s4", 0, "t6")
        a.lui("t6", 0xFF00); a.ori("t6", "t6", 0xFFFF); a.and_("s6", "s6", "t6")
        a.sll("t7", "t8", 20); a.or_("s6", "s6", "t7")
        a.label("emit")
        a.la("t7", end); a.sltu("t7", "s1", "t7")
        a.beq("t7", "zero", "ovf"); a.nop()
        a.sw("s6", 0, "s1"); a.addiu("s1", "s1", 4)
        a.beq("zero", "zero", "loop"); a.nop()
        a.label("term"); a.sw("s6", 0, "s1"); a.addiu("s1", "s1", 4)
        # second list (type 5 events) copied unchanged behind the first
        a.li("t5", 0x7FFF)
        a.label("l2"); a.lw("t3", 0, "s0"); a.addiu("s0", "s0", 4)
        a.la("t7", CHART + CHART_CAP); a.sltu("t7", "s1", "t7")
        a.beq("t7", "zero", "ovf"); a.nop()
        a.sw("t3", 0, "s1"); a.addiu("s1", "s1", 4); a.andi("t4", "t3", 0xFFFF)
        a.bne("t4", "t5", "l2"); a.nop()
        a.beq("zero", "zero", "ret"); a.nop()
        a.label("ovf")  # does not fit: restore the chart, lane map falls back to RANDOM
        a.la("t0", scratch); a.la("t1", CHART); a.li("t5", 0x7FFF); a.addiu("t6", "zero", 2)
        a.label("rb"); a.lw("t3", 0, "t0"); a.addiu("t0", "t0", 4)
        a.sw("t3", 0, "t1"); a.addiu("t1", "t1", 4); a.andi("t4", "t3", 0xFFFF)
        a.bne("t4", "t5", "rb"); a.nop()
        a.addiu("t6", "t6", -1)
        a.bne("t6", "zero", "rb"); a.nop()
        a.addiu("t0", "zero", 1); a.sb("t0", 108, "s3")
        a.label("ret")
        a.la("t0", sav)
        for i, r in enumerate(sregs):
            a.lw(r, 4 + 4 * i, "t0")
        a.lw("ra", 0, "t0"); a.nop()
        a.jr("ra"); a.nop()

    c_sran = p4._cave(sran)

    def lane(a):  # replaces jal 0x8003CAE4 (a0 = vanilla mode)
        a.la("t0", st["random"]); a.lbu("t1", 0, "t0"); a.nop()
        a.beq("t1", "zero", "van"); a.nop()
        a.slti("t2", "t1", 3)
        a.beq("t2", "zero", "ge3"); a.nop()
        a.addu("a0", "t1", "zero")  # 1 MIRROR / 2 RANDOM = vanilla modes
        a.label("van")
        a.j(LANE_INIT); a.nop()
        a.label("ge3")
        a.addiu("t2", "zero", 3)
        a.beq("t1", "t2", "rr"); a.nop()
        # S-RANDOM: the chart was shuffled while loading -> identity lane map (RANDOM if it did not fit)
        a.addiu("sp", "sp", -24); a.sw("ra", 20, "sp")
        a.la("t3", failed); a.lbu("t3", 0, "t3"); a.addu("a0", "zero", "zero")
        a.beq("t3", "zero", "sgo"); a.nop()
        a.addiu("a0", "zero", 2)
        a.label("sgo")
        a.jal(LANE_INIT); a.nop()
        a.lw("ra", 20, "sp"); a.nop()
        a.jr("ra"); a.addiu("sp", "sp", 24)
        a.label("rr")  # R-RANDOM: rotate by 1..4, optionally reversed
        a.addiu("sp", "sp", -24); a.sw("ra", 20, "sp"); a.sw("s0", 16, "sp"); a.sw("s1", 12, "sp")
        a.jal(LANE_INIT); a.addu("a0", "zero", "zero")
        a.jal(RAND); a.addiu("a0", "zero", 4)
        a.addiu("s0", "v0", 1)
        a.jal(RAND); a.addiu("a0", "zero", 2)
        a.addu("s1", "v0", "zero")
        a.la("t0", LANE_MAP); a.addu("t1", "zero", "zero")
        a.label("k")
        a.bne("s1", "zero", "rev"); a.nop()
        a.addu("t2", "t1", "s0")
        a.beq("zero", "zero", "md"); a.nop()
        a.label("rev"); a.subu("t2", "s0", "t1"); a.addiu("t2", "t2", 5)
        a.label("md"); a.slti("t3", "t2", 5)
        a.bne("t3", "zero", "st"); a.nop()
        a.addiu("t2", "t2", -5)
        a.label("st"); a.sll("t2", "t2", 1); a.sh("t2", 0, "t0"); a.addiu("t2", "t2", 1); a.sh("t2", 2, "t0")
        a.addiu("t0", "t0", 4); a.addiu("t1", "t1", 1); a.slti("t3", "t1", 5)
        a.bne("t3", "zero", "k"); a.nop()
        a.la("t0", LANE_MODE); a.addiu("t1", "zero", 1); a.sh("t1", 0, "t0")
        a.lw("ra", 20, "sp"); a.lw("s0", 16, "sp"); a.lw("s1", 12, "sp")
        a.jr("ra"); a.addiu("sp", "sp", 24)

    def hispeed(a):  # replaces jal 0x80038AA4 at 0x8003CCF8 (delay slot li s0, 16 already ran)
        a.la("t0", st["hispeed"]); a.lbu("t1", 0, "t0"); a.nop()
        a.la("t0", p4.live_hs_on); a.sb("t1", 0, "t0")
        a.bne("t1", "zero", "mod"); a.nop()
        a.j(HS_GET); a.nop()
        a.label("mod"); a.sll("t1", "t1", 2); a.addiu("s0", "t1", 16)
        a.j(HS_APPLY); a.nop()

    def sran_load(a):  # replaces jal 0x8003FFD0 (a0 = mode); the chart is loaded, play setup follows
        a.la("t0", st["random"]); a.lbu("t0", 0, "t0"); a.addiu("t1", "zero", 4)
        a.bne("t0", "t1", "go"); a.nop()
        a.la("t0", hook_sav); a.sw("ra", 0, "t0"); a.sw("a0", 4, "t0")
        a.jal(c_sran); a.nop()
        a.la("t0", hook_sav); a.lw("ra", 0, "t0"); a.lw("a0", 4, "t0")
        a.label("go")
        a.j(PLAY_SETUP); a.nop()

    c_sload = p4._cave(sran_load)
    c_lane = p4._cave(lane)
    c_hs = p4._cave(hispeed)
    exe = p4.exe

    def word(ram):
        return struct.unpack_from("<I", exe, ram - 0x80010000 + 0x800)[0]

    patches = [(r, jal_word(LANE_INIT), jal_word(c_lane), "mod: RANDOM / R-RANDOM / S-RANDOM lane map") for r in LANE_INIT_CALLS]
    patches.append((HS_GET_CALL, jal_word(HS_GET), jal_word(c_hs), "mod: HI-SPEED fine steps"))
    patches += [(r, jal_word(PLAY_SETUP), jal_word(c_sload), "mod: S-RANDOM chart shuffle before play setup")
                for r in SRAN_HOOKS]
    for ram, van, _new, note in patches:
        if word(ram) != van:
            raise RuntimeError(f"{note}: 0x{ram:08X} = 0x{word(ram):08X}, expected 0x{van:08X}")
    p4.patches += patches
    return {"mod_lane_cave": c_lane, "mod_hispeed_cave": c_hs, "mod_sran_cave": c_sran,
            "mod_sran_scratch": scratch, "mod_sran_state": state}


# ---------------- gauge options ----------------
# Groove gauge: s16 G[p] at 0x80094BF8 (5600 = full; bar = 42 cells; start 900). 0x8004068C(p, d)
# adds d: G >= 5601 -> 5600; G < 100 -> 100, or (mode [0x800AC0D8] == 3, EXPERT) the player dies
# (G = 0, play ends when nobody is left). Deltas per judgement index (0..4; 2 = BAD -175, 3 = POOR
# -350 at the default level) come from 0x8003F364(idx, notes, expert). Clear check 0x80022778(p):
# EXPERT: final G (0x800A946C + 2p) >= 100, else the last gauge sample vs the border, which is
# 0x80026500(3 (level - 1) + 30) (bar cells, set at 0x8003FFA4; also the red line on the bar).
# The result passes a lamp (1 played, 2 clear, 3 clear + bonus) to the record update 0x80052870
# (stack arg +24); the record keeps the highest.
GAUGE_INIT = 0x8004041C     # lw a0, -16168(v0) (mode) -> start value 900 / carried (EXPERT)
GAUGE_DIE = 0x80040700      # lw a0, -16168(v0) (mode) -> G < 100 kills when 3
GAUGE_DELTA = 0x8003F364
GAUGE_DELTA_CALLS = (0x80041248, 0x8004133C, 0x80041B1C, 0x80041C08)
GAUGE_ADD = 0x8004068C      # (player, delta)
GAUGE_ADD_CALLS = (0x80041054, 0x8004107C, 0x8004196C, 0x80041994)
GAUGE = 0x80094BF8          # s16 per player
HARD_LOW = 5600 * 30 // 100  # HARD: damage halved at <= 30 %
CLEAR_CHECK = 0x80022778
CLEAR_CALLS = (0x80020B0C, 0x80020F1C)
SET_BORDER = 0x80026500
BORDER_CALL = 0x8003FFA4
RECORD = 0x80052870
RECORD_CALLS = (0x80020BCC, 0x8002113C)
GET_BORDER = 0x8002650C
RESULT_BORDER_CALL = 0x80020CC4  # result screen: clear border = 0x8002650C() * 4 / 3
NO_FAIL = 0x800391B0             # system setting: keep playing when the gauge runs out
NO_FAIL_CALLS = (0x80040760, 0x80040780, 0x800407D0)  # in the death path of 0x8004068C
# "everybody died" handling is EXPERT-only: mode == 3 and dead mask 0x80094C60 == 3 -> the play loop
# stops the chart (0x8003D084, lw v0) and the input handlers run the fail fade-out ending the play
# (0x80040C8C / 0x80041600, lw a0). These mode loads read 3 for HARD gauges once everybody died.
DEAD_MASK = 0x80094C60
ALL_DEAD_V0 = (0x8003D084, 0x8C42C0D8)          # lw v0, -16168(v0)
ALL_DEAD_A0 = ((0x80040C8C, 0x8C64C0D8), (0x80041600, 0x8C64C0D8))  # lw a0, -16168(v1)
FINAL_G = 0x800A946C
MODE = 0x800AC0D8
# HARD / EX-HARD / HAZARD deltas per judgement index (gauge units, 56 = 1 %)
HARD_DELTAS = ((0, 0, -336, -560, 0), (0, 0, -672, -1120, 0), (0, 0, -6000, -6000, 0))  # BAD / POOR only (idx 2, 3)


def build_gauge(p4) -> dict:
    """GAUGE row: 1 A-EASY (BAD/POOR x0.75, border x0.75), 2 EASY (BAD/POOR x0.75), 3 HARD /
    4 EX-HARD / 5 HAZARD (start full, fixed deltas, die below one cell like EXPERT and end the play
    even with the keep-playing setting, clear = survive, whole bar red = bar border 0).
    A-EASY / EASY never record a clear lamp (lamp capped to 1 = played). EXPERT mode ignores it.
    The hooked loads sit where t0-t2 are dead; after a load the next instruction never uses it."""
    st = p4.mod_setting
    tbl = p4.ext.alloc(b"".join(struct.pack("<5h", *d) for d in HARD_DELTAS), 4)
    sav = p4.ext.alloc(b"\0" * 8, 4)  # +0 ra (delta), +4 clear border for the result screen
    dead = p4.ext.alloc(b"\0" * 4, 4)  # per player: died during this song (HARD types), reset per song

    def eff(a, reg="t0", tmp="t1"):  # reg = gauge option, 0 in EXPERT mode
        a.la(reg, st["gauge"]); a.lbu(reg, 0, reg)
        a.lui(tmp, 0x800B); a.lw(tmp, MODE - 0x800B0000, tmp); a.nop()
        a.addiu(tmp, tmp, -3)
        a.bne(tmp, "zero", "eff"); a.nop()
        a.addu(reg, "zero", "zero")
        a.label("eff")

    def init(a):  # delay slot li v1, 3 already ran; returns to bne a0, v1 (v1 must stay 3)
        eff(a)
        a.slti("t1", "t0", 3)
        a.bne("t1", "zero", "norm"); a.nop()
        a.li("t1", 5600); a.sh("t1", 0, "s4")  # the EXPERT path loads the start value from 0(s4)
        a.jr("ra"); a.addiu("a0", "zero", 3)
        a.label("norm")
        a.lui("a0", 0x800B); a.lw("a0", MODE - 0x800B0000, "a0"); a.nop()
        a.jr("ra"); a.nop()

    def die(a):  # same contract (a1 = gauge pointer must survive); reached only when G < 100
        eff(a)
        a.slti("t1", "t0", 3)
        a.bne("t1", "zero", "norm"); a.nop()
        # HARD types: this player dies now -> remember it for the clear check
        a.la("t1", GAUGE); a.subu("t1", "a1", "t1"); a.sra("t1", "t1", 1); a.andi("t1", "t1", 1)
        a.la("t2", dead); a.addu("t2", "t2", "t1"); a.addiu("t1", "zero", 1); a.sb("t1", 0, "t2")
        a.jr("ra"); a.addiu("a0", "zero", 3)
        a.label("norm")
        a.lui("a0", 0x800B); a.lw("a0", MODE - 0x800B0000, "a0"); a.nop()
        a.jr("ra"); a.nop()

    def delta(a):  # (a0 idx, a1 notes, a2 expert) -> v0
        a.bne("a2", "zero", "orig"); a.nop()
        eff(a)
        a.beq("t0", "zero", "orig"); a.nop()
        a.slti("t1", "t0", 3)
        a.beq("t1", "zero", "hard"); a.nop()
        a.la("t2", sav); a.sw("ra", 0, "t2")
        a.jal(GAUGE_DELTA); a.nop()
        a.la("t2", sav); a.lw("ra", 0, "t2"); a.nop()
        a.slt("t1", "v0", "zero")
        a.beq("t1", "zero", "ret"); a.nop()
        a.sra("t1", "v0", 2); a.subu("v0", "v0", "t1")  # damage x0.75
        a.label("ret")
        a.jr("ra"); a.nop()
        a.label("hard")
        a.addiu("t1", "a0", -2)
        a.beq("t1", "zero", "dmg"); a.addiu("t1", "a0", -3)
        a.beq("t1", "zero", "dmg"); a.nop()
        # recovery (GREAT / GOOD ...): the normal gauge's, which scales with the note count, x 5/8
        # (~190 % over a song vs ~300 %; IIDX HARD +0.16 % x ~1200 notes)
        a.la("t2", sav); a.sw("ra", 0, "t2")
        a.jal(GAUGE_DELTA); a.nop()
        a.la("t2", sav); a.lw("ra", 0, "t2")
        a.slt("t1", "zero", "v0")
        a.beq("t1", "zero", "ret2"); a.nop()
        a.sra("t1", "v0", 2); a.sra("t2", "v0", 3)
        a.subu("v0", "v0", "t1"); a.subu("v0", "v0", "t2")
        a.label("ret2")
        a.jr("ra"); a.nop()
        a.label("dmg")
        a.addiu("t1", "t0", -3); a.sll("t2", "t1", 2); a.addu("t1", "t2", "t1")
        a.addu("t1", "t1", "a0"); a.sll("t1", "t1", 1)
        a.la("t2", tbl); a.addu("t1", "t1", "t2"); a.lh("v0", 0, "t1")
        a.jr("ra"); a.nop()
        a.label("orig")
        a.j(GAUGE_DELTA); a.nop()

    def clear(a):  # (a0 player) -> v0 cleared
        eff(a)
        a.slti("t1", "t0", 3)
        a.bne("t1", "zero", "orig"); a.nop()
        # HARD types: cleared = did not die during the song (the final gauge alone failed in normal mode)
        a.andi("t2", "a0", 1); a.la("t1", dead); a.addu("t1", "t1", "t2"); a.lbu("t1", 0, "t1")
        a.addiu("v0", "zero", 1)
        a.jr("ra"); a.subu("v0", "v0", "t1")
        a.label("orig")
        a.j(CLEAR_CHECK); a.nop()

    def border(a):  # (a0 border cells; also the red part of the bar); once per song in the play setup
        a.la("t1", dead); a.sh("zero", 0, "t1")  # nobody has died yet
        eff(a)
        a.addiu("t1", "t0", -1)
        a.bne("t1", "zero", "keep"); a.nop()
        a.sra("t1", "a0", 2); a.subu("a0", "a0", "t1")  # A-EASY: x0.75
        a.label("keep")
        a.la("t1", sav); a.sw("a0", 4, "t1")
        a.slti("t1", "t0", 3)
        a.bne("t1", "zero", "go"); a.nop()
        a.addu("a0", "zero", "zero")  # HARD types: border 0 = the whole bar red
        a.label("go")
        a.j(SET_BORDER); a.nop()

    def result_border(a):  # replaces jal 0x8002650C in the result screen
        eff(a)
        a.slti("t1", "t0", 3)
        a.bne("t1", "zero", "orig"); a.nop()
        a.la("t1", sav); a.lw("v0", 4, "t1"); a.nop()
        a.jr("ra"); a.nop()
        a.label("orig")
        a.j(GET_BORDER); a.nop()

    def no_fail(a):  # HARD types always end the play when everybody died
        eff(a)
        a.slti("t1", "t0", 3)
        a.bne("t1", "zero", "orig"); a.nop()
        a.jr("ra"); a.addu("v0", "zero", "zero")
        a.label("orig")
        a.j(NO_FAIL); a.nop()

    def lamp(a):  # stack arg +24 = lamp
        eff(a)
        a.beq("t0", "zero", "go"); a.nop()
        a.slti("t1", "t0", 3)
        a.beq("t1", "zero", "go"); a.nop()
        a.lw("t1", 24, "sp"); a.nop()
        a.slti("t2", "t1", 2)
        a.bne("t2", "zero", "go"); a.nop()
        a.addiu("t1", "zero", 1); a.sw("t1", 24, "sp")
        a.label("go")
        a.j(RECORD); a.nop()

    def all_dead(out):
        def body(a):  # v0 / v1 untouched except `out`; t0-t2 are dead at every site
            eff(a)
            a.slti("t1", "t0", 3)
            a.bne("t1", "zero", "real"); a.nop()
            a.la("t1", DEAD_MASK); a.lw("t1", 0, "t1"); a.addiu("t2", "zero", 3)
            a.bne("t1", "t2", "real"); a.nop()
            a.jr("ra"); a.addiu(out, "zero", 3)
            a.label("real")
            a.lui(out, 0x800B); a.lw(out, MODE - 0x800B0000, out); a.nop()
            a.jr("ra"); a.nop()
        return body

    def add(a):  # (a0 player, a1 delta) -> 0x8004068C; HARD at <= 30 %: damage / 2
        eff(a)
        a.addiu("t1", "t0", -3)
        a.bne("t1", "zero", "go"); a.nop()
        a.slt("t1", "a1", "zero")
        a.beq("t1", "zero", "go"); a.nop()
        a.sll("t1", "a0", 1); a.la("t2", GAUGE); a.addu("t2", "t2", "t1"); a.lh("t2", 0, "t2"); a.nop()
        a.slti("t1", "t2", HARD_LOW + 1)
        a.beq("t1", "zero", "go"); a.nop()
        a.sra("a1", "a1", 1)
        a.label("go")
        a.j(GAUGE_ADD); a.nop()

    c = {k: p4._cave(f) for k, f in
         (("init", init), ("die", die), ("delta", delta), ("clear", clear), ("border", border), ("lamp", lamp),
          ("result_border", result_border), ("no_fail", no_fail),
          ("all_dead_v0", all_dead("v0")), ("all_dead_a0", all_dead("a0")), ("add", add))}
    exe = p4.exe

    def word(ram):
        return struct.unpack_from("<I", exe, ram - 0x80010000 + 0x800)[0]

    lw_mode = 0x8C44C0D8  # lw a0, -16168(v0)
    patches = [(GAUGE_INIT, lw_mode, jal_word(c["init"]), "mod gauge: start value"),
               (GAUGE_DIE, lw_mode, jal_word(c["die"]), "mod gauge: die below one cell"),
               (BORDER_CALL, jal_word(SET_BORDER), jal_word(c["border"]), "mod gauge: border")]
    patches += [(r, jal_word(GAUGE_DELTA), jal_word(c["delta"]), "mod gauge: deltas") for r in GAUGE_DELTA_CALLS]
    patches += [(r, jal_word(CLEAR_CHECK), jal_word(c["clear"]), "mod gauge: clear check") for r in CLEAR_CALLS]
    patches += [(r, jal_word(RECORD), jal_word(c["lamp"]), "mod gauge: no lamp on EASY") for r in RECORD_CALLS]
    patches.append((RESULT_BORDER_CALL, jal_word(GET_BORDER), jal_word(c["result_border"]),
                    "mod gauge: result clear border (bar border 0 on HARD)"))
    patches += [(r, jal_word(NO_FAIL), jal_word(c["no_fail"]), "mod gauge: HARD ends the play") for r in NO_FAIL_CALLS]
    patches += [(r, jal_word(GAUGE_ADD), jal_word(c["add"]), "mod gauge: HARD 30 % rule") for r in GAUGE_ADD_CALLS]
    patches.append((ALL_DEAD_V0[0], ALL_DEAD_V0[1], jal_word(c["all_dead_v0"]), "mod gauge: HARD all dead stops the chart"))
    patches += [(r, van, jal_word(c["all_dead_a0"]), "mod gauge: HARD all dead -> fail fade-out") for r, van in ALL_DEAD_A0]
    for ram, van, _new, note in patches:
        if word(ram) != van:
            raise RuntimeError(f"{note}: 0x{ram:08X} = 0x{word(ram):08X}, expected 0x{van:08X}")
    p4.patches += patches
    return {f"mod_gauge_{k}": v for k, v in c.items()}


# ---------------- SUDDEN+ / HIDDEN+ ----------------
# Per frame (0x8003E5E0 loop, s1 = note record, s3 = record + 8, a0 = sprite) the note y is
# 0x8003E648..58: y = (0xD00000 - dist(+20, 16.16)) >> 16 -> the judge line is y = 208, the lane top
# y = 0. Record +18 = lane (< 12 keys, 12/13 bar lines, >= 14 others); +8 type 5 = bar line rect,
# hidden by the game once it reaches the line (dist 0). Vanilla SUDDEN (option bit 0x40) hides at spawn
# and shows at 72 px; these set the sprite hide flag (+8) every frame instead.
COVER_HOOK = 0x8003E648     # lw v1, 20(s1) (v0 = 0xD00000, a0 = sprite)
LANE_PX = 208
# Cover plates: rect sprites (0x8005805C(x, y, w, h), pool 0x800B68D8, cleared by 0x80057BEC on scene
# changes) at priority 32 (notes 31, bar lines 30; higher = in front). x / w = the side's bar line
# (0x8004AF8C(12 + side) / 0x8004B0A8(side)). Kept alive from the per-frame note update call
# 0x8003DC64 (jal 0x8003E564): a plate is valid while the pool slot is in use (+28 == 3) and still
# carries our colour tag and priority, else it is created again. Sides: both in DP (option bit 2 of
# 0x800A94C6), else the sides whose player is active (0x80094C08 bits).
FRAME_CALL = 0x8003DC64
NOTE_UPDATE = 0x8003E564
RECT_NEW = 0x8005805C
LANE_X = 0x8004AF8C
BAR_W = 0x8004B0A8
PLAY_OPTS = 0x800A94C6
ACTIVE = 0x80094C08
PLATE_PRIO = 32
PLATE_RGB = (120, 120, 120)  # flat light grey; also the tag (with type 3 and priority 32)


COVER_PX = bytes([0] + [round(LANE_PX * c / 100) for c in COVER_PCT])
# Run-time cover state (EXT): px[2] (SUDDEN+, HIDDEN+) +0, setting index they came from [2] +2, LIVE COVER
# target +4, frames since the last START press [2] +5. px follows the MOD rows whenever a row changes;
# LIVE COVER moves px and writes the nearest row value back (so the next song keeps it).
COV_PX, COV_IDX, COV_TARGET, COV_TAP = 0, 2, 4, 5


def build_lane_cover(p4) -> dict:
    st = p4.mod_setting
    tbl = p4.ext.alloc(COVER_PX, 4)
    cov = p4.ext.alloc(b"\0" * 8, 4)

    def cover(a):  # must return v1 = dist with v0 / a0 untouched; t0-t3 are dead here
        a.la("t0", cov); a.lbu("t1", COV_PX, "t0"); a.lbu("t2", COV_PX + 1, "t0"); a.nop()
        a.or_("t3", "t1", "t2")
        a.beq("t3", "zero", "done"); a.nop()
        a.lbu("t3", 18, "s1"); a.nop()
        a.slti("t3", "t3", 14)
        a.beq("t3", "zero", "done"); a.nop()
        a.lw("t3", 20, "s1"); a.lhu("t0", 0, "s3"); a.nop()
        a.addiu("t0", "t0", -5)
        a.bne("t0", "zero", "calc"); a.nop()
        a.beq("t3", "zero", "done"); a.nop()  # bar line at the judge line: the game hides it
        a.label("calc")
        a.subu("t3", "v0", "t3"); a.sra("t3", "t3", 16)  # y; t1 = SUDDEN+ px from the top, t2 = HIDDEN+ px
        a.slt("t0", "t3", "t1")
        a.bne("t0", "zero", "set"); a.nop()  # in the top cover
        a.beq("t2", "zero", "set"); a.nop()  # (t0 = 0) no HIDDEN+
        a.addiu("t1", "zero", LANE_PX); a.subu("t1", "t1", "t2")
        a.slt("t0", "t1", "t3")  # below the bottom cover edge
        a.label("set")
        a.sh("t0", 8, "a0")
        a.label("done")
        a.lw("v1", 20, "s1"); a.nop()
        a.jr("ra"); a.nop()

    c_cover = p4._cave(cover)
    plates = p4.ext.alloc(b"\0" * 16, 4)  # [side][sudden, hidden]
    regs = p4.ext.alloc(b"\0" * 24, 4)    # ra, a0, s0, s1, s2, x

    def frame(a):  # replaces jal 0x8003E564 (a0 = arg, already set)
        a.la("t0", regs); a.sw("ra", 0, "t0"); a.sw("a0", 4, "t0")
        a.sw("s0", 8, "t0"); a.sw("s1", 12, "t0"); a.sw("s2", 16, "t0")
        # px follows a MOD row whenever the row changed (menu / LIVE COVER write-back keeps them equal)
        a.la("t0", cov)
        for k, key in enumerate(("sudden", "hidden")):
            a.la("t1", st[key]); a.lbu("t1", 0, "t1"); a.lbu("t2", COV_IDX + k, "t0"); a.nop()
            a.beq("t1", "t2", f"sy{k}"); a.nop()
            a.sb("t1", COV_IDX + k, "t0")
            a.la("t2", tbl); a.addu("t2", "t2", "t1"); a.lbu("t2", 0, "t2"); a.nop()
            a.sb("t2", COV_PX + k, "t0")
            a.label(f"sy{k}")
        a.addu("s0", "zero", "zero")
        a.label("side")
        a.lui("t0", 0x800B); a.lhu("t0", PLAY_OPTS - 0x800B0000, "t0"); a.nop()
        a.andi("t0", "t0", 2)
        a.bne("t0", "zero", "act"); a.nop()
        a.la("t0", ACTIVE); a.lw("t0", 0, "t0"); a.nop()
        a.srl("t0", "t0", 0)  # (shift by s0 below)
        a.addu("t1", "s0", "zero")
        a.beq("t1", "zero", "bit"); a.nop()
        a.srl("t0", "t0", 1)
        a.label("bit")
        a.andi("t0", "t0", 1)
        a.beq("t0", "zero", "nside"); a.nop()
        a.label("act")
        a.addu("s1", "zero", "zero")
        a.label("kind")
        # s2 = plate height (px) of this kind
        a.la("t0", cov); a.addu("t0", "t0", "s1"); a.lbu("s2", COV_PX, "t0"); a.nop()
        a.beq("s2", "zero", "nkind"); a.nop()
        # slot = plates + (s0 * 2 + s1) * 4; valid?
        a.sll("t0", "s0", 1); a.addu("t0", "t0", "s1"); a.sll("t0", "t0", 2)
        a.la("t1", plates); a.addu("t1", "t1", "t0"); a.lw("t2", 0, "t1"); a.nop()
        a.beq("t2", "zero", "make"); a.nop()
        a.lhu("t3", 28, "t2"); a.addiu("t4", "zero", 3)
        a.bne("t3", "t4", "make"); a.nop()
        a.lh("t3", 30, "t2"); a.addiu("t4", "zero", PLATE_PRIO)
        a.bne("t3", "t4", "make"); a.nop()
        for off, v in zip((56, 57, 58), PLATE_RGB):
            a.lbu("t3", off, "t2"); a.addiu("t4", "zero", v)
            a.bne("t3", "t4", "make"); a.nop()
        # valid: follow the current height (LIVE COVER) -- rect +34 y, +42 h
        a.addu("t3", "zero", "zero")
        a.beq("s1", "zero", "uy"); a.nop()
        a.addiu("t3", "zero", LANE_PX); a.subu("t3", "t3", "s2")
        a.label("uy")
        a.sh("t3", 34, "t2"); a.sh("s2", 42, "t2")
        a.beq("zero", "zero", "nkind"); a.nop()
        a.label("make")
        a.jal(LANE_X); a.addiu("a0", "s0", 12)
        a.la("t0", regs); a.sw("v0", 20, "t0")
        a.jal(BAR_W); a.addu("a0", "s0", "zero")
        a.addu("a2", "v0", "zero")  # w
        a.la("t0", regs); a.lw("a0", 20, "t0")  # x
        a.addu("a1", "zero", "zero")  # y: top for SUDDEN+
        a.beq("s1", "zero", "y0"); a.nop()
        a.addiu("a1", "zero", LANE_PX); a.subu("a1", "a1", "s2")  # HIDDEN+: up to the judge line
        a.label("y0")
        a.jal(RECT_NEW); a.addu("a3", "s2", "zero")
        a.beq("v0", "zero", "nkind"); a.nop()
        a.addiu("t0", "zero", PLATE_PRIO); a.sh("t0", 30, "v0")
        for off, v in zip((56, 57, 58), PLATE_RGB):
            a.addiu("t0", "zero", v); a.sb("t0", off, "v0")
        a.sll("t0", "s0", 1); a.addu("t0", "t0", "s1"); a.sll("t0", "t0", 2)
        a.la("t1", plates); a.addu("t1", "t1", "t0"); a.sw("v0", 0, "t1")
        a.label("nkind")
        a.addiu("s1", "s1", 1); a.slti("t0", "s1", 2)
        a.bne("t0", "zero", "kind"); a.nop()
        a.label("nside")
        a.addiu("s0", "s0", 1); a.slti("t0", "s0", 2)
        a.bne("t0", "zero", "side"); a.nop()
        a.la("t0", regs); a.lw("ra", 0, "t0"); a.lw("a0", 4, "t0")
        a.lw("s0", 8, "t0"); a.lw("s1", 12, "t0"); a.lw("s2", 16, "t0")
        a.j(NOTE_UPDATE); a.nop()

    c_frame = p4._cave(frame)
    van = struct.unpack_from("<I", p4.exe, FRAME_CALL - 0x80010000 + 0x800)[0]
    if van != jal_word(NOTE_UPDATE):
        raise RuntimeError(f"cover plate hook 0x{FRAME_CALL:08X} = 0x{van:08X}")
    p4.patches.append((FRAME_CALL, van, jal_word(c_frame), "mod: SUDDEN+ / HIDDEN+ cover plates"))
    van = struct.unpack_from("<I", p4.exe, COVER_HOOK - 0x80010000 + 0x800)[0]
    if van != 0x8E230014:
        raise RuntimeError(f"lane cover hook 0x{COVER_HOOK:08X} = 0x{van:08X}")
    p4.patches.append((COVER_HOOK, van, jal_word(c_cover), "mod: SUDDEN+ / HIDDEN+ lane cover"))
    return {"mod_cover_cave": c_cover, "mod_cover_plates": c_frame, "mod_cover_slots": plates,
            "mod_cover_state": cov, "mod_cover_px": tbl}


# ---------------- VERSION filter / UNLOCK ALL ----------------
# Select list builder 0x8001E59C: for each candidate (0x8004F0F0) it skips a song when
# 0x80035870(id) (hidden song) and not 0x8003581C(id) (its unlock bit). Both calls get caves: a song
# failing the filter reads as "hidden and locked". The list lives in the select work (+592 u32 ids,
# +1264 count, +548 cursor); 0x8001C50C(sort mode [0x80076684], id) sorts it and puts the cursor on id.
LIST_BUILD = 0x8001E59C
HIDDEN_CALL, HIDDEN_FN = 0x8001E5C8, 0x80035870
UNLOCKED_CALL, UNLOCKED_FN = 0x8001E5D8, 0x8003581C
SORT_FN = 0x8001C50C
SORT_MODE = 0x80076684
STAGE_ROWS_TBL = 0x80077BD8
RANDOM_SONG = 66
LEGACY0 = 67
LIST_ROWS = 12  # row sprites per select list (work +36 / +84, created hidden at 0x8001E0A0)


def build_list_filter(p4, rank_tbl: int, n_tags: int) -> dict:
    """VERSION: 0 ALL, 1..n_tags = legacy disc (rank - 1), n_tags + 1 = 6th / CORE / CS (rank >= n_tags).
    UNLOCK ALL: every hidden song unlocked (0x8003581C returns 1) and every stage lists every native
    song (else songs missing from the current stage's row are filtered out). RANDOM always stays.
    Must run before build_mod_menu (sets p4.mod_on_close)."""
    st = p4.mod_setting
    sav = p4.ext.alloc(b"\0" * 16, 4)  # ra, a0, current id, ra (rebuild)

    def pas(a):  # (a0 id) -> v0 1 keep / 0 drop; leaf, t0-t4
        a.addiu("t0", "zero", RANDOM_SONG)
        a.beq("a0", "t0", "yes"); a.nop()
        a.slti("t0", "a0", LEGACY0)
        a.beq("t0", "zero", "ver"); a.nop()
        a.la("t0", st["unlock"]); a.lbu("t0", 0, "t0"); a.nop()
        a.bne("t0", "zero", "ver"); a.nop()
        a.la("t0", p4.stage_row); a.lbu("t1", 0, "t0"); a.nop()
        a.slti("t2", "t1", 3)
        a.beq("t2", "zero", "ver"); a.nop()
        a.sll("t3", "t1", 6); a.sll("t4", "t1", 1); a.addu("t3", "t3", "t4"); a.addu("t3", "t3", "t1")
        a.la("t2", STAGE_ROWS_TBL); a.addu("t2", "t2", "t3")
        a.label("row")
        a.lbu("t3", 0, "t2"); a.nop()
        a.addiu("t4", "zero", 0xFF)
        a.beq("t3", "t4", "no"); a.addiu("t4", "zero", 0xFE)
        a.beq("t3", "t4", "no"); a.nop()
        a.beq("t3", "a0", "ver"); a.nop()
        a.addiu("t2", "t2", 1)
        a.beq("zero", "zero", "row"); a.nop()
        a.label("ver")
        a.la("t0", st["version"]); a.lbu("t0", 0, "t0"); a.nop()
        a.beq("t0", "zero", "yes"); a.nop()
        a.la("t1", rank_tbl); a.addu("t1", "t1", "a0"); a.lbu("t1", 0, "t1"); a.nop()
        a.slti("t2", "t0", n_tags + 1)
        a.beq("t2", "zero", "native"); a.nop()
        a.addiu("t0", "t0", -1)
        a.beq("t0", "t1", "yes"); a.nop()
        a.beq("zero", "zero", "no"); a.nop()
        a.label("native")
        a.slti("t2", "t1", n_tags)
        a.beq("t2", "zero", "yes"); a.nop()
        a.label("no")
        a.jr("ra"); a.addu("v0", "zero", "zero")
        a.label("yes")
        a.jr("ra"); a.addiu("v0", "zero", 1)

    c_pass = p4._cave(pas)

    def wrap(orig, drop_value):
        def body(a):  # (a0 id): dropped songs read as hidden (1) and locked (0)
            a.la("t5", sav); a.sw("ra", 0, "t5"); a.sw("a0", 4, "t5")
            a.jal(c_pass); a.nop()
            a.la("t5", sav); a.lw("ra", 0, "t5"); a.lw("a0", 4, "t5")
            a.bne("v0", "zero", "orig"); a.nop()
            a.jr("ra"); a.addiu("v0", "zero", drop_value)
            a.label("orig")
            a.j(orig); a.nop()
        return body

    c_hid = p4._cave(wrap(HIDDEN_FN, 1))
    c_unl = p4._cave(wrap(UNLOCKED_FN, 0))

    def unlock_all(a):  # 0x8003581C entry (its delay slot `addiu a3, v0, -27088` already ran, harmless)
        a.la("t0", st["unlock"]); a.lbu("t0", 0, "t0"); a.nop()
        a.beq("t0", "zero", "orig"); a.nop()
        a.jr("ra"); a.addiu("v0", "zero", 1)
        a.label("orig")
        a.lui("v0", 0x800B)
        a.j(UNLOCKED_FN + 8); a.addiu("a3", "v0", -27088)

    c_unlock_all = p4._cave(unlock_all)

    def rebuild(a):  # after the MOD page closed: VERSION / UNLOCK ALL changed -> rebuild + re-sort
        snap = p4.mod_snapshot
        a.la("t0", st["version"]); a.lbu("t1", 0, "t0"); a.la("t0", snap); a.lbu("t2", 0, "t0"); a.nop()
        a.bne("t1", "t2", "go"); a.nop()
        a.la("t0", st["unlock"]); a.lbu("t1", 0, "t0"); a.la("t0", snap + 1); a.lbu("t2", 0, "t0"); a.nop()
        a.bne("t1", "t2", "go"); a.nop()
        a.jr("ra"); a.nop()
        a.label("go")
        a.la("t5", sav); a.sw("ra", 12, "t5")
        a.la("t0", WORK_PTR); a.lw("t0", 0, "t0"); a.nop()
        a.lw("t1", 548, "t0"); a.nop()
        a.sll("t1", "t1", 2); a.addu("t1", "t1", "t0"); a.lw("t1", 592, "t1")
        a.la("t5", sav); a.sw("t1", 8, "t5")
        a.jal(LIST_BUILD); a.nop()
        a.la("t0", WORK_PTR); a.lw("t0", 0, "t0"); a.nop()
        a.sw("v0", 1264, "t0")
        a.lw("t1", 548, "t0"); a.nop()
        a.slt("t2", "t1", "v0")
        a.bne("t2", "zero", "cur"); a.nop()
        a.sw("zero", 548, "t0")
        a.label("cur")
        a.la("t0", SORT_MODE); a.lw("a0", 0, "t0")
        a.la("t5", sav); a.lw("a1", 8, "t5")
        a.jal(SORT_FN); a.nop()
        # The row drawer 0x8001BFCC (every frame) only un-hides the first min(count, 12) rows and never
        # hides the rest: vanilla's list never shrinks on screen. Hide all 12 rows (sprites +36 / +84,
        # halfword +8 = 1 hidden) so a shorter list does not keep stale rows.
        a.la("t0", WORK_PTR); a.lw("t0", 0, "t0")
        a.addiu("t1", "zero", LIST_ROWS); a.addiu("t2", "zero", 1)
        a.label("hide")
        a.lw("t3", 36, "t0"); a.lw("t4", 84, "t0"); a.nop()
        a.sh("t2", 8, "t3"); a.sh("t2", 8, "t4")
        a.addiu("t1", "t1", -1)
        a.bne("t1", "zero", "hide"); a.addiu("t0", "t0", 4)
        a.la("t5", sav); a.lw("ra", 12, "t5"); a.nop()
        a.jr("ra"); a.nop()

    c_rebuild = p4._cave(rebuild)
    p4.mod_on_close = c_rebuild
    exe = p4.exe

    def word(ram):
        return struct.unpack_from("<I", exe, ram - 0x80010000 + 0x800)[0]

    patches = [(HIDDEN_CALL, jal_word(HIDDEN_FN), jal_word(c_hid), "mod: VERSION / stage filter (hidden test)"),
               (UNLOCKED_CALL, jal_word(UNLOCKED_FN), jal_word(c_unl), "mod: VERSION / stage filter (unlock test)"),
               (UNLOCKED_FN, 0x3C02800B, 0x08000000 | ((c_unlock_all >> 2) & 0x3FFFFFF), "mod: UNLOCK ALL")]
    for ram, van, _new, note in patches:
        if word(ram) != van:
            raise RuntimeError(f"{note}: 0x{ram:08X} = 0x{word(ram):08X}, expected 0x{van:08X}")
    p4.patches += patches
    return {"mod_filter_pass": c_pass, "mod_list_rebuild": c_rebuild, "mod_stage_row": p4.stage_row}


# ---------------- LIVE HI-SPEED / LIVE COVER (on with the MOD HI-SPEED / SUDDEN+ / HIDDEN+ rows) ----------------
# Scrolling: every note / bar line record (list [0x800B003C], next +0) keeps its distance to the judge
# line (+20, 16.16 px) and loses the current segment velocity each frame (0x8003E5E0). The velocity
# ring (8 x 8 B at 0x800AFF98, +0 = BPM x speed [0x80094C64]; [0x800B004C] = segment at the judge line,
# [0x800B0048] = look-ahead segment) and the look-ahead distance [0x800AFF88] decide when and where new
# records spawn (0x8003DCB8..: spawn while 0xE00000 - D > look-ahead velocity). Multiplying all of those
# by new / old keeps every arrival time and only rescales the picture; BPM events read the new speed.
# Speed value = 790 * s / 16 (s = 16 x1, + 4 per 0.25; 0x8003CD50).
# Input: the play input loop 0x8003D784 reads each active player's held game bits with
# `jal 0x80017F9C` at 0x8003D7EC (a0 = player; current [0x800AC2E4 + 2p], previous +4; s2 = the
# player's START hold counter, which ends the play at 60 frames in mode [0x800A94B8] == 4 = FREE mode,
# the only mode where the stock game lets you give up). Game bits:
# 0x01..0x10 keys 1..5, 0x40 turntable up / 0x20 down (0x80018568), 0x80 START, 0x100 EFFECT.
HS_LIVE_CALL = 0x8003D7EC
HELD_FN = 0x80017F9C
PAD_CUR = 0x800AC2E4
PLAY_RUN = 0x800B0064       # 1 while the chart plays
SPEED = 0x80094C64
LOOKAHEAD = 0x800AFF88
VEL_RING = 0x800AFF98
NOTE_LIST = 0x800B003C
HS_WHITE, HS_BLACK, HS_START, HS_EFFECT = 0x15, 0x0A, 0x80, 0x100
TT_UP, TT_DOWN = 0x40, 0x20
HS_MIN, HS_MAX = 16, 16 + 4 * len(HISPEED_STEPS)
COVER_STEP = 2              # px per frame while the turntable turns
# Controller type: s16 [0x80075FE0 + 2 * ((cfg >> (2 + 2p)) & 3)], cfg = [0x800A9630] (0x80017B24):
# 0 = standard pad (buttons -> game bits through the map at 0x800AAD10 + 28p, raw pad at
# 0x800AC2CA + 8p, 0x80018304), 1 / 2 = dedicated controllers.
SYS_CFG = 0x800A9630
PAD_TYPES = 0x80075FE0
PAD_RAW = 0x800AC2CA
PAD_MAP = 0x800AAD10
# raw bit of each map entry, 0 = turntable up / 1 = down when it is mapped to the turntable
PAD_MAP_BITS = ((0x1000, 0), (0x4000, 1), (0x8000, 0), (0x2000, 1),  # d-pad up, down, left, right
                (0x0020, 1), (0x0010, 0), (0x0080, 0), (0x0040, 1),  # circle, triangle, square, cross
                (0x0004, 0), (0x0008, 1), (0x0001, 0), (0x0002, 1))  # L1, R1, L2, R2
DOUBLE_TAP = 20             # frames between two START presses that switch the LIVE COVER target
# LIVE numbers (IIDX style), shown while START is held with LIVE on: hi-speed (x2.50), white number
# (cover px * 1000 / 208: SUDDEN+, or HIDDEN+ when only that one is on) and green number (frames a note is
# visible below SUDDEN+ x 10 = 1/600 s: (208 - SUDDEN+ px) << 16 / per-frame distance of the segment at
# the judge line [0x800AFF98 + 8 [0x800B004C]]). Three bank-2 sprites per player (frames built by the
# label builder into HUD_SLOTS extra frames; checked every frame like the cover plates).
HUD_SLOTS = 6
HUD_PRIO = 34                # in front of the cover plates (32)
SEG_AT_LINE = 0x800B004C
HUD_RGB = ((160, 150, 24), (128, 128, 128), (40, 170, 40))  # hi-speed yellow, white, green
HUD_Y = (84, 104, 104)
SPR_DESC2 = 0x8007AD4C + 2 * 48  # bank 2 descriptor (sprite +4)


def live_on(a, p4, dst: str, tmp: str) -> None:
    """dst = nonzero when LIVE is on: HI-SPEED on as the song started, or SUDDEN+ / HIDDEN+ on."""
    st = p4.mod_setting
    a.la(dst, p4.live_hs_on); a.lbu(dst, 0, dst)
    a.la(tmp, st["sudden"]); a.lbu(tmp, 0, tmp); a.nop()
    a.or_(dst, dst, tmp)
    a.la(tmp, st["hidden"]); a.lbu(tmp, 0, tmp); a.nop()
    a.or_(dst, dst, tmp)


def build_hud(p4, cover: dict, frame0: int, bufs: list[int], clut: int) -> int:
    """Returns a stackless cave: a0 = player, v0 = held game bits (both kept); s registers kept."""
    cov = cover["mod_cover_state"]
    assert len(bufs) >= HUD_SLOTS
    sprs = p4.ext.alloc(b"\0" * 4 * HUD_SLOTS, 4)
    sav = p4.ext.alloc(b"\0" * 48, 4)     # ra, v0, a0, s0..s4, lane x, lane w
    strs = p4.ext.alloc(b"\0" * 48, 4)    # 3 x 16 B strings
    tmp = p4.ext.alloc(b"\0" * 12, 4)
    prm = [p4.ext.alloc(struct.pack("<4h", clut, 0, r, 0), 4) for r in (0, 0, 1)]  # green: right-aligned
    prm_tab = p4.ext.alloc(struct.pack("<3I", *prm), 4)
    buf_tab = p4.ext.alloc(struct.pack(f"<{HUD_SLOTS}I", *bufs[:HUD_SLOTS]), 4)

    def utoa(a):  # leaf: a0 = value (>= 0), a1 = dst -> v0 = end (NUL); t0-t3
        a.addu("t0", "a0", "zero"); a.la("t1", tmp + 11); a.addiu("t2", "zero", 10)
        a.label("d")
        a.div("t0", "t2"); a.mflo("t0"); a.mfhi("t3"); a.nop(); a.nop()
        a.addiu("t3", "t3", 48); a.addiu("t1", "t1", -1); a.sb("t3", 0, "t1")
        a.bne("t0", "zero", "d"); a.nop()
        a.la("t2", tmp + 11)
        a.label("c")
        a.lbu("t3", 0, "t1"); a.addiu("t1", "t1", 1)
        a.sb("t3", 0, "a1"); a.addiu("a1", "a1", 1)
        a.bne("t1", "t2", "c"); a.nop()
        a.sb("zero", 0, "a1")
        a.jr("ra"); a.addu("v0", "a1", "zero")

    c_utoa = p4._cave(utoa)

    def hud(a):
        a.la("t9", sav); a.sw("ra", 0, "t9"); a.sw("v0", 4, "t9"); a.sw("a0", 8, "t9")
        for i, r in enumerate(("s0", "s1", "s2", "s3", "s4")):
            a.sw(r, 12 + 4 * i, "t9")
        a.andi("s0", "a0", 1)
        # s1 = visible: playing, START held, LIVE on
        a.addu("s1", "zero", "zero")
        a.la("t0", PLAY_RUN); a.lw("t0", 0, "t0"); a.addiu("t1", "zero", 1)
        a.bne("t0", "t1", "vis"); a.andi("t0", "v0", HS_START)
        a.beq("t0", "zero", "vis"); a.nop()
        live_on(a, p4, "s1", "t1")
        a.label("vis")
        a.beq("s1", "zero", "spr"); a.nop()
        # ---- strings ----
        # hi-speed: s = (speed * 16 + 395) / 790 -> "x" int "." 2 digits
        a.la("t0", SPEED); a.lw("t0", 0, "t0"); a.nop()
        a.sll("t0", "t0", 4); a.addiu("t0", "t0", 395); a.li("t1", 790)
        a.div("t0", "t1"); a.mflo("s2"); a.nop(); a.nop()
        a.la("a1", strs); a.addiu("t0", "zero", ord("x")); a.sb("t0", 0, "a1"); a.addiu("a1", "a1", 1)
        a.jal(c_utoa); a.srl("a0", "s2", 4)
        a.addiu("t0", "zero", ord(".")); a.sb("t0", 0, "v0")
        a.andi("t0", "s2", 15); a.sll("t1", "t0", 4); a.sll("t2", "t0", 3); a.addu("t1", "t1", "t2")
        a.addu("t1", "t1", "t0"); a.srl("t1", "t1", 2)  # frac = 25x / 4 (0, 25, 50, 75, ...)
        a.addiu("t2", "zero", 10); a.div("t1", "t2"); a.mflo("t3"); a.mfhi("t4"); a.nop(); a.nop()
        a.addiu("t3", "t3", 48); a.sb("t3", 1, "v0"); a.addiu("t4", "t4", 48); a.sb("t4", 2, "v0")
        a.sb("zero", 3, "v0")
        # white number: SUDDEN+ px (HIDDEN+ px when SUDDEN+ is off) * 1000 / 208
        a.la("t0", cov); a.lbu("s2", COV_PX, "t0"); a.lbu("t1", COV_PX + 1, "t0"); a.nop()
        a.addu("a0", "s2", "zero")
        a.bne("a0", "zero", "wpx"); a.nop()
        a.addu("a0", "t1", "zero")
        a.label("wpx")
        a.li("t0", 1000); a.mult("a0", "t0"); a.mflo("a0"); a.nop(); a.nop()
        a.addiu("a0", "a0", LANE_PX // 2); a.addiu("t0", "zero", LANE_PX)
        a.div("a0", "t0"); a.mflo("a0"); a.nop(); a.nop()
        a.la("a1", strs + 16); a.jal(c_utoa); a.nop()
        # green number: (208 - SUDDEN+ px) << 16 * 10 / velocity at the judge line
        a.la("t0", SEG_AT_LINE); a.lw("t0", 0, "t0"); a.nop()
        a.andi("t0", "t0", 7); a.sll("t0", "t0", 3); a.la("t1", VEL_RING); a.addu("t1", "t1", "t0")
        a.lw("t1", 0, "t1"); a.addu("a0", "zero", "zero")
        a.blez("t1", "gz"); a.nop()
        a.addiu("t0", "zero", LANE_PX); a.subu("t0", "t0", "s2"); a.sll("t0", "t0", 16)
        a.sll("t2", "t0", 3); a.sll("t0", "t0", 1); a.addu("t0", "t0", "t2")  # x 10
        a.div("t0", "t1"); a.mflo("a0"); a.nop(); a.nop()
        a.slti("t0", "a0", 10000)
        a.bne("t0", "zero", "gz"); a.nop()
        a.li("a0", 9999)
        a.label("gz")
        a.la("a1", strs + 32); a.jal(c_utoa); a.nop()
        # lane x / width of this player's side
        a.jal(LANE_X); a.addiu("a0", "s0", 12)
        a.la("t0", sav); a.sw("v0", 40, "t0")
        a.jal(BAR_W); a.addu("a0", "s0", "zero")
        a.la("t0", sav); a.sw("v0", 44, "t0")
        # ---- sprites ----
        a.label("spr")
        a.addu("s2", "zero", "zero")
        a.label("k")
        a.sll("s4", "s0", 1); a.addu("s4", "s4", "s0"); a.addu("s4", "s4", "s2")  # slot = 3 p + k
        a.sll("t0", "s4", 2); a.la("t1", sprs); a.addu("t1", "t1", "t0"); a.lw("s3", 0, "t1"); a.nop()
        # valid: in use as a sprite of bank 2, our frame and priority
        a.beq("s3", "zero", "inv"); a.nop()
        a.lhu("t0", 28, "s3"); a.addiu("t1", "zero", 1)
        a.bne("t0", "t1", "inv"); a.nop()
        a.lw("t0", 4, "s3"); a.la("t1", SPR_DESC2)
        a.bne("t0", "t1", "inv"); a.nop()
        a.lhu("t0", 10, "s3"); a.addiu("t1", "s4", frame0)
        a.bne("t0", "t1", "inv"); a.nop()
        a.lh("t0", 30, "s3"); a.addiu("t1", "zero", HUD_PRIO)
        a.beq("t0", "t1", "ok"); a.nop()
        a.label("inv"); a.addu("s3", "zero", "zero")
        a.label("ok")
        a.bne("s1", "zero", "show"); a.nop()
        a.beq("s3", "zero", "nk"); a.nop()
        a.addiu("t0", "zero", 1); a.beq("zero", "zero", "nk"); a.sh("t0", 8, "s3")
        a.label("show")
        a.bne("s3", "zero", "have"); a.nop()
        a.jal(p4.c_ensure); a.nop()
        a.addiu("a0", "zero", 2)
        a.jal(SPR_NEW); a.addiu("a1", "s4", frame0)
        a.sll("t0", "s4", 2); a.la("t1", sprs); a.addu("t1", "t1", "t0"); a.sw("v0", 0, "t1")
        a.beq("v0", "zero", "nk"); a.addu("s3", "v0", "zero")
        a.addiu("t0", "zero", HUD_PRIO); a.sh("t0", 30, "s3"); a.sh("zero", 18, "s3")
        a.label("have")
        # colour, text, position (k = 0 hi-speed / 1 white / 2 green)
        a.la("a1", strs); a.sll("t0", "s2", 4); a.addu("a1", "a1", "t0")
        a.sll("t0", "s4", 2); a.la("a2", buf_tab); a.addu("a2", "a2", "t0"); a.lw("a2", 0, "a2")
        a.sll("t0", "s2", 2); a.la("a3", prm_tab); a.addu("a3", "a3", "t0"); a.lw("a3", 0, "a3")
        a.jal(p4.c_build); a.nop()
        a.la("t9", sav); a.lw("t0", 40, "t9"); a.lw("t1", 44, "t9"); a.nop()
        for k in range(3):
            a.addiu("t2", "zero", k)
            a.bne("s2", "t2", f"p{k}"); a.nop()
            r, g, b = HUD_RGB[k]
            a.addiu("t3", "zero", r); a.sb("t3", 56, "s3"); a.addiu("t3", "zero", g); a.sb("t3", 57, "s3")
            a.addiu("t3", "zero", b); a.sb("t3", 58, "s3")
            a.addiu("t3", "zero", HUD_Y[k]); a.sh("t3", 34, "s3")
            if k == 0:    # centred: x + w / 2 - 18
                a.sra("t2", "t1", 1); a.addu("t2", "t2", "t0"); a.addiu("t2", "t2", -18)
            elif k == 1:  # left
                a.addiu("t2", "t0", 4)
            else:         # right
                a.addu("t2", "t0", "t1"); a.addiu("t2", "t2", -4)
            a.sh("t2", 32, "s3")
            a.label(f"p{k}")
        a.sh("zero", 8, "s3")
        a.label("nk")
        a.addiu("s2", "s2", 1); a.slti("t0", "s2", 3)
        a.bne("t0", "zero", "k"); a.nop()
        a.la("t9", sav)
        for i, r in enumerate(("s0", "s1", "s2", "s3", "s4")):
            a.lw(r, 12 + 4 * i, "t9")
        a.lw("ra", 0, "t9"); a.lw("v0", 4, "t9"); a.lw("a0", 8, "t9"); a.nop()
        a.jr("ra"); a.nop()

    return p4._cave(hud)


def build_live(p4, cover: dict, hud: dict | None = None) -> dict:
    """LIVE HI-SPEED (on when the MOD HI-SPEED row was on as the song started): START held + white key (1 / 3 / 5) = +0.25, black key (2 / 4) = -0.25, x1.00 ..
    x8.00 (one speed value for both sides). The value is written back to the MOD HI-SPEED row (x1.00 = OFF).
    LIVE COVER (on with SUDDEN+ / HIDDEN+): START held + turntable moves the SUDDEN+ edge (or HIDDEN+ when only that one is on) the way
    the turntable goes; with both on, START twice switches which one moves. The nearest row value is
    written back. Keys / turntable pressed with START are still judged (as in IIDX).
    With LIVE on, giving up (FREE mode) takes SELECT + START held instead of START alone.
    Stackless, t / a registers only (a0 = player, returns v0 = held bits like 0x80017F9C)."""
    st = p4.mod_setting
    cov, tbl = cover["mod_cover_state"], cover["mod_cover_px"]
    px_min, px_max = COVER_PX[1], COVER_PX[-1]
    c_hud = build_hud(p4, cover, hud["frame0"], hud["bufs"], hud["clut"]) if hud else 0
    live_ra = p4.ext.alloc(b"\0" * 4, 4)
    dir_tab = p4.ext.alloc(b"".join(struct.pack("<2H", b, d) for b, d in PAD_MAP_BITS), 4)

    def scale(a, x):  # x = x * a2 / a1 (a1 > 0), split so that nothing overflows; uses t8, t9
        a.div(x, "a1"); a.mflo("t8"); a.mfhi("t9"); a.nop(); a.nop()
        a.mult("t8", "a2"); a.mflo("t8"); a.nop(); a.nop()
        a.mult("t9", "a2"); a.mflo("t9"); a.nop(); a.nop()
        a.div("t9", "a1"); a.mflo("t9"); a.nop(); a.nop()
        a.addu(x, "t8", "t9")

    def live(a):
        a.andi("t0", "a0", 1); a.sll("a3", "t0", 1)  # t0 = player, a3 = 2 * player
        a.la("t1", PAD_CUR); a.addu("t1", "t1", "a3")
        a.lhu("v0", 0, "t1"); a.lhu("t2", 4, "t1"); a.nop()
        a.xor("t2", "v0", "t2"); a.and_("t2", "v0", "t2")  # t2 = pressed this frame
        a.la("t6", PLAY_RUN); a.lw("t6", 0, "t6"); a.addiu("t7", "zero", 1)
        a.bne("t6", "t7", "ret"); a.nop()
        # give up with LIVE on: the caller counts START-held frames in [s2] (60 = give up, FREE
        # mode only). Zeroing it on every frame without EFFECT makes it SELECT + START held instead.
        live_on(a, p4, "t3", "t4")
        a.beq("t3", "zero", "gu"); a.andi("t3", "v0", HS_EFFECT)
        a.bne("t3", "zero", "gu"); a.nop()
        a.sh("zero", 0, "s2")
        a.label("gu")
        # START twice within DOUBLE_TAP frames: switch the LIVE COVER target
        a.la("t6", cov); a.addu("t6", "t6", "t0"); a.lbu("t7", COV_TAP, "t6")
        a.andi("t3", "t2", HS_START)
        a.bne("t3", "zero", "tap"); a.nop()
        a.slti("t8", "t7", 255)
        a.beq("t8", "zero", "tapd"); a.addiu("t7", "t7", 1)
        a.beq("zero", "zero", "tapd"); a.sb("t7", COV_TAP, "t6")
        a.label("tap")
        a.slti("t8", "t7", DOUBLE_TAP)
        a.beq("t8", "zero", "tapd"); a.sb("zero", COV_TAP, "t6")
        a.la("t8", cov); a.lbu("t9", COV_TARGET, "t8"); a.nop()
        a.xori("t9", "t9", 1); a.sb("t9", COV_TARGET, "t8")
        a.addiu("t9", "zero", 255); a.sb("t9", COV_TAP, "t6")  # a third press starts a new pair
        a.label("tapd")
        a.andi("t3", "v0", HS_START)
        a.beq("t3", "zero", "ret"); a.nop()
        # ---- LIVE HI-SPEED ----
        a.la("t3", p4.live_hs_on); a.lbu("t3", 0, "t3"); a.nop()
        a.beq("t3", "zero", "cov"); a.nop()
        a.andi("t3", "t2", HS_WHITE); a.andi("t4", "t2", HS_BLACK)
        a.or_("t5", "t3", "t4")
        a.beq("t5", "zero", "cov"); a.nop()
        a.sh("zero", 0, "s2")  # (caller's START hold counter)
        a.la("t6", SPEED); a.lw("t7", 0, "t6"); a.nop()
        a.sll("t8", "t7", 4); a.addiu("t8", "t8", 395); a.li("t9", 790)
        a.div("t8", "t9"); a.mflo("a1"); a.nop(); a.nop()   # a1 = s now (rounded)
        a.blez("a1", "cov"); a.addu("a2", "a1", "zero")
        a.beq("t3", "zero", "nup"); a.nop()
        a.addiu("a2", "a2", 4)
        a.label("nup")
        a.beq("t4", "zero", "ndn"); a.nop()
        a.addiu("a2", "a2", -4)
        a.label("ndn")
        a.slti("t8", "a2", HS_MIN)
        a.beq("t8", "zero", "lo"); a.nop()
        a.li("a2", HS_MIN)
        a.label("lo")
        a.slti("t8", "a2", HS_MAX + 1)
        a.bne("t8", "zero", "hi"); a.nop()
        a.li("a2", HS_MAX)
        a.label("hi")
        a.beq("a2", "a1", "cov"); a.nop()
        a.li("t9", 790); a.mult("a2", "t9"); a.mflo("t8"); a.nop(); a.nop()
        a.sra("t8", "t8", 4); a.sw("t8", 0, "t6")
        # MOD row: (s - 16) / 4, 0 = OFF (x1.00)
        a.addiu("t8", "a2", -HS_MIN); a.sra("t8", "t8", 2)
        a.la("t9", st["hispeed"]); a.sb("t8", 0, "t9")
        # look-ahead distance and the velocity ring
        a.la("t6", LOOKAHEAD); a.lw("t5", 0, "t6"); a.nop()
        scale(a, "t5"); a.sw("t5", 0, "t6")
        a.la("t6", VEL_RING); a.li("t7", 8)
        a.label("ring"); a.lw("t5", 0, "t6"); a.nop()
        scale(a, "t5"); a.sw("t5", 0, "t6")
        a.addiu("t7", "t7", -1)
        a.bne("t7", "zero", "ring"); a.addiu("t6", "t6", 8)
        # every live record
        a.la("t6", NOTE_LIST); a.lw("t6", 0, "t6"); a.nop()
        a.label("rec")
        a.beq("t6", "zero", "cov"); a.nop()
        a.lw("t5", 20, "t6"); a.nop()
        scale(a, "t5"); a.sw("t5", 20, "t6")
        a.lw("t6", 0, "t6"); a.beq("zero", "zero", "rec"); a.nop()
        # ---- LIVE COVER ----
        a.label("cov")
        # (both covers off: the target check below returns)
        a.andi("t4", "v0", TT_UP | TT_DOWN)
        a.beq("t4", "zero", "ret"); a.nop()
        # direction: a1 = up, a2 = down. Dedicated controllers (type != 0): the d-pad state machine's
        # 0x40 / 0x20. Standard pad (type 0): every turntable button gives 0x20, so the raw button
        # decides (left / top buttons up, right / bottom ones down) via the player's button map.
        a.la("t9", SYS_CFG); a.lw("t9", 0, "t9"); a.nop()
        a.beq("t0", "zero", "tp0"); a.srl("t8", "t9", 2)
        a.srl("t8", "t9", 4)
        a.label("tp0")
        a.andi("t8", "t8", 3); a.sll("t8", "t8", 1); a.la("t9", PAD_TYPES); a.addu("t9", "t9", "t8")
        a.lh("t8", 0, "t9")
        a.andi("a1", "v0", TT_UP); a.andi("a2", "v0", TT_DOWN)
        a.bne("t8", "zero", "dird"); a.nop()
        a.addu("a1", "zero", "zero"); a.addu("a2", "zero", "zero")
        a.sll("t8", "t0", 3); a.la("t9", PAD_RAW); a.addu("t9", "t9", "t8"); a.lhu("t9", 0, "t9")
        a.sll("t4", "t0", 5); a.sll("t5", "t0", 2); a.subu("t4", "t4", "t5")
        a.la("t8", PAD_MAP); a.addu("t8", "t8", "t4")
        a.la("t5", dir_tab); a.addiu("t6", "zero", len(PAD_MAP_BITS))
        a.label("ml")
        a.lhu("t4", 0, "t5"); a.lhu("t7", 2, "t5"); a.nop()
        a.and_("t4", "t4", "t9")
        a.beq("t4", "zero", "mn"); a.nop()
        a.lhu("t4", 0, "t8"); a.nop()
        a.andi("t4", "t4", TT_UP | TT_DOWN)
        a.beq("t4", "zero", "mn"); a.nop()
        a.beq("t7", "zero", "mup"); a.nop()
        a.beq("zero", "zero", "mn"); a.addiu("a2", "zero", 1)
        a.label("mup"); a.addiu("a1", "zero", 1)
        a.label("mn")
        a.addiu("t5", "t5", 4); a.addiu("t8", "t8", 2); a.addiu("t6", "t6", -1)
        a.bne("t6", "zero", "ml"); a.nop()
        a.label("dird")
        a.la("t5", cov); a.lbu("t6", COV_TARGET, "t5"); a.nop()
        a.andi("t6", "t6", 1)
        a.addu("t7", "t5", "t6"); a.lbu("t8", COV_PX, "t7"); a.nop()
        a.bne("t8", "zero", "tgt"); a.nop()
        a.xori("t6", "t6", 1)  # the target cover is off: the other one
        a.addu("t7", "t5", "t6"); a.lbu("t8", COV_PX, "t7"); a.nop()
        a.beq("t8", "zero", "ret"); a.nop()
        a.label("tgt")  # t6 = 0 SUDDEN+ / 1 HIDDEN+, t7 = &px, t8 = px
        a.sh("zero", 0, "s2")
        a.addiu("t9", "zero", COVER_STEP)
        a.beq("t6", "zero", "sd"); a.nop()
        a.subu("t9", "zero", "t9")  # HIDDEN+: the edge is at 208 - px
        a.label("sd")
        a.beq("a1", "zero", "dn"); a.nop()
        a.subu("t8", "t8", "t9")  # up: edge up
        a.label("dn")
        a.beq("a2", "zero", "cl"); a.nop()
        a.addu("t8", "t8", "t9")  # down: edge down
        a.label("cl")
        a.slti("t4", "t8", px_min)
        a.beq("t4", "zero", "c1"); a.nop()
        a.addiu("t8", "zero", px_min)
        a.label("c1")
        a.slti("t4", "t8", px_max + 1)
        a.bne("t4", "zero", "c2"); a.nop()
        a.addiu("t8", "zero", px_max)
        a.label("c2")
        a.sb("t8", COV_PX, "t7")
        # nearest row: (px * 20 + 104) / 208 = 5 % steps, 1 .. len(COVER_PCT)
        a.sll("t4", "t8", 4); a.sll("t9", "t8", 2); a.addu("t4", "t4", "t9"); a.addiu("t4", "t4", LANE_PX // 2)
        a.addiu("t9", "zero", LANE_PX)
        a.div("t4", "t9"); a.mflo("t4"); a.nop(); a.nop()
        a.bne("t4", "zero", "r1"); a.nop()
        a.addiu("t4", "zero", 1)
        a.label("r1")
        a.slti("t9", "t4", len(COVER_PCT) + 1)
        a.bne("t9", "zero", "r2"); a.nop()
        a.addiu("t4", "zero", len(COVER_PCT))
        a.label("r2")
        a.addu("t9", "t5", "t6"); a.sb("t4", COV_IDX, "t9")  # same index: the frame sync keeps px
        a.la("t9", st["sudden"])
        a.beq("t6", "zero", "wr"); a.nop()
        a.la("t9", st["hidden"])
        a.label("wr")
        a.sb("t4", 0, "t9")
        a.label("ret")
        if c_hud:
            a.la("t9", live_ra); a.sw("ra", 0, "t9")
            a.jal(c_hud); a.nop()
            a.la("t9", live_ra); a.lw("ra", 0, "t9"); a.nop()
        a.jr("ra"); a.nop()

    c = p4._cave(live)

    def word(ram):
        return struct.unpack_from("<I", p4.exe, ram - 0x80010000 + 0x800)[0]

    patches = [(HS_LIVE_CALL, jal_word(HELD_FN), jal_word(c), "mod: LIVE HI-SPEED / LIVE COVER (START + keys / TT)")]
    for ram, van, _new, note in patches:
        if word(ram) != van:
            raise RuntimeError(f"{note}: 0x{ram:08X} = 0x{word(ram):08X}, expected 0x{van:08X}")
    p4.patches += patches
    return {"mod_live": c, "mod_hud": c_hud}
