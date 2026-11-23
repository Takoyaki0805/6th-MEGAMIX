# 隠し譜面（`5thMIX` KCET ANOTHER / BROTHER・`ClubMIX` HIDDEN ANOTHER）無欠損収録計画

> 対象: [tools/extract_all_songs.py](../tools/extract_all_songs.py), [tools/build_manifest.py](../tools/build_manifest.py), [docs/master_song_manifest.json](./master_song_manifest.json)  
> 策定日: `2026-11-22` / 方針: **方法2（ 3 枠統合 ＋ 衝突譜面の独立エントリ化＋新規 `MCH` の Zone 2 配置）**

---

## 1. 決定方針（なぜ独立エントリ化にするのか）

`SLPM_870.12` (`6thMIX + CORE REMIX`) の 136B 曲マスター構造体は、1 曲につき **最大 3 難易度枠 (`NORMAL` / `HARD` / `MANIAC[ANOTHER]`)** のみを保持する。  
そのため、`5thMIX` 等の **4 譜面構成曲（通常＋低難易度／ANOTHER＋KCET ANOTHER・BROTHER 等）** を単純に同じ `ANOTHER` スロットへ差し込むと既存 ANOTHER が上書きされて欠損する。

本プロジェクトの最優先原則（**曲・譜面の欠損ゼロ**）に従い、以下のルールで収録する：

1. **合計 3 難易度枠以内に収まる曲**:
   - 1 曲構造体の `NORMAL` / `HARD` / `ANOTHER` の 3 枠へ統合する（`5thmix st[69..99]` の低難易度譜面をベースに `NORMAL -> HARD -> ANOTHER` 順へ並べる等、1 曲にまとめる）。
2. **既存 ANOTHER と衝突する `KCET ANOTHER` / `BROTHER` 等（4 譜面目以降、または専用 `MCH` 音源を持つ別バージョン）**:
   - **既存 ANOTHER を上書きせず、BGA・キー音・BGM をベース曲と共有する独立エントリ**（例: `曲名 [KCET ANOTHER]` / `曲名 [BROTHER]`）として収録する（`6thMIX` 純正の `LONG Ver.` や `THE SOUND OF TOKYO` の `(ANOTHER)` 方式と同等）。
   - BGA0/1/2 や同一キー音・同一 `MCH` は再利用されるため、同音源譜面なら追加容量はチャート数セクタ（約 2〜6 KB）のみ。
3. **新規に出現する専用 `MCH` ストリーム（計 6 本）**:
   - 既存の 2 ゾーンハイブリッド XA 規則どおり **Zone 2 (`18.9 kHz 16ch Mono`, `ch=0..15`)** へ配置する（`BM6TH.STR` を含む構成でも 450,000 セクタ上限以内に余裕で収まる）。

---

## 2. 未抽出だった隠し構造体 52 件の実測一覧

現在の [tools/extract_all_songs.py](../tools/extract_all_songs.py) は UI 表示リスト（`ui_cnt`）だけを走査していたため、以下の **52 構造体（`5thMIX` 47 件 ＋ `ClubMIX` 5 件）** が未抽出となっていた。

### 2.1 `5thMIX.bin`（`APPEND.EXE` `0x05E8C4` 92B 構造体、UI 外 **47 件**）

- **`st[69..99]`（31 件）**: 各曲の低難易度（NORMAL / EASY）譜面群（`1P=132..377` ノーツ）。すべて UI ベース曲の既存 `MCH`・BGA を共有。
- **`st[40..42, 45..46]`（5 件）＋ `st[58..68]`（11 件）= 計 16 件**: 隠し ANOTHER / KCET ANOTHER / BROTHER 譜面群：

