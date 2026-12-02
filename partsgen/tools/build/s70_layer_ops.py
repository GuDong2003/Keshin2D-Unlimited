# -*- coding: utf-8 -*-
# build2.py の段階: レイヤーの後処理（char.json の layer_ops）の、髪より前の分を行う。髪のあとの分は s85_layer_ops_post.py
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
#
# layer_ops: 後処理を、行う順に並べた 1 本のリスト。1 つの処理は、build/ops/<名前>.py の関数 1 つ（op_<名前>(設定, 番号)）。
#   "layer_ops": [
#     {"op": "underlay", "layer": "胴", "under": ["腕左", "腕右"], ...},
#     {"op": "joint_split", "from": "腕左", "upper": "上腕左", "lower": "前腕左", "cut": [[x, y], ...]},
#     {"op": "skin_match", "layers": ["前腕左", "前腕右"]},
#     {"op": "hair"},                                   ← ここで、髪の房・重ねる層の髪を組み立てる（s80_hair.py）
#     {"op": "layer_cut_top", "layer": "輪郭ベース", "y": 800}
#   ]
#   {"op": "hair"} を書かなければ、処理の種類ごとの、前と同じ所で行う（OPS_PRE_KINDS は髪の前、OPS_POST_KINDS は髪のあと）。
#   番号（関数の第 2 引数）は、同じ種類の処理の中での順番（0 から）。確認の絵の名前（_check/split_0.png など）に使う。
# 前の書き方（underlay・split・… を、種類ごとの別の項目に書く）は、もう読まない（書いてあれば、止まって知らせる。layer_ops に書き直す）。

OPS_PRE_KINDS = ("underlay", "split", "joint_split", "layer_cut_curve", "layer_inpaint", "skin_match", "sclera_soft", "layer_peel")
OPS_POST_KINDS = ("layer_cut_top", "hat_parts", "layer_order")
LAYER_OP_FUNCS = {}                 # 種類 → 関数（ops/<種類>.py が登録する）


def load_layer_ops_():
    """ops/ の処理を読み込む（_common.py が先 = 名前の順）"""
    for f in sorted(os.listdir(os.path.join(STAGE_DIR, "ops"))):
        if f.endswith(".py"):
            p = os.path.join(STAGE_DIR, "ops", f)
            exec(compile(open(p, encoding="utf-8").read(), p, "exec"), globals())


def layer_ops_list_(char):
    """char.json から、(髪より前の処理, 髪のあとの処理) を作る。どちらも [(種類, 設定, 番号), ...]"""
    legacy = [k for k in OPS_PRE_KINDS + OPS_POST_KINDS if k in char]
    if legacy:
        sys.exit("char.json: 前の書き方の %s は、もう読みません。layer_ops に、行う順に {\"op\": \"<種類>\", ...} で書き直します（WORKFLOW.md の「レイヤーの後処理を、行う順に並べる」）" % "・".join(legacy))
    ops = list(char.get("layer_ops") or [])
    bad = [o.get("op") for o in ops if o.get("op") != "hair" and o.get("op") not in LAYER_OP_FUNCS]
    if bad:
        sys.exit("char.json の layer_ops: 知らない処理 %s（使えるのは %s と hair）" % ("・".join(map(str, bad)), "・".join(sorted(LAYER_OP_FUNCS))))
    n_hair = sum(1 for o in ops if o.get("op") == "hair")
    if n_hair > 1:
        sys.exit('char.json の layer_ops: {"op": "hair"} は 1 つだけ書けます')
    count, pre, post = {}, [], []
    after_hair = False
    for o in ops:
        k = o["op"]
        if k == "hair":
            after_hair = True
            continue
        n = count.get(k, 0)
        count[k] = n + 1
        (post if (after_hair if n_hair else k in OPS_POST_KINDS) else pre).append((k, o, n))
    # 白目のふちをなじませる処理の初期値（char.json の sclera_soft_default。"format": 2 の初期値に入っている）。
    # layer_ops に sclera_soft を自分で書いたキャラ（usagi）は、そちらだけを行う（2 回はしない）。使わないキャラは "sclera_soft_default": null
    ssd = char.get("sclera_soft_default")
    if isinstance(ssd, dict) and not any(k == "sclera_soft" for k, _, _ in pre + post):
        n = count.get("sclera_soft", 0)
        count["sclera_soft"] = n + 1
        pre.append(("sclera_soft", dict(ssd, op="sclera_soft"), n))
    return pre, post


def run_layer_ops_(ops):
    for kind, o, n in ops:
        LAYER_OP_FUNCS[kind](o, n)


load_layer_ops_()
LAYER_OPS_PRE, LAYER_OPS_POST = layer_ops_list_(CHAR)
run_layer_ops_(LAYER_OPS_PRE)
