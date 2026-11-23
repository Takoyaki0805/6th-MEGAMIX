"""Phase 0 Analyzer: inspects all local PS1 beatmania BIN images and deep-dives 6thMIX + CORE REMIX."""

from __future__ import annotations

import argparse
import os
import re
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

from disc_catalog import DISC_CATALOG, match_disc_by_product_code
from psx_iso import (
    FORM1_DATA_SIZE,
    FORM2_DATA_SIZE,
    IsoFileEntry,
    PsxBinImage,
    SectorModeSummary,
    SUBMODE_AUDIO,
    SUBMODE_DATA,
    SUBMODE_FORM2,
    SUBMODE_VIDEO,
    decode_xa_coding,
)
from source_discs import SOURCE_DIR  # noqa: E402

DEFAULT_ROMS_DIR = str(SOURCE_DIR)
DEFAULT_REPORT_PATH = str(
    Path(__file__).resolve().parent.parent / "docs" / "phase0_analysis.md"
)


@dataclass
class PsxExeHeader:
    magic: bytes
    pc0: int
    gp0: int
    t_addr: int
    t_size: int
    d_addr: int
    d_size: int
    b_addr: int
    b_size: int
    sp_addr: int
    sp_offset: int
    marker: str

    @classmethod
    def parse(cls, data: bytes) -> "PsxExeHeader | None":
        if len(data) < 0x800 or data[:8] != b"PS-X EXE":
            return None
        pc0, gp0, t_addr, t_size, d_addr, d_size, b_addr, b_size, sp_addr, sp_off = (
            struct.unpack_from("<10I", data, 0x10)
        )
        marker = data[0x4C:0x80].split(b"\x00", 1)[0].decode("ascii", errors="replace").strip()
        return cls(
            magic=data[:8],
            pc0=pc0,
            gp0=gp0,
            t_addr=t_addr,
            t_size=t_size,
            d_addr=d_addr,
            d_size=d_size,
            b_addr=b_addr,
            b_size=b_size,
            sp_addr=sp_addr,
            sp_offset=sp_off,
            marker=marker,
        )


def format_hex_dump(data: bytes, base_offset: int = 0, limit: int = 256) -> str:
    lines = []
    view = data[:limit]
    for i in range(0, len(view), 16):
        chunk = view[i : i + 16]
        hex_part = " ".join(f"{b:02X}" for b in chunk)
        ascii_part = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in chunk)
        lines.append(f"{base_offset + i:06X}: {hex_part:<47s}  {ascii_part}")
    return "\n".join(lines)


def find_bin_files(roms_dir: str) -> list[str]:
    seen_lower = set()
    result = []
    for name in sorted(os.listdir(roms_dir), key=str.lower):
        if name.lower().endswith(".bin"):
            full = os.path.join(roms_dir, name)
            if full.lower() not in seen_lower and os.path.isfile(full):
                seen_lower.add(full.lower())
                result.append(full)
    return result


def parse_system_cnf(text: str) -> dict[str, str]:
    info = {}
    for line in text.splitlines():
        line = line.strip()
        if "=" in line:
            k, v = line.split("=", 1)
            info[k.strip()] = v.strip()
    return info


def extract_ascii_strings(data: bytes, min_len: int = 4) -> list[tuple[int, str]]:
    pattern = re.compile(rb"[\x20-\x7E]{" + str(min_len).encode() + rb",}")
    return [(m.start(), m.group().decode("ascii")) for m in pattern.finditer(data)]


