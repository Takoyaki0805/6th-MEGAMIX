"""Inspect all 9 legacy PS1 beatmania discs: BMDATA.PAK layout, APPEND/SLPM song & stream tables."""

from __future__ import annotations

import argparse
import os
import re
import struct
from pathlib import Path

from disc_catalog import match_disc_by_product_code
from psx_iso import FORM1_DATA_SIZE, PsxBinImage
from source_discs import SOURCE_DIR  # noqa: E402

DEFAULT_ROMS_DIR = str(SOURCE_DIR)
DEFAULT_OUT_PATH = str(
    Path(__file__).resolve().parent.parent / "docs" / "legacy_discs_spec.md"
)


def parse_boot_name(img: PsxBinImage) -> str:
    files = {f.name.upper(): f for f in img.list_files()}
    cnf = files.get("SYSTEM.CNF")
    if not cnf:
        return ""
    txt = img.read_file_form1(cnf).decode("ascii", errors="replace")
    for line in txt.splitlines():
        if "=" in line and "BOOT" in line.upper():
            return line.split("=", 1)[1].strip().split("\\")[-1].split(";")[0].strip()
    return ""


def scan_exe_tables(exe_bytes: bytes, label: str) -> dict:
    if len(exe_bytes) < 0x800 or exe_bytes[:8] != b"PS-X EXE":
        return {"label": label, "valid": False}
    pc0, gp0, t_addr, t_size = struct.unpack_from("<4I", exe_bytes, 0x10)

    # Extract ASCII strings
    str_pat = re.compile(rb"[\x20-\x7E]{3,}")
    ram_to_str: dict[int, str] = {}
    all_strs: list[tuple[int, int, str]] = []
    for m in str_pat.finditer(exe_bytes):
        off = m.start()
        if off < 0x800:
            continue
        ram = t_addr + (off - 0x800)
        s = m.group().decode("ascii")
        ram_to_str[ram] = s
        all_strs.append((off, ram, s))

    # Pointer cluster detection across entire EXE body
    body = exe_bytes[0x800:]
    ptr_hits: list[tuple[int, int, str]] = []
    for off in range(0, len(body) - 3, 4):
        val = struct.unpack_from("<I", body, off)[0]
        if val in ram_to_str:
            ptr_hits.append((0x800 + off, val, ram_to_str[val]))

    hit_by_off = {h[0]: h for h in ptr_hits}
    hit_offs = [h[0] for h in ptr_hits]
    visited = set()
    clusters = []
    for i, start_off in enumerate(hit_offs):
        if start_off in visited:
            continue
        best_run = []
        best_stride = 0
        for j in range(i + 1, min(i + 10, len(hit_offs))):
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
        if len(best_run) >= 8:
            for r in best_run:
                visited.add(r)
            clusters.append(
                {
                    "off": start_off,
                    "ram": t_addr + (start_off - 0x800),
                    "stride": best_stride,
                    "count": len(best_run),
                    "samples": [hit_by_off[r][2] for r in best_run[:6]],
                }
            )

    # Scan for MCHDATA-like 20-byte stream table: (len, fnum=1, flag in 1..60, ch in 0..3, start)
    stream_tables = []
    for phase in range(0, 20, 4):
        run_entries = []
        for off in range(0x800 + phase, len(exe_bytes) - 20, 20):
            length, fnum, flag, ch, start = struct.unpack_from("<5I", exe_bytes, off)
            if 100 <= length <= 20000 and fnum == 1 and 1 <= flag <= 100 and ch <= 3 and start < 100000:
                if not run_entries or start >= run_entries[-1][4]:
                    run_entries.append((off, length, flag, ch, start))
                    continue
            if len(run_entries) >= 8:
                stream_tables.append(
                    {
                        "off": run_entries[0][0],
                        "ram": t_addr + (run_entries[0][0] - 0x800),
                        "count": len(run_entries),
                        "first": run_entries[0][1:],
                        "last": run_entries[-1][1:],
                    }
                )
            run_entries = []
        if len(run_entries) >= 8:
            stream_tables.append(
                {
                    "off": run_entries[0][0],
                    "ram": t_addr + (run_entries[0][0] - 0x800),
                    "count": len(run_entries),
                    "first": run_entries[0][1:],
                    "last": run_entries[-1][1:],
                }
            )

    # Also check for (u32 sec_off, u32 byte_sz) tables in EXE referencing BMDATA sectors
    return {
        "label": label,
        "valid": True,
        "t_addr": t_addr,
        "t_size": t_size,
        "pc0": pc0,
        "clusters": clusters,
        "stream_tables": stream_tables,
        "all_strs_count": len(all_strs),
    }


