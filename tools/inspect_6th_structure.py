"""Deep structural inspection of beatmania 6thMIX + CORE REMIX (SLPM-87012)."""

from __future__ import annotations

import argparse
import os
import re
import struct
import sys
from pathlib import Path

from psx_iso import (
    FORM1_DATA_SIZE,
    PsxBinImage,
    SUBMODE_AUDIO,
    SUBMODE_DATA,
    SUBMODE_VIDEO,
)
from source_discs import SOURCE_DIR  # noqa: E402

DEFAULT_BIN_PATH = str(SOURCE_DIR / "6thMIX&CORE.bin")
DEFAULT_OUT_PATH = str(
    Path(__file__).resolve().parent.parent / "docs" / "6th_structure.md"
)


def classify_blob(blob: bytes) -> str:
    if len(blob) < 4:
        return f"tiny({len(blob)}B)"
    if blob[:4] == b"\x10\x00\x00\x00" and len(blob) >= 8:
        flags = struct.unpack_from("<I", blob, 4)[0]
        return f"TIM(flags=0x{flags:X})"
    if blob[:4] == b"pBAV":
        return "VAB_header(pBAV)"
    if blob[:4] == b"VAGp":
        return "VAGp"
    if blob[:4] == b"pQES":
        return "SEQ(pQES)"
    # Check if first 16 bytes look like ADPCM loop/silent block (00 00 ... or 0C 02 ...)
    if blob[:16] == b"\x00" * 16:
        # Check offset 16..32
        if len(blob) >= 32 and any(b != 0 for b in blob[16:32]):
            return f"zero16+[{blob[16:24].hex(' ').upper()}]"
        return "zero_head"
    return f"head[{blob[:8].hex(' ').upper()}]"


def parse_pak_toc(pak_bytes: bytes) -> tuple[int, int, list[tuple[int, int, int]]]:
    """Parse (first_sector, count) + (index, sector_off, byte_size) TOC."""
    first_sec, count = struct.unpack_from("<II", pak_bytes, 0)
    entries = []
    for i in range(count):
        sec_off, byte_sz = struct.unpack_from("<II", pak_bytes, 8 + i * 8)
        entries.append((i, sec_off, byte_sz))
    return first_sec, count, entries


