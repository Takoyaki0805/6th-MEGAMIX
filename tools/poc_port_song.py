#!/usr/bin/env python3
"""
Phase 2 PoC: Cross-Generation 1-Song Port into `beatmania 6thMIX + CORE REMIX` (SLPM-87012).

Ports "CRYMSON" (DIGITAL HARDCORE / RAM, BPM 240, 5thMIX `sid=5`, initially thought to be "THE EARTH LIGHT" before 5thMIX struct base alignment was corrected from 0x05EA98 to 0x05E8C4) from `beatmania APPEND 5thMIX`
(`SLPM-86322`) into Song Entry `a0 = 4` (Playable Song [00], `0x068704`, replacing "BATTERY BOOM")
of `6thMIX + CORE REMIX`:
- Contiguous BMDATA.PAK Injection (`so = 149..402`, 254 sectors <= 270 sectors owned by BATTERY BOOM `149..418`):
  - `6th BMDATA[8]`   <- `5th[179]` (1P Normal chart,   4,452B,   3s)
  - `6th BMDATA[6]`   <- `5th[178]` (1P Hard chart,     4,520B,   3s)
  - `6th BMDATA[605]` <- `5th[180]` (1P Another chart,  4,644B,   3s)
  - `6th BMDATA[9]`   <- `5th[182]` (2P Normal chart,   5,172B,   3s)
  - `6th BMDATA[7]`   <- `5th[181]` (2P Hard/Another,   5,264B,   3s)
  - `6th BMDATA[10]`  <- `5th[184]` (Keysound Header,   3,604B,   2s, volume normalized 0x48 -> 0x80)
  - `6th BMDATA[11]`  <- `5th[185]` (Keysound Body,   252,608B, 124s, SPU ADPCM VAG bank)
  - `6th BMDATA[12]`  <- `5th[176]` (BGA0 TIM bundle, 171,271B,  84s)
  - `6th BMDATA[13]`  <- `5th[183]` (BGA1 frame table,  7,412B,   4s)
  - `6th BMDATA[606]` <- `5th[177]` (BGA2 anim/CLUT,   49,780B,  25s)
- Multi-Channel XA Audio Stream:
  - `5th MCHDATA` stream `23` (`ch=3, start_q=8270, len_q=1650`) ->
    `6th MCHDATA` stream `0` (`ch=0, start_q=0, len_q=1650`), updating XA subheader
    channel bytes while preserving target MSF addresses.
- Boot Executable (`SLPM_870.12`):
  - Updates true 136-byte Song Master Struct `a0 = 4` at `0x068704` (`0x0684E4 + 4*136`):
    - `+0x00..+0x0B`: `bga0=12, bga1=13, bga2=606`
    - `+0x14, +0x18, +0x1C`: Genre sprite IDs & `"TRANCE"` string pointer (copied from Song 23 `PINK DREAM`)
    - `+0x1E`: `BPM = 145`
    - `+0x22..+0x24`: Difficulty stars `Normal=5, Hard=6, Another=7`
    - `+0x32..+0x85`: All 6 chart slots (1P N/H/A, 2P N/H/A)
  - Updates `MCH_TABLE[0]` (`0x06ACAC`) with `(ch=0, start=0, length=1650, fnum=1, flag=35)`.

Outputs:
  `work/poc_port/02_MEGAMIX_PORT_POC.cue`
  `work/poc_port/02_MEGAMIX_PORT_POC_disc.bin`
"""

from __future__ import annotations

import argparse
import shutil
import struct
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bga_converter import translate_mid_late_bga1
from psx_iso import (
    FORM1_DATA_SIZE,
    RAW_SECTOR_SIZE,
    SUBMODE_EOF,
    SUBMODE_EOR,
    PsxBinImage,
)
from psx_edc_ecc import build_form1_sector
from source_discs import SOURCE_DIR  # noqa: E402

DEFAULT_SOURCE_DIR = SOURCE_DIR
DEFAULT_OUT_DIR = Path(__file__).resolve().parent.parent / "work" / "poc_port"
CUE_NAME = "02_MEGAMIX_PORT_POC.cue"
BIN_NAME = "02_MEGAMIX_PORT_POC_disc.bin"

# True base of 136-byte Song Master Table in SLPM_870.12 (RAM 0x80077CE4 -> file 0x0684E4)
# a0 = 0..3 are system/practice entries; playable songs are a0 = 4..65 (a0 = 4 at 0x068704 is BATTERY BOOM)
SONG_MASTER_BASE_OFF = 0x0684E4
SONG_ENTRY_SIZE = 136
MCH_TABLE_OFF = 0x06ACAC


