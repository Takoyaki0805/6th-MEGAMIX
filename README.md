# 6th&CORE MEGAMIX

PS1 版 5 鍵『beatmania』シリーズ **全 12 作の全楽曲** を、最終作『beatmania 6thMIX + CORE REMIX』（SLPM-87012）のエンジン上で **CD 1 枚・1 つの選曲リスト** にまとめるビルダー／パッチャーです。

*A builder that merges every song of all twelve PS1 5-key beatmania discs into one disc running on the 6thMIX + CORE REMIX engine. You need your own copies of the twelve discs; no game data is included.*

> [!IMPORTANT]
> - 非公式のファン制作ツールです。KONAMI / BEMANI とは一切関係がなく、承認も受けていません。
> - このリポジトリにゲームのデータ（ディスクイメージ・音声・画像・譜面・実行ファイル）は **一切含まれていません**。ツールは、手元にあるディスクイメージから、その場でイメージを組み立てます。
> - 元のディスクは、ご自身で正規に入手したものを使ってください。**出来上がったイメージの配布はしないでください。**
> - 「beatmania」「BEMANI」は株式会社コナミデジタルエンタテインメントの商標です。その他の商標は、それぞれの権利者に帰属します。
> - ゲームに関する問い合わせを KONAMI にしないでください。不具合はこのリポジトリの Issues へお願いします。

---

## できること

| 項目 | 内容 |
|---|---|
| 収録作品 | 12 作すべて（2ndMIX・Yebisu MIX・3rdMIX・GOTTAMIX・4thMIX・5thMIX・BEST HITS・GOTTAMIX2・ClubMIX・featuring DREAMS COME TRUE・THE SOUND OF TOKYO・6thMIX + CORE REMIX） |
| 収録曲 | **299 曲**（6th 側 62 曲 + 過去作 237 曲）。隠し ANOTHER、BEST HITS 専用 ANOTHER、UI に出ていなかった譜面も収録 |
| 収録内容 | 譜面・キー音・BGA（3 レイヤすべて）・2P 側の音源。作品間で重複する曲は、譜面の中身を比べて欠けが出ないよう統合 |
| 容量 | 448,023 / 450,000 セクタ（CD 1 枚） |
| メモリ | **標準の 2MB RAM で動作**（エミュレータの 8MB RAM 設定は不要） |
| 選曲 | 全曲が 1 つのリストに並ぶ。作品順ソート、作品ごとの絞り込み |
| スコア | 過去作の曲のスコアもメモリーカードに保存（4 ブロックの専用ファイル、6th 本来のセーブとは別） |

### 追加した機能
選曲画面で SELECT を押して OPTION を開き、そこで **START** を押すと、追加メニューに切り替わります。START を押すたびに、OPTION → MOD MENU → UI CUSTOMIZE → OPTION の順に移ります。設定はメモリーカードに保存されます。

- **MOD MENU**
  - VERSION: 選曲リストを作品で絞り込む
  - UNLOCK ALL: 隠し曲とステージごとの曲数制限を解除する
  - RANDOM: MIRROR / RANDOM / R-RANDOM / S-RANDOM（S-RANDOM はノーツ単位で、キー音もノーツについてくる）
  - HI-SPEED: 細かい刻みで設定できる
  - GAUGE: A-EASY / EASY / HARD / EX-HARD / HAZARD
  - SUDDEN+ / HIDDEN+: レーンカバー
- **UI CUSTOMIZE**
  - SELECT BGM: 選曲画面の BGM を、各作品の選曲 BGM に切り替える
- **RECORDS**: 過去作の曲も含めて記録を表示する

---

## 必要なもの

- **Python 3**（標準ライブラリのみ、追加パッケージ不要）。動作確認は Python 3.15 で行っています。
- **元ディスクのイメージ**（2352 バイト/セクタの `.bin`）。**6thMIX + CORE REMIX は必須**で、ほかの 11 枚は持っているものだけで構いません（足りない作品の曲は入りません）。対応しているディスクは次のとおりです。

