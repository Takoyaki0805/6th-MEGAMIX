"""ISO/IEC 10149 (Yellow Book / CD-ROM XA Mode 2 Form 1) EDC & ECC builder and verifier."""

from __future__ import annotations

import argparse
import struct
import sys

from psx_iso import (
    DATA_OFFSET,
    FORM1_DATA_SIZE,
    FORM2_DATA_SIZE,
    RAW_SECTOR_SIZE,
    SYNC_BYTES,
    PsxBinImage,
)

# Precompute EDC (CRC-32 reflected polynomial 0xD8018001) lookup table
_EDC_TABLE = []
for _i in range(256):
    _r = _i
    for _ in range(8):
        _r = (_r >> 1) ^ 0xD8018001 if (_r & 1) else (_r >> 1)
    _EDC_TABLE.append(_r)

# ECC (ECMA-130 Annex A): Reed-Solomon product code over GF(2^8), field polynomial x^8+x^4+x^3+x^2+1
# (0x11D), primitive element alpha = 2. Each P / Q codeword is n data bytes followed by two parity
# bytes; the parity checks are  sum(c_k) = 0  and  sum(c_k * alpha^(n+1-k)) = 0  (k = 0..n+1).
_GF_EXP = [0] * 255
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x = ((_x << 1) ^ 0x11D) if (_x & 0x80) else (_x << 1)


def _gf_mul(a: int, b: int) -> int:
    return 0 if a == 0 or b == 0 else _GF_EXP[(_GF_LOG[a] + _GF_LOG[b]) % 255]


def _gf_div(a: int, b: int) -> int:
    return 0 if a == 0 else _GF_EXP[(_GF_LOG[a] - _GF_LOG[b]) % 255]


def _parity_luts(n: int) -> tuple[list[list[int]], list[list[int]]]:
    """Per data position k (0..n-1), the products of a byte with the two parity coefficients.

    Solving the two checks for the parity bytes P0, P1 gives
      P0 = sum x_k * (alpha^(n+1-k) + 1) / (alpha + 1),   P1 = P0 + sum x_k."""
    denom = 2 ^ 1  # alpha + 1
    lut0, lut1 = [], []
    for k in range(n):
        c0 = _gf_div(_GF_EXP[(n + 1 - k) % 255] ^ 1, denom)
        c1 = c0 ^ 1
        lut0.append([_gf_mul(c0, v) for v in range(256)])
        lut1.append([_gf_mul(c1, v) for v in range(256)])
    return lut0, lut1


_P_LUT0, _P_LUT1 = _parity_luts(24)  # P: 86 codewords of 24 data bytes
_Q_LUT0, _Q_LUT1 = _parity_luts(43)  # Q: 52 codewords of 43 data bytes


