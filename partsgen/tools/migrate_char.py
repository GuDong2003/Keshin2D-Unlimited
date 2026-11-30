# -*- coding: utf-8 -*-
"""char.json を、新しい書き方へ移す（Keshin2D Unlimited のリファクタリングの段階 2）。書き出すモデルは、移す前と同じになる。

  python -I partsgen/tools/migrate_char.py <キャラ名> [--dry]

することは 3 つ:
  1. レイヤーの後処理（underlay・split・joint_split・layer_cut_curve・layer_inpaint・skin_match・sclera_soft・layer_peel・
     layer_cut_top・hat_parts・layer_order を、種類ごとの別の項目に書いた物）を、行う順に並べた 1 本の layer_ops へ移す。
     順は、道具が前の書き方で行っていた順のまま。髪を組み立てる所に {"op": "hair"} を入れる（build/s70_layer_ops.py）。
  2. 揺れ物（extras.physics）のうち、名前つきの初期値（build/physics_presets.json）と同じ値が続く所を、"preset": "<名前>" にまとめる。
     書き出す model.json が、1 バイトも変わらないように、まとめるのは、初期値の並びと同じ順に続いている所だけ（ほかは、そのまま書いておく）。
  3. 使っていない控えの項目（名前が _ で始まり、_old・_v1 などで終わる物。どの深さでも）を、作業フォルダへ移してから消す。

--format2 を付けると、さらに（段階 3）:
  4. "format": 2（Unlimited の書き方）を書き、初期値（build/format2_defaults.json）と同じ項目を消す（中が {…} の項目は、同じ中の項目だけ消す）。
     前に書いていなかった初期値の項目は null と書く（前と同じ = 使わない。使うなら、null の行を消す）。
  5. 揺れ物を、初期値と同じ項目は並びに依らず全部まとめる（model.json の中の項目の並びは変わるが、中身は同じ）。
  このときの確かめは、並びに依らない比べ方（初期値を入れて広げたあとの中身が、前と同じか）。

移す前の char.json の全部の写しと、消した控えの項目は、作業フォルダの _migrate/ に置く（日時つきの名前）。--dry なら、書き換えずに、することを出すだけ。
移したあと、道具の読み方で、前と後の「行う後処理の並び」と「広げた揺れ物」が同じかを確かめる（違えば、書き換えずに止まる）。
"""
import sys, os, json, re, copy, time, argparse

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
PARTSGEN = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import kenv
from charfmt import with_defaults, format2_defaults

OPS_PRE_KINDS = ("underlay", "split", "joint_split", "layer_cut_curve", "layer_inpaint", "skin_match", "sclera_soft", "layer_peel")
OPS_POST_KINDS = ("layer_cut_top", "hat_parts", "layer_order")
RETIRE_RE = re.compile(r"^_.*_(old|v\d+)$")


def legacy_ops(char):
    """前の書き方の後処理を、道具が行う順に並べる（build/s70_layer_ops.py の layer_ops_list_ と同じ）"""
    ops = []
    for k in OPS_PRE_KINDS + ("hair",) + OPS_POST_KINDS:
        if k == "hair":
            ops.append({"op": "hair"})
        elif char.get(k):
            v = char[k]
            for e in ([v] if isinstance(v, dict) else v):
                o = {"op": k}
                o.update(e)
                ops.append(o)
    return ops


def effective_ops(char):
    """道具が実際に行う後処理の並び [(種類, 設定（op を除く）)]（髪の前・髪・髪のあと）"""
    if char.get("layer_ops") is not None:
        ops = char["layer_ops"]
        has_hair = any(o.get("op") == "hair" for o in ops)
    else:
        ops = legacy_ops(char)
        has_hair = True
    pre, post, after = [], [], False
    for o in ops:
        if o["op"] == "hair":
            after = True
            continue
        (post if (after if has_hair else o["op"] in OPS_POST_KINDS) else pre).append((o["op"], {k: v for k, v in o.items() if k != "op"}))
    return pre, post


def expand_preset(p, presets):
    """build/s99_model.py の phys_preset_ と同じ広げ方"""
    if "preset" not in p:
        return p
    pr = presets[p["preset"]]
    out = {}
    for k, v in p.items():
        if k == "preset":
            out.update({k2: copy.deepcopy(v2) for k2, v2 in pr.items() if k2 not in p})
        else:
            out[k] = v
    return out


def same(a, b):
    """値も型も同じか（1 と 1.0 は違う。model.json の書き出しが変わるので）"""
    return json.dumps(a, ensure_ascii=False) == json.dumps(b, ensure_ascii=False)


