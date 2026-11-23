#!/usr/bin/env python3
"""
Universal BGA1 VM Bytecode & BGA2 EPD Analyzer / Translator for PS1 5-Key `beatmania` -> `6thMIX + CORE REMIX`.

Supports all 4 BGA1 VM revisions across the series:
- Rev A (`2ndMIX`, `YebisuMIX`, `3rdMIX`, `GOTTAMIX`, `4thMIX`; 73 VM ops)
- Rev B (`5thMIX`; 103 VM ops)
- Rev C (`GOTTAMIX2`, `ClubMIX`, `THE SOUND OF TOKYO`; 105 VM ops)
- Rev D (`6thMIX + CORE REMIX`; 108 VM ops — target engine)

Between Rev A/B/C and Rev D, `6thMIX` inserted 2 VM opcodes at `0x0D..0x0E` and 1 opcode
at `0x18`, shifting opcodes `0x0D..0x15` by `+2` and `>= 0x16` by `+3`.
Rev B/C instruction byte lengths are 100% identical to Rev D, allowing direct in-place
opcode translation. Rev A differs in byte length for `opA 0x15` (`12B -> 16B`, expanding
two signed 16-bit bounds to 32-bit `eval` words for `op6 0x17`) and `opA 0x3C` (`4B` no-op
mapped cleanly to `4B` no-op `op6 0x01`), requiring full BGA1 offset relocation.

Also upgrades Early-Gen (`2ndMIX`..`GOTTAMIX`) BGA2 EPD sprite/animation directory offset
tables from `u16` (`(tot + (tot & 1)) * 2` bytes) to `6thMIX` `u32` (`(tot + (tot & 1)) * 4` bytes).
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from psx_iso import FORM1_DATA_SIZE, PsxBinImage
from source_discs import SOURCE_DIR, disc_path  # noqa: E402

DEFAULT_SOURCE_DIR = SOURCE_DIR
DEFAULT_CATALOG_PATH = (
    Path(__file__).resolve().parent.parent / "docs" / "all_songs_catalog.md"
)

# Verified 6thMIX (Rev D) BGA1 VM fixed instruction byte lengths keyed by 6thMIX opcode.
BGA1_VM_OP_LEN_6TH: dict[int, int] = {
    0: 4,
    1: 4,
    2: 8,
    3: 8,
    4: 4,
    6: 16,
    7: 16,
    8: 8,
    9: 8,
    10: 8,
    11: 8,
    12: 36,
    13: 520,
    14: 12,
    18: 4,
    19: 12,
    21: 4,
    22: 8,
    23: 16,
    24: 16,
    25: 8,
    27: 20,
    28: 4,
    29: 8,
    30: 8,
    31: 12,
    36: 12,
    37: 8,
    38: 8,
    44: 8,
    45: 8,
    46: 8,
    47: 8,
    51: 4,
    52: 4,
    54: 8,
    55: 4,
    56: 4,
    57: 4,
    59: 4,
    60: 4,
    61: 4,
    62: 4,
    63: 8,
    64: 516,
    65: 8,
    66: 8,
    67: 4,
    68: 4,
    69: 4,
    70: 20,
    71: 4,
    72: 8,
    73: 8,
    74: 4,
    75: 4,
    76: 8,
    77: 8,
    78: 4,
    79: 4,
    80: 4,
    81: 4,
    82: 12,
    83: 8,
    84: 8,
    85: 8,
    87: 16,
    88: 4,
    89: 8,
    90: 12,
    91: 12,
    92: 4,
    93: 20,
    94: 12,
    95: 12,
    96: 12,
    97: 4,
    98: 4,
    99: 28,
    100: 28,
    101: 16,
    102: 16,
    103: 8,
    104: 4,
    105: 12,
    106: 24,
    107: 4,
}

# Rev A (2ndMIX..4thMIX) differs in byte length for opA 0x15 (op6 0x17) and opA 0x3C (op6 0x3F).
BGA1_VM_OP_LEN_REVA: dict[int, int] = {
    **BGA1_VM_OP_LEN_6TH,
    0x17: 12,
    0x3F: 4,
}

LEGACY_DISC_SPECS: list[tuple[str, str, int, bool]] = [
    ("2ndmix", "beatmania.bin", 0, True),
    ("yebisumix", "YebisuMIX.bin", 0, True),
    ("3rdmix", "3rdMIX.bin", 0, True),
    ("gottamix", "GOTTAMIX.BIN", 0, True),
    ("4thmix", "4thMIX.bin", 10000, True),
    ("5thmix", "5thMIX.bin", 10000, False),
    ("best_hits", "BEST HITS.BIN", 0, False),
    ("gottamix2", "GOTTAMIX2.BIN", 10000, False),
    ("clubmix", "ClubMIX.BIN", 10000, False),
    ("dreams_come_true", "featuring DREAMS COME TRUE.bin", 0, False),
    ("sound_of_tokyo", "THE SOUND OF TOKYO.BIN", 0, False),
]


def translate_legacy_to_6th_bga_op(op: int) -> int:
    """Map a Rev A/B/C BGA1 VM opcode index to its 6thMIX (Rev D) equivalent."""
    if op <= 0x0C:
        return op
    if op <= 0x15:
        return op + 2
    return op + 3


def _iter_bga1_header_root_positions(buf: bytes | bytearray) -> list[int]:
    """Return the byte offset in `buf` of every non-zero u32 script entry in s1/s2/s3."""
    u32s = struct.unpack_from(f"<{len(buf) // 4}I", buf, 0)
    ptrs: list[int] = []
    i = 2
    while i < len(u32s) and u32s[i] != 0:
        ptrs.append(u32s[i])
        i += 1

    positions: list[int] = []
    for p in ptrs:
        if p >= len(u32s):
            continue
        cur = p
        for _group in range(3):
            if cur >= len(u32s):
                break
            cnt = u32s[cur]
            cur += 1
            for k in range(cnt * 2):
                if cur + k >= len(u32s):
                    break
                if u32s[cur + k] > 0:
                    positions.append((cur + k) * 4)
            cur += cnt * 2
    return positions


def find_bga1_code_start(buf: bytes | bytearray) -> int:
    """Locate the earliest s1/s2/s3 root byte offset of VM bytecode in a BGA1 file."""
    positions = _iter_bga1_header_root_positions(buf)
    if not positions:
        raise ValueError("No BGA1 VM bytecode entry offsets found")
    return min(struct.unpack_from("<I", buf, pos)[0] for pos in positions)


def _decode_insn_len(
    buf: bytes | bytearray,
    pc: int,
    op: int,
    op_len_table: dict[int, int],
    max_op: int,
    is_6th: bool,
) -> tuple[int, int]:
    """Decode `(op6, insn_byte_len)` for a BGA1 instruction at `pc`."""
    if op >= max_op:
        raise ValueError(
            f"Invalid BGA1 VM opcode 0x{op:02X} (>= {max_op}) at {pc}"
        )
    if is_6th:
        op6 = op
        if op in (0x21, 0x22):
            ln = 8 + struct.unpack_from("<I", buf, pc + 4)[0] * 8
        elif op in (0x32, 0x56):
            ln = 4 + buf[pc + 3] * 8
        elif op == 0x61:
            ln = 4 + buf[pc + 2] * 4
        else:
            ln = op_len_table.get(op6, 0)
    else:
        op6 = translate_legacy_to_6th_bga_op(op)
        if op in (0x1E, 0x1F):
            ln = 8 + struct.unpack_from("<I", buf, pc + 4)[0] * 8
        elif op in (0x2F, 0x53):
            ln = 4 + buf[pc + 3] * 8
        elif op == 0x5E:
            ln = 4 + buf[pc + 2] * 4
        else:
            ln = op_len_table.get(op6, 0)

    if ln <= 0 or pc + ln > len(buf):
        raise ValueError(
            f"Invalid/truncated BGA1 VM instruction: op=0x{op:02X} op6=0x{op6:02X} ln={ln} at {pc}/{len(buf)}"
        )
    return op6, ln


def _extract_insn_offset_positions(
    buf: bytes | bytearray,
    pc: int,
    op: int,
    is_6th: bool,
) -> tuple[list[int], list[int]]:
    """
    Return `(code_offset_positions, data_or_code_offset_positions)` in `buf` for the
    instruction at `pc`. `code_offset_positions` are strict bytecode instruction targets;
    `data_or_code_offset_positions` (`opA 0x3E/0x46`, `op6 0x41/0x49`) may point either
    into pre-code CLUT/data (`< code_start`) or inline bytecode blocks (`>= code_start`).
    """
    jmp1_ops = {0x02, 0x03, 0x36} if is_6th else {0x02, 0x03, 0x33}
    jmp2_op = 0x24 if is_6th else 0x21
    spawn_ops = {0x21, 0x22} if is_6th else {0x1E, 0x1F}
    switch_op = 0x32 if is_6th else 0x2F
    data_or_code_ops = {0x41, 0x49} if is_6th else {0x3E, 0x46}

    code_pos: list[int] = []
    pre_or_code_pos: list[int] = []
    if op in jmp1_ops:
        code_pos.append(pc + 4)
    elif op == jmp2_op:
        code_pos.extend((pc + 4, pc + 8))
    elif op in spawn_ops:
        cnt = struct.unpack_from("<I", buf, pc + 4)[0]
        for k in range(cnt):
            code_pos.extend((pc + 8 + k * 8, pc + 12 + k * 8))
    elif op == switch_op:
        cnt = buf[pc + 3]
        for k in range(cnt):
            code_pos.append(pc + 8 + k * 8)
    elif op in data_or_code_ops:
        pre_or_code_pos.append(pc + 4)
    return code_pos, pre_or_code_pos


def _resolve_bga1_code_start(
    buf: bytes | bytearray,
    op_len_table: dict[int, int],
    max_op: int,
    is_6th: bool,
) -> int:
    """
    Compute fixed-point VM bytecode start offset, lowering below header s1/s2/s3 roots
    when a control-flow instruction targets an earlier subroutine (e.g. `4thmix bga1[117]`).
    """
    code_start = find_bga1_code_start(buf)
    while True:
        pc = code_start
        min_target = code_start
        while pc < len(buf):
            op = buf[pc]
            _, ln = _decode_insn_len(buf, pc, op, op_len_table, max_op, is_6th)
            code_pos, _ = _extract_insn_offset_positions(buf, pc, op, is_6th)
            for pos in code_pos:
                tgt = struct.unpack_from("<I", buf, pos)[0]
                if 0 < tgt < min_target:
                    min_target = tgt
            pc += ln
        assert pc == len(buf), f"BGA1 VM bytecode walk misaligned: {pc} != {len(buf)}"
        if min_target < code_start:
            code_start = min_target
        else:
            return code_start


def _walk_bga1_bytecode(
    buf: bytearray,
    op_len_table: dict[int, int],
    max_src_op: int,
    rewrite: bool,
) -> tuple[int, int]:
    """
    Linearly walk BGA1 VM bytecode from fixed-point `code_start` to `len(buf)`.
    Returns `(translated_op_count, reva_len_change_op_count)`.
    """
    pc = _resolve_bga1_code_start(buf, op_len_table, max_src_op, is_6th=False)
    translated = 0
    len_change_ops = 0

    while pc < len(buf):
        op_src = buf[pc]
        op6, ln = _decode_insn_len(buf, pc, op_src, op_len_table, max_src_op, is_6th=False)

        if op_src in (0x15, 0x3C):
            len_change_ops += 1

        if op6 != op_src:
            if rewrite:
                buf[pc] = op6
            translated += 1
        pc += ln

    assert pc == len(buf), f"BGA1 VM bytecode walk misaligned: {pc} != {len(buf)}"
    return translated, len_change_ops


def translate_mid_late_bga1(bga1_raw: bytes) -> tuple[bytes, int]:
    """Translate Rev B/C (`5thMIX`..`TOKYO`) BGA1 VM opcodes in place for `6thMIX`."""
    buf = bytearray(bga1_raw)
    translated, _ = _walk_bga1_bytecode(
        buf, BGA1_VM_OP_LEN_6TH, max_src_op=105, rewrite=True
    )
    return bytes(buf), translated


def translate_any_legacy_bga1(
    bga1_raw: bytes, prefer_reva: bool = False
) -> tuple[bytes, int, int]:
    """Convert any legacy BGA1 script (auto-detecting Rev A vs Rev B/C when mixed, e.g. BEST HITS).

    Returns `(converted_bytes, shifted_ops_count, expanded_op15_count)`.
    """
    if prefer_reva:
        order = ("reva", "mid_late")
    else:
        order = ("mid_late", "reva")
    last_err: Exception | None = None
    for mode in order:
        try:
            if mode == "reva":
                conv, n_ops, n_exp = translate_reva_bga1(bga1_raw)
            else:
                conv, n_ops = translate_mid_late_bga1(bga1_raw)
                n_exp = 0
            validate_6th_bga1(conv)
            return conv, n_ops, n_exp
        except Exception as exc:
            last_err = exc
    raise last_err if last_err is not None else RuntimeError("BGA1 translation failed")


def validate_reva_bga1(bga1_raw: bytes) -> tuple[int, int]:
    """
    Validate a Rev A (`2ndMIX`..`4thMIX`) BGA1 bytecode stream.
    Returns `(shifted_op_count, len_change_op_count)` for `0x15`/`0x3C` relocation planning.
    """
    buf = bytearray(bga1_raw)
    return _walk_bga1_bytecode(
        buf, BGA1_VM_OP_LEN_REVA, max_src_op=73, rewrite=False
    )


def translate_reva_bga1(bga1_raw: bytes) -> tuple[bytes, int, int]:
    """
    Translate and relocate a Rev A (`2ndMIX`..`4thMIX`) BGA1 script into `6thMIX` (Rev D).

    - Expands `opA 0x15` (`12B`) -> `op6 0x17` (`16B`) with sign-extended `eval` bounds
    - Maps `opA 0x3C` (`4B` no-op) -> `op6 0x01` (`4B` no-op, zero expansion)
    - Shifts all remaining opcodes via `translate_legacy_to_6th_bga_op()`
    - Relocates all header `s1/s2/s3` roots and VM offset operands via `old_to_new`

    Returns `(converted_bytes, shifted_ops_count, expanded_op15_count)`.
    """
    code_start = _resolve_bga1_code_start(
        bga1_raw, BGA1_VM_OP_LEN_REVA, max_op=73, is_6th=False
    )
    old_to_new: dict[int, int] = {}
    insns: list[tuple[int, int, bytes]] = []

    old_pc = code_start
    new_pc = code_start
    while old_pc < len(bga1_raw):
        op_src = bga1_raw[old_pc]
        _, old_ln = _decode_insn_len(
            bga1_raw, old_pc, op_src, BGA1_VM_OP_LEN_REVA, max_op=73, is_6th=False
        )
        old_to_new[old_pc] = new_pc
        insns.append((old_pc, op_src, bga1_raw[old_pc : old_pc + old_ln]))
        new_pc += 16 if op_src == 0x15 else old_ln
        old_pc += old_ln
    assert old_pc == len(bga1_raw), f"Rev A pass 1 misaligned: {old_pc} != {len(bga1_raw)}"

    def _reloc(val: int, allow_pre_code: bool) -> int:
        if val == 0 or (allow_pre_code and val < code_start):
            return val
        if val not in old_to_new:
            raise ValueError(
                f"Rev A BGA1 offset target {val} (code_start={code_start}) not at an instruction boundary"
            )
        return old_to_new[val]

    out = bytearray(bga1_raw[:code_start])
    for pos in _iter_bga1_header_root_positions(bga1_raw):
        orig_off = struct.unpack_from("<I", out, pos)[0]
        struct.pack_into("<I", out, pos, _reloc(orig_off, allow_pre_code=False))

    shifted_ops = 0
    expanded_op15 = 0
    for insn_pc, op_src, insn in insns:
        if op_src == 0x15:
            delta = struct.unpack_from("<I", insn, 4)[0]
            mn_i16, mx_i16 = struct.unpack_from("<2h", insn, 8)
            out.extend(
                struct.pack("<4BI2i", 0x17, insn[1], insn[2], insn[3], delta, mn_i16, mx_i16)
            )
            shifted_ops += 1
            expanded_op15 += 1
        elif op_src == 0x3C:
            out.extend(b"\x01\x00\x00\x00")
            shifted_ops += 1
        else:
            op6 = translate_legacy_to_6th_bga_op(op_src)
            buf_insn = bytearray(insn)
            if op6 != op_src:
                buf_insn[0] = op6
                shifted_ops += 1
            code_pos, pre_pos = _extract_insn_offset_positions(
                bga1_raw, insn_pc, op_src, is_6th=False
            )
            for pos in code_pos:
                rel = pos - insn_pc
                orig = struct.unpack_from("<I", buf_insn, rel)[0]
                struct.pack_into("<I", buf_insn, rel, _reloc(orig, allow_pre_code=False))
            for pos in pre_pos:
                rel = pos - insn_pc
                orig = struct.unpack_from("<I", buf_insn, rel)[0]
                struct.pack_into("<I", buf_insn, rel, _reloc(orig, allow_pre_code=True))
            out.extend(buf_insn)

    return bytes(out), shifted_ops, expanded_op15


def validate_6th_bga1(bga1_6th: bytes) -> int:
    """
    Validate a native or converted `6thMIX` (Rev D) BGA1 bytecode stream.
    Verifies exact linear bytecode walk and that all header roots and VM jump/call/spawn/switch
    targets land on valid instruction boundaries. Returns instruction count.
    """
    code_start = _resolve_bga1_code_start(
        bga1_6th, BGA1_VM_OP_LEN_6TH, max_op=108, is_6th=True
    )
    valid_pcs: set[int] = set()
    code_refs: list[tuple[int, int]] = []
    pre_or_code_refs: list[tuple[int, int]] = []
    insn_count = 0

    pc = code_start
    while pc < len(bga1_6th):
        valid_pcs.add(pc)
        op = bga1_6th[pc]
        _, ln = _decode_insn_len(
            bga1_6th, pc, op, BGA1_VM_OP_LEN_6TH, max_op=108, is_6th=True
        )
        cpos, ppos = _extract_insn_offset_positions(bga1_6th, pc, op, is_6th=True)
        for pos in cpos:
            val = struct.unpack_from("<I", bga1_6th, pos)[0]
            if val != 0:
                code_refs.append((pc, val))
        for pos in ppos:
            val = struct.unpack_from("<I", bga1_6th, pos)[0]
            if val != 0:
                pre_or_code_refs.append((pc, val))
        insn_count += 1
        pc += ln

    assert pc == len(bga1_6th), f"6thMIX BGA1 walk misaligned: {pc} != {len(bga1_6th)}"

    for pos in _iter_bga1_header_root_positions(bga1_6th):
        val = struct.unpack_from("<I", bga1_6th, pos)[0]
        if val not in valid_pcs:
            raise ValueError(f"Invalid 6thMIX BGA1 header root target {val} at hdr+{pos}")
    for src_pc, val in code_refs:
        if val not in valid_pcs:
            raise ValueError(f"Invalid 6thMIX BGA1 code target {val} from pc={src_pc}")
    for src_pc, val in pre_or_code_refs:
        if val >= code_start and val not in valid_pcs:
            raise ValueError(
                f"Invalid 6thMIX BGA1 data/block target {val} (>= {code_start}) from pc={src_pc}"
            )
    return insn_count


def _parse_epd_header(raw: bytes) -> tuple[int, int, int, int, int]:
    """Return `(n_clut, n_page, dir_off, n_spr, n_anim)` for a PS1 BGA2 EPD asset."""
    if len(raw) < 8:
        raise ValueError(f"BGA2 EPD too small: {len(raw)}B")
    n_clut, n_page = struct.unpack_from("<2H", raw, 0)
    dir_off = 4 + n_clut * 512 + n_page * 8192
    if dir_off + 4 > len(raw):
        raise ValueError(
            f"BGA2 EPD directory offset {dir_off} out of bounds "
            f"(len={len(raw)}, cluts={n_clut}, pages={n_page})"
        )
    n_spr, n_anim = struct.unpack_from("<2H", raw, dir_off)
    return n_clut, n_page, dir_off, n_spr, n_anim


def validate_6th_bga2(bga2_6th: bytes) -> tuple[int, int]:
    """
    Validate a `6thMIX`-format BGA2 EPD asset (`u32` sprite/anim offset table with
    even-word alignment padding when `n_spr + n_anim` is odd).
    Returns `(n_spr, n_anim)`.
    """
    _, _, dir_off, n_spr, n_anim = _parse_epd_header(bga2_6th)
    tot = n_spr + n_anim
    if tot == 0:
        return 0, 0
    pad = tot & 1
    data_off = dir_off + 4 + (tot + pad) * 4
    if data_off > len(bga2_6th):
        raise ValueError(
            f"BGA2 6thMIX table overflows file: data_off={data_off} > len={len(bga2_6th)}"
        )
    offs = struct.unpack_from(f"<{tot}I", bga2_6th, dir_off + 4)
    payload_len = len(bga2_6th) - data_off
    if payload_len == 0:
        if any(o != 0 for o in offs):
            raise ValueError("BGA2 6thMIX has non-zero offsets with empty payload")
    else:
        if offs[0] != 0:
            raise ValueError(f"BGA2 6thMIX first offset must be 0, got 0x{offs[0]:X}")
        for i, o in enumerate(offs):
            if o >= payload_len:
                raise ValueError(
                    f"BGA2 6thMIX offset[{i}]=0x{o:X} >= payload_len=0x{payload_len:X}"
                )
    if pad and struct.unpack_from("<I", bga2_6th, dir_off + 4 + tot * 4)[0] != 0:
        raise ValueError("BGA2 6thMIX odd-count u32 alignment pad word is non-zero")
    return n_spr, n_anim


def convert_bga2_epd_to_6th(bga2_raw: bytes) -> tuple[bytes, bool]:
    """
    Convert a legacy PS1 BGA2 EPD asset to `6thMIX` format (`u32` offset table +
    4-byte zero alignment pad when `n_spr + n_anim` is odd).

    - Early-Gen (`2ndMIX`..`GOTTAMIX`): upgrades `u16` offsets `(tot + (tot & 1)) * 2`
      to `u32` offsets `(tot + (tot & 1)) * 4`.
    - Mid/Late-Gen (`5thMIX`..`TOKYO`): already `u32`, validated and returned as-is.

    Returns `(converted_bytes, was_upgraded)`.
    """
    _, _, dir_off, n_spr, n_anim = _parse_epd_header(bga2_raw)
    tot = n_spr + n_anim
    if tot == 0:
        return bga2_raw, False

    try:
        validate_6th_bga2(bga2_raw)
        return bga2_raw, False
    except ValueError:
        pass

    pad = tot & 1
    src_tbl_start = dir_off + 4
    src_data_off = src_tbl_start + (tot + pad) * 2
    if src_data_off > len(bga2_raw):
        raise ValueError(
            f"BGA2 u16 offset table overflows file: {src_data_off} > {len(bga2_raw)}"
        )
    offs16 = struct.unpack_from(f"<{tot}H", bga2_raw, src_tbl_start)
    payload = bga2_raw[src_data_off:]
    pad_u32 = b"\x00\x00\x00\x00" if pad else b""
    converted = (
        bga2_raw[:src_tbl_start]
        + struct.pack(f"<{tot}I", *offs16)
        + pad_u32
        + payload
    )
    validate_6th_bga2(converted)
    return converted, True


def _read_bm_entry(img: PsxBinImage, bm_lba: int, toc_sec: int, idx: int) -> bytes:
    toc = b"".join(img.read_form1_sector(bm_lba + toc_sec + k) for k in range(3))
    so, sz = struct.unpack_from("<2I", toc, (idx + 1) * 8)
    if so == 0 or sz == 0:
        return b""
    n_sec = (sz + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
    return b"".join(
        img.read_form1_sector(bm_lba + toc_sec + so + k) for k in range(n_sec)
    )[:sz]


def _load_bga_indices_from_catalog(
    catalog_path: Path,
) -> tuple[dict[str, set[int]], dict[str, set[int]]]:
    valid_discs = {did for did, _, _, _ in LEGACY_DISC_SPECS}
    bga1_by_disc: dict[str, set[int]] = {did: set() for did in valid_discs}
    bga2_by_disc: dict[str, set[int]] = {did: set() for did in valid_discs}
    cur: str | None = None
    for line in catalog_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## 2."):
            parts = line.split("`")
            cur = parts[1] if len(parts) >= 2 and parts[1] in valid_discs else None
        elif cur and line.startswith("| "):
            cols = [c.strip() for c in line.split("|")]
            if len(cols) >= 10 and cols[8].startswith("`"):
                nums = [
                    int(x.strip())
                    for x in cols[8].strip("`").split(",")
                    if x.strip().isdigit()
                ]
                if len(nums) >= 2:
                    bga1_by_disc[cur].add(nums[1])
                if len(nums) >= 3:
                    bga2_by_disc[cur].add(nums[2])
    return bga1_by_disc, bga2_by_disc


def _load_bga1_indices_from_catalog(catalog_path: Path) -> dict[str, set[int]]:
    return _load_bga_indices_from_catalog(catalog_path)[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=DEFAULT_SOURCE_DIR,
        help="Directory containing PS1 beatmania BIN images.",
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=DEFAULT_CATALOG_PATH,
        help="Path to docs/all_songs_catalog.md.",
    )
    args = parser.parse_args(argv)

    bga1_by_disc, bga2_by_disc = _load_bga_indices_from_catalog(args.catalog)
    b1_total_ok = 0
    b1_total_fail = 0
    b2_total_ok = 0
    b2_total_fail = 0

    for did, fname, toc_sec, is_reva in LEGACY_DISC_SPECS:
        b1_ok = 0
        b1_fail = 0
        ops_count = 0
        len_change_count = 0
        b1_first_err: tuple[int, str] | None = None

        b2_ok = 0
        b2_fail = 0
        b2_upgraded = 0
        b2_first_err: tuple[int, str] | None = None

        with PsxBinImage(str(disc_path(args.source_dir, fname))) as img:
            bm = {e.name: e for e in img.list_files()}["BMDATA.PAK"]
            for b1_idx in sorted(bga1_by_disc[did]):
                raw = _read_bm_entry(img, bm.lba, toc_sec, b1_idx)
                if not raw:
                    continue
                try:
                    if did == "best_hits":
                        converted, n_ops, n_exp = translate_any_legacy_bga1(raw, prefer_reva=False)
                        len_change_count += n_exp
                    elif is_reva:
                        converted, n_ops, n_exp = translate_reva_bga1(raw)
                        len_change_count += n_exp
                    else:
                        converted, n_ops = translate_mid_late_bga1(raw)
                    validate_6th_bga1(converted)
                    ops_count += n_ops
                    b1_ok += 1
                except Exception as exc:
                    b1_fail += 1
                    if b1_first_err is None:
                        b1_first_err = (b1_idx, str(exc))

            for b2_idx in sorted(bga2_by_disc[did]):
                raw2 = _read_bm_entry(img, bm.lba, toc_sec, b2_idx)
                if not raw2:
                    continue
                try:
                    converted2, upgraded = convert_bga2_epd_to_6th(raw2)
                    validate_6th_bga2(converted2)
                    if upgraded:
                        b2_upgraded += 1
                    b2_ok += 1
                except Exception as exc:
                    b2_fail += 1
                    if b2_first_err is None:
                        b2_first_err = (b2_idx, str(exc))

        b1_total_ok += b1_ok
        b1_total_fail += b1_fail
        b2_total_ok += b2_ok
        b2_total_fail += b2_fail
        rev_tag = "Rev A+B/C" if did == "best_hits" else ("Rev A" if is_reva else "Rev B/C")
        extra = f", expanded_op15={len_change_count}" if (is_reva or did == "best_hits") else ""
        b2_extra = f", bga2_ok={b2_ok}/{b2_ok + b2_fail} (u16->u32={b2_upgraded})"
        err_note = ""
        if b1_first_err:
            err_note += f" | bga1_err={b1_first_err}"
        if b2_first_err:
            err_note += f" | bga2_err={b2_first_err}"
        print(
            f"{did:15s} ({rev_tag}): bga1_ok={b1_ok:2d}/{b1_ok + b1_fail:2d}, "
            f"shifted_ops={ops_count:6d}{extra}{b2_extra}{err_note}"
        )

    print(
        f"\nTotal BGA1 converted & 6th-validated: {b1_total_ok}/{b1_total_ok + b1_total_fail} passed, {b1_total_fail} failed."
    )
    print(
        f"Total BGA2 EPD converted & 6th-validated: {b2_total_ok}/{b2_total_ok + b2_total_fail} passed, {b2_total_fail} failed."
    )
    return 1 if (b1_total_fail > 0 or b2_total_fail > 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