def inspect_bmdata(bm_bytes: bytes) -> dict:
    first_sec, count, entries = parse_pak_toc(bm_bytes)
    total_sectors = len(bm_bytes) // FORM1_DATA_SIZE
    parsed = []
    out_of_bounds = 0
    overlaps = 0
    prev_end_sec = first_sec

    for idx, sec_off, byte_sz in entries:
        off = sec_off * FORM1_DATA_SIZE
        end_sec = sec_off + (byte_sz + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
        if end_sec > total_sectors:
            out_of_bounds += 1
        if sec_off < prev_end_sec and idx > 0:
            overlaps += 1
        prev_end_sec = max(prev_end_sec, end_sec)
        blob = bm_bytes[off : off + min(byte_sz, 64)]
        parsed.append(
            {
                "idx": idx,
                "sec_off": sec_off,
                "byte_sz": byte_sz,
                "sectors": (byte_sz + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE,
                "kind": classify_blob(blob),
                "head16": bm_bytes[off : off + 16].hex(" ").upper(),
            }
        )

    return {
        "first_sec": first_sec,
        "count": count,
        "total_sectors": total_sectors,
        "out_of_bounds": out_of_bounds,
        "overlaps": overlaps,
        "entries": parsed,
    }


def inspect_mchdata_data_runs(img: PsxBinImage, mch_lba: int, mch_sectors: int) -> list[dict]:
    """Find every contiguous run of Data (submode=0x08) sectors in MCHDATA.PAK."""
    runs: list[dict] = []
    in_run = False
    run_start = 0
    run_count = 0
    first_payload = b""

    img.fp.seek(mch_lba * 2352)
    chunk_sectors = 4096
    processed = 0
    while processed < mch_sectors:
        take = min(chunk_sectors, mch_sectors - processed)
        buf = img.fp.read(take * 2352)
        mv = memoryview(buf)
        for i in range(take):
            off = i * 2352
            sub = mv[off + 18]
            is_data = bool(sub & SUBMODE_DATA) and not (sub & (SUBMODE_AUDIO | SUBMODE_VIDEO))
            if is_data:
                if not in_run:
                    in_run = True
                    run_start = processed + i
                    run_count = 1
                    first_payload = bytes(mv[off + 24 : off + 56])
                else:
                    run_count += 1
            else:
                if in_run:
                    runs.append(
                        {
                            "rel_lba": run_start,
                            "sectors": run_count,
                            "head32": first_payload.hex(" ").upper(),
                        }
                    )
                    in_run = False
        processed += take

    if in_run:
        runs.append(
            {
                "rel_lba": run_start,
                "sectors": run_count,
                "head32": first_payload.hex(" ").upper(),
            }
        )
    return runs


def inspect_exe_tables(exe_bytes: bytes, t_addr: int) -> dict:
    # 1. Extract all ASCII strings in EXE with RAM addresses
    str_pattern = re.compile(rb"[\x20-\x7E]{3,}")
    strings: list[tuple[int, int, str]] = []
    ram_to_str: dict[int, str] = {}
    for m in str_pattern.finditer(exe_bytes):
        off = m.start()
        if off < 0x800:
            continue
        ram = t_addr + (off - 0x800)
        s = m.group().decode("ascii")
        strings.append((off, ram, s))
        ram_to_str[ram] = s

    # Also capture Shift-JIS / raw null-terminated strings in the song text region 0x001200..0x005000
    song_region_strings = [
        (off, ram, s) for (off, ram, s) in strings if 0x000F00 <= off <= 0x005000
    ]

    # 2. Scan EXE for every aligned u32 that points to a known RAM string address
    body = exe_bytes[0x800:]
    ptr_hits: list[tuple[int, int, int, str]] = []  # (file_off, ram_loc, target_ram, str)
    for off in range(0, len(body) - 3, 4):
        val = struct.unpack_from("<I", body, off)[0]
        if val in ram_to_str and (t_addr + 0x200 <= val < t_addr + 0x5000):
            ptr_hits.append((0x800 + off, t_addr + off, val, ram_to_str[val]))

    # Group pointer hits by stride to locate song metadata arrays!
    # Look for arrays where consecutive elements share a constant stride (4..128 bytes)
    stride_clusters: list[dict] = []
    hit_offs = [h[0] for h in ptr_hits]
    hit_by_off = {h[0]: h for h in ptr_hits}
    visited = set()
    for i, start_off in enumerate(hit_offs):
        if start_off in visited:
            continue
        # Test candidate deltas to next few hits
        best_run = []
        best_stride = 0
        for j in range(i + 1, min(i + 8, len(hit_offs))):
            stride = hit_offs[j] - start_off
            if stride < 4 or stride > 256:
                continue
            run = [start_off]
            cur = start_off + stride
            while cur in hit_by_off:
                run.append(cur)
                cur += stride
            if len(run) > len(best_run):
                best_run = run
                best_stride = stride
        if len(best_run) >= 15:
            for r in best_run:
                visited.add(r)
            stride_clusters.append(
                {
                    "start_file_off": start_off,
                    "start_ram": t_addr + (start_off - 0x800),
                    "stride": best_stride,
                    "count": len(best_run),
                    "first_5_strs": [hit_by_off[r][3] for r in best_run[:5]],
                    "last_5_strs": [hit_by_off[r][3] for r in best_run[-5:]],
                }
            )

    # 3. Inspect the 0x06AD00 table (check backwards from 0x06AC00 to 0x06B500)
    mch_table_dump = []
    # Find actual start where non-zero/increasing 20B structs start around 0x06AC00..0x06B500
    for off in range(0x06AC00, min(0x06B500, len(exe_bytes) - 20), 20):
        vals = struct.unpack_from("<5I", exe_bytes, off)
        mch_table_dump.append((off, t_addr + (off - 0x800), vals))

    return {
        "song_region_strings": song_region_strings,
        "ptr_hits_count": len(ptr_hits),
        "stride_clusters": stride_clusters,
        "mch_table_dump": mch_table_dump,
        "ram_to_str": ram_to_str,
    }


def dump_song_table_samples(exe_bytes: bytes, t_addr: int, cluster: dict, ram_to_str: dict[int, str]) -> list[str]:
    lines: list[str] = []
    base = cluster["start_file_off"]
    stride = cluster["stride"]
    count = cluster["count"]
    # Also check 16 bytes before start_file_off in case the string pointer is NOT at offset +0 of the struct!
    lines.append(
        f"### 候補テーブル: file_off=`0x{base:06X}` (RAM `0x{cluster['start_ram']:08X}`), "
        f"stride={stride}B, pointer_count={count}"
    )
    lines.append("```text")
    for idx in range(min(count + 2, 70)):
        rec_off = base + idx * stride
        if rec_off + stride > len(exe_bytes):
            break
        raw = exe_bytes[rec_off : rec_off + stride]
        words = struct.unpack_from(f"<{stride // 4}I", raw, 0)
        resolved = []
        for w in words:
            if w in ram_to_str:
                resolved.append(f'"{ram_to_str[w]}"')
        lines.append(
            f"[{idx:02d}] off=0x{rec_off:06X}: {raw.hex(' ').upper()}"
            + (f"  | {', '.join(resolved)}" if resolved else "")
        )
    lines.append("```")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect 6thMIX + CORE REMIX internal structure.")
    parser.add_argument("--bin", default=DEFAULT_BIN_PATH, help="Path to 6thMIX&CORE.bin")
    parser.add_argument("--out", default=DEFAULT_OUT_PATH, help="Output markdown path")
    args = parser.parse_args()

    with PsxBinImage(args.bin) as img:
        files = {f.name.upper(): f for f in img.list_files()}
        bm_bytes = img.read_file_form1(files["BMDATA.PAK"])
        sys_bytes = img.read_file_form1(files["SYS6TH.PAK"])
        exe_bytes = img.read_file_form1(files["SLPM_870.12"])
        t_addr = struct.unpack_from("<I", exe_bytes, 0x18)[0]

        mch_entry = files["MCHDATA.PAK"]
        mch_data_runs = inspect_mchdata_data_runs(img, mch_entry.lba, mch_entry.sector_count)

    bm_info = inspect_bmdata(bm_bytes)
    sys_info = inspect_bmdata(sys_bytes)
    exe_info = inspect_exe_tables(exe_bytes, t_addr)

    lines: list[str] = []
    lines.append("# `6thMIX + CORE REMIX` (`SLPM-87012`) 内部構造詳細レポート")
    lines.append("")

    # 1. BMDATA.PAK
    lines.append("## 1. `BMDATA.PAK` TOC 解析")
    lines.append(
        f"- first_sector=`{bm_info['first_sec']}`, entry_count=`{bm_info['count']}`, "
        f"total_sectors=`{bm_info['total_sectors']}`, out_of_bounds={bm_info['out_of_bounds']}, overlaps={bm_info['overlaps']}"
    )
    lines.append("")
    lines.append("### 先頭 80 エントリ詳細")
    lines.append("| Idx | SecOff | ByteSize | Sectors | 種別 / 先頭シグネチャ | 先頭 16B Hex |")
    lines.append("|---:|---:|---:|---:|---|---|")
    for e in bm_info["entries"][:80]:
        lines.append(
            f"| {e['idx']} | {e['sec_off']} (0x{e['sec_off']:X}) | {e['byte_sz']:,} | {e['sectors']} | "
            f"`{e['kind']}` | `{e['head16']}` |"
        )
    lines.append("")

    # Also find all large (> 50KB) entries in BMDATA.PAK (likely song keysound banks!)
    large_entries = [e for e in bm_info["entries"] if e["byte_sz"] >= 50000]
    lines.append(f"### 50KB 以上の大型エントリ一覧 ({len(large_entries)}件 — キー音バンク候補)")
    lines.append("| Idx | SecOff | ByteSize | Sectors | 次大型エントリまでの小エントリ数 | 種別 |")
    lines.append("|---:|---:|---:|---:|---:|---|")
    for pos, e in enumerate(large_entries):
        next_idx = large_entries[pos + 1]["idx"] if pos + 1 < len(large_entries) else bm_info["count"]
        small_cnt = next_idx - e["idx"] - 1
        lines.append(
            f"| {e['idx']} | {e['sec_off']} | {e['byte_sz']:,} | {e['sectors']} | {small_cnt} | `{e['kind']}` |"
        )
    lines.append("")

    # 2. SYS6TH.PAK
    lines.append("## 2. `SYS6TH.PAK` TOC 解析")
    lines.append(
        f"- first_sector=`{sys_info['first_sec']}`, entry_count=`{sys_info['count']}`, "
        f"total_sectors=`{sys_info['total_sectors']}`, out_of_bounds={sys_info['out_of_bounds']}"
    )
    lines.append("| Idx | SecOff | ByteSize | 種別 | 先頭 16B Hex |")
    lines.append("|---:|---:|---:|---|---|")
    for e in sys_info["entries"][:30]:
        lines.append(
            f"| {e['idx']} | {e['sec_off']} | {e['byte_sz']:,} | `{e['kind']}` | `{e['head16']}` |"
        )
    lines.append("")

    # 3. MCHDATA.PAK Data runs & 0x06AD00 table
    lines.append("## 3. `MCHDATA.PAK` Data セクタ区間 & `SLPM_870.12` (`0x06AC00..`) テーブル")
    lines.append(f"- `submode=0x08` Data セクタの連続区間数: {len(mch_data_runs)}")
    for r in mch_data_runs[:30]:
        lines.append(f"  - rel_lba={r['rel_lba']:6d} secs={r['sectors']:4d} head32=`{r['head32']}`")
    lines.append("")
    lines.append("### `SLPM_870.12` `0x06AC00..0x06B500` (20B 単位 5×u32)")
    lines.append("```text")
    for off, ram, vals in exe_info["mch_table_dump"]:
        lines.append(
            f"0x{off:06X} (0x{ram:08X}): "
            + " ".join(f"{v:8d}(0x{v:06X})" for v in vals)
        )
    lines.append("```")
    lines.append("")

    # 4. Song string region & pointer arrays
    lines.append("## 4. `SLPM_870.12` 文字列ポインタ配列（曲メタデータテーブル候補）")
    lines.append(f"- `0x000F00..0x005000` の ASCII 文字列数: {len(exe_info['song_region_strings'])}")
    lines.append(f"- 文字列への参照ポインタ数: {exe_info['ptr_hits_count']}")
    lines.append(f"- 連続ポインタ配列クラスタ数 (15件以上): {len(exe_info['stride_clusters'])}")
    lines.append("")
    for cl in exe_info["stride_clusters"]:
        lines.extend(dump_song_table_samples(exe_bytes, t_addr, cl, exe_info["ram_to_str"]))
        lines.append("")

    lines.append("### 文字列リスト (`0x000F00..0x005000` 先頭150件)")
    lines.append("```text")
    for off, ram, s in exe_info["song_region_strings"][:150]:
        lines.append(f"0x{off:06X} (0x{ram:08X}): {s}")
    lines.append("```")

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
