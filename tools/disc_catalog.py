"""Catalog of PS1 5-key beatmania releases (including future stubs)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class DiscSpec:
    key: str
    title: str
    category: str          # comp1, comp2, cs_original, base, reference
    generation: str        # early, mid, final, pal
    year: int
    disc_type: str         # key_disc, append, mini
    product_codes: tuple[str, ...]
    expected_filenames: tuple[str, ...]
    available_locally: bool = True
    notes: str = ""


DISC_CATALOG: tuple[DiscSpec, ...] = (
    DiscSpec(
        key="beatmania_1st",
        title="beatmania (ARCADE 2ndMIX)",
        category="comp1",
        generation="early",
        year=1998,
        disc_type="key_disc",
        product_codes=("SLPM-86126", "SLPM-86390"),
        expected_filenames=("beatmania.bin",),
    ),
    DiscSpec(
        key="yebisu_mix",
        title="beatmania APPEND Yebisu MIX",
        category="cs_original",
        generation="early",
        year=1998,
        disc_type="append",
        product_codes=("SLPM-86127", "SLPM-86391"),
        expected_filenames=("YabiusMIX.bin", "YebisuMIX.bin"),
    ),
    DiscSpec(
        key="3rd_mini",
        title="beatmania 3rdMIX mini",
        category="comp1",
        generation="early",
        year=1998,
        disc_type="mini",
        product_codes=("SLPM-86156",),
        expected_filenames=(),
        available_locally=False,
        notes="Demo/mini disc; not present in local binary folder.",
    ),
    DiscSpec(
        key="3rd_mix",
        title="beatmania APPEND 3rdMIX",
        category="comp1",
        generation="early",
        year=1998,
        disc_type="append",
        product_codes=("SLPM-86184", "SCPS-45370"),
        expected_filenames=("3rdMIX.bin",),
    ),
    DiscSpec(
        key="gottamix",
        title="beatmania APPEND GOTTAMIX",
        category="cs_original",
        generation="early",
        year=1999,
        disc_type="append",
        product_codes=("SLPM-86229", "SCPS-45403"),
        expected_filenames=("GOTTAMIX.BIN",),
    ),
    DiscSpec(
        key="4th_mix",
        title="beatmania APPEND 4thMIX ~the beat goes on~",
        category="comp2",
        generation="mid",
        year=1999,
        disc_type="append",
        product_codes=("SLPM-86266", "SLPM-86311", "SCPS-45419"),
        expected_filenames=("4thMIX.bin",),
    ),
    DiscSpec(
        key="5th_mix",
        title="beatmania APPEND 5thMIX ~Time to get down~",
        category="comp2",
        generation="mid",
        year=2000,
        disc_type="append",
        product_codes=("SLPM-86322", "SLPM-86407", "SLPM-86510"),
        expected_filenames=("5thMIX.bin",),
    ),
    DiscSpec(
        key="gottamix2",
        title="beatmania APPEND GOTTAMIX2 ~Going Global~",
        category="cs_original",
        generation="mid",
        year=2000,
        disc_type="append",
        product_codes=("SLPM-86463", "SLPM-86574"),
        expected_filenames=("GOTTAMIX2.BIN",),
    ),
    DiscSpec(
        key="best_hits",
        title="beatmania BEST HITS",
        category="comp2",
        generation="mid",
        year=2000,
        disc_type="key_disc",
        product_codes=("SLPM-86564", "SLPM-86596"),
        expected_filenames=("BESTHITS.bin", "BEST_HITS.bin"),
        available_locally=False,
        notes="Not owned by author yet; keep parser/converter stub ready for future verification.",
    ),
    DiscSpec(
        key="feat_dct",
        title="beatmania featuring DREAMS COME TRUE",
        category="cs_original",
        generation="mid",
        year=2000,
        disc_type="key_disc",
        product_codes=("SLPM-86551", "SLPM-86597"),
        expected_filenames=("DCT.bin", "beatmaniaDCT.bin"),
        available_locally=False,
        notes="Not owned by author yet; keep parser/converter stub ready for future verification.",
    ),
    DiscSpec(
        key="club_mix",
        title="beatmania APPEND ClubMIX",
        category="cs_original",
        generation="mid",
        year=2000,
        disc_type="append",
        product_codes=("SLPM-86692",),
        expected_filenames=("ClubMIX2.BIN", "ClubMIX.bin"),
    ),
    DiscSpec(
        key="sound_of_tokyo",
        title="beatmania THE SOUND OF TOKYO",
        category="cs_original",
        generation="mid",
        year=2001,
        disc_type="key_disc",
        product_codes=("SLPM-86738", "SLPM-86769", "SLPM-86938"),
        expected_filenames=("THE SOUND OF TOKYO.BIN",),
    ),
    DiscSpec(
        key="eu_pal",
        title="beatmania (European Edition / PAL)",
        category="reference",
        generation="pal",
        year=2000,
        disc_type="key_disc",
        product_codes=("SLES-02096",),
        expected_filenames=(),
        available_locally=False,
        notes="PAL reference title.",
    ),
    DiscSpec(
        key="6th_core",
        title="beatmania 6thMIX + CORE REMIX",
        category="base",
        generation="final",
        year=2002,
        disc_type="key_disc",
        product_codes=("SLPM-87012", "SLPM-86976", "SLPM-86644"),
        expected_filenames=("6thMIX&CORE.bin",),
    ),
)


def match_disc_by_product_code(boot_exe_name: str) -> Optional[DiscSpec]:
    """Match a SYSTEM.CNF BOOT executable (e.g., SLPM_870.12) to a DiscSpec."""
    normalized = boot_exe_name.upper().replace("_", "").replace(".", "").replace("-", "")
    for spec in DISC_CATALOG:
        for code in spec.product_codes:
            if code.replace("-", "") in normalized:
                return spec
    return None