| `disc_id` | ファイル名の例 | タイトル |
|---|---|---|
| `2ndmix` | `beatmania.bin` | beatmania（ARCADE 2ndMIX） |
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
| `6th_core` | `6thMIX&CORE.bin` | beatmania 6thMIX + CORE REMIX（土台になる本体） |

ファイル名は自由です。フォルダ（サブフォルダも含む）にある `.bin` を、中に入っている実行ファイルの SHA-1 で見分けます（期待値は [tools/source_discs.py](tools/source_discs.py)）。版違いやダンプの不良があるディスクは見つからない扱いになり、どのファイルが合わなかったかを表示して止まります。CHD などの圧縮形式には対応していません。

---

## 使い方

1. 持っているディスクのイメージを `source/` フォルダに置きます。別の場所に置く場合は、`--source-dir <フォルダ>` を付けるか、環境変数 `BM_SOURCE_DIR` を設定してください。
2. ビルドします。
   ```sh
   python tools/build_megamix_iso.py --full-list --smoke none --prefix MEGAMIX
   ```
   `work/master/MEGAMIX.cue` と `MEGAMIX_disc.bin`（約 1 GB）、ビルドレポート（JSON）ができます。最後に、全データの読み戻し検証が自動で行われます。BGM の変換結果は `work/cache/` に保存され、2 回目からは速くなります。
3. エミュレータで `.cue` を開きます。

### 一部のディスクだけでビルドする場合
- 12 枚そろっていないときは、手元にあるディスクだけで収録表を作り直してからビルドします（`work/master/<prefix>_manifest.json`）。足りない作品の曲は入らず、MOD MENU の VERSION と UI CUSTOMIZE の SELECT BGM も、手元にある作品の分だけになります。
- 作品間で重複している曲は、手元にあるディスクの中から素材を選び直します。
- そろっているディスクの一部だけを使いたいときは、`--discs 2ndmix,5thmix` のように指定できます（名前は下の表の `disc_id`。6thMIX + CORE REMIX は常に使います）。

スコアと設定は、6th 本来のセーブとは別の 4 ブロックのファイル（`BISLPM-87012-MEG`）に保存します。念のため、使う前にメモリーカード（エミュレータのメモリーカードファイル）のバックアップを取っておいてください。使うディスクの組み合わせを変えてビルドし直した場合、過去作の曲のスコアは引き継げません（同じメモリーカードを使うと、スコアが消えたり別の曲のものになったりすることがあります）。組み合わせごとにメモリーカードを分けてください。

### 動作環境についての注意
- 確認しているのは **DuckStation** だけです。実機では確認していません。
- イメージは約 100 分（450,000 セクタ）の容量を前提にしているため、一般的な 80 分の CD-R には収まりません。
- 1 枚に収めるため、BGM は 18.9 kHz に変換しています（293 本はステレオ、140 本はモノラル）。

---

## 仕組み（概要）

- **曲データ**: 各作品の BMDATA（譜面・キー音・BGA）を 6th の形式に変換し、1 つの BMDATA.PAK にまとめます。BGA の描画命令（BGA1）とスプライト（BGA2）は世代ごとの違いを変換し、BGA 画像（BGA0）は 6th の読み込み処理と同じ方法で実際の展開サイズを確かめます。
- **BGM**: 各作品の XA 音声を 18.9 kHz に変換し、2 つの領域に分けて詰め込みます（`tools/xa_transcoder.py`）。
- **実行ファイルのパッチ**: SLPM_870.12 の後ろに領域を足して BIOS に一緒に読ませ、そこに曲の表と追加のコードを置きます。曲番号を 1 バイトから 2 バイトにして、62 曲前提の配列を全曲分に広げています。過去作の曲名などは、6th のフォント部品を組み合わせてゲーム中に描いています。
- **メモリ**: 2MB に収めるため、使用量を測る仕掛けを入れたビルド（`--measure`）で実際の使用量を測り、使い切っていなかった画像バンク用のバッファを縮めました。
- **ディスク**: ISO9660 と CD-ROM XA（Mode 2 Form 1/2）、EDC/ECC まで自前で書き出します（`tools/psx_iso.py`、`tools/psx_edc_ecc.py`）。