def fold_preset(p, presets):
    """揺れ物 1 つを、いちばん多くの項目をまとめられる初期値で書き直す。まとめられなければ、そのまま"""
    if "preset" in p:
        return p, None, 0
    keys = list(p.keys())
    best = (0, None, 0, 0)                           # (まとめる数, 名前, 始まり, 終わり)
    for name, pr in presets.items():
        if name.startswith("_") or not all(k in p for k in pr):
            continue                                  # 初期値の項目が 1 つでも無いと、広げたとき、項目が増える
        pk = list(pr.keys())
        for i in range(len(keys)):
            j, last = i, -1
            while j < len(keys) and keys[j] in pr and same(p[keys[j]], pr[keys[j]]) and pk.index(keys[j]) > last:
                last = pk.index(keys[j])
                j += 1
            if j - i > best[0]:
                best = (j - i, name, i, j)
    n, name, i, j = best
    if n < 3:
        return p, None, 0
    out = {}
    for k in keys[:i]:
        out[k] = p[k]
    out["preset"] = name
    for k in keys[j:]:
        out[k] = p[k]
    assert same(expand_preset(out, presets), p), (p.get("id"), name)
    return out, name, n


def retire(x, path, found):
    """控えの項目を取り除いた物を返す（見つけた物は found に {道: 値}）"""
    if isinstance(x, dict):
        out = {}
        for k, v in x.items():
            if RETIRE_RE.match(k):
                found[path + "/" + k] = v
            else:
                out[k] = retire(v, path + "/" + k, found)
        return out
    if isinstance(x, list):
        return [retire(v, "%s[%d]" % (path, i), found) for i, v in enumerate(x)]
    return x


def fold_preset_free(p, presets):
    """揺れ物 1 つを、並びに依らず、初期値と同じ項目を全部まとめて書き直す（--format2）。"preset" は label（無ければ id）のすぐあと"""
    e = expand_preset(p, presets)
    best = (0, None)
    for name, pr in presets.items():
        if name.startswith("_") or not all(k in e for k in pr):
            continue
        n = sum(1 for k in pr if same(e[k], pr[k]))
        if n > best[0]:
            best = (n, name)
    n, name = best
    if n < 3:
        return e, None, 0
    pr = presets[name]
    keys = [k for k in e if not (k in pr and same(e[k], pr[k]))]
    at = keys.index("label") + 1 if "label" in keys else (keys.index("id") + 1 if "id" in keys else 0)
    keys.insert(at, "preset")
    out = {k: (name if k == "preset" else e[k]) for k in keys}
    return out, name, n


def canon(char, presets):
    """道具が読む中身（初期値を入れ、揺れ物を広げ、後処理を並べ、控えと format を除く）を、並びに依らない文字列にする"""
    c = with_defaults(copy.deepcopy(char))
    c = {k: v for k, v in retire(c, "", {}).items() if v is not None}    # null は、書いていないのと同じ（道具は使わない）
    ops = effective_ops(c)
    for k in OPS_PRE_KINDS + OPS_POST_KINDS + ("layer_ops", "format"):
        c.pop(k, None)
    c["_ops"] = ops
    if (c.get("extras") or {}).get("physics"):
        c["extras"] = dict(c["extras"], physics=[expand_preset(p, presets) for p in c["extras"]["physics"]])
    return json.dumps(c, ensure_ascii=False, sort_keys=True)


def to_format2(new, notes):
    """"format": 2 を書き、初期値と同じ項目を消す（段階 3）。前に書いていなかった初期値の項目は null"""
    if new.get("format") not in (None, 2):
        sys.exit("format: %r は知らない版です" % new.get("format"))
    out = {}
    lead = [k for k in new if k.startswith("_")]
    for k in lead:
        out[k] = new[k]
    out["format"] = 2
    for k, v in new.items():
        if k not in out:
            out[k] = v
    already = new.get("format") == 2              # もう format 2 なら、書いていない項目は「初期値を使う」の意味（null にしない）
    for k, dv in format2_defaults().items():
        if k not in new and already:
            continue
        if k not in new:
            out[k] = None
            notes.append("format 2: %s は前は書いていない → null（使わない。前と同じ。使うなら、この行を消す）" % k)
        elif new[k] is None:
            continue
        elif same(new[k], dv):
            del out[k]
            notes.append("format 2: %s は初期値と同じなので消す" % k)
        elif isinstance(dv, dict) and isinstance(new[k], dict):
            miss = [kk for kk in dv if kk not in new[k]]
            if miss:
                sys.exit("format 2: %s に、初期値の %s がありません（書くと、初期値が足されて動きが変わります。手で書き足してから、もう一度します）" % (k, "・".join(miss)))
            slim = {kk: vv for kk, vv in new[k].items() if not (kk in dv and same(vv, dv[kk]))}
            if len(slim) < len(new[k]):
                out[k] = slim
                notes.append("format 2: %s の中の、初期値と同じ %d 項目を消す" % (k, len(new[k]) - len(slim)))
    return out


