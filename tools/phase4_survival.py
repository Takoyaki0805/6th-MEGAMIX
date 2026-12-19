#!/usr/bin/env python3
"""SURVIVAL mode (after the CS beatmania APPEND 5thMIX hidden mode): every song once, back to back,
with the EXPERT+ gauge (DANGER when empty, one cell back after each cleared stage).

The main menu's DISC CHANGE item (not needed: every song is on this disc) starts it.

Main menu (scene 1, 0x80018C04): 0x800283B4() returns the chosen item; item 7 = DISC CHANGE goes to
scene 9 (0x800397D4). The cave turns item 7 into item 0 (GAME START -> scene 2, the mode select where
players join) with the SURVIVAL flag set; any other decided item clears the flag.

Mode select (scene 2, 0x800190E0): 0x8003B220() returns 1 (NORMAL), 3 (EXPERT) or 7 (EXPERT+, after
0x80026E2C(0 EXPERT+ / 1 ORIGINAL)). With the flag set, a decided 1 / 3 / 7 becomes EXPERT+ (course
flag 0), so 0x800190A4(7, 3, 7) runs scene 7 (0x80026F80).

Scene 7, state 2 (0x80027098) picks the stage's song: [0x800AC28C] = stage, stage >= 9 sets the final
flag (0x80038160(1) -> [0x800AC888]), the course table 0x80010AF8 gives (diff, song). With the flag set
the cave takes (song, diff) from the SURVIVAL list instead and sets the final flag on the last entry.

Stage advance (0x80027498): stage++, then 0x80038150() (final flag) ends the course. The per-stage
record array 0x800AC0F8 (10 x 40 B, written by 0x8003834C with the stage and a per-player counter
0x800AC864) ends right before the stage variable, and the course panel reads objects by stage, so the
game's stage number cycles 1..9 in SURVIVAL (never 0 again: stage 0 initialises the gauge / scores) and
the per-player counters are set to the stage before each record. The real position is the cave's index.

No cave uses the stack (HANDOFF pitfall 13); return addresses go to a BSS word.
"""

from __future__ import annotations

import struct

from mips_asm import jal_word
from phase4_songs import J, NOP, _word_patch

MAIN_MENU_CALL = 0x80018DAC     # jal 0x800283B4 (main menu item)
MAIN_MENU_ITEM = 0x800283B4
DISC_CHANGE_ITEM = 7
MODE_MENU_CALL = 0x8001919C     # jal 0x8003B220 (mode select result)
MODE_MENU = 0x8003B220
COURSE_FLAG_SET = 0x80026E2C    # a0: 0 EXPERT+ / 1 ORIGINAL EXPERT+
FETCH = 0x80027098              # scene 7 state 2: lui s0, 0x800B / lh v0, -15732(s0)
FETCH_BACK = 0x800270A0
FETCH_DONE = 0x80027128         # addiu v1, s1, -16432 (state = 3)
ADVANCE_CALL = 0x800274A4       # jal 0x80038150 (delay: sh v0 = stage + 1)
FINAL_GET = 0x80038150
RECORD_CALL = 0x8002744C        # jal 0x8003834C (a1 = stage)
RECORD = 0x8003834C
STAGE = 0x800AC28C              # s16
FINAL = 0x800AC888              # s16, 0x80038160 / 0x80038150
STAGE_FLAG = 0x800AC860         # 0x800385A4(0) in the vanilla fetch
REC_COUNT = 0x800AC864          # s16 x 2 (players): record slot per player (0x80038380)
PLAYED_SONG = 0x800A94A4
DIFF_SET = 0x80038830           # a0 = difficulty
WRAP = 9                        # game stage number cycles 1..9