def analyze_bmdata_layout(bm: bytes) -> dict:
    total_sec = len(bm) // FORM1_DATA_SIZE
    first_sec, count = struct.unpack_from("<II", bm, 0)
    entries = []
    last_used = 0
    for i in range(count):
        sec_off, byte_sz = struct.unpack_from("<II", bm, 8 + i * 8)
        end_sec = sec_off + (byte_sz + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
        last_used = max(last_used, end_sec)
        entries.append((i, sec_off, byte_sz, end_sec))

    # Inspect sectors 1 .. first_sec - 1 if first_sec > 1
    pre_gap = None
    if first_sec > 1:
        # Check non-zero sectors in 1..first_sec-1
        nonzero_secs = []
        for s in range(1, min(first_sec, 300)):
            chunk = bm[s * FORM1_DATA_SIZE : (s + 1) * FORM1_DATA_SIZE]
            if any(chunk):
                nonzero_secs.append((s, chunk[:32].hex(" ").upper()))
        pre_gap = {
            "range": (1, first_sec - 1),
            "nonzero_count": len(nonzero_secs),
            "first_nonzero": nonzero_secs[:5],
        }

    # Inspect tail beyond last_used if gap > 16 sectors
    tail_info = None
    if last_used < total_sec - 16:
        tail_start_off = last_used * FORM1_DATA_SIZE
        # Scan every 2048-byte sector from last_used..total_sec for magic signatures or sub-TOCs
        ks_bodies = []
        ks_hdrs = []
        sub_tocs = []
        nonzero_tail_secs = 0
        for s in range(last_used, total_sec):
            sec = bm[s * FORM1_DATA_SIZE : (s + 1) * FORM1_DATA_SIZE]
            if any(sec):
                nonzero_tail_secs += 1
            if sec[:4] == b"\x00\x00\x08\x30":
                ks_bodies.append((s, sec[:16].hex(" ").upper()))
            elif sec[:4] == b"\x80\x80\x80\x80":
                ks_hdrs.append(s)
            # Check if sector looks like a TOC: first_sec < 20 and count in 5..500 and entry0 starts at first_sec
            u0, u1, u2, u3 = struct.unpack_from("<4I", sec, 0)
            if 1 <= u0 <= 16 and 5 <= u1 <= 500 and u2 == u0 and 0 < u3 < 2_000_000:
                sub_tocs.append((s, u0, u1, u2, u3))
        tail_info = {
            "last_used": last_used,
            "total_sec": total_sec,
            "tail_sectors": total_sec - last_used,
            "nonzero_tail_secs": nonzero_tail_secs,
            "head_at_last_used": bm[tail_start_off : tail_start_off + 64].hex(" ").upper(),
            "ks_bodies": (len(ks_bodies), ks_bodies[:8]),
            "ks_hdrs_count": len(ks_hdrs),
            "sub_tocs": sub_tocs[:20],
        }

    # Large entries (>= 50KB) within primary TOC
    large = []
    for idx, sec_off, byte_sz, _ in entries:
        if byte_sz >= 50000:
            off = sec_off * FORM1_DATA_SIZE
            large.append((idx, sec_off, byte_sz, bm[off : off + 32].hex(" ").upper()))

    return {
        "total_sec": total_sec,
        "first_sec": first_sec,
        "count": count,
        "last_used": last_used,
        "coverage_pct": (last_used / total_sec * 100.0) if total_sec else 0.0,
        "pre_gap": pre_gap,
        "tail_info": tail_info,
        "large_entries": large,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect all 9 legacy PS1 beatmania discs.")
    parser.add_argument("--roms-dir", default=DEFAULT_ROMS_DIR)
    parser.add_argument("--out", default=DEFAULT_OUT_PATH)
    args = parser.parse_args()

    seen = set()
    bins = []
    for name in sorted(os.listdir(args.roms_dir), key=str.lower):
        if name.lower().endswith(".bin"):
            full = os.path.join(args.roms_dir, name)
            if full.lower() not in seen and os.path.isfile(full):
                seen.add(full.lower())
                bins.append(full)

    lines = []
    lines.append("# PS1『beatmania』過去作 9 タイトル詳細解析レポート (`BMDATA.PAK` / `EXE` 曲テーブル)")
    lines.append("")

    for bpath in bins:
        fname = os.path.basename(bpath)
        if "6thMIX" in fname:
            continue
        print(f"Inspecting {fname} ...")
        with PsxBinImage(bpath) as img:
            boot_name = parse_boot_name(img)
            spec = match_disc_by_product_code(boot_name)
            title = spec.title if spec else fname
            gen = spec.generation if spec else "-"
            files = {f.name.upper(): f for f in img.list_files()}

            bm_bytes = img.read_file_form1(files["BMDATA.PAK"])
            bm_info = analyze_bmdata_layout(bm_bytes)

            exe_results = []
            for ename in (boot_name.upper(), "APPEND.EXE"):
                if ename and ename in files:
                    eb = img.read_file_form1(files[ename])
                    exe_results.append(scan_exe_tables(eb, ename))

        lines.append(f"## {title} (`{fname}`, generation=`{gen}`)")
        lines.append(
            f"- `BMDATA.PAK`: total_sec=`{bm_info['total_sec']}` ({bm_info['total_sec']*2048/(1024*1024):.2f} MB), "
            f"TOC `first_sec={bm_info['first_sec']}`, `count={bm_info['count']}`, "
            f"`last_used={bm_info['last_used']}` (**{bm_info['coverage_pct']:.1f}%**)"
        )
        if bm_info["pre_gap"]:
            pg = bm_info["pre_gap"]
            lines.append(
                f"- `pre_gap` sectors `{pg['range'][0]}..{pg['range'][1]}`: nonzero={pg['nonzero_count']}, "
                f"samples={pg['first_nonzero']}"
            )
        if bm_info["tail_info"]:
            ti = bm_info["tail_info"]
            lines.append(
                f"- **未カバー後半領域 (`{ti['last_used']}..{ti['total_sec']}`, {ti['tail_sectors']} secs)**: "
                f"nonzero_secs={ti['nonzero_tail_secs']}, `00 00 08 30`={ti['ks_bodies'][0]}件, "
                f"`80 80 80 80`={ti['ks_hdrs_count']}件, sub_tocs={ti['sub_tocs']}"
            )
            lines.append(f"  - `last_used` 先頭64B: `{ti['head_at_last_used']}`")
        lines.append(f"- TOC内 大型エントリ (>=50KB): {len(bm_info['large_entries'])}件")
        for idx, sec_off, byte_sz, h32 in bm_info["large_entries"][:8]:
            lines.append(f"  - `[{idx:3d}]` sec={sec_off:5d} size={byte_sz:7,d}B head=`{h32}`")
        for er in exe_results:
            if not er["valid"]:
                continue
            lines.append(
                f"- EXE `{er['label']}` (`t_addr=0x{er['t_addr']:08X}`, `t_size=0x{er['t_size']:X}`): "
                f"str_clusters={len(er['clusters'])}, stream_tables={len(er['stream_tables'])}"
            )
            for cl in er["clusters"]:
                lines.append(
                    f"  - Cluster off=`0x{cl['off']:06X}` (RAM `0x{cl['ram']:08X}`) stride={cl['stride']}B "
                    f"count={cl['count']} samples={cl['samples']}"
                )
            for st in er["stream_tables"]:
                lines.append(
                    f"  - StreamTable off=`0x{st['off']:06X}` (RAM `0x{st['ram']:08X}`) count={st['count']} "
                    f"first={st['first']} last={st['last']}"
                )
        lines.append("")

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
