# 6th&CORE MEGAMIX user guide

[日本語](guide-ja.md)

This guide takes you from your own PS1 beatmania disc images to an all-songs disc image (`.cue` / `.bin`) that you can play in an emulator.

> [!IMPORTANT]
> This is an unofficial fan project. It is not affiliated with or endorsed by KONAMI / BEMANI. Trademarks belong to their owners. The tool is free.
>
> This tool contains no game data. Use discs that you own and obtained legitimately. **Do not distribute the image you build.**

---

## 1. What you need

- **A Windows, macOS or Linux PC** (the examples below are for Windows).
- **Python 3** (free). No extra packages are needed. The author uses Python 3.15.
- **Images of your discs** as raw `.bin` files (2352 bytes per sector, the `.bin` from a `.cue` / `.bin` rip).
  - **beatmania 6thMIX + CORE REMIX is required.** It is the base of the build.
  - The other 11 discs are optional. Songs from a missing disc are left out.
  - File names don't matter. The tool identifies each disc by its contents.
  - CHD, ISO and compressed files are not supported. Convert them back to `.bin` first.
- **About 3 GB of free space**: the finished image is about 1 GB, and the converted-music cache is about 1 GB.
- **An emulator.** Only [DuckStation](https://www.duckstation.org/) has been tested.

Supported discs:

| Disc | Note |
|---|---|
| beatmania 6thMIX + CORE REMIX | **required** |
| beatmania (ARCADE 2ndMIX) | |
| beatmania APPEND Yebisu MIX | |
| beatmania APPEND 3rdMIX | |
| beatmania APPEND GOTTAMIX | |
| beatmania APPEND 4thMIX | |
| beatmania APPEND 5thMIX | |
| beatmania BEST HITS | |
| beatmania APPEND GOTTAMIX2 | |
| beatmania APPEND ClubMIX | |
| beatmania featuring DREAMS COME TRUE | |
| beatmania THE SOUND OF TOKYO | |

The tool supports one release of each disc. A different release, or a bad rip, is reported as "not found".

---

## 2. Install Python

1. Download Python 3 from <https://www.python.org/downloads/> and install it.
2. Open a Command Prompt and type the command below. If it prints a version number, Python is ready.
   ```bat
   py --version
   ```
   On macOS or Linux, use `python3` instead of `py`, here and in the rest of this guide.

## 3. Download the tool

Open **Releases** on the GitHub page, download "Source code (zip)" for the latest release, and extract it anywhere. If you use Git, `git clone` works too.

The rest of this guide calls the extracted folder (the one with `README.md` and the `tools` folder) "the tool folder".

## 4. Put your disc images in place

Create a folder named `source` inside the tool folder, and put the `.bin` of every disc you have into it.

```
6th-MEGAMIX/
├─ README.md
├─ tools/
└─ source/                    ← create this
   ├─ 6thMIX&CORE.bin         ← any name works
   ├─ beatmania 2nd.bin
   ├─ 4th/ 4thMIX.bin         ← subfolders are fine
   └─ …
```

If your images are somewhere else, add `--source-dir "D:\beatmania"` to the command in step 5 instead of moving them.

## 5. Build

1. Open the tool folder in Explorer, type `cmd` in the address bar and press Enter. A Command Prompt opens in that folder.
2. Run this command:
   ```bat
   py tools\build_megamix_iso.py
   ```
3. When `[DONE]` is printed, the build is finished. The files are in `work\master`:
   - `MEGAMIX.cue` is the file you open in the emulator.
   - `MEGAMIX_disc.bin` is the image itself, about 1 GB.
   - `MEGAMIX_build_report.json` is a build log. You don't need it to play.

Notes:
- The first build takes a while to convert the music; how long depends on your PC. The results are kept in `work\cache`, so later builds are faster.
- At the end of each build, the tool reads back what it wrote and checks it.
- If you don't have all 12 discs, the tool rebuilds the song list from the discs you have before building.
- To use only some of your discs, add for example `--discs 2ndmix,5thmix`. The names are the `disc_id`s in the [README](../README.md) table. 6thMIX + CORE REMIX is always used.
- To change where the image is written, add `--out-dir "D:\MEGAMIX"`. To change its file name, add `--prefix NAME`.

### Build the CD-R version (experimental, for real hardware)
The regular image needs about 100 minutes of disc space, so it doesn't fit on a CD-R. To burn a CD-R, build the version with all music in mono:
```bat
py tools\build_cdr.py
```
- This writes `work\master\MEGAMIX_CDR.cue`. With all 12 discs it is about 315,000 sectors (about 740 MB) and fits on a 74-minute CD-R.
- Every song, chart, keysound and BGA is included. The only difference is that the music is mono.
- `--discs`, `--out-dir` and `--prefix` work the same way as in the regular build.
- To burn it, open the `.cue` and write it as a raw image (MODE2/2352), disc-at-once (for example with ImgBurn).
- Booting a CD-R on a real console needs a separate boot method on the console side. **It hasn't been tested on real hardware: try it at your own risk.**

## 6. Play

1. Open `MEGAMIX.cue` (or `MEGAMIX_CDR.cue` for the CD-R version) in DuckStation (for example with "Start File").
2. You don't need the 8 MB RAM setting. The image runs on the standard 2 MB.

### Memory card
- Scores and settings are saved in a separate 4-block file, `BISLPM-87012-MEG`. The original 6th save is not touched.
- **Back up your memory card file before you play.**
- If you rebuild with a different set of discs, the scores of the older mixes' songs don't carry over. On the same memory card they may disappear or show up on other songs. Use a separate memory card for each disc set.

### Extra menus
On the song select screen, press SELECT to open OPTION, then press **START** to switch to the extra menus. Each press of START moves OPTION → MOD MENU → UI CUSTOMIZE → OPTION. Settings are saved to the memory card.

| Menu | Item | What it does |
|---|---|---|
| MOD MENU | VERSION | Show only the songs of the mixes you choose |
| | UNLOCK ALL | Unlock hidden songs and remove the per-stage song limits |
| | RANDOM | MIRROR / RANDOM / R-RANDOM / S-RANDOM |
| | HI-SPEED | Fine-grained scroll speed |
| | GAUGE | A-EASY / EASY / HARD / EX-HARD / HAZARD |
| | SUDDEN+ / HIDDEN+ | Lane covers |
| UI CUSTOMIZE | SELECT BGM | Use another mix's song-select music |

### Difficulties
The older discs' songs keep the NORMAL / HARD / ANOTHER layout of their original release. Mixes with one level per song (2ndMIX, Yebisu MIX, 3rdMIX, GOTTAMIX, BEST HITS, GOTTAMIX2) have NORMAL only. A difficulty a song doesn't have is hidden on the song select screen, and a song without NORMAL starts on the lowest difficulty it has.

### During play
- With HI-SPEED on as the song starts: hold **START** + white key (1 / 3 / 5) = faster, + black key (2 / 4) = slower.
- With SUDDEN+ or HIDDEN+ on: hold **START** + turntable = move the cover. With both on, press START twice to switch which one moves.
- Holding START shows the hi-speed, white number and green number.
- While any of these is on, giving up takes **SELECT + START** held (instead of START alone).

### SURVIVAL (all 12 discs only)
If you built from all 12 discs, the main menu shows **SURVIVAL** (with 5thMIX's logo) where DISC CHANGE was. It plays every song once, back to back, with the EXPERT+ gauge. The 2P-side songs of 2ndMIX's and 4thMIX's 1P / 2P pairs are left out. Join with START on the mode select screen and pick any mode. It takes about 10 hours. With fewer discs, DISC CHANGE works as in the original game.

---

## Troubleshooting

| Message or problem | What to do |
|---|---|
| `py` is not found | Reinstall Python with "Add python.exe to PATH" ticked, or try `python` instead. |
| `source discs not found` | The listed discs weren't found. Check that you put the `.bin` files (not the `.cue`) in the right folder. The tool also lists the files that didn't match, and why. |
| `not one of the supported pressings` | This is a release the tool doesn't support, or a bad rip. Try another rip. |
| `not a raw 2352-byte/sector PS1 data image` | The file isn't a raw `.bin`. It may be an ISO (2048 bytes per sector) or an audio track. |
| `6thMIX + CORE REMIX ... is required` | The 6thMIX + CORE REMIX image wasn't found. |
| It won't fit on a CD-R | The regular image needs about 100 minutes (450,000 sectors), so it doesn't fit on a CD-R. Build the [CD-R version](#build-the-cd-r-version-experimental-for-real-hardware) instead. |
| Some charts show the wrong difficulty | Some charts, such as BEST HITS's hidden ANOTHERs, have no level on the original discs either. |

Please report bugs in the GitHub Issues (see "Reporting bugs" in the [README](../README.md)). Don't attach disc images or files that contain game data, such as save states or memory cards.
