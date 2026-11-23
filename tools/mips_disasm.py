#!/usr/bin/env python3
"""Minimal clean-room MIPS R3000A (PS1) disassembler for PS-X EXE analysis.

Usage:
  python tools/mips_disasm.py <exe_file> <ram_start> <ram_end>
  python tools/mips_disasm.py --bin <disc.bin> --file SLPM_870.12 0x80014BF8 0x800158F8

Also exposes `disasm_word(word, pc)` / `disasm_range(exe_bytes, start, end)` for reuse
(Phase 3 TOC loader patching / Phase 4 song-limit analysis).
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

REG = [
    "zero", "at", "v0", "v1", "a0", "a1", "a2", "a3",
    "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7",
    "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7",
    "t8", "t9", "k0", "k1", "gp", "sp", "fp", "ra",
]

PSX_EXE_HEADER = 0x800


def exe_t_addr(exe: bytes) -> int:
    return struct.unpack_from("<I", exe, 0x18)[0]


def ram_to_off(exe: bytes, ram: int) -> int:
    return ram - exe_t_addr(exe) + PSX_EXE_HEADER


def off_to_ram(exe: bytes, off: int) -> int:
    return off - PSX_EXE_HEADER + exe_t_addr(exe)


def _s16(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v


def disasm_word(w: int, pc: int) -> str:
    op = w >> 26
    rs = (w >> 21) & 31
    rt = (w >> 16) & 31
    rd = (w >> 11) & 31
    sa = (w >> 6) & 31
    fn = w & 63
    imm = w & 0xFFFF
    simm = _s16(imm)
    tgt = ((pc + 4) & 0xF0000000) | ((w & 0x03FFFFFF) << 2)
    br = (pc + 4 + (simm << 2)) & 0xFFFFFFFF
    R = REG
    if w == 0:
        return "nop"
    if op == 0:
        if fn == 0x00:
            return f"sll {R[rd]}, {R[rt]}, {sa}"
        if fn == 0x02:
            return f"srl {R[rd]}, {R[rt]}, {sa}"
        if fn == 0x03:
            return f"sra {R[rd]}, {R[rt]}, {sa}"
        if fn == 0x04:
            return f"sllv {R[rd]}, {R[rt]}, {R[rs]}"
        if fn == 0x06:
            return f"srlv {R[rd]}, {R[rt]}, {R[rs]}"
        if fn == 0x07:
            return f"srav {R[rd]}, {R[rt]}, {R[rs]}"
        if fn == 0x08:
            return f"jr {R[rs]}"
        if fn == 0x09:
            return f"jalr {R[rd]}, {R[rs]}"
        if fn == 0x0C:
            return "syscall"
        if fn == 0x0D:
            return "break"
        if fn == 0x10:
            return f"mfhi {R[rd]}"
        if fn == 0x11:
            return f"mthi {R[rs]}"
        if fn == 0x12:
            return f"mflo {R[rd]}"
        if fn == 0x13:
            return f"mtlo {R[rs]}"
        names = {
            0x18: "mult", 0x19: "multu", 0x1A: "div", 0x1B: "divu",
        }
        if fn in names:
            return f"{names[fn]} {R[rs]}, {R[rt]}"
        names3 = {
            0x20: "add", 0x21: "addu", 0x22: "sub", 0x23: "subu", 0x24: "and",
            0x25: "or", 0x26: "xor", 0x27: "nor", 0x2A: "slt", 0x2B: "sltu",
        }
        if fn in names3:
            if fn == 0x21 and rt == 0:
                return f"move {R[rd]}, {R[rs]}"
            return f"{names3[fn]} {R[rd]}, {R[rs]}, {R[rt]}"
        return f".word 0x{w:08X}"
    if op == 1:
        nm = {0: "bltz", 1: "bgez", 16: "bltzal", 17: "bgezal"}.get(rt, "regimm?")
        return f"{nm} {R[rs]}, 0x{br:08X}"
    if op == 2:
        return f"j 0x{tgt:08X}"
    if op == 3:
        return f"jal 0x{tgt:08X}"
    if op == 4:
        if rs == 0 and rt == 0:
            return f"b 0x{br:08X}"
        return f"beq {R[rs]}, {R[rt]}, 0x{br:08X}"
    if op == 5:
        return f"bne {R[rs]}, {R[rt]}, 0x{br:08X}"
    if op == 6:
        return f"blez {R[rs]}, 0x{br:08X}"
    if op == 7:
        return f"bgtz {R[rs]}, 0x{br:08X}"
    if op == 8:
        return f"addi {R[rt]}, {R[rs]}, {simm}"
    if op == 9:
        if rs == 0:
            return f"li {R[rt]}, {simm}"
        return f"addiu {R[rt]}, {R[rs]}, {simm}"
    if op == 0x0A:
        return f"slti {R[rt]}, {R[rs]}, {simm}"
    if op == 0x0B:
        return f"sltiu {R[rt]}, {R[rs]}, {simm}"
    if op == 0x0C:
        return f"andi {R[rt]}, {R[rs]}, 0x{imm:X}"
    if op == 0x0D:
        return f"ori {R[rt]}, {R[rs]}, 0x{imm:X}"
    if op == 0x0E:
        return f"xori {R[rt]}, {R[rs]}, 0x{imm:X}"
    if op == 0x0F:
        return f"lui {R[rt]}, 0x{imm:04X}"
    if op in (0x10, 0x12):
        cop = op - 0x10
        if rs == 0:
            return f"mfc{cop} {R[rt]}, ${rd}"
        if rs == 2:
            return f"cfc{cop} {R[rt]}, ${rd}"
        if rs == 4:
            return f"mtc{cop} {R[rt]}, ${rd}"
        if rs == 6:
            return f"ctc{cop} {R[rt]}, ${rd}"
        if op == 0x10 and fn == 0x10:
            return "rfe"
        return f"cop{cop} 0x{w & 0x1FFFFFF:07X}"
    mem = {
        0x20: "lb", 0x21: "lh", 0x22: "lwl", 0x23: "lw", 0x24: "lbu", 0x25: "lhu",
        0x26: "lwr", 0x28: "sb", 0x29: "sh", 0x2A: "swl", 0x2B: "sw", 0x2E: "swr",
        0x32: "lwc2", 0x3A: "swc2",
    }
    if op in mem:
        rname = f"${rt}" if op in (0x32, 0x3A) else R[rt]
        return f"{mem[op]} {rname}, {simm}({R[rs]})"
    return f".word 0x{w:08X}"


def disasm_range(exe: bytes, start: int, end: int) -> list[tuple[int, int, str]]:
    """Return [(ram_addr, word, text)] for RAM range [start, end)."""
    out = []
    for pc in range(start, end, 4):
        off = ram_to_off(exe, pc)
        w = struct.unpack_from("<I", exe, off)[0]
        out.append((pc, w, disasm_word(w, pc)))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exe", nargs="?", help="PS-X EXE file (omit with --bin)")
    ap.add_argument("start", type=lambda s: int(s, 0))
    ap.add_argument("end", type=lambda s: int(s, 0))
    ap.add_argument("--bin", help="Read the EXE from this Mode 2/2352 disc image")
    ap.add_argument("--file", default="SLPM_870.12", help="EXE name inside --bin")
    args = ap.parse_args(argv)
    if args.bin:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from psx_iso import PsxBinImage

        with PsxBinImage(args.bin) as img:
            files = {e.name: e for e in img.list_files()}
            exe = img.read_file_form1(files[args.file])
    else:
        exe = Path(args.exe).read_bytes()
    for pc, w, txt in disasm_range(exe, args.start, args.end):
        print(f"{pc:08X}: {w:08X}  {txt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