| `5th` `st[]` | `base_sid` | 曲タイトル / アーティスト (`5th UI` 照合) | ★ | `1P / 2P` ノーツ | `chart=(ch1,ch2)` | `mch=(m1,m2)` | 特記事項 |
|---:|---:|---|---:|---:|---|---|---|
| `40` | `13` | `UP ON THE FLOOR` / REGINA | 4 | `392 / 247` | `(63, 65)` | **`(7, 7)`** | **★新規 `MCH` `m=7` (`1,638q`)** |
| `41` | `14` | `OPERATOR` / PAPAYA | 4 | `302 / 166` | `(35, 37)` | `(3, 3)` | — |
| `42` | `32` | `DO IT ALL NIGHT` / E-ROTIC | 6 | `476 / 261` | `(44, 46)` | `(4, 4)` | `BEST HITS` `1P_A` と **SHA1 完全一致**（重複除外可） |
| `45` | `31` | `THE RACE` / CAPTAIN JACK | 5 | `374 / 211` | `(116, 119)` | `(13, 13)` | — |
| `46` | `33` | `THE ONLY WAY IS UP` / THE KINKY BOYZ | 4 | `358 / 198` | `(55, 57)` | `(5, 5)` | — |
| `58` | `27` | `HIGHER` / SLAKE | 3 | `262 / 142` | `(78, 82)` | `(9, 9)` | — |
| `59` | `6` | `CYCLE` / SLAKE | 3 | `518 / 282` | `(87, 91)` | `(10, 10)` | — |
| `60` | `37` | `SYSTEM` / RAM | 4 | `280 / 156` | `(96, 99)` | `(11, 11)` | — |
| `61` | `36` | `FREAKOUT` / ASLETICS | 5 | `314 / 172` | `(132, 135)` | `(15, 15)` | — |
| `62` | `5` | `CRYMSON` / RAM | 6 | `467 / 268` | `(179, 182)` | `(23, 23)` | — |
| `63` | `4` | `I LIVE JUST 4 U` / MPM | 2 | `189 / 107` | `(17, 18)` | `(35, 35)` | — |
| `64` | `28` | `POPCORN` / DJ WATARAI | 2 | `203 / 121` | `(355, 242)` | `(43, 43)` | — |
| `65` | `12` | `BRAND NEW WORLD` / GTS feat. MELODIE SEXTON | 4 | `356 / 205` | `(356, 282)` | `(29, 29)` | `BEST HITS` `1P_A` と**別譜面**（要独立化） |
| `66` | `21` | `DRUNK MONKY` / DJ ODDBALL | 7 | `736 / 378` | `(357, 358)` | **`(28, 28)`** | **★新規 `MCH` `m=28` (`1,681q`)** |
| `67` | `23` | `LOGICAL DASH` / DJ TAKA | 7 | `518 / 306` | `(359, 331)` | `(39, 39)` | `BEST HITS` `1P_A` と**別譜面**（要独立化） |
| `68` | `26` | `DEEP IN YOU` / dj nagureo | 6 | `401 / 219` | `(360, 361)` | `(32, 32)` | `BEST HITS` `1P_A` と**別譜面**（要独立化） |

- `5thMIX` 増加合計: `BMDATA` **`+71` 件（`+173` セクタ）**、新規 `MCH` **`+2` 本** (`m=7`: `1,638q`, `m=28`: `1,681q`)。

---

### 2.2 `ClubMIX.BIN`（`APPEND.EXE` `0x05B964` 92B 構造体 `st[66..70]`、**5 件**）

現行 `extract_mid_92b(is_clubmix=True)` は `sid 5..65` 奇数の `(Normal, Hard)` ペアしか読んでいないため、`st[66..70]` の隠し ANOTHER 5 曲が丸ごと未抽出だった：

| `Club` `st[]` | `base_sid` | 曲タイトル / アーティスト | ★ | `1P / 2P` ノーツ | `ch=(ch1,ch2)` | `ks=(kh/kb)` | `mch=(m1,m2)` | 特記事項 |
|---:|---:|---|---:|---:|---|---|---|--|
| `66` | `51` | `GAME` / SLAKE | 6 | `482 / 220` | `(205, 208)` | `(209/210)` | **`(19, 19)`** | **★新規 `MCH` `m=19` (`1,881q`)** |
| `67` | `53` | `321 STARS` / DJ SIMON | 6 | `659 / 384` | `(214, 216)` | **`(220/221)`** | **`(1, 1)`** | **★新規 `MCH` `m=1` (`1,704q`)** + 専用キー音 |
| `68` | `57` | `DA MUZIK` / GIANT TOMO | 6 | `684 / 407` | `(234, 237)` | `(238/239)` | **`(27, 28)`** | **★新規 `MCH` `m=27, 28` (`1,571q` ×2)** |
| `69` | `61` | `TAIYO NI HOERO` / -SHOUGEN- | 7 | `694 / 418` | `(254, 257)` | `(258/259)` | `(42, 43)` | ベースと同一 `MCH` |
| `70` | `63` | `VENUS ON YOUR SMILE` / H2H | 7 | `592 / 335` | `(264, 267)` | `(268/269)` | `(36, 36)` | ベースと同一 `MCH` |

