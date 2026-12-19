#!/usr/bin/env python3
"""Phase 3 Step 3: Unified MEGAMIX master ISO packer (`docs/master_song_manifest.json` -> CUE/BIN).

Builds ONE Mode 2/2352 CD image on the `beatmania 6thMIX + CORE REMIX` (`SLPM_870.12`) engine that
physically contains every asset of all 12 PS1 5-key discs (292 songs, 2,273 BMDATA entries,
424 XA streams), then (optionally) smoke-swaps a few of the 62 native select-screen slots so the
new paths can be verified in DuckStation before Phase 4 lifts the 62-song limit.

Pipeline
--------
1. `BMDATA.PAK` (2,273 entries): `6th_core[0..604]` 1:1 + all legacy assets converted with the
   exact manifest rules (Rev A / Rev B・C BGA1 VM translation, EPD `u16->u32`, `ks_hdr` +256B,
   `ks_body` `0800->0830`, 2P->1P lane swap for the 5 `split_side="2P"` songs). Every converted
   length is asserted against `conv_bytes` in the manifest. TOC = 9 sectors.
2. `MCHDATA.PAK` (342,320 sectors): Two-Zone Hybrid XA (Zone 1 18.9 kHz Stereo 8ch, Zone 2
   18.9 kHz Mono 16ch), transcoded in parallel (`ProcessPoolExecutor`) with a disk cache in
   `work/cache/xa/`. Gaps are `ch=0x1F` silent Form 2 sectors. Overlaps are asserted impossible.
3. `SLPM_870.12` patches (each instruction is checked against its vanilla encoding first):
   - BGA0 heap `0x82000 -> 0xA0000` + work-area anchor (6 insns; real legacy unpack up to 0x98130).
   - PAK TOC relocation `0x80080D58 (2 x 6 KB)` -> `0x800C4C00` (pak stride `0x1000`, read
     chunk `0x4800` = 9 sectors). SYS6TH (pak 0, 816 B TOC) is read first and BMDATA (pak 1)
     second, so BMDATA's 9-sector TOC lands at `0x800C5C00..0x800CA3FF` intact.
     Sites: loaders `0x80014BE0` / `0x80014CE0`, lookups `0x80014E18` / `0x800156A4`.
   - Heap bottom (`0x800618B4`) `0x800C4BB8 -> 0x800CA400` so the top-down allocator can never
     grow into the relocated TOC.
   - `MCH_TABLE[0..93]` rewritten with the relocated 6th_core streams.
   - Smoke slots (optional): 136-byte song entries + freed `MCH_TABLE` ids reused for legacy songs.
4. ISO9660 rebuild: system area / PVD / path tables / root directory regenerated, `BM6DMY.`
   (13,500-sector dummy) dropped, `BM6TH.STR` (movie) and `SYS6TH.PAK` relocated verbatim
   (Mode 2 EDC/ECC exclude the MSF header, so only bytes 12..14 change).
5. Read-back verification (ISO directory, BMDATA payload hashes, EXE patches, EDC/ECC samples).

Outputs (default): `work/master/11_MEGAMIX_MASTER.cue`, `..._disc.bin`, `..._build_report.json`
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import struct
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bga_converter import (  # noqa: E402
    convert_bga2_epd_to_6th,
    translate_any_legacy_bga1,
    translate_mid_late_bga1,
    translate_reva_bga1,
    validate_6th_bga1,
    validate_6th_bga2,
)
from difficulty_layout import check as check_layout, faithful_slots, star_override  # noqa: E402
from konami_lzss import bga0_unpacked_size  # noqa: E402
from phase4_caves import build_label_caves  # noqa: E402
from psx_edc_ecc import (  # noqa: E402
    build_form1_sector,
    build_form2_sector,
    compute_form2_edc,
    lba_to_msf_bytes,
)
from psx_iso import (  # noqa: E402
    DATA_OFFSET,
    FORM1_DATA_SIZE,
    FORM2_DATA_SIZE,
    RAW_SECTOR_SIZE,
    SYNC_BYTES,
    PsxBinImage,
)
from source_discs import SOURCE_DIR, disc_path  # noqa: E402

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE_DIR = SOURCE_DIR
DEFAULT_MANIFEST = ROOT_DIR / "docs" / "master_song_manifest.json"
DEFAULT_OUT_DIR = ROOT_DIR / "work" / "master"
DEFAULT_CACHE_DIR = ROOT_DIR / "work" / "cache" / "xa"
DEFAULT_PREFIX = "MEGAMIX"
XA_CACHE_VERSION = "v1"

DISC_FILES: dict[str, str] = {
    "2ndmix": "beatmania.bin",
    "yebisumix": "YebisuMIX.bin",
    "3rdmix": "3rdMIX.bin",
    "gottamix": "GOTTAMIX.BIN",
    "4thmix": "4thMIX.bin",
    "5thmix": "5thMIX.bin",
    "best_hits": "BEST HITS.BIN",
    "gottamix2": "GOTTAMIX2.BIN",
    "clubmix": "ClubMIX.BIN",
    "dreams_come_true": "featuring DREAMS COME TRUE.bin",
    "sound_of_tokyo": "THE SOUND OF TOKYO.BIN",
    "6th_core": "6thMIX&CORE.bin",
}
# Mid-gen discs keep their real song assets behind the second TOC at BMDATA sector 10000.
BMDATA_TOC_SECTOR = {"4thmix": 10000, "5thmix": 10000, "gottamix2": 10000, "clubmix": 10000}

# Conversion rule sets (identical to tools/build_manifest.py)
REVA_DISCS = {"2ndmix", "yebisumix", "3rdmix", "gottamix", "4thmix"}
REVB_C_DISCS = {"5thmix", "gottamix2", "clubmix", "dreams_come_true", "sound_of_tokyo"}
KS_HDR_PREFIX_DISCS = {"2ndmix", "yebisumix", "3rdmix", "gottamix"}  # 4thMIX already carries vol/pan (0x48)
KS_HDR_VOLPAN_PREFIX = b"\x80" * 128 + b"\x00" * 128

# SLPM_870.12 layout
EXE_T_ADDR = 0x80010000
EXE_HDR = 0x800
SONG_MASTER_BASE_OFF = 0x0684E4  # RAM 0x80077CE4, 136 B/entry, playable a0 = 4..65
SONG_ENTRY_SIZE = 136
PLAYABLE_A0 = range(4, 66)
MCH_TABLE_OFF = 0x06ACAC  # RAM 0x8007A4AC, 20 B/entry (<5I ch, start_q, len_q, fnum, flag)
MCH_TABLE_NATIVE = 94
SLOT_LABELS = ("1P_N", "1P_H", "1P_A", "2P_N", "2P_H", "2P_A")
EMPTY_SLOT = (0xFFFF, 0xFFFF, 0xFFFF, 0, 0, 0, 0xFFFF)

# Relocated PAK TOC (see module docstring)
TOC_BASE = 0x800C4C00
TOC_PAK_STRIDE_SHIFT = 12  # 0x1000 per pak slot (pak 0 = SYS6TH, pak 1 = BMDATA)
VANILLA_HEAP_BOTTOM = 0x800C4BB8
VANILLA_TOC_BASE = 0x80080D58

# Two-Zone XA
XA_SUBMODE_AUDIO = 0x64  # AUDIO | FORM2 | REALTIME (no EOR/EOF)
XA_GAP_SUBHEADER = bytes((0x01, 0x1F, XA_SUBMODE_AUDIO, 0x05))
SILENT_PAYLOAD = b"\x00" * FORM2_DATA_SIZE

SUB_DATA = b"\x00\x00\x08\x00"  # internal Form 1 data sector
SUB_DATA_EOF = b"\x00\x00\x89\x00"  # last sector of a Form 1 file (EOF | DATA | EOR)


# --------------------------------------------------------------------------------------
# MIPS encoders (for checked EXE patches)
# --------------------------------------------------------------------------------------
R = {"zero": 0, "v0": 2, "v1": 3, "a0": 4, "a1": 5, "a2": 6, "a3": 7, "s0": 16, "s3": 19}


def _lui(rt: str, imm: int) -> int:
    return (0x0F << 26) | (R[rt] << 16) | (imm & 0xFFFF)


def _addiu(rt: str, rs: str, imm: int) -> int:
    assert -0x8000 <= imm <= 0x7FFF, imm
    return (0x09 << 26) | (R[rs] << 21) | (R[rt] << 16) | (imm & 0xFFFF)


def _sll(rd: str, rt: str, sa: int) -> int:
    return (R[rt] << 16) | (R[rd] << 11) | (sa << 6)


NOP = 0


def _hi_lo(addr: int) -> tuple[int, int]:
    lo = addr & 0xFFFF
    if lo >= 0x8000:
        lo -= 0x10000
    hi = ((addr - lo) >> 16) & 0xFFFF
    return hi, lo


def _ram_off(ram: int) -> int:
    return ram - EXE_T_ADDR + EXE_HDR


def build_toc_patch_list(chunk_bytes: int, heap_bottom: int) -> list[tuple[int, int, int, str]]:
    """Return [(ram_addr, vanilla_word, patched_word, note)] for TOC relocation + heap bottom."""
    hi, lo = _hi_lo(TOC_BASE)
    sh = TOC_PAK_STRIDE_SHIFT
    hb_hi, hb_lo = _hi_lo(heap_bottom)
    p: list[tuple[int, int, int, str]] = []
    for fn, lui_at, sll_at, add_at, chunk_at in (
        ("loader 0x80014BE0", 0x80014BF8, 0x80014C30, 0x80014C3C, 0x80014C64),
        ("loader 0x80014CE0", 0x80014CF8, 0x80014D2C, 0x80014D38, 0x80014D60),
    ):
        p += [
            (lui_at, 0x3C138008, _lui("s3", hi), f"{fn}: lui s3, TOC_BASE.hi"),
            (sll_at, 0x00103040, _sll("a2", "s0", sh), f"{fn}: a2 = pak << {sh}"),
            (sll_at + 4, 0x00D03021, NOP, f"{fn}: (was addu a2, a2, s0)"),
            (sll_at + 8, 0x000632C0, NOP, f"{fn}: (was sll a2, a2, 11)"),
            (add_at, 0x26620D58, _addiu("v0", "s3", lo), f"{fn}: addiu v0, s3, TOC_BASE.lo"),
            (chunk_at, 0x24041800, _addiu("a0", "zero", chunk_bytes), f"{fn}: TOC read chunk 6144 -> {chunk_bytes}"),
        ]
    p += [
        (0x80014EAC, 0x3C078008, _lui("a3", hi), "open-entry 0x80014E18: lui a3, TOC_BASE.hi"),
        (0x80014EB0, 0x24E70D58, _addiu("a3", "a3", lo), "open-entry 0x80014E18: addiu a3, TOC_BASE.lo"),
        (0x80014EB8, 0x00101840, _sll("v1", "s0", sh), f"open-entry 0x80014E18: v1 = pak << {sh}"),
        (0x80014EBC, 0x00701821, NOP, "open-entry 0x80014E18: (was addu v1, v1, s0)"),
        (0x80014EC0, 0x00031AC0, NOP, "open-entry 0x80014E18: (was sll v1, v1, 11)"),
        (0x800156A8, 0x3C038008, _lui("v1", hi), "read-entry 0x800156A4: lui v1, TOC_BASE.hi"),
        (0x800156AC, 0x24630D58, _addiu("v1", "v1", lo), "read-entry 0x800156A4: addiu v1, TOC_BASE.lo"),
        (0x800156B8, 0x000722C0, _sll("a0", "a0", sh), f"read-entry 0x800156A4: a0 = pak << {sh} (a3 = pak*3 kept for CdlFILE)"),
        (0x800618B4, 0x3C02800C, _lui("v0", hb_hi), "heap bottom getter: lui"),
        (0x800618B8, 0x24424BB8, _addiu("v0", "v0", hb_lo), f"heap bottom 0x{VANILLA_HEAP_BOTTOM:08X} -> 0x{heap_bottom:08X}"),
    ]
    return p


BGA0_BUF_SIZE = 0xA0000  # vanilla 0x82000 (resident heap block). 0x9C800 (0x98130 + 0x4000 work area) broke LUV TO ME on hardware again: keep 0xA0000
BGA0_HEAP_PATCHES = [  # file offsets from tools/poc_port_2ndmix.py, expressed as RAM
    (0x044DB8 - EXE_HDR + EXE_T_ADDR, 0x3C040008, _lui("a0", BGA0_BUF_SIZE >> 16), "bga0 heap: lui a0"),
    (0x044DBC - EXE_HDR + EXE_T_ADDR, 0x34842000, 0x34840000 | (BGA0_BUF_SIZE & 0xFFFF), "bga0 heap: ori a0"),
    (0x044E10 - EXE_HDR + EXE_T_ADDR, 0x3C050008, _lui("a1", BGA0_BUF_SIZE >> 16), "bga0 memset: lui a1"),
    (0x044E14 - EXE_HDR + EXE_T_ADDR, 0x34A52000, 0x34A50000 | (BGA0_BUF_SIZE & 0xFFFF), "bga0 memset: ori a1"),
    # 0x80032AD0 carves a top-down work area from (bga0_buf + 0x82000); gameplay init
    # (0x8002C64C) reserves its top 16 KB. Vanilla BGA0 really decompresses to <= 0x7AFF0, but
    # LUV TO ME (GOTTAMIX) really decompresses to 0x98130 (header claims 0x94890) and its tail
    # overwrote the work area -> heap free-list corruption (pc 0x8005FD44) before the result screen.
    # Anchor the work area at the expanded top: [BGA0_BUF_SIZE - 0x4000, BGA0_BUF_SIZE).
    (0x80032AD4, 0x3C060008, _lui("a2", BGA0_BUF_SIZE >> 16), "bga work-area top: lui a2"),
    (0x80032AD8, 0x34C62000, 0x34C60000 | (BGA0_BUF_SIZE & 0xFFFF), "bga work-area top: ori a2"),
]
BGA_WORK_AREA_RESERVE = 0x4000

# 0x8003581C(song): 1 if `song` is in the hidden list (0x800113A0, 10 x s16) and its bit in the
# save-state unlock mask [0x800A9654] is set. The list builder 0x8001E59C drops hidden songs whose
# bit is clear, so returning 1 unconditionally shows every song (test builds only).
UNLOCK_ALL_PATCHES = [
    (0x8003581C, 0x3C02800B, 0x03E00008, "unlock-all: jr ra"),
    (0x80035820, 0x24479630, 0x24020001, "unlock-all: li v0, 1 (every hidden song unlocked)"),
]  # reserved by 0x8002C64C (li a0, 16384)

# --ram8mb: the heap top 0x801FFFFC -> 0x807EFFFC (needs DuckStation "Enable 8MB RAM"). The block
# validator 0x800604E8 rejects blocks >= 0x80200000, so its bound moves too. The main stack (SYSTEM.CNF
# STACK = 801FFF00, EXE sp 0x801FFFF0) would sit in the middle of the bigger heap -- a heap block placed
# over it was overwritten by the save buffer (autosave crash 2026-11-23) -- so it moves to the 8 MB top,
# above the heap (64 KB reserved).
RAM8MB_PATCHES = [
    (0x80060C48, 0x3C03801F, 0x3C03807E, "8MB: heap top lui 0x801F -> 0x807E (init 0x80060C20)"),
    (0x800604F0, 0x3C11801F, 0x3C11807E, "8MB: heap check top lui 0x801F -> 0x807E"),
    (0x8006050C, 0x3C028020, 0x3C028080, "8MB: heap check bound 0x80200000 -> 0x80800000"),
    (0x800605AC, 0x3C028020, 0x3C028080, "8MB: heap check bound 0x80200000 -> 0x80800000 (loop)"),
    (0x8006018C, 0x3C06801F, 0x3C06807E, "8MB: heap stats top lui 0x801F -> 0x807E"),
]
# Sprite-bank buffer (malloc'd at boot by 0x80057BB8, a bump area refilled from its base on each scene
# change by 0x80057B08; 0x80057668.. checks a bank against the same limit). Vanilla 0x3D400; the
# deepest scene measured on the full-list build (64_MEASURE, 2026-11-23) used 138,016 B, so the 2 MB
# build gives it 0x2C000 (180,224 B) and the heap gets the rest back. An overflow is not caught (the
# copy still runs), so keep a margin.
SPRITE_BUF_VANILLA = 0x3D400
SPRITE_BUF_2MB = 0x2C000


def sprite_buf_patches(size: int) -> list[tuple[int, int, int, str]]:
    hi, lo = size >> 16, size & 0xFFFF
    return [
        (0x80057BBC, 0x3C040003, 0x3C040000 | hi, "sprite buffer: malloc size (lui)"),
        (0x80057BC0, 0x3484D400, 0x34840000 | lo, "sprite buffer: malloc size (ori)"),
        (0x8005766C, 0x3C040003, 0x3C040000 | hi, "sprite buffer: bank limit (lui)"),
        (0x80057670, 0x3484D400, 0x34840000 | lo, "sprite buffer: bank limit (ori)"),
    ]


RAM8MB_STACK_CNF = (b"STACK = 801FFF00", b"STACK = 807FFF00")
RAM8MB_STACK_EXE = (0x801FFFF0, 0x807FFFF0)  # PS-X EXE header sp (+0x30)

# Phase 4 extension area ("EXT"): the EXE is extended past its original 0x80080000 end so that it
# also loads [EXT_BASE, EXT_BASE + EXT_SIZE) -- just above the relocated PAK TOC and therefore
# outside the startup BSS clear (0x8007FCF0..0x800C4BB8) -- and the heap bottom is raised above
# it. Holds data (song title/genre strings, later tables) and code caves.
EXT_SIZE = 0x8000
EXT_MAX = 0x50000  # --full-list: song/MCH/score tables, labels, caves (heap bottom follows the end)
SONG_TABLE_RAM = 0x80077CE4
LABEL_GETTERS = {0x14: 0x80052408, 0x16: 0x8005242C, 0x1C: 0x80052450, 0x2E: 0x800524BC}
# Release order of the legacy discs (version sort groups) and the tag prefixed to their genre label.
DISC_TAGS = {"2ndmix": "2ndMIX", "yebisumix": "YEBISU", "3rdmix": "3rdMIX", "gottamix": "GOTTAMIX",
             "4thmix": "4thMIX", "5thmix": "5thMIX", "best_hits": "BEST HITS", "gottamix2": "GOTTAMIX2",
             "clubmix": "ClubMIX", "dreams_come_true": "DCT", "sound_of_tokyo": "TOKYO"}
LEGACY_BANNER_FRAME = 53  # (27 = RANDOM SELECT banner) sprite bank 13 (SYS6TH[17]) frames 27 and 53 are not used by any 6th song

# Font 8/9 (text renderer 0x800568B8, glyph map 0x80056E0C) draws A-Z a-z 0-9 ! & ' , - . ? _ and space.
FONT8_OK = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789!&',-.?_ ")
FONT8_SUBST = {"(": "-", ")": "-", "[": "-", "]": "-", "~": "-", "/": "-", ":": "-", ";": ",", '"': "'",
               "`": "'", "+": "&", "*": "-", "#": "", "%": "", "<": "-", ">": "-", "=": "-", "@": "a"}


def font8_text(s: str, max_len: int = 48) -> str:
    out = "".join(c if c in FONT8_OK else FONT8_SUBST.get(c, " ") for c in s)
    return " ".join(out.split())[:max_len]


class ExtArena:
    """Bump allocator for the EXT area (contents are written into the extended EXE image)."""

    def __init__(self, base: int, size: int):
        self.base, self.size, self.data = base, size, bytearray()

    def alloc(self, payload: bytes, align: int = 4) -> int:
        self.data += b"\0" * (-len(self.data) % align)
        addr = self.base + len(self.data)
        self.data += payload
        if len(self.data) > self.size:
            raise RuntimeError(f"EXT area overflow ({len(self.data)} > {self.size})")
        return addr

    def cstr(self, s: str) -> int:
        return self.alloc(s.encode("ascii") + b"\0", 1)


# Per-stage song lists: 0x8001931C(row) copies row `row` (67 B, song ids, 0xFF end / 0xFE end +
# final-stage flag via 0x80038160) of 0x80077BD8 into the select list 0x800B2040. Rows 0..3 are
# stages 1..4 (32 / 41 / 52 / 62 songs). Test builds copy the stage-4 song set into stages 1..3.
STAGE_LIST_TABLE = 0x80077BD8
STAGE_LIST_ROW = 67


def build_stage_list_unlock_patches(exe: bytes) -> list[tuple[int, int, int, str]]:
    base = _ram_off(STAGE_LIST_TABLE)
    region = bytearray(exe[base : base + 4 * STAGE_LIST_ROW])
    final = bytes(region[3 * STAGE_LIST_ROW : 4 * STAGE_LIST_ROW])
    end = final.index(0xFE)
    for r in range(3):
        if 0xFF not in region[r * STAGE_LIST_ROW : (r + 1) * STAGE_LIST_ROW]:
            raise RuntimeError(f"stage list row {r} has no 0xFF terminator")
        region[r * STAGE_LIST_ROW : (r + 1) * STAGE_LIST_ROW] = (final[:end] + b"\xff").ljust(STAGE_LIST_ROW, b"\0")
    a0 = STAGE_LIST_TABLE & ~3
    patches = []
    for ram in range(a0, STAGE_LIST_TABLE + 3 * STAGE_LIST_ROW, 4):
        o = _ram_off(ram)
        old = struct.unpack_from("<I", exe, o)[0]
        new = struct.unpack_from("<I", region, o - base)[0]
        if old != new:
            patches.append((ram, old, new, "unlock-all: stage 1..3 song lists = stage 4 list"))
    return patches


def apply_checked_patches(exe: bytearray, patches: list[tuple[int, int, int, str]]) -> None:
    for ram, vanilla, patched, note in patches:
        off = _ram_off(ram)
        cur = struct.unpack_from("<I", exe, off)[0]
        if cur != vanilla:
            raise RuntimeError(
                f"SLPM_870.12 @0x{ram:08X} (file 0x{off:06X}) = 0x{cur:08X}, expected vanilla 0x{vanilla:08X} [{note}]"
            )
        struct.pack_into("<I", exe, off, patched)


# --------------------------------------------------------------------------------------
# Source discs
# --------------------------------------------------------------------------------------
@dataclass
class SourceDisc:
    disc_id: str
    path: Path
    bmdata_lba: int
    mchdata_lba: int
    toc_sector: int
    bm_entries: dict[int, tuple[int, int]] = field(default_factory=dict)  # idx -> (rel_sector, size)
    img: PsxBinImage | None = None

    def open(self) -> PsxBinImage:
        if self.img is None:
            self.img = PsxBinImage(str(self.path))
            self.img.__enter__()
        return self.img

    def close(self) -> None:
        if self.img is not None:
            self.img.__exit__(None, None, None)
            self.img = None

    def read_asset_raw_sectors(self, idx: int) -> tuple[bytes, list[bytes]]:
        so, sz = self.bm_entries[idx]
        n = (sz + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
        img = self.open()
        img.fp.seek((self.bmdata_lba + so) * RAW_SECTOR_SIZE)
        buf = img.fp.read(n * RAW_SECTOR_SIZE)
        raws = [buf[i * RAW_SECTOR_SIZE : (i + 1) * RAW_SECTOR_SIZE] for i in range(n)]
        data = b"".join(r[DATA_OFFSET : DATA_OFFSET + FORM1_DATA_SIZE] for r in raws)[:sz]
        return data, raws


def load_source_discs(src_dir: Path, discs: set[str] | None = None) -> dict[str, SourceDisc]:
    out: dict[str, SourceDisc] = {}
    for did, fname in DISC_FILES.items():
        if discs is not None and did not in discs:
            continue
        path = disc_path(src_dir, fname)
        if not path.is_file():
            raise FileNotFoundError(f"Missing source disc {did}: {path}")
        with PsxBinImage(str(path)) as img:
            files = {e.name: e for e in img.list_files()}
            bm = files["BMDATA.PAK"]
            mch = files["MCHDATA.PAK"]
            ts = BMDATA_TOC_SECTOR.get(did, 0)
            hdr = img.read_form1_sector(bm.lba + ts)
            count = struct.unpack_from("<I", hdr, 4)[0]
            n_sec = ((count + 1) * 8 + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
            toc = b"".join(img.read_form1_sector(bm.lba + ts + k) for k in range(n_sec))
            entries: dict[int, tuple[int, int]] = {}
            for idx in range(count):
                so, sz = struct.unpack_from("<2I", toc, (idx + 1) * 8)
                if sz > 0:
                    entries[idx] = (ts + so, sz)
        out[did] = SourceDisc(did, path, bm.lba, mch.lba, ts, entries)
    return out


# --------------------------------------------------------------------------------------
# BMDATA asset conversion (mirrors tools/build_manifest.py rules exactly)
# --------------------------------------------------------------------------------------
def swap_chart_2p_to_1p(chart: bytes) -> tuple[bytes, int]:
    """Flip the 2P side bit (0x10) on note/keysound/barline events (`(ev & 0x0F) in (0, 1)`)."""
    buf = bytearray(chart)
    n = 0
    pos = 0
    while pos + 4 <= len(buf):
        t = struct.unpack_from("<H", buf, pos)[0]
        ev = buf[pos + 2]
        if t == 0xFFFF and ev == 0xFF:
            break
        if (ev & 0x0F) in (0, 1):
            buf[pos + 2] = ev ^ 0x10
            n += 1
        pos += 4
    return bytes(buf), n


KS_SAMPLE_SHIFT = 3  # ks_body table moved 0x800 -> 0x830 = 3 16-byte sample slots


def shift_ks_hdr_samples(hdr: bytes) -> tuple[bytes, int]:
    """Renumber the SPU sample ids (`d2` command, 0x80..) in a +256 B-prefixed ks_hdr by +3.

    2ndMIX/Yebisu-era ks_body tables load at driver RAM 0x800 (sample 0x80 = first song sample);
    the 6th driver reserves 0x800..0x82F, so the packer moves the table to 0x830 (sample 0x83 = first)
    and every descriptor that names a song sample must follow, or each key plays the sample 3 slots
    lower (user report 2026-11-23: right sounds, wrong keys on every 2ndMIX song)."""
    buf = bytearray(hdr)
    s2 = 256 + 128 * 16
    seen: set[int] = set()
    n = 0
    for r in range(128):
        fl, cnt, _z, *offs = struct.unpack_from("<BBHiii", buf, 256 + r * 16)
        for off in offs[:cnt]:
            if off < 0 or off in seen:
                continue
            seen.add(off)
            p, hits = s2 + off, 0
            while buf[p + 3] != 0xFF:
                if buf[p + 3] == 0xD2 and buf[p + 2] >= 0x80:
                    if buf[p + 2] + KS_SAMPLE_SHIFT > 0xFF:
                        raise RuntimeError(f"ks_hdr record {r}: sample 0x{buf[p + 2]:02X} cannot shift")
                    buf[p + 2] += KS_SAMPLE_SHIFT
                    hits += 1
                p += 4
                if p + 4 > len(buf):
                    raise RuntimeError(f"ks_hdr record {r}: descriptor at +{off} has no end marker")
            n += hits
    return bytes(buf), n


def convert_asset(disc_id: str, kind: str, raw: bytes, lane_swap: bool,
                  ks_shift: bool = False) -> tuple[bytes, str]:
    if kind == "ks_hdr" and ks_shift:
        conv, note = convert_asset(disc_id, kind, raw, lane_swap)
        conv, n = shift_ks_hdr_samples(conv)
        return conv, f"ks_hdr samples +3 ({n} ids, {note})"
    if disc_id == "6th_core":
        return raw, "copy"
    if kind == "bga1":
        if disc_id == "best_hits":
            conv, sh, ex = translate_any_legacy_bga1(raw, prefer_reva=False)
            return conv, f"bh bga1 (shifted={sh}, op15={ex})"
        if disc_id in REVA_DISCS:
            conv, sh, ex = translate_reva_bga1(raw)
            validate_6th_bga1(conv)
            return conv, f"reva bga1 (shifted={sh}, op15={ex})"
        if disc_id in REVB_C_DISCS:
            conv, sh = translate_mid_late_bga1(raw)
            validate_6th_bga1(conv)
            return conv, f"mid/late bga1 (shifted={sh})"
        raise RuntimeError(f"No BGA1 rule for {disc_id}")
    if kind == "bga2":
        conv, upgraded = convert_bga2_epd_to_6th(raw)
        validate_6th_bga2(conv)
        return conv, "epd u16->u32" if upgraded else "epd u32"
    if kind == "ks_hdr":
        if disc_id in KS_HDR_PREFIX_DISCS and not raw.startswith(b"\x80\x80\x80\x80"):
            return KS_HDR_VOLPAN_PREFIX + raw, "+256B vol/pan"
        return raw, "copy"
    if kind == "ks_body":
        if raw[:4] == b"\x00\x00\x08\x00":
            return b"\x00\x00\x08\x30" + raw[4:], "ks_body 0800->0830"
        return raw, "copy"
    if kind == "chart" and lane_swap:
        conv, n = swap_chart_2p_to_1p(raw)
        return conv, f"2P->1P lane swap ({n} events)"
    return raw, "copy"


def _form1_raw(lba: int, sub: bytes, data2048: bytes) -> bytes:
    return build_form1_sector(lba, sub, data2048)


def _relocate_raw(raw: bytes, lba: int) -> bytes:
    """Move a raw Mode 2 sector to `lba` (EDC/ECC are header-independent in Mode 2)."""
    return raw[:12] + lba_to_msf_bytes(lba) + b"\x02" + raw[16:]


# --------------------------------------------------------------------------------------
# XA transcoding worker (runs in child processes)
# --------------------------------------------------------------------------------------
def _xa_cache_name(job: dict) -> str:
    return (
        f"{job['disc_id']}_m{job['src_mch_id']:03d}_c{job['orig_ch']}_q{job['orig_start_q']}"
        f"_l{job['orig_len_q']}_{job['xa_mode']}_{XA_CACHE_VERSION}.xa2324"
    )


def xa_transcode_job(job: dict) -> dict:
    """Read one 37.8 kHz stream, transcode (cached), and return payload+EDC per output sector."""
    from xa_transcoder import (  # local import keeps the parent light
        transcode_xa_stream_37k_stereo_to_18k_mono,
        transcode_xa_stream_37k_to_18k,
    )

    t0 = time.perf_counter()
    cache_path = Path(job["cache_dir"]) / _xa_cache_name(job)
    n_out = job["xa_sectors"]
    cached = False
    non_audio = 0
    if cache_path.is_file() and cache_path.stat().st_size == n_out * FORM2_DATA_SIZE:
        blob = cache_path.read_bytes()
        payloads = [blob[i * FORM2_DATA_SIZE : (i + 1) * FORM2_DATA_SIZE] for i in range(n_out)]
        cached = True
    else:
        src: list[bytes] = []
        with open(job["bin_path"], "rb") as fp:
            for q in range(job["orig_len_q"]):
                lba = job["mch_lba"] + (job["orig_start_q"] + q) * 4 + job["orig_ch"]
                fp.seek(lba * RAW_SECTOR_SIZE)
                raw = fp.read(RAW_SECTOR_SIZE)
                submode, coding = raw[18], raw[19]
                if not (submode & 0x04) or (coding & 0x15) != 0x01:
                    non_audio += 1
                    src.append(SILENT_PAYLOAD)
                else:
                    src.append(raw[DATA_OFFSET : DATA_OFFSET + FORM2_DATA_SIZE])
        if job["xa_mode"] == "18k_stereo":
            payloads = transcode_xa_stream_37k_to_18k(src)
        else:
            payloads = transcode_xa_stream_37k_stereo_to_18k_mono(src)
        if len(payloads) != n_out:
            raise RuntimeError(f"{_xa_cache_name(job)}: produced {len(payloads)} != manifest {n_out}")
        if non_audio == 0:
            tmp = cache_path.with_suffix(".tmp")
            tmp.write_bytes(b"".join(payloads))
            os.replace(tmp, cache_path)
    sub = bytes(job["subheader"])
    out = bytearray()
    for p in payloads:
        out += p
        out += compute_form2_edc(sub + sub + p)
    return {
        "new_mch_id": job["new_mch_id"],
        "blob": bytes(out),
        "cached": cached,
        "non_audio": non_audio,
        "secs": time.perf_counter() - t0,
    }


# --------------------------------------------------------------------------------------
# 6th_core struct mapping & smoke slots
# --------------------------------------------------------------------------------------
def read_song_slots(exe: bytes, a0: int) -> list[tuple[int, ...]]:
    off = SONG_MASTER_BASE_OFF + a0 * SONG_ENTRY_SIZE
    return [struct.unpack_from("<7H", exe, off + 0x32 + i * 14) for i in range(6)]


def map_6th_songs_to_a0(exe: bytes, songs: list[dict]) -> dict[int, int]:
    """Map manifest global_song_id (6th_core) -> struct a0 by matching all 6 chart slots."""
    out: dict[int, int] = {}
    used: set[int] = set()
    for s in (x for x in songs if x["disc_id"] == "6th_core"):
        mc = {c["label"]: c for c in s["charts"]}
        found = None
        for a0 in PLAYABLE_A0:
            if a0 in used:
                continue
            slots = read_song_slots(exe, a0)
            ok = True
            for lab, sl in zip(SLOT_LABELS, slots):
                c = mc.get(lab)
                if c is None:
                    if sl[0] != 0xFFFF:
                        ok = False
                        break
                elif (sl[0], sl[1], sl[2], sl[6]) != (c["mch_id"], c["ks_hdr_idx"], c["ks_body_idx"], c["chart_idx"]):
                    ok = False
                    break
            if ok:
                found = a0
                break
        if found is None:
            raise RuntimeError(f"6th_core song '{s['title']}' not found in SLPM_870.12 song table")
        used.add(found)
        out[s["global_song_id"]] = found
    if len(out) != len(PLAYABLE_A0):
        raise RuntimeError(f"Mapped {len(out)} 6th_core songs, expected {len(PLAYABLE_A0)}")
    return out


def pick_auto_smoke(manifest: dict) -> list[tuple[int, str]]:
    """Pick representative legacy songs covering every new code path. Returns [(gid, reason)]."""
    songs = manifest["songs"]
    assets = manifest["bmdata_assets"]
    streams = {st["new_mch_id"]: st for st in manifest["mch_streams"]}
    picks: list[tuple[int, str]] = []

    def add(pred, reason):
        for s in songs:
            if s["disc_id"] != "6th_core" and pred(s) and s["global_song_id"] not in {g for g, _ in picks}:
                picks.append((s["global_song_id"], reason))
                return

    add(lambda s: s["needs_2p_to_1p_lane_swap"], "2P->1P lane swap (split_side=2P)")
    bga0_max = max(
        (a for a in assets if a["kind"] == "bga0"),
        key=lambda a: int(a["note"].split("=")[1], 16) if "unpacked=" in a["note"] else 0,
    )
    add(lambda s: s["new_bga_indices"] and s["new_bga_indices"][0] == bga0_max["new_bm_idx"],
        f"largest BGA0 ({bga0_max['note']}) -> 640 KB heap patch")
    add(lambda s: any(c["label"] == "1P_A" and c["chart_source_disc"] == "best_hits" for c in s["charts"]),
        "BEST HITS exclusive ANOTHER graft")
    add(lambda s: s["disc_id"] == "dreams_come_true", "featuring DREAMS COME TRUE")
    add(lambda s: any(c["label"] in ("1P_H", "1P_A") and streams[c["new_mch_id"]]["xa_mode"] == "18k_mono"
                      for c in s["charts"]) and s["disc_id"] != "6th_core",
        "1P HARD/ANOTHER uses a Zone 2 (18.9 kHz Mono) stream")
    add(lambda s: s["disc_id"] == "sound_of_tokyo" and max(s["new_bga_indices"] or [0]) >= 2000,
        "highest BMDATA indices (>= 2000, 32 KB TOC tail)")
    add(lambda s: s["disc_id"] == "clubmix" and len(s["charts"]) >= 4, "mid-gen TOC@10000 + Rev C BGA1")
    add(lambda s: s["disc_id"] == "yebisumix", "Rev A BGA1 + EPD u16->u32 + ks_body 0800->0830")
    return picks


def build_smoke_plan(
    manifest: dict, exe: bytes, a0_by_gid: dict[int, int], spec: str
) -> list[dict]:
    songs = {s["global_song_id"]: s for s in manifest["songs"]}
    if spec == "none":
        return []
    if spec == "auto":
        picks = pick_auto_smoke(manifest)
        # Prefer native slots owning the most exclusive MCH_TABLE ids, so every smoke song can
        # reuse freed ids (the 95-entry table cannot grow before Phase 4 relocates it).
        owners: dict[int, set[int]] = {}
        for a0 in PLAYABLE_A0:
            for sl in read_song_slots(exe, a0):
                if sl[0] != 0xFFFF:
                    owners.setdefault(sl[0], set()).add(a0)
        excl = {a0: sum(1 for mid, o in owners.items() if o == {a0} and mid != 69) for a0 in PLAYABLE_A0}
        slots = sorted(sorted(PLAYABLE_A0, key=lambda a: (-excl[a], a))[: len(picks)])
        pairs = [(a0, gid, reason) for a0, (gid, reason) in zip(slots, picks)]
    else:
        pairs = []
        for item in spec.split(","):
            # "A0=GID" or "A0=GID:bga=native" / "A0=GID:bga1=native" (A/B isolation variants)
            head, *mods = item.strip().split(":")
            a0_s, gid_s = head.split("=")
            pairs.append((int(a0_s, 0), int(gid_s, 0), "manual" + ("" if not mods else " [" + ",".join(mods) + "]")))
    gid_by_a0 = {a0: gid for gid, a0 in a0_by_gid.items()}
    plan = []
    for a0, gid, reason in pairs:
        if a0 not in PLAYABLE_A0:
            raise ValueError(f"Smoke slot a0={a0} outside playable range 4..65")
        plan.append({
            "a0": a0,
            "gid": gid,
            "reason": reason,
            "replaces": songs[gid_by_a0[a0]]["title"],
            "song": songs[gid],
            "bga_mode": ("native" if "bga=native" in reason else
                         "native_bga1" if "bga1=native" in reason else "own"),
        })
    return plan


def fill_song_record(rec: bytearray, s: dict, id_map: dict[int, int] | None, bga_mode: str = "own",
                     faithful: bool = False):
    """Write BGA / BPM / 6 chart slots / stars of manifest song `s` into a 136-byte song entry.

    `id_map` maps manifest `new_mch_id` -> MCH table id (None = identity, Phase 4 full table).
    Returns (bga, effective slot charts, stars).
    """
    bga = list(s["new_bga_indices"]) + [-1] * (3 - len(s["new_bga_indices"]))
    native_bga = list(struct.unpack_from("<3i", rec, 0x00))
    if bga_mode == "native":
        bga = native_bga
    elif bga_mode == "native_bga1":
        bga = [bga[0], native_bga[1], -1]
    struct.pack_into("<3i", rec, 0x00, *bga)
    struct.pack_into("<H", rec, 0x1E, max(1, min(999, int(s["bpm"]))))
    if faithful:
        eff = faithful_slots(s)
    else:
        # Fill missing difficulties the same way as the Phase 2 PoCs (N doubles as H; 1P <-> 2P)
        by = {c["label"]: c for c in s["charts"]}
        eff = {}
        for lab in SLOT_LABELS:
            c = by.get(lab)
            if c is None and lab == "1P_N":
                c = by.get("2P_N")  # 2P-only songs: unmodified 2P chart mirrored (no 1P notes)
            if c is None and lab.endswith("_H"):
                c = by.get(lab[:3] + "N") or (by.get("2P_H") or by.get("2P_N") if lab == "1P_H" else None)
            if c is None and lab == "2P_N":
                c = by.get("1P_N")
            if c is None and lab == "2P_H":
                c = by.get("2P_N") or by.get("1P_H") or by.get("1P_N")
            if c is None and lab == "2P_A":
                c = None if "1P_A" not in by else (by.get("2P_A") or by["1P_A"])
            eff[lab] = c
    for i, lab in enumerate(SLOT_LABELS):
        c = eff[lab]
        if c is None:
            tup = EMPTY_SLOT
        else:
            # docs/chart_slot_params.md: unk1 = keysound volume (clamp 16383), unk2 = XA BGM
            # volume (clamp 32767), unk3 = dead field. 4thmix has unk1/unk2 = 0 -> defaults.
            ks_vol = min(c["unk1"], 16383) if c["unk1"] > 0 else 10000
            bgm_vol = min(c["unk2"], 32767) if c["unk2"] > 0 else 18000
            unk3 = c["unk3"] if 600 <= c["unk3"] <= 1000 else 800
            tup = ((c["new_mch_id"] if id_map is None else id_map[c["new_mch_id"]]), c["new_ks_hdr_idx"], c["new_ks_body_idx"],
                   ks_vol, bgm_vol, unk3, c["new_chart_idx"])
        struct.pack_into("<7H", rec, 0x32 + i * 14, *tup)
    stars = []
    for lab in ("1P_N", "1P_H", "1P_A"):
        c = eff[lab]
        stars.append(0 if c is None else max(1, min(9, int(c["stars"]) or 1)))
    if faithful:  # levels the disc does not store (4thMIX), from RemyWiki
        stars = [v if c and v else st for st, v, c in zip(stars, star_override(s), (eff["1P_N"], eff["1P_H"], eff["1P_A"]))]
    rec[0x22], rec[0x23], rec[0x24] = stars
    return bga, eff, stars


def apply_smoke_plan(exe: bytearray, plan: list[dict], manifest: dict, a0_by_gid: dict[int, int],
                     mch_rows: dict[int, tuple[int, int, int, int, int]], ext: ExtArena,
                     legacy_labels: dict[int, dict[int, tuple[str, int]]]) -> list[dict]:
    """Rewrite selected 136-byte entries; reuse MCH_TABLE ids freed by the replaced 6th songs."""
    if not plan:
        return []
    replaced_a0 = {p["a0"] for p in plan}
    kept_ids: set[int] = {69}  # ending stream
    freed: set[int] = set()
    for a0 in PLAYABLE_A0:
        ids = {sl[0] for sl in read_song_slots(exe, a0) if sl[0] != 0xFFFF}
        (freed if a0 in replaced_a0 else kept_ids).update(ids)
    free_ids = sorted(freed - kept_ids)
    log = []
    for p in plan:
        s = p["song"]
        need = []
        for c in s["charts"]:
            if c["new_mch_id"] not in need:
                need.append(c["new_mch_id"])
        if len(need) > len(free_ids):
            raise RuntimeError(f"Not enough freed MCH_TABLE ids for smoke song '{s['title']}'")
        id_map = {}
        for nm in need:
            tid = free_ids.pop(0)
            id_map[nm] = tid
            struct.pack_into("<5I", exe, MCH_TABLE_OFF + tid * 20, *mch_rows[nm])

        off = SONG_MASTER_BASE_OFF + p["a0"] * SONG_ENTRY_SIZE
        rec = bytearray(exe[off : off + SONG_ENTRY_SIZE])
        if s["disc_id"] != "6th_core":
            # Phase 4 prototype: real title/genre strings (font-8 charset) + blank banner frame
            struct.pack_into("<I", rec, 0x10, ext.cstr(font8_text(s["title"])))
            struct.pack_into("<I", rec, 0x18, ext.cstr(font8_text(s["genre"])))
            struct.pack_into("<h", rec, 0x20, LEGACY_BANNER_FRAME)
            # bank-2 label frames (title / artist / genre) built from the replaced song's templates
            def _asc(x: str) -> str:
                return "".join(c if 32 <= ord(c) < 127 else "-" for c in x).strip()
            f14, f16, f2e = (struct.unpack_from("<h", rec, o)[0] for o in (0x14, 0x16, 0x2E))
            legacy_labels[p["a0"]] = {0x14: (_asc(s.get("artist", "")), f14), 0x16: (_asc(s["genre"]), f16),
                                      0x2E: (_asc(s["title"]), f2e)}
        bga, eff, stars = fill_song_record(rec, s, id_map, p.get("bga_mode", "own"))
        exe[off : off + SONG_ENTRY_SIZE] = rec
        log.append({
            "a0": p["a0"],
            "replaces_6th_banner": p["replaces"],
            "now_plays": f"{s['title']} [{s['disc_id']} gid={s['global_song_id']}]",
            "reason": p["reason"],
            "bga": bga,
            "slots": {lab: (None if eff[lab] is None else {
                "chart": eff[lab]["new_chart_idx"], "ks_hdr": eff[lab]["new_ks_hdr_idx"],
                "ks_body": eff[lab]["new_ks_body_idx"], "mch_table_id": id_map[eff[lab]["new_mch_id"]],
                "stream": eff[lab]["new_mch_id"]}) for lab in SLOT_LABELS},
            "stars": stars,
        })
    return log


# --------------------------------------------------------------------------------------
# Phase 4: every song in one select list (tools/phase4_songs.py)
# --------------------------------------------------------------------------------------
FULL_LIST_TEMPLATE_A0 = 5  # plain unlocked 6th song: template for the unknown 136-byte entry fields


def _label_ascii(x: str) -> str:
    return "".join(c if 32 <= ord(c) < 127 else "-" for c in x).strip()


def merge_patch_log(patches: list[tuple[int, int, int, str]]) -> list[tuple[int, int, int, str]]:
    """Collapse patches hitting the same word: first vanilla, last patched value, joined notes."""
    out: dict[int, list] = {}
    for ram, v, p, n in patches:
        if ram in out:
            out[ram][2] = p
            out[ram][3] += " + " + n
        else:
            out[ram] = [ram, v, p, n]
    return [tuple(x) for x in out.values()]


def list_title(t: str) -> str:
    """Select-list title: a leading '~xxx style~' (4thMIX remix tag, optional '(1P)'/'(2P)') moves to the
    end so the song name shows first (the list row only shows ~16 characters)."""
    m = re.match(r"^~([^~]+)~\s*(?:\([12]P\))?\s*(.+)$", t)
    return f"{m.group(2)} -{m.group(1)}-" if m else t


SELECT_LOGO_CALL = 0x8001D2A0  # select screen top-right logo: jal 0x800524E0 (a0 = id) -> bank 2 frame
LOGO_GETTER = 0x800524E0        # +0x0C: 0 -> 117 (6th), 1 -> 118 (CORE), 2 -> 252 (CS)
LOGO_6TH = 117
LOGO_CROP_W, LOGO_CROP_H, LOGO_BOX_W, LOGO_BOX_H = 96, 13, 104, 32  # "beatmania" of the 6th logo, centred


def select_legacy_logo(p4, bank2, buf: int, frame: int) -> dict:
    """Legacy songs show the plain "beatmania" wordmark (top rows of the 6th logo, same texture, no
    VRAM) in the select screen's top-right logo box instead of the 6thMIX logo. RECORDS keeps its
    version-tag text (0x800487C0 has its own cave)."""
    (part,) = bank2.parts(LOGO_6TH)
    part = bytearray(part)
    part[4], part[5] = LOGO_CROP_W, LOGO_CROP_H  # u / v stay 0 / 0x60: drops the right edge and "6thMIX"
    struct.pack_into("<2h", part, 8, (LOGO_BOX_W - LOGO_CROP_W) // 2, (LOGO_BOX_H - LOGO_CROP_H + 1) // 2)
    rec = struct.pack("<2I", 1, 0) + bytes(part)
    assert len(rec) <= p4.extra_bufs[1] - p4.extra_bufs[0]
    p4.ext.data[buf - p4.ext.base: buf - p4.ext.base + len(rec)] = rec
    from phase4_songs import FIRST_LEGACY

    def cave(a):  # replaces jal 0x800524E0 at 0x8001D2A0 (a0 = song id)
        a.slti("t0", "a0", FIRST_LEGACY)
        a.beq("t0", "zero", "leg"); a.nop()
        a.j(LOGO_GETTER); a.nop()
        a.label("leg")
        a.addiu("sp", "sp", -8); a.sw("ra", 0, "sp")
        a.jal(p4.c_ensure); a.nop()  # extended bank-2 frame table
        a.lw("ra", 0, "sp"); a.addiu("sp", "sp", 8)
        a.jr("ra"); a.addiu("v0", "zero", frame)

    c = p4._cave(cave)
    van = 0x0C000000 | (LOGO_GETTER >> 2) & 0x3FFFFFF
    got = struct.unpack_from("<I", p4.exe, _ram_off(SELECT_LOGO_CALL))[0]
    if got != van:
        raise RuntimeError(f"select logo: 0x{SELECT_LOGO_CALL:08X} = 0x{got:08X}")
    p4.patches.append((SELECT_LOGO_CALL, van, 0x0C000000 | (c >> 2) & 0x3FFFFFF,
                       "ui: select logo -> beatmania wordmark (legacy)"))
    return {"legacy_logo_frame": frame}


def build_full_list(exe: bytearray, ext: ExtArena, manifest: dict, mch_rows: dict, bank2_epd: bytes,
                    aliases: list[tuple[int, int, str]] = (), save_stage: int = 3, sran_diag: bool = False,
                    sran_ident: bool = False, selbgm_table: list[int] | None = None,
                    selbgm_values: list[str] | None = None,
                    measure: bool = False, discs: set[str] | None = None) -> dict:
    """Relocate the song table into EXT with every legacy song appended (ids 67..) and apply the
    Phase 4 select-path widening (tools/phase4_songs.py).

    `discs` = the source discs of this build (None = all 12). SURVIVAL is built only from all 12."""
    all_discs = discs is None or set(DISC_FILES) <= discs
    from phase4_caves import Bank2
    from phase4_mod import HUD_SLOTS, alloc_mod_settings, build_gauge, build_lane_cover, build_list_filter, build_live, build_mod_menu, build_play_options, mod_rows, n_slots, work_bytes
    from phase4_songs import FIRST_LEGACY, LABEL_GROUPS, RANDOM_ID, Phase4

    bank2 = Bank2(bank2_epd)
    ok = (bank2.chars | {" "}) & FONT8_OK
    maxc = {g[0]: g[3] for g in LABEL_GROUPS}

    def text(x: str, n: int) -> str:
        t = "".join(c if c in FONT8_OK else FONT8_SUBST.get(c, " ") for c in x)
        t = "".join(c if c in ok else "-" for c in t)
        return " ".join(t.split())[:n].rstrip() or "-"

    songs = manifest["songs"]
    legacy = [s for s in songs if s["disc_id"] != "6th_core"]
    n_ids = FIRST_LEGACY + len(legacy)
    native = bytearray(exe[SONG_MASTER_BASE_OFF: SONG_MASTER_BASE_OFF + FIRST_LEGACY * SONG_ENTRY_SIZE])
    t0 = FULL_LIST_TEMPLATE_A0 * SONG_ENTRY_SIZE
    tmpl = bytes(native[t0: t0 + SONG_ENTRY_SIZE])
    # Diagnostic aliases: also put legacy song `gid` into native slot a0 (labels of the native song kept).
    # mode 'tmpl' = same template record as the legacy ids, 'own' = the native slot's own record.
    by_gid = {s["global_song_id"]: s for s in songs}
    for a0, gid, mode in aliases:
        own = bytes(native[a0 * SONG_ENTRY_SIZE: (a0 + 1) * SONG_ENTRY_SIZE])
        rec = bytearray(tmpl if mode == "tmpl" else own)
        for o, n in ((0x10, 4), (0x14, 2), (0x16, 2), (0x18, 4), (0x1C, 2), (0x20, 2), (0x2E, 2)):
            rec[o: o + n] = own[o: o + n]
        fill_song_record(rec, by_gid[gid], None)
        native[a0 * SONG_ENTRY_SIZE: (a0 + 1) * SONG_ENTRY_SIZE] = rec
    native = bytes(native)
    recs, ids, artist_ptrs = [], {}, []
    pool: dict[str, int] = {}

    def cstr(x: str) -> int:
        if x not in pool:
            pool[x] = ext.cstr(x)
        return pool[x]

    for k, s in enumerate(legacy):
        sid = FIRST_LEGACY + k
        rec = bytearray(tmpl)
        struct.pack_into("<I", rec, 0x10, cstr(text(list_title(s["title"]), maxc["title"])))
        struct.pack_into("<I", rec, 0x18, cstr(text(f"{DISC_TAGS[s['disc_id']]} - {s['genre']}", maxc["genre"])))
        struct.pack_into("<h", rec, 0x20, LEGACY_BANNER_FRAME)
        artist_ptrs.append(cstr(text(s.get("artist", "") or "-", maxc["artist"])))
        fill_song_record(rec, s, None, faithful=True)  # original N/H/A layout (difficulty_layout)
        recs.append(bytes(rec))
        ids[s["global_song_id"]] = sid
    mch_tab = b"".join(struct.pack("<5I", *mch_rows[i]) for i in range(len(mch_rows)))
    check_layout(songs, None if all_discs else discs)
    p4 = Phase4(bytes(exe), ext, n_ids)
    song_base, mch_base = p4.relocate_tables(native + b"".join(recs), mch_tab)
    p4.candidate_list()
    p4.played_list()
    p4.stage_rows()
    # Only the legacy discs that own songs in this build (a build from fewer source discs drops the rest
    # from VERSION, the version sort ranks and the RECORDS tags).
    owners = {s["disc_id"] for s in legacy}
    disc_tags = {d: t for d, t in DISC_TAGS.items() if d in owners}
    rows = mod_rows(disc_tags, *([selbgm_values] if selbgm_values else []))
    alloc_mod_settings(p4, rows)
    work_size = p4.select_work(work_bytes(rows))
    p4.random_pool()
    p4.diff_mask()
    records_size = p4.records_list()
    score_tb = p4.score_table()
    save = (p4.card_save(score_tb, 2 * 3 * len(legacy) * 12, save_stage, (p4.mod_settings_base, len(rows)))
            if save_stage else {})
    p4.misc()
    # Version sort (sort mode 2): legacy discs in release order, then 6th / CORE / CS (song +0x0C).
    ranks = [len(disc_tags) + struct.unpack_from("<h", native, i * SONG_ENTRY_SIZE + 0x0C)[0] if i < FIRST_LEGACY
             else 0 for i in range(FIRST_LEGACY)]
    ranks += [list(disc_tags).index(s["disc_id"]) for s in legacy]
    version_tbl = p4.version_sort(bytes(ranks))
    # SURVIVAL (main menu DISC CHANGE): every song once in release order (the version sort), each on
    # its lowest difficulty that has a chart (single play slots), except the 2P-side songs of the
    # 2ndMIX / 4thMIX 1P / 2P pairs. Only with all 12 discs; otherwise DISC CHANGE stays as it is.
    survival = {}
    if all_discs:
        from phase4_survival import build_survival
        song_tab = native + b"".join(recs)
        side_2p = {ids[s["global_song_id"]] for s in legacy if s.get("split_side") == "2P"}
        surv = []
        for sid in sorted((i for i in range(4, n_ids) if i != RANDOM_ID and i not in side_2p),
                          key=lambda i: (ranks[i], i)):
            o = sid * SONG_ENTRY_SIZE
            diff = next(d for d in range(3) if struct.unpack_from("<H", song_tab, o + 0x3E + 14 * d)[0] != 0xFFFF)
            surv.append((sid, diff))
        survival = build_survival(p4, surv)
    params = {}
    for name, off in (("title", 0x2E), ("artist", 0x14), ("genre", 0x16)):
        fr = struct.unpack_from("<h", tmpl, off)[0]
        tp = [q for q in bank2.parts(fr) if q[4] == 8 and q[5] == 16]
        xs = [struct.unpack_from("<h", q, 8)[0] for q in tp]
        right = min(xs) < 0
        params[name] = (tp[0][2], struct.unpack_from("<h", tp[0], 10)[0], int(right), max(xs) + 9 if right else min(xs))
    tags = list(disc_tags.values())
    n_extra = n_slots(rows) + len(tags) + 1  # MOD rows, RECORDS tags, select logo; then the LIVE numbers
    p4.labels(bank2, params, artist_ptrs, extra_slots=n_extra + HUD_SLOTS)
    filt = build_list_filter(p4, version_tbl, len(disc_tags))
    if selbgm_table:
        from phase4_selbgm import build_select_bgm
        filt.update(build_select_bgm(p4, selbgm_table))
    mod = build_mod_menu(p4, rows, params["title"][0])
    mod.update(filt)
    # RECORDS top panel: one static version-tag frame per legacy disc (rank = DISC_TAGS index)
    title_fr = struct.unpack_from("<h", tmpl, 0x2E)[0]
    tag_bufs = p4.extra_bufs[n_slots(rows):]
    for tag, buf in zip(tags, tag_bufs):
        fr = bank2.make_frame(tag, title_fr)
        assert len(fr) <= tag_bufs[1] - tag_bufs[0]
        ext.data[buf - ext.base: buf - ext.base + len(fr)] = fr
    p4.records_panel(version_tbl, p4.extra_frame0 + n_slots(rows))
    mod.update(select_legacy_logo(p4, bank2, p4.extra_bufs[n_slots(rows) + len(tags)],
                                  p4.extra_frame0 + n_slots(rows) + len(tags)))
    mod.update(build_play_options(p4, save.get("save_buf"), sran_diag, sran_ident))
    mod.update(build_gauge(p4))
    cover = build_lane_cover(p4)
    mod.update(cover)
    mod.update(build_live(p4, cover, {"frame0": p4.extra_frame0 + n_extra, "bufs": p4.extra_bufs[n_extra:],
                                      "clut": params["title"][0]}))
    if measure:
        from phase4_measure import build_measure
        mod.update(build_measure(p4))
    for ram, data in p4.data_writes:
        exe[_ram_off(ram): _ram_off(ram) + len(data)] = data
    return {"patches": p4.patches, "song_base": song_base, "mch_base": mch_base, "n_ids": n_ids,
            "ids": ids, "work_size": work_size, "score_table_legacy": score_tb, "cand": p4.cand,
            "played": p4.pl, "bss_used": p4.bss.used, **save, "version_rank": version_tbl, "label_params": params, "records_work_size": records_size, **p4.label_info, **mod, **survival}


# --------------------------------------------------------------------------------------
# ISO9660 helpers
# --------------------------------------------------------------------------------------
def _both32(v: int) -> bytes:
    return struct.pack("<I", v) + struct.pack(">I", v)


def rebuild_root_directory(orig_dir: bytes, new_layout: dict[str, tuple[int, int]], drop: set[str]) -> bytes:
    """Rewrite extents/sizes of root directory records; drop records in `drop`."""
    out = bytearray()
    pos = 0
    seen = set()
    while pos < len(orig_dir) and orig_dir[pos]:
        L = orig_dir[pos]
        rec = bytearray(orig_dir[pos : pos + L])
        nlen = rec[32]
        name = bytes(rec[33 : 33 + nlen])
        nm = name.decode("ascii", errors="replace").split(";")[0]
        pos += L
        if name not in (b"\x00", b"\x01"):
            if nm in drop:
                continue
            lba, size = new_layout[nm]
            rec[2:10] = _both32(lba)
            rec[10:18] = _both32(size)
            seen.add(nm)
        out += rec
    missing = set(new_layout) - seen
    if missing:
        raise RuntimeError(f"Root directory lacks records for {missing}")
    if len(out) > FORM1_DATA_SIZE:
        raise RuntimeError("Root directory exceeds one sector")
    return bytes(out) + b"\x00" * (FORM1_DATA_SIZE - len(out))


# --------------------------------------------------------------------------------------
# Main build
# --------------------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR,
                    help="folder with the 12 source .bin images (default: BM_SOURCE_DIR or ./source)")
    ap.add_argument("--no-source-check", action="store_true",
                    help="skip the SHA-1 check of each source disc's executable")
    ap.add_argument("--discs", default="",
                    help="comma-separated disc_ids to build from (default: every disc found in --source-dir; "
                         "6th_core is always used). Songs of the other discs are left out")
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--prefix", default=DEFAULT_PREFIX)
    ap.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument(
        "--smoke", default=None,
        help="'none' (default with the full list), 'auto' (default with --no-full-list: swap "
             "representative legacy songs into the first native slots), "
             "'none' (vanilla 62-song list, all 292 songs only on disc), or 'A0=GID,...' (e.g. '4=5,5=120').",
    )
    ap.add_argument(
        "--xa-scope", choices=("all", "smoke"), default="all",
        help="'smoke' transcodes only streams referenced by the 62 visible slots (fast iteration); "
             "every other stream is left as silent gap sectors.",
    )
    ap.add_argument("--plan-only", action="store_true", help="Print the layout/smoke plan and exit.")
    ap.add_argument(
        "--unlock-all", action="store_true",
        help="TEST ONLY: report every hidden song (SLPM 0x800113A0 list, a0=56..65) as unlocked "
             "by making the unlock-bit test 0x8003581C always return 1.",
    )
    ap.add_argument(
        "--full-list", action="store_true", default=True,
        help="every song in one select list (default; song ids 67.. for legacy songs; needs --smoke none).",
    )
    ap.add_argument("--no-full-list", dest="full_list", action="store_false",
                    help="DEVELOPMENT: keep the vanilla 62-song list (Phase 3 smoke builds)")
    ap.add_argument(
        "--ram8mb", action="store_true",
        help="Raise the heap top to 0x807FFFFC (DuckStation 'Enable 8MB RAM' required; crashes on 2 MB).",
    )
    ap.add_argument("--sprite-buf", type=lambda x: int(x, 0), default=None,
                    help="sprite-bank buffer size (default: 0x2C000 for a 2 MB --full-list build, else vanilla 0x3D400)")
    ap.add_argument("--measure", action="store_true",
                    help="DIAGNOSTIC: record the heap low-water mark and the sprite-bank buffer high-water "
                         "in EXT (tools/phase4_measure.py; read back from a save state)")
    ap.add_argument("--sran-ident", action="store_true",
                    help="DIAGNOSTIC: S-RANDOM keeps every key (rand still drawn)")
    ap.add_argument("--sran-diag", action="store_true",
                    help="DIAGNOSTIC: S-RANDOM moves notes only (keysounds not re-assigned, chart size unchanged)")
    ap.add_argument("--save-stage", type=int, default=3, choices=(0, 1, 2, 3),
                    help="--full-list memory card save: 0 vanilla, 1 name/title, 2 + 4 blocks/size, 3 + legacy scores")
    ap.add_argument("--alias", default="", help="--full-list diagnostics: 'A0=GID:tmpl|own,...'")
    args = ap.parse_args(argv)
    if args.smoke is None:
        args.smoke = "none" if args.full_list else "auto"

    t_all = time.perf_counter()
    from source_discs import present_discs
    have = present_discs(args.source_dir)
    if args.discs:
        want = {d for d in args.discs.split(",") if d} | {"6th_core"}
        if want - set(DISC_FILES):
            raise SystemExit(f"--discs: unknown disc_id(s) {sorted(want - set(DISC_FILES))}")
        have &= want
    if "6th_core" not in have:
        raise SystemExit(f"6thMIX + CORE REMIX ({DISC_FILES['6th_core']}) is required in {args.source_dir}")
    if have != set(DISC_FILES):
        missing = sorted(set(DISC_FILES) - have, key=list(DISC_FILES).index)
        print(f"[0/7] {len(have)}/12 source discs (missing: {', '.join(missing)}): "
              "their songs are left out")
        if args.manifest == DEFAULT_MANIFEST:
            import build_manifest
            args.out_dir.mkdir(parents=True, exist_ok=True)
            args.manifest = args.out_dir / f"{args.prefix}_manifest.json"
            build_manifest.main(["--source-dir", str(args.source_dir), "--discs", ",".join(sorted(have)),
                                 "--json-out", str(args.manifest),
                                 "--md-out", str(args.out_dir / f"{args.prefix}_manifest.md")])
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    summ = manifest["summary"]
    assets = manifest["bmdata_assets"]
    streams = manifest["mch_streams"]
    songs = manifest["songs"]
    assert [a["new_bm_idx"] for a in assets] == list(range(len(assets)))
    assert [s["new_mch_id"] for s in streams] == list(range(len(streams)))
    bga_limit = BGA0_BUF_SIZE - BGA_WORK_AREA_RESERVE

    if not args.no_source_check:
        from source_discs import verify_sources
        verify_sources(args.source_dir, have)
    print(f"[1/7] Loading {len(have)} source discs from {args.source_dir} ...")
    discs = load_source_discs(args.source_dir, have)
    base = discs["6th_core"]
    base_img = base.open()
    base_files = {e.name: e for e in base_img.list_files()}
    exe_entry = base_files["SLPM_870.12"]
    exe = bytearray(base_img.read_file_form1(exe_entry))
    sys6 = base_files["SYS6TH.PAK"]
    sys6_hdr = base_img.read_form1_sector(sys6.lba)
    sys6_count = struct.unpack_from("<I", sys6_hdr, 4)[0]
    if (sys6_count + 1) * 8 > (1 << TOC_PAK_STRIDE_SHIFT):
        raise RuntimeError(f"SYS6TH TOC ({sys6_count} entries) does not fit the 0x1000 pak slot")
    sys6_new: bytes | None = None   # rebuilt SYS6TH.PAK (else relocated verbatim)
    selbgm_table = selbgm_values = None
    if args.full_list:
        from phase4_selbgm import append_pak, build_hybrids
        sb_entries, selbgm_table, sb_notes, selbgm_values = build_hybrids(
            base_img, {d: str(x.path) for d, x in discs.items()})
        sys6_raw0 = base_img.read_file_form1(sys6)[:sys6.size]
        if set(DISC_FILES) <= have:   # SURVIVAL (all 12 discs): its logo from 5thMIX on DISC CHANGE
            from phase4_survival_logo import SRC_ENTRY, SRC_TOC, patch_sys6th
            from phase4_selbgm import read_pak
            sys6_raw0 = patch_sys6th(sys6_raw0, read_pak(discs["5thmix"].open(), "SYSDATA", SRC_TOC)[SRC_ENTRY])
            print("  SURVIVAL logo: 5thMIX SYSDATA[9] frames 21 / 22 -> main menu DISC CHANGE")
        sys6_new = append_pak(sys6_raw0, sb_entries)
        n6 = struct.unpack_from("<I", sys6_new, 4)[0]
        if (n6 + 1) * 8 > (1 << TOC_PAK_STRIDE_SHIFT):
            raise RuntimeError(f"SYS6TH TOC ({n6} entries) does not fit the 0x1000 pak slot")
        print(f"  SELECT BGM: {len(sb_entries) // 2} hybrid banks -> SYS6TH {sys6_count} -> {n6} entries "
              f"({len(sys6_new) // FORM1_DATA_SIZE} sectors)")
        for nt in sb_notes:
            print(f"    {nt}")

    # ---------------- BMDATA layout ----------------
    lane_swap_idx = {
        c["new_chart_idx"] for s in songs if s["needs_2p_to_1p_lane_swap"] for c in s["charts"]
    }
    n_bm = len(assets)
    toc_sectors = ((n_bm + 1) * 8 + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
    chunk_bytes = toc_sectors * FORM1_DATA_SIZE
    if chunk_bytes > 0x7FFF:
        raise RuntimeError(f"BMDATA TOC {toc_sectors} sectors exceeds the 15-sector immediate limit")
    ext_base = TOC_BASE + (1 << TOC_PAK_STRIDE_SHIFT) + chunk_bytes
    ext = ExtArena(ext_base, EXT_MAX if args.full_list else EXT_SIZE)

    # ---------------- EXE patches (before the layout: EXT decides the EXE size) ----------------
    a0_by_gid = map_6th_songs_to_a0(bytes(exe), songs)
    if args.full_list and args.smoke != "none":
        raise SystemExit("--full-list needs --smoke none (legacy songs get their own ids 67..)")
    smoke_plan = build_smoke_plan(manifest, bytes(exe), a0_by_gid, args.smoke)
    print(f"  6th_core song table mapped: {len(a0_by_gid)}/62; smoke slots: {len(smoke_plan)}")
    for p in smoke_plan:
        s = p["song"]
        print(f"    a0={p['a0']:2d} (banner '{p['replaces']}') <- gid {s['global_song_id']:3d} "
              f"{s['disc_id']}: {s['title']}  [{p['reason']}]")
    if args.plan_only:
        return 0

    patch_log: list[tuple[int, int, int, str]] = []
    apply_checked_patches(exe, BGA0_HEAP_PATCHES)
    patch_log += BGA0_HEAP_PATCHES
    sprite_buf = args.sprite_buf if args.sprite_buf is not None else (
        SPRITE_BUF_VANILLA if args.ram8mb or not args.full_list else SPRITE_BUF_2MB)
    if sprite_buf != SPRITE_BUF_VANILLA:
        sp = sprite_buf_patches(sprite_buf)
        apply_checked_patches(exe, sp)
        patch_log += sp
        print(f"  sprite-bank buffer 0x{SPRITE_BUF_VANILLA:X} -> 0x{sprite_buf:X}")
    if args.ram8mb:
        apply_checked_patches(exe, RAM8MB_PATCHES)
        patch_log += RAM8MB_PATCHES
        assert struct.unpack_from("<I", exe, 0x30)[0] == RAM8MB_STACK_EXE[0]
        struct.pack_into("<I", exe, 0x30, RAM8MB_STACK_EXE[1])
    if args.unlock_all:
        if args.full_list:
            raise SystemExit("--unlock-all: the full list has a run-time UNLOCK ALL (MOD menu) instead")
        unlock = UNLOCK_ALL_PATCHES + build_stage_list_unlock_patches(exe)
        apply_checked_patches(exe, unlock)
        patch_log += unlock
    mch_rows: dict[int, tuple[int, int, int, int, int]] = {}
    for st in streams:
        mch_rows[st["new_mch_id"]] = (
            st["assigned_ch"], st["assigned_start_q"], st["orig_len_q"], st["fnum"], st["flag"]
        )
    for mid in range(MCH_TABLE_NATIVE):
        orig = struct.unpack_from("<5I", exe, MCH_TABLE_OFF + mid * 20)
        st = streams[mid]
        assert st["disc_id"] == "6th_core" and st["src_mch_id"] == mid
        assert (orig[0], orig[1], orig[2]) == (st["orig_ch"], st["orig_start_q"], st["orig_len_q"])
        struct.pack_into("<5I", exe, MCH_TABLE_OFF + mid * 20, *mch_rows[mid])
    legacy_labels: dict[int, dict[int, tuple[str, int]]] = {}
    smoke_log = apply_smoke_plan(exe, smoke_plan, manifest, a0_by_gid, mch_rows, ext, legacy_labels)
    full = None
    song_base = SONG_TABLE_RAM
    if args.full_list:
        sys6_raw = base_img.read_file_form1(sys6)
        so6, sz6 = struct.unpack_from("<2I", sys6_raw, 7 * 8)
        bank2_epd = sys6_raw[so6 * FORM1_DATA_SIZE: so6 * FORM1_DATA_SIZE + sz6]  # SYS6TH[6] = sprite bank 2
        aliases = []
        if args.alias:
            gid_by_a0 = {a0: g for g, a0 in a0_by_gid.items()}
            titles = {x["global_song_id"]: x["title"] for x in songs}
            for item in args.alias.split(","):
                head, mode = item.split(":")
                a0_s, gid_s = head.split("=")
                aliases.append((int(a0_s), int(gid_s), mode))
                print(f"    alias a0={a0_s} (6th '{titles[gid_by_a0[int(a0_s)]]}') <- {titles[int(gid_s)]} [{mode}]")
        full = build_full_list(exe, ext, manifest, mch_rows, bank2_epd, aliases, args.save_stage, args.sran_diag,
                               args.sran_ident, selbgm_table, selbgm_values, args.measure, have)
        apply_checked_patches(exe, full["patches"])
        patch_log += full["patches"]
        song_base = full["song_base"]
        print(f"  phase4 full list: {full['n_ids']} song ids ({len(full['ids'])} legacy at 67..), "
              f"{len(full['patches'])} patched words, select work {full['work_size']} B")
    if legacy_labels:
        sys6_raw = base_img.read_file_form1(sys6)
        so6, sz6 = struct.unpack_from("<2I", sys6_raw, 7 * 8)
        bank2 = sys6_raw[so6 * FORM1_DATA_SIZE: so6 * FORM1_DATA_SIZE + sz6]  # SYS6TH[6] = sprite bank 2
        gw = {g: struct.unpack_from("<I", exe, _ram_off(g))[0] for g in LABEL_GETTERS.values()}
        frames, cave_patches = build_label_caves(ext, bank2, legacy_labels, song_base, gw)
        for sid, fr in frames.items():
            if full:
                off = song_base - ext.base + sid * SONG_ENTRY_SIZE
                buf = ext.data
            else:
                off = SONG_MASTER_BASE_OFF + sid * SONG_ENTRY_SIZE
                buf = exe
            struct.pack_into("<h", buf, off + 0x14, fr[0x14])
            struct.pack_into("<h", buf, off + 0x1C, fr[0x14])
            struct.pack_into("<h", buf, off + 0x16, fr[0x16])
            struct.pack_into("<h", buf, off + 0x2E, fr[0x2E])
        apply_checked_patches(exe, cave_patches)
        patch_log += cave_patches
        print(f"  phase4 label frames: {len(legacy_labels)} legacy songs, {len(cave_patches)} getter hooks")
    # PS-X EXE t_size must be a multiple of 2048: round the EXT end (= new heap bottom) up.
    new_t_size = -(-(ext_base + max(len(ext.data), 0 if args.full_list else EXT_SIZE) - EXE_T_ADDR) // FORM1_DATA_SIZE) * FORM1_DATA_SIZE
    heap_bottom = EXE_T_ADDR + new_t_size
    # Extend the EXE so the BIOS loader also maps [old end, heap_bottom) (zeros + EXT contents).
    assert struct.unpack_from("<I", exe, 0x1C)[0] == 0x70000
    exe.extend(b"\0" * (EXE_HDR + new_t_size - len(exe)))
    struct.pack_into("<I", exe, 0x1C, new_t_size)
    exe[_ram_off(ext.base) : _ram_off(ext.base) + len(ext.data)] = ext.data
    toc_patches = build_toc_patch_list(chunk_bytes, heap_bottom)
    apply_checked_patches(exe, toc_patches)
    patch_log += toc_patches
    patch_log = merge_patch_log(patch_log)
    print(f"  EXT 0x{ext.base:08X}..0x{ext.base + len(ext.data):08X} ({len(ext.data):,} B), "
          f"heap bottom 0x{heap_bottom:08X}, EXE t_size 0x{new_t_size:X}")
    so = toc_sectors
    bm_layout = []
    for a in assets:
        bm_layout.append(so)
        so += a["sectors"]
    bm_total = so

    mch_total = summ["mchdata_total_sectors"]
    exe_sectors = (len(exe) + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
    order = ["MCHDATA.PAK", "SLPM_870.12", "BMDATA.PAK", "SYS6TH.PAK", "BM6TH.STR"]
    sizes = {
        "MCHDATA.PAK": mch_total,
        "SLPM_870.12": exe_sectors,
        "BMDATA.PAK": bm_total,
        "SYS6TH.PAK": len(sys6_new) // FORM1_DATA_SIZE if sys6_new else sys6.sector_count,
        "BM6TH.STR": base_files["BM6TH.STR"].sector_count,
    }
    lba = 24
    layout: dict[str, int] = {}
    for nm in order:
        layout[nm] = lba
        lba += sizes[nm]
    orig_tail_lba = base_files["BM6DMY."].lba + base_files["BM6DMY."].sector_count
    postgap = base_img.total_sectors - orig_tail_lba
    total_sectors = lba + postgap
    print(f"  BMDATA: {n_bm} entries, TOC {toc_sectors} sec, total {bm_total:,} sec (manifest {summ['bmdata_total_sectors']:,})")
    for nm in order:
        print(f"  {nm:12s} LBA {layout[nm]:7,d}  {sizes[nm]:7,d} sec")
    print(f"  postgap {postgap} sec -> TOTAL {total_sectors:,} / 450,000 sectors "
          f"({total_sectors * RAW_SECTOR_SIZE / 1e9:.3f} GB, headroom {450_000 - total_sectors:,})")
    if total_sectors > 450_000 - 150:
        raise RuntimeError("Image exceeds the 99:59:74 MSF limit")


    # Streams to transcode
    if args.xa_scope == "all":
        xa_ids = set(range(len(streams)))
    else:
        xa_ids = set()
        mch_tab = [struct.unpack_from("<5I", exe, MCH_TABLE_OFF + i * 20) for i in range(MCH_TABLE_NATIVE)]
        rows_to_stream = {v: k for k, v in mch_rows.items()}
        for a0 in PLAYABLE_A0:
            for sl in read_song_slots(bytes(exe), a0):
                if sl[0] != 0xFFFF:
                    xa_ids.add(rows_to_stream[mch_tab[sl[0]]])
        xa_ids.add(69)

    # ---------------- Output ----------------
    args.out_dir.mkdir(parents=True, exist_ok=True)
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    out_bin = args.out_dir / f"{args.prefix}_disc.bin"
    out_cue = args.out_dir / f"{args.prefix}.cue"
    tmp_bin = out_bin.with_suffix(".bin.partial")
    report: dict = {
        "image": str(out_bin), "total_sectors": total_sectors, "layout": {
            nm: {"lba": layout[nm], "sectors": sizes[nm]} for nm in order},
        "postgap_sectors": postgap, "dropped_files": ["BM6DMY."],
        "bmdata": {"entries": n_bm, "toc_sectors": toc_sectors, "total_sectors": bm_total},
        "exe_patches": [
            {"ram": f"0x{r:08X}", "file_off": f"0x{_ram_off(r):06X}", "vanilla": f"0x{v:08X}",
             "patched": f"0x{p:08X}", "note": n} for r, v, p, n in patch_log],
        "toc_base": f"0x{TOC_BASE:08X}", "toc_pak_stride": f"0x{1 << TOC_PAK_STRIDE_SHIFT:X}",
        "toc_chunk_bytes": chunk_bytes, "heap_bottom": f"0x{heap_bottom:08X}",
        "smoke": smoke_log, "xa_scope": args.xa_scope,
        "full_list": None if full is None else {
            k: (f"0x{v:08X}" if isinstance(v, int) and v > 0xFFFF else v)
            for k, v in full.items() if k not in ("patches", "ids")},
    }

    print(f"[2/7] Writing system area + MCHDATA gap fill -> {tmp_bin.name}")
    t0 = time.perf_counter()
    fp = open(tmp_bin, "wb")
    try:
        # System area LBA 0..23
        pvd = bytearray(base_img.read_form1_sector(16))
        pvd[80:88] = _both32(total_sectors)
        root_raw = base_img.read_raw_sector(22)
        new_files = {nm: (layout[nm], sizes[nm] * FORM1_DATA_SIZE) for nm in order}
        new_files["SYSTEM.CNF"] = (base_files["SYSTEM.CNF"].lba, base_files["SYSTEM.CNF"].size)
        root = rebuild_root_directory(base_img.read_form1_sector(22), new_files, {"BM6DMY."})
        for l in range(24):
            raw = base_img.read_raw_sector(l)
            if l == 16:
                raw = _form1_raw(16, raw[16:20], bytes(pvd))
            elif l == 22:
                raw = _form1_raw(22, root_raw[16:20], root)
            elif l == base_files["SYSTEM.CNF"].lba and args.ram8mb:
                cnf = raw[24:24 + FORM1_DATA_SIZE]
                assert cnf.count(RAM8MB_STACK_CNF[0]) == 1, "SYSTEM.CNF STACK line"
                raw = _form1_raw(l, raw[16:20], cnf.replace(*RAM8MB_STACK_CNF))
            fp.write(raw)

        gap_tmpl = build_form2_sector(0, XA_GAP_SUBHEADER, SILENT_PAYLOAD, include_edc=True)
        head, tail = gap_tmpl[:12], gap_tmpl[15:]
        mch_lba = layout["MCHDATA.PAK"]
        CH = 4096
        for b in range(0, mch_total, CH):
            fp.write(b"".join(head + lba_to_msf_bytes(mch_lba + r) + tail
                              for r in range(b, min(mch_total, b + CH))))
        print(f"  {mch_total:,} gap sectors in {time.perf_counter() - t0:.1f}s")

        # ---------------- SLPM_870.12 ----------------
        print("[3/7] Writing patched SLPM_870.12")
        exe_lba = layout["SLPM_870.12"]
        exe_pad = bytes(exe) + b"\x00" * (exe_sectors * FORM1_DATA_SIZE - len(exe))
        for k in range(exe_sectors):
            sub = SUB_DATA_EOF if k == exe_sectors - 1 else SUB_DATA
            fp.write(_form1_raw(exe_lba + k, sub, exe_pad[k * FORM1_DATA_SIZE : (k + 1) * FORM1_DATA_SIZE]))

        # ---------------- BMDATA.PAK ----------------
        print(f"[4/7] Building BMDATA.PAK (converting + packing {n_bm:,} assets)")
        t0 = time.perf_counter()
        bm_lba = layout["BMDATA.PAK"]
        toc = bytearray(toc_sectors * FORM1_DATA_SIZE)
        struct.pack_into("<2I", toc, 0, toc_sectors, n_bm)
        for a, so_i in zip(assets, bm_layout):
            struct.pack_into("<2I", toc, (a["new_bm_idx"] + 1) * 8, so_i, a["conv_bytes"])
        for k in range(toc_sectors):
            fp.write(_form1_raw(bm_lba + k, SUB_DATA, bytes(toc[k * FORM1_DATA_SIZE : (k + 1) * FORM1_DATA_SIZE])))
        n_copied = n_rebuilt = 0
        notes: dict[str, int] = {}
        asset_sha1: list[str] = []
        lane_swap_log = []
        bga0_real_max = (0, "", 0)
        # ks_hdr assets whose ks_body loads at 0x800 (moved to 0x830): their sample ids shift by +3.
        by_new = {a["new_bm_idx"]: a for a in assets}
        body_at_800: dict[int, bool] = {}
        hdr_shift: dict[int, bool] = {}
        for s in songs:
            for c in s["charts"]:
                bi = c["new_ks_body_idx"]
                if bi not in body_at_800:
                    ba = by_new[bi]
                    head = discs[ba["disc_id"]].read_asset_raw_sectors(ba["src_bm_idx"])[0][:4]
                    body_at_800[bi] = head == b"\x00\x00\x08\x00"
                hi = c["new_ks_hdr_idx"]
                if hdr_shift.setdefault(hi, body_at_800[bi]) != body_at_800[bi]:
                    raise RuntimeError(f"ks_hdr BMDATA[{hi}] is paired with ks_body at both 0x800 and 0x830")
        ks_shift_idx = {hi for hi, v in hdr_shift.items() if v}
        print(f"  ks_hdr sample renumber (+3, body 0x800 -> 0x830): {len(ks_shift_idx)} headers")
        for a, so_i in zip(assets, bm_layout):
            d = discs[a["disc_id"]]
            raw, raw_secs = d.read_asset_raw_sectors(a["src_bm_idx"])
            if len(raw) != a["orig_bytes"]:
                raise RuntimeError(f"{a['disc_id']}[{a['src_bm_idx']}] size {len(raw)} != manifest {a['orig_bytes']}")
            conv, note = convert_asset(a["disc_id"], a["kind"], raw, a["new_bm_idx"] in lane_swap_idx,
                                       a["new_bm_idx"] in ks_shift_idx)
            if a["kind"] == "bga0" and "unpacked=" in a["note"]:
                # Header "unpacked" under-reports legacy BGA0 by up to ~23 KB: decode for real when close.
                claimed = int(a["note"].split("=")[1], 16)
                if claimed > bga_limit - 0x10000:
                    real = bga0_unpacked_size(conv)
                    bga0_real_max = max(bga0_real_max, (real, a["disc_id"], a["src_bm_idx"]))
                    if real > bga_limit:
                        raise RuntimeError(f"BGA0 {a['disc_id']}[{a['src_bm_idx']}] really unpacks to 0x{real:X} "
                                           f"(header 0x{claimed:X}) and overlaps the gameplay work area "
                                           f"(> 0x{bga_limit:X})")
            if len(conv) != a["conv_bytes"]:
                raise RuntimeError(
                    f"BMDATA[{a['new_bm_idx']}] {a['disc_id']}[{a['src_bm_idx']}] {a['kind']}: "
                    f"converted {len(conv)} B != manifest {a['conv_bytes']} B ({note} vs '{a['note']}')"
                )
            if "lane swap" in note:
                lane_swap_log.append({"new_bm_idx": a["new_bm_idx"], "src": f"{a['disc_id']}[{a['src_bm_idx']}]", "note": note})
            key = note.split(" (")[0]
            notes[key] = notes.get(key, 0) + 1
            asset_sha1.append(hashlib.sha1(conv).hexdigest())
            n_sec = a["sectors"]
            assert n_sec == (len(conv) + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
            padded = conv + b"\x00" * (n_sec * FORM1_DATA_SIZE - len(conv))
            is_last_asset = a["new_bm_idx"] == n_bm - 1
            out = []
            for k in range(n_sec):
                l_abs = bm_lba + so_i + k
                chunk = padded[k * FORM1_DATA_SIZE : (k + 1) * FORM1_DATA_SIZE]
                last = is_last_asset and k == n_sec - 1
                src_raw = raw_secs[k] if k < len(raw_secs) else None
                if (
                    not last and src_raw is not None
                    and src_raw[16:24] == SUB_DATA + SUB_DATA
                    and src_raw[DATA_OFFSET : DATA_OFFSET + FORM1_DATA_SIZE][: len(conv) - k * FORM1_DATA_SIZE]
                    == chunk[: len(conv) - k * FORM1_DATA_SIZE]
                ):
                    out.append(_relocate_raw(src_raw, l_abs))
                    n_copied += 1
                else:
                    out.append(_form1_raw(l_abs, SUB_DATA_EOF if last else SUB_DATA, chunk))
                    n_rebuilt += 1
            fp.write(b"".join(out))
        print(f"  {n_bm} assets in {time.perf_counter() - t0:.1f}s "
              f"(raw-relocated {n_copied:,} / rebuilt {n_rebuilt:,} sectors)")
        print(f"  conversions: {notes}")
        print(f"  largest real BGA0 unpack: 0x{bga0_real_max[0]:X} ({bga0_real_max[1]}[{bga0_real_max[2]}]) "
              f"<= work-area floor 0x{bga_limit:X}")
        report["bmdata"]["conversions"] = notes
        report["bmdata"]["bga0_real_unpack_max"] = {
            "bytes": bga0_real_max[0], "src": f"{bga0_real_max[1]}[{bga0_real_max[2]}]",
            "buffer": BGA0_BUF_SIZE, "work_area_floor": bga_limit,
        }
        report["bmdata"]["lane_swaps"] = lane_swap_log

        # ---------------- SYS6TH.PAK + BM6TH.STR + postgap ----------------
        print("[5/7] Relocating SYS6TH.PAK, BM6TH.STR and postgap")
        if sys6_new:
            l6 = layout["SYS6TH.PAK"]
            n6s = len(sys6_new) // FORM1_DATA_SIZE
            fp.write(b"".join(_form1_raw(l6 + k, SUB_DATA_EOF if k == n6s - 1 else SUB_DATA,
                                         sys6_new[k * FORM1_DATA_SIZE: (k + 1) * FORM1_DATA_SIZE]) for k in range(n6s)))
        for nm in (("BM6TH.STR",) if sys6_new else ("SYS6TH.PAK", "BM6TH.STR")):
            src = base_files[nm]
            dst = layout[nm]
            base_img.fp.seek(src.lba * RAW_SECTOR_SIZE)
            for b in range(0, src.sector_count, CH):
                n = min(CH, src.sector_count - b)
                buf = base_img.fp.read(n * RAW_SECTOR_SIZE)
                fp.write(b"".join(_relocate_raw(buf[i * RAW_SECTOR_SIZE : (i + 1) * RAW_SECTOR_SIZE], dst + b + i)
                                  for i in range(n)))
        tail_lba = layout["BM6TH.STR"] + sizes["BM6TH.STR"]
        base_img.fp.seek(orig_tail_lba * RAW_SECTOR_SIZE)
        buf = base_img.fp.read(postgap * RAW_SECTOR_SIZE)
        fp.write(b"".join(_relocate_raw(buf[i * RAW_SECTOR_SIZE : (i + 1) * RAW_SECTOR_SIZE], tail_lba + i)
                          for i in range(postgap)))
        assert fp.tell() == total_sectors * RAW_SECTOR_SIZE, (fp.tell(), total_sectors)

        # ---------------- MCHDATA.PAK XA streams ----------------
        print(f"[6/7] Two-Zone XA: transcoding {len(xa_ids)}/{len(streams)} streams on {args.jobs} workers "
              f"(cache: {args.cache_dir})")
        t0 = time.perf_counter()
        occ = bytearray(mch_total)
        jobs = []
        for st in streams:
            period = 8 if st["assigned_coding"] == 0x05 else 16
            first = st["assigned_start_q"] * 4 + (st["assigned_ch"] % 4)
            last = first + (st["xa_sectors"] - 1) * period
            end_lba = st["assigned_start_q"] * 4 + st["orig_len_q"] * 4
            if last >= mch_total:
                raise RuntimeError(f"stream {st['new_mch_id']} exceeds MCHDATA ({last} >= {mch_total})")
            if (first % period) != st["assigned_ch"]:
                raise RuntimeError(f"stream {st['new_mch_id']} lane {first % period} != ch {st['assigned_ch']}")
            if last > end_lba:
                raise RuntimeError(f"stream {st['new_mch_id']} audio outruns its LBA window")
            for i in range(st["xa_sectors"]):
                r = first + i * period
                if occ[r]:
                    raise RuntimeError(f"XA overlap at rel {r} (stream {st['new_mch_id']})")
                occ[r] = 1
            if st["new_mch_id"] not in xa_ids:
                continue
            d = discs[st["disc_id"]]
            jobs.append({
                "new_mch_id": st["new_mch_id"], "disc_id": st["disc_id"], "src_mch_id": st["src_mch_id"],
                "orig_ch": st["orig_ch"], "orig_start_q": st["orig_start_q"], "orig_len_q": st["orig_len_q"],
                "xa_mode": st["xa_mode"], "xa_sectors": st["xa_sectors"],
                "subheader": [st["fnum"], st["assigned_ch"], XA_SUBMODE_AUDIO, st["assigned_coding"]],
                "bin_path": str(d.path), "mch_lba": d.mchdata_lba, "cache_dir": str(args.cache_dir),
            })
        report["mchdata"] = {"total_sectors": mch_total, "occupied_sectors": sum(occ),
                             "transcoded_streams": len(jobs)}
        jobs.sort(key=lambda j: -j["orig_len_q"])  # longest first for better load balancing
        done = cached = non_audio = 0
        by_id = {st["new_mch_id"]: st for st in streams}
        with cf.ProcessPoolExecutor(max_workers=args.jobs) as pool:
            futs = [pool.submit(xa_transcode_job, j) for j in jobs]
            for fut in cf.as_completed(futs):
                res = fut.result()
                st = by_id[res["new_mch_id"]]
                sub = bytes((st["fnum"], st["assigned_ch"], XA_SUBMODE_AUDIO, st["assigned_coding"]))
                period = 8 if st["assigned_coding"] == 0x05 else 16
                first = st["assigned_start_q"] * 4 + (st["assigned_ch"] % 4)
                blob = res["blob"]
                rec = FORM2_DATA_SIZE + 4
                for i in range(st["xa_sectors"]):
                    l_abs = mch_lba + first + i * period
                    p = blob[i * rec : (i + 1) * rec]
                    fp.seek(l_abs * RAW_SECTOR_SIZE)
                    fp.write(SYNC_BYTES + lba_to_msf_bytes(l_abs) + b"\x02" + sub + sub + p)
                done += 1
                cached += res["cached"]
                non_audio += res["non_audio"]
                if done % 25 == 0 or done == len(jobs):
                    print(f"  {done}/{len(jobs)} streams ({cached} cached) {time.perf_counter() - t0:.0f}s")
        report["mchdata"]["cached_streams"] = cached
        report["mchdata"]["non_audio_source_sectors"] = non_audio
        if non_audio:
            print(f"  WARNING: {non_audio} non-audio source sectors inside stream windows were muted")
    finally:
        fp.close()

    os.replace(tmp_bin, out_bin)
    out_cue.write_text(f'FILE "{out_bin.name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n',
                       encoding="ascii", newline="\n")

    # ---------------- Verification ----------------
    print("[7/7] Read-back verification")
    verify = verify_image(out_bin, layout, sizes, assets, bm_layout, asset_sha1, exe, streams, xa_ids,
                          patch_log)
    report["verify"] = verify
    for d in discs.values():
        d.close()
    rep_path = args.out_dir / f"{args.prefix}_build_report.json"
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[DONE] {out_cue}\n       {out_bin} ({out_bin.stat().st_size:,} bytes, {total_sectors:,} sectors)"
          f"\n       report: {rep_path}\n       total {time.perf_counter() - t_all:.0f}s")
    return 0


def verify_image(out_bin: Path, layout, sizes, assets, bm_layout, asset_sha1, exe, streams, xa_ids,
                 patches) -> dict:
    res: dict = {}
    with PsxBinImage(str(out_bin)) as img:
        files = {e.name: e for e in img.list_files()}
        assert "BM6DMY." not in files
        for nm, l in layout.items():
            e = files[nm]
            assert e.lba == l and e.size == sizes[nm] * FORM1_DATA_SIZE, (nm, e.lba, e.size)
        assert struct.unpack_from("<I", img.read_pvd(), 80)[0] == img.total_sectors
        res["iso_directory"] = "ok"

        exe_rb = img.read_file_form1(files["SLPM_870.12"])
        assert exe_rb == bytes(exe)
        for ram, _v, p, _n in patches:
            assert struct.unpack_from("<I", exe_rb, _ram_off(ram))[0] == p
        res["exe"] = f"ok ({len(patches)} patched words)"

        bm = files["BMDATA.PAK"]
        toc_sec = struct.unpack_from("<I", img.read_form1_sector(bm.lba), 0)[0]
        toc = b"".join(img.read_form1_sector(bm.lba + k) for k in range(toc_sec))
        bad = 0
        for a, so_i, h in zip(assets, bm_layout, asset_sha1):
            so, sz = struct.unpack_from("<2I", toc, (a["new_bm_idx"] + 1) * 8)
            assert (so, sz) == (so_i, a["conv_bytes"])
            n = (sz + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
            img.fp.seek((bm.lba + so) * RAW_SECTOR_SIZE)
            buf = img.fp.read(n * RAW_SECTOR_SIZE)
            data = b"".join(buf[i * RAW_SECTOR_SIZE + DATA_OFFSET : i * RAW_SECTOR_SIZE + DATA_OFFSET + FORM1_DATA_SIZE]
                            for i in range(n))[:sz]
            if hashlib.sha1(data).hexdigest() != h:
                bad += 1
        assert bad == 0, f"{bad} BMDATA assets failed SHA1 read-back"
        res["bmdata_assets"] = f"ok ({len(assets)} SHA1 matches)"

        # EDC/ECC spot checks across every region
        import random

        rng = random.Random(12345)
        f1 = [16, 22] + [layout["SLPM_870.12"] + k for k in (0, sizes["SLPM_870.12"] - 1)]
        f1 += [bm.lba + rng.randrange(sizes["BMDATA.PAK"]) for _ in range(400)] + [bm.lba + sizes["BMDATA.PAK"] - 1]
        f1 += [layout["SYS6TH.PAK"] + rng.randrange(sizes["SYS6TH.PAK"]) for _ in range(40)]
        f1_bad = 0
        for l in f1:
            raw = img.read_raw_sector(l)
            if raw[18] & 0x20:
                continue
            if build_form1_sector(l, raw[16:20], raw[24:2072]) != raw:
                f1_bad += 1
        f2_bad = 0
        mch = files["MCHDATA.PAK"]
        f2 = [mch.lba + rng.randrange(sizes["MCHDATA.PAK"]) for _ in range(2000)]
        for st in streams:
            if st["new_mch_id"] in xa_ids:
                f2.append(mch.lba + st["assigned_start_q"] * 4 + st["assigned_ch"] % 4)
        for l in f2:
            raw = img.read_raw_sector(l)
            if raw[12:15] != lba_to_msf_bytes(l):
                f2_bad += 1
            elif raw[2348:2352] != compute_form2_edc(raw[16:2348]):
                f2_bad += 1
        assert f1_bad == 0 and f2_bad == 0, (f1_bad, f2_bad)
        res["edc_ecc_samples"] = f"ok (form1 {len(f1)}, form2 {len(f2)})"
        # Every stream's first sector carries its assigned channel/coding
        for st in streams:
            if st["new_mch_id"] not in xa_ids:
                continue
            raw = img.read_raw_sector(mch.lba + st["assigned_start_q"] * 4 + st["assigned_ch"] % 4)
            assert raw[16:20] == bytes((st["fnum"], st["assigned_ch"], XA_SUBMODE_AUDIO, st["assigned_coding"]))
        res["xa_stream_heads"] = "ok"
    for k, v in res.items():
        print(f"  {k}: {v}")
    return res


if __name__ == "__main__":
    raise SystemExit(main())
