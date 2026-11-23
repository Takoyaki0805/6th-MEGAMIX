#!/usr/bin/env python3
"""
Phase 2 Early-Gen PoC: 1998 `beatmania` (2ndMIX / Rev A) -> `beatmania 6thMIX + CORE REMIX`.

Ports a 1998 Early-Gen (`beatmania.bin`, `SLPM-86126`) song (default: `pid=21` "Acid Bomb",
HARD TEKNO / DJ FX, BPM 140, full 3-layer BGA + 28 relocated `opA 0x15` VM ops) into
Song Entry `a0 = 4` (Playable Song [00], `0x068704`, replacing "BATTERY BOOM") of
`beatmania 6thMIX + CORE REMIX` (`SLPM-87012`):

- BGA1: `translate_reva_bga1()` expands `opA 0x15` (`12B -> 16B`), maps `opA 0x3C` -> `op6 0x01`,
  shifts opcodes, relocates all `s1/s2/s3` roots & VM code/data offsets, and passes
  `validate_6th_bga1()`.
- Keysounds: Prepends 256-byte `6thMIX` volume/pan table (`0x80*128 + 0x00*128`) onto
  Early-Gen `ks_hdr`; patches `ks_body[:4]` from `00 00 08 00` to `00 00 08 30` because
  `SLPM_870.12` (`0x8001490C..0x80014974`) copies the first chunk to
  `sound_driver_ram_base + dst_off` and `+0x0800..+0x082F` holds live driver state in `6thMIX`.
- BGA0 Heap: Expands `bga0_buf` in `SLPM_870.12` (`0x800545B8`/`0x80054610`) from `0x82000`
  (`520 KB`) to `0x9A000` (`616 KB`), preventing top-down heap overflow into PS1 RAM mirror
  `0x80200000` when Early/Mid-Gen `bga0` payloads decompress up to `594 KB` (`Acid Bomb` = `564 KB`).
- Difficulty: Configures `NORMAL` + `HARD` only (`MANIAC` disabled, `stars_a=0`, `1P_A/2P_A=0xFFFF`)
  matching `6thMIX` native 2-chart songs.
- BGA2 EPD: `convert_bga2_epd_to_6th()` upgrades Early-Gen `u16` sprite/anim offset tables
  to `6thMIX` `u32` (with odd-count 4B alignment padding) and validates via `validate_6th_bga2()`.
- Charts & BGA0: Direct transfer into `BATTERY BOOM`'s contiguous `BMDATA.PAK`
  270-sector block (`so = 149..418`).
- XA Audio: Rewrites `MCHDATA` channel bytes to `ch=0`, injects at `start_q=0`, and
  updates `MCH_TABLE[0]` at `0x06ACAC`.

Outputs:
  `work/poc_port/03_MEGAMIX_2ND_POC.cue`
  `work/poc_port/03_MEGAMIX_2ND_POC_disc.bin`
"""

from __future__ import annotations

import argparse
import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bga_converter import (
    convert_bga2_epd_to_6th,
    translate_reva_bga1,
    validate_6th_bga1,
    validate_6th_bga2,
)
from poc_port_song import (
    MCH_TABLE_OFF,
    SONG_ENTRY_SIZE,
    SONG_MASTER_BASE_OFF,
    read_bm_entry,
    write_form1_sectors_in_place,
)
from psx_iso import (
    FORM1_DATA_SIZE,
    RAW_SECTOR_SIZE,
    SUBMODE_EOF,
    SUBMODE_EOR,
    PsxBinImage,
)
from source_discs import SOURCE_DIR  # noqa: E402

