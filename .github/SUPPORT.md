# サポート / Support

個人で作っているプロジェクトのため、返事や修正は できる範囲で行います。

## 先に見てほしいもの

- 下の「[困ったときは](#困ったときは)」
- [README の「画面の操作」](../README.md#画面の操作)
- 新しいキャラを作るとき: [partsgen/README.md](../partsgen/README.md)

## 困ったときは

### ZIP から起動すると Windows の警告が出る

インターネットから入手したファイルなので、`start.bat` を開くときに、「Windows によって PC が保護されました」などの警告が出ることがあります。ZIP を展開する前に、ZIP を右クリック → **プロパティ** → 下にある **許可する** にチェック → **OK** としてから展開すると、この警告は出なくなります。

### 「Python 3.8 or later was not found.」と出る

Python が入っていないか、古い版です。<https://www.python.org/downloads/> から入れて、もう一度 `start.bat` を開いてください。

### 何も表示されない・「画像を読み込み中…」のまま

- `index.html` を直接開いていないかを確かめてください（アドレスが `file:///` で始まっていたら、直接開いています）。`start.bat`・`start.sh`・`python tools/serve.py` で開きます。
- 黒い画面（サーバー）を閉じると、表示できなくなります。開いたままにしてください。
- パネルの「動かし方」の下に「WebGL2 が使えません」と出たら、ブラウザが対応していません。Google Chrome か Microsoft Edge で開いてください。

### カメラで動かない

「カメラ」を押すと、ブラウザが、カメラを使う許可を求めます。許可しなかったときは、アドレスバーの左のアイコンから、カメラを許可し直してください。パネルの「動かし方」の下に「カメラを開始できませんでした」と出たときは、ほかのアプリがカメラを使っていないかも確かめてください。

### マイクで口が動かない

「マイクで口パク」を入れると、ブラウザが、マイクを使う許可を求めます。右の棒（音の大きさ）が動いているのに、口の動きが小さいときは、「好みに合わせる」→「マイクの口パク」で、大きさを上げます。口の形が声と合わないときは、同じ所の「声を覚えさせる」を使います。

### 動きがおかしくなった・調整を元に戻したい

「好みに合わせる」のいちばん下の「好みを全部もとに戻す」で、そのキャラの初期値に戻ります。位置と大きさは、画面をダブルクリックすると戻ります。

### 作ったモデルが、欄に出ない

- `models/<名前>/model.json` があるかを確かめてください。
- `start.bat`・`start.sh`・`python tools/serve.py` で開いていれば、自動で出ます。ファイルを置くだけの場所（GitHub Pages など）では、`models/index.json` に、名前を 1 行足します。

### Linux で、パネルの文字が □ になる

日本語のフォントが入っていません。Noto Sans CJK などの日本語フォントを入れてください（Ubuntu・Debian なら `sudo apt install fonts-noto-cjk`）。絵と動きには、影響しません。

## 質問・不具合の報告

[Issue](https://github.com/sa2kiryo/Keshin2D-Unlimited/issues/new/choose) から、内容に合うテンプレートを選んでください。

- **不具合の報告**: 開かない、動きや表示がおかしい
- **キャラクター作りの相談**: `partsgen/` の道具で、キャラを作るときにうまくいかない
- **要望**: こんな機能がほしい

脆弱性は Issue に書かず、[セキュリティポリシー](SECURITY.md) の方法で報告してください。

## 作者への連絡

Issue に合わない連絡は、<https://unlimited.prompton.io/> か、作者の X（[@kakowara24](https://x.com/kakowara24)）へどうぞ。不具合や質問は、同じことで困った人も見られるように、なるべく Issue にお願いします。

## 書いてほしいこと

- OS（例: Windows 11 24H2）
- ブラウザとバージョン（Chrome は、右上の ︙ → ヘルプ → Google Chrome について）
- どのモデルか（うさぎ／あくま／自分で作ったモデル）
- 開き方（`start.bat`・`start.sh`・`tools/serve.py`／GitHub Pages などに置いたページ／OBS のブラウザソース）
- ZIP でダウンロードしたか、`git clone` したか
- 起きたことと、その手順。表示されたメッセージ（`start.bat` の黒い画面、パネルの「動かし方」の下の文字、ブラウザのコンソール）

## お答えできないこと

- Codex・AI のコーディングエージェントの使い方や料金、プランの違い（それぞれの案内を見てください）
- 生成された絵の出来そのもの（生成結果は毎回異なります）
- 道具を Windows 以外で動かすこと（確かめていません）

Issue は誰でも見られます。スクリーンショットやファイルを貼る前に、個人情報や、使ってよいか分からない画像が写っていないか確かめてください。

## English

Support is best-effort. Please check [Troubleshooting](#troubleshooting) below first, then open an [issue](https://github.com/sa2kiryo/Keshin2D-Unlimited/issues/new/choose) with your operating system, browser and version, the model you used, how you opened it (`start.bat`, a page on static hosting such as GitHub Pages, or OBS) and the steps to reproduce. Questions in English are welcome. Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md). For anything else, contact the author at <https://unlimited.prompton.io/> or on X: [@kakowara24](https://x.com/kakowara24).

### Troubleshooting

#### Windows shows a warning when I start it from the ZIP

The files came from the internet, so opening `start.bat` may show a warning such as "Windows protected your PC". Before extracting, right-click the ZIP → **Properties** → tick **Unblock** at the bottom → **OK**, then extract. The warning no longer appears.

#### It says "Python 3.8 or later was not found."

Python is missing or too old. Install it from <https://www.python.org/downloads/> and open `start.bat` again.

#### Nothing appears, or it stays at "画像を読み込み中…" (loading images)

- Check that you did not open `index.html` directly (the address would start with `file:///`). Start it with `start.bat`, `start.sh` or `python tools/serve.py`.
- Closing the black console window stops the server. Keep it open.
- If the line under 動かし方 says "WebGL2 が使えません" (WebGL2 is not available), your browser does not support it. Use Google Chrome or Microsoft Edge.

#### The webcam does not work

Pressing カメラ makes the browser ask for permission to use the camera. If you declined, allow it again from the icon at the left of the address bar. If the line under 動かし方 says "カメラを開始できませんでした" (could not start the camera), also check that no other app is using the camera.

#### The mouth does not move with the microphone

Turning on マイクで口パク makes the browser ask for permission to use the microphone. If the volume bar moves but the mouth barely does, raise the size under 好みに合わせる → マイクの口パク. If the shapes do not match your voice, use 声を覚えさせる in the same place.

#### The motion went wrong, or I want my tuning reset

好みを全部もとに戻す at the bottom of 好みに合わせる restores the model's defaults. Double-click the view to reset the position and size.

#### My new model is not in the selector

- Check that `models/<name>/model.json` exists.
- When started with `start.bat`, `start.sh` or `python tools/serve.py`, it appears automatically. On static hosting such as GitHub Pages, add a line with its name to `models/index.json`.

#### On Linux the panel text shows as boxes (□)

No Japanese font is installed. Install one such as Noto Sans CJK (`sudo apt install fonts-noto-cjk` on Ubuntu or Debian). The artwork and the motion are not affected.
