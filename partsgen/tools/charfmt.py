# -*- coding: utf-8 -*-
"""char.json の書き方の版（"format"）ごとの初期値を入れる（Keshin2D Unlimited）。

  "format": 2    Unlimited の書き方。書かなかった項目に、build/format2_defaults.json の値を入れる
                 （全身・ふわふわの動き・顔の仕上げ・カメラの口。値は usagi で決めた物）。
  書かない       止まって知らせる（前の書き方 = 初期値を入れない互換モードは、ろてじんさんのシステムから分けたときに外した）。

char.json を読む道具（common.py・build.py・eye.py・extras.py・pipeline.py）が、読んだすぐあとに with_defaults を通す。

知らない項目の名前（つづりのまちがいなど。効かないだけで、何も言われない）は、unknown_keys で拾う（pipeline.py が知らせる。止めない）。
知っている名前: 一番上は build/char_keys.json。tune・eyeTune・bodyY の中は、エンジン（js/）。layer_ops の op は、build/ops/ のファイル名。
"""
import os, re, glob, json, copy, difflib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DEFAULTS_PATH = os.path.join(HERE, "build", "format2_defaults.json")
KEYS_PATH = os.path.join(HERE, "build", "char_keys.json")


def known_keys():
    """{"top": 一番上の名前, "tune"・"eyeTune"・"bodyY": 中の名前, "op": layer_ops の op の名前}。中の名前は、使う所（エンジン・道具）から読む"""
    js = {os.path.basename(p): open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(ROOT, "js", "*.js"))}

    def preset(name):     # js/presets.js の export const <name> = [ { key: '…', … }, … ];
        m = re.search(r"export const %s = \[(.*?)\n\];" % name, js.get("presets.js", ""), re.S)
        return set(re.findall(r"key: '(\w+)'", m.group(1))) if m else set()
    body = set()
    for t in js.values():
        body |= set(re.findall(r"(?:BODY_Y|model\.bodyY)\.(\w+)", t))
    ops = {f[:-3] for f in os.listdir(os.path.join(HERE, "build", "ops")) if f.endswith(".py") and not f.startswith("_")} | {"hair"}
    return {"top": set(json.load(open(KEYS_PATH, encoding="utf-8"))["top"]), "tune": preset("TUNE"), "eyeTune": preset("EYE_TUNE"), "bodyY": body, "op": ops}


def unknown_keys(char, known=None):
    """char（読んだままの char.json）の、知らない項目の名前の一覧（「名前（もしかして …）」の文字列）。_ で始まる名前と note は見ない"""
    K = known or known_keys()
    out = []

    def check(names, pool, prefix=""):
        for k in names:
            if isinstance(k, str) and (k.startswith("_") or k == "note"):
                continue
            if k not in pool:
                near = difflib.get_close_matches(str(k), sorted(pool), n=1, cutoff=0.75)
                out.append(prefix + str(k) + ("（もしかして %s）" % (prefix + near[0]) if near else ""))
    if not isinstance(char, dict):
        return out
    check(char, K["top"])
    for sec in ("tune", "eyeTune", "bodyY"):
        if isinstance(char.get(sec), dict):
            check(char[sec], K[sec], sec + ".")
    ops = char.get("layer_ops")
    if isinstance(ops, list):
        check([o.get("op") for o in ops if isinstance(o, dict)], K["op"], "layer_ops の op: ")
    return out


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
