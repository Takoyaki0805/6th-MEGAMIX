#!/usr/bin/env python3
"""
Extract the complete song and asset catalog across all 12 local PS1 beatmania
disc images (complete 5-key PS1 library).

Generates `docs/all_songs_catalog.md`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from psx_iso import PsxBinImage
from konami_lzss import decompress_append_exe
from source_discs import SOURCE_DIR, disc_path  # noqa: E402

DEFAULT_SOURCE_DIR = SOURCE_DIR
DEFAULT_REPORT_PATH = (
    Path(__file__).resolve().parent.parent / "docs" / "all_songs_catalog.md"
)


@dataclass
class ChartSlotInfo:
    label: str  # "1P_N", "1P_H", "1P_A", "2P_N", "2P_H", "2P_A"
    mch_id: int
    ks_hdr_idx: int
    ks_body_idx: int
    chart_idx: int
    stars: int = 0
    unk1: int = 0
    unk2: int = 0
    unk3: int = 0


@dataclass
class SongEntryInfo:
    disc_id: str
    disc_title: str
    ui_index: int
    sid: int
    genre: str
    title: str
    artist: str
    bpm: int
    bga_indices: list[int] = field(default_factory=list)
    charts: list[ChartSlotInfo] = field(default_factory=list)
    mch_stream: tuple[int, int, int] = (0, 0, 0)  # (ch, start_qlba, len_qsec)
    bmdata_toc_sector: int = 0


def _clean_multiline(raw_bytes: bytes) -> tuple[str, str, str]:
    txt = raw_bytes.split(b"\x00")[0].decode("ascii", errors="replace").strip()
    parts = [p.strip() for p in txt.split("\n") if p.strip()]
    if not parts:
        return ("", "", "")
    if len(parts) == 1:
        return ("", parts[0], "")
    if len(parts) == 2:
        return (parts[0], parts[1], "")
    if len(parts) == 3:
        return (parts[0], parts[1], parts[2])
    # 4+ lines: first is genre, last is artist (or last 2 if feat.), middle is title
    genre = parts[0]
    body = parts[1:]
    if body[-1].lower().startswith("another mixed by") and len(body) == 3:
        # GOTTAMIX2 ANOTHER: title / original artist / remixer. Two put the sub-title and the
        # artist on one line: "(BOSSA BOSSA MIX)staccato two-F", "(SOFT LANDING MIX) reo-nagumo".
        title, orig = body[0], body[1]
        if orig.startswith("(") and ")" in orig and orig.rstrip()[-1] != ")":
            cut = orig.index(")") + 1
            title, orig = f"{title} {orig[:cut]}", orig[cut:].strip()
        return (genre, title, f"{orig} {body[-1]}")
    if len(body) == 3 and body[-1].startswith("(") and not body[1].startswith(("(", "-", "~")):
        # artist with a parenthesised second line: MOTIVATION / DIMITRI FROM PARIS / (DIMITRI YERASIMOS)
        return (genre, body[0], f"{body[1]} {body[2]}")
    if len(body) == 3 and body[-1].startswith(("~", "&")):
        # artist continued on a second line (YebisuMIX / 3rdMIX): Body / TOMOKI HIRATA /
        # ~remixed by r24bm, Stop Violence! / Herbie Hammock / & His Band
        return (genre, body[0], f"{body[1]} {body[2]}")
    if len(body) >= 3 and body[-2].endswith("/"):
        # artist continued after "/": REMIXED BY U10G/ + DJ NAGUREO feat.CHAKA
        return (genre, " ".join(body[:-2]), body[-2] + body[-1])
    if any(
        parts[-1].lower().startswith(k)
        for k in ("feat", "perf", "with", "from")
    ) and len(parts) >= 4:
        title = " ".join(parts[1:-2])
        artist = f"{parts[-2]} {parts[-1]}"
    else:
        title = " ".join(parts[1:-1])
        artist = parts[-1]
    return (genre, title, artist)


def _read_chart_bpm(img: PsxBinImage, bm_lba: int, toc_sec: int, chart_idx: int) -> int:
    """Read exact initial BPM (event 0x02 at timestamp 0) from a BMDATA.PAK chart entry."""
    if chart_idx < 0:
        return 0
    toc = b"".join(img.read_form1_sector(bm_lba + toc_sec + k) for k in range(3))
    off = (chart_idx + 1) * 8
    if off + 8 > len(toc):
        return 0
    so, sz = struct.unpack_from("<2I", toc, off)
    if so == 0 or sz < 16:
        return 0
    sec = img.read_form1_sector(bm_lba + toc_sec + so)
    for pos in range(0, min(len(sec) - 4, sz, 64), 4):
        b0, b1, ev, val = sec[pos : pos + 4]
        if b0 == 0 and b1 == 0 and ev == 0x02 and 40 <= val <= 255:
            return val
    return 0


def extract_early_gen(
    bin_path: Path, disc_id: str, disc_title: str
) -> tuple[list[SongEntryInfo], int]:
    """Extract songs from SYSDATA.PAK[0] (beatmania 2nd, Yebisu, 3rdMIX, GOTTAMIX)."""
    songs: list[SongEntryInfo] = []
    with PsxBinImage(str(bin_path)) as img:
        files = {e.name: e for e in img.list_files()}
        sysf = files["SYSDATA.PAK"]
        bmf = files["BMDATA.PAK"]
        toc = img.read_form1_sector(sysf.lba)
        so, sz = struct.unpack_from("<2I", toc, 8)
        n_sec = (sz + 2047) // 2048
        raw = b"".join(
            img.read_form1_sector(sysf.lba + so + k) for k in range(n_sec)
        )[:sz]

        # Parse 48 MCHDATA streams at 0x0FA8..0x1368: (ch, start_qlba, len_qsec, fnum, flag)
        mch_table: list[tuple[int, int, int]] = []
        for i in range(48):
            ch, start, length, _fnum, _flag = struct.unpack_from(
                "<5I", raw, 0x0FA8 + i * 20
            )
            mch_table.append((ch, start, length))

        ui_cnt = struct.unpack_from("<H", raw, 0x1368)[0]
        for i in range(ui_cnt):
            u_off = 0x136A + i * 138
            c = raw[u_off : u_off + 138]
            pair_id = struct.unpack_from("<H", c, 0)[0]
            genre, title, artist = _clean_multiline(c[2:136])
            if not title:
                continue

            # Slot 2*pair_id (1P) and 2*pair_id + 1 (2P)
            charts: list[ChartSlotInfo] = []
            bga_indices: list[int] = []
            bpm = 0
            mch_stream = (0, 0, 0)
            for p_idx, p_lbl in enumerate(("1P_N", "2P_N")):
                slot = pair_id * 2 + p_idx
                if slot >= 48:
                    continue
                c1 = raw[0x0168 + slot * 48 : 0x0168 + (slot + 1) * 48]
                c2 = raw[0x0A68 + slot * 28 : 0x0A68 + (slot + 1) * 28]
                stars = c1[8] & 0x0F
                unk1, unk2 = struct.unpack_from("<2H", c1, 42)
                b0, b1, b2, ch_idx, ks_hdr, ks_body, mch_id = struct.unpack_from(
                    "<6iB", c2[:25]
                )
                if p_idx == 0:
                    bga_indices = [x for x in (b0, b1, b2) if x >= 0]
                    if 0 <= mch_id < len(mch_table):
                        mch_stream = mch_table[mch_id]
                    bpm = _read_chart_bpm(img, bmf.lba, 0, ch_idx)
                charts.append(
                    ChartSlotInfo(
                        label=p_lbl,
                        mch_id=mch_id,
                        ks_hdr_idx=ks_hdr,
                        ks_body_idx=ks_body,
                        chart_idx=ch_idx,
                        stars=stars,
                        unk1=unk1,
                        unk2=unk2,
                    )
                )

            songs.append(
                SongEntryInfo(
                    disc_id=disc_id,
                    disc_title=disc_title,
                    ui_index=i,
                    sid=pair_id,
                    genre=genre,
                    title=title,
                    artist=artist,
                    bpm=bpm,
                    bga_indices=bga_indices,
                    charts=charts,
                    mch_stream=mch_stream,
                    bmdata_toc_sector=0,
                )
            )
    return songs, len([m for m in mch_table if m[2] > 0])


def extract_4thmix(bin_path: Path) -> tuple[list[SongEntryInfo], int]:
    """Extract songs from 4thMIX APPEND.EXE + BMDATA.PAK (TOC 1 at sector 10000)."""
    songs: list[SongEntryInfo] = []
    with PsxBinImage(str(bin_path)) as img:
        files = {e.name: e for e in img.list_files()}
        ap = img.read_file_form1(files["APPEND.EXE"])
        bmf = files["BMDATA.PAK"]
        out = decompress_append_exe(ap, "4thMIX")

        mch_table: list[tuple[int, int, int]] = []
        for i in range(54):
            ch, start, length, _fnum, _flag = struct.unpack_from(
                "<5I", out, 0x058FEC + i * 20
            )
            mch_table.append((ch, start, length))

        # 28-byte slots 68..85 (harder set, 9 songs) and 86..115 (easier set, 15 songs) are not
        # reachable from the UI list; match them to their song by (BGA0, 1P keysound body) since
        # sid 27 and sid 31 share BGA0 175.
        FOURTH_EXTRA_SETS_BY_BGA0: dict[tuple[int, int], dict[str, tuple[int, int]]] = {}
        for first, cnt, kind in ((68, 9, "hard"), (86, 15, "easy")):
            for k in range(cnt):
                s1 = first + 2 * k
                sx = struct.unpack_from("<7i", out, 0x05796C + s1 * 28)
                FOURTH_EXTRA_SETS_BY_BGA0.setdefault((sx[0], sx[5]), {})[kind] = (s1, s1 + 1)

        # Per-chart parameters (RAM 0x8006868C, read by the select / play code): row = 28-byte slot // 2,
        # 40 B per row = 1P half + 2P half of 20 B: +4 u8 level (stars), +14 u16 keysound volume,
        # +16 u16 BGM volume (the 6th song entry's unk1 / unk2).
        def slot_params(slot: int) -> tuple[int, int, int]:
            o = 0x05868C + (slot // 2) * 40 + (slot % 2) * 20
            return out[o + 4] & 0x0F, *struct.unpack_from("<2H", out, o + 14)

        matched_extra: set[tuple[int, int]] = set()
        ui_cnt = struct.unpack_from("<H", out, 0x05994C)[0]
        for i in range(ui_cnt):
            u_off = 0x05994E + i * 138
            c = out[u_off : u_off + 138]
            sid = struct.unpack_from("<H", c, 0)[0]
            genre, title, artist = _clean_multiline(c[2:136])

            charts: list[ChartSlotInfo] = []
            bga_indices: list[int] = []
            bpm = 0
            mch_stream = (0, 0, 0)
            for p_idx, p_lbl in enumerate(("1P_N", "2P_N")):
                slot = sid * 2 + p_idx
                a_off = 0x05796C + slot * 28
                b0, b1, b2, ch_idx, ks_hdr, ks_body, mch_id = struct.unpack_from(
                    "<7i", out, a_off
                )
                if p_idx == 0:
                    bga_indices = [x for x in (b0, b1, b2) if x >= 0]
                    if 0 <= mch_id < len(mch_table):
                        mch_stream = mch_table[mch_id]
                    bpm = _read_chart_bpm(img, bmf.lba, 10000, ch_idx)
                st, v1, v2 = slot_params(slot)
                charts.append(
                    ChartSlotInfo(
                        label=p_lbl,
                        mch_id=mch_id,
                        ks_hdr_idx=ks_hdr,
                        ks_body_idx=ks_body,
                        chart_idx=ch_idx,
                        stars=st,
                        unk1=v1,
                        unk2=v2,
                    )
                )

            key = (bga_indices[0] if bga_indices else -1, charts[0].ks_body_idx)
            extra = FOURTH_EXTRA_SETS_BY_BGA0.get(key, {})
            if extra:
                matched_extra.add(key)
            if "easy" in extra:
                # 5thMIX-style: the easier set becomes NORMAL, the UI chart moves to HARD
                for c in charts:
                    c.label = c.label.replace("_N", "_H")
            for kind, (s1, s2) in extra.items():
                lbl = "_N" if kind == "easy" else "_A"
                for side, sl in (("1P", s1), ("2P", s2)):
                    b0x, _b1, _b2, ch_x, kh_x, kb_x, m_x = struct.unpack_from("<7i", out, 0x05796C + sl * 28)
                    st, v1, v2 = slot_params(sl)
                    charts.append(ChartSlotInfo(label=side + lbl, mch_id=m_x, ks_hdr_idx=kh_x,
                                                ks_body_idx=kb_x, chart_idx=ch_x, stars=st, unk1=v1, unk2=v2))
            charts.sort(key=lambda c: ("NHA".index(c.label[-1]), c.label[:2]))

            songs.append(
                SongEntryInfo(
                    disc_id="4thmix",
                    disc_title="beatmania APPEND 4thMIX",
                    ui_index=i,
                    sid=sid,
                    genre=genre,
                    title=title,
                    artist=artist,
                    bpm=bpm,
                    bga_indices=bga_indices,
                    charts=charts,
                    mch_stream=mch_stream,
                    bmdata_toc_sector=10000,
                )
            )
        # The disc-change bonus songs (sid 24..33) have level 0 in the table above; their levels live
        # in the "append mode" song table that the 2nd / 3rd / GOTTA engine reads from this disc
        # (SYSDATA.PAK[0], early-gen layout: 48-byte slot +8 = level). Match by title; a genre
        # ending in "(another)" carries the ANOTHER charts.
        sysf = files["SYSDATA.PAK"]
        stoc = img.read_form1_sector(sysf.lba)
        so, sz = struct.unpack_from("<2I", stoc, 8)
        raw = b"".join(img.read_form1_sector(sysf.lba + so + k) for k in range((sz + 2047) // 2048))[:sz]
        append_lv: dict[tuple[str, str], int] = {}
        for i in range(struct.unpack_from("<H", raw, 0x1368)[0]):
            c = raw[0x136A + i * 138 : 0x136A + (i + 1) * 138]
            pid = struct.unpack_from("<H", c, 0)[0]
            genre, title, _artist = _clean_multiline(c[2:136])
            kind = "A" if genre.lower().endswith("(another)") else "N"
            for p, side in ((0, "1P"), (1, "2P")):
                lv = raw[0x168 + (pid * 2 + p) * 48 + 8] & 0x0F
                if lv:
                    append_lv[(title, side + "_" + kind)] = lv
        for s in songs:
            for c in s.charts:
                if not c.stars:
                    c.stars = append_lv.get((s.title, c.label), 0)
        if matched_extra != set(FOURTH_EXTRA_SETS_BY_BGA0):
            raise RuntimeError(f"4thMIX extra difficulty sets without UI song: "
                               f"{sorted(set(FOURTH_EXTRA_SETS_BY_BGA0) - matched_extra)}")
    return songs, len([m for m in mch_table if m[2] > 0])


def extract_mid_92b(
    bin_path: Path,
    disc_id: str,
    disc_title: str,
    struct_base: int,
    struct_count: int,
    ui_count_off: int,
    mch_off: int,
    mch_count: int,
    is_clubmix: bool = False,
) -> tuple[list[SongEntryInfo], int]:
    """Extract songs from 5thMIX, GOTTAMIX2, or ClubMIX APPEND.EXE."""
    songs: list[SongEntryInfo] = []
    with PsxBinImage(str(bin_path)) as img:
        files = {e.name: e for e in img.list_files()}
        ap = img.read_file_form1(files["APPEND.EXE"])
        bmf = files["BMDATA.PAK"]
        out = decompress_append_exe(ap, disc_id)

        mch_table: list[tuple[int, int, int]] = []
        for i in range(mch_count):
            ch, start, length, _fnum, _flag = struct.unpack_from(
                "<5I", out, mch_off + i * 20
            )
            mch_table.append((ch, start, length))

        ui_cnt = struct.unpack_from("<H", out, ui_count_off)[0]
        ui_base = ui_count_off + 2
        for i in range(ui_cnt):
            u_off = ui_base + i * 142
            c = out[u_off : u_off + 142]
            sid, _prv, _z = struct.unpack_from("<3H", c, 0)
            genre, title, artist = _clean_multiline(c[6:142])

            s_off = struct_base + sid * 92
            charts: list[ChartSlotInfo] = []
            mch_stream = (0, 0, 0)
            if is_clubmix:
                bpm = struct.unpack_from("<H", out, s_off + 0x10)[0]
                toc_flag, b0, b1, b2 = struct.unpack_from("<4i", out, s_off + 0x14)
                bga_indices = [x for x in (b0, b1, b2) if x >= 0]
                # ClubMIX pairs struct[sid-1] (Easy/Normal) and struct[sid] (Hard) for regular songs (sid 5..65 odd)
                candidate_sids = [sid - 1, sid] if (5 <= sid <= 65 and sid % 2 == 1) else [sid]
                for c_sid, diff_suffix in zip(candidate_sids, ("N", "H") if len(candidate_sids) == 2 else ("N",)):
                    cs_off = struct_base + c_sid * 92
                    stars = struct.unpack_from("<i", out, cs_off + 0x28)[0]
                    for p_idx, p_prefix in enumerate(("1P", "2P")):
                        sl_off = cs_off + 0x2C + p_idx * 24
                        mch_id, ks_hdr, ks_body, unk1, unk2, ch_idx, _grv = (
                            struct.unpack_from("<3i2H2i", out, sl_off)
                        )
                        if not charts and 0 <= mch_id < len(mch_table):
                            mch_stream = mch_table[mch_id]
                        charts.append(
                            ChartSlotInfo(
                                label=f"{p_prefix}_{diff_suffix}",
                                mch_id=mch_id,
                                ks_hdr_idx=ks_hdr,
                                ks_body_idx=ks_body,
                                chart_idx=ch_idx,
                                stars=stars,
                                unk1=unk1,
                                unk2=unk2,
                            )
                        )
                if (bpm < 40 or bpm > 250) and charts:
                    bpm = _read_chart_bpm(img, bmf.lba, 10000, charts[0].chart_idx)
            else:
                toc_flag, b0, b1, b2 = struct.unpack_from("<4i", out, s_off + 0x08)
                bga_indices = [x for x in (b0, b1, b2) if x >= 0]
                unk3 = struct.unpack_from("<H", out, s_off + 0x20)[0]
                for p_idx, p_lbl in enumerate(("1P_N", "2P_N")):
                    sl_off = s_off + 0x24 + p_idx * 28
                    mch_id, ks_hdr, ks_body, unk1, unk2, ch_idx, _grv, stars, _g = (
                        struct.unpack_from("<3i2H1i2H1i", out, sl_off)
                    )
                    if p_idx == 0 and 0 <= mch_id < len(mch_table):
                        mch_stream = mch_table[mch_id]
                    charts.append(
                        ChartSlotInfo(
                            label=p_lbl,
                            mch_id=mch_id,
                            ks_hdr_idx=ks_hdr,
                            ks_body_idx=ks_body,
                            chart_idx=ch_idx,
                            stars=stars,
                            unk1=unk1,
                            unk2=unk2,
                            unk3=unk3,
                        )
                    )
                bpm = _read_chart_bpm(img, bmf.lba, 10000, charts[0].chart_idx) if charts else 0

            songs.append(
                SongEntryInfo(
                    disc_id=disc_id,
                    disc_title=disc_title,
                    ui_index=i,
                    sid=sid,
                    genre=genre,
                    title=title,
                    artist=artist,
                    bpm=bpm,
                    bga_indices=bga_indices,
                    charts=charts,
                    mch_stream=mch_stream,
                    bmdata_toc_sector=10000,
                )
            )
    return songs, len([m for m in mch_table if m[2] > 0])


TOKYO_STRUCT_END = 43  # 104-byte structs 4..42 (13 songs x NORMAL/HARD/ANOTHER)

# Tracklist of beatmania THE SOUND OF TOKYO (SLPM-86769) by NORMAL sid (4..16). The disc has no title
# strings (titles are images), so this comes from RemyWiki "CS bm THE SOUND OF TOKYO!" (2026-11-26);
# each sid was matched by its BPM (struct +0x1C) and SP N/H/A stars, all 13 agree. Japanese titles /
# artists are romanized (the 8x8 font is ASCII only).
# sid 17..23 were once read as "(ANOTHER)" entries; they are the HARD structs of 7 songs.
TOKYO_TITLES_BY_SID: dict[int, tuple[str, str, str]] = {
    4: ("GROOVY DRUM METHOD", "Beat no Tatsujin", "Yasuharu Konishi"),               # 163, 1/8/9
    5: ("BOOGIE DISCO BREAK", "How to Scratch Part.1", "TMVG (AKIRA MIZUMOTO+HIBIKI TOKIWA)"),  # 119, 1/6/7
    6: ("LATIN BREAKBEATS", "mambotango no.5", "COMOESTAS"),                       # 135, 1/6/7
    7: ("SWEET FUTURE JAZZ", "Young Gun(Who is H&H)", "Tatsuo Sunaga"),             # 124, 2/5/6
    8: ("POP ART BREAKBEATS", "THIS FLIGHT TONIGHT", "P&ART SASANOOOHA"),          # 185, 2/3/4
    9: ("JOKER BREAKBEATS", "a monkey scratches", "atomic soul experiences"),       # 166, 3/5/6
    10: ("LATIN HI-NRG", "GAME OF EXOTICA", "TAKE RODRIGUEZ AND HIS EXOTIC ARKESTRA"),  # 161, 3/5/6
    11: ("JAZZY GROOVE", "Chuukagai Daisakusen", "Ken Yokoyama (CRAZY KEN BAND)"),  # 182, 3/6/7
    12: ("LOVE GROOVE", "I LOVE YOU", "Karia Nomoto"),                             # 127, 3/4/5
    13: ("JOKER SAMBA HOUSE", "Samba janai?", "Rocketman"),                         # 134, 4/5/6
    14: ("HAPPY HI-NRG", "BLAST OFF!", "The Orangers"),                             # 165, 4/6/7
    15: ("BRAZILIAN HOUSE POP", "A.O.R.", "Mansfield"),                             # 123, 4/6/6
    16: ("ORGAN JAZZ LOUNGE", "A! Kotori ni Nacchatta!", "TUCKER"),                 # 109-154 (disc 153), 5/7/8
}


def extract_tokyo(bin_path: Path) -> tuple[list[SongEntryInfo], int]:
    """Extract songs from THE SOUND OF TOKYO (SLPM_867.69)."""
    songs: list[SongEntryInfo] = []
    with PsxBinImage(str(bin_path)) as img:
        files = {e.name: e for e in img.list_files()}
        exe = img.read_file_form1(files["SLPM_867.69"])

        mch_table: list[tuple[int, int, int]] = []
        for i in range(39):
            ch, start, length, _fnum, _flag = struct.unpack_from(
                "<5I", exe, 0x057CFC + i * 20
            )
            mch_table.append((ch, start, length))

        # 104-byte structs sid 4..42 = 13 songs x 3 difficulties: sid 4..16 NORMAL, 17..29 HARD,
        # 30..42 ANOTHER (same song <=> same header word h0; stars rise N < H < A).
        by_key: dict[int, list[int]] = {}
        for sid in range(4, TOKYO_STRUCT_END):
            h0 = struct.unpack_from("<i", exe, 0x056B20 + sid * 104)[0]
            by_key.setdefault(h0, []).append(sid)
        for sid in range(4, 17):
            off = 0x056B20 + sid * 104
            h0, _h1, _h2, _stars = struct.unpack_from("<4i", exe, off)
            b0, b1, b2 = struct.unpack_from("<3i", exe, off + 0x10)
            bpm, _prv_mch, _prv_len = struct.unpack_from("<3i", exe, off + 0x1C)
            bga_indices = [x for x in (b0, b1, b2) if x >= 0]
            diff_sids = by_key[h0]
            if len(diff_sids) != 3 or diff_sids[0] != sid:
                raise RuntimeError(f"TOKYO sid {sid}: unexpected difficulty structs {diff_sids}")

            charts: list[ChartSlotInfo] = []
            mch_stream = (0, 0, 0)
            for dsid, diff in zip(diff_sids, "NHA"):
                doff = 0x056B20 + dsid * 104
                stars = struct.unpack_from("<i", exe, doff + 0x0C)[0]
                for p_idx, side in enumerate(("1P", "2P")):
                    mch_id, ks_hdr, ks_body, unk1, unk2, unk3, ch_idx, _grv = (
                        struct.unpack_from("<3i2H3i", exe, doff + 0x28 + p_idx * 28)
                    )
                    if diff == "N" and p_idx == 0 and 0 <= mch_id < len(mch_table):
                        mch_stream = mch_table[mch_id]
                    charts.append(
                        ChartSlotInfo(
                            label=f"{side}_{diff}",
                            mch_id=mch_id,
                            ks_hdr_idx=ks_hdr,
                            ks_body_idx=ks_body,
                            chart_idx=ch_idx,
                            stars=stars,
                            unk1=unk1,
                            unk2=unk2,
                            unk3=unk3,
                        )
                    )

            genre, title, artist = TOKYO_TITLES_BY_SID.get(
                sid, ("TOKYO", f"TOKYO_SID_{sid:02d}", "Yasuharu Konishi")
            )
            songs.append(
                SongEntryInfo(
                    disc_id="sound_of_tokyo",
                    disc_title="beatmania THE SOUND OF TOKYO",
                    ui_index=sid - 4,
                    sid=sid,
                    genre=genre,
                    title=title,
                    artist=artist,
                    bpm=bpm,
                    bga_indices=bga_indices,
                    charts=charts,
                    mch_stream=mch_stream,
                    bmdata_toc_sector=0,
                )
            )
    return songs, len([m for m in mch_table if m[2] > 0])


# Official CS tracklist of beatmania featuring DREAMS COME TRUE (SLPM-86551 / 86597) by struct snum (21..33)
DCT_TITLES_BY_SNUM: dict[int, tuple[str, str, str]] = {
    21: ("J-POP", "SNOW DANCE", "DREAMS COME TRUE"),
    22: ("J-POP", "Asa ga Mata Kuru", "DREAMS COME TRUE"),
    23: ("J-POP", "Egao no Yukue", "DREAMS COME TRUE"),
    24: ("J-POP", "go on, baby!", "DREAMS COME TRUE"),
    25: ("REMIX", "SONG OF JOY -KING CRAB MIX-", "DREAMS COME TRUE / Masato Nakamura"),
    26: ("J-POP", "LAT.43 N ~forty-three degrees north latitude~", "DREAMS COME TRUE"),
    27: ("J-POP", "Ureshii! Tanoshii! Daisuki!", "DREAMS COME TRUE"),
    28: ("J-POP", "Anata ni Aitakute", "DREAMS COME TRUE"),
    29: ("J-POP", "Sayonara wo Matteru", "DREAMS COME TRUE"),
    30: ("J-POP", "Kessen wa Kinyoubi", "DREAMS COME TRUE"),
    31: ("REMIX", "NANTE KOI SHITANDARO -KING CRAFTY MIX-", "DREAMS COME TRUE / Masato Nakamura"),
    32: ("KONAMI REMIX", "SNOW DANCE (Balearic Togs Konami Remix)", "DREAMS COME TRUE / KONAMI"),
    33: ("REMIX", "AHAHA -KING CRAB MIX-", "DREAMS COME TRUE / Masato Nakamura"),
}

# Hidden ANOTHER structs in BEST HITS (SLPM-865.96) mapped (another_sid -> base_sid)
BEST_HITS_ANOTHER_MAP: dict[int, int] = {
    19: 18,  # OVERBLAST!!
    25: 24,  # BRAND NEW WORLD
    28: 27,  # Miracle Moon -L.E.D.LIGHT STYLE MIX-
    39: 38,  # HELL SCAPER
    41: 40,  # GENOM SCREAMS
    47: 46,  # Luv to me(english version)
    48: 20,  # DO IT ALL NIGHT
    50: 49,  # 20.november (HARD HOUSE)
    52: 51,  # LOGICAL DASH
    54: 53,  # THE EARTH LIGHT
    56: 55,  # deep in you
}


def extract_best_hits(bin_path: Path) -> tuple[list[SongEntryInfo], int]:
    """Extract all 46 UI songs + 11 hidden ANOTHER charts from BEST HITS (SLPM_865.96)."""
    songs: list[SongEntryInfo] = []
    with PsxBinImage(str(bin_path)) as img:
        files = {e.name: e for e in img.list_files()}
        exe = img.read_file_form1(files["SLPM_865.96"])
        bmf = files["BMDATA.PAK"]

        mch_table: list[tuple[int, int, int]] = []
        for i in range(65):
            ch, start, length, _fnum, _flag = struct.unpack_from(
                "<5I", exe, 0x05EF3C + i * 20
            )
            mch_table.append((ch, start, length))

        # Parse all 58 62B structs (0x05CF4E)
        structs: list[tuple[int, ...]] = [
            struct.unpack_from("<31h", exe, 0x05CF4E + s * 62) for s in range(58)
        ]
        another_by_base: dict[int, int] = {v: k for k, v in BEST_HITS_ANOTHER_MAP.items()}

        ui_cnt = struct.unpack_from("<H", exe, 0x05DD90)[0]
        seen_sids: set[int] = set()
        for i in range(ui_cnt):
            u_off = 0x05DD92 + i * 98
            sid, _u2 = struct.unpack_from("<2H", exe, u_off)
            genre, title, artist = _clean_multiline(exe[u_off + 4 : u_off + 94])
            u = structs[sid]
            bga_indices = [x for x in (u[0], u[1], u[2]) if x >= 0]

            m1, kh1, kb1, u1a, u1b, ch1, _g1, st1, _bm1 = u[8:17]
            m2, kh2, kb2, u2a, u2b, ch2, _g2, st2, _bm2 = u[17:26]
            mch_stream = mch_table[m1] if 0 <= m1 < len(mch_table) else (0, 0, 0)
            bpm = _read_chart_bpm(img, bmf.lba, 0, ch1)
            charts: list[ChartSlotInfo] = [
                ChartSlotInfo("1P_N", m1, kh1, kb1, ch1, stars=st1, unk1=u1a, unk2=u1b),
                ChartSlotInfo("2P_N", m2, kh2, kb2, ch2, stars=st2, unk1=u2a, unk2=u2b),
            ]
            # Attach hidden ANOTHER charts once per base sid
            if sid in another_by_base and sid not in seen_sids:
                seen_sids.add(sid)
                ua = structs[another_by_base[sid]]
                am1, akh1, akb1, au1a, au1b, ach1, _ag1, ast1, _abm1 = ua[8:17]
                am2, akh2, akb2, au2a, au2b, ach2, _ag2, ast2, _abm2 = ua[17:26]
                charts.append(
                    ChartSlotInfo("1P_A", am1, akh1, akb1, ach1, stars=ast1, unk1=au1a, unk2=au1b)
                )
                charts.append(
                    ChartSlotInfo("2P_A", am2, akh2, akb2, ach2, stars=ast2, unk1=au2a, unk2=au2b)
                )

            songs.append(
                SongEntryInfo(
                    disc_id="best_hits",
                    disc_title="beatmania BEST HITS",
                    ui_index=i,
                    sid=sid,
                    genre=genre,
                    title=title,
                    artist=artist,
                    bpm=bpm,
                    bga_indices=bga_indices,
                    charts=charts,
                    mch_stream=mch_stream,
                    bmdata_toc_sector=0,
                )
            )
    return songs, len([m for m in mch_table if m[2] > 0])


def extract_dreams_come_true(bin_path: Path) -> tuple[list[SongEntryInfo], int]:
    """Extract all 13 playable songs (Normal + Hard) from featuring DREAMS COME TRUE."""
    songs: list[SongEntryInfo] = []
    with PsxBinImage(str(bin_path)) as img:
        files = {e.name: e for e in img.list_files()}
        exe = img.read_file_form1(files["SLPM_865.97"])
        bmf = files["BMDATA.PAK"]

        mch_table: list[tuple[int, int, int]] = []
        for i in range(21):
            ch, start, length, _fnum, _flag = struct.unpack_from(
                "<5I", exe, 0x05AE9C + i * 20
            )
            mch_table.append((ch, start, length))

        # 13 paired entries (even=Normal, odd=Hard) at dct[04..29] (0x05A53C, stride 80B)
        for k in range(13):
            off_n = 0x05A53C + (4 + k * 2) * 80
            off_h = 0x05A53C + (5 + k * 2) * 80
            _, _, b0, b1, b2, st_n_raw, snum, _ = struct.unpack_from("<2I3i3I", exe, off_n)
            _, _, _, _, _, st_h_raw, _, _ = struct.unpack_from("<2I3i3I", exe, off_h)
            bga_indices = [x for x in (b0, b1, b2) if x >= 0]

            charts: list[ChartSlotInfo] = []
            mch_stream = (0, 0, 0)
            for off_row, suffix, st_val in (
                (off_n, "N", st_n_raw & 0xFFFF),
                (off_h, "H", st_h_raw & 0xFFFF),
            ):
                for p_idx, p_pre in enumerate(("1P", "2P")):
                    m_id, kh, kb, u1, u2, ch_idx, _grv = struct.unpack_from(
                        "<3i2H2i", exe, off_row + 0x20 + p_idx * 24
                    )
                    if not charts and 0 <= m_id < len(mch_table):
                        mch_stream = mch_table[m_id]
                    charts.append(
                        ChartSlotInfo(
                            label=f"{p_pre}_{suffix}",
                            mch_id=m_id,
                            ks_hdr_idx=kh,
                            ks_body_idx=kb,
                            chart_idx=ch_idx,
                            stars=st_val,
                            unk1=u1,
                            unk2=u2,
                        )
                    )

            bpm = _read_chart_bpm(img, bmf.lba, 0, charts[0].chart_idx)
            genre, title, artist = DCT_TITLES_BY_SNUM[snum]
            songs.append(
                SongEntryInfo(
                    disc_id="dreams_come_true",
                    disc_title="beatmania featuring DREAMS COME TRUE",
                    ui_index=k,
                    sid=snum,
                    genre=genre,
                    title=title,
                    artist=artist,
                    bpm=bpm,
                    bga_indices=bga_indices,
                    charts=charts,
                    mch_stream=mch_stream,
                    bmdata_toc_sector=0,
                )
            )
    return songs, len([m for m in mch_table if m[2] > 0])


def extract_6th_core(bin_path: Path) -> tuple[list[SongEntryInfo], int]:
    """Extract all 62 songs from 6thMIX + CORE REMIX (SLPM_870.12)."""
    songs: list[SongEntryInfo] = []
    with PsxBinImage(str(bin_path)) as img:
        files = {e.name: e for e in img.list_files()}
        exe = img.read_file_form1(files["SLPM_870.12"])
        t_addr = 0x80010000

        def read_cstr(ptr: int) -> str:
            if not (t_addr <= ptr < t_addr + len(exe) - 0x800):
                return ""
            off = (ptr - t_addr) + 0x800
            end = exe.find(b"\x00", off)
            return exe[off:end].decode("ascii", errors="replace").replace("\n", " ")

        mch_table: list[tuple[int, int, int]] = []
        for i in range(94):
            ch, start, length, _fnum, _flag = struct.unpack_from(
                "<5I", exe, 0x06ACAC + i * 20
            )
            mch_table.append((ch, start, length))

        slot_labels = ("1P_N", "1P_H", "1P_A", "2P_N", "2P_H", "2P_A")
        for i in range(62):
            off = 0x068704 + i * 136
            b0, b1, b2 = struct.unpack_from("<3i", exe, off + 0x00)
            title_ptr = struct.unpack_from("<I", exe, off + 0x10)[0]
            genre_ptr = struct.unpack_from("<I", exe, off + 0x18)[0]
            bpm = struct.unpack_from("<H", exe, off + 0x1E)[0]
            sid = struct.unpack_from("<H", exe, off + 0x20)[0]
            s_n, s_h, s_a = struct.unpack_from("<3B", exe, off + 0x22)
            bga_indices = [x for x in (b0, b1, b2) if x >= 0]

            charts: list[ChartSlotInfo] = []
            mch_stream = (0, 0, 0)
            for s_idx, s_lbl in enumerate(slot_labels):
                sl_off = off + 0x32 + s_idx * 14
                mch_id, ks_hdr, ks_body, unk1, unk2, unk3, ch_idx = (
                    struct.unpack_from("<7H", exe, sl_off)
                )
                if mch_id == 0xFFFF or ch_idx == 0xFFFF:
                    continue
                st = (s_n, s_h, s_a)[s_idx % 3]
                if not charts and 0 <= mch_id < len(mch_table):
                    mch_stream = mch_table[mch_id]
                charts.append(
                    ChartSlotInfo(
                        label=s_lbl,
                        mch_id=mch_id,
                        ks_hdr_idx=ks_hdr,
                        ks_body_idx=ks_body,
                        chart_idx=ch_idx,
                        stars=st,
                        unk1=unk1,
                        unk2=unk2,
                        unk3=unk3,
                    )
                )

            songs.append(
                SongEntryInfo(
                    disc_id="6th_core",
                    disc_title="beatmania 6thMIX + CORE REMIX",
                    ui_index=i,
                    sid=sid,
                    genre=read_cstr(genre_ptr),
                    title=read_cstr(title_ptr),
                    artist="(Graphic Banner via sid)",
                    bpm=bpm,
                    bga_indices=bga_indices,
                    charts=charts,
                    mch_stream=mch_stream,
                    bmdata_toc_sector=0,
                )
            )
    return songs, len([m for m in mch_table if m[2] > 0])


@dataclass
class HiddenChartInfo:
    """A playable 92B struct that the UI list never shows (docs/hidden_another_brother_plan.md)."""

    disc_id: str
    struct_idx: int
    base_sid: int  # UI sid whose struct shares the same BGA0 index
    kind: str  # "low" (easier NORMAL chart) or "another" (hidden ANOTHER / KCET ANOTHER / BROTHER)
    stars: int
    bga_indices: list[int]
    charts: list[ChartSlotInfo]  # labels "1P_N"/"2P_N" as stored in the struct


# 5thMIX: st[69..99] = low-difficulty charts, st[40..42, 45..46, 58..68] = hidden ANOTHER group
FIFTH_HIDDEN_LOW = tuple(range(69, 100))
FIFTH_HIDDEN_ANOTHER = (40, 41, 42, 45, 46) + tuple(range(58, 69))
# ClubMIX: st[66..70] = hidden ANOTHER for GAME / 321 STARS / DA MUZIK / TAIYO NI HOERO / VENUS
CLUB_HIDDEN_ANOTHER = tuple(range(66, 71))


def extract_hidden_92b(bin_path: Path, disc_id: str) -> list[HiddenChartInfo]:
    """Extract UI-invisible playable structs of 5thMIX / ClubMIX `APPEND.EXE`."""
    if disc_id == "5thmix":
        base, ui_off, is_club = 0x05E8C4, 0x060D74, False
        plan = [(i, "low") for i in FIFTH_HIDDEN_LOW] + [(i, "another") for i in FIFTH_HIDDEN_ANOTHER]
    elif disc_id == "clubmix":
        base, ui_off, is_club = 0x05B964, 0x05D738, True
        plan = [(i, "another") for i in CLUB_HIDDEN_ANOTHER]
    else:
        raise ValueError(disc_id)
    with PsxBinImage(str(bin_path)) as img:
        files = {e.name: e for e in img.list_files()}
        out = decompress_append_exe(img.read_file_form1(files["APPEND.EXE"]), disc_id)

    def bga_of(st: int) -> list[int]:
        off = base + st * 92 + (0x14 if is_club else 0x08)
        _flag, b0, b1, b2 = struct.unpack_from("<4i", out, off)
        return [x for x in (b0, b1, b2) if x >= 0]

    ui_sids = []
    n_ui = struct.unpack_from("<H", out, ui_off)[0]
    for i in range(n_ui):
        ui_sids.append(struct.unpack_from("<H", out, ui_off + 2 + i * 142)[0])
    base_by_bga0 = {}
    for sid in ui_sids:
        b = bga_of(sid)
        if b:
            base_by_bga0.setdefault(b[0], sid)

    result: list[HiddenChartInfo] = []
    for st, kind in plan:
        if st in ui_sids:
            raise RuntimeError(f"{disc_id} st[{st}] is UI-visible, not hidden")
        bga = bga_of(st)
        base_sid = base_by_bga0.get(bga[0]) if bga else None
        if base_sid is None:
            raise RuntimeError(f"{disc_id} st[{st}] has no UI base song with BGA0 {bga}")
        s_off = base + st * 92
        charts: list[ChartSlotInfo] = []
        if is_club:
            stars = struct.unpack_from("<i", out, s_off + 0x28)[0]
            for p_idx, lbl in enumerate(("1P_N", "2P_N")):
                mch_id, ks_hdr, ks_body, unk1, unk2, ch_idx, _g = struct.unpack_from(
                    "<3i2H2i", out, s_off + 0x2C + p_idx * 24
                )
                charts.append(ChartSlotInfo(lbl, mch_id, ks_hdr, ks_body, ch_idx, stars, unk1, unk2, 0))
        else:
            unk3 = struct.unpack_from("<H", out, s_off + 0x20)[0]
            stars = 0
            for p_idx, lbl in enumerate(("1P_N", "2P_N")):
                mch_id, ks_hdr, ks_body, unk1, unk2, ch_idx, _g, st_v, _g2 = struct.unpack_from(
                    "<3i2H1i2H1i", out, s_off + 0x24 + p_idx * 28
                )
                stars = stars or st_v
                charts.append(ChartSlotInfo(lbl, mch_id, ks_hdr, ks_body, ch_idx, st_v, unk1, unk2, unk3))
        result.append(HiddenChartInfo(disc_id, st, base_sid, kind, stars, bga, charts))
    return result


def normalize_song_key(title: str, genre: str) -> str:
    """Normalize a song title for cross-disc deduplication checks."""
    s = title.lower()
    s = s.replace("`", "'").replace("~", "-").replace(".", " ")
    s = re.sub(r"\([12]p\)", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def main() -> int:
    src = DEFAULT_SOURCE_DIR
    all_disc_results: list[tuple[str, str, list[SongEntryInfo], int]] = []

    early_specs = [
        ("beatmania.bin", "2ndmix", "beatmania (Arcade Disc / 2ndMIX)"),
        ("YebisuMIX.bin", "yebisumix", "beatmania (Append Disc / YebisuMIX)"),
        ("3rdMIX.bin", "3rdmix", "beatmania APPEND 3rdMIX"),
        ("GOTTAMIX.BIN", "gottamix", "beatmania APPEND GOTTAMIX"),
    ]
    for fname, did, dtitle in early_specs:
        songs, n_mch = extract_early_gen(disc_path(src, fname), did, dtitle)
        all_disc_results.append((did, dtitle, songs, n_mch))

    songs4, mch4 = extract_4thmix(disc_path(src, "4thMIX.bin"))
    all_disc_results.append(("4thmix", "beatmania APPEND 4thMIX", songs4, mch4))

    mid92_specs = [
        ("5thMIX.bin", "5thmix", "beatmania APPEND 5thMIX", 0x05E8C4, 101, 0x060D74, 0x0628B0, 63, False),
        ("GOTTAMIX2.BIN", "gottamix2", "beatmania APPEND GOTTAMIX2 ~Going Global~", 0x05956C, 47, 0x05A650, 0x05C180, 71, False),
        ("ClubMIX.BIN", "clubmix", "beatmania APPEND ClubMIX", 0x05B964, 83, 0x05D738, 0x05F2F8, 66, True),
    ]
    for fname, did, dtitle, sbase, scnt, uoff, moff, mcnt, is_club in mid92_specs:
        songs, n_mch = extract_mid_92b(
            disc_path(src, fname), did, dtitle, sbase, scnt, uoff, moff, mcnt, is_club
        )
        all_disc_results.append((did, dtitle, songs, n_mch))

    songst, mcht = extract_tokyo(disc_path(src, "THE SOUND OF TOKYO.BIN"))
    all_disc_results.append(
        ("sound_of_tokyo", "beatmania THE SOUND OF TOKYO", songst, mcht)
    )

    songs_bh, mch_bh = extract_best_hits(disc_path(src, "BEST HITS.BIN"))
    all_disc_results.append(
        ("best_hits", "beatmania BEST HITS", songs_bh, mch_bh)
    )

    songs_dct, mch_dct = extract_dreams_come_true(disc_path(src, "featuring DREAMS COME TRUE.bin"))
    all_disc_results.append(
        ("dreams_come_true", "beatmania featuring DREAMS COME TRUE", songs_dct, mch_dct)
    )

    songs6, mch6 = extract_6th_core(disc_path(src, "6thMIX&CORE.bin"))
    all_disc_results.append(
        ("6th_core", "beatmania 6thMIX + CORE REMIX", songs6, mch6)
    )

    # Deduplication stats
    total_ui_entries = sum(len(s) for _, _, s, _ in all_disc_results)
    unique_by_title: dict[str, list[str]] = {}
    for did, _dtitle, songs, _ in all_disc_results:
        for sg in songs:
            key = normalize_song_key(sg.title, sg.genre)
            unique_by_title.setdefault(key, []).append(f"{did}[{sg.sid}]")

    lines: list[str] = [
        "# PS1 5-Key `beatmania` Complete Cross-Series Song & Asset Catalog",
        "",
        "## 1. Summary across All 12 Local Discs (Complete PS1 Series)",
        "",
        "| Disc ID | Title | Song UI Entries | Active `MCHDATA` Streams | Metadata Source | `BMDATA` TOC Sector |",
        "|---|---|---:|---:|---|---:|",
    ]
    for did, dtitle, songs, n_mch in all_disc_results:
        src_desc = (
            "`SYSDATA.PAK[0]` (`9,388B`)"
            if did in ("2ndmix", "yebisumix", "3rdmix", "gottamix")
            else "`APPEND.EXE` (LZSS/XOR)"
            if did in ("4thmix", "5thmix", "gottamix2", "clubmix")
            else "`SLPM_865.96` (`0x05CF4E`)"
            if did == "best_hits"
            else "`SLPM_865.97` (`0x05A53C`)"
            if did == "dreams_come_true"
            else "`SLPM_867.69` (`0x056B20`)"
            if did == "sound_of_tokyo"
            else "`SLPM_870.12` (`0x068714`)"
        )
        toc_sec = songs[0].bmdata_toc_sector if songs else 0
        lines.append(
            f"| `{did}` | {dtitle} | **{len(songs)}** | {n_mch} | {src_desc} | `{toc_sec}` |"
        )
    lines.extend(
        [
            "",
            f"- **Total Song Select Entries (All 12 Discs)**: **{total_ui_entries}**",
            f"- **Unique Normalized Song Titles (All 12 Discs)**: **{len(unique_by_title)}**",
            "",
        ]
    )

    for did, dtitle, songs, n_mch in all_disc_results:
        lines.extend(
            [
                f"## 2.{all_disc_results.index((did, dtitle, songs, n_mch)) + 1} `{did}` — {dtitle} ({len(songs)} entries)",
                "",
                "| # | `sid` | Genre | Title | Artist | BPM | Charts (`label:chart/ks_hdr/ks_body/mch`) | BGA Indices | `MCH` (`ch, start_q, len_q`) |",
                "|---:|---:|---|---|---|---:|---|---|---|",
            ]
        )
        for sg in songs:
            ch_str = ", ".join(
                f"`{c.label}:{c.chart_idx}/{c.ks_hdr_idx}/{c.ks_body_idx}/{c.mch_id}`"
                for c in sg.charts
            )
            bga_str = ", ".join(str(b) for b in sg.bga_indices) or "-"
            m_ch, m_st, m_ln = sg.mch_stream
            lines.append(
                f"| {sg.ui_index:02d} | `{sg.sid}` | {sg.genre} | **{sg.title}** | {sg.artist} | {sg.bpm} | {ch_str} | `{bga_str}` | `ch={m_ch}, {m_st}, {m_ln}` |"
            )
        lines.append("")

    lines.extend(
        [
            "## 3. UI-hidden playable structs (`5thMIX` / `ClubMIX`)",
            "",
            "See [hidden_another_brother_plan.md](./hidden_another_brother_plan.md). "
            "`base_sid` = UI song sharing the same BGA0.",
            "",
            "| Disc | `st[]` | Kind | `base_sid` | ★ | Charts (`label:chart/ks_hdr/ks_body/mch`) |",
            "|---|---:|---|---:|---:|---|",
        ]
    )
    for did, fname in (("5thmix", "5thMIX.bin"), ("clubmix", "ClubMIX.BIN")):
        for h in extract_hidden_92b(disc_path(src, fname), did):
            ch_str = ", ".join(
                f"`{c.label}:{c.chart_idx}/{c.ks_hdr_idx}/{c.ks_body_idx}/{c.mch_id}`" for c in h.charts
            )
            lines.append(f"| `{did}` | {h.struct_idx} | {h.kind} | {h.base_sid} | {h.stars} | {ch_str} |")
    lines.append("")

    DEFAULT_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(
        f"Wrote {DEFAULT_REPORT_PATH} ({total_ui_entries} total entries, {len(unique_by_title)} unique titles)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
