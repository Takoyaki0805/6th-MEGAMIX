"""Inspect 6thMIX + CORE REMIX SYS6TH.PAK banners, SLPM_870.12 sort tables, and 2MB RAM headroom."""

from __future__ import annotations

import argparse
import os
import struct
from pathlib import Path

from psx_iso import FORM1_DATA_SIZE, PsxBinImage
from source_discs import SOURCE_DIR  # noqa: E402

DEFAULT_BIN_PATH = str(SOURCE_DIR / "6thMIX&CORE.bin")
DEFAULT_OUT_PATH = str(
    Path(__file__).resolve().parent.parent / "docs" / "6th_ui_spec.md"
)


def parse_toc(pak_bytes: bytes) -> tuple[int, int, list[tuple[int, int]]]:
    first_sec, count = struct.unpack_from("<II", pak_bytes, 0)
    entries = [struct.unpack_from("<II", pak_bytes, 8 + i * 8) for i in range(count)]
    return first_sec, count, entries


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect 6thMIX UI, banners, sort tables, and RAM map.")
    parser.add_argument("--bin", default=DEFAULT_BIN_PATH)
    parser.add_argument("--out", default=DEFAULT_OUT_PATH)
    args = parser.parse_args()

    with PsxBinImage(args.bin) as img:
        files = {f.name.upper(): f for f in img.list_files()}
        exe = img.read_file_form1(files["SLPM_870.12"])
        sys6 = img.read_file_form1(files["SYS6TH.PAK"])

    # 1. SYS6TH.PAK full 101 entries
    first_sec, count, toc = parse_toc(sys6)
    lines = []
    lines.append("# `6thMIX + CORE REMIX` UI・バナー(`SYS6TH.PAK`)・ソートテーブル・RAM 配置解析")
    lines.append("")
    lines.append(f"## 1. `SYS6TH.PAK` 全 {count} エントリ一覧 (`first_sec={first_sec}`)")
    lines.append("")
    lines.append("| Idx | SecOff | ByteSize | `u32[0..3]` / 先頭16B Hex |")
    lines.append("|---:|---:|---:|---|")
    for i, (sec_off, byte_sz) in enumerate(toc):
        off = sec_off * FORM1_DATA_SIZE
        blob = sys6[off : off + min(byte_sz, 32)]
        u4 = struct.unpack_from("<4I", blob, 0) if len(blob) >= 16 else ()
        lines.append(
            f"| {i} | {sec_off} | {byte_sz:,} | `{blob[:16].hex(' ').upper()}` (u32={u4}) |"
        )
    lines.append("")

    # Inspect SYS6TH[0..3] sub-structures (multi-image bundles?)
    lines.append("### `SYS6TH[0..3]` サブヘッダ詳細")
    for i in range(min(4, count)):
        sec_off, byte_sz = toc[i]
        off = sec_off * FORM1_DATA_SIZE
        blob = sys6[off : off + byte_sz]
        sub_cnt = struct.unpack_from("<I", blob, 0)[0]
        offs = struct.unpack_from(f"<{min(sub_cnt + 2, 16)}I", blob, 4)
        lines.append(f"- `SYS6TH[{i}]`: byte_sz={byte_sz:,}, `u32[0]={sub_cnt}`, next_u32s={offs[:10]}")
        if offs and offs[0] < len(blob):
            lines.append(f"  - `blob[offs[0]:+32]`: `{blob[offs[0]:offs[0]+32].hex(' ').upper()}`")
    lines.append("")

    # 2. SLPM_870.12 song metadata extra fields (+0x04, +0x06, +0x0C, +0x1C, +0x1E, +0x20, +0x84)
    lines.append("## 2. 曲テーブル (`0x068714`) バナー／ソート関連フィールド対照 (先頭15曲 + 末尾10曲)")
    lines.append("")
    lines.append("| Slot | `sid` | Title | `+04` | `+06` | `+0C` | `+1A` | `+1C` | `+1E` | `+20` | `+84(Ver)` |")
    lines.append("|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    t_addr = struct.unpack_from("<I", exe, 0x18)[0]
    sample_slots = list(range(15)) + list(range(52, 62))
    for i in sample_slots:
        off = 0x068714 + i * 136
        rec = exe[off : off + 136]
        tptr, u04, u06, gptr, u0c, bpm = struct.unpack_from("<IHH IHH", rec, 0)
        sid = struct.unpack_from("<H", rec, 0x10)[0]
        u1a, u1c, u1e, u20 = struct.unpack_from("<HHHH", rec, 0x1A)
        ver = struct.unpack_from("<I", rec, 0x84)[0]
        toff = 0x800 + tptr - t_addr
        tend = exe.find(b"\x00", toff)
        title = exe[toff:tend].decode("ascii", errors="replace")
        lines.append(
            f"| {i} | {sid} | {title} | 0x{u04:04X} | 0x{u06:04X} | 0x{u0c:04X} | "
            f"{u1a} | 0x{u1c:04X} | 0x{u1e:04X} | 0x{u20:04X} | {ver} |"
        )
    lines.append("")

    # 3. Inspect 0x06A880..0x06ACB4 (between RANDOM and MCHDATA table)
    lines.append("## 3. `SLPM_870.12` `0x06A880..0x06ACB4` (ソート／コース／解禁テーブル領域)")
    lines.append("```text")
    for off in range(0x06A880, 0x06ACB4, 16):
        chunk = exe[off : min(off + 16, 0x06ACB4)]
        ram = t_addr + (off - 0x800)
        lines.append(f"0x{off:06X} (0x{ram:08X}): {chunk.hex(' ').upper()}")
    lines.append("```")
    lines.append("")

    # 4. 2 MB RAM Memory Map Analysis
    lines.append("## 4. `SLPM_870.12` 2 MB RAM メモリマップ & 空き余地見積り")
    pc0, gp0, t_addr, t_size, d_addr, d_size, b_addr, b_size, sp_addr, sp_off = (
        struct.unpack_from("<10I", exe, 0x10)
    )
    lines.append(
        f"- `PC0=0x{pc0:08X}`, `GP0=0x{gp0:08X}`, `t_addr=0x{t_addr:08X}`, `t_size=0x{t_size:X}` "
        f"(終了=`0x{t_addr + t_size:08X}`)"
    )
    lines.append(f"- `b_addr=0x{b_addr:08X}`, `b_size=0x{b_size:X}`, `sp_addr=0x{sp_addr:08X}`")

    # Scan MIPS lui instructions referencing 0x8008..0x801F
    lui_targets: dict[int, list[int]] = {}
    for off in range(0x800, min(len(exe), 0x67000), 4):
        insn = struct.unpack_from("<I", exe, off)[0]
        if (insn & 0xFC000000) == 0x3C000000:  # lui
            imm = insn & 0xFFFF
            if 0x8008 <= imm <= 0x801F:
                lui_targets.setdefault(imm, []).append(t_addr + off - 0x800)
    lines.append("- コード内 `lui` 上位 RAM アドレス参照 (`0x8008..0x801F`):")
    for imm in sorted(lui_targets):
        locs = lui_targets[imm]
        lines.append(f"  - `0x{imm:04X}0000`: {len(locs)} 回 (例: {[f'0x{x:08X}' for x in locs[:6]]})")

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
