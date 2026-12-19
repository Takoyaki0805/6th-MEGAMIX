#!/usr/bin/env python3
"""Per-song NORMAL / HARD / ANOTHER layout of the legacy songs, following the original CS releases.

Source: RemyWiki song lists (CS_bm, CS_bm_3rd, CS_bm_GOTTA, CS_bm_4th, CS_bm_5th, CS_bm_BEST_HITS,
CS_bm_GOTTA_2, CS_bm_Club, CS_bm_DREAMS_COME_TRUE, CS_bm_THE_SOUND_OF_TOKYO!, read 2026-11-26).

* Releases with one level per song (2ndMIX, YebisuMIX, 3rdMIX, GOTTAMIX, BEST HITS, GOTTAMIX2) have
  NORMAL only; their "Hard Version" songs are already merged into HARD by tools/build_manifest.py.
  Exception: the GOTTAMIX2 BONUS EDIT songs are completeMIX 2 ANOTHER songs (ANOTHER only).
* 4thMIX / 5thMIX / ClubMIX / DCT / TOKYO list NORMAL / HARD / ANOTHER. A song whose page shows the
  same level for NORMAL and HARD but whose disc has one chart used that chart for both (DUP_HARD).
* Songs the manifest stores as NORMAL but the page lists only under HARD or ANOTHER (BONUS EDIT songs,
  hidden ANOTHER charts, 4thMIX songs with "-" NORMAL) are moved by RELABEL.

The select screen hides a difficulty whose chart slot is empty and keeps such a song on a difficulty
it has (phase4_songs.Phase4.diff_mask), so a song may lack NORMAL.
"""

from __future__ import annotations

