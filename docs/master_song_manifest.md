# Master Song Manifest & Phase 3 ISO Capacity Audit

## 1. Unified Master Build Summary (All 12 PS1 5-Key Discs)

- **Total Unique Playable Songs**: **299** (+ **20** grafted `BEST HITS` exclusive ANOTHER slots)
  - `6th_core` (6thMIX + CORE REMIX): **62**
  - `comp1_1st_3rd` (2ndMIX / YebisuMIX / 3rdMIX): **45**
  - `comp2_4th_5th` (4thMIX / 5thMIX + BEST HITS ANOTHER): **67**
  - `cs_original_gotta_club_tokyo` (GOTTAMIX / GOTTAMIX2 / ClubMIX / feat. DCT / TOKYO): **125**
- **Series Coverage**: **12/12 PS1 5-key beatmania discs (100% Complete)**

### Source Contribution by Disc
| Disc ID | Kept Songs | Category |
|---|---:|---|
| `2ndmix` | **23** | `comp1_1st_3rd` |
| `yebisumix` | **9** | `comp1_1st_3rd` |
| `3rdmix` | **13** | `comp1_1st_3rd` |
| `gottamix` | **16** | `cs_original_gotta_club_tokyo` |
| `4thmix` | **15** | `comp2_4th_5th` |
| `5thmix` | **52** | `comp2_4th_5th` |
| `best_hits` | **2** *(11 exclusive ANOTHER charts grafted onto base songs)* | `cs_original_gotta_club_tokyo` |
| `gottamix2` | **36** | `cs_original_gotta_club_tokyo` |
| `clubmix` | **45** | `cs_original_gotta_club_tokyo` |
| `dreams_come_true` | **13** | `cs_original_gotta_club_tokyo` |
| `sound_of_tokyo` | **13** | `cs_original_gotta_club_tokyo` |
| `6th_core` | **62** | `6th_core` |

## 2. Exact Phase 3 Single-ISO Sector Budget

| Component | Count / Notes | Sectors | Size (approx MB) |
|---|---|---:|---:|
| ISO9660 Overhead (`PVD`, `SYSTEM.CNF`, etc.) | Mode 2 Form 1 (`BM6DMY.` omitted) | 32 | 0.1 |
| `SLPM_870.12` | Patched Executable (`6thMIX`) | 225 | 0.44 |
| `SYS6TH.PAK` | System UI / Menu / Global SE | 3,068 | 5.99 |
| `BMDATA.PAK` TOC | **2,416** entries (`<= 4,095`, 16 sec = 32 KB slot) | 10 | 0.02 |
| `BMDATA.PAK` Payload | 100% Full BGA0/1/2 + Charts + Keysound Banks | 96,543 | 188.56 |
| `MCHDATA.PAK` Zone 1 (18.9 kHz 8ch Stereo) | **293** 1P_N primary streams across `ch=0..7` | 271,008 | 607.88 |
| `MCHDATA.PAK` Zone 2 (18.9 kHz 16ch Mono) | **140** secondary/2P streams across `ch=0..15` | 72,272 | 162.11 |
| `MCHDATA.PAK` Total | **433** total unique streams | 343,280 | 769.99 |
| **TOTAL ISO SECTORS** | **PS1 99:59:74 limit = 450,000** | **443,158** | *(headroom: **6,842** sec)* |

### Two-Zone XA Channel Load Balance
```text
  Zone 1 (8ch Stereo, 8-sec blk): ch0: 33405 blk, ch1: 33845 blk, ch2: 33876 blk, ch3: 33128 blk, ch4: 33846 blk, ch5: 33127 blk, ch6: 33868 blk, ch7: 33857 blk
  Zone 2 (16ch Mono, 16-sec blk): ch0: 4144 blk, ch1: 4474 blk, ch2: 4514 blk, ch3: 4501 blk, ch4: 4500 blk, ch5: 4115 blk, ch6: 4115 blk, ch7: 4491 blk, ch8: 4513 blk, ch9: 4113 blk, ch10: 4504 blk, ch11: 4517 blk, ch12: 4514 blk, ch13: 4491 blk, ch14: 4491 blk, ch15: 4504 blk
```

## 3. Asset Conversion & Validation Checks
- `BGA0` max unpacked size: **`0x94890`** (`gottamix[59]`) — assets > 520 KB (`0x82000`): **23** (all `<= 0x9A000` heap expansion)
- `BGA1` VM conversion & `validate_6th_bga1()`: **0 failures**
- `BGA2` EPD conversion & `validate_6th_bga2()`: **0 failures**
- Unreferenced `6th_core` `BMDATA` entries preserved (`0..5` etc.): `[0, 1, 2, 3, 4, 5, 599, 600, 601, 602, 603, 604]`
- Unreferenced `6th_core` `MCH_TABLE` IDs (`>0 len_q`): `[69]`