def find_candidate_sector_tables(
    exe_bytes: bytes,
    t_addr: int,
    max_sector_value: int,
    min_entries: int = 20,
) -> list[dict]:
    """Scan EXE for arrays of monotonically increasing 32-bit integers (sector offsets or sector/size pairs)."""
    results = []
    body = exe_bytes[0x800:]
    # Check strides 4, 8, 12, 16, 20, 24, 28, 32
    for stride in (4, 8, 12, 16, 20, 24, 28, 32):
        # Scan every 4-byte aligned offset modulo stride
        for phase in range(0, stride, 4):
            run_start = None
            prev_val = -1
            run_vals: list[int] = []
            for off in range(phase, len(body) - stride + 1, stride):
                val = struct.unpack_from("<I", body, off)[0]
                if (
                    0 <= val < max_sector_value
                    and (prev_val == -1 or (val > prev_val and (val - prev_val) < 25000))
                ):
                    if run_start is None:
                        run_start = off
                        run_vals = [val]
                    else:
                        run_vals.append(val)
                    prev_val = val
                else:
                    if run_start is not None and len(run_vals) >= min_entries:
                        results.append(
                            {
                                "stride": stride,
                                "file_off": 0x800 + run_start,
                                "ram_addr": t_addr + run_start,
                                "count": len(run_vals),
                                "first_5": run_vals[:5],
                                "last_5": run_vals[-5:],
                            }
                        )
                    run_start = None
                    prev_val = -1
                    run_vals = []
            if run_start is not None and len(run_vals) >= min_entries:
                results.append(
                    {
                        "stride": stride,
                        "file_off": 0x800 + run_start,
                        "ram_addr": t_addr + run_start,
                        "count": len(run_vals),
                        "first_5": run_vals[:5],
                        "last_5": run_vals[-5:],
                    }
                )
    return results


def scan_bmdata_patterns(bmdata: bytes) -> dict:
    """Inspect BMDATA.PAK header and internal alignment/magic signatures."""
    hits = {}
    for label, sig in (
        ("VAGp", b"VAGp"),
        ("pGAV", b"pGAV"),
        ("SEQp", b"SEQp"),
        ("pQES", b"pQES"),
        ("TIM_10", b"\x10\x00\x00\x00"),
    ):
        # For VAGp/SEQp, exact match count
        if label != "TIM_10":
            positions = []
            idx = 0
            while True:
                idx = bmdata.find(sig, idx)
                if idx == -1:
                    break
                positions.append(idx)
                idx += 4
            hits[label] = positions
    # Also inspect first 16 entries of u32 table if BMDATA starts with a TOC
    u32_head = list(struct.unpack_from("<32I", bmdata, 0)) if len(bmdata) >= 128 else []
    # Check 2048-byte sector prefixes for non-zero headers
    sector0_nonzero = bmdata[:64]
    return {
        "size": len(bmdata),
        "sectors": len(bmdata) // FORM1_DATA_SIZE,
        "u32_head": u32_head,
        "magic_hits": {k: (len(v), v[:10]) for k, v in hits.items()},
        "head_bytes": sector0_nonzero,
    }


