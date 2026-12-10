新しいキャラの出発点。このフォルダを chars/<キャラ名>/ へ写して使う（キャラ名は英数字。モデル名にもなる）。
char.json の _todo に、置き直す項目と、どの段階で決めるかが書いてある。置き直したら _todo から消す。

prompts/（このフォルダには無い。chars/<キャラ名>/prompts/ を作って書く）:
  - 自分で書く物: prompt_00・01・03・03b・04・11（あるキャラは 05・12・13。全身のキャラは 00f）、hair_key.txt。
    chars/usagi/prompts・chars/akuma/prompts の同じ名前の物を手本に、このキャラの髪型・服・飾りの言葉で書く（WORKFLOW.md の「絵の番号」と「髪」の章）。
  - prompt_00f（元の絵 → 全身の基準画像。頭から足の先まで、元の絵の頭身のまま）の手本は、このフォルダの prompt_example_00f.txt。
  - prompt_00（元の絵 1 枚 → 正面の基準画像）の手本は、このフォルダの prompt_example_00.txt（もとの Keshin2D の kurage02 の物）。
    00f を描かせたときは、その中の「full.png」の段落を足す（00f の上の部分を、比率を変えずに大きく清書させる）。
    usagi の prompt_00.txt は、小物を拡大した見本（items.png）も渡す形（char.json の job_inputs）。小物が小さい全身の絵なら、こちらを手本にする。
  - hair_key.txt は、保存する名前を {OUT}.png と書く（道具が、key_1・key_2 に置き換える）。
  - 書かなくてよい物: 21〜36（顔のパーツ・表情差分）と 61〜68（キーの形のシート）は、partsgen/tools/codex の共通の指示文が自動で使われる。
    キャラ特有の事情（眼帯、ケモ耳、顔の印など）を書き足すときだけ、同じ番号の prompt_<番号>.txt を置く（そちらが優先される）。
  - 揺れ物・飾り・全身の服と脚（40 以降）の手本は、chars/usagi/prompts/prompt_42〜58（char.json の extras.jobs と組で読む）。
    頭の上の、動物の耳（ケモ耳）の手本は、このフォルダの prompt_example_kemomimi.txt（WORKFLOW.md の「揺れ物」の章の「ケモ耳」）。
  - 外部・内蔵の画像生成（Codex CLI を使わない方式）を使うときは、pipeline.py prep / hairdraw.py prep が指示文の末尾に「透過 PNG 優先・透過できないツールのみ単色背景フォールバック」の案内を自動で足す（緑系のキャラなどで緑以外が選ばれた場合も、上の #00FF00 を読み替える案内が付く）。

書き方は Unlimited（"format": 2）。書かない項目は、partsgen/tools/build/format2_defaults.json の初期値（usagi で決めた、全身・ふわふわの動き・顔の仕上げ）になる。
変えたい所だけ書く（使わない項目は null）。レイヤーの後処理は layer_ops、揺れ物は "preset"（_todo のいちばん上の 4 つ。WORKFLOW.md の「Unlimited の書き方」）。

中身は、今の作り方（もとの Keshin2D の kurage02 と同じ。目と口はキーの形、向きの上限は広く）の値:
  - tune: 向きの上限 30・16・28・25、lash・browBounce・faceFit・mouthFit・eyeFit・headTilt・faceDown が 1
  - params.browShow、browAmp、lashOver 0、lidShadow
  - extras.jobs の 61〜68（キーの形のシート。範囲 box は kurage02 の値なので、段階 5c で必ず置き直す）
  - hair（重ねる層の方式。akuma の値。back の box・size は段階 2、layers・center_x などは段階 5b で置き直す）
値は、もとの Keshin2D の kurage02 の char.json から写した（このリポジトリには入っていない）。このひな形と MASTER_PROMPT.md で、開発中に 5 体を通している（確かめてある範囲は、MASTER_PROMPT.md の冒頭）。