DEFAULT_SOURCE_DIR = SOURCE_DIR
DEFAULT_OUT_DIR = Path(__file__).resolve().parent.parent / "work" / "poc_port"
DEFAULT_PREFIX = "03_MEGAMIX_2ND_POC"
CUE_NAME = "03_MEGAMIX_2ND_POC.cue"
BIN_NAME = "03_MEGAMIX_2ND_POC_disc.bin"
SLOT4_MAX_BMDATA_SO_END = 419  # BATTERY BOOM owns so = 149..418 (270 sectors)
SLOT4_MAX_MCH_LEN_Q = 1678     # BATTERY BOOM owns ch=0, start_q=0..1677 (Catch it! starts at 1679)


def _patch_bga0_heap_size(exe6_bytes: bytearray) -> None:
    """
    Expand `SLPM_870.12`'s `bga0` decompression buffer allocation & memset
    (`0x800545B8` / `0x80054610`) from `0x82000` (520 KB) to `0x9A000` (616 KB).
    """
    patches = [
        (0x044DB8, 0x3C040008, 0x3C040009),  # lui a0, 0x0008 -> 0x0009
        (0x044DBC, 0x34842000, 0x3484A000),  # ori a0, a0, 0x2000 -> 0xA000
        (0x044E10, 0x3C050008, 0x3C050009),  # lui a1, 0x0008 -> 0x0009
        (0x044E14, 0x34A52000, 0x34A5A000),  # ori a1, a1, 0x2000 -> 0xA000
    ]
    for off, expected, patched in patches:
        actual = struct.unpack_from("<I", exe6_bytes, off)[0]
        if actual != expected:
            raise RuntimeError(
                f"Unexpected SLPM_870.12 insn at 0x{off:06X}: got 0x{actual:08X}, expected 0x{expected:08X}"
            )
        struct.pack_into("<I", exe6_bytes, off, patched)


def _extract_chart_bpm(chart_bytes: bytes) -> int:
    """Read initial BPM (event 0x02 at timestamp 0) from a PS1 beatmania chart."""
    for pos in range(0, min(len(chart_bytes) - 4, 64), 4):
        b0, b1, ev, val = chart_bytes[pos : pos + 4]
        if b0 == 0 and b1 == 0 and ev == 0x02 and 40 <= val <= 255:
            return val
    return 120


