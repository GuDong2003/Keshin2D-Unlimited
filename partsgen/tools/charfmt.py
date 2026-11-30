# -*- coding: utf-8 -*-
"""char.json の書き方の版（"format"）ごとの初期値を入れる（Keshin2D Unlimited）。

  "format": 2    Unlimited の書き方。書かなかった項目に、build/format2_defaults.json の値を入れる
                 （全身・ふわふわの動き・顔の仕上げ・カメラの口。値は usagi で決めた物）。
  書かない       止まって知らせる（前の書き方 = 初期値を入れない互換モードは、ろてじんさんのシステムから分けたときに外した）。

char.json を読む道具（common.py・build.py・eye.py・extras.py・pipeline.py）が、読んだすぐあとに with_defaults を通す。
"""
import os, json, copy

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULTS_PATH = os.path.join(HERE, "build", "format2_defaults.json")


def format2_defaults():
    d = json.load(open(DEFAULTS_PATH, encoding="utf-8"))
    return {k: v for k, v in d.items() if not k.startswith("_")}


def merged(default, value):
    """書いた値と初期値を合わせた値。中が {…} どうしなら、書いた中の項目だけ入れ替える（並びは初期値の順、足した項目はそのあと）"""
    if isinstance(default, dict) and isinstance(value, dict):
        out = copy.deepcopy(default)
        out.update(value)
        return out
    return value


def with_defaults(char):
    """char（読んだ char.json）に、版ごとの初期値を入れて返す（同じ dict を書き換える）。null と書いた項目は、null のまま（使わない）。
    設定ファイルが無い（空の {}）ときは、そのまま返す"""
    if not isinstance(char, dict) or not char:
        return char
    if char.get("format") != 2:
        raise SystemExit("char.json に \"format\": 2 がありません（または知らない版 %r）。Unlimited の書き方のキャラは \"format\": 2 と書きます"
                         "（partsgen/chars/_template/char.json と同じ）" % (char.get("format"),))
    for k, v in format2_defaults().items():
        if k not in char:
            char[k] = copy.deepcopy(v)
        elif char[k] is not None:
            char[k] = merged(v, char[k])
    return char
