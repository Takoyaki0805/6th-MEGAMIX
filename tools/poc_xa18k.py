"""Phase 3 PoC: 18.9 kHz Stereo 8-channel CD-ROM XA verification on dual songs.

Takes `work/poc_port/09_MEGAMIX_2ND_SALAMANDER_disc.bin` (read-only) and creates
`work/poc_port/10_MEGAMIX_XA18K_POC.cue` / `_disc.bin` where:
  - Slot 0 (`Saramander Beat Crush mix`, 1677 37.8kHz sectors -> 839 18.9kHz sectors)
    is placed on XA channel 5 at rel_lba = 0, 8, 16, ..., 6704 (`start_q=0, len_q=1677`)
  - Slot 1 (`Jack and Mark Get Busy!`, 1617 37.8kHz sectors -> 809 18.9kHz sectors)
    is placed on XA channel 6 at rel_lba = 4, 12, 20, ..., 6468 (`start_q=1, len_q=1617`)

Both 18.9 kHz Stereo streams fit interleaved into the SINGLE old channel-0 1-in-4 lane,
proving 2x density packing and `chan >= 4` hardware filtering in SLPM_870.12 with 0 code patches.
"""

from __future__ import annotations

import os
import shutil
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from psx_edc_ecc import build_form1_sector, build_form2_sector, compute_form2_edc
from psx_iso import DATA_OFFSET, FORM1_DATA_SIZE, RAW_SECTOR_SIZE, PsxBinImage
from xa_transcoder import transcode_xa_stream_37k_to_18k

SRC_BIN = os.path.join("work", "poc_port", "09_MEGAMIX_2ND_SALAMANDER_disc.bin")
DST_BIN = os.path.join("work", "poc_port", "10_MEGAMIX_XA18K_POC_disc.bin")
DST_CUE = os.path.join("work", "poc_port", "10_MEGAMIX_XA18K_POC.cue")

MCH_TABLE_EXE_OFF = 0x06ACAC  # (chan, start_q, len_q, file_num, leadin_flag), 20B/entry

SLOT0_ORIG_COUNT = 1677
SLOT1_ORIG_COUNT = 1617

SUBHDR_CH5_18K = bytes((0x01, 0x05, 0x64, 0x05))
SUBHDR_CH6_18K = bytes((0x01, 0x06, 0x64, 0x05))
SUBHDR_DUMMY_CH31 = bytes((0x01, 0x1F, 0x64, 0x05))
SILENT_PAYLOAD = b"\x00" * 2324


def patch_exe_in_bin(bin_fp, exe_lba: int, orig_raw_sectors: list[bytes], exe_data: bytearray) -> None:
    """Write patched SLPM_870.12 sectors back with freshly computed Mode 2 Form 1 EDC/ECC."""
    n_sectors = len(orig_raw_sectors)
    for s in range(n_sectors):
        sub4 = orig_raw_sectors[s][16:20]
        off = s * FORM1_DATA_SIZE
        chunk = bytes(exe_data[off : off + FORM1_DATA_SIZE])
        if len(chunk) < FORM1_DATA_SIZE:
            chunk = chunk.ljust(FORM1_DATA_SIZE, b"\x00")
        raw_sec = build_form1_sector(exe_lba + s, sub4, chunk)
        bin_fp.seek((exe_lba + s) * RAW_SECTOR_SIZE)
        bin_fp.write(raw_sec)