def read_bm_entry(img: PsxBinImage, bm_lba: int, toc_sec: int, idx: int) -> bytes:
    """Read an entry's exact byte payload from BMDATA.PAK."""
    toc = b"".join(img.read_form1_sector(bm_lba + toc_sec + k) for k in range(3))
    so, sz = struct.unpack_from("<2I", toc, (idx + 1) * 8)
    n_sec = (sz + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
    raw = b"".join(
        img.read_form1_sector(bm_lba + toc_sec + so + k) for k in range(n_sec)
    )
    return raw[:sz]


def write_form1_sectors_in_place(
    fp, start_lba: int, payload: bytes, set_eor: bool = False
) -> int:
    """
    Write `payload` padded to 2048-byte Form 1 sectors starting at `start_lba`
    in open binary file `fp`, regenerating Mode 2 Form 1 EDC/ECC for each sector.
    Set `set_eor=True` only for standalone files (like `SLPM_870.12`), keeping
    `set_eor=False` for internal `BMDATA.PAK` entries and its TOC so every
    internal sector retains vanilla `00 00 08 00`.
    Returns the number of sectors written.
    """
    n_sec = (len(payload) + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
    padded = payload + b"\x00" * (n_sec * FORM1_DATA_SIZE - len(payload))
    for k in range(n_sec):
        lba = start_lba + k
        fp.seek(lba * RAW_SECTOR_SIZE)
        orig_raw = bytearray(fp.read(RAW_SECTOR_SIZE))
        subheader = bytearray(orig_raw[16:20])
        if set_eor and k == n_sec - 1:
            subheader[2] |= SUBMODE_EOR
        else:
            subheader[2] &= ~(SUBMODE_EOR | SUBMODE_EOF)
        sec_data = padded[k * FORM1_DATA_SIZE : (k + 1) * FORM1_DATA_SIZE]
        rebuilt = build_form1_sector(lba, bytes(subheader), sec_data)
        fp.seek(lba * RAW_SECTOR_SIZE)
        fp.write(rebuilt)
    return n_sec


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--keep-6th-bga",
        action="store_true",
        help="Keep 6thMIX BATTERY BOOM's original BGA0/BGA1 (bga2=-1) to isolate chart/keysound vs BGA issues.",
    )
    args = parser.parse_args(argv)

    src_6th = DEFAULT_SOURCE_DIR / "6thMIX&CORE.bin"
    src_5th = DEFAULT_SOURCE_DIR / "5thMIX.bin"
    out_dir = DEFAULT_OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    out_bin = out_dir / BIN_NAME
    out_cue = out_dir / CUE_NAME

    print(f"[1/5] Extracting 'CRYMSON' (5thMIX BMDATA[176..185]) assets from {src_5th.name}...")
    with PsxBinImage(str(src_5th)) as img5:
        files5 = {e.name: e for e in img5.list_files()}
        bm5 = files5["BMDATA.PAK"]
        mch5 = files5["MCHDATA.PAK"]

        bga0_bytes = read_bm_entry(img5, bm5.lba, 10000, 176)  # 171,271B (84s)
        bga2_bytes = read_bm_entry(img5, bm5.lba, 10000, 177)  #  49,780B (25s)
        ch_1p_n = read_bm_entry(img5, bm5.lba, 10000, 179)     #   4,452B ( 3s)
        ch_1p_h = read_bm_entry(img5, bm5.lba, 10000, 178)     #   4,520B ( 3s)
        ch_1p_a = read_bm_entry(img5, bm5.lba, 10000, 180)     #   4,644B ( 3s)
        ch_2p_n = read_bm_entry(img5, bm5.lba, 10000, 182)     #   5,172B ( 3s)
        ch_2p_h = read_bm_entry(img5, bm5.lba, 10000, 181)     #   5,264B ( 3s)
        bga1_bytes, n_bga1_ops = translate_mid_late_bga1(
            read_bm_entry(img5, bm5.lba, 10000, 183)
        )  # 7,412B (4s)
        ks_hdr_raw = bytearray(read_bm_entry(img5, bm5.lba, 10000, 184))  # 3,604B (2s)
        ks_body_bytes = read_bm_entry(img5, bm5.lba, 10000, 185)          # 252,608B (124s)

        # Normalize 5thMIX ks_hdr master volume table (+0x00..+0x7F: 0x48 -> 0x80) to match 6thMIX
        ks_hdr_raw[0:0x80] = b"\x80" * 0x80
        ks_hdr_bytes = bytes(ks_hdr_raw)

        # Extract 1650 Form 2 XA Audio sectors for MCH stream 23 (ch=3, start_q=8270, len_q=1650)
        src_mch_ch = 3
        src_mch_start_q = 8270
        src_mch_len_q = 1650
        xa_sectors: list[bytes] = []
        for q in range(src_mch_len_q):
            lba = mch5.lba + (src_mch_start_q + q) * 4 + src_mch_ch
            xa_sectors.append(img5.read_raw_sector(lba))

    print(
        f"  Extracted 10 BMDATA assets ({len(ks_body_bytes):,}B ks_body, {len(bga0_bytes):,}B bga0, "
        f"translated {n_bga1_ops} bga1 VM opcodes) and {len(xa_sectors)} XA Audio sectors."
    )

    print(f"[2/5] Copying base image {src_6th.name} -> {out_bin.name}...")
    shutil.copy2(src_6th, out_bin)

    with PsxBinImage(str(out_bin)) as img6:
        files6 = {e.name: e for e in img6.list_files()}
        bm6 = files6["BMDATA.PAK"]
        mch6 = files6["MCHDATA.PAK"]
        exe6 = files6["SLPM_870.12"]
        toc6_bytes = bytearray(
            b"".join(img6.read_form1_sector(bm6.lba + k) for k in range(3))
        )
        exe6_bytes = bytearray(img6.read_file_form1(exe6))
        if args.keep_6th_bga:
            bga0_bytes = read_bm_entry(img6, bm6.lba, 0, 12)
            bga1_bytes = read_bm_entry(img6, bm6.lba, 0, 13)
            print(
                f"  [--keep-6th-bga] Preserving vanilla 6thMIX BGA0 ({len(bga0_bytes):,}B) "
                f"and BGA1 ({len(bga1_bytes):,}B), bga2=-1."
            )

    print("[3/5] Injecting BMDATA.PAK assets into BATTERY BOOM's contiguous 270-sector block (so=149..418)...")
    # Fit contiguously inside so = 149..418 using BATTERY BOOM's entry indices 6..13 plus 605 (and 606 unless --keep-6th-bga).
    injection_plan = [
        (6, ch_1p_h, "1P_H chart"),
        (7, ch_2p_h, "2P_H chart"),
        (8, ch_1p_n, "1P_N chart"),
        (9, ch_2p_n, "2P_N chart"),
        (605, ch_1p_a, "1P_A chart"),
        (10, ks_hdr_bytes, "ks_hdr"),
        (11, ks_body_bytes, "ks_body"),
        (12, bga0_bytes, "6th bga0" if args.keep_6th_bga else "bga0"),
        (13, bga1_bytes, "6th bga1" if args.keep_6th_bga else "bga1"),
    ]
    if not args.keep_6th_bga:
        injection_plan.append((606, bga2_bytes, "bga2"))

    with open(out_bin, "r+b") as fp:
        cur_so = 149
        for entry_idx, data, desc in injection_plan:
            n_s = write_form1_sectors_in_place(fp, bm6.lba + cur_so, data)
            struct.pack_into("<2I", toc6_bytes, (entry_idx + 1) * 8, cur_so, len(data))
            print(
                f"  BMDATA[{entry_idx:3d}] ({desc:10s}): so={cur_so:4d}..{cur_so+n_s-1:4d} ({n_s:3d}s, {len(data):7,d}B)"
            )
            cur_so += n_s
        if cur_so > 419:
            raise RuntimeError(f"Contiguous block overflow: {cur_so} > 419")

        # Update TOC header entry count from 605 to 606 (--keep-6th-bga) or 607
        toc_count = 606 if args.keep_6th_bga else 607
        struct.pack_into("<2I", toc6_bytes, 0, 3, toc_count)
        write_form1_sectors_in_place(fp, bm6.lba, bytes(toc6_bytes))

        print("[4/5] Injecting 1,650 XA Audio sectors into MCHDATA.PAK stream 0 (ch=0)...")
        dst_mch_ch = 0
        dst_mch_start_q = 0
        for q, src_raw in enumerate(xa_sectors):
            dst_lba = mch6.lba + (dst_mch_start_q + q) * 4 + dst_mch_ch
            fp.seek(dst_lba * RAW_SECTOR_SIZE)
            dst_orig = fp.read(RAW_SECTOR_SIZE)
            new_sec = bytearray(2352)
            new_sec[0:16] = dst_orig[0:16]
            new_sec[16:24] = src_raw[16:24]
            new_sec[17] = dst_mch_ch
            new_sec[18] &= ~(SUBMODE_EOR | SUBMODE_EOF)
            new_sec[21] = dst_mch_ch
            new_sec[22] &= ~(SUBMODE_EOR | SUBMODE_EOF)
            new_sec[24:2352] = src_raw[24:2352]
            fp.seek(dst_lba * RAW_SECTOR_SIZE)
            fp.write(new_sec)

        print(
            "[5/5] Patching SLPM_870.12 Song Master Struct a0=4 (0x068704) & MCH_TABLE[0] (0x06ACAC)..."
        )
        # 1. Update MCH_TABLE[0] at 0x06ACAC: (ch=0, start=0, length=1650, fnum=1, flag=35)
        struct.pack_into(
            "<5I", exe6_bytes, MCH_TABLE_OFF, dst_mch_ch, dst_mch_start_q, src_mch_len_q, 1, 35
        )

        # 2. Copy "TRANCE" genre sprite IDs (+0x14, +0x1C) and genre_ptr (+0x18) from Song 23 (PINK DREAM, a0 = 4 + 23 = 27)
        pink_dream_off = SONG_MASTER_BASE_OFF + (4 + 23) * SONG_ENTRY_SIZE
        trance_u04 = struct.unpack_from("<H", exe6_bytes, pink_dream_off + 0x14)[0]
        trance_gptr = struct.unpack_from("<I", exe6_bytes, pink_dream_off + 0x18)[0]
        trance_u0c = struct.unpack_from("<H", exe6_bytes, pink_dream_off + 0x1C)[0]

        # 3. Patch Playable Song [00] (a0 = 4, file offset 0x068704, 136 bytes)
        target_off = SONG_MASTER_BASE_OFF + 4 * SONG_ENTRY_SIZE  # 0x068704
        rec = bytearray(exe6_bytes[target_off : target_off + SONG_ENTRY_SIZE])

        # +0x00..+0x0B: bga0=12, bga1=13, bga2=606 (or -1 when --keep-6th-bga)
        struct.pack_into("<3i", rec, 0x00, 12, 13, -1 if args.keep_6th_bga else 606)
        # +0x14, +0x18, +0x1C: TRANCE genre sprite IDs & ASCII string pointer
        struct.pack_into("<H", rec, 0x14, trance_u04)
        struct.pack_into("<I", rec, 0x18, trance_gptr)
        struct.pack_into("<H", rec, 0x1C, trance_u0c)
        # +0x1E: BPM = 145
        struct.pack_into("<H", rec, 0x1E, 145)
        # +0x22..+0x24: Difficulty stars (Normal=5, Hard=6, Another=7)
        rec[0x22] = 5
        rec[0x23] = 6
        rec[0x24] = 7

        # +0x32..+0x85: 6 Chart Slots (14B each): (mch_id, ks_hdr, ks_body, unk1, unk2, unk3, chart_idx)
        chart_slots = [
            (0, 10, 11, 10000, 17000, 800, 8),    # 1P Normal
            (0, 10, 11, 10000, 17000, 800, 6),    # 1P Hard
            (0, 10, 11, 10000, 17000, 800, 605),  # 1P Another
            (0, 10, 11, 10000, 17000, 800, 9),    # 2P Normal
            (0, 10, 11, 10000, 17000, 800, 7),    # 2P Hard
            (0, 10, 11, 10000, 17000, 800, 7),    # 2P Another
        ]
        for s_idx, c_tuple in enumerate(chart_slots):
            struct.pack_into("<7H", rec, 0x32 + s_idx * 14, *c_tuple)

        exe6_bytes[target_off : target_off + SONG_ENTRY_SIZE] = rec
        write_form1_sectors_in_place(fp, exe6.lba, bytes(exe6_bytes), set_eor=True)

    cue_content = f'FILE "{BIN_NAME}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n'
    out_cue.write_text(cue_content, encoding="utf-8")
    print("\n[DONE] Generated playable Phase 2 Cross-Gen Port PoC image:")
    print(f"  CUE: {out_cue}")
    print(f"  BIN: {out_bin} ({out_bin.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
