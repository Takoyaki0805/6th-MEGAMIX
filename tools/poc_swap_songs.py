"""Phase 1 PoC: swap two song entries in 6thMIX + CORE REMIX (SLPM_870.12) and patch BIN."""

from __future__ import annotations

import argparse
import os
import shutil
import struct
from pathlib import Path

from psx_edc_ecc import build_form1_sector
from psx_iso import DATA_OFFSET, FORM1_DATA_SIZE, RAW_SECTOR_SIZE, PsxBinImage
from source_discs import SOURCE_DIR  # noqa: E402

DEFAULT_SRC_BIN = str(SOURCE_DIR / "6thMIX&CORE.bin")
DEFAULT_OUT_DIR = str(Path(__file__).resolve().parent.parent / "work" / "poc_swap")

SONG_TABLE_FILE_OFFSET = 0x068714
SONG_ENTRY_SIZE = 136
SONG_COUNT = 62  # Indices 0..61 (index 62 at 0x06A804 is RANDOM)

MARK_SRC = b"BATTERY BOOM\x00"
MARK_DST = b"POC SWAP OK!\x00"


def read_cstr(blob: bytes, offset: int) -> str:
    end = blob.find(b"\x00", offset)
    if end == -1:
        end = len(blob)
    return blob[offset:end].decode("ascii", errors="replace")


