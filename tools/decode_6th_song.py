"""Decode 6thMIX + CORE REMIX song table, BMDATA.PAK entries (charts, keysounds, BGA), and MCHDATA streams."""

from __future__ import annotations

import argparse
import os
import struct
from pathlib import Path

from psx_iso import FORM1_DATA_SIZE, PsxBinImage, SUBMODE_AUDIO, SUBMODE_DATA, SUBMODE_EOF, SUBMODE_EOR
from source_discs import SOURCE_DIR  # noqa: E402

DEFAULT_BIN_PATH = str(SOURCE_DIR / "6thMIX&CORE.bin")
DEFAULT_OUT_PATH = str(
    Path(__file__).resolve().parent.parent / "docs" / "6th_decoded_formats.md"
)

SONG_TABLE_OFF = 0x068714
SONG_ENTRY_SIZE = 136
SONG_COUNT = 62
MCH_TABLE_OFF = 0x06ACB4


def read_cstr(blob: bytes, off: int) -> str:
    if off < 0 or off >= len(blob):
        return f"<bad:0x{off:X}>"
    end = blob.find(b"\x00", off)
    if end == -1:
        end = len(blob)
    return blob[off:end].decode("ascii", errors="replace")


def parse_toc(pak_bytes: bytes) -> list[tuple[int, int]]:
    _, count = struct.unpack_from("<II", pak_bytes, 0)
    return [struct.unpack_from("<II", pak_bytes, 8 + i * 8) for i in range(count)]


def get_entry_bytes(pak_bytes: bytes, toc: list[tuple[int, int]], idx: int) -> bytes:
    sec_off, byte_sz = toc[idx]
    off = sec_off * FORM1_DATA_SIZE
    return pak_bytes[off : off + byte_sz]


