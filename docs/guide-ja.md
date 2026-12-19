# 6th&CORE MEGAMIX 使い方ガイド

[English](guide-en.md)

手元にある PS1 版 beatmania のディスクイメージから、全曲入りのディスクイメージ（`.cue` / `.bin`）を作って、エミュレータで遊ぶまでの手順です。

> [!IMPORTANT]
> 本作は非公式のファンプロジェクトです。KONAMI / BEMANI とは関係がなく、公認も受けていません。商標は各権利者に帰属します。ツールは無料です。
>
> このツールにゲームのデータは入っていません。元のディスクは、ご自身で正規に入手したものを使ってください。**出来上がったイメージは配布しないでください。**

---

## 1. 準備するもの

- **Windows / macOS / Linux の PC**（以下の例は Windows です）
- **Python 3**（無料）。追加のパッケージは要りません。作者の環境は Python 3.15 です。
- **元ディスクのイメージ**（2352 バイト/セクタの `.bin`。`.cue` とセットで吸い出したものの `.bin` のほう）
  - **『beatmania 6thMIX + CORE REMIX』は必須**です。土台になります。
  - ほかの 11 枚は、持っているものだけで構いません。無いディスクの曲は入りません。
  - ファイル名は何でも構いません。中身を見て、どのディスクかを自動で見分けます。
  - CHD・ISO・圧縮ファイルには対応していません。`.bin` に戻してから使ってください。
