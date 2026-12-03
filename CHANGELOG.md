# 変更履歴 / Changelog

このプロジェクトの主な変更を記録します。
All notable changes to this project are recorded here.

## [1.0.0] - 2026-12-03 — Keshin2D Unlimited ver1

Keshin2D Unlimited の最初の公開版です。もとにした Keshin2D 0.1.0（下）から分けた版です。 / The first public release of Keshin2D Unlimited, split from Keshin2D 0.1.0 (below).

- 全身のモデル・ふわふわの動き・顔の仕上げを、標準（`char.json` の `"format": 2` の初期値）にした。 / Full-body models, soft bouncy motion and face finishing are the standard (`"format": 2` defaults).
- エンジン（`js/`）と書き出しの道具（`partsgen/tools/build/`）を、役割ごとのファイルに分けた。レイヤーの後処理は `layer_ops`、揺れ物は名前つきの初期値（`"preset"`）。 / The engine and the export tools are split into files by role; layer post-processing is `layer_ops`, physics uses named presets.
- 同梱のモデルを、うさぎ（`usagi`）とあくま（`akuma`）にした（もとの kurage02・chiwa は入れていない）。 / The bundled models are usagi and akuma (kurage02 and chiwa are not included).
- 2 体とも使っていない、前の作り方を外した: 清書した閉じ目と途中のコマで動かす目、式で描く口（`mouthVector`）、毛束 1 つ = レイヤー 1 枚の髪、房で作る髪の手順（`hairlocks.py`・`hairclumps.py`・`hairseeds.py`・`hairpick.py`・`haircover.py`）。目と口はキーの形、髪は重ねる層だけになった（キーの形の無いモデルは開けない）。 / Removed the older methods neither bundled model uses (frame/closed-eye images, vector mouth, hair locks, the clump hair workflow); eyes and mouths are key shapes only, hair is layers only.
- 表情の標準を、ふんわり丸い口・やさしい目・12 個の表情にした。基準画像とモデルを数字で照らし合わせる `pipeline.py calib` と、書き出しのとき基準画像に合わせて値を決める `auto_calib` を足した。 / Softer default expressions (round mouths, gentle eyes, 12 expressions); added `pipeline.py calib` (numeric check against the base picture) and `auto_calib` (values matched to the base picture at export).
- 公開の前の確かめを、まとめて走らせる `tools/release_check.py` を足した（JS の文法・リポジトリの検査・git の衛生・`calib`・書き出しの比べ・64 姿勢・画面の操作・撮影の処理の残り）。 / Added `tools/release_check.py`, which runs the pre-release checks in order (JS syntax, repository checks, git hygiene, calib, re-export comparison, 64 poses, UI check, leftover processes).
- 追加で描かせた絵の仕上げ `extras.jobs.<番号>.bg_key`（単色の背景を抜く）と `patch`（もとの絵の一部だけを置き換える）を足した。あくまのパーカーの紐が、道具だけで作り直せるようになった。 / Added `bg_key` (remove a flat background) and `patch` (replace only part of the original picture) to `extras.jobs`; akuma's hoodie strings can now be rebuilt with the tools alone.
- 使われていない、前の作り方の指示文（髪のデザイン・房、全体の涙、閉じた目・笑った目の絵）と、書き出しの道具の中の、どこからも通らない髪の通り道・項目（`hair_drop`・`bangs_tip_y` など）を外した（2 体の書き出しは変わらない）。手順書の中の、エンジンのファイルの場所を、分けたあとの物に直した。 / Removed unused prompts and dead hair code paths and settings from older methods (the bundled models export unchanged), and updated engine file references in the guides.
- `char.json` の知らない項目の名前（つづりのまちがいなど）を、書き出しのときに、近い名前と一緒に知らせるようにした（一番上の名前の一覧 `partsgen/tools/build/char_keys.json`。`tools/check_repo.py` が、同梱の設定と登録もれを確かめる）。 / `pipeline.py` now warns about unknown `char.json` keys (typos) and suggests the closest name; the known top-level keys live in `partsgen/tools/build/char_keys.json`, and `tools/check_repo.py` checks the bundled settings and missing registrations.

