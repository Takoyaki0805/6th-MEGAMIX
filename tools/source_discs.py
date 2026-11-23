#!/usr/bin/env python3
"""Where the 12 source disc images live, and which pressings the tools were written against.

The folder is `--source-dir` where a tool has that option, else the `BM_SOURCE_DIR` environment
variable, else `source/` at the repository root. No disc data is stored here: only SHA-1 digests of
each disc's executable, used to refuse a different pressing / bad dump before a build.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SOURCE_DIR = Path(os.environ.get("BM_SOURCE_DIR") or ROOT_DIR / "source")

# disc_id -> (image file name, executable checked, SHA-1 of that executable)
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


# Other file names accepted for an image (older releases of these tools spelled Yebisu "Yabius").
FILE_ALIASES: dict[str, tuple[str, ...]] = {"YebisuMIX.bin": ("YabiusMIX.bin",)}


def disc_path(src_dir: Path, fname: str) -> Path:
    """`src_dir / fname`, or the first existing alias of `fname` when only that is present."""
    path = Path(src_dir) / fname
    if not path.is_file():
        for alt in FILE_ALIASES.get(fname, ()):
            if (Path(src_dir) / alt).is_file():
                return Path(src_dir) / alt
    return path


def present_discs(src_dir: Path) -> set[str]:
    """disc_ids whose image file is in `src_dir`."""
    return {did for did, (fname, _exe, _sha) in SOURCE_DISCS.items() if disc_path(src_dir, fname).is_file()}


def verify_sources(src_dir: Path, discs: set[str] | None = None) -> None:
    """Raise SystemExit naming every missing image / unexpected pressing among `discs` (default all)."""
    from psx_iso import PsxBinImage

    problems = []
    for did, (fname, exe_name, sha1) in SOURCE_DISCS.items():
        if discs is not None and did not in discs:
            continue
        path = disc_path(src_dir, fname)
        if not path.is_file():
            problems.append(f"{did}: {path} not found")
            continue
        try:
            with PsxBinImage(str(path)) as img:
                files = {e.name: e for e in img.list_files()}
                e = files.get(exe_name)
                got = hashlib.sha1(img.read_file_form1(e)[:e.size]).hexdigest() if e else None
        except (OSError, ValueError) as ex:
            problems.append(f"{did}: {path} is not a raw 2352-byte/sector image ({ex})")
            continue
        if got != sha1:
            problems.append(f"{did}: {path.name} {exe_name} " + (f"sha1 {got} != {sha1}" if got else "missing"))
    if problems:
        raise SystemExit("source discs do not match the expected pressings:\n  " + "\n  ".join(problems)
                         + f"\n(source folder: {src_dir}; set --source-dir or BM_SOURCE_DIR)")
