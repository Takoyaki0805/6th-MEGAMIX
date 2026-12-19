#!/usr/bin/env python3
"""Minimal clean-room MIPS R3000A assembler for small SLPM_870.12 code caves.

Usage:
    a = Asm(base=0x800CB000)
    a.label("top"); a.addiu("sp", "sp", -32); a.jal(0x800568B8); a.nop(); a.beq("t0", "zero", "top"); ...
    code = a.assemble()  # bytes (little endian), branches/labels resolved

Only the instructions needed by the patches are implemented. Branch / jump delay slots are the
caller's responsibility (emit a nop or a useful instruction right after).
"""

from __future__ import annotations

import struct

REGS = {n: i for i, n in enumerate(
    "zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra".split()
)}


def hi_lo(addr: int) -> tuple[int, int]:
    """Split an address for `lui hi` + signed 16-bit `lo` (addiu / load / store offset)."""
    lo = addr & 0xFFFF
    if lo >= 0x8000:
        lo -= 0x10000
    return ((addr - lo) >> 16) & 0xFFFF, lo


class Asm:
    def __init__(self, base: int):
        self.base = base
        self.items: list = []  # int words or (kind, ...) fixups
        self.labels: dict[str, int] = {}

    @property
    def pc(self) -> int:
        return self.base + 4 * len(self.items)

    def label(self, name: str) -> int:
        if name in self.labels:
            raise ValueError(f"duplicate label {name}")
        self.labels[name] = self.pc
        return self.pc

    def word(self, w: int) -> None:
        self.items.append(w & 0xFFFFFFFF)

    # --- encoders ---
    def _i(self, op: int, rs: str, rt: str, imm: int) -> None:
        if not -0x8000 <= imm <= 0xFFFF:
            raise ValueError(f"imm out of range: {imm}")
        self.word((op << 26) | (REGS[rs] << 21) | (REGS[rt] << 16) | (imm & 0xFFFF))

    def _r(self, rs: str, rt: str, rd: str, sa: int, fn: int) -> None:
        self.word((REGS[rs] << 21) | (REGS[rt] << 16) | (REGS[rd] << 11) | (sa << 6) | fn)

    def nop(self): self.word(0)
    def addiu(self, rt, rs, imm): self._i(9, rs, rt, imm)
    def slti(self, rt, rs, imm): self._i(10, rs, rt, imm)
    def sltiu(self, rt, rs, imm): self._i(11, rs, rt, imm)
    def andi(self, rt, rs, imm): self._i(12, rs, rt, imm)
    def ori(self, rt, rs, imm): self._i(13, rs, rt, imm)
    def xori(self, rt, rs, imm): self._i(14, rs, rt, imm)
    def lui(self, rt, imm): self._i(15, "zero", rt, imm)
    def lb(self, rt, off, rs): self._i(32, rs, rt, off)
    def lh(self, rt, off, rs): self._i(33, rs, rt, off)
    def lw(self, rt, off, rs): self._i(35, rs, rt, off)
    def lbu(self, rt, off, rs): self._i(36, rs, rt, off)
    def lhu(self, rt, off, rs): self._i(37, rs, rt, off)
    def sb(self, rt, off, rs): self._i(40, rs, rt, off)
    def sh(self, rt, off, rs): self._i(41, rs, rt, off)
    def sw(self, rt, off, rs): self._i(43, rs, rt, off)
    def sll(self, rd, rt, sa): self._r("zero", rt, rd, sa, 0)
    def sra(self, rd, rt, sa): self._r("zero", rt, rd, sa, 3)
    def jr(self, rs): self._r(rs, "zero", "zero", 0, 8)
    def jalr(self, rs): self._r(rs, "zero", "ra", 0, 9)
    def addu(self, rd, rs, rt): self._r(rs, rt, rd, 0, 33)
    def subu(self, rd, rs, rt): self._r(rs, rt, rd, 0, 35)
    def sltu(self, rd, rs, rt): self._r(rs, rt, rd, 0, 43)
    def slt(self, rd, rs, rt): self._r(rs, rt, rd, 0, 42)
    def srl(self, rd, rt, sa): self._r("zero", rt, rd, sa, 2)
    def and_(self, rd, rs, rt): self._r(rs, rt, rd, 0, 36)
    def or_(self, rd, rs, rt): self._r(rs, rt, rd, 0, 37)
    def xor(self, rd, rs, rt): self._r(rs, rt, rd, 0, 38)
    # HI/LO: mflo / mfhi interlock on a running mult / div, but the two instructions after an
    # mflo / mfhi must not be another mult / div (R3000 hazard) -- the caller keeps that gap.
    def mult(self, rs, rt): self._r(rs, rt, "zero", 0, 24)
    def div(self, rs, rt): self._r(rs, rt, "zero", 0, 26)
    def mfhi(self, rd): self._r("zero", "zero", rd, 0, 16)
    def mflo(self, rd): self._r("zero", "zero", rd, 0, 18)
    def move(self, rd, rs): self.addu(rd, rs, "zero")

    def li(self, rt, imm):
        if -0x8000 <= imm < 0x8000:
            self.addiu(rt, "zero", imm)
        else:
            hi, lo = hi_lo(imm)
            self.lui(rt, hi)
            self.addiu(rt, rt, lo)

    def la(self, rt, addr):
        hi, lo = hi_lo(addr)
        self.lui(rt, hi)
        self.addiu(rt, rt, lo)

    def j(self, target: int): self.word((2 << 26) | ((target >> 2) & 0x3FFFFFF))
    def jal(self, target: int): self.word((3 << 26) | ((target >> 2) & 0x3FFFFFF))

    def _branch(self, op, rs, rt, label):
        self.items.append(("br", op, rs, rt, label))

    def beq(self, rs, rt, label): self._branch(4, rs, rt, label)
    def bne(self, rs, rt, label): self._branch(5, rs, rt, label)
    def blez(self, rs, label): self._branch(6, rs, "zero", label)

    def assemble(self) -> bytes:
        out = bytearray()
        for i, it in enumerate(self.items):
            if isinstance(it, tuple):
                _, op, rs, rt, label = it
                if label not in self.labels:
                    raise ValueError(f"undefined label {label}")
                off = (self.labels[label] - (self.base + 4 * i + 4)) >> 2
                if not -0x8000 <= off < 0x8000:
                    raise ValueError("branch out of range")
                w = (op << 26) | (REGS[rs] << 21) | (REGS[rt] << 16) | (off & 0xFFFF)
            else:
                w = it
            out += struct.pack("<I", w)
        return bytes(out)


def jal_word(target: int) -> int:
    return (3 << 26) | ((target >> 2) & 0x3FFFFFF)