def dump_hex(data: bytes, limit: int = 128, cols: int = 16) -> str:
    lines = []
    view = data[:limit]
    for i in range(0, len(view), cols):
        hx = " ".join(f"{b:02X}" for b in view[i : i + cols])
        asc = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in view[i : i + cols])
        lines.append(f"{i:04X}: {hx:<{cols*3-1}s}  {asc}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Decode 6thMIX + CORE REMIX song & asset formats.")
    parser.add_argument("--bin", default=DEFAULT_BIN_PATH)
    parser.add_argument("--out", default=DEFAULT_OUT_PATH)
    args = parser.parse_args()

    with PsxBinImage(args.bin) as img:
        files = {f.name.upper(): f for f in img.list_files()}
        exe = img.read_file_form1(files["SLPM_870.12"])
        bm = img.read_file_form1(files["BMDATA.PAK"])
        mch_entry = files["MCHDATA.PAK"]

        t_addr = struct.unpack_from("<I", exe, 0x18)[0]
        toc = parse_toc(bm)

        lines: list[str] = []
        lines.append("# `6thMIX + CORE REMIX` 楽曲テーブル・アセット詳細デコード")
        lines.append("")

        # 1. Decode all 62 song structs
        lines.append("## 1. 曲マスターテーブル 62 曲一覧 (`0x068714`, 136B/曲)")
        lines.append("")
        lines.append(
            "| Slot | `sid` | Title | Genre | BPM(+0E) | Diff(N/H/A) | Ver(+84) | `mch_ids` | `hdr` | `body` | Charts | BGA0/1/2 |"
        )
        lines.append("|---:|---:|---|---|---:|---|---:|---|---|---|---|---|")

        hdr_indices = set()
        body_indices = set()
        chart_indices = set()
        bga_indices = set()

        for i in range(SONG_COUNT):
            off = SONG_TABLE_OFF + i * SONG_ENTRY_SIZE
            rec = exe[off : off + SONG_ENTRY_SIZE]
            tptr, unk04, unk06, gptr, unk0c, bpm = struct.unpack_from("<IHH IHH", rec, 0)
            sid, d1, d2, d3, d4 = struct.unpack_from("<HBBBB", rec, 0x10)
            bga0, bga1, bga2, ver = struct.unpack_from("<IIII", rec, 0x78)

            slots = []
            for s in range(6):
                soff = 0x22 + s * 14
                vals = struct.unpack_from("<HHHHHHH", rec, soff)
                slots.append(vals)

            mch_ids = sorted({s[0] for s in slots if s[6] != 0xFFFF})
            hdrs = sorted({s[1] for s in slots if s[6] != 0xFFFF})
            bodys = sorted({s[2] for s in slots if s[6] != 0xFFFF})
            charts = [s[6] for s in slots if s[6] != 0xFFFF]

            hdr_indices.update(hdrs)
            body_indices.update(bodys)
            chart_indices.update(charts)
            for b in (bga0, bga1, bga2):
                if b != 0xFFFFFFFF:
                    bga_indices.add(b)

            title = read_cstr(exe, 0x800 + tptr - t_addr)
            genre = read_cstr(exe, 0x800 + gptr - t_addr)
            bga_str = ",".join(str(x) if x != 0xFFFFFFFF else "-" for x in (bga0, bga1, bga2))
            lines.append(
                f"| {i} | {sid} | {title} | {genre} | {bpm} | {d1}/{d2}/{d3} | {ver} | "
                f"{mch_ids} | {hdrs} | {bodys} | {charts} | {bga_str} |"
            )

        lines.append("")

        # Verify classification of BMDATA.PAK indices referenced by songs
        lines.append("## 2. `BMDATA.PAK` インデックス整合性検証")
        bad_hdr = [idx for idx in sorted(hdr_indices) if not get_entry_bytes(bm, toc, idx).startswith(b"\x80\x80\x80\x80")]
        bad_body = [idx for idx in sorted(body_indices) if not get_entry_bytes(bm, toc, idx).startswith(b"\x00\x00\x08\x30")]
        all_used = hdr_indices | body_indices | chart_indices | bga_indices
        unused = [idx for idx in range(len(toc)) if idx not in all_used]
        lines.append(f"- 参照された `hdr_indices` ({len(hdr_indices)}件): `80 80 80 80` 以外の件数 = {len(bad_hdr)} {bad_hdr[:10]}")
        lines.append(f"- 参照された `body_indices` ({len(body_indices)}件): `00 00 08 30` 以外の件数 = {len(bad_body)} {bad_body[:10]}")
        lines.append(f"- 参照された `chart_indices`: {len(chart_indices)} 件")
        lines.append(f"- 参照された `bga_indices`: {len(bga_indices)} 件")
        lines.append(f"- 曲テーブル62曲から直接参照されない `BMDATA.PAK` エントリ ({len(unused)}件): {unused[:30]}")
        lines.append("")

        # 3. Inspect chart format (entries 6, 7, 8, 9)
        lines.append("## 3. 譜面フォーマット解析 (`BMDATA` #6, #8, #14)")
        for idx in (6, 8, 14):
            blob = get_entry_bytes(bm, toc, idx)
            lines.append(f"### `BMDATA[{idx}]` ({len(blob)} bytes)")
            lines.append("```text")
            lines.append(dump_hex(blob, 160))
            lines.append("... (tail 48B) ...")
            lines.append(dump_hex(blob[-48:], 48))
            lines.append("```")
        lines.append("")

        # 4. Inspect keysound header (#10) and body (#11)
        lines.append("## 4. キー音バンク構造解析 (`BMDATA` #10 ヘッダ & #11 ADPCM ボディ)")
        hdr10 = get_entry_bytes(bm, toc, 10)
        body11 = get_entry_bytes(bm, toc, 11)
        lines.append(f"- `BMDATA[10]` size = {len(hdr10)} bytes (mod 16 = {len(hdr10) % 16}, mod 12 = {len(hdr10) % 12}, mod 8 = {len(hdr10) % 8})")
        lines.append("```text")
        lines.append(dump_hex(hdr10, 192))
        lines.append("... (tail 96B) ...")
        lines.append(dump_hex(hdr10[-96:], 96))
        lines.append("```")
        lines.append(f"- `BMDATA[11]` size = {len(body11)} bytes (mod 16 = {len(body11) % 16})")
        lines.append("```text")
        lines.append(dump_hex(body11, 128))
        lines.append("```")
        lines.append("")

        # 5. Inspect BGA pair (#20 and #21, #12 and #13)
        lines.append("## 5. BGA データ構造解析 (`BMDATA` #20 + #21)")
        for idx in (20, 21):
            blob = get_entry_bytes(bm, toc, idx)
            lines.append(f"### `BMDATA[{idx}]` ({len(blob)} bytes)")
            lines.append("```text")
            lines.append(dump_hex(blob, 192))
            lines.append("```")
            if idx == 20:
                total_sz, sub_cnt = struct.unpack_from("<II", blob, 0)
                offs = struct.unpack_from(f"<{min(sub_cnt + 2, 20)}I", blob, 8)
                lines.append(f"- `BMDATA[20]` u32 header: total_sz=0x{total_sz:X} ({total_sz}), sub_cnt={sub_cnt}, offsets={offs}")
                # Check what sits at blob[offs[0] : offs[0]+32]
                if offs and offs[0] < len(blob):
                    lines.append("```text")
                    lines.append(dump_hex(blob[offs[0]:], 96))
                    lines.append("```")
        lines.append("")

        # 6. Inspect MCHDATA.PAK stream mapping vs 0x06ACB4 table
        lines.append("## 6. `MCHDATA.PAK` ストリームテーブル (`0x06ACB4`) 実セクタ対応確認")
        lines.append("| mch_id | length | fnum | flag | ch | start | `start*4+ch` subhdr | `(start+len-1)*4+ch` subhdr | EOF/Data調査 |")
        lines.append("|---:|---:|---:|---:|---:|---:|---|---|---|")
        for mch_id in range(12):
            off = MCH_TABLE_OFF + mch_id * 20
            length, fnum, flag, ch, start = struct.unpack_from("<5I", exe, off)
            s_rel = start * 4 + ch
            e_rel = (start + length - 1) * 4 + ch
            s_sub = img.read_subheader(mch_entry.lba + s_rel) if s_rel < mch_entry.sector_count else (0,0,0,0)
            e_sub = img.read_subheader(mch_entry.lba + e_rel) if e_rel < mch_entry.sector_count else (0,0,0,0)
            # Check sector right after e_rel on same channel or rel+1..4
            nxt_sub = img.read_subheader(mch_entry.lba + e_rel + 4) if (e_rel + 4) < mch_entry.sector_count else (0,0,0,0)
            lines.append(
                f"| {mch_id} | {length} | {fnum} | {flag} | {ch} | {start} | "
                f"`{bytes(s_sub).hex(' ').upper()}` | `{bytes(e_sub).hex(' ').upper()}` | "
                f"next+4=`{bytes(nxt_sub).hex(' ').upper()}` |"
            )

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
