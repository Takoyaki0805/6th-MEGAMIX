# Phase 0 解析レポート: PS1『beatmania』全ディスク構造 & 容量実測

ローカル配置済みの PS1『beatmania』BIN イメージ 10 タイトルを対象とした読み取り専用解析結果。
未保有タイトル (`beatmania BEST HITS`, `beatmania featuring DREAMS COME TRUE`, `3rdMIX mini`, `PAL`) は将来検証用スタブとして区別している。

## 1. 検出タイトル一覧 (10 BINs)

| ファイル名 | タイトル | 分類 | 世代 | BOOT EXE | バイナリサイズ | `BMDATA.PAK` | `MCHDATA.PAK` | セーブID候補 |
|---|---|---|---|---|---:|---:|---:|---|
| `3rdMIX.bin` | beatmania APPEND 3rdMIX | comp1 | early | `SLPM_861.84` | 217.11 MB | 18.33 MB | 131.26 MB | - |
| `4thMIX.bin` | beatmania APPEND 4thMIX ~the beat goes on~ | comp2 | mid | `SLPM_862.66` | 303.77 MB | 36.63 MB | 179.29 MB | - |
| `5thMIX.bin` | beatmania APPEND 5thMIX ~Time to get down~ | comp2 | mid | `SLPM_863.22` | 359.56 MB | 49.07 MB | 213.84 MB | `BISLPM-` |
| `6thMIX&CORE.bin` | beatmania 6thMIX + CORE REMIX | base | final | `SLPM_870.12` | 500.64 MB | 39.47 MB | 356.00 MB | `BISLPM-87012-6TH` |
| `beatmania.bin` | beatmania (ARCADE 2ndMIX) | comp1 | early | `SLPM_861.26` | 198.52 MB | 22.89 MB | 110.58 MB | `BISLPM-86126BM-RP` |
| `ClubMIX2.BIN` | beatmania APPEND ClubMIX | cs_original | mid | `SLPM_866.92` | 385.69 MB | 47.26 MB | 234.94 MB | `ISLPM-86` |
| `GOTTAMIX.BIN` | beatmania APPEND GOTTAMIX | cs_original | early | `SLPM_862.29` | 239.04 MB | 15.36 MB | 141.20 MB | - |
| `GOTTAMIX2.BIN` | beatmania APPEND GOTTAMIX2 ~Going Global~ | cs_original | mid | `SLPM_865.74` | 449.69 MB | 44.03 MB | 295.36 MB | `;BISLPM` |
| `THE SOUND OF TOKYO.BIN` | beatmania THE SOUND OF TOKYO | cs_original | mid | `SLPM_867.69` | 231.24 MB | 9.25 MB | 141.60 MB | `BISLPM-86769`, `BISLPM-86769-RP` |
| `YabiusMIX.bin` | beatmania APPEND Yebisu MIX | cs_original | early | `SLPM_861.27` | 118.14 MB | 7.89 MB | 55.74 MB | - |

## 2. `MCHDATA.PAK` 音声・動画セクタ内訳 & 容量見積り (Option A / B 判定材料)