### Split-2P Chart Lane Check (`2ndMIX` / `3rdMIX` / `4thMIX`)
```text
  2ndmix sid=8 'greed eater' (2P-only, no swap): p1_notes=42, p2_notes=36, bar1P=0, bar2P=0, lanes_1p={'0': 14, '1': 11, '2': 6, '3': 10, '4': 4, '5': 12, '6': 34}, lanes_2p={'0': 121, '1': 3, '2': 3, '3': 8, '4': 4, '5': 12, '6': 34}
  2ndmix sid=10 'OVERDOSER(ambient mix)' (2P-only, no swap): p1_notes=108, p2_notes=120, bar1P=0, bar2P=0, lanes_1p={'0': 48, '1': 7, '2': 15, '3': 8, '4': 45, '6': 43}, lanes_2p={'0': 159, '1': 8, '2': 30, '3': 9, '4': 22, '6': 44}
  2ndmix sid=14 'LOVE SO GROOVY (12inch version)' (2P-only, no swap): p1_notes=131, p2_notes=100, bar1P=0, bar2P=0, lanes_1p={'0': 56, '1': 9, '2': 58, '3': 7, '4': 44, '6': 45}, lanes_2p={'0': 181, '1': 9, '2': 36, '3': 20, '4': 48, '6': 45}
  2ndmix sid=17 '20.november(radio edit)' (2P-only, no swap): p1_notes=182, p2_notes=174, bar1P=0, bar2P=0, lanes_1p={'0': 59, '1': 30, '2': 22, '3': 58, '4': 48, '5': 13, '6': 43}, lanes_2p={'0': 160, '1': 25, '2': 27, '3': 40, '4': 25, '5': 9, '6': 43}
  3rdmix sid=14 'LOVE SO GROOVY (12inch version)' (2P-only, no swap): p1_notes=131, p2_notes=100, bar1P=0, bar2P=0, lanes_1p={'0': 56, '1': 9, '2': 58, '3': 7, '4': 44, '6': 45}, lanes_2p={'0': 181, '1': 9, '2': 36, '3': 20, '4': 48, '6': 45}
  3rdmix sid=16 '20.november(radio edit)' (2P-only, no swap): p1_notes=182, p2_notes=174, bar1P=0, bar2P=0, lanes_1p={'0': 59, '1': 30, '2': 22, '3': 58, '4': 48, '5': 13, '6': 43}, lanes_2p={'0': 146, '1': 25, '2': 27, '3': 40, '4': 25, '5': 9, '6': 43}
  4thmix sid=27 '~nagureo kidding style~(2P) 20.november(radio edit)' (2P-only, no swap): p1_notes=203, p2_notes=205, bar1P=0, bar2P=0, lanes_1p={'0': 68, '1': 31, '2': 38, '3': 59, '4': 47, '5': 14, '6': 43}, lanes_2p={'0': 156, '1': 35, '2': 27, '3': 40, '4': 40, '5': 10, '6': 43}
  best_hits sid=11 'OVERDOSER(ambient mix)' (2P-only, no swap): p1_notes=108, p2_notes=120, bar1P=0, bar2P=0, lanes_1p={'0': 48, '1': 7, '2': 15, '3': 8, '4': 45, '6': 43}, lanes_2p={'0': 159, '1': 8, '2': 30, '3': 9, '4': 22, '6': 44}
  best_hits sid=29 '20.november(radio edit)' (2P-only, no swap): p1_notes=182, p2_notes=174, bar1P=0, bar2P=0, lanes_1p={'0': 59, '1': 30, '2': 22, '3': 58, '4': 48, '5': 13, '6': 43}, lanes_2p={'0': 160, '1': 25, '2': 27, '3': 40, '4': 25, '5': 9, '6': 43}
  best_hits sid=30 '~nagureo kidding style~(2P) 20.november(radio edit)' (2P-only, no swap): p1_notes=203, p2_notes=205, bar1P=0, bar2P=0, lanes_1p={'0': 68, '1': 31, '2': 38, '3': 59, '4': 47, '5': 14, '6': 43}, lanes_2p={'0': 156, '1': 35, '2': 27, '3': 40, '4': 40, '5': 10, '6': 43}
```

## 4. Grafted `BEST HITS` Exclusive ANOTHER Charts (20 slots)
```text
  [bh-another] 'OVERBLAST!!' (5thmix sid=54) += 1P_A (bh_another: bh[64], ks=5thmix/5thmix)
  [bh-another] 'OVERBLAST!!' (5thmix sid=54) += 2P_A (reuse_2P_N: bh[386], ks=5thmix/5thmix)
  [bh-another] 'DO IT ALL NIGHT' (5thmix sid=32) += 1P_A (bh_another: bh[50], ks=5thmix/5thmix)
  [bh-another] 'DO IT ALL NIGHT' (5thmix sid=32) += 2P_A (bh_another: bh[52], ks=5thmix/5thmix)
  [bh-another] 'BRAND NEW WORLD' (5thmix sid=12) += 1P_A (bh_another: bh[130], ks=5thmix/5thmix)
  [bh-another] 'BRAND NEW WORLD' (5thmix sid=12) += 2P_A (reuse_2P_N: bh[282], ks=5thmix/5thmix)
  [bh-another] 'Miracle Moon -L.E.D.LIGHT STYLE MIX-' (5thmix sid=56) += 1P_A (bh_another: bh[24], ks=5thmix/5thmix)
  [bh-another] 'Miracle Moon -L.E.D.LIGHT STYLE MIX-' (5thmix sid=56) += 2P_A (reuse_2P_N: bh[372], ks=5thmix/5thmix)
  [bh-another] 'HELL SCAPER' (best_hits) keeps its own ANOTHER (no re-graft)
  [bh-another] 'GENOM SCREAMS' (best_hits) keeps its own ANOTHER (no re-graft)
  [bh-another] 'Luv to me(english version)' (4thmix sid=32) += 1P_A (bh_another: bh[72], ks=4thmix/4thmix)
  [bh-another] 'Luv to me(english version)' (4thmix sid=32) += 2P_A (bh_another: bh[73], ks=4thmix/4thmix)
  [bh-another] '20.november' (4thmix sid=31) += 1P_A (bh_another: bh[86], ks=4thmix/4thmix)
  [bh-another] '20.november' (4thmix sid=31) += 2P_A (bh_another: bh[87], ks=4thmix/4thmix)
  [bh-another] 'LOGICAL DASH' (5thmix sid=23) += 1P_A (bh_another: bh[123], ks=5thmix/5thmix)
  [bh-another] 'LOGICAL DASH' (5thmix sid=23) += 2P_A (reuse_2P_N: bh[331], ks=5thmix/5thmix)
  [bh-another] 'THE EARTH LIGHT' (5thmix sid=57) += 1P_A (bh_another: bh[32], ks=5thmix/5thmix)
  [bh-another] 'THE EARTH LIGHT' (5thmix sid=57) += 2P_A (reuse_2P_N: bh[364], ks=5thmix/5thmix)
  [bh-another] 'DEEP IN YOU' (5thmix sid=26) += 1P_A (bh_another: bh[94], ks=5thmix/5thmix)
  [bh-another] 'DEEP IN YOU' (5thmix sid=26) += 2P_A (bh_another: bh[95], ks=5thmix/5thmix)
```