- **空き容量 3 GB 程度**（出来上がるイメージが約 1 GB、BGM の変換結果のキャッシュが約 1 GB）
- **エミュレータ**: 動作を確認しているのは [DuckStation](https://www.duckstation.org/) だけです。

対応しているディスク:

| ディスク | 備考 |
|---|---|
| beatmania 6thMIX + CORE REMIX | **必須** |
| beatmania（ARCADE 2ndMIX） | |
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

各ディスクとも、ツールが対応している版は 1 種類だけです。版が違ったり、吸い出しに失敗していたりすると「見つからない」と表示されます。

---

## 2. Python を入れる

1. <https://www.python.org/downloads/> から Python 3 をダウンロードして、インストールします。
2. コマンドプロンプトを開いて、次のように打ちます。バージョンが表示されれば OK です。
   ```bat
   py --version
   ```
   macOS / Linux では `py` の代わりに `python3` を使ってください（以下同じ）。

## 3. ツールをダウンロードする

GitHub のページの **Releases** から最新版の「Source code (zip)」をダウンロードして、好きな場所に展開します。
（Git を使える方は `git clone` でも構いません。）

展開したフォルダ（`README.md` や `tools` フォルダがあるところ）を、以下「ツールのフォルダ」と呼びます。

## 4. ディスクイメージを置く

ツールのフォルダの中に `source` というフォルダを作って、持っているディスクの `.bin` を全部入れます。

```
6th-MEGAMIX/
├─ README.md
├─ tools/
└─ source/                    ← 作る
   ├─ 6thMIX&CORE.bin         ← 名前は何でもよい
   ├─ beatmania 2nd.bin
   ├─ 4th/ 4thMIX.bin         ← サブフォルダに入れてもよい
   └─ …
```

ほかの場所にあるイメージをそのまま使いたいときは、手順 5 のコマンドに `--source-dir "D:\beatmania"` のようにフォルダを付けてください。

## 5. ビルドする

1. エクスプローラーでツールのフォルダを開き、アドレスバーに `cmd` と打って Enter を押します（そのフォルダでコマンドプロンプトが開きます）。
2. 次のコマンドを打ちます。
   ```bat
   py tools\build_megamix_iso.py
   ```
3. 最後に `[DONE]` と表示されたら完成です。出来上がったものは `work\master` フォルダにあります。
   - `MEGAMIX.cue` … エミュレータで開くファイル
   - `MEGAMIX_disc.bin` … イメージ本体（約 1 GB）
   - `MEGAMIX_build_report.json` … ビルドの記録（遊ぶのには不要）

- 初回は BGM の変換に時間がかかります（PC の性能によります）。変換結果は `work\cache` に残るので、2 回目からは速くなります。
- ビルドの最後に、書き出したデータの読み戻し検証が自動で行われます。
- 12 枚そろっていない場合は、手元にあるディスクだけで曲の一覧を作り直してからビルドします。
- 持っているディスクのうち一部だけを使いたいときは、`--discs 2ndmix,5thmix` のように指定できます（名前は [README](../README.md) の表の `disc_id`）。6thMIX + CORE REMIX は常に使います。
- 出力先を変えたいときは `--out-dir "D:\MEGAMIX"`、ファイル名を変えたいときは `--prefix 名前` を付けます。

### CD-R 版を作る（実機向けの実験版）
通常のイメージは約 100 分の容量が必要で、CD-R には収まりません。CD-R に焼きたいときは、BGM をすべてモノラルにした版を作ります。
```bat
py tools\build_cdr.py
```
- `work\master\MEGAMIX_CDR.cue` ができます。12 枚そろっていると約 315,000 セクタ（約 740 MB）で、74 分の CD-R に収まります。
- 曲・譜面・キー音・BGA はすべて入っています。違うのは BGM がモノラルになることだけです。
- `--discs` / `--out-dir` / `--prefix` は通常のビルドと同じように使えます。
- 焼くときは `.cue` を開き、RAW（MODE2/2352）・ディスクアットワンスで書き込んでください（ImgBurn など）。
- 実機で CD-R を起動するには、本体側に別の起動手段が必要です。**実機での動作はまだ確認していません。試す場合は自己責任でお願いします。**

## 6. 遊ぶ

1. DuckStation で `MEGAMIX.cue`（CD-R 版は `MEGAMIX_CDR.cue`）を開きます（「ファイルを起動」など）。
2. 8MB RAM の設定は要りません。標準の 2MB のまま動きます。

### メモリーカード
- スコアと設定は、6th 本来のセーブとは別の 4 ブロックのファイル（`BISLPM-87012-MEG`）に保存されます。
- **使う前に、メモリーカードのファイルをバックアップしてください。**
- 使うディスクの組み合わせを変えてビルドし直すと、過去作の曲のスコアは引き継げません（同じメモリーカードを使うと、スコアが消えたり別の曲のものになったりします）。組み合わせを変えたときは、メモリーカードを分けてください。

### 追加メニュー
選曲画面で SELECT を押して OPTION を開き、そこで **START** を押すと、追加メニューに切り替わります。START を押すたびに OPTION → MOD MENU → UI CUSTOMIZE → OPTION と移ります。設定はメモリーカードに保存されます。

| メニュー | 項目 | 内容 |
|---|---|---|
| MOD MENU | VERSION | 選曲リストを作品で絞り込む |
| | UNLOCK ALL | 隠し曲と、ステージごとの曲数制限を解除する |
| | RANDOM | MIRROR / RANDOM / R-RANDOM / S-RANDOM |
| | HI-SPEED | 細かい刻みで設定できる |
| | GAUGE | A-EASY / EASY / HARD / EX-HARD / HAZARD |
| | SUDDEN+ / HIDDEN+ | レーンカバー |
| UI CUSTOMIZE | SELECT BGM | 選曲画面の BGM を、各作品の選曲 BGM に切り替える |

### 難易度
過去作の曲は、元の作品どおりの NORMAL / HARD / ANOTHER の割り振りです。1 曲 1 レベルの作品（2ndMIX・Yebisu MIX・3rdMIX・GOTTAMIX・BEST HITS・GOTTAMIX2）は NORMAL だけです。その曲に無い難易度は選曲画面に出ません。NORMAL が無い曲は、その曲にある一番低い難易度で始まります。

### プレイ中の操作
- 曲の開始時に HI-SPEED が ON なら: **START** を押しながら白鍵（1 / 3 / 5）で速く、黒鍵（2 / 4）で遅くなります。
- SUDDEN+ か HIDDEN+ が ON なら: **START** を押しながら皿を回すとカバーが動きます。両方 ON のときは、START を 2 回押すと動かす方が切り替わります。
- START を押している間、ハイスピード・白数字・緑数字が表示されます。
- これらが ON のときは、ギブアップが **SELECT + START** 長押しになります（START だけでは止まりません）。

### SURVIVAL（12 枚すべて揃っている場合だけ）
12 枚すべてでビルドした場合、メインメニューの DISC CHANGE の場所に **SURVIVAL**（5thMIX のロゴ）が出ます。全曲を 1 曲ずつ続けて、EXPERT+ のゲージで遊びます。2ndMIX と 4thMIX の 1P / 2P で分かれた曲は、2P 用のほうを外しています。モード選択画面でいつもどおり START で参加し、どのモードを選んでもかまいません。全部で約 10 時間かかります。ディスクが足りない場合、DISC CHANGE は元のゲームのままです。

---

## 困ったとき

| 表示・症状 | 対処 |
|---|---|
| `py` が見つからない | Python のインストールで「Add python.exe to PATH」にチェックを入れて入れ直すか、`python` で試してください。 |
| `source discs not found` | 一覧に出たディスクが見つかっていません。`.bin`（`.cue` ではなく）を置いたか、フォルダが合っているかを確かめてください。同時に、合わなかったファイルとその理由が表示されます。 |
| `not one of the supported pressings` | 対応していない版か、吸い出しの不良です。別の吸い出しで試してください。 |
| `not a raw 2352-byte/sector PS1 data image` | `.bin` ではない、または ISO（2048 バイト/セクタ）や音楽トラックのファイルです。 |
| `6thMIX + CORE REMIX ... is required` | 6thMIX + CORE REMIX のイメージが見つかっていません。 |
| CD-R に焼けない | 通常のイメージは約 100 分（450,000 セクタ）の容量を前提にしているので、CD-R には収まりません。[CD-R 版](#cd-r-版を作る実機向けの実験版)を作ってください。 |
| 一部の譜面の難易度表示がおかしい | BEST HITS の隠し ANOTHER など、元のディスクにもレベルが設定されていない譜面があります。 |

不具合は GitHub の Issues にお願いします（[README](../README.md) の「Reporting bugs」を参照）。イメージや、ゲームのデータを含むファイル（ステートセーブ・メモリーカード）は添付しないでください。