# (disc_id, manifest title) -> {old difficulty letter: new difficulty letter}
RELABEL: dict[tuple[str, str], dict[str, str]] = {
    # 2ndMIX Acid Bomb: build_manifest's dedup rescue added the 4thMIX BONUS EDIT chart (ANOTHER only,
    # -/-/6) as HARD
    ("2ndmix", "Acid Bomb"): {"H": "A"},
    # 4thMIX: NORMAL "-" on the page
    ("4thmix", "JAZZ A PUMP UP"): {"N": "H"},                       # -/5/ANOTHER
    ("4thmix", "peace out"): {"N": "H"},                            # hidden, -/N/A/-
    ("4thmix", "20.november"): {"N": "H"},                          # BONUS EDIT (hard mix) -/5/5
    ("4thmix", "Luv to me(english version)"): {"N": "H"},           # BONUS EDIT -/6/6
    ("4thmix", "Believe again(english version)"): {"N": "H"},       # BONUS EDIT -/2/-
    ("4thmix", "quick master(reform version)"): {"N": "H"},         # BONUS EDIT -/3/-
    ("4thmix", "~nagureo kidding style~(1P) 20.november(single mix)"): {"N": "A"},  # BONUS EDIT SP -/-/5
    ("4thmix", "~nagureo kidding style~(2P) 20.november(radio edit)"): {"N": "A"},  # BONUS EDIT DP -/-/5
    ("4thmix", "~crack style~ Attack the music"): {"N": "A"},       # BONUS EDIT -/-/6
    # 5thMIX: "(hard version)" songs (separate HARD-only songs on the disc)
    ("5thmix", "OPERATOR"): {"A": "H"},                             # hard version -/4/-
    ("5thmix", "DO IT ALL NIGHT"): {"A": "H"},                      # hard version -/6/- (BEST HITS struct)
    ("5thmix", "UP ON THE FLOOR (HIDDEN ANOTHER)"): {"N": "H"},     # hard version -/4/- (own MCH)
    # 5thMIX hidden ANOTHER charts kept as their own entries (own MCH / other chart)
    ("5thmix", "BRAND NEW WORLD (HIDDEN ANOTHER)"): {"N": "A"},
    ("5thmix", "DRUNK MONKY (HIDDEN ANOTHER)"): {"N": "A"},
    # ClubMIX: hidden ANOTHER charts with their own MCH
    ("clubmix", "GAME (HIDDEN ANOTHER)"): {"N": "A"},
    ("clubmix", "321 STARS (HIDDEN ANOTHER)"): {"N": "A"},
    ("clubmix", "DA MUZIK (HIDDEN ANOTHER)"): {"N": "A"},
    # ClubMIX BONUS EDIT: ANOTHER-only
    ("clubmix", "LOVE SO GROOVY (ANOTHER)"): {"N": "A"},
    ("clubmix", "20,NOVEMBER (ANOTHER)"): {"N": "A"},
    ("clubmix", "FREAKOUT (ANOTHER)"): {"N": "A"},
    ("clubmix", "TOKAI (ANOTHER)"): {"N": "A"},
    ("clubmix", "22DUNK (ANOTHER)"): {"N": "A"},
    ("clubmix", "R3 (ANOTHER)"): {"N": "A"},
    ("clubmix", "DEEP CLEAR EYES (ANOTHER)"): {"N": "A"},
    ("clubmix", "PRINCE ON A STAR (ANOTHER)"): {"N": "A"},
    # ClubMIX BONUS EDIT: HARD-only
    ("clubmix", "GANBARE NIHONCHA!!"): {"N": "H"},
    ("clubmix", "INFINITE PRAYER -floating flock style-"): {"N": "H"},
    ("clubmix", "SANA MOLLETE NE ENTE -B.L.T.STYLE-"): {"N": "H"},
    # GOTTAMIX2 BONUS EDIT: the beatmania completeMIX 2 ANOTHER songs (choosing ANOTHER on the
    # original played these remixes; "another mixed by ..."). BOA BOA LADY (jammaster'73) is the
    # completeMIX 2 ANOTHER of BOA BOA LADY (JAMMING-MIX) (RemyWiki "BoaBoaLady!"). Each keeps its own
    # entry: its BGA differs from the original song's (one BGA set per song entry).
    **{("gottamix2", t): {"N": "A"} for t in (
        "BOA BOA LADY",
        "PARANOIA MAX(FUNKY BLEEP MIX)",
        "La Bossanova de Fabienne (BOSSA BOSSA MIX)",
        "Do you love me? (SOFT LANDING MIX)",
        "ATTACK THE MUSIC(49 MUSIC MIX)",
        "CHAIN(CONNECTION MIX)",
        "DENIM(ELECTRO MIX)",
        "SKA A GO GO(PERFECT MIX)",
        "SUPER HIGHWAY(SUPER SUBWAY MIX)",
        "CRYMSON(SCARLET MIX)",
        "HELL SCAPER(SLASHING MIX)",
        "GENOM SCREAMS(SPIRITUAL MIX)",
    )},
}

# Same level for NORMAL and HARD on the page, one chart on the disc: the chart is used for both.
DUP_HARD: set[tuple[str, str]] = {
    ("5thmix", t) for t in (
        "PARANOIA MAX -DIRTY MIX-",          # 3/3
        "UP ON THE FLOOR",                   # 3/3
        "DRUNK MONKY",                       # 7/7
        "GENOM SCREAMS",                     # 7/7
        "LOGICAL DASH",                      # 7/7
        "POPCORN",                           # 2/2
        "PEACE-OUT",                         # 5/5
        "DEEP IN YOU",                       # 6/6
        "MANMACHINE PLAYS JAZZ",             # 6/6
        "HELL SCAPER",                       # 7/7
        "Ave Maria",                         # 1/1
        "OVERBLAST!!",                       # 3/3
        "BATTLE BREAKS",                     # 3/3
        "Miracle Moon -L.E.D.LIGHT STYLE MIX-",  # 4/4
        "THE EARTH LIGHT",                   # 7/7
    )
}