## 5. Intra-Disc Merges & Same-Disc 1P/2P Collapses (83)
```text
  [split-2p-kept] 2ndmix sid=8: kept BOTH '2 gorgeous 4 U' (1P slot) and 'greed eater' (2P slot)
  [same-disc-1p2p] 2ndmix sid=9: collapsed 'Do you love me?' (BALLADE(JAZZ-SOUL)(1P) / BALLADE(JAZZ-SOUL)(2P)) into 1 song (1P_N+2P_N)
  [split-2p-kept] 2ndmix sid=10: kept BOTH 'OVERDOSER(romo mix)' (1P slot) and 'OVERDOSER(ambient mix)' (2P slot)
  [split-2p-kept] 2ndmix sid=14: kept BOTH 'LOVE SO GROOVY' (1P slot) and 'LOVE SO GROOVY (12inch version)' (2P slot)
  [same-disc-1p2p] 2ndmix sid=15: collapsed 'e-motion' (RAVE(1P) / RAVE(2P)) into 1 song (1P_N+2P_N)
  [split-2p-kept] 2ndmix sid=17: kept BOTH '20.november(single mix)' (1P slot) and '20.november(radio edit)' (2P slot)
  [same-disc-1p2p] 2ndmix sid=19: collapsed 'SKA a go go' (SKA(1P) / SKA(2P)) into 1 song (1P_N+2P_N)
  [same-disc-1p2p] 2ndmix sid=22: collapsed 'e-motion(2nd MIX)' (RAVE(1P) / RAVE(2P)) into 1 song (1P_N+2P_N)
  [same-disc-1p2p] 3rdmix sid=6: collapsed 'Do you love me?' (BALLADE(JAZZ-SOUL) / BALLADE(JAZZ-SOUL)(2P)) into 1 song (1P_N+2P_N)
  [split-2p-kept] 3rdmix sid=14: kept BOTH 'LOVE SO GROOVY' (1P slot) and 'LOVE SO GROOVY (12inch version)' (2P slot)
  [split-2p-kept] 3rdmix sid=16: kept BOTH '20.november' (1P slot) and '20.november(radio edit)' (2P slot)
  [split-2p-kept] 4thmix sid=27: kept BOTH '~nagureo kidding style~(1P) 20.november(single mix)' (1P slot) and '~nagureo kidding style~(2P) 20.november(radio edit)' (2P slot)
  [split-2p-kept] best_hits sid=11: kept BOTH 'OVERDOSER(romo mix)' (1P slot) and 'OVERDOSER(ambient mix)' (2P slot)
  [split-2p-kept] best_hits sid=29: kept BOTH '20.november(single mix)' (1P slot) and '20.november(radio edit)' (2P slot)
  [split-2p-kept] best_hits sid=30: kept BOTH '~nagureo kidding style~(1P) 20.november(single mix)' (1P slot) and '~nagureo kidding style~(2P) 20.november(radio edit)' (2P slot)
  [intra-diff] gottamix: merged sid=23 'Hunting for You' (R&B(hard version)) as 1P_H/2P_H into sid=11 (bga_indices base=[31, 57, 58] vs hard=[31, 32, 33], diff=True)
  [intra-diff] best_hits: merged sid=15 'Hunting for You' (R&B(hard version)) as 1P_H/2P_H into sid=14
  [intra-diff] gottamix2: merged sid=21 'Sing It Back (Can 7 Supermarket(Radio Edit))' (CLASSIC GARAGE(Hard Version)) as 1P_H/2P_H into sid=4
  [intra-diff] gottamix2: merged sid=28 'Shake What Ya Mama Gave Ya (Skeewiff remix)' (BREAK BEAT(Hard Version)) as 1P_H/2P_H into sid=6
  [intra-diff] gottamix2: merged sid=32 'Jaques Your Body (Make Me Sweat)`99 Mix' (ELECTRO HOUSE(Hard Version)) as 1P_H/2P_H into sid=8
  [intra-diff] gottamix2: merged sid=22 'Sunshine Dance(LatinoYOKAN-Mix)' (CARNIVAL(Hard Version)) as 1P_H/2P_H into sid=9
  [intra-diff] gottamix2: merged sid=27 'In Da Park' (KIDDY HIPHOP(Hard Version)) as 1P_H/2P_H into sid=10
  [intra-diff] gottamix2: merged sid=33 'SANA MOLLETE NE ENTE' (CUBAN GROOVE(Hard Version)) as 1P_H/2P_H into sid=16
  [hidden-low] 5thmix st[69] -> 'FINDING A NEW WORLD' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[70] -> 'WONDERLAND' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[71] -> 'THE ONLY WAY IS UP' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[72] -> 'TOTAL RECALL' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[73] -> 'COME AND GET IT' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[74] -> 'HIGHER' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[75] -> 'CYCLE' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[76] -> 'SYSTEM' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[77] -> 'BOA BOA LADY (JAMMING-MIX)' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[78] -> 'THE RACE' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[79] -> 'MOTIVATION' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[80] -> 'FREAKOUT' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[81] -> 'ALL PRO' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[82] -> '22DUNK' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[83] -> 'R3' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[84] -> 'PRINCE ON A STAR' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[85] -> 'CRYMSON' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[86] -> 'DENIM' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[87] -> 'LINN 1999' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[88] -> 'THRASH TRAXX' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[89] -> 'I LIVE JUST 4 U' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[90] -> 'RUGGED ASH' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[91] -> 'KEEP ON MOVIN`' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[92] -> 'BRAND NEW WORLD' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[93] -> 'BUILD UP' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[94] -> 'DESTRUCTION' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[95] -> 'CHAIN' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[96] -> 'WEIGHTED ACTION' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[97] -> 'HUNTING FOR YOU' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[98] -> 'SODA' NORMAL (UI chart moved to HARD)
  [hidden-low] 5thmix st[99] -> 'KAKATTEKONKAI' NORMAL (UI chart moved to HARD)
  [hidden-another-own-mch] 5thmix st[40] -> independent entry 'UP ON THE FLOOR (HIDDEN ANOTHER)' (mch [7, 7] vs base 6)
  [hidden-another-own-mch] 5thmix st[66] -> independent entry 'DRUNK MONKY (HIDDEN ANOTHER)' (mch [28, 28] vs base 34)
  [hidden-another-own-mch] clubmix st[66] -> independent entry 'GAME (HIDDEN ANOTHER)' (mch [19, 19] vs base 18)
  [hidden-another-own-mch] clubmix st[67] -> independent entry '321 STARS (HIDDEN ANOTHER)' (mch [1, 1] vs base 0)
  [hidden-another-own-mch] clubmix st[68] -> independent entry 'DA MUZIK (HIDDEN ANOTHER)' (mch [27, 28] vs base 26)
  [hidden-another] 5thmix st[64] -> 'POPCORN' ANOTHER slot
  [hidden-another-conflict] 5thmix st[65] 'BRAND NEW WORLD': differs from existing ANOTHER (best_hits[130]) -> independent entry 'BRAND NEW WORLD (HIDDEN ANOTHER)'
  [hidden-another-dup] 5thmix st[67] 'LOGICAL DASH': equivalent to existing ANOTHER (best_hits[123], sha1 e4a2c7641f4c) -> dropped
  [hidden-another-dup] 5thmix st[68] 'DEEP IN YOU': equivalent to existing ANOTHER (best_hits[94], sha1 63cf1fc6f2b4) -> dropped
  [hidden-another-dup] 4thmix st[bh49] '20.november': equivalent to existing ANOTHER (4thmix[232], sha1 d48e719cc6d9) -> dropped
  [hidden-another-dup] 4thmix st[bh46] 'Luv to me(english version)': equivalent to existing ANOTHER (4thmix[234], sha1 a9bd2947784e) -> dropped
  [hidden-another] 5thmix st[63] -> 'I LIVE JUST 4 U' ANOTHER slot
  [hidden-another] 5thmix st[62] -> 'CRYMSON' ANOTHER slot
  [hidden-another] 5thmix st[59] -> 'CYCLE' ANOTHER slot
  [hidden-another] 5thmix st[41] -> 'OPERATOR' ANOTHER slot
  [hidden-another] 5thmix st[58] -> 'HIGHER' ANOTHER slot
  [hidden-another] 5thmix st[45] -> 'THE RACE' ANOTHER slot
  [hidden-another-dup] 5thmix st[42] 'DO IT ALL NIGHT': equivalent to existing ANOTHER (best_hits[50], sha1 78cc4111af06) -> dropped
  [hidden-another] 5thmix st[46] -> 'THE ONLY WAY IS UP' ANOTHER slot
  [hidden-another] 5thmix st[61] -> 'FREAKOUT' ANOTHER slot
  [hidden-another] 5thmix st[60] -> 'SYSTEM' ANOTHER slot
  [hidden-another] clubmix st[69] -> 'TAIYO NI HOERO -SHOUGEKI-' ANOTHER slot
  [hidden-another] clubmix st[70] -> 'VENUS ON YOUR SMILE' ANOTHER slot
  [dedup-rescue] 'u gotta groove' (2ndmix) += ['2P_N=best_hits[225]', "2P_N shares ['mch', 'ks_hdr', 'ks_body']"] -> [('1P_N', '2ndmix'), ('2P_N', 'best_hits'), ('2P_H', '2ndmix')]
  [dedup-rescue] 'Do you love me?' (2ndmix) += ['1P_N=3rdmix[68]', '2P_N=3rdmix[69]', "1P_N shares ['mch', 'ks_hdr', 'ks_body']", "2P_N shares ['mch', 'ks_hdr', 'ks_body']"] -> [('1P_N', '3rdmix'), ('1P_H', '2ndmix'), ('2P_N', '3rdmix'), ('2P_H', '2ndmix')]
  [dedup-rescue] 'Acid Bomb' (2ndmix) += ['1P_N=4thmix[190]', '2P_N=4thmix[191]', "1P_N shares ['ks_hdr', 'ks_body']", "2P_N shares ['ks_hdr', 'ks_body']"] -> [('1P_N', '2ndmix'), ('1P_H', '4thmix'), ('2P_N', '2ndmix'), ('2P_H', '4thmix')]
  [dedup-rescue] 'METALGEAR SOLID~Main Theme' (yebisumix) += ['2P_N=3rdmix[41]', "2P_N shares ['mch', 'ks_hdr', 'ks_body']"] -> [('1P_N', 'yebisumix'), ('2P_N', '3rdmix'), ('2P_H', 'yebisumix')]
  [dedup-rescue-entry] 'BRAND NEW WORLD (4thMIX ver.)' independent entry with ['1P_N=4thmix[22]', '2P_N=4thmix[86]', '1P_H=4thmix[85]']
  [dedup-rescue] 'SPACED OUT' (5thmix) += ['1P_N=4thmix[33]', '2P_N=4thmix[34]', "1P_N shares ['mch', 'ks_hdr', 'ks_body']", "2P_N shares ['mch', 'ks_hdr', 'ks_body']"] -> [('1P_N', '4thmix'), ('1P_H', '5thmix'), ('2P_N', '4thmix'), ('2P_H', '5thmix')]