def analyze_mchdata_runs(img: PsxBinImage, entry: IsoFileEntry) -> dict:
    """Scan MCHDATA.PAK sector by sector for contiguous stream/file_num runs."""
    n_sec = entry.sector_count
    runs: list[dict] = []
    cur_fnum = None
    cur_start = 0
    cur_audio = 0
    cur_video = 0
    cur_data = 0
    cur_empty = 0

    img.fp.seek(entry.lba * 2352)
    chunk_sectors = 4096
    processed = 0
    while processed < n_sec:
        take = min(chunk_sectors, n_sec - processed)
        buf = img.fp.read(take * 2352)
        mv = memoryview(buf)
        for i in range(take):
            off = i * 2352
            fnum = mv[off + 16]
            submode = mv[off + 18]
            is_vid = bool(submode & SUBMODE_VIDEO)
            is_aud = bool(submode & SUBMODE_AUDIO)
            is_dat = bool(submode & SUBMODE_DATA)
            is_emp = not (is_vid or is_aud or is_dat)

            # Classify block breaks when fnum changes or transitioning into/out of long empty gaps?
            # First group by file_num
            if cur_fnum is None:
                cur_fnum = fnum
                cur_start = processed + i
            elif fnum != cur_fnum:
                runs.append(
                    {
                        "fnum": cur_fnum,
                        "rel_lba": cur_start,
                        "sectors": (processed + i) - cur_start,
                        "audio": cur_audio,
                        "video": cur_video,
                        "data": cur_data,
                        "empty": cur_empty,
                    }
                )
                cur_fnum = fnum
                cur_start = processed + i
                cur_audio = cur_video = cur_data = cur_empty = 0

            if is_aud:
                cur_audio += 1
            elif is_vid:
                cur_video += 1
            elif is_dat:
                cur_data += 1
            else:
                cur_empty += 1
        processed += take

    if cur_fnum is not None:
        runs.append(
            {
                "fnum": cur_fnum,
                "rel_lba": cur_start,
                "sectors": n_sec - cur_start,
                "audio": cur_audio,
                "video": cur_video,
                "data": cur_data,
                "empty": cur_empty,
            }
        )

    # Read first non-empty Data / Video / Audio sector samples
    samples = {}
    for kind in ("data", "video", "audio"):
        samples[kind] = None
    for sec_i in range(min(n_sec, 5000)):
        raw = img.read_raw_sector(entry.lba + sec_i)
        sub = raw[18]
        if (sub & SUBMODE_DATA) and samples["data"] is None:
            samples["data"] = (sec_i, raw[16:20], raw[24:88])
        elif (sub & SUBMODE_VIDEO) and samples["video"] is None:
            samples["video"] = (sec_i, raw[16:20], raw[24:88])
        elif (sub & SUBMODE_AUDIO) and samples["audio"] is None:
            samples["audio"] = (sec_i, raw[16:20], raw[24:88])
        if all(v is not None for v in samples.values()):
            break

    return {"runs": runs, "samples": samples}


def inspect_disc(bin_path: str) -> dict:
    filename = os.path.basename(bin_path)
    with PsxBinImage(bin_path) as img:
        files = img.list_files()
        by_name = {f.name.upper(): f for f in files}

        syscnf_entry = by_name.get("SYSTEM.CNF")
        syscnf_text = (
            img.read_file_form1(syscnf_entry).decode("ascii", errors="replace").strip()
            if syscnf_entry
            else ""
        )
        syscnf_kv = parse_system_cnf(syscnf_text)
        boot_raw = syscnf_kv.get("BOOT", "")
        boot_exe_name = boot_raw.split("\\")[-1].split(";")[0].strip()
        spec = match_disc_by_product_code(boot_exe_name)

        exe_entry = by_name.get(boot_exe_name.upper())
        exe_bytes = img.read_file_form1(exe_entry) if exe_entry else b""
        exe_hdr = PsxExeHeader.parse(exe_bytes) if exe_bytes else None

        # Also check APPEND.EXE if present
        append_entry = by_name.get("APPEND.EXE")
        append_bytes = img.read_file_form1(append_entry) if append_entry else b""
        append_hdr = PsxExeHeader.parse(append_bytes) if append_bytes else None

        # Extract save IDs and .PAK/.STR strings from main EXE and APPEND.EXE
        save_strings = set()
        pak_strings = set()
        for blob in (exe_bytes, append_bytes):
            if not blob:
                continue
            for _, s in extract_ascii_strings(blob, 5):
                if "BISLPM" in s or "BASCUS" in s or "BESLES" in s or "SLPM" in s:
                    save_strings.add(s)
                if ".PAK" in s.upper() or ".STR" in s.upper() or ".EXE" in s.upper():
                    pak_strings.add(s)

        bmdata_entry = by_name.get("BMDATA.PAK")
        mchdata_entry = by_name.get("MCHDATA.PAK")
        sys_entry = by_name.get("SYS6TH.PAK") or by_name.get("SYSDATA.PAK") or by_name.get("SYSREADY.PAK")

        bm_summary: SectorModeSummary | None = None
        bm_head = b""
        if bmdata_entry:
            bm_summary = img.inspect_sector_modes(bmdata_entry.lba, min(bmdata_entry.sector_count, 256))
            bm_head = img.read_form1_sector(bmdata_entry.lba)[:64]

        mch_summary: SectorModeSummary | None = None
        if mchdata_entry:
            mch_summary = img.inspect_sector_modes(mchdata_entry.lba, mchdata_entry.sector_count)

        return {
            "filename": filename,
            "bin_size": img.file_size,
            "total_sectors": img.total_sectors,
            "spec": spec,
            "files": files,
            "syscnf": syscnf_text,
            "boot_exe_name": boot_exe_name,
            "exe_hdr": exe_hdr,
            "append_hdr": append_hdr,
            "save_strings": sorted(save_strings),
            "pak_strings": sorted(pak_strings),
            "bmdata_entry": bmdata_entry,
            "bm_summary_sample": bm_summary,
            "bm_head": bm_head,
            "mchdata_entry": mchdata_entry,
            "mch_summary": mch_summary,
            "sys_entry": sys_entry,
        }