- `ClubMIX` 増加合計: `BMDATA` **`+12` 件（`+225` セクタ）**、新規 `MCH` **`+4` 本** (`m=1`: `1,704q`, `m=19`: `1,881q`, `m=27`: `1,571q`, `m=28`: `1,571q`)。

---

## 3. 既存マニフェストの重複バグ（要同時修正）

現在の [docs/master_song_manifest.json](./master_song_manifest.json) で、`BEST HITS` 勝利 4 曲に `1P_A / 2P_A` が **二重追加** されている：
- `best_hits sid=38` `HELL SCAPER`: `['1P_N', '2P_N', '1P_A', '2P_A', '1P_A', '2P_A']`
- `best_hits sid=40` `GENOM SCREAMS`: `['1P_N', '2P_N', '1P_A', '2P_A', '1P_A', '2P_A']`
- `best_hits sid=46` `Luv to me(english version)`: `['1P_N', '2P_N', '1P_A', '2P_A', '1P_A', '2P_A']`
- `best_hits sid=49` `20.november`: `['1P_N', '2P_N', '1P_A', '2P_A', '1P_A', '2P_A']`

**修正方法**: [tools/build_manifest.py](../tools/build_manifest.py) の `BEST HITS` ANOTHER 移植ループで `if winner["disc_id"] == "best_hits": continue` とし、もともと `1P_A/2P_A` を持つ `best_hits` 自身へ再追加しないこと（残る `5thmix` 側 7 曲のみ移植する）。

---

## 4. 厳密セクタ収支シミュレーション（実測値ベース）

現行マニフェスト ([docs/master_song_manifest.json](./master_song_manifest.json)) ＋ 上記全 52 構造体（`BMDATA` **`+83` 件 / `+398` payload セクタ**、新規 `MCH` **`+6` 本**）を `_pack_hybrid_two_zone_xa()` で再計算した確定値：

| ケース | `BMDATA.PAK` (件 / セクタ / TOC) | `MCHDATA.PAK` (計 430 本) | ISO 合計セクタ | 450,000 余裕 |
|---|---|---|---|---:|
| **現行マニフェスト** | `2,273` 件 / `95,461` (`TOC 9`) | `342,320` (`424` 本) | **`441,106`** | **`+8,894`** |
| **★採用（新規 6 本を Zone 2 `18k_mono`）** | `2,356` 件 / `95,860` (`TOC 10`) | `342,864` (`+544` sec) | **`442,049`** | **`+7,951`** |
| 参考（新規 6 本も Zone 1 `18k_stereo`） | `2,356` 件 / `95,860` (`TOC 10`) | `348,624` (`+6,304` sec) | `447,809` | `+2,191` |

- `BM6TH.STR`（約 `3,894` セクタ相当）を同梱するビルドでも **`442,049 + 3,894 = 445,943 < 450,000`** と物理上限内に完全収容できる。
- なお、`2ndmix`/`4thmix`〜`sound_of_tokyo` ほか全過去作の `EXE` にも未抽出構造体がないか、抽出修正時に全数スキャンで確認しておくのが安全。

---

## 5. 実装手順

1. **`[tools/extract_all_songs.py](../tools/extract_all_songs.py)` 更新**:
   - `5thmix` の隠し構造体 `47` 件 (`st[40..42, 45..46, 58..99]`) と `clubmix` の `st[66..70]` を抽出対象に追加（`base_sid` や識別タグ、専用キー音・`MCH` を紐付けて保持）。併せて他タイトル（`4thmix`, `gottamix2`, `dct`, `tokyo`, `best_hits`）に UI 外の隠し playable 構造体が残っていないかも走査確認する。