```

## 6. Cross-Disc Deduplication Log (72 dropped duplicates)
```text
  [cross-dedup] 'u gotta groove': KEPT 2ndmix (sid=4, len_q=1464, bga=[16, 17, 18], 1P_notes=84) | DROPPED best_hits (sid=4, len_q=1464, bga=[222, 223, 181], 1P_notes=83)
  [cross-dedup] 'Do you love me?': KEPT 2ndmix (sid=9, len_q=1639, bga=[75, 76, 151], 1P_notes=190) | DROPPED 3rdmix (sid=6, len_q=1639, bga=[66, 67, 5], 1P_notes=158)
  [cross-dedup] 'Do you love me?': KEPT 2ndmix (sid=9, len_q=1639, bga=[75, 76, 151], 1P_notes=190) | DROPPED best_hits (sid=7, len_q=1639, bga=[236, 237, 181], 1P_notes=158)
  [cross-dedup] 'OVERDOSER(romo mix)': KEPT 2ndmix (sid=10, len_q=1601, bga=[60, 61], 1P_notes=167) | DROPPED best_hits (sid=11, len_q=1601, bga=[207, 208, 181], 1P_notes=167)
  [cross-dedup] 'OVERDOSER(ambient mix)': KEPT 2ndmix (sid=10, len_q=1601, bga=[60, 61], 1P_notes=108) | DROPPED best_hits (sid=11, len_q=1601, bga=[207, 208, 181], 1P_notes=108)
  [cross-dedup] 'u gotta groove (Triple Mazin Dub)': KEPT 2ndmix (sid=11, len_q=1531, bga=[149, 150, 151], 1P_notes=146) | DROPPED best_hits (sid=5, len_q=1577, bga=[229, 230, 181], 1P_notes=146)
  [cross-dedup] 'LOVE SO GROOVY': KEPT 2ndmix (sid=14, len_q=1623, bga=[52, 53, 54], 1P_notes=172) | DROPPED 3rdmix (sid=14, len_q=1623, bga=[52, 53, 5], 1P_notes=172)
  [cross-dedup] 'LOVE SO GROOVY (12inch version)': KEPT 2ndmix (sid=14, len_q=1602, bga=[52, 53, 54], 1P_notes=131) | DROPPED 3rdmix (sid=14, len_q=1602, bga=[52, 53, 5], 1P_notes=131)
  [cross-dedup] 'e-motion': KEPT 2ndmix (sid=15, len_q=1531, bga=[36, 37, 38], 1P_notes=99) | DROPPED best_hits (sid=22, len_q=1531, bga=[194, 195, 245], 1P_notes=99)
  [cross-dedup] '20.november(single mix)': KEPT 2ndmix (sid=17, len_q=1637, bga=[24, 25], 1P_notes=305) | DROPPED 3rdmix (sid=16, len_q=1637, bga=[24, 25, 5], 1P_notes=305)
  [cross-dedup] '20.november(single mix)': KEPT 2ndmix (sid=17, len_q=1637, bga=[24, 25], 1P_notes=305) | DROPPED best_hits (sid=29, len_q=1637, bga=[179, 180, 181], 1P_notes=305)
  [cross-dedup] '20.november(radio edit)': KEPT 2ndmix (sid=17, len_q=1632, bga=[24, 25], 1P_notes=182) | DROPPED 3rdmix (sid=16, len_q=1632, bga=[24, 25, 5], 1P_notes=182)
  [cross-dedup] '20.november(radio edit)': KEPT 2ndmix (sid=17, len_q=1632, bga=[24, 25], 1P_notes=182) | DROPPED best_hits (sid=29, len_q=1632, bga=[179, 180, 181], 1P_notes=182)
  [cross-dedup] 'OVERDOSER(Driving Dub mix)': KEPT 2ndmix (sid=18, len_q=1639, bga=[95, 96], 1P_notes=344) | DROPPED best_hits (sid=31, len_q=1639, bga=[215, 216, 181], 1P_notes=344)
  [cross-dedup] 'SKA a go go': KEPT 2ndmix (sid=19, len_q=1644, bga=[133, 134, 77], 1P_notes=363) | DROPPED best_hits (sid=33, len_q=1644, bga=[187, 188, 181], 1P_notes=363)
  [cross-dedup] 'Deep Clear Eyes': KEPT 2ndmix (sid=20, len_q=1639, bga=[102, 103, 104], 1P_notes=280) | DROPPED 3rdmix (sid=17, len_q=1639, bga=[88, 89, 5], 1P_notes=280)
  [cross-dedup] 'Deep Clear Eyes': KEPT 2ndmix (sid=20, len_q=1639, bga=[102, 103, 104], 1P_notes=280) | DROPPED best_hits (sid=34, len_q=1639, bga=[243, 244, 245], 1P_notes=280)
  [cross-dedup] 'Acid Bomb': KEPT 2ndmix (sid=21, len_q=1639, bga=[68, 69, 70], 1P_notes=338) | DROPPED 4thmix (sid=29, len_q=1651, bga=[189, 192], 1P_notes=409)
  [cross-dedup] 'e-motion(2nd MIX)': KEPT 2ndmix (sid=22, len_q=1536, bga=[157, 158, 159], 1P_notes=151) | DROPPED best_hits (sid=57, len_q=1536, bga=[194, 195, 245], 1P_notes=151)
  [cross-dedup] 'Cat Song~Theme of UPA': KEPT yebisumix (sid=4, len_q=1977, bga=[15, 16, 17], 1P_notes=157) | DROPPED best_hits (sid=6, len_q=1977, bga=[251, 252, 253], 1P_notes=157)
  [cross-dedup] 'PAPAYAPA BOSSA': KEPT yebisumix (sid=6, len_q=2021, bga=[56, 57], 1P_notes=146) | DROPPED best_hits (sid=8, len_q=2021, bga=[258, 259], 1P_notes=146)
  [cross-dedup] 'Stop Violence! Herbie Hammock': KEPT yebisumix (sid=9, len_q=1788, bga=[22, 23], 1P_notes=126) | DROPPED 3rdmix (sid=9, len_q=1788, bga=[31, 32, 5], 1P_notes=126)
  [cross-dedup] 'METALGEAR SOLID~Main Theme': KEPT yebisumix (sid=11, len_q=1945, bga=[28, 29, 30], 1P_notes=186) | DROPPED 3rdmix (sid=15, len_q=1945, bga=[38, 39, 5], 1P_notes=182)
  [cross-dedup] 'METALGEAR SOLID~Main Theme': KEPT yebisumix (sid=11, len_q=1945, bga=[28, 29, 30], 1P_notes=186) | DROPPED best_hits (sid=23, len_q=1945, bga=[9, 10, 245], 1P_notes=182)
  [cross-dedup] 'La Bossanova de Fabienne': KEPT yebisumix (sid=12, len_q=2021, bga=[63, 64], 1P_notes=216) | DROPPED 3rdmix (sid=11, len_q=2021, bga=[172, 173, 5], 1P_notes=216)
  [cross-dedup] 'La Bossanova de Fabienne': KEPT yebisumix (sid=12, len_q=2021, bga=[63, 64], 1P_notes=216) | DROPPED best_hits (sid=21, len_q=2021, bga=[153, 154], 1P_notes=216)
  [cross-dedup] 'Believe again HYPER MEGA MIX': KEPT 3rdmix (sid=7, len_q=1674, bga=[3, 4, 5], 1P_notes=219) | DROPPED best_hits (sid=9, len_q=1674, bga=[160, 161], 1P_notes=219)
  [cross-dedup] 'Believe again': KEPT 3rdmix (sid=12, len_q=1674, bga=[124, 125, 5], 1P_notes=162) | DROPPED best_hits (sid=26, len_q=1690, bga=[160, 161], 1P_notes=162)
  [cross-dedup] 'LUV TO ME THIRD-MIX': KEPT 3rdmix (sid=20, len_q=1552, bga=[45, 46, 5], 1P_notes=316) | DROPPED best_hits (sid=43, len_q=1552, bga=[172, 173], 1P_notes=316)
  [cross-dedup] 'Attack the music': KEPT 3rdmix (sid=21, len_q=1675, bga=[59, 60, 5], 1P_notes=327) | DROPPED best_hits (sid=36, len_q=1675, bga=[146, 147], 1P_notes=327)
  [cross-dedup] 'super highway': KEPT 3rdmix (sid=22, len_q=1806, bga=[81, 82, 5], 1P_notes=399) | DROPPED best_hits (sid=35, len_q=1806, bga=[139, 140], 1P_notes=399)
  [cross-dedup] 'NaHaNaHa vs. Gattchoon Battle': KEPT gottamix (sid=10, len_q=2142, bga=[74, 75, 76], 1P_notes=193) | DROPPED best_hits (sid=13, len_q=2142, bga=[313, 314, 315], 1P_notes=193)
  [cross-dedup] 'Hunting for You': KEPT gottamix (sid=11, len_q=1933, bga=[31, 57, 58], 1P_notes=219) | DROPPED best_hits (sid=14, len_q=1933, bga=[287, 283, 284], 1P_notes=219)
  [cross-dedup] 'HUNTING FOR YOU': KEPT 5thmix (sid=9, len_q=1685, bga=[259, 263, 260], 1P_notes=154) | DROPPED 4thmix (sid=9, len_q=1685, bga=[65, 68], 1P_notes=154)
  [cross-dedup] 'Miracle Moon': KEPT gottamix (sid=13, len_q=2134, bga=[137, 138, 139], 1P_notes=278) | DROPPED best_hits (sid=12, len_q=2134, bga=[275, 276, 277], 1P_notes=278)
  [cross-dedup] 'SODA': KEPT 5thmix (sid=15, len_q=1611, bga=[286, 289], 1P_notes=127) | DROPPED 4thmix (sid=15, len_q=1611, bga=[102, 105], 1P_notes=127)
  [cross-dedup] 'SODA': KEPT 5thmix (sid=15, len_q=1611, bga=[286, 289], 1P_notes=127) | DROPPED gottamix (sid=14, len_q=1611, bga=[107, 108], 1P_notes=156)
  [cross-dedup] 'Manmachine plays Jazz ~MIO2~': KEPT gottamix (sid=19, len_q=2023, bga=[145, 146, 147], 1P_notes=381) | DROPPED best_hits (sid=32, len_q=2023, bga=[321, 322, 323], 1P_notes=381)
  [cross-dedup] 'GENOM SCREAMS': KEPT best_hits (sid=40, len_q=2252, bga=[304, 305, 306], 1P_notes=587) | DROPPED gottamix (sid=20, len_q=2252, bga=[15, 16, 17], 1P_notes=587)
  [cross-dedup] 'GENOM SCREAMS': KEPT 5thmix (sid=22, len_q=1652, bga=[322, 325], 1P_notes=407) | DROPPED 4thmix (sid=22, len_q=1652, bga=[144, 147], 1P_notes=407)
  [cross-dedup] 'LUV TO ME(disco mix) version GOTTA': KEPT gottamix (sid=21, len_q=1887, bga=[59, 60], 1P_notes=457) | DROPPED best_hits (sid=42, len_q=1887, bga=[268, 269], 1P_notes=457)
  [cross-dedup] 'HELL SCAPER': KEPT best_hits (sid=38, len_q=1900, bga=[295, 296, 297], 1P_notes=582) | DROPPED gottamix (sid=22, len_q=1900, bga=[1, 2, 3], 1P_notes=582)
  [cross-dedup] 'POPCORN': KEPT 5thmix (sid=28, len_q=1720, bga=[240, 243], 1P_notes=151) | DROPPED 4thmix (sid=6, len_q=1720, bga=[47, 50], 1P_notes=151)
  [cross-dedup] 'RUGGED ASH': KEPT 5thmix (sid=7, len_q=1650, bga=[246, 249], 1P_notes=196) | DROPPED 4thmix (sid=7, len_q=1650, bga=[53, 56], 1P_notes=196)
  [cross-dedup] 'KEEP ON MOVIN`': KEPT 5thmix (sid=8, len_q=1436, bga=[252, 256, 253], 1P_notes=103) | DROPPED 4thmix (sid=8, len_q=1436, bga=[59, 62], 1P_notes=103)
  [cross-dedup] 'PARANOIA MAX -DIRTY MIX-': KEPT 5thmix (sid=10, len_q=1594, bga=[267, 271, 268], 1P_notes=153) | DROPPED 4thmix (sid=10, len_q=1594, bga=[72, 75], 1P_notes=153)
  [cross-dedup] 'PARANOIA MAX -DIRTY MIX-': KEPT 5thmix (sid=10, len_q=1594, bga=[267, 271, 268], 1P_notes=153) | DROPPED best_hits (sid=17, len_q=1594, bga=[133, 136], 1P_notes=153)
  [cross-dedup] 'KAKATTEKONKAI': KEPT 5thmix (sid=11, len_q=1650, bga=[274, 277], 1P_notes=156) | DROPPED 4thmix (sid=11, len_q=1650, bga=[78, 81], 1P_notes=156)
  [cross-dedup] 'BRAND NEW WORLD': KEPT 5thmix (sid=12, len_q=1645, bga=[280, 283], 1P_notes=250) | DROPPED 4thmix (sid=12, len_q=1650, bga=[84, 87], 1P_notes=250)
  [cross-dedup] 'BRAND NEW WORLD': KEPT 5thmix (sid=12, len_q=1645, bga=[280, 283], 1P_notes=250) | DROPPED best_hits (sid=24, len_q=1650, bga=[131, 132], 1P_notes=298)
  [cross-dedup] 'DESTRUCTION': KEPT 5thmix (sid=18, len_q=1650, bga=[298, 301], 1P_notes=128) | DROPPED 4thmix (sid=18, len_q=1650, bga=[120, 123], 1P_notes=128)
  [cross-dedup] 'CHAIN': KEPT 5thmix (sid=19, len_q=1649, bga=[304, 307], 1P_notes=209) | DROPPED 4thmix (sid=19, len_q=1649, bga=[126, 129], 1P_notes=209)
  [cross-dedup] 'WEIGHTED ACTION': KEPT 5thmix (sid=20, len_q=1684, bga=[310, 313], 1P_notes=311) | DROPPED 4thmix (sid=20, len_q=1649, bga=[132, 135], 1P_notes=311)
  [cross-dedup] 'DRUNK MONKY': KEPT 5thmix (sid=21, len_q=1681, bga=[316, 319], 1P_notes=413) | DROPPED 4thmix (sid=21, len_q=1681, bga=[138, 141], 1P_notes=413)
  [cross-dedup] 'LOGICAL DASH': KEPT 5thmix (sid=23, len_q=1587, bga=[329, 332], 1P_notes=437) | DROPPED 4thmix (sid=23, len_q=1587, bga=[151, 154], 1P_notes=437)
  [cross-dedup] 'LOGICAL DASH': KEPT 5thmix (sid=23, len_q=1587, bga=[329, 332], 1P_notes=437) | DROPPED best_hits (sid=51, len_q=1587, bga=[117, 120], 1P_notes=437)
  [cross-dedup] 'SPACED OUT': KEPT 5thmix (sid=24, len_q=1638, bga=[335, 339, 336], 1P_notes=155) | DROPPED 4thmix (sid=24, len_q=1638, bga=[157, 160], 1P_notes=138)
  [cross-dedup] 'DEEP IN YOU': KEPT 5thmix (sid=26, len_q=1654, bga=[348, 352, 349], 1P_notes=327) | DROPPED 4thmix (sid=26, len_q=1654, bga=[169, 172], 1P_notes=327)
  [cross-dedup] 'DEEP IN YOU': KEPT 5thmix (sid=26, len_q=1654, bga=[348, 352, 349], 1P_notes=327) | DROPPED best_hits (sid=55, len_q=1654, bga=[88, 91, 17], 1P_notes=327)
  [cross-dedup] '~nagureo kidding style~(1P) 20.november(single mix)': KEPT 4thmix (sid=27, len_q=1645, bga=[175, 178], 1P_notes=336) | DROPPED best_hits (sid=30, len_q=1645, bga=[74, 77, 17], 1P_notes=336)
  [cross-dedup] '~nagureo kidding style~(2P) 20.november(radio edit)': KEPT 4thmix (sid=27, len_q=1641, bga=[175, 178], 1P_notes=203) | DROPPED best_hits (sid=30, len_q=1641, bga=[74, 77, 17], 1P_notes=203)
  [cross-dedup] '~crack style~ Attack the music': KEPT 4thmix (sid=28, len_q=1675, bga=[182, 185], 1P_notes=380) | DROPPED best_hits (sid=37, len_q=1675, bga=[110, 113, 17], 1P_notes=380)
  [cross-dedup] 'quick master(reform version)': KEPT 4thmix (sid=30, len_q=1851, bga=[196, 199], 1P_notes=181) | DROPPED best_hits (sid=16, len_q=1851, bga=[103, 106], 1P_notes=181)
  [cross-dedup] '20.november': KEPT 4thmix (sid=31, len_q=1688, bga=[175, 178], 1P_notes=250) | DROPPED best_hits (sid=49, len_q=1688, bga=[74, 77, 17], 1P_notes=250)
  [cross-dedup] 'Luv to me(english version)': KEPT 4thmix (sid=32, len_q=1558, bga=[208, 211], 1P_notes=316) | DROPPED best_hits (sid=46, len_q=1558, bga=[65, 68, 17], 1P_notes=316)
  [cross-dedup] 'Believe again(english version)': KEPT 4thmix (sid=33, len_q=1680, bga=[215, 218], 1P_notes=219) | DROPPED best_hits (sid=10, len_q=1680, bga=[96, 99, 17], 1P_notes=219)
  [cross-dedup] 'DO IT ALL NIGHT': KEPT 5thmix (sid=32, len_q=1650, bga=[42, 48, 43], 1P_notes=243) | DROPPED best_hits (sid=20, len_q=1650, bga=[48, 54, 49], 1P_notes=243)
  [cross-dedup] 'R3': KEPT 5thmix (sid=50, len_q=1760, bga=[160, 164], 1P_notes=322) | DROPPED best_hits (sid=44, len_q=1760, bga=[33, 36], 1P_notes=372)
  [cross-dedup] 'PRINCE ON A STAR': KEPT 5thmix (sid=52, len_q=1859, bga=[167, 173, 168], 1P_notes=284) | DROPPED best_hits (sid=45, len_q=1859, bga=[39, 45, 40], 1P_notes=411)
  [cross-dedup] 'OVERBLAST!!': KEPT 5thmix (sid=54, len_q=1554, bga=[384, 387], 1P_notes=218) | DROPPED best_hits (sid=18, len_q=1554, bga=[57, 60], 1P_notes=218)
  [cross-dedup] 'Miracle Moon -L.E.D.LIGHT STYLE MIX-': KEPT 5thmix (sid=56, len_q=2162, bga=[369, 373, 370], 1P_notes=393) | DROPPED best_hits (sid=27, len_q=2162, bga=[16, 20, 17], 1P_notes=393)
  [cross-dedup] 'THE EARTH LIGHT': KEPT 5thmix (sid=57, len_q=1957, bga=[362, 365], 1P_notes=535) | DROPPED best_hits (sid=53, len_q=1957, bga=[25, 28], 1P_notes=535)
```