def main() -> int:
    if not os.path.isfile(SRC_BIN):
        raise FileNotFoundError(f"Missing source PoC image: {SRC_BIN}")

    t_start = time.perf_counter()
    print(f"Reading source BIN: {SRC_BIN}")
    with PsxBinImage(SRC_BIN) as img:
        files = {e.name: e for e in img.list_files()}
        mch = files["MCHDATA.PAK"]
        exe_ent = files["SLPM_870.12"]
        mch_lba = mch.lba
        exe_lba = exe_ent.lba
        exe_size = exe_ent.size

        print(f"Extracting Slot 0 (MCH[0], {SLOT0_ORIG_COUNT} sectors @ rel=0,4,8...) and Slot 1 (MCH[1], {SLOT1_ORIG_COUNT} sectors @ rel=1,5,9...)...")
        s0_src = [img.read_form2_sector(mch_lba + i * 4) for i in range(SLOT0_ORIG_COUNT)]
        s1_src = [img.read_form2_sector(mch_lba + i * 4 + 1) for i in range(SLOT1_ORIG_COUNT)]

        exe_orig_sectors = [
            img.read_raw_sector(exe_lba + s)
            for s in range((exe_size + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE)
        ]
        exe_data = bytearray(b"".join(r[DATA_OFFSET : DATA_OFFSET + FORM1_DATA_SIZE] for r in exe_orig_sectors)[:exe_size])

    print("Transcoding Slot 0 -> 18.9 kHz Stereo...")
    t0 = time.perf_counter()
    s0_18k = transcode_xa_stream_37k_to_18k(s0_src)
    print(f"  Slot 0: {len(s0_src)} -> {len(s0_18k)} sectors ({time.perf_counter() - t0:.2f}s)")

    print("Transcoding Slot 1 -> 18.9 kHz Stereo...")
    t1 = time.perf_counter()
    s1_18k = transcode_xa_stream_37k_to_18k(s1_src)
    print(f"  Slot 1: {len(s1_src)} -> {len(s1_18k)} sectors ({time.perf_counter() - t1:.2f}s)")

    # Verify original MCH_TABLE entries before patching
    m0 = struct.unpack_from("<5I", exe_data, MCH_TABLE_EXE_OFF + 0)
    m1 = struct.unpack_from("<5I", exe_data, MCH_TABLE_EXE_OFF + 20)
    print(f"Original MCH[0]: {m0}")
    print(f"Original MCH[1]: {m1}")
    assert m0 == (0, 0, SLOT0_ORIG_COUNT, 1, 35), f"Unexpected MCH[0]: {m0}"
    assert m1 == (1, 0, SLOT1_ORIG_COUNT, 1, 35), f"Unexpected MCH[1]: {m1}"

    # Patch MCH[0] -> chan=5, start_q=0, len_q=1677
    struct.pack_into("<5I", exe_data, MCH_TABLE_EXE_OFF + 0, 5, 0, SLOT0_ORIG_COUNT, 1, 35)
    # Patch MCH[1] -> chan=6, start_q=1 (starts at rel_lba=4), len_q=1617
    struct.pack_into("<5I", exe_data, MCH_TABLE_EXE_OFF + 20, 6, 1, SLOT1_ORIG_COUNT, 1, 35)

    print(f"Copying {SRC_BIN} -> {DST_BIN}...")
    os.makedirs(os.path.dirname(DST_BIN), exist_ok=True)
    shutil.copyfile(SRC_BIN, DST_BIN)

    with open(DST_BIN, "r+b") as fp:
        print("Patching MCHDATA.PAK sectors (interleaving ch5 @ rel=0,8,... and ch6 @ rel=4,12,...)...")
        for i, payload in enumerate(s0_18k):
            lba = mch_lba + i * 8
            fp.seek(lba * RAW_SECTOR_SIZE)
            fp.write(build_form2_sector(lba, SUBHDR_CH5_18K, payload, include_edc=True))

        for i, payload in enumerate(s1_18k):
            lba = mch_lba + i * 8 + 4
            fp.seek(lba * RAW_SECTOR_SIZE)
            fp.write(build_form2_sector(lba, SUBHDR_CH6_18K, payload, include_edc=True))

        # Mute old ch1 lane so Slot 1 cannot accidentally read old 37.8 kHz ch1 sectors
        for i in range(SLOT1_ORIG_COUNT):
            lba = mch_lba + i * 4 + 1
            fp.seek(lba * RAW_SECTOR_SIZE)
            fp.write(build_form2_sector(lba, SUBHDR_DUMMY_CH31, SILENT_PAYLOAD, include_edc=True))

        print("Patching SLPM_870.12 (Mode 2 Form 1 EDC/ECC rebuilt)...")
        patch_exe_in_bin(fp, exe_lba, exe_orig_sectors, exe_data)

    cue_text = (
        f'FILE "{os.path.basename(DST_BIN)}" BINARY\n'
        "  TRACK 01 MODE2/2352\n"
        "    INDEX 01 00:00:00\n"
    )
    with open(DST_CUE, "w", encoding="ascii", newline="\n") as fp:
        fp.write(cue_text)

    # Read-back verification
    with PsxBinImage(DST_BIN) as img:
        files = {e.name: e for e in img.list_files()}
        exe_chk = img.read_file_form1(files["SLPM_870.12"])
        cm0 = struct.unpack_from("<5I", exe_chk, MCH_TABLE_EXE_OFF + 0)
        cm1 = struct.unpack_from("<5I", exe_chk, MCH_TABLE_EXE_OFF + 20)
        assert cm0 == (5, 0, SLOT0_ORIG_COUNT, 1, 35)
        assert cm1 == (6, 1, SLOT1_ORIG_COUNT, 1, 35)
        for idx, rel in [(0, 0), (1, 4), (2, 8), (3, 12), (4, 6704), (5, 6468)]:
            raw = img.read_raw_sector(mch_lba + rel)
            calc_edc = compute_form2_edc(raw[16:2348])
            assert raw[2348:2352] == calc_edc, f"Form2 EDC mismatch at rel={rel}"
            print(f"  Verify rel={rel:4d}: subhdr={raw[16:20].hex(' ')} tail4={raw[2348:2352].hex(' ')} EDC=OK")
        raw_ch1 = img.read_raw_sector(mch_lba + 1)
        assert raw_ch1[16:20] == SUBHDR_DUMMY_CH31

    print(f"Read-back verified MCH[0]={cm0}, MCH[1]={cm1}")
    print(f"Built {DST_CUE} in {time.perf_counter() - t_start:.2f}s total!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
