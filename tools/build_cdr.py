#!/usr/bin/env python3
"""CD-R build: the same image, small enough to burn and boot on a real PS1.

The regular build (tools/build_megamix_iso.py) is about 448,000 sectors: it only fits a 99-minute
disc, which PS1 drives do not read reliably. This tool re-packs every XA stream as 18.9 kHz mono
(16-channel interleave, half the size of 18.9 kHz stereo) and builds the image from that manifest.
No song, chart, keysound or BGA is dropped; only the music becomes mono.

With all 12 discs the image is about 315,000 sectors, which fits a 74-minute CD-R (333,000 sectors).

Usage:
  python tools/build_cdr.py [--prefix MEGAMIX_CDR] [any other build_megamix_iso.py option]

With fewer than 12 source discs (or --discs), the song list is first rebuilt from the discs found,
as build_megamix_iso.py does. The mono manifest is written next to the image
(<out-dir>/<prefix>_manifest.json).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_manifest  # noqa: E402
import build_megamix_iso  # noqa: E402
from build_manifest import _pack_hybrid_two_zone_xa  # noqa: E402
from build_megamix_iso import DEFAULT_MANIFEST, DEFAULT_OUT_DIR, DEFAULT_SOURCE_DIR, DISC_FILES  # noqa: E402
from source_discs import present_discs  # noqa: E402

CDR_74MIN = 333_000
CDR_80MIN = 360_000
DEFAULT_PREFIX = "MEGAMIX_CDR"
NOT_FOR_CDR = ("--smoke", "--no-full-list", "--ram8mb", "--unlock-all", "--measure", "--sran-ident",
               "--sran-diag", "--alias")


def mono_manifest(manifest: dict) -> dict:
    """Every stream to 18k mono, re-packed; the summary follows the new MCHDATA size."""
    streams = manifest["mch_streams"]
    for st in streams:
        st["xa_mode"] = "18k_mono"
    pack = _pack_hybrid_two_zone_xa(streams)
    s = manifest["summary"]
    delta = pack["total_mch_sectors"] - s["mchdata_total_sectors"]
    s.update({
        "mch_stereo_18k_streams": 0,
        "mch_mono_18k_streams": len(streams),
        "mch_zone1_sectors": pack["zone1_sectors"],
        "mch_zone2_base_sectors": pack["zone2_base_sectors"],
        "mch_zone2_sectors": pack["zone2_sectors"],
        "mchdata_total_sectors": pack["total_mch_sectors"],
        "total_iso_sectors": s["total_iso_sectors"] + delta,
        "headroom_sectors": s["headroom_sectors"] - delta,
        "cdr_profile": "all 18.9 kHz mono",
    })
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    ap.add_argument("--discs", default="")
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="source (stereo) manifest")
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--prefix", default=DEFAULT_PREFIX)
    args, rest = ap.parse_known_args(argv)
    for flag in NOT_FOR_CDR:
        if any(a == flag or a.startswith(flag + "=") for a in rest):
            ap.error(f"{flag} is not available for the CD-R build")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    # Same disc selection as build_megamix_iso.py; a partial set gets its own (stereo) manifest first.
    have = present_discs(args.source_dir)
    if args.discs:
        want = {d for d in args.discs.split(",") if d} | {"6th_core"}
        if want - set(DISC_FILES):
            raise SystemExit(f"--discs: unknown disc_id(s) {sorted(want - set(DISC_FILES))}")
        have &= want
    if "6th_core" not in have:
        raise SystemExit(f"6thMIX + CORE REMIX ({DISC_FILES['6th_core']}) is required in {args.source_dir}")
    source = args.manifest
    if have != set(DISC_FILES) and source == DEFAULT_MANIFEST:
        source = args.out_dir / f"{args.prefix}_stereo_manifest.json"
        build_manifest.main(["--source-dir", str(args.source_dir), "--discs", ",".join(sorted(have)),
                             "--json-out", str(source),
                             "--md-out", str(args.out_dir / f"{args.prefix}_manifest.md")])

    manifest = mono_manifest(json.loads(source.read_text(encoding="utf-8")))
    cdr_manifest = args.out_dir / f"{args.prefix}_manifest.json"
    cdr_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[CD-R] {len(manifest['mch_streams'])} XA streams re-packed as 18.9 kHz mono: "
          f"MCHDATA {manifest['summary']['mchdata_total_sectors']:,} sectors -> {cdr_manifest}")

    build_args = ["--source-dir", str(args.source_dir), "--manifest", str(cdr_manifest),
                  "--out-dir", str(args.out_dir), "--prefix", args.prefix, *rest]
    if args.discs:
        build_args += ["--discs", args.discs]
    rc = build_megamix_iso.main(build_args)
    if rc:
        return rc

    report = json.loads((args.out_dir / f"{args.prefix}_build_report.json").read_text(encoding="utf-8"))
    total = report["total_sectors"]
    if total <= CDR_74MIN:
        fit = f"fits a 74-minute CD-R ({CDR_74MIN - total:,} sectors to spare)"
    elif total <= CDR_80MIN:
        fit = f"needs an 80-minute CD-R ({CDR_80MIN - total:,} sectors to spare)"
    else:
        print(f"[CD-R] ERROR: {total:,} sectors does not fit an 80-minute CD-R ({CDR_80MIN:,})")
        return 1
    print(f"[CD-R] {total:,} sectors: {fit}. Burn the .cue as a raw MODE2/2352 image (disc-at-once).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