def main():
    ap = argparse.ArgumentParser(description="char.json を、新しい書き方（layer_ops・揺れ物の初期値）へ移す。書き出すモデルは変わらない")
    ap.add_argument("char", help="キャラの名前（partsgen/chars/<名前>/char.json）")
    ap.add_argument("--dry", action="store_true", help="書き換えずに、することを出すだけ")
    ap.add_argument("--format2", action="store_true", help="Unlimited の書き方（format: 2）にして、初期値と同じ項目を消す（段階 3）")
    a = ap.parse_args()
    path = os.path.join(PARTSGEN, "chars", a.char, "char.json")
    raw = open(path, encoding="utf-8").read()
    old = json.loads(raw)
    presets = json.load(open(os.path.join(HERE, "build", "physics_presets.json"), encoding="utf-8"))
    new = {}
    notes = []

    # 1. layer_ops
    legacy_keys = [k for k in OPS_PRE_KINDS + OPS_POST_KINDS if k in old]
    if old.get("layer_ops") is not None:
        print("layer_ops: もう新しい書き方です")
        if any(old.get(k) for k in legacy_keys):
            sys.exit("layer_ops と、前の書き方の %s が、両方あります。どちらかを、手で消してから、もう一度します" % "・".join(k for k in legacy_keys if old.get(k)))
    ops = legacy_ops(old) if old.get("layer_ops") is None else None
    if ops is not None and len(ops) == 1:
        ops = None                                    # 後処理が 1 つも無い（{"op": "hair"} だけ）なら、layer_ops は書かない
    placed = False
    for k, v in old.items():
        if k in OPS_PRE_KINDS + OPS_POST_KINDS and old.get("layer_ops") is None:
            if ops is not None and not placed:
                new["layer_ops"] = ops                # 前の書き方の、最初の項目があった所へ置く
                placed = True
            continue
        new[k] = v
    if ops is not None:
        notes.append("layer_ops: %d 個の後処理を移す（%s。消す項目: %s）" % (len(ops) - 1, " → ".join(o["op"] for o in ops), "・".join(legacy_keys)))
    elif legacy_keys and old.get("layer_ops") is None:
        notes.append("後処理の項目 %s は、どれも空なので消す" % "・".join(legacy_keys))

    # 2. 揺れ物の初期値
    phys = (new.get("extras") or {}).get("physics")
    if phys:
        folded = []
        for p in phys:
            q, name, n = (fold_preset_free if a.format2 else fold_preset)(p, presets)
            folded.append(q)
            if name and not same(q, p):
                notes.append("揺れ物 %s: 初期値 %s で %d 項目をまとめる（残す項目 %d）" % (p.get("id"), name, n, len(q) - 2))
        new["extras"] = dict(new["extras"], physics=folded)

    # 3. 控えの項目
    found = {}
    new = retire(new, "", found)
    if found:
        notes.append("控えの項目を、作業フォルダへ移して消す: %s" % "・".join(found))

    # 4. format 2
    if a.format2:
        new = to_format2(new, notes)
        if canon(old, presets) != canon(new, presets):
            sys.exit("確かめで違いが出ました（初期値を入れて広げたあとの中身）。書き換えません")
    else:
        check_same(old, new, presets)
    finish(a, raw, path, new, notes, found)


def check_same(old, new, presets):
    """段階 2 の確かめ: 行う後処理の並び・広げた揺れ物・ほかの項目が、前と同じか（並びも含めて）"""
    if effective_ops(old) != effective_ops(new):
        sys.exit("確かめで違いが出ました（後処理の並び）。書き換えません")
    ph_old = [expand_preset(p, presets) for p in ((old.get("extras") or {}).get("physics") or [])]
    ph_new = [expand_preset(p, presets) for p in ((new.get("extras") or {}).get("physics") or [])]
    if not same(ph_old, ph_new):
        sys.exit("確かめで違いが出ました（揺れ物）。書き換えません")
    rest_old = retire({k: v for k, v in old.items() if k not in OPS_PRE_KINDS + OPS_POST_KINDS + ("layer_ops", "extras")}, "", {})
    rest_new = {k: v for k, v in new.items() if k not in ("layer_ops", "extras")}
    ex_old = retire({k: v for k, v in (old.get("extras") or {}).items() if k != "physics"}, "", {})
    ex_new = {k: v for k, v in (new.get("extras") or {}).items() if k != "physics"}
    if not same(rest_old, rest_new) or not same(ex_old, ex_new):
        sys.exit("確かめで違いが出ました（ほかの項目）。書き換えません")


def finish(a, raw, path, new, notes, found):
    """することを出し、書き換える（--dry なら出すだけ）"""
    for n in notes:
        print(n)
    if not notes:
        print("移す物はありません")
        return
    print("char.json: %d 行 → %d 行" % (raw.count("\n"), json.dumps(new, ensure_ascii=False, indent=1).count("\n") + 1))
    if a.dry:
        print("（--dry: 書き換えていません）")
        return
    bk = os.path.join(kenv.char_work(a.char), "_migrate")
    os.makedirs(bk, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    open(os.path.join(bk, "char_before_%s.json" % stamp), "w", encoding="utf-8", newline="\n").write(raw)
    if found:
        json.dump(found, open(os.path.join(bk, "retired_keys_%s.json" % stamp), "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
    open(path, "w", encoding="utf-8", newline="\n").write(json.dumps(new, ensure_ascii=False, indent=1) + ("\n" if raw.endswith("\n") else ""))
    print("書き換えた: %s（前の写し: %s）" % (path, bk))


if __name__ == "__main__":
    main()
