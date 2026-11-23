#!/usr/bin/env python3
"""Where the 12 source disc images live, and which pressings the tools were written against.

The folder is `--source-dir` where a tool has that option, else the `BM_SOURCE_DIR` environment
variable, else `source/` at the repository root. Images are recognised by content, so any file name
works. No disc data is stored here: only SHA-1 digests of each disc's executable, which identify
the image and refuse a different pressing / bad dump.
"""

from __future__ import annotations

import functools
import hashlib
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SOURCE_DIR = Path(os.environ.get("BM_SOURCE_DIR") or ROOT_DIR / "source")

# disc_id -> (usual image file name, executable checked, SHA-1 of that executable)
SOURCE_DISCS: dict[str, tuple[str, str, str]] = {
    "2ndmix": ("beatmania.bin", "SLPM_861.26", "53a0c091d7a7e0370156bfd5a62307ec2f0d4625"),
    "yebisumix": ("YebisuMIX.bin", "SLPM_861.27", "2c35bf20b94caa09d1866ce4e679401c3d497271"),
    "3rdmix": ("3rdMIX.bin", "APPEND.EXE", "996a793a7d2b3130a76e3e45725e2f7b7644ab00"),
    "gottamix": ("GOTTAMIX.BIN", "APPEND.EXE", "6ceac6efad66a2c886e5607d77d42dbaa02310cb"),
    "4thmix": ("4thMIX.bin", "APPEND.EXE", "41de5d3a0591488069f04ef25e1a9c5a924cb381"),
    "5thmix": ("5thMIX.bin", "APPEND.EXE", "3291aeb0a02255a6985514f1badad869dc489060"),
    "best_hits": ("BEST HITS.BIN", "SLPM_865.96", "c1434504fbe7d94721e98a029135c42637c1adf3"),
    "gottamix2": ("GOTTAMIX2.BIN", "APPEND.EXE", "5bdf76751cbddd181b5e0e0945667eb50b83f589"),
    "clubmix": ("ClubMIX.BIN", "APPEND.EXE", "5fa65af25993d5ffbe117d5c815d6b0e643d4ef8"),
    "dreams_come_true": ("featuring DREAMS COME TRUE.bin", "SLPM_865.97", "290e407354c55cae73c9d1b055b6025847c46940"),
    "sound_of_tokyo": ("THE SOUND OF TOKYO.BIN", "SLPM_867.69", "aa13610d4823e01f0326078db654024b2924439c"),
    "6th_core": ("6thMIX&CORE.bin", "SLPM_870.12", "a6c793e84bc724c99933367661d765d4a2fab6fe"),
}


def _exe_sha1(img, name: str) -> str | None:
    e = {f.name: f for f in img.list_files()}.get(name)
    return hashlib.sha1(img.read_file_form1(e)[:e.size]).hexdigest() if e else None


@functools.lru_cache(maxsize=None)
def scan_sources(src_dir: str) -> tuple[dict[str, Path], tuple[tuple[Path, str], ...]]:
    """Identify every `.bin` under `src_dir` (any file name, subfolders too) by its executable's SHA-1.

    Returns ({disc_id: image path}, ((unrecognised image, reason), ...)). The expected file name is
    tried first, so a folder laid out as in the README is matched without reading the other images.
    """
    from psx_iso import PsxBinImage

    root = Path(src_dir)
    by_exe: dict[str, dict[str, str]] = {}
    for did, (_fname, exe, sha) in SOURCE_DISCS.items():
        by_exe.setdefault(exe, {})[sha] = did
    bins = sorted((p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".bin"),
                  key=lambda p: (p.name not in {f for f, _e, _s in SOURCE_DISCS.values()}, str(p).lower()))
    found: dict[str, Path] = {}
    unknown: list[tuple[Path, str]] = []
    for path in bins:
        if len(found) == len(SOURCE_DISCS):
            break
        try:
            with PsxBinImage(str(path)) as img:
                names = {f.name for f in img.list_files()}
                hit = None
                for exe, shas in by_exe.items():
                    if exe in names:
                        did = shas.get(_exe_sha1(img, exe) or "")
                        if did:
                            hit = did
                            break
        except Exception as ex:  # not a 2352-byte/sector data track (audio track, other format, ...)
            unknown.append((path, f"not a raw 2352-byte/sector PS1 data image ({ex})"))
            continue
        if hit is None:
            unknown.append((path, "not one of the supported pressings (different version or bad dump)"))
        elif hit not in found:
            found[hit] = path
    return found, tuple(unknown)


def disc_path(src_dir: Path, fname: str) -> Path:
    """The image in `src_dir` holding the disc whose expected file name is `fname` (any actual name)."""
    did = next((d for d, (f, _e, _s) in SOURCE_DISCS.items() if f == fname), None)
    found, _unknown = scan_sources(str(src_dir))
    return found.get(did, Path(src_dir) / fname)


def present_discs(src_dir: Path) -> set[str]:
    """disc_ids found among the images in `src_dir`."""
    return set(scan_sources(str(src_dir))[0])


def verify_sources(src_dir: Path, discs: set[str] | None = None) -> None:
    """Raise SystemExit naming every disc of `discs` (default all) that no image in `src_dir` matched."""
    found, unknown = scan_sources(str(src_dir))
    missing = [did for did in SOURCE_DISCS if (discs is None or did in discs) and did not in found]
    if missing:
        lines = [f"{did}: not found (e.g. {SOURCE_DISCS[did][0]})" for did in missing]
        lines += [f"{p.name}: {why}" for p, why in unknown]
        raise SystemExit("source discs not found:\n  " + "\n  ".join(lines)
                         + f"\n(source folder: {src_dir}; set --source-dir or BM_SOURCE_DIR)")