### 主なツール

| ファイル | 役割 |
|---|---|
| [tools/build_megamix_iso.py](tools/build_megamix_iso.py) | イメージの組み立て（入口） |
| [tools/extract_all_songs.py](tools/extract_all_songs.py) / [tools/build_manifest.py](tools/build_manifest.py) | 12 作から曲と素材を抜き出し、重複をまとめて収録表を作る |
| [tools/phase4_songs.py](tools/phase4_songs.py) | 曲数上限の解除、全曲 1 リスト、スコア保存 |
| [tools/phase4_mod.py](tools/phase4_mod.py) / [tools/phase4_selbgm.py](tools/phase4_selbgm.py) | MOD MENU / UI CUSTOMIZE |
| [tools/bga_converter.py](tools/bga_converter.py) / [tools/konami_lzss.py](tools/konami_lzss.py) | BGA の変換、LZSS の展開 |
| [tools/xa_transcoder.py](tools/xa_transcoder.py) | XA ADPCM の変換 |
| [tools/mips_asm.py](tools/mips_asm.py) / [tools/mips_disasm.py](tools/mips_disasm.py) | パッチ用の小さな MIPS アセンブラ／逆アセンブラ |
| [tools/phase4_measure.py](tools/phase4_measure.py) / [tools/read_measure_state.py](tools/read_measure_state.py) | メモリ使用量の計測（診断用） |

### 資料

| ファイル | 内容 |
|---|---|
| [docs/master_song_manifest.md](docs/master_song_manifest.md) / [.json](docs/master_song_manifest.json) | 全 299 曲の収録表と容量の内訳（ビルドの入力） |
| [docs/all_songs_catalog.md](docs/all_songs_catalog.md) | 12 作から抜き出した全曲の一覧 |
| [docs/6th_decoded_formats.md](docs/6th_decoded_formats.md) / [docs/6th_structure.md](docs/6th_structure.md) / [docs/6th_ui_spec.md](docs/6th_ui_spec.md) | 6thMIX + CORE REMIX のデータ形式・構造・UI |
| [docs/legacy_discs_spec.md](docs/legacy_discs_spec.md) / [docs/format_spec.md](docs/format_spec.md) | 過去作の世代ごとの形式の違い |
| [docs/phase4_investigation.md](docs/phase4_investigation.md) | 曲数上限の解除の調査記録 |
| [docs/hidden_another_brother_plan.md](docs/hidden_another_brother_plan.md) | 隠し譜面の収録方針 |
| [docs/chart_slot_params.md](docs/chart_slot_params.md) | 曲ごとの音量パラメータ |

---

## 不具合の報告
GitHub の Issues にお願いします。次の情報があると助かります。
- 使ったエミュレータとそのバージョン、RAM の設定（8MB 設定の有無）
- ビルドしたコミット（`git rev-parse --short HEAD`）と、ビルドの最後に出る結果（`work/master/*_build_report.json` があれば添付）
- 起きた場面（曲名・作品・難易度・MOD の設定）と、再現する手順

イメージや、ゲームのデータを含むファイル（ステートセーブ・メモリーカードファイル）は添付しないでください。

## 制作について
このプロジェクトは、[Claude](https://claude.com/claude-code)（Anthropic の AI）と一緒に作りました。ディスクの形式の解析、6th の実行ファイルの逆アセンブルと読み解き、ツールとパッチの実装の多くを Claude が担当しました。方針の決定と、DuckStation での動作確認は作者が行っています。

## ライセンス
ツールとドキュメントは [MIT License](LICENSE) です。ゲームのデータとその著作権は、権利者に帰属します。