| タイトル | `MCHDATA` 総セクタ | XA Audio (sec) | Video/STR (sec) | Data (sec) | Empty (sec) | XA Audio実容量 (MB) | Video実容量 (MB) | 動画抜き合計 (`BMDATA`+`SYS`+`XA`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| beatmania APPEND 3rdMIX | 67,204 | 64,665 | 0 | 2,539 | 0 | 143.32 | 0.00 | 169.15 MB |
| beatmania APPEND 4thMIX ~the beat goes on~ | 91,796 | 89,200 | 0 | 2,596 | 0 | 197.70 | 0.00 | 244.44 MB |
| beatmania APPEND 5thMIX ~Time to get down~ | 109,484 | 108,262 | 0 | 1,222 | 0 | 239.95 | 0.00 | 296.47 MB |
| beatmania 6thMIX + CORE REMIX | 182,272 | 178,674 | 0 | 3,598 | 0 | 396.00 | 0.00 | 448.49 MB |
| beatmania (ARCADE 2ndMIX) | 56,616 | 54,090 | 0 | 2,526 | 0 | 119.88 | 0.00 | 150.10 MB |
| beatmania APPEND ClubMIX | 120,288 | 116,361 | 0 | 3,927 | 0 | 257.90 | 0.00 | 317.83 MB |
| beatmania APPEND GOTTAMIX | 72,296 | 68,356 | 0 | 3,940 | 0 | 151.50 | 0.00 | 177.10 MB |
| beatmania APPEND GOTTAMIX2 ~Going Global~ | 151,224 | 148,884 | 0 | 2,340 | 0 | 329.98 | 0.00 | 383.97 MB |
| beatmania THE SOUND OF TOKYO | 72,500 | 65,889 | 0 | 6,611 | 0 | 146.03 | 0.00 | 170.62 MB |
| beatmania APPEND Yebisu MIX | 28,540 | 25,005 | 0 | 3,535 | 0 | 55.42 | 0.00 | 72.75 MB |

### 容量予算サマリー（実測 10 タイトル合算）

- **10作合計 `BMDATA.PAK` (重複未除外)**: 290.19 MB (148,577 sectors)
- **10作合計 `MCHDATA` XA Audio (Form2 2324B/sec)**: 2037.67 MB (919,386 sectors)
- **10作合計 `MCHDATA` Video/STR (Form2 2324B/sec)**: 0.00 MB
- **10作合計 動画あり (`BMDATA` + `XA Audio` + `Video` + `Data`)**: **2391.99 MB**
- **10作合計 動画抜き (`BMDATA` + `XA Audio` + `Data`, SYS 1枚分含む概算)**: **2391.99 MB**（計 **1,100,797 セクタ** ≈ 244.6 分）
- **重要発見**: `MCHDATA.PAK` 内に Video/STR セクタは一切存在せず（全10作で 0 セクタ）、容量の大半は **37.8 kHz Stereo 4-bit の XA Audio（BGM）**。PS1 論理上限 `99:59:74`（450,000 セクタ / Mode2 Form2 最大 ~997 MB）に対し、6thMIX 単独で 178,674 XA セクタ（約 2,880 セクタ/曲）を消費しているため、重複除外後約 200〜230 曲を 37.8 kHz のまま 1 枚に収めることは物理上限を超過する。そのため **案B（無劣化 37.8 kHz XA + 8MB拡張不要の 3〜4枚パック）を現実的本命** とし、**案A（1枚一本化）を狙う場合は XA Audio の 18.9 kHz 化（容量半減）＋ 8MB RAM テーブル拡張が必須条件** となる。

## 3. 世代別ファイル & `BMDATA.PAK` 先頭バイト比較

### beatmania APPEND 3rdMIX (`3rdMIX.bin`)
- Main EXE: `SLPM_861.84` | `PC0=0x80018BF0` `t_addr=0x80010000` `t_size=0x30000 (196,608B)` `sp=0x801FFFF0`
- `APPEND.EXE`: `PC0=0x8018000C` `t_addr=0x80180000` `t_size=0x36000`
- EXE内参照ファイル文字列: `A.STR`
- `BMDATA.PAK` 先頭256セクタモード: Form1=256, Form2=0, Data=256, Empty=0
- `BMDATA.PAK` 先頭32B hex: `7E 00 00 00 …`
- `MCHDATA.PAK` 主なストリーム種別: (f=1,ch=2,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):16791, (f=1,ch=3,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):16543, (f=1,ch=0,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):16139, (f=1,ch=1,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):15192, (f=1,ch=0,type=0x08,cod=0x01[non-aud]):2539

### beatmania APPEND 4thMIX ~the beat goes on~ (`4thMIX.bin`)
- Main EXE: `SLPM_862.66` | `PC0=0x80019B2C` `t_addr=0x80010000` `t_size=0x31800 (202,752B)` `sp=0x801FFFF0`
- `APPEND.EXE`: `PC0=0x80180790` `t_addr=0x80180000` `t_size=0x3B800`
- `BMDATA.PAK` 先頭256セクタモード: Form1=256, Form2=0, Data=256, Empty=0
- `BMDATA.PAK` 先頭32B hex: `01 00 00 00 …`
- `MCHDATA.PAK` 主なストリーム種別: (f=1,ch=2,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):22935, (f=1,ch=0,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):22409, (f=1,ch=3,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):22407, (f=1,ch=1,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):21449, (f=1,ch=0,type=0x08,cod=0x01[non-aud]):2596

### beatmania APPEND 5thMIX ~Time to get down~ (`5thMIX.bin`)
- Main EXE: `SLPM_863.22` | `PC0=0x80019B2C` `t_addr=0x80010000` `t_size=0x31800 (202,752B)` `sp=0x801FFFF0`
- `APPEND.EXE`: `PC0=0x80180790` `t_addr=0x80180000` `t_size=0x3E000`
- EXE内セーブ/型番文字列: `BISLPM-`
- `BMDATA.PAK` 先頭256セクタモード: Form1=256, Form2=0, Data=256, Empty=0
- `BMDATA.PAK` 先頭32B hex: `01 00 00 00 …`
- `MCHDATA.PAK` 主なストリーム種別: (f=1,ch=3,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):27355, (f=1,ch=0,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):27207, (f=1,ch=1,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):27204, (f=1,ch=2,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):26496, (f=1,ch=0,type=0x08,cod=0x01[non-aud]):1222

### beatmania 6thMIX + CORE REMIX (`6thMIX&CORE.bin`)
- Main EXE: `SLPM_870.12` | `PC0=0x80013F84` `t_addr=0x80010000` `t_size=0x70000 (458,752B)` `sp=0x801FFFF0`
- EXE内参照ファイル文字列: `BMDATA.PAK`, `MCHDATA.PAK`, `SYS6TH.PAK`, `SYSDATA.PAK`, `\BM6TH.STR;1`
- EXE内セーブ/型番文字列: `BISLPM-87012-6TH`
- `BMDATA.PAK` 先頭256セクタモード: Form1=256, Form2=0, Data=256, Empty=0
- `BMDATA.PAK` 先頭32B hex: `03 00 00 00 …`
- `MCHDATA.PAK` 主なストリーム種別: (f=1,ch=1,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):45544, (f=1,ch=0,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):44750, (f=1,ch=2,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):44365, (f=1,ch=3,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):44015, (f=1,ch=0,type=0x08,cod=0x01[non-aud]):3598

### beatmania (ARCADE 2ndMIX) (`beatmania.bin`)
- Main EXE: `SLPM_861.26` | `PC0=0x80071468` `t_addr=0x80010000` `t_size=0x7C000 (507,904B)` `sp=0x801FFFF0`
- EXE内参照ファイル文字列: `BMDATA.PAK`, `MCHDATA.PAK`, `SYSDATA.PAK`, `\BMMOVE.STR;1`, `\LOGO15XA.STR;1`, `\SYSDATA.PAK;1`, `cdrom:\APPEND.EXE;1`
- EXE内セーブ/型番文字列: `BISLPM-86126BM-RP`
- `BMDATA.PAK` 先頭256セクタモード: Form1=256, Form2=0, Data=256, Empty=0
- `BMDATA.PAK` 先頭32B hex: `DE 00 00 00 …`
- `MCHDATA.PAK` 主なストリーム種別: (f=1,ch=3,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):14144, (f=1,ch=0,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):13749, (f=1,ch=1,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):13478, (f=1,ch=2,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):12719, (f=1,ch=0,type=0x08,cod=0x01[non-aud]):2526

### beatmania APPEND ClubMIX (`ClubMIX2.BIN`)
- Main EXE: `SLPM_866.92` | `PC0=0x80019B2C` `t_addr=0x80010000` `t_size=0x31800 (202,752B)` `sp=0x801FFFF0`
- `APPEND.EXE`: `PC0=0x80180790` `t_addr=0x80180000` `t_size=0x3E000`
- EXE内セーブ/型番文字列: `ISLPM-86`
- `BMDATA.PAK` 先頭256セクタモード: Form1=256, Form2=0, Data=256, Empty=0
- `BMDATA.PAK` 先頭32B hex: `01 00 00 00 …`
- `MCHDATA.PAK` 主なストリーム種別: (f=1,ch=1,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):30055, (f=1,ch=3,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):29420, (f=1,ch=2,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):28874, (f=1,ch=0,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):28012, (f=1,ch=0,type=0x08,cod=0x01[non-aud]):3927

### beatmania APPEND GOTTAMIX (`GOTTAMIX.BIN`)
- Main EXE: `SLPM_862.29` | `PC0=0x80018BF0` `t_addr=0x80010000` `t_size=0x30000 (196,608B)` `sp=0x801FFFF0`
- `APPEND.EXE`: `PC0=0x80180790` `t_addr=0x80180000` `t_size=0x3E800`
- EXE内参照ファイル文字列: `15XA.STR`
- `BMDATA.PAK` 先頭256セクタモード: Form1=256, Form2=0, Data=256, Empty=0
- `BMDATA.PAK` 先頭32B hex: `67 00 00 00 …`
- `MCHDATA.PAK` 主なストリーム種別: (f=1,ch=0,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):18065, (f=1,ch=1,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):17341, (f=1,ch=3,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):17300, (f=1,ch=2,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):15650, (f=1,ch=0,type=0x08,cod=0x01[non-aud]):3940

### beatmania APPEND GOTTAMIX2 ~Going Global~ (`GOTTAMIX2.BIN`)
- Main EXE: `SLPM_865.74` | `PC0=0x80019B2C` `t_addr=0x80010000` `t_size=0x31800 (202,752B)` `sp=0x801FFFF0`
- `APPEND.EXE`: `PC0=0x80180790` `t_addr=0x80180000` `t_size=0x3E000`
- EXE内セーブ/型番文字列: `;BISLPM`
- `BMDATA.PAK` 先頭256セクタモード: Form1=256, Form2=0, Data=256, Empty=0
- `BMDATA.PAK` 先頭32B hex: `01 00 00 00 …`
- `MCHDATA.PAK` 主なストリーム種別: (f=1,ch=1,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):37788, (f=1,ch=0,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):37767, (f=1,ch=2,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):37657, (f=1,ch=3,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):35672, (f=1,ch=0,type=0x08,cod=0x01[non-aud]):2340

### beatmania THE SOUND OF TOKYO (`THE SOUND OF TOKYO.BIN`)
- Main EXE: `SLPM_867.69` | `PC0=0x80012770` `t_addr=0x80010000` `t_size=0xA0800 (657,408B)` `sp=0x801FFFF0`
- EXE内参照ファイル文字列: `BMDATA.PAK`, `MCHDATA.PAK`, `SYSDATA.PAK`, `SYSREADY.PAK`, `\BMTOKYO.STR;1`
- EXE内セーブ/型番文字列: `BISLPM-86769`, `BISLPM-86769-RP`
- `BMDATA.PAK` 先頭256セクタモード: Form1=256, Form2=0, Data=256, Empty=0
- `BMDATA.PAK` 先頭32B hex: `01 00 00 00 …`
- `MCHDATA.PAK` 主なストリーム種別: (f=1,ch=0,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):18115, (f=1,ch=3,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):16379, (f=1,ch=2,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):16259, (f=1,ch=1,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):15136, (f=1,ch=0,type=0x08,cod=0x01[non-aud]):6611

### beatmania APPEND Yebisu MIX (`YabiusMIX.bin`)
- Main EXE: `SLPM_861.27` | `PC0=0x80018BF0` `t_addr=0x80010000` `t_size=0x30000 (196,608B)` `sp=0x801FFFF0`
- `BMDATA.PAK` 先頭256セクタモード: Form1=256, Form2=0, Data=256, Empty=0
- `BMDATA.PAK` 先頭32B hex: `18 00 00 00 …`
- `MCHDATA.PAK` 主なストリーム種別: (f=1,ch=2,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):7131, (f=1,ch=3,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):6786, (f=1,ch=0,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):5643, (f=1,ch=1,type=0x24,cod=0x01[Stereo 37.8kHz 4-bit]):5445, (f=1,ch=0,type=0x08,cod=0x01[non-aud]):3535

## 4. `6thMIX + CORE REMIX` (`SLPM-87012`) 詳細解析

- `BMDATA.PAK`: 41,385,984 bytes (20,208 sectors) | Form1=20208, Form2=0
> (raw dump of 16 lines removed: no game data is kept in this repository)
- `BMDATA.PAK` マジック検索: `{'VAGp': (0, []), 'pGAV': (0, []), 'SEQp': (0, []), 'pQES': (0, [])}`

- `SYS6TH.PAK`: 6,283,264 bytes (3,068 sectors) | Form1=3068, Form2=0
> (raw dump of 8 lines removed: no game data is kept in this repository)

- `MCHDATA.PAK` `file_num` 区間数: 1
  先頭20区間:
  - fnum=  1 rel_lba=     0 secs=182272 (aud=178674, vid=0, dat=3598, emp=0)
  各セクタ種別サンプル:
  - audio (rel_sec=0, sub=01 00 64 01): `0C 0C 0C 0C …`

### `SLPM_870.12` 解析
- PS-X EXE: `PC0=0x80013F84`, `GP0=0x00000000`, `t_addr=0x80010000`, `t_size=0x70000`, `sp=0x801FFFF0`, marker=`Sony Computer Entertainment Inc. for Japan area`
- 注目文字列 (116件, 上位40件):
  - `0x000800` (RAM `0x80010000`): `MCHDATA.PAK`
  - `0x00080C` (RAM `0x8001000C`): `BMDATA.PAK`
  - `0x000818` (RAM `0x80010018`): `SYS6TH.PAK`
  - `0x000824` (RAM `0x80010024`): `SYSDATA.PAK`
  - `0x000870` (RAM `0x80010070`): `..\CDROM.IMG\`
  - `0x000958` (RAM `0x80010158`): `BeatMania FileSystem ( HD ) Init.`
  - `0x000CCC` (RAM `0x800104CC`): `\BM6TH.STR;1`
  - `0x000F88` (RAM `0x80010788`): `       CORE REMIX - ANOTHER 2`
  - `0x000FA8` (RAM `0x800107A8`): `        CORE REMIX - SCRATCH`
  - `0x000FC8` (RAM `0x800107C8`): `        CORE REMIX - ANOTHER`
  - `0x000FE8` (RAM `0x800107E8`): `       CORE REMIX - SELECTION`
  - `0x001008` (RAM `0x80010808`): `       CORE REMIX - RHYTHMIC`
  - `0x001028` (RAM `0x80010828`): `        CORE REMIX - TECHNO`
  - `0x001044` (RAM `0x80010844`): `         CORE REMIX - VOCAL`
  - `0x001060` (RAM `0x80010860`): `           6thMIX - S & T`
  - `0x00107C` (RAM `0x8001087C`): `          6thMIX - AM-EAST`
  - `0x001098` (RAM `0x80010898`): `         6thMIX - HI-SPEED`
  - `0x0010B4` (RAM `0x800108B4`): `           6thMIX - SPECIAL`
  - `0x0010D0` (RAM `0x800108D0`): `         6thMIX - SELECTION`
  - `0x0010EC` (RAM `0x800108EC`): `          6thMIX - RHYTHMIC`
  - `0x001108` (RAM `0x80010908`): `           6thMIX - TECHNO`
  - `0x001124` (RAM `0x80010924`): `           6thMIX - VOCAL`
  - `0x0011FE` (RAM `0x800109FE`): ` "#$&')*,-/0235679:<=?@ACDFGIJKMNPQSTUWXY[\^_`bcefgijkmnoqrsuvwyz{|~`
  - `0x002194` (RAM `0x80011994`): `Lonely Man -Sunaga t' Experience's mix-`
  - `0x0021C8` (RAM `0x800119C8`): `Bad City -readymade 524 mix-`
  - `0x0021E8` (RAM `0x800119E8`): `Ain't it good  -2001 South LONDON MIX-`
  - `0x0022E4` (RAM `0x80011AE4`): `HARDCORE DRUM'N'BASS`
  - `0x002334` (RAM `0x80011B34`): `MIXTURE`
  - `0x002370` (RAM `0x80011B70`): `STAY WITH ME(BIGBEAT MIX)`
  - `0x0023A4` (RAM `0x80011BA4`): `SKACORE`
  - `0x0023AC` (RAM `0x80011BAC`): `SKA a go go(SKA CORE MIX)`
  - `0x002420` (RAM `0x80011C20`): `KONAMIX`
  - `0x002428` (RAM `0x80011C28`): `Salamander Beat Crush mix(CRASH MIX)`
  - `0x002450` (RAM `0x80011C50`): `OVERDOSER(FLOTAGE MIX)`
  - `0x002474` (RAM `0x80011C74`): `Acid Bomb(LATINIZE MIX)`
  - `0x00248C` (RAM `0x80011C8C`): `greed eater(DEAL WITH IT MIX)`
  - `0x0024B8` (RAM `0x80011CB8`): `2 gorgeous 4 U(EMULATE MIX)`
  - `0x0024E0` (RAM `0x80011CE0`): `u gotta groove(FUTURE LATIN MIX)`
  - `0x002504` (RAM `0x80011D04`): `LOVE SO GROOVY(SLEEP MIX)`
  - `0x00252C` (RAM `0x80011D2C`): `DJ-BATTLE(JODLER MIX)`

- 単調増加セクタテーブル候補 (`MCHDATA`範囲, 要素数30以上): 6件
  - stride= 4 count= 40 file_off=`0x06C154` ram=`0x8007B954` first5=[0, 2, 4, 7, 10] last5=[123, 124, 125, 126, 127]
  - stride= 4 count= 73 file_off=`0x06C230` ram=`0x8007BA30` first5=[0, 267, 283, 300, 318] last5=[12844, 13608, 14416, 15276, 16182]
  - stride= 4 count= 35 file_off=`0x06C358` ram=`0x8007BB58` first5=[35, 38, 40, 42, 45] last5=[200, 212, 225, 238, 252]
  - stride= 8 count= 37 file_off=`0x06C230` ram=`0x8007BA30` first5=[0, 283, 318, 357, 401] last5=[10194, 11442, 12844, 14416, 16182]
  - stride= 8 count= 36 file_off=`0x06C234` ram=`0x8007BA34` first5=[267, 300, 337, 378, 425] last5=[9622, 10800, 12122, 13608, 15276]
  - stride=20 count= 90 file_off=`0x06AD00` ram=`0x8007A500` first5=[1618, 1679, 2142, 2143, 3438] last5=[40606, 41541, 41891, 42277, 43071]
- 単調増加セクタテーブル候補 (`BMDATA`範囲, 要素数30以上): 6件
  - stride= 4 count= 40 file_off=`0x06C154` ram=`0x8007B954` first5=[0, 2, 4, 7, 10] last5=[123, 124, 125, 126, 127]
  - stride= 4 count= 73 file_off=`0x06C230` ram=`0x8007BA30` first5=[0, 267, 283, 300, 318] last5=[12844, 13608, 14416, 15276, 16182]
  - stride= 4 count= 35 file_off=`0x06C358` ram=`0x8007BB58` first5=[35, 38, 40, 42, 45] last5=[200, 212, 225, 238, 252]
  - stride= 8 count= 37 file_off=`0x06C230` ram=`0x8007BA30` first5=[0, 283, 318, 357, 401] last5=[10194, 11442, 12844, 14416, 16182]
  - stride= 8 count= 36 file_off=`0x06C234` ram=`0x8007BA34` first5=[267, 300, 337, 378, 425] last5=[9622, 10800, 12122, 13608, 15276]
  - stride=20 count= 42 file_off=`0x06AD00` ram=`0x8007A500` first5=[1618, 1679, 2142, 2143, 3438] last5=[18417, 18813, 18862, 19423, 20033]

## 5. 未保有タイトル（スタブ登録済み）

- **beatmania 3rdMIX mini** (SLPM-86156): カテゴリ=`comp1`, 世代=`early` — Demo/mini disc; not present in local binary folder.
- **beatmania BEST HITS** (SLPM-86564, SLPM-86596): カテゴリ=`comp2`, 世代=`mid` — Not owned by author yet; keep parser/converter stub ready for future verification.
- **beatmania featuring DREAMS COME TRUE** (SLPM-86551, SLPM-86597): カテゴリ=`cs_original`, 世代=`mid` — Not owned by author yet; keep parser/converter stub ready for future verification.
- **beatmania (European Edition / PAL)** (SLES-02096): カテゴリ=`reference`, 世代=`pal` — PAL reference title.