## もとにした版 / Original

以下は、ろてじんさんの [Keshin2D](https://github.com/rotejin/Keshin2D) の記録です。 / The entries below are from rotejin's Keshin2D.

## [0.1.0] - 2026-11-25

最初の公開版です。 / First public release.

### ビューア

- キャラクターの絵を、ブラウザ（WebGL2）で動かす 2D アバター。顔の向き・視線・まばたき・表情 22 個・口・髪と飾りの揺れ。
- 動かし方は 3 つ: マウス、Web カメラ（同梱の MediaPipe。インターネットなしで動く）、おまかせ（約 14 秒のひとり芝居）。
- マイクの口パク（声の母音で、口の形が変わる）と、口パクデモ。
- 操作パネルは 3 層（ふだんの画面・好みに合わせる・キャラを作る人向け）。パネルの上の欄で、モデルを切り替える。
- OBS のブラウザソース用の URL（透過・パネルなし・調整した値つき）。
- 外への通信なし。調整した値は、ブラウザに保存する。
- 起動は `start.bat`・`start.sh`・`python tools/serve.py`（Python の標準ライブラリだけ）。ファイルを置くだけの場所（GitHub Pages など）でも動く。

### 同梱のモデル

- クラゲちゃん（`kurage02`）と、チワちゃん（`chiwa`）。どちらも MIT License。
- チワちゃんは、絵 1 枚から、このリポジトリの道具と手順で、最後まで通して作ったモデル（記録は `partsgen/chars/chiwa/NOTES.md`）。

### キャラを作る道具（partsgen）

- キャラクターの絵 1 枚から、画像生成（Codex CLI）と道具で、モデルを作る手順書・指示文・道具（Windows で確かめた）。
- 目と口を、描かせた差分シートから「キーの形」にして動かす作り。髪を、大きな房のパーツで揺らす作り。飾り・帽子・動物の耳などの揺れ物。
- 確かめる道具: 画面の操作の自動確認（40 項目）、決まった姿勢の撮影と画素での比較、実際の時間の録画、揺れの回数を数える道具。

### 文書と検証

- README（日本語・英語）、新しいキャラを作る手順書（日本語）、AI のコーディングエージェント向けの手引き（`AGENTS.md`）。
- セキュリティポリシー、サポート、開発への参加の案内、Issue と Pull Request のテンプレート。
- リポジトリの検査（`tools/check_repo.py`）と、GitHub Actions での自動検査。

### English

- A 2D avatar that runs in the browser (WebGL2): head turn, gaze, blinks, 22 expressions, mouth shapes, hair and accessory physics.
- Three ways to drive it: the mouse, a webcam (bundled MediaPipe, works offline) and a scripted idle act. Microphone lip sync that picks mouth shapes from vowels.
- A three-level control panel, a model selector, and a URL for an OBS browser source. No outside network access; tuning values stay in the browser.
- Starts with `start.bat`, `start.sh` or `python tools/serve.py` (Python standard library only), and also runs from static hosting such as GitHub Pages.
- Bundled models: kurage02 and chiwa, both under the MIT License. chiwa was built end to end from a single character image with the tools in this repository.
- `partsgen/`: tools, a workflow and an agent prompt for building a model from a single character image with an image-generating Codex CLI (documentation in Japanese; tested on Windows).
- Japanese and English READMEs, a guide for coding agents (`AGENTS.md`), security, support and contributing guides, issue and pull request templates.
- Repository checks (`tools/check_repo.py`) and CI on GitHub Actions.

[1.0.0]: https://github.com/sa2kiryo/Keshin2D-Unlimited/releases/tag/v1.0.0
[0.1.0]: https://github.com/rotejin/Keshin2D/releases/tag/v0.1.0