def _read_2ndmix_song_bundle(src_2nd: Path, pid: int) -> dict:
    """Extract all assets and metadata for pair `pid` from `beatmania.bin`."""
    with PsxBinImage(str(src_2nd)) as img2:
        files2 = {e.name: e for e in img2.list_files()}
        bm2 = files2["BMDATA.PAK"]
        mch2 = files2["MCHDATA.PAK"]
        sysf2 = files2["SYSDATA.PAK"]

        toc_sys = img2.read_form1_sector(sysf2.lba)
        sys_so, sys_sz = struct.unpack_from("<2I", toc_sys, 8)
        n_sys_sec = (sys_sz + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
        sys0 = b"".join(
            img2.read_form1_sector(sysf2.lba + sys_so + k) for k in range(n_sys_sec)
        )[:sys_sz]

        ui_title = f"PID_{pid}"
        ui_cnt = struct.unpack_from("<H", sys0, 0x1368)[0]
        for i in range(ui_cnt):
            u = sys0[0x136A + i * 138 : 0x136A + (i + 1) * 138]
            if struct.unpack_from("<H", u, 0)[0] == pid:
                ui_title = (
                    u[2:136]
                    .split(b"\x00")[0]
                    .decode("ascii", errors="replace")
                    .replace("\n", " / ")
                )
                break

        c1_1p = sys0[0x0168 + (pid * 2) * 48 : 0x0168 + (pid * 2 + 1) * 48]
        c2_1p = sys0[0x0A68 + (pid * 2) * 28 : 0x0A68 + (pid * 2 + 1) * 28]
        c1_2p = sys0[0x0168 + (pid * 2 + 1) * 48 : 0x0168 + (pid * 2 + 2) * 48]
        c2_2p = sys0[0x0A68 + (pid * 2 + 1) * 28 : 0x0A68 + (pid * 2 + 2) * 28]

        stars = c1_1p[8] & 0x0F
        unk1_1p, unk2_1p = struct.unpack_from("<2H", c1_1p, 42)
        unk1_2p, unk2_2p = struct.unpack_from("<2H", c1_2p, 42)
        b0, b1, b2, ch1_idx, kh_idx, kb_idx, mch_id = struct.unpack_from(
            "<6iB", c2_1p[:25]
        )
        _, _, _, ch2_idx, _, _, _ = struct.unpack_from("<6iB", c2_2p[:25])

        mch_ch, mch_start_q, mch_len_q, _fnum, _flag = struct.unpack_from(
            "<5I", sys0, 0x0FA8 + mch_id * 20
        )

        bga0_bytes = read_bm_entry(img2, bm2.lba, 0, b0)
        bga1_raw = read_bm_entry(img2, bm2.lba, 0, b1)
        bga2_raw = read_bm_entry(img2, bm2.lba, 0, b2) if b2 >= 0 else b""
        ch_1p_bytes = read_bm_entry(img2, bm2.lba, 0, ch1_idx)
        ch_2p_bytes = read_bm_entry(img2, bm2.lba, 0, ch2_idx)
        ks_hdr_raw = read_bm_entry(img2, bm2.lba, 0, kh_idx)
        ks_body_bytes = read_bm_entry(img2, bm2.lba, 0, kb_idx)

        xa_sectors = [
            img2.read_raw_sector(mch2.lba + (mch_start_q + q) * 4 + mch_ch)
            for q in range(mch_len_q)
        ]

    bga1_bytes, n_bga1_ops, n_op15 = translate_reva_bga1(bga1_raw)
    n_6th_insns = validate_6th_bga1(bga1_bytes)
    bga2_upgraded = False
    bga2_counts = (0, 0)
    if bga2_raw:
        bga2_bytes, bga2_upgraded = convert_bga2_epd_to_6th(bga2_raw)
        bga2_counts = validate_6th_bga2(bga2_bytes)
    else:
        bga2_bytes = b""
    ks_hdr_bytes = (b"\x80" * 128) + (b"\x00" * 128) + ks_hdr_raw
    if ks_body_bytes[:4] == b"\x00\x00\x08\x00":
        ks_body_bytes = b"\x00\x00\x08\x30" + ks_body_bytes[4:]
    bpm = _extract_chart_bpm(ch_1p_bytes)

    return {
        "title": ui_title,
        "bpm": bpm,
        "stars": stars,
        "unk1_1p": unk1_1p or 10000,
        "unk2_1p": unk2_1p or 17000,
        "unk1_2p": unk1_2p or 10000,
        "unk2_2p": unk2_2p or 17000,
        "bga0": bga0_bytes,
        "bga1": bga1_bytes,
        "bga2": bga2_bytes,
        "bga1_raw_len": len(bga1_raw),
        "bga2_raw_len": len(bga2_raw),
        "bga2_upgraded": bga2_upgraded,
        "bga2_counts": bga2_counts,
        "n_bga1_ops": n_bga1_ops,
        "n_op15": n_op15,
        "n_6th_insns": n_6th_insns,
        "ch_1p": ch_1p_bytes,
        "ch_2p": ch_2p_bytes,
        "ks_hdr": ks_hdr_bytes,
        "ks_body": ks_body_bytes,
        "xa_sectors": xa_sectors,
        "mch_src": (mch_ch, mch_start_q, mch_len_q),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pid",
        type=int,
        default=21,
        help="2ndMIX SYSDATA pair_id to port (default: 21 = Acid Bomb).",
    )
    parser.add_argument(
        "--keep-6th-bga",
        action="store_true",
        help="Keep 6thMIX BATTERY BOOM vanilla BGA0/BGA1 (bga2=-1) for A/B isolation.",
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=DEFAULT_SOURCE_DIR,
        help="Directory containing source PS1 beatmania BIN images.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for generated CUE/BIN PoC image.",
    )
    parser.add_argument(
        "--prefix",
        default=DEFAULT_PREFIX,
        help="Filename prefix for `<prefix>.cue` and `<prefix>_disc.bin` (default: 03_MEGAMIX_2ND_POC).",
    )
    args = parser.parse_args(argv)

    src_6th = args.source_dir / "6thMIX&CORE.bin"
    src_2nd = args.source_dir / "beatmania.bin"
    args.out_dir.mkdir(parents=True, exist_ok=True)
    cue_name = f"{args.prefix}.cue"
    bin_name = f"{args.prefix}_disc.bin"
    out_bin = args.out_dir / bin_name
    out_cue = args.out_dir / cue_name

    print(f"[1/5] Extracting pid={args.pid} from {src_2nd.name}...")
    song = _read_2ndmix_song_bundle(src_2nd, args.pid)
    mch_len_q = len(song["xa_sectors"])
    if mch_len_q > SLOT4_MAX_MCH_LEN_Q:
        raise RuntimeError(
            f"MCH stream length {mch_len_q} exceeds BATTERY BOOM slot limit {SLOT4_MAX_MCH_LEN_Q}"
        )

    print(
        f"  Title='{song['title']}', BPM={song['bpm']}, stars={song['stars']}, "
        f"BGA1 {song['bga1_raw_len']:,}B -> {len(song['bga1']):,}B "
        f"({song['n_bga1_ops']} ops shifted, {song['n_op15']} opA 0x15 expanded, "
        f"{song['n_6th_insns']} 6thMIX insns validated)"
    )
    if song["bga2"] and not args.keep_6th_bga:
        n_spr2, n_anim2 = song["bga2_counts"]
        tag2 = "u16->u32 upgraded" if song["bga2_upgraded"] else "u32 validated"
        print(
            f"  BGA2 {song['bga2_raw_len']:,}B -> {len(song['bga2']):,}B "
            f"({tag2}, spr={n_spr2}, anim={n_anim2})"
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
            song["bga0"] = read_bm_entry(img6, bm6.lba, 0, 12)
            song["bga1"] = read_bm_entry(img6, bm6.lba, 0, 13)
            song["bga2"] = b""
            print("  [--keep-6th-bga] Preserving vanilla 6thMIX BGA0/BGA1 (bga2=-1).")

    has_bga2 = bool(song["bga2"]) and not args.keep_6th_bga
    print("[3/5] Injecting converted 2ndMIX assets into BATTERY BOOM block (so=149..418)...")
    injection_plan: list[tuple[int, bytes, str]] = [
        (8, song["ch_1p"], "1P chart"),
        (9, song["ch_2p"], "2P chart"),
        (10, song["ks_hdr"], "ks_hdr"),
        (11, song["ks_body"], "ks_body"),
        (12, song["bga0"], "bga0"),
        (13, song["bga1"], "bga1"),
    ]
    if has_bga2:
        injection_plan.append((605, song["bga2"], "bga2"))

    with open(out_bin, "r+b") as fp:
        cur_so = 149
        for entry_idx, data, desc in injection_plan:
            n_s = write_form1_sectors_in_place(fp, bm6.lba + cur_so, data)
            struct.pack_into("<2I", toc6_bytes, (entry_idx + 1) * 8, cur_so, len(data))
            print(
                f"  BMDATA[{entry_idx:3d}] ({desc:8s}): so={cur_so:4d}..{cur_so+n_s-1:4d} ({n_s:3d}s, {len(data):7,d}B)"
            )
            cur_so += n_s
        if cur_so > SLOT4_MAX_BMDATA_SO_END:
            raise RuntimeError(
                f"Contiguous block overflow: {cur_so} > {SLOT4_MAX_BMDATA_SO_END}"
            )

        toc_count = 606 if has_bga2 else 605
        struct.pack_into("<2I", toc6_bytes, 0, 3, toc_count)
        write_form1_sectors_in_place(fp, bm6.lba, bytes(toc6_bytes))

        print(f"[4/5] Injecting {mch_len_q} XA Audio sectors into MCHDATA.PAK stream 0 (ch=0)...")
        dst_mch_ch = 0
        dst_mch_start_q = 0
        for q, src_raw in enumerate(song["xa_sectors"]):
            dst_lba = mch6.lba + (dst_mch_start_q + q) * 4 + dst_mch_ch
            fp.seek(dst_lba * RAW_SECTOR_SIZE)
            dst_orig = fp.read(RAW_SECTOR_SIZE)
            new_sec = bytearray(RAW_SECTOR_SIZE)
            new_sec[0:16] = dst_orig[0:16]
            new_sec[16:24] = src_raw[16:24]
            new_sec[17] = dst_mch_ch
            new_sec[18] &= ~(SUBMODE_EOR | SUBMODE_EOF)
            new_sec[21] = dst_mch_ch
            new_sec[22] &= ~(SUBMODE_EOR | SUBMODE_EOF)
            new_sec[24:RAW_SECTOR_SIZE] = src_raw[24:RAW_SECTOR_SIZE]
            fp.seek(dst_lba * RAW_SECTOR_SIZE)
            fp.write(new_sec)

        print(
            "[5/5] Patching SLPM_870.12 Song Master Struct a0=4 (0x068704), MCH_TABLE[0] (0x06ACAC), and bga0 heap (0x82000 -> 0x9A000)..."
        )
        _patch_bga0_heap_size(exe6_bytes)
        struct.pack_into(
            "<5I", exe6_bytes, MCH_TABLE_OFF, dst_mch_ch, dst_mch_start_q, mch_len_q, 1, 35
        )

        target_off = SONG_MASTER_BASE_OFF + 4 * SONG_ENTRY_SIZE
        rec = bytearray(exe6_bytes[target_off : target_off + SONG_ENTRY_SIZE])
        struct.pack_into("<3i", rec, 0x00, 12, 13, 605 if has_bga2 else -1)
        struct.pack_into("<H", rec, 0x1E, song["bpm"])
        st = max(1, min(8, song["stars"]))
        rec[0x22] = st
        rec[0x23] = st
        rec[0x24] = 0

        u1_1p, u2_1p = song["unk1_1p"], song["unk2_1p"]
        u1_2p, u2_2p = song["unk1_2p"], song["unk2_2p"]
        empty_slot = (0xFFFF, 0xFFFF, 0xFFFF, 0, 0, 0, 0xFFFF)
        chart_slots = [
            (0, 10, 11, u1_1p, u2_1p, 800, 8),  # 1P Normal
            (0, 10, 11, u1_1p, u2_1p, 800, 8),  # 1P Hard
            empty_slot,                         # 1P Another (disabled)
            (0, 10, 11, u1_2p, u2_2p, 800, 9),  # 2P Normal
            (0, 10, 11, u1_2p, u2_2p, 800, 9),  # 2P Hard
            empty_slot,                         # 2P Another (disabled)
        ]
        for s_idx, c_tuple in enumerate(chart_slots):
            struct.pack_into("<7H", rec, 0x32 + s_idx * 14, *c_tuple)

        exe6_bytes[target_off : target_off + SONG_ENTRY_SIZE] = rec
        write_form1_sectors_in_place(fp, exe6.lba, bytes(exe6_bytes), set_eor=True)

    cue_content = (
        f'FILE "{bin_name}" BINARY\n'
        "  TRACK 01 MODE2/2352\n"
        "    INDEX 01 00:00:00\n"
    )
    out_cue.write_text(cue_content, encoding="utf-8")
    print("\n[DONE] Generated Early-Gen (2ndMIX) Cross-Gen Port PoC image:")
    print(f"  CUE: {out_cue}")
    print(f"  BIN: {out_bin} ({out_bin.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
