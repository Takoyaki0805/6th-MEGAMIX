#!/usr/bin/env python3
"""Phase 4 MOD: SELECT BGM -- play another mix's music-select loop on the select screen.

The select screen BGM is not an XA stream: the select init (0x8001E74C) loads the SPU bank
SYS6TH[64] (definitions, "ks_hdr" layout) + SYS6TH[65] (samples, "ks_body" layout) through
0x8004EC24(hdr, body) and starts it with SE 133 (0x8005B350) -- record 5 of the bank, a looping
sample. The same bank holds the select screen SEs (131.. 141). SYS6TH[84]/[85] is the CORE REMIX
select bank (0x800462FC picks it by mode).

Every legacy mix stores its select loop the same way (record 5 = id 133 of its select bank):
  2nd / Yebisu / 3rd / GOTTAMIX  SYSDATA[28]/[29]            (TOC at sector 0)
  4th / 5th                      SYSDATA (TOC at sector 1500) [19]/[20]
  BEST HITS / GOTTAMIX2          SYSDATA (TOC at sector 1500) [19]/[20] of GOTTAMIX2
  ClubMIX                        SYSDATA (TOC at sector 1500) [15]/[16]
  DREAMS COME TRUE               SYSDCT[22]/[23]
  THE SOUND OF TOKYO             SYSREADY[16]/[17] (stereo: two descriptors)

For each choice a hybrid bank = 6th's select bank with the legacy loop sample(s) appended as new
sample ids and record 5 replaced by the legacy record (descriptors copied with their own pitch /
envelope / pan; only the sample ids are remapped), so the 6th SEs stay. The hybrids are appended to
SYS6TH.PAK (entries 101..).

Bank layouts (all little-endian unless noted):
  hdr : [256 B volume table (2nd-era: absent)][128 records x 16 B: u8 flags, u8 count, u16 loop,
        i32 offs[3]][descriptors: 4 B words, byte 3 = command (0xD2 = sample id), 0xFF ends]
  body: [BE u32 table dst, BE u32 table size][8 B][table: 16 B per sample, u32 SPU address + 12 B]
        [BE u32 SPU address, BE u32 data size][8 B][SPU ADPCM data]
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from psx_iso import PsxBinImage

FORM1 = 2048
BANK_LOAD = 0x8004EC24       # (hdr idx, body idx) -> loads an SPU bank from SYS6TH
VOICE_CMD = 0x8005BB6C       # a0 = -4: key off every voice and clear the channel state
SE = 0x8005B350
BGM_SE = 133                 # record 5
BGM_REC = BGM_SE - 128
SELECT_BANK = 64             # SYS6TH[64]/[65]
CORE_BANK = 84               # SYS6TH[84]/[85]
BANK_CALLS = (0x8001E74C, 0x8003AF3C, 0x800462FC, 0x80046340, 0x800463C0, 0x80052C2C)


@dataclass(frozen=True)
class BgmSource:
    label: str
    disc_id: str | None      # None = 6th_core (the base disc)
    pak: str                 # system PAK name prefix
    toc_sector: int
    hdr: int                 # body = hdr + 1


# Value 0 = AUTO (vanilla bank choice), 1 = 6th select bank as is; the rest become hybrids.
SOURCES = [
    BgmSource("6th", None, "SYS6TH", 0, SELECT_BANK),
    BgmSource("CORE", None, "SYS6TH", 0, CORE_BANK),
    BgmSource("2ndMIX", "2ndmix", "SYSDATA", 0, 28),
    BgmSource("4thMIX", "4thmix", "SYSDATA", 1500, 19),
    BgmSource("BEST HITS", "gottamix2", "SYSDATA", 1500, 19),
    BgmSource("ClubMIX", "clubmix", "SYSDATA", 1500, 15),
    BgmSource("DCT", "dreams_come_true", "SYSDCT", 0, 22),
    BgmSource("TOKYO", "sound_of_tokyo", "SYSREADY", 0, 16),
]
VALUES = ["AUTO", *(s.label for s in SOURCES)]


def read_pak(img: PsxBinImage, prefix: str, toc_sector: int = 0) -> list[bytes]:
    e = [x for x in img.list_files() if x.name.upper().startswith(prefix)][0]
    raw = img.read_file_form1(e)
    t = raw[toc_sector * FORM1:]
    n = struct.unpack_from("<I", t, 4)[0]
    out = []
    for i in range(n):
        so, sz = struct.unpack_from("<2I", t, (i + 1) * 8)
        out.append(t[so * FORM1: so * FORM1 + sz])
    return out


def _hdr_base(h: bytes) -> int:
    return 256 if len(set(h[:128])) == 1 and h[0] not in (0, 1, 0x10) else 0


def _record(h: bytes, r: int) -> tuple[int, int, list[list[bytes]]]:
    base = _hdr_base(h)
    s2 = base + 128 * 16
    fl, cnt, loop, *offs = struct.unpack_from("<BBHiii", h, base + r * 16)
    descs = []
    for off in offs[:cnt]:
        p, d = s2 + off, []
        while True:
            w = h[p:p + 4]
            if len(w) < 4:
                raise ValueError(f"record {r}: descriptor at +{off} has no end marker")
            d.append(w)
            p += 4
            if w[3] == 0xFF:
                break
        descs.append(d)
    return fl, loop, descs


def _body(b: bytes) -> tuple[int, list[bytes], int, bytes]:
    dst, tsz = struct.unpack_from(">2I", b, 0)
    rows = [b[o:o + 16] for o in range(0x10, 0x10 + tsz, 0x10)]
    spu, size = struct.unpack_from(">2I", b, 0x10 + tsz)
    data = b[0x20 + tsz: 0x20 + tsz + size]
    if len(data) != size or 0x20 + tsz + size != len(b):
        raise ValueError(f"bank body: {len(b)} B does not match table 0x{tsz:X} + data 0x{size:X}")
    return dst, rows, spu, data


def _sample(b: bytes, sid: int) -> tuple[bytes, bytes]:
    """(row tail 12 B, ADPCM bytes) of sample id `sid` in a body."""
    dst, rows, spu, data = _body(b)
    i = sid - (0x80 + (dst - 0x800) // 16)
    addrs = [struct.unpack_from("<I", r, 0)[0] for r in rows]
    a = addrs[i]
    nxt = min([x for x in addrs if x > a], default=spu + len(data))
    return rows[i][4:], data[a - spu: nxt - spu]


def hybrid_bank(base_hdr: bytes, base_body: bytes, src_hdr: bytes, src_body: bytes) -> tuple[bytes, bytes]:
    """6th select bank with record 5 (SE 133) taken from the source bank, its samples appended."""
    fl, loop, descs = _record(src_hdr, BGM_REC)
    used = []
    for d in descs:
        for w in d:
            if w[3] == 0xD2 and w[2] >= 0x80 and w[2] not in used:
                used.append(w[2])
    dst, rows, spu, data = _body(base_body)
    first_new = 0x80 + (dst - 0x800) // 16 + len(rows)
    remap, new_rows, new_data = {}, [], bytearray(data)
    for k, sid in enumerate(used):
        tail, smp = _sample(src_body, sid)
        if len(smp) % 16:
            raise ValueError(f"sample 0x{sid:02X}: {len(smp)} B is not ADPCM blocks")
        remap[sid] = first_new + k
        new_rows.append(struct.pack("<I", spu + len(new_data)) + tail)
        new_data += smp
    if first_new + len(used) > 0xFF:
        raise ValueError("sample ids overflow")
    rows += new_rows
    tsz = 16 * len(rows)
    body = (struct.pack(">2I", dst, tsz) + bytes(8) + b"".join(rows)
            + struct.pack(">2I", spu, len(new_data)) + bytes(8) + bytes(new_data))

    hdr = bytearray(base_hdr)
    base = _hdr_base(hdr)
    s2 = base + 128 * 16
    if len(hdr) % 4:
        hdr += bytes(4 - len(hdr) % 4)
    offs = []
    for d in descs:
        offs.append(len(hdr) - s2)
        for w in d:
            if w[3] == 0xD2 and w[2] in remap:
                w = w[:2] + bytes([remap[w[2]]]) + w[3:]
            hdr += w
    if len(offs) > 3:
        raise ValueError("record 5 has more than 3 descriptors")
    struct.pack_into("<BBHiii", hdr, base + BGM_REC * 16, fl, len(offs), loop, *(offs + [-1] * (3 - len(offs))))
    return bytes(hdr), body


def build_hybrids(base_img: PsxBinImage, disc_paths: dict[str, str]
                  ) -> tuple[list[bytes], list[int], list[str], list[str]]:
    """-> (new SYS6TH entries, hdr index per value (0 for AUTO), notes, values). Sources whose disc
    is not in `disc_paths` are left out of the values (a build from fewer source discs)."""
    sys6 = read_pak(base_img, "SYS6TH")
    n0 = len(sys6)
    entries, table, notes, values = [], [0], [], ["AUTO"]
    for s in SOURCES:
        if s.disc_id is not None and s.disc_id not in disc_paths:
            notes.append(f"{s.label}: {s.disc_id} not available -- left out")
            continue
        values.append(s.label)
        if s.disc_id is None and s.hdr == SELECT_BANK:
            table.append(SELECT_BANK)
            notes.append(f"{s.label}: SYS6TH[{SELECT_BANK}] as is")
            continue
        if s.disc_id is None:
            src = sys6
        else:
            with PsxBinImage(disc_paths[s.disc_id]) as img:
                src = read_pak(img, s.pak, s.toc_sector)
        h, b = hybrid_bank(sys6[SELECT_BANK], sys6[SELECT_BANK + 1], src[s.hdr], src[s.hdr + 1])
        idx = n0 + len(entries)
        entries += [h, b]
        table.append(idx)
        notes.append(f"{s.label}: {s.disc_id or '6th_core'} {s.pak}@{s.toc_sector}[{s.hdr}] -> SYS6TH[{idx}] "
                     f"(hdr {len(h)} B, body {len(b)} B)")
    return entries, table, notes, values


def append_pak(pak: bytes, entries: list[bytes]) -> bytes:
    """Append entries to a PAK (first TOC sector = [u32 first_sec, u32 count][(sec, size) ...])."""
    first, n = struct.unpack_from("<2I", pak, 0)
    if (n + len(entries) + 1) * 8 > first * FORM1:
        raise ValueError(f"PAK TOC ({n + len(entries)} entries) does not fit {first} sector(s)")
    out = bytearray(pak)
    if len(out) % FORM1:
        out += bytes(FORM1 - len(out) % FORM1)
    toc = bytearray(out[:first * FORM1])
    for k, e in enumerate(entries):
        sec = len(out) // FORM1
        struct.pack_into("<2I", toc, (n + k + 1) * 8, sec, len(e))
        out += e
        if len(out) % FORM1:
            out += bytes(FORM1 - len(out) % FORM1)
    struct.pack_into("<I", toc, 4, n + len(entries))
    out[:first * FORM1] = toc
    return bytes(out)


def build_select_bgm(p4, table: list[int]) -> dict:
    """SELECT BGM row (`p4.mod_setting['selbgm']`): every 0x8004EC24 call that loads the select bank
    (64 / CORE 84) loads the chosen bank instead; closing the MOD page with a new value stops all voices,
    reloads the bank and restarts SE 133. Must run after build_list_filter, before build_mod_menu."""
    st = p4.mod_setting["selbgm"]
    tbl = p4.ext.alloc(bytes(table), 4)
    sav = p4.ext.alloc(struct.pack("<4I", SELECT_BANK, 0, 0, 0), 4)  # last requested hdr, ra (reload), ra (chain)

    def bank(a):  # replaces `jal 0x8004EC24` (a0 hdr, a1 body already set by the caller)
        a.addiu("t0", "zero", SELECT_BANK)
        a.beq("a0", "t0", "sel"); a.addiu("t0", "zero", CORE_BANK)
        a.bne("a0", "t0", "orig"); a.nop()
        a.label("sel")
        a.la("t1", sav); a.sw("a0", 0, "t1")
        a.la("t0", st); a.lbu("t0", 0, "t0"); a.nop()
        a.beq("t0", "zero", "orig"); a.nop()
        a.slti("t1", "t0", len(table))
        a.beq("t1", "zero", "orig"); a.nop()
        a.la("t1", tbl); a.addu("t1", "t1", "t0"); a.lbu("a0", 0, "t1"); a.nop()
        a.addiu("a1", "a0", 1)
        a.label("orig")
        a.j(BANK_LOAD); a.nop()

    c_bank = p4._cave(bank)
    snap = p4.mod_snapshot + 2

    def reload(a):  # MOD page closed: SELECT BGM changed -> stop, reload, restart the loop
        a.la("t0", st); a.lbu("t1", 0, "t0"); a.la("t0", snap); a.lbu("t2", 0, "t0"); a.nop()
        a.bne("t1", "t2", "go"); a.nop()
        a.jr("ra"); a.nop()
        a.label("go")
        a.la("t5", sav); a.sw("ra", 4, "t5")
        a.jal(VOICE_CMD); a.addiu("a0", "zero", -4)
        a.la("t5", sav); a.lw("a0", 0, "t5"); a.nop()
        a.jal(c_bank); a.addiu("a1", "a0", 1)
        a.jal(SE); a.addiu("a0", "zero", BGM_SE)
        a.la("t5", sav); a.lw("ra", 4, "t5"); a.nop()
        a.jr("ra"); a.nop()

    c_reload = p4._cave(reload)
    prev = getattr(p4, "mod_on_close", None)

    def chain(a):
        a.la("t5", sav); a.sw("ra", 8, "t5")
        if prev:
            a.jal(prev); a.nop()
        a.jal(c_reload); a.nop()
        a.la("t5", sav); a.lw("ra", 8, "t5"); a.nop()
        a.jr("ra"); a.nop()

    p4.mod_on_close = p4._cave(chain)
    exe = p4.exe

    def word(ram):
        return struct.unpack_from("<I", exe, ram - 0x80010000 + 0x800)[0]

    jal = lambda t: 0x0C000000 | ((t >> 2) & 0x3FFFFFF)  # noqa: E731
    patches = []
    for ram in BANK_CALLS:
        if word(ram) != jal(BANK_LOAD):
            raise RuntimeError(f"select bgm: 0x{ram:08X} = 0x{word(ram):08X}, expected jal 0x{BANK_LOAD:08X}")
        patches.append((ram, jal(BANK_LOAD), jal(c_bank), "mod: SELECT BGM bank choice"))
    p4.patches += patches
    return {"mod_selbgm_bank": c_bank, "mod_selbgm_reload": c_reload}