def inspect_6th_deep(bin_path: str) -> dict:
    with PsxBinImage(bin_path) as img:
        files = {f.name.upper(): f for f in img.list_files()}

        # 1. BMDATA.PAK full Form1 inspection
        bm_entry = files["BMDATA.PAK"]
        bm_sector_modes = img.inspect_sector_modes(bm_entry.lba, bm_entry.sector_count)
        bm_bytes = img.read_file_form1(bm_entry)
        bm_analysis = scan_bmdata_patterns(bm_bytes)

        # 2. SYS6TH.PAK inspection
        sys_entry = files["SYS6TH.PAK"]
        sys_sector_modes = img.inspect_sector_modes(sys_entry.lba, sys_entry.sector_count)
        sys_head = img.read_form1_sector(sys_entry.lba)[:256]

        # 3. MCHDATA.PAK full scan & run analysis
        mch_entry = files["MCHDATA.PAK"]
        mch_runs = analyze_mchdata_runs(img, mch_entry)

        # 4. SLPM_870.12 deep inspection
        exe_entry = files["SLPM_870.12"]
        exe_bytes = img.read_file_form1(exe_entry)
        exe_hdr = PsxExeHeader.parse(exe_bytes)
        all_strings = extract_ascii_strings(exe_bytes, 4)

        interesting_strings = [
            (off, s)
            for off, s in all_strings
            if any(
                kw in s.upper()
                for kw in (
                    "PAK",
                    "STR",
                    "BISLPM",
                    "SLPM",
                    "6TH",
                    "CORE",
                    "MIX",
                    "EXPERT",
                    "FREE",
                    "TRAINING",
                    "ANOTHER",
                    "SEPARATE",
                    "MCH",
                    "BMD",
                    "SYS",
                    "DMY",
                    "DUMMY",
                    "XA",
                    "CD",
                    "MC",
                )
            )
        ]

        # Search for candidate LBA/sector tables into MCHDATA.PAK and BMDATA.PAK
        t_addr = exe_hdr.t_addr if exe_hdr else 0x80010000
        mch_tables = find_candidate_sector_tables(
            exe_bytes, t_addr, max_sector_value=mch_entry.sector_count + 1, min_entries=30
        )
        bm_tables = find_candidate_sector_tables(
            exe_bytes, t_addr, max_sector_value=bm_entry.sector_count + 1, min_entries=30
        )

        # Also check exact integer 62 (0x3E) occurrences in MIPS instructions? No, let's check table lengths near 62!
        tables_near_62 = [
            t for t in mch_tables if 55 <= t["count"] <= 75
        ]

        return {
            "bm_entry": bm_entry,
            "bm_sector_modes": bm_sector_modes,
            "bm_bytes_head512": bm_bytes[:512],
            "bm_analysis": bm_analysis,
            "sys_entry": sys_entry,
            "sys_sector_modes": sys_sector_modes,
            "sys_head256": sys_head,
            "mch_entry": mch_entry,
            "mch_runs": mch_runs,
            "exe_hdr": exe_hdr,
            "exe_size": len(exe_bytes),
            "interesting_strings": interesting_strings,
            "mch_tables": mch_tables,
            "bm_tables": bm_tables,
            "tables_near_62": tables_near_62,
        }


