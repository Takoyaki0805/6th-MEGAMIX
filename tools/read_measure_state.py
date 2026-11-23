#!/usr/bin/env python3
"""Read the --measure record (tools/phase4_measure.py) out of a DuckStation save state.

The state's data block is zstd / deflate compressed or raw depending on the DuckStation settings,
so every plausible stream is tried and the record is found by its magic. Prints what the 2 MB RAM
port needs: heap span used (8 MB top 0x807EFFFC) vs the 2 MB heap, and the sprite-bank high-water.

    python tools/read_measure_state.py <file.sav> [--heap-bottom 0x800E9000]
"""

from __future__ import annotations

import argparse
import zlib
from pathlib import Path

from phase4_measure import MAGIC, read_measure

TOP_8MB = 0x807EFFFC
TOP_2MB = 0x801FFFFC
SPRITE_BUF = 0x3D400


def candidates(raw: bytes):
    yield raw
    try:
        from compression import zstd
    except ImportError:
        zstd = None
    for i in range(len(raw) - 4):
        if zstd and raw[i:i + 4] == b"\x28\xb5\x2f\xfd":
            try:
                yield zstd.decompress(raw[i:])
            except Exception:
                pass
        if raw[i] == 0x78 and raw[i + 1] in (0x01, 0x5E, 0x9C, 0xDA):
            try:
                yield zlib.decompress(raw[i:])
            except Exception:
                pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("state", type=Path)
    ap.add_argument("--heap-bottom", type=lambda x: int(x, 0), default=0x800E9000)
    ap.add_argument("--sprite-buf", type=lambda x: int(x, 0), default=None,
                    help="buffer size of the build (default: 0x3D400 on 8 MB, 0x2C000 on 2 MB)")
    args = ap.parse_args()
    raw = args.state.read_bytes()
    for data in candidates(raw):
        if MAGIC in data:
            break
    else:
        raise SystemExit("measure record not found (not a --measure build, or unknown state format)")
    r = read_measure(data)
    low = r["heap_low"]
    if low == 0xFFFFFFFF:
        raise SystemExit("record found but malloc never ran?")
    top = TOP_8MB if low >= 0x80200000 else TOP_2MB
    used = top - low
    have = TOP_2MB - args.heap_bottom
    print(f"heap: lowest block 0x{low:08X} (malloc({r['low_size']}) from 0x{r['low_caller']:08X})")
    print(f"  used span from the top: {used:,} B ({used / 1024:.1f} KB)")
    print(f"  2 MB heap with bottom 0x{args.heap_bottom:08X}: {have:,} B -> "
          f"{'fits' if used <= have else 'SHORT'} by {abs(have - used):,} B")
    s = r["sprite_used"]
    buf = args.sprite_buf or (SPRITE_BUF if top == TOP_8MB else 0x2C000)
    print(f"sprite-bank buffer high-water: {s:,} / {buf:,} B (spare {buf - s:,} B)")


if __name__ == "__main__":
    main()