def _to_bcd(val: int) -> int:
    return ((val // 10) << 4) | (val % 10)


def lba_to_msf_bytes(lba: int) -> bytes:
    """Convert LBA (0-based) to 3-byte BCD MSF (offset by +2 seconds = 150 sectors)."""
    total = lba + 150
    minutes = total // (75 * 60)
    seconds = (total // 75) % 60
    frames = total % 75
    return bytes((_to_bcd(minutes), _to_bcd(seconds), _to_bcd(frames)))


def compute_form1_edc(subheader8_plus_data2048: bytes) -> bytes:
    """Compute 4-byte little-endian Mode 2 Form 1 EDC over bytes 16..2071 (2056 bytes)."""
    if len(subheader8_plus_data2048) != 2056:
        raise ValueError(f"Expected 2056 bytes for Form 1 EDC, got {len(subheader8_plus_data2048)}")
    crc = 0
    tbl = _EDC_TABLE
    for b in subheader8_plus_data2048:
        crc = tbl[(crc ^ b) & 0xFF] ^ (crc >> 8)
    return struct.pack("<I", crc)


def compute_form2_edc(subheader8_plus_data2324: bytes) -> bytes:
    """Compute 4-byte little-endian Mode 2 Form 2 EDC over bytes 16..2347 (2332 bytes)."""
    if len(subheader8_plus_data2324) != 2332:
        raise ValueError(f"Expected 2332 bytes for Form 2 EDC, got {len(subheader8_plus_data2324)}")
    crc = 0
    tbl = _EDC_TABLE
    for b in subheader8_plus_data2324:
        crc = tbl[(crc ^ b) & 0xFF] ^ (crc >> 8)
    return struct.pack("<I", crc)


def compute_form1_ecc(sector: bytearray) -> None:
    """Populate 172-byte P-parity (2076..2247) and 104-byte Q-parity (2248..2351) in-place."""
    if len(sector) != RAW_SECTOR_SIZE:
        raise ValueError(f"Expected {RAW_SECTOR_SIZE}-byte sector")

    # Save MSF+Mode header (bytes 12..15) and temporarily zero them per Mode 2 Form 1 ECC spec
    saved_hdr = bytes(sector[12:16])
    sector[12:16] = b"\x00\x00\x00\x00"
    try:
        # P-parity: 43 pairs of columns (86 bytes per row), 24 rows
        p_base = 2076
        for j in range(86):
            p0 = 0
            p1 = 0
            idx = 12 + j
            for i in range(24):
                val = sector[idx]
                p0 ^= _P_LUT0[i][val]
                p1 ^= _P_LUT1[i][val]
                idx += 86
            sector[p_base + j] = p0
            sector[p_base + 86 + j] = p1

        # Q-parity: 26 diagonal sequences (52 byte-interleaved lanes), 43 steps each
        q_base = 2248
        # 26 words * 2 bytes = 52 byte lanes (LSB lane 0, MSB lane 1, etc.)
        for j in range(26):
            for byte_lane in range(2):
                q0 = 0
                q1 = 0
                for i in range(43):
                    # Element i of diagonal j in 26x43 word matrix:
                    # word index = ((i * 44) + (j * 43)) % (26 * 43) -> wait:
                    # Standard ECMA-130 Q layout:
                    # row = (i + ?) -> step in bytes is +88 per i, starting at j * 86, wrapping mod 2236 (26*86)
                    word_pos = ((j * 43) + (i * 44)) % (26 * 43)
                    val = sector[12 + word_pos * 2 + byte_lane]
                    q0 ^= _Q_LUT0[i][val]
                    q1 ^= _Q_LUT1[i][val]
                sector[q_base + j * 2 + byte_lane] = q0
                sector[q_base + 52 + j * 2 + byte_lane] = q1
    finally:
        sector[12:16] = saved_hdr


def build_form1_sector(lba: int, subheader_4: bytes, user_data_2048: bytes) -> bytes:
    """Build a complete 2352-byte Mode 2 Form 1 sector with valid MSF, EDC, and ECC."""
    if len(subheader_4) != 4:
        raise ValueError("subheader_4 must be 4 bytes")
    if len(user_data_2048) != FORM1_DATA_SIZE:
        raise ValueError("user_data_2048 must be 2048 bytes")

    sector = bytearray(RAW_SECTOR_SIZE)
    sector[0:12] = SYNC_BYTES
    sector[12:15] = lba_to_msf_bytes(lba)
    sector[15] = 0x02
    sector[16:20] = subheader_4
    sector[20:24] = subheader_4
    sector[DATA_OFFSET : DATA_OFFSET + FORM1_DATA_SIZE] = user_data_2048
    sector[2072:2076] = compute_form1_edc(bytes(sector[16:2072]))
    compute_form1_ecc(sector)
    return bytes(sector)


def build_form2_sector(
    lba: int, subheader_4: bytes, user_data_2324: bytes, include_edc: bool = True
) -> bytes:
    """Build a complete 2352-byte Mode 2 Form 2 sector with valid MSF and optional EDC."""
    if len(subheader_4) != 4:
        raise ValueError("subheader_4 must be 4 bytes")
    if len(user_data_2324) != FORM2_DATA_SIZE:
        raise ValueError(f"user_data_2324 must be {FORM2_DATA_SIZE} bytes")

    sector = bytearray(RAW_SECTOR_SIZE)
    sector[0:12] = SYNC_BYTES
    sector[12:15] = lba_to_msf_bytes(lba)
    sector[15] = 0x02
    sector[16:20] = subheader_4
    sector[20:24] = subheader_4
    sector[DATA_OFFSET : DATA_OFFSET + FORM2_DATA_SIZE] = user_data_2324
    if include_edc:
        sector[2348:2352] = compute_form2_edc(bytes(sector[16:2348]))
    return bytes(sector)


def verify_bin_sectors(bin_path: str) -> int:
    """Verify build_form1_sector reproduces existing Form 1 sectors byte-for-byte."""
    with PsxBinImage(bin_path) as img:
        files = {f.name.upper(): f for f in img.list_files()}
        test_lbas: list[tuple[str, int]] = [("PVD", 16)]
        for name in ("SYSTEM.CNF", "SLPM_870.12", "BMDATA.PAK", "SYS6TH.PAK"):
            entry = files.get(name)
            if entry is not None:
                count = min(entry.sector_count, 10)
                for i in range(count):
                    test_lbas.append((f"{name}+{i}", entry.lba + i))

        mismatches = 0
        for label, lba in test_lbas:
            orig = img.read_raw_sector(lba)
            sub = orig[16:20]
            data = orig[DATA_OFFSET : DATA_OFFSET + FORM1_DATA_SIZE]
            rebuilt = build_form1_sector(lba, sub, data)
            if rebuilt != orig:
                mismatches += 1
                # Find first differing byte range
                diffs = [idx for idx in range(RAW_SECTOR_SIZE) if rebuilt[idx] != orig[idx]]
                print(
                    f"MISMATCH at {label} (LBA {lba}): {len(diffs)} bytes differ, "
                    f"first diff at offset {diffs[0]} (orig={orig[diffs[0]]:02X}, built={rebuilt[diffs[0]]:02X})"
                )
            else:
                print(f"OK {label:18s} (LBA {lba:6d}): exact 2352-byte match")

        print(f"Checked {len(test_lbas)} Form 1 sectors: {len(test_lbas) - mismatches} matched, {mismatches} mismatched.")
        return 0 if mismatches == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Mode 2 Form 1 EDC/ECC generation.")
    parser.add_argument("--verify", required=True, help="Path to PS1 .bin image to verify against")
    args = parser.parse_args()
    return verify_bin_sectors(args.verify)


if __name__ == "__main__":
    raise SystemExit(main())
