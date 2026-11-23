#!/usr/bin/env python3
"""
Clean-room Konami PS1 LZSS Decompressor & APPEND.EXE Unscrambler.

Supports:
- Standard Konami PS1 LZSS stream decompression (used in SYS6TH.PAK[96,99],
  SYSREADY.PAK[34,37], and APPEND.EXE across 3rdMIX..ClubMIX).
- Stage-2 XOR unscrambling + LZSS decompression for mid-generation APPEND.EXE
  (4thMIX, 5thMIX, GOTTAMIX2, ClubMIX).
"""

from __future__ import annotations
import struct


def konami_lzss_decompress(src: bytes, pos: int = 0) -> bytes:
    """
    Decompress a Konami PS1 LZSS stream starting at `pos` in `src`.
    Stops cleanly at the 0xFF end-of-stream marker (when flag bit == 0).
    """
    out = bytearray()
    flags = 0
    n = len(src)
    while pos < n:
        flags >>= 1
        if (flags & 0x100) == 0:
            if pos >= n:
                break
            flags = src[pos] | 0xFF00
            pos += 1
        bit = flags & 1
        if pos >= n:
            break
        b = src[pos]
        pos += 1
        if (b >> 7) == bit:
            out.append(b)
        elif bit == 1:
            if b & 0x40:
                b2 = src[pos]
                pos += 1
                length = 4
                dist = (((b & 0x3F) << 8) | b2) + 1
            else:
                b2 = src[pos]
                b3 = src[pos + 1]
                pos += 2
                dist = (((b & 0x3F) << 8) | b2) + 1
                length = b3 + 5
            start = len(out) - dist
            for i in range(length):
                out.append(out[start + i])
        else:
            if b & 0x40:
                if b == 0xFF:
                    break
                b2 = src[pos]
                pos += 1
                length = (b & 7) + 5
                dist = (((b & 0x38) << 5) | b2) + 1
            else:
                b2 = src[pos]
                pos += 1
                length = 3
                dist = (((b & 0x3F) << 8) | b2) + 1
            start = len(out) - dist
            for i in range(length):
                out.append(out[start + i])
    return bytes(out)


BGA0_READ_CHUNK = 0x18000


def _bga0_lzss_run(buf: bytes, pos: int, out: bytearray) -> int:
    """Mirror of the SLPM_870.12 BGA0 decompressor 0x8004E8F4 (stops at the 0xFF terminator)."""
    flags = 0
    while True:
        flags >>= 1
        if not (flags & 0x100):
            flags = buf[pos] | 0xFF00
            pos += 1
        b = buf[pos]
        if not (flags & 1):
            out.append(b)
            pos += 1
            continue
        if not (b & 0x80):
            dist = buf[pos + 1] | ((b & 3) << 8)
            pos += 2
            n = (b >> 2) + 3
        elif not (b & 0x40):
            pos += 1
            dist = (b & 0xF) + 1
            n = (b >> 4) - 6
        else:
            pos += 1
            if b == 0xFF:
                return pos
            n = b - 184
            out.extend(buf[pos : pos + n])
            pos += n
            continue
        for _ in range(n):
            out.append(out[-dist])


def bga0_unpacked_size(raw: bytes) -> int:
    """Real number of bytes the 6th BGA0 loader (0x80053C64) writes into its heap buffer.

    Header u32[0] = compressed size, u32[1] = CLUT count, u32[6] = the "unpacked" size the
    header claims. Legacy discs under-report u32[6] by up to ~23 KB, so the real output must
    be measured. Data starts after the 4 KB header + CLUT block and is decoded per 0x18000 chunk.
    """
    h0, h1 = struct.unpack_from("<2I", raw, 0)
    clut = (((h1 - 1) >> 2) + 1) << 11
    data = raw[4096 + clut :]
    out = bytearray()
    for k in range((h0 - 1) // BGA0_READ_CHUNK + 1):
        _bga0_lzss_run(bytes(data[k * BGA0_READ_CHUNK :]) + b"\xff" * 8, 0, out)
    return len(out)


def decompress_append_exe(ap_bytes: bytes, disc_key: str = "") -> bytes:
    """
    Unscramble (if mid-gen) and LZSS-decompress an APPEND.EXE file into its
    runtime RAM image loaded at 0x80010000.
    """
    # Early-gen APPEND.EXE (plain LZSS after stub loader)
    # 3rdMIX: payload at 0x3610 (preceded by 128-byte header at 0x3590)
    # GOTTAMIX: payload at 0xA73C (preceded by 128-byte header at 0xA6BC)
    hdr_idx = ap_bytes.find(b"\x00\x00\x00\x00\x00\x00\x01\x80", 0x8000)
    if hdr_idx < 0:
        hdr_idx = ap_bytes.find(b"\x00\x00\x00\x00\x00\x00\x01\x80", 0x3000)
    if hdr_idx < 0:
        raise ValueError("Could not find inner PS-X EXE header in APPEND.EXE")
    hdr_off = hdr_idx - 4
    t_size = struct.unpack_from("<I", ap_bytes, hdr_off + 0x0C)[0]
    pay_off = hdr_off + 0x80

    # Try plain LZSS first (3rdMIX at 0x3610, GOTTAMIX at 0xA73C)
    try:
        dec = konami_lzss_decompress(ap_bytes, pay_off)
        if len(dec) == t_size:
            return dec
    except IndexError:
        pass

    # Mid-gen XOR-scrambled prefix:
    w0, w1 = struct.unpack_from("<2I", ap_bytes, pay_off)
    s3 = w0 ^ 0x48434D00
    s2 = w1 ^ 0x41544144

    # Match exact decompressed t_size from inner PS-X EXE header:
    for cut in (0x1788, 0x1E98, 0x1800):
        buf = bytearray(ap_bytes[pay_off:])
        for off in range(0, min(cut, len(buf) - 7), 8):
            a, b = struct.unpack_from("<2I", buf, off)
            struct.pack_into("<2I", buf, off, a ^ s3, b ^ s2)
        try:
            dec = konami_lzss_decompress(bytes(buf), 0)
            if len(dec) == t_size:
                return dec
        except IndexError:
            continue

    raise ValueError(f"Failed to unscramble APPEND.EXE for {disc_key}")