2. **`[tools/build_manifest.py](../tools/build_manifest.py)` 更新**:
   - `best_hits` 勝利 4 曲への `1P_A/2P_A` 二重登録バグを修正。
   - `5thmix` の `st[42]` (`DO IT ALL NIGHT`) のように既存移植 ANOTHER と SHA1 完全一致する重複譜面を除外。
   - 3 難易度枠（`N/H/A`）に収まる曲は 1 曲に統合し、**既存 ANOTHER と衝突する `KCET ANOTHER` / `BROTHER`（および専用 `MCH` を持つ別アレンジ譜面）を、BGA・キー音・BGM 共有の独立エントリ**（`曲名 [KCET ANOTHER]` / `曲名 [BROTHER]` 等）として収録する。
   - 新規 `MCH` 6 本は **Zone 2 (`18k_mono`)** へ割り当て、[docs/master_song_manifest.json](./master_song_manifest.json) / [docs/master_song_manifest.md](./master_song_manifest.md) と [docs/all_songs_catalog.md](./all_songs_catalog.md) を再生成する。
3. **`build_megamix_iso.py` 再ビルド・検証**:
   - 更新後のマニフェスト（`442,049` セクタ前後、`BM6TH.STR` 込みで約 `446k`）でマスター ISO を再ビルドし、スモーク枠で `5thMIX` / `ClubMIX` 隠し譜面の起動確認を行う。

---

## 6. 実装結果（2026-11-22）

- 実装済み: `extract_hidden_92b()` / `_merge_hidden_structs()` / `_resolve_pending_another()`、BEST HITS 二重登録修正。
- 判定: 低難易度 31 → NORMAL 統合、隠し ANOTHER 同一 MCH 12 → ANOTHER 枠統合（ClubMIX `st[69]` は 1P=42 / 2P=43 でベースと同一音源のため統合）、`st[42]` SHA1 一致で除外、衝突 3 件＋専用 MCH 5 件 → `(HIDDEN ANOTHER)` 独立エントリ 8 件。
- 結果: **300 曲 / BMDATA 2,354 / TOC 10 / MCH 430（mono 138）/ 442,043 セクタ**（計画値 2,356 件との差 2 件は `st[42]` の重複除外分）。

### 全数スキャン結果（要追加調査）
どの曲構造体からも参照されない、譜面形式（4B イベント列・`FF 7F 00 00` 終端・ノーツ 20 以上）の BMDATA エントリ:

| disc | 件数 | 例 (`idx`) |
|---|---:|---|
| `4thmix` | 39 | `10..` 連番 |
| `sound_of_tokyo` | 38 | `11-14, 24-25, 36-37, ...` |
| `2ndmix` | 22 | `31-32, 169-170, 176-177, ...` |
| `best_hits` | 7 | `5, 41, 43, 329, 331, 332, 334` |
| `3rdmix` | 6 | `75-76, 97-98, 119-120` |
| `dreams_come_true` | 4 | `0, 1, 6, 7` |
| `yebisumix` / `gottamix` / `gottamix2` | 各 2 | `9-10` / `11-12` / `4-5` |

デモ・練習用譜面を含む可能性があるが、件数から隠し譜面（ANOTHER 等）が残っている可能性が高い。各作の構造体テーブル（UI 外領域・別テーブル）を逆アセンブルして特定すること。

### 正体の特定結果（2026-11-22 追記）