def decode_song_summary(exe_bytes: bytes, t_addr: int, index: int) -> dict:
    off = SONG_TABLE_FILE_OFFSET + index * SONG_ENTRY_SIZE
    rec = exe_bytes[off : off + SONG_ENTRY_SIZE]
    title_ptr, _, genre_ptr = struct.unpack_from("<III", rec, 0)
    song_id = struct.unpack_from("<H", rec, 0x10)[0]
    title_off = 0x800 + (title_ptr - t_addr)
    genre_off = 0x800 + (genre_ptr - t_addr)
    return {
        "index": index,
        "file_off": off,
        "ram_addr": t_addr + (off - 0x800),
        "song_id": song_id,
        "title": read_cstr(exe_bytes, title_off),
        "genre": read_cstr(exe_bytes, genre_off),
        "raw": rec,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Swap two songs in 6thMIX + CORE REMIX BIN.")
    parser.add_argument("--src", default=DEFAULT_SRC_BIN, help="Source 6thMIX&CORE.bin path")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR, help="Output directory under work/")
    parser.add_argument("--song-a", type=int, default=0, help="First song table index (0..61)")
    parser.add_argument("--song-b", type=int, default=1, help="Second song table index (0..61)")
    parser.add_argument(
        "--keep-id",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Keep +0x10 song_id pinned per table slot so sort tables reflect the swap",
    )
    parser.add_argument(
        "--mark-title",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Rename 'BATTERY BOOM' to 'POC SWAP OK!' for instant on-screen verification",
    )
    args = parser.parse_args()

    if not (0 <= args.song_a < SONG_COUNT and 0 <= args.song_b < SONG_COUNT):
        raise ValueError(f"Song indices must be in [0, {SONG_COUNT - 1}]")
    if args.song_a == args.song_b:
        raise ValueError("song-a and song-b must be distinct")

    os.makedirs(args.out_dir, exist_ok=True)
    bin_name = "01_MEGAMIX_POC_disc.bin"
    cue_name = "01_MEGAMIX_POC.cue"
    out_bin = os.path.join(args.out_dir, bin_name)
    out_cue = os.path.join(args.out_dir, cue_name)

    with PsxBinImage(args.src) as img:
        files = {f.name.upper(): f for f in img.list_files()}
        exe_entry = files["SLPM_870.12"]
        exe_bytes = bytearray(img.read_file_form1(exe_entry))
        orig_size = img.file_size
        orig_sector_count = exe_entry.sector_count
        exe_lba = exe_entry.lba

        t_addr = struct.unpack_from("<I", exe_bytes, 0x18)[0]
        if t_addr != 0x80010000:
            raise ValueError(f"Unexpected SLPM_870.12 t_addr: 0x{t_addr:08X}")

        info_a = decode_song_summary(bytes(exe_bytes), t_addr, args.song_a)
        info_b = decode_song_summary(bytes(exe_bytes), t_addr, args.song_b)

        orig_subheaders = [
            img.read_raw_sector(exe_lba + s)[16:20] for s in range(orig_sector_count)
        ]

    # Swap the two 136-byte entries
    off_a = info_a["file_off"]
    off_b = info_b["file_off"]
    rec_a = bytearray(exe_bytes[off_a : off_a + SONG_ENTRY_SIZE])
    rec_b = bytearray(exe_bytes[off_b : off_b + SONG_ENTRY_SIZE])

    if args.keep_id:
        id_a = bytes(rec_a[0x10:0x12])
        id_b = bytes(rec_b[0x10:0x12])
        rec_a[0x10:0x12] = id_b
        rec_b[0x10:0x12] = id_a

    exe_bytes[off_a : off_a + SONG_ENTRY_SIZE] = rec_b
    exe_bytes[off_b : off_b + SONG_ENTRY_SIZE] = rec_a

    touched_ranges = [(off_a, off_a + SONG_ENTRY_SIZE), (off_b, off_b + SONG_ENTRY_SIZE)]

    title_patch_off = None
    if args.mark_title:
        assert len(MARK_SRC) == len(MARK_DST)
        first_hit = exe_bytes.find(MARK_SRC)
        if first_hit == -1:
            raise RuntimeError("Could not find 'BATTERY BOOM\\x00' in SLPM_870.12")
        second_hit = exe_bytes.find(MARK_SRC, first_hit + 1)
        if second_hit != -1:
            raise RuntimeError(
                f"Expected unique 'BATTERY BOOM\\x00' in SLPM_870.12, found at 0x{first_hit:X} and 0x{second_hit:X}"
            )
        exe_bytes[first_hit : first_hit + len(MARK_DST)] = MARK_DST
        title_patch_off = first_hit
        touched_ranges.append((first_hit, first_hit + len(MARK_DST)))

    modified_rel_sectors = sorted(
        {
            sec
            for start, end in touched_ranges
            for sec in range(start // FORM1_DATA_SIZE, (end - 1) // FORM1_DATA_SIZE + 1)
        }
    )

    print(f"Copying {args.src} -> {out_bin} ...")
    shutil.copyfile(args.src, out_bin)

    padded_len = orig_sector_count * FORM1_DATA_SIZE
    if len(exe_bytes) < padded_len:
        exe_bytes.extend(b"\x00" * (padded_len - len(exe_bytes)))

    with open(out_bin, "r+b") as fp:
        for rel_sec in modified_rel_sectors:
            lba = exe_lba + rel_sec
            user_data = bytes(
                exe_bytes[rel_sec * FORM1_DATA_SIZE : (rel_sec + 1) * FORM1_DATA_SIZE]
            )
            rebuilt_sector = build_form1_sector(lba, orig_subheaders[rel_sec], user_data)
            fp.seek(lba * RAW_SECTOR_SIZE)
            fp.write(rebuilt_sector)

    cue_text = (
        f'FILE "{bin_name}" BINARY\n'
        "  TRACK 01 MODE2/2352\n"
        "    INDEX 01 00:00:00\n"
    )
    with open(out_cue, "w", encoding="ascii", newline="\n") as f:
        f.write(cue_text)

    # Verify output image
    out_size = os.path.getsize(out_bin)
    if out_size != orig_size:
        raise RuntimeError(f"Size mismatch: expected {orig_size}, got {out_size}")

    with PsxBinImage(out_bin) as out_img:
        out_files = {f.name.upper(): f for f in out_img.list_files()}
        out_exe = out_img.read_file_form1(out_files["SLPM_870.12"])
        new_a = decode_song_summary(out_exe, t_addr, args.song_a)
        new_b = decode_song_summary(out_exe, t_addr, args.song_b)

        for rel_sec in modified_rel_sectors:
            lba = exe_lba + rel_sec
            raw = out_img.read_raw_sector(lba)
            rebuilt = build_form1_sector(
                lba, raw[16:20], raw[DATA_OFFSET : DATA_OFFSET + FORM1_DATA_SIZE]
            )
            if raw != rebuilt:
                raise RuntimeError(f"Patched sector LBA {lba} failed EDC/ECC round-trip!")

    print("\n=== Swap PoC Diff Summary ===")
    print(
        f"Slot [{args.song_a:02d}] (file 0x{off_a:06X} / RAM 0x{info_a['ram_addr']:08X}): "
        f"'{info_a['title']}' ({info_a['genre']}, id={info_a['song_id']}) "
        f"-> '{new_a['title']}' ({new_a['genre']}, id={new_a['song_id']})"
    )
    print(
        f"Slot [{args.song_b:02d}] (file 0x{off_b:06X} / RAM 0x{info_b['ram_addr']:08X}): "
        f"'{info_b['title']}' ({info_b['genre']}, id={info_b['song_id']}) "
        f"-> '{new_b['title']}' ({new_b['genre']}, id={new_b['song_id']})"
    )
    if title_patch_off is not None:
        print(
            f"Title patch: 'BATTERY BOOM' -> 'POC SWAP OK!' at SLPM_870.12+0x{title_patch_off:06X} "
            f"(RAM 0x{t_addr + title_patch_off - 0x800:08X})"
        )
    print(f"Patched LBAs in SLPM_870.12: {[exe_lba + s for s in modified_rel_sectors]}")
    print(f"Output size verified: {out_size:,} bytes (exact match)")
    print(f"CUE (open this in DuckStation): {out_cue}")
    print(f"BIN (backing image):           {out_bin}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