# SP levels (N, H, A) the disc does not store (4thMIX charts have 0), from RemyWiki; None = keep.
STARS: dict[tuple[str, str], tuple[int | None, int | None, int | None]] = {
    ("2ndmix", "Acid Bomb"): (None, None, 6),                 # 4thMIX BONUS EDIT ANOTHER
    ("4thmix", "I LiVe JUST 4U"): (1, 2, None),               # ANOTHER level N/A on the page
    ("4thmix", "YOU MAKE ME"): (1, 2, None),
    ("4thmix", "BRAND NEW WORLD (4thMIX ver.)"): (4, 4, None),
    ("4thmix", "TAKE A RIDE"): (3, 4, None),
    ("4thmix", "JAZZ A PUMP UP"): (None, 5, None),            # ANOTHER level N/A on the page
    ("4thmix", "TAKE CONTROL"): (4, 5, None),
    ("4thmix", "BUILD-UP"): (4, 5, None),
    ("4thmix", "~nagureo kidding style~(1P) 20.november(single mix)"): (None, None, 5),
    ("4thmix", "~nagureo kidding style~(2P) 20.november(radio edit)"): (None, None, 5),
    ("4thmix", "~crack style~ Attack the music"): (None, None, 6),
    ("4thmix", "quick master(reform version)"): (None, 3, None),
    ("4thmix", "20.november"): (None, 5, 5),
    ("4thmix", "Luv to me(english version)"): (None, 6, 6),
    ("4thmix", "Believe again(english version)"): (None, 2, None),
}


def check(songs: list[dict], discs: set[str] | None = None) -> None:
    """Every table key must name exactly one manifest song (catches renamed titles).

    `discs` = the source discs of a build from some of the discs: keys of the other discs are skipped."""
    have: dict[tuple[str, str], int] = {}
    for s in songs:
        k = (s["disc_id"], s["title"])
        have[k] = have.get(k, 0) + 1
    bad = [k for k in list(RELABEL) + sorted(DUP_HARD) + list(STARS)
           if have.get(k) != 1 and (discs is None or k[0] in discs)]
    if bad:
        raise RuntimeError(f"difficulty_layout: titles not found once in the manifest: {bad}")


def charts_by_label(s: dict) -> dict[str, dict]:
    """Manifest charts of song `s` keyed by their (relabelled) slot label."""
    rel = RELABEL.get((s["disc_id"], s["title"]), {})
    out: dict[str, dict] = {}
    for c in s["charts"]:
        lab = c["label"]
        lab = lab[:3] + rel.get(lab[3], lab[3])
        if lab in out:
            raise RuntimeError(f"difficulty_layout: '{s['title']}' has two {lab} charts after relabel")
        out[lab] = c
    return out


def dup_hard(s: dict) -> bool:
    return (s["disc_id"], s["title"]) in DUP_HARD


def star_override(s: dict) -> tuple[int | None, int | None, int | None]:
    return STARS.get((s["disc_id"], s["title"]), (None, None, None))


def faithful_slots(s: dict) -> dict[str, dict | None]:
    """Chart of each of the 6 slots (1P = single play, 2P = battle chart with both sides' notes).

    * A difficulty with no chart stays empty (the Phase 4 mask hides it per play mode), except HARD of
      a DUP_HARD song, which uses that side's NORMAL chart.
    * A side with no chart at all (2P-only arcade split songs) mirrors the other side's slots, as the
      Phase 2 PoCs did for NORMAL (no notes on the missing side).
    * ANOTHER present on one side only is copied to the other side (as before Phase 4).
    """
    by = charts_by_label(s)
    eff: dict[str, dict | None] = {}
    sides = {p: any(f"{p}_{d}" in by for d in "NHA") for p in ("1P", "2P")}
    for lab in ("1P_N", "1P_H", "1P_A", "2P_N", "2P_H", "2P_A"):
        p, d = lab[:2], lab[3]
        q = "2P" if p == "1P" else "1P"
        c = by.get(lab)
        if c is None and not sides[p]:
            c = by.get(f"{q}_{d}")
        if c is None and d == "H" and dup_hard(s):
            c = by.get(f"{p}_N") or by.get(f"{q}_N")
        if c is None and d == "A":
            c = by.get(f"{q}_A")
        eff[lab] = c
    return eff