| disc | 件数 | 正体 | 対応 |
|---|---:|---|---|
| `sound_of_tokyo` | 38 | `SLPM_867.69` 104B 構造体は **sid 4..42 = 13 曲 × NORMAL(4..16) / HARD(17..29) / ANOTHER(30..42)**（同一曲は先頭語 `h0` が一致、★は N<H<A）。旧抽出は sid 4..23 のみで、17..23 を「(ANOTHER)」と誤認していた（実際は HARD）。 | `extract_tokyo()` を全 39 構造体読みに変更し 13 曲 × N/H/A に統合。A View Askew の H/A は専用 MCH `19` (Zone 2)。 |
| `4thmix` | 39 | APPEND.EXE 28B スロット `0x05796C`: slot 0..67 = UI(NORMAL)、**68..85 = 上位譜面 9 曲**（例 DRUNK MONKY 736 vs 462 ノーツ）、**86..115 = 易しい譜面 15 曲**。 | 5thMIX と同方式（易→N / UI→H / 上位→A）。照合キーは `(BGA0, 1P ks_body)`（sid 27 と 31 が BGA0 175 を共有するため）。 |
| `2ndmix` | 20 + 2 | `166..237` は **Yebisu MIX のデータ一式の同梱コピー**（18 譜面は Yebisu 側で収録済、残り 2 は下記 Yebisu 9/10 と同一）。`31/32` は pair 1（BGA なし、19/35 ノーツ）＝デモ／遊び方。 | 対応不要（Yebisu 側で収録）／デモは未収録 |
| `3rdmix` | 6 | `73..79 / 95..101 / 117..123` は Beginning of Life / jam jam reggae (FUNKY Jam Cookie mix) / SKA a go go の譜面（2ndMIX 収録曲と同等）。 | 同等譜面が収録済み |
| `best_hits` | 7 | `41/43` = 5thMIX と同一、`331/332/334` = BEST HITS 自身の収録譜面と同一、`329` = BRAND NEW WORLD (4thMIX ver.) と同等、`5` = 4 ノーツのダミー。 | 対応不要 |
| `dreams_come_true` | 4 | `6/7` = Asa ga Mata Kuru / SNOW DANCE の 2P_H と同等、`0/1` = 4 ノーツのダミー。 | 対応不要 |
| `gottamix` | 2 | `11/12` = pair 3（★0、デモ演奏、4 ノーツ）。 | 対応不要 |
| `gottamix2` | 2 | `4/5` = UI 外 92B 構造体 st[2]（専用小 BGA `8`・MCH `66`、100/128 ノーツ）＝遊び方デモ。 | 未収録（要判断） |
| `yebisumix` | 2 | `10` = PAPAYAPA BOSSA 2P_N と同等。`9` = 同ブロック内の 208 ノーツ 1P 譜面で、どの構造体からも参照されない（未使用データ）。 | `9` は未収録（要判断） |

### 作品間重複排除による譜面欠落の修正（同日）
全数照合の過程で、`build_manifest.py` の作品間重複排除が**譜面内容を見ずに敗者レコードを丸ごと捨てていた**ことが判明（例: Acid Bomb の 4thMIX 版譜面、Do you love me? の 3rdMIX/BEST HITS 版、METAL GEAR SOLID / u gotta groove の 2P、SPACED OUT の 4thMIX 易譜面、BRAND NEW WORLD の 4thMIX 版）。

- 譜面同値判定 `charts_equivalent()`: レーン・サイド一致のノーツを ±3 tick 許容で照合し 97% 以上一致なら同一（作品間の再エンコードで 1 tick ずれ・1 ノーツ差が多数あるため SHA1 では不可）。
- `_rescue_dedup_losses()`: 敗者にしかない譜面を勝者へ統合（各サイドをノーツ数昇順で N/H/A に再配置）。4 譜面以上になる／2P 分割曲の場合は `<曲名> (<作品> ver.)` 独立エントリ。統合時、**音源は長さ差 2q 以内なら勝者と共有、キー音はバイト一致なら共有**（容量対策）。
- BEST HITS ANOTHER 移植は、勝者が既に ANOTHER を持つ場合は保留キュー経由（同等なら破棄、異なれば独立エントリ）。`reuse_2P_N` 時の `chart_info` を実際に使う譜面のものに修正。
- 検証: 全 12 作の構造体（UI＋隠し）から参照される **1,184 譜面すべてに同等譜面がマニフェスト内に存在**（欠落 0）。
- 結果: **299 曲 / BMDATA 2,419 / MCH 433 / マニフェスト 443,165 セクタ**（実イメージ 447,059 / 450,000）。曲数が 300→299 なのは LOGICAL DASH / DEEP IN YOU の (HIDDEN ANOTHER) が BEST HITS ANOTHER と同等と判定され統合、BRAND NEW WORLD (4thMIX ver.) が追加されたため。