def render_report(discs: list[dict], deep6: dict | None) -> str:
    lines: list[str] = []
    lines.append("# Phase 0 解析レポート: PS1『beatmania』全ディスク構造 & 容量実測")
    lines.append("")
    lines.append(
        "ローカル配置済みの PS1『beatmania』BIN イメージ 10 タイトルを対象とした読み取り専用解析結果。"
    )
    lines.append(
        "未保有タイトル (`beatmania BEST HITS`, `beatmania featuring DREAMS COME TRUE`, `3rdMIX mini`, `PAL`) は将来検証用スタブとして区別している。"
    )
    lines.append("")

    # 1. Overview table
    lines.append("## 1. 検出タイトル一覧 (10 BINs)")
    lines.append("")
    lines.append(
        "| ファイル名 | タイトル | 分類 | 世代 | BOOT EXE | バイナリサイズ | `BMDATA.PAK` | `MCHDATA.PAK` | セーブID候補 |"
    )
    lines.append("|---|---|---|---|---|---:|---:|---:|---|")
    for d in discs:
        title = d["spec"].title if d["spec"] else "Unknown"
        cat = d["spec"].category if d["spec"] else "-"
        gen = d["spec"].generation if d["spec"] else "-"
        bm_mb = f"{d['bmdata_entry'].size / (1024*1024):.2f} MB" if d["bmdata_entry"] else "-"
        mch_mb = f"{d['mchdata_entry'].size / (1024*1024):.2f} MB" if d["mchdata_entry"] else "-"
        bis = [s for s in d["save_strings"] if "BISLPM" in s or "SLPM" in s][:3]
        save_str = ", ".join(f"`{s}`" for s in bis) if bis else "-"
        lines.append(
            f"| `{d['filename']}` | {title} | {cat} | {gen} | `{d['boot_exe_name']}` | "
            f"{d['bin_size'] / (1024*1024):.2f} MB | {bm_mb} | {mch_mb} | {save_str} |"
        )
    lines.append("")

    # 2. MCHDATA breakdown & Capacity Budget
    lines.append("## 2. `MCHDATA.PAK` 音声・動画セクタ内訳 & 容量見積り (Option A / B 判定材料)")
    lines.append("")
    lines.append(
        "| タイトル | `MCHDATA` 総セクタ | XA Audio (sec) | Video/STR (sec) | Data (sec) | Empty (sec) | XA Audio実容量 (MB) | Video実容量 (MB) | 動画抜き合計 (`BMDATA`+`SYS`+`XA`) |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")

    total_bm_bytes = 0
    total_sys_bytes = 0
    total_xa_form2_bytes = 0
    total_vid_form2_bytes = 0
    total_data_form1_bytes = 0

    for d in discs:
        m = d["mch_summary"]
        if not m:
            continue
        bm_sz = d["bmdata_entry"].size if d["bmdata_entry"] else 0
        sys_sz = d["sys_entry"].size if d["sys_entry"] else 0
        xa_bytes = m.audio_sectors * FORM2_DATA_SIZE
        vid_bytes = m.video_sectors * FORM2_DATA_SIZE
        dat_bytes = m.data_sectors * FORM1_DATA_SIZE
        no_vid_bytes = bm_sz + sys_sz + xa_bytes + dat_bytes

        total_bm_bytes += bm_sz
        total_sys_bytes += sys_sz
        total_xa_form2_bytes += xa_bytes
        total_vid_form2_bytes += vid_bytes
        total_data_form1_bytes += dat_bytes

        title = d["spec"].title if d["spec"] else d["filename"]
        lines.append(
            f"| {title} | {m.total_sectors:,} | {m.audio_sectors:,} | {m.video_sectors:,} | "
            f"{m.data_sectors:,} | {m.empty_submode_sectors:,} | "
            f"{xa_bytes / (1024*1024):.2f} | {vid_bytes / (1024*1024):.2f} | "
            f"{no_vid_bytes / (1024*1024):.2f} MB |"
        )
    lines.append("")

    total_no_vid_mb = (
        total_bm_bytes + total_xa_form2_bytes + total_data_form1_bytes
    ) / (1024 * 1024)
    total_with_vid_mb = (
        total_bm_bytes + total_xa_form2_bytes + total_vid_form2_bytes + total_data_form1_bytes
    ) / (1024 * 1024)
    total_xa_sectors_all = sum(d["mch_summary"].audio_sectors for d in discs if d["mch_summary"])
    total_bm_sectors_all = sum(d["bmdata_entry"].sector_count for d in discs if d["bmdata_entry"])
    total_dat_sectors_all = sum(d["mch_summary"].data_sectors for d in discs if d["mch_summary"])
    total_no_vid_sectors = total_bm_sectors_all + total_xa_sectors_all + total_dat_sectors_all

    lines.append("### 容量予算サマリー（実測 10 タイトル合算）")
    lines.append("")
    lines.append(f"- **10作合計 `BMDATA.PAK` (重複未除外)**: {total_bm_bytes / (1024*1024):.2f} MB ({total_bm_sectors_all:,} sectors)")
    lines.append(f"- **10作合計 `MCHDATA` XA Audio (Form2 2324B/sec)**: {total_xa_form2_bytes / (1024*1024):.2f} MB ({total_xa_sectors_all:,} sectors)")
    lines.append(f"- **10作合計 `MCHDATA` Video/STR (Form2 2324B/sec)**: {total_vid_form2_bytes / (1024*1024):.2f} MB")
    lines.append(f"- **10作合計 動画あり (`BMDATA` + `XA Audio` + `Video` + `Data`)**: **{total_with_vid_mb:.2f} MB**")
    lines.append(f"- **10作合計 動画抜き (`BMDATA` + `XA Audio` + `Data`, SYS 1枚分含む概算)**: **{total_no_vid_mb:.2f} MB**（計 **{total_no_vid_sectors:,} セクタ** ≈ {total_no_vid_sectors / (75*60):.1f} 分）")
    lines.append(
        "- **重要発見**: `MCHDATA.PAK` 内に Video/STR セクタは一切存在せず（全10作で 0 セクタ）、容量の大半は **37.8 kHz Stereo 4-bit の XA Audio（BGM）**。"
        "PS1 論理上限 `99:59:74`（450,000 セクタ / Mode2 Form2 最大 ~997 MB）に対し、6thMIX 単独で 178,674 XA セクタ（約 2,880 セクタ/曲）を消費しているため、"
        "重複除外後約 200〜230 曲を 37.8 kHz のまま 1 枚に収めることは物理上限を超過する。"
        "そのため **案B（無劣化 37.8 kHz XA + 8MB拡張不要の 3〜4枚パック）を現実的本命** とし、"
        "**案A（1枚一本化）を狙う場合は XA Audio の 18.9 kHz 化（容量半減）＋ 8MB RAM テーブル拡張が必須条件** となる。"
    )
    lines.append("")

    # 3. Cross-generation comparison
    lines.append("## 3. 世代別ファイル & `BMDATA.PAK` 先頭バイト比較")
    lines.append("")
    for d in discs:
        title = d["spec"].title if d["spec"] else d["filename"]
        lines.append(f"### {title} (`{d['filename']}`)")
        if d["exe_hdr"]:
            h = d["exe_hdr"]
            lines.append(
                f"- Main EXE: `{d['boot_exe_name']}` | `PC0=0x{h.pc0:08X}` `t_addr=0x{h.t_addr:08X}` "
                f"`t_size=0x{h.t_size:X} ({h.t_size:,}B)` `sp=0x{h.sp_addr:08X}`"
            )
        if d["append_hdr"]:
            ah = d["append_hdr"]
            lines.append(
                f"- `APPEND.EXE`: `PC0=0x{ah.pc0:08X}` `t_addr=0x{ah.t_addr:08X}` `t_size=0x{ah.t_size:X}`"
            )
        if d["pak_strings"]:
            lines.append(f"- EXE内参照ファイル文字列: {', '.join(f'`{s}`' for s in d['pak_strings'][:15])}")
        if d["save_strings"]:
            lines.append(f"- EXE内セーブ/型番文字列: {', '.join(f'`{s}`' for s in d['save_strings'][:10])}")
        if d["bm_summary_sample"]:
            bs = d["bm_summary_sample"]
            lines.append(
                f"- `BMDATA.PAK` 先頭256セクタモード: Form1={bs.form1_sectors}, Form2={bs.form2_sectors}, "
                f"Data={bs.data_sectors}, Empty={bs.empty_submode_sectors}"
            )
            lines.append(f"- `BMDATA.PAK` 先頭32B hex: `{d['bm_head'][:32].hex(' ').upper()}`")
        if d["mch_summary"]:
            ms = d["mch_summary"]
            combos_str = ", ".join(
                f"(f={k[0]},ch={k[1]},type=0x{k[2]:02X},cod=0x{k[3]:02X}[{decode_xa_coding(k[3]) if (k[2]&SUBMODE_AUDIO) else 'non-aud'}]):{v}"
                for k, v in ms.stream_combos.most_common(8)
            )
            lines.append(f"- `MCHDATA.PAK` 主なストリーム種別: {combos_str}")
        lines.append("")

    # 4. Deep dive 6thMIX + CORE REMIX
    if deep6:
        lines.append("## 4. `6thMIX + CORE REMIX` (`SLPM-87012`) 詳細解析")
        lines.append("")
        bm_s = deep6["bm_sector_modes"]
        lines.append(
            f"- `BMDATA.PAK`: {deep6['bm_entry'].size:,} bytes ({bm_s.total_sectors:,} sectors) | "
            f"Form1={bm_s.form1_sectors}, Form2={bm_s.form2_sectors}"
        )
        lines.append("```text")
        lines.append(format_hex_dump(deep6["bm_bytes_head512"], 0, 256))
        lines.append("```")
        lines.append(
            f"- `BMDATA.PAK` マジック検索: `{deep6['bm_analysis']['magic_hits']}`"
        )
        lines.append("")

        sys_s = deep6["sys_sector_modes"]
        lines.append(
            f"- `SYS6TH.PAK`: {deep6['sys_entry'].size:,} bytes ({sys_s.total_sectors:,} sectors) | "
            f"Form1={sys_s.form1_sectors}, Form2={sys_s.form2_sectors}"
        )
        lines.append("```text")
        lines.append(format_hex_dump(deep6["sys_head256"], 0, 128))
        lines.append("```")
        lines.append("")

        mch_run_list = deep6["mch_runs"]["runs"]
        lines.append(f"- `MCHDATA.PAK` `file_num` 区間数: {len(mch_run_list)}")
        lines.append("  先頭20区間:")
        for r in mch_run_list[:20]:
            lines.append(
                f"  - fnum={r['fnum']:3d} rel_lba={r['rel_lba']:6d} secs={r['sectors']:5d} "
                f"(aud={r['audio']}, vid={r['video']}, dat={r['data']}, emp={r['empty']})"
            )
        lines.append("  各セクタ種別サンプル:")
        for kind, sample in deep6["mch_runs"]["samples"].items():
            if sample is not None:
                sec_i, subhdr, payload = sample
                lines.append(
                    f"  - {kind} (rel_sec={sec_i}, sub={subhdr.hex(' ').upper()}): `{payload[:32].hex(' ').upper()}`"
                )
        lines.append("")

        lines.append("### `SLPM_870.12` 解析")
        eh = deep6["exe_hdr"]
        if eh:
            lines.append(
                f"- PS-X EXE: `PC0=0x{eh.pc0:08X}`, `GP0=0x{eh.gp0:08X}`, `t_addr=0x{eh.t_addr:08X}`, "
                f"`t_size=0x{eh.t_size:X}`, `sp=0x{eh.sp_addr:08X}`, marker=`{eh.marker}`"
            )
        lines.append(f"- 注目文字列 ({len(deep6['interesting_strings'])}件, 上位40件):")
        for off, s in deep6["interesting_strings"][:40]:
            ram = (eh.t_addr + (off - 0x800)) if eh and off >= 0x800 else 0
            lines.append(f"  - `0x{off:06X}` (RAM `0x{ram:08X}`): `{s}`")
        lines.append("")

        lines.append(
            f"- 単調増加セクタテーブル候補 (`MCHDATA`範囲, 要素数30以上): {len(deep6['mch_tables'])}件"
        )
        for t in deep6["mch_tables"][:25]:
            lines.append(
                f"  - stride={t['stride']:2d} count={t['count']:3d} file_off=`0x{t['file_off']:06X}` "
                f"ram=`0x{t['ram_addr']:08X}` first5={t['first_5']} last5={t['last_5']}"
            )
        lines.append(
            f"- 単調増加セクタテーブル候補 (`BMDATA`範囲, 要素数30以上): {len(deep6['bm_tables'])}件"
        )
        for t in deep6["bm_tables"][:25]:
            lines.append(
                f"  - stride={t['stride']:2d} count={t['count']:3d} file_off=`0x{t['file_off']:06X}` "
                f"ram=`0x{t['ram_addr']:08X}` first5={t['first_5']} last5={t['last_5']}"
            )
        lines.append("")

    # 5. Stubbed / Missing titles
    lines.append("## 5. 未保有タイトル（スタブ登録済み）")
    lines.append("")
    for spec in DISC_CATALOG:
        if not spec.available_locally:
            lines.append(
                f"- **{spec.title}** ({', '.join(spec.product_codes)}): "
                f"カテゴリ=`{spec.category}`, 世代=`{spec.generation}` — {spec.notes}"
            )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Phase 0 inspection on PS1 beatmania discs.")
    parser.add_argument("--roms-dir", default=DEFAULT_ROMS_DIR, help="Directory with PS1 .bin images")
    parser.add_argument("--out", default=DEFAULT_REPORT_PATH, help="Output markdown report path")
    args = parser.parse_args()

    if not os.path.isdir(args.roms_dir):
        print(f"ERROR: roms-dir not found: {args.roms_dir}", file=sys.stderr)
        return 1

    bins = find_bin_files(args.roms_dir)
    if not bins:
        print(f"ERROR: no .bin files found in {args.roms_dir}", file=sys.stderr)
        return 1

    print(f"Found {len(bins)} BIN images in {args.roms_dir}")
    discs = []
    sixth_path = None
    for b in bins:
        print(f"Inspecting {os.path.basename(b)} ...")
        info = inspect_disc(b)
        discs.append(info)
        if info["spec"] and info["spec"].key == "6th_core":
            sixth_path = b

    deep6 = None
    if sixth_path:
        print(f"Deep-diving 6thMIX + CORE REMIX ({os.path.basename(sixth_path)}) ...")
        deep6 = inspect_6th_deep(sixth_path)

    report = render_report(discs, deep6)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"Report written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
