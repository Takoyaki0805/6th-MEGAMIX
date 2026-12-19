# 6th&CORE MEGAMIX

A builder and patcher that merges **every song of all twelve PS1 5-key beatmania discs** into **one CD and one song list**, running on the engine of the last release, *beatmania 6thMIX + CORE REMIX* (SLPM-87012).

**User guide: [English](docs/guide-en.md) / [日本語](docs/guide-ja.md)**

> [!WARNING]
> **This is the `cdr` branch: an experimental build for the adventurous who want to boot it on a real PS1.** It adds `tools/build_cdr.py`, which makes an image with mono music that fits on a 74-minute CD-R. It has not been tested on real hardware. For the regular build, use the [`main` branch](https://github.com/Takoyaki0805/6th-MEGAMIX/tree/main).

> [!IMPORTANT]
> - This is an unofficial fan project. It is not affiliated with or endorsed by KONAMI / BEMANI. The tool is free.
> - This repository contains **no game data**: no disc images, audio, graphics, charts or executables. The tool builds the image on your PC from disc images you supply.
> - Use discs that you own and obtained legitimately. **Do not distribute the images you build.**
> - "beatmania" and "BEMANI" are trademarks of Konami Digital Entertainment. "PlayStation" is a trademark of Sony Interactive Entertainment. Other trademarks belong to their owners.
> - Please don't contact KONAMI about this project. Report problems in this repository's Issues.

---

## Features

| | |
|---|---|
| Discs | All 12: 2ndMIX, Yebisu MIX, 3rdMIX, GOTTAMIX, 4thMIX, 5thMIX, BEST HITS, GOTTAMIX2, ClubMIX, featuring DREAMS COME TRUE, THE SOUND OF TOKYO, 6thMIX + CORE REMIX |
| Songs | **299** (62 from 6th + 237 from the older discs), including hidden ANOTHERs, BEST HITS-only ANOTHERs and charts the original menus never showed |
| Content | Charts, keysounds, BGA (all three layers) and 2P-side audio. Songs that appear on several discs are merged by comparing the charts, so nothing is lost |
| Size | 448,026 / 450,000 sectors (one CD image). A **CD-R version** with mono music is 315,050 sectors and fits on a 74-minute CD-R |
| Memory | **Runs on the standard 2 MB RAM** (no 8 MB emulator setting needed) |
| Song select | Every song in one list, sortable by mix and filterable by mix |
| Difficulties | The older discs' songs keep their original NORMAL / HARD / ANOTHER layout. Difficulties a song doesn't have are hidden on the song select screen |
| SURVIVAL | Every song back to back, from the main menu (**only when built from all 12 discs**) |
| Scores | Scores of the older discs' songs are saved to the memory card too (a separate 4-block file; the original 6th save is untouched) |

### Added menus
On the song select screen, press SELECT to open OPTION, then press **START** to switch to the added menus. Each press of START moves OPTION → MOD MENU → UI CUSTOMIZE → OPTION. Settings are saved to the memory card.

- **MOD MENU**
  - VERSION: filter the song list by mix
  - UNLOCK ALL: unlock hidden songs and remove the per-stage song limits
  - RANDOM: MIRROR / RANDOM / R-RANDOM / S-RANDOM (S-RANDOM works per note, and keysounds follow the notes)
  - HI-SPEED: fine-grained scroll speed
  - GAUGE: A-EASY / EASY / HARD / EX-HARD / HAZARD
  - SUDDEN+ / HIDDEN+: lane covers
- **UI CUSTOMIZE**
  - SELECT BGM: use another mix's song-select music
- **RECORDS**: records for every song, including the older discs' songs

### Difficulties
The older discs' songs follow the original releases (checked against the RemyWiki song lists):
- Mixes with one level per song (2ndMIX, Yebisu MIX, 3rdMIX, GOTTAMIX, BEST HITS, GOTTAMIX2) have NORMAL only, except songs that also had a hard version, which is under HARD.
- 4thMIX, 5thMIX, ClubMIX, featuring DREAMS COME TRUE and THE SOUND OF TOKYO have NORMAL / HARD / ANOTHER as on the disc. BONUS EDIT songs and hidden charts that were HARD-only or ANOTHER-only stay that way, and GOTTAMIX2's BONUS EDIT songs (the completeMIX 2 ANOTHER songs) are ANOTHER only.
- A difficulty a song doesn't have is hidden, and a song without NORMAL starts on the lowest difficulty it has.

### During play (LIVE HI-SPEED / LIVE COVER)
- If HI-SPEED is on when a song starts: hold **START** and press a white key (1 / 3 / 5) to raise the speed by 0.25, or a black key (2 / 4) to lower it (x1.00 to x8.00). The new value is kept for the next song.
- If SUDDEN+ or HIDDEN+ is on: hold **START** and spin the turntable to move the cover. With both on, press START twice to switch which one moves.
- While START is held, the hi-speed, white number and green number are shown.
- While any of these is on, giving up (FREE mode) takes **SELECT + START** held instead of START alone.

### SURVIVAL (all 12 discs only)
Built only when all 12 discs are used. Choose **SURVIVAL** on the main menu (it takes the place of DISC CHANGE, which this disc doesn't need; the logo comes from 5thMIX), join with START on the mode select screen as usual and pick any mode.
- Every song once, in mix order (older discs first, then 6th / CORE REMIX), each on its lowest difficulty. The 2P-side songs of 2ndMIX's and 4thMIX's 1P / 2P pairs are left out, so it's 294 songs, about 10 hours.
- The gauge follows EXPERT+: it carries over between songs, and the run ends when it runs out.
- The course screen shows EXPERT+'s stage numbers (they cycle 1 to 9), and the menu item has no description line.
- With fewer than 12 discs, the menu keeps DISC CHANGE as it is in the original game.

---

## Requirements

- **Python 3** (standard library only; no extra packages). Developed with Python 3.15.
- **Raw `.bin` images of your discs** (2352 bytes per sector). **6thMIX + CORE REMIX is required**; the other 11 are optional, and songs of missing discs are left out.

| `disc_id` | Example file name | Title |
|---|---|---|
| `2ndmix` | `beatmania.bin` | beatmania (ARCADE 2ndMIX) |
| `yebisumix` | `YebisuMIX.bin` | beatmania APPEND Yebisu MIX |
| `3rdmix` | `3rdMIX.bin` | beatmania APPEND 3rdMIX |
| `gottamix` | `GOTTAMIX.BIN` | beatmania APPEND GOTTAMIX |
| `4thmix` | `4thMIX.bin` | beatmania APPEND 4thMIX |
| `5thmix` | `5thMIX.bin` | beatmania APPEND 5thMIX |
| `best_hits` | `BEST HITS.BIN` | beatmania BEST HITS |
| `gottamix2` | `GOTTAMIX2.BIN` | beatmania APPEND GOTTAMIX2 |
| `clubmix` | `ClubMIX.BIN` | beatmania APPEND ClubMIX |
| `dreams_come_true` | `featuring DREAMS COME TRUE.bin` | beatmania featuring DREAMS COME TRUE |
| `sound_of_tokyo` | `THE SOUND OF TOKYO.BIN` | beatmania THE SOUND OF TOKYO |
| `6th_core` | `6thMIX&CORE.bin` | beatmania 6thMIX + CORE REMIX (the base) |

File names don't matter. Every `.bin` in the source folder (including subfolders) is identified by the SHA-1 of its executable (expected values in [tools/source_discs.py](tools/source_discs.py)). A different release or a bad rip is reported as not found, together with the files that didn't match. Compressed formats such as CHD are not supported.

---

## Quick start

1. Put your `.bin` images in a folder named `source/`. To use another folder, pass `--source-dir <folder>` or set the `BM_SOURCE_DIR` environment variable.
2. Build:
   ```sh
   python tools/build_megamix_iso.py
   ```
   This writes `work/master/MEGAMIX.cue`, `MEGAMIX_disc.bin` (about 1 GB) and a JSON build report, then reads the whole image back to check it. Converted music is cached in `work/cache/`, so later builds are faster.
3. Open the `.cue` in your emulator.

See the [user guide](docs/guide-en.md) for step-by-step instructions and troubleshooting.

### Building from some of the discs
- With fewer than 12 discs, the tool first rebuilds the song list from the discs it finds (`work/master/<prefix>_manifest.json`). Songs of missing discs are left out, and MOD MENU's VERSION and UI CUSTOMIZE's SELECT BGM only list the mixes you have.
- For songs that appear on several discs, the assets are chosen again from the discs you have.
- To use only some of the discs you have, pass for example `--discs 2ndmix,5thmix` (`disc_id`s from the table above; 6thMIX + CORE REMIX is always used).

Scores and settings go to a separate 4-block file (`BISLPM-87012-MEG`), not the original 6th save. Back up your memory card (the emulator's memory card file) before you play. If you rebuild with a different set of discs, the older discs' scores don't carry over; on the same memory card they may disappear or move to other songs. Use one memory card per disc set.

### CD-R version (experimental, for real hardware)
The regular image doesn't fit on a CD-R. To burn one, build the version with all music in mono:
```sh
python tools/build_cdr.py
```
- This writes `work/master/MEGAMIX_CDR.cue`: about 315,000 sectors (about 740 MB) with all 12 discs, which fits on a 74-minute CD-R.
- Every song, chart, keysound and BGA is included; only the music becomes mono. `--discs`, `--out-dir` and `--prefix` work as in the regular build.
- Burn the `.cue` as a raw MODE2/2352 image, disc-at-once.
- Booting a CD-R on a real console needs a boot method on the console side. **Not tested on real hardware: try it at your own risk.**

### Compatibility notes
- Tested only in **DuckStation**. Not tested on real hardware.
- The regular image is sized for about 100 minutes (450,000 sectors), so it doesn't fit on a standard 80-minute CD-R (use the CD-R version above).
- To fit on one disc, the music is converted to 18.9 kHz (regular image: 293 streams stereo, 140 mono; CD-R version: all 433 mono).
- Some charts (such as BEST HITS's hidden ANOTHERs) have no level on the original discs, so their difficulty isn't shown correctly.

---

## How it works

- **Song data**: each disc's BMDATA (charts, keysounds, BGA) is converted to the 6th format and packed into one BMDATA.PAK. BGA draw commands (BGA1) and sprites (BGA2) are converted between generations, and each BGA image (BGA0) is checked by unpacking it the same way 6th does.
- **Music**: each disc's XA audio is converted to 18.9 kHz and packed into two zones ([tools/xa_transcoder.py](tools/xa_transcoder.py)).
- **Executable patches**: an area is appended to SLPM_870.12, which the BIOS loads along with it; the song tables and new code live there. Song numbers are widened from 1 byte to 2, and the arrays sized for 62 songs are extended to every song. Titles of the older discs' songs are drawn in-game from 6th's font parts.
- **Memory**: to fit in 2 MB, a build with measuring hooks (`--measure`) recorded the real memory use, and the sprite-bank buffer, which was never fully used, was shrunk.
- **Disc**: ISO9660 and CD-ROM XA (Mode 2 Form 1/2), including EDC/ECC, are written by the tool itself ([tools/psx_iso.py](tools/psx_iso.py), [tools/psx_edc_ecc.py](tools/psx_edc_ecc.py)).

### Main tools

| File | Role |
|---|---|
| [tools/build_megamix_iso.py](tools/build_megamix_iso.py) | Builds the image (entry point) |
| [tools/build_cdr.py](tools/build_cdr.py) | Builds the CD-R version (all music mono, fits a 74-minute CD-R) |
| [tools/source_discs.py](tools/source_discs.py) | Finds and identifies the source disc images |
| [tools/extract_all_songs.py](tools/extract_all_songs.py) / [tools/build_manifest.py](tools/build_manifest.py) | Extract songs and assets from the 12 discs, merge duplicates and write the song list |
| [tools/phase4_songs.py](tools/phase4_songs.py) | Lifts the song limit, one song list for every song, score saving |
| [tools/phase4_mod.py](tools/phase4_mod.py) / [tools/phase4_selbgm.py](tools/phase4_selbgm.py) | MOD MENU / UI CUSTOMIZE |
| [tools/bga_converter.py](tools/bga_converter.py) / [tools/konami_lzss.py](tools/konami_lzss.py) | BGA conversion, LZSS decompression |
| [tools/xa_transcoder.py](tools/xa_transcoder.py) | XA ADPCM conversion |
| [tools/mips_asm.py](tools/mips_asm.py) / [tools/mips_disasm.py](tools/mips_disasm.py) | Small MIPS assembler / disassembler for the patches |
| [tools/phase4_measure.py](tools/phase4_measure.py) / [tools/read_measure_state.py](tools/read_measure_state.py) | Memory-use measurement (diagnostics) |

### Documents (mostly in Japanese)

| File | Contents |
|---|---|
| [docs/master_song_manifest.md](docs/master_song_manifest.md) / [.json](docs/master_song_manifest.json) | The 299-song list and its size breakdown (the build input) |
| [docs/all_songs_catalog.md](docs/all_songs_catalog.md) | Every song extracted from the 12 discs |
| [docs/6th_decoded_formats.md](docs/6th_decoded_formats.md) / [docs/6th_structure.md](docs/6th_structure.md) / [docs/6th_ui_spec.md](docs/6th_ui_spec.md) | 6thMIX + CORE REMIX data formats, structure and UI |
| [docs/legacy_discs_spec.md](docs/legacy_discs_spec.md) / [docs/format_spec.md](docs/format_spec.md) | Format differences between the older generations |
| [docs/phase4_investigation.md](docs/phase4_investigation.md) | Notes on lifting the song limit |
| [docs/hidden_another_brother_plan.md](docs/hidden_another_brother_plan.md) | How hidden charts are included |
| [docs/chart_slot_params.md](docs/chart_slot_params.md) | Per-chart volume parameters |

---

## Changes

### v1.1.0
- **Difficulties**: the older discs' songs keep the NORMAL / HARD / ANOTHER layout of their original releases, and difficulties a song doesn't have are hidden.
- **SURVIVAL** (all 12 discs only): every song back to back with the EXPERT+ gauge, from the main menu.
- **LIVE HI-SPEED / LIVE COVER**: change the hi-speed and move the lane covers during play.
- Song titles: THE SOUND OF TOKYO's titles are corrected, and Yebisu MIX / 3rdMIX titles whose artist name continues on a second line (Body, I.C.B., Stop Violence! and others) no longer carry part of the artist.

### v1.0.x
- v1.0.0: first release.
- v1.0.1: source discs recognised by content (any file name), the release image built by default, English README and user guides.
- v1.0.2: VERSION filter fix, link to the experimental CD-R build.

---

## Reporting bugs
Please use GitHub Issues. These details help:
- the emulator and its version, and the RAM setting (8 MB on or off);
- the commit you built (`git rev-parse --short HEAD`, or the release version) and the result printed at the end of the build (attach `work/master/*_build_report.json` if you have it);
- where it happened (song, mix, difficulty, MOD settings) and how to reproduce it.

Don't attach disc images or files that contain game data, such as save states or memory card files.

## Credits
This project was made together with [Claude](https://claude.com/claude-code), Anthropic's AI. Claude did much of the format analysis, the disassembly and reading of 6th's executable, and the implementation of the tools and patches. The author set the direction and tested everything in DuckStation.

- [EMPRESS MEGAMIX](https://github.com/marysiamzawka/empress-megamix), a fan project that merges songs into PS2 beatmania IIDX 16 EMPRESS, showed the way: a builder that works only from the user's own discs, and its notices. Thanks to its author.
- Song titles, artists and the original difficulty layouts were checked against [RemyWiki](https://remywiki.com/).

## License
The tools and documents are under the [MIT License](LICENSE). The game data and its copyrights belong to their owners.