def build_survival(p4, entries: list[tuple[int, int]]) -> dict:
    """`entries` = [(song id, difficulty 0..2)] in play order."""
    n = len(entries)
    assert 0 < n < 0x8000
    lst = p4.ext.alloc(b"".join(struct.pack("<2H", s, d) for s, d in entries), 4)
    flag = p4.bss.alloc(2, 2)
    idx = p4.bss.alloc(2, 2)
    ra_save = p4.bss.alloc(4, 4)

    def main_menu(a):  # replaces jal 0x800283B4
        a.la("t0", ra_save); a.sw("ra", 0, "t0")
        a.jal(MAIN_MENU_ITEM); a.nop()
        a.la("t0", ra_save); a.lw("ra", 0, "t0")
        a.la("t1", flag)
        a.addiu("t2", "zero", DISC_CHANGE_ITEM)
        a.bne("v0", "t2", "other"); a.nop()
        a.addiu("t2", "zero", 1); a.sh("t2", 0, "t1")
        a.la("t1", idx); a.sh("zero", 0, "t1")
        a.jr("ra"); a.addu("v0", "zero", "zero")        # -> GAME START (mode select)
        a.label("other")
        a.slt("t2", "v0", "zero")
        a.bne("t2", "zero", "ret"); a.nop()             # nothing decided yet
        a.sh("zero", 0, "t1")
        a.label("ret")
        a.jr("ra"); a.nop()

    def mode_menu(a):  # replaces jal 0x8003B220
        a.la("t0", ra_save); a.sw("ra", 0, "t0")
        a.jal(MODE_MENU); a.nop()
        a.la("t1", flag); a.lh("t1", 0, "t1"); a.nop()
        a.beq("t1", "zero", "ret"); a.nop()
        a.addiu("t2", "zero", 1)
        a.beq("v0", "t2", "surv"); a.addiu("t2", "zero", 3)
        a.beq("v0", "t2", "surv"); a.addiu("t2", "zero", 7)
        a.bne("v0", "t2", "ret"); a.nop()
        a.label("surv")
        a.jal(COURSE_FLAG_SET); a.addu("a0", "zero", "zero")
        a.addiu("v0", "zero", 7)
        a.label("ret")
        a.la("t0", ra_save); a.lw("ra", 0, "t0"); a.nop()
        a.jr("ra"); a.nop()

    def fetch(a):  # j from scene 7 state 2 (ra is reloaded from the stack by the scene function)
        a.la("t1", flag); a.lh("t1", 0, "t1"); a.nop()
        a.bne("t1", "zero", "surv"); a.nop()
        a.lui("s0", 0x800B); a.lh("v0", STAGE - 0x800B0000, "s0")
        a.j(FETCH_BACK); a.nop()
        a.label("surv")
        a.lui("s0", 0x800B)
        a.la("t1", idx); a.lhu("t2", 0, "t1"); a.nop()
        a.addiu("t3", "zero", n - 1)
        a.slt("t3", "t2", "t3")
        a.bne("t3", "zero", "notlast"); a.nop()
        a.addiu("t3", "zero", 1); a.sh("t3", FINAL - 0x800B0000, "s0")   # final flag
        a.label("notlast")
        a.sh("zero", STAGE_FLAG - 0x800B0000, "s0")                      # 0x800385A4(0)
        a.sll("t2", "t2", 2); a.la("t3", lst); a.addu("t3", "t3", "t2")
        a.lhu("t4", 0, "t3"); a.lhu("a0", 2, "t3")
        a.lui("t5", 0x800B); a.sw("t4", PLAYED_SONG - 0x800B0000, "t5")
        a.jal(DIFF_SET); a.nop()
        a.j(FETCH_DONE); a.nop()

    def advance(a):  # replaces jal 0x80038150; delay slot stored v0 = stage + 1
        a.la("t1", flag); a.lh("t1", 0, "t1"); a.nop()
        a.beq("t1", "zero", "orig"); a.nop()
        a.la("t1", idx); a.lhu("t2", 0, "t1"); a.nop()
        a.addiu("t2", "t2", 1); a.sh("t2", 0, "t1")
        a.slti("t3", "v0", WRAP + 1)
        a.bne("t3", "zero", "orig"); a.nop()
        a.addiu("t3", "zero", 1)
        a.lui("t4", 0x800B); a.sh("t3", STAGE - 0x800B0000, "t4")
        a.label("orig")
        a.j(FINAL_GET); a.nop()

    def record(a):  # replaces jal 0x8003834C (a1 = stage)
        a.la("t1", flag); a.lh("t1", 0, "t1"); a.nop()
        a.beq("t1", "zero", "orig"); a.nop()
        a.lui("t2", 0x800B)
        a.sh("a1", REC_COUNT - 0x800B0000, "t2"); a.sh("a1", REC_COUNT + 2 - 0x800B0000, "t2")
        a.label("orig")
        a.j(RECORD); a.nop()

    e = p4.exe
    c_main, c_mode = p4._cave(main_menu), p4._cave(mode_menu)
    c_fetch, c_adv, c_rec = p4._cave(fetch), p4._cave(advance), p4._cave(record)
    p4.patches += [
        _word_patch(e, MAIN_MENU_CALL, jal_word(MAIN_MENU_ITEM), jal_word(c_main), "survival: DISC CHANGE -> SURVIVAL"),
        _word_patch(e, MODE_MENU_CALL, jal_word(MODE_MENU), jal_word(c_mode), "survival: mode select -> EXPERT+"),
        _word_patch(e, FETCH, 0x3C10800B, J(c_fetch), "survival: stage song from the list"),
        _word_patch(e, FETCH + 4, 0x8602C28C, NOP, "survival: (delay slot)"),
        _word_patch(e, ADVANCE_CALL, jal_word(FINAL_GET), jal_word(c_adv), "survival: stage advance (index, stage 1..9)"),
        _word_patch(e, RECORD_CALL, jal_word(RECORD), jal_word(c_rec), "survival: stage record counters"),
    ]
    return {"survival_list": lst, "survival_n": n, "survival_flag": flag, "survival_idx": idx}
