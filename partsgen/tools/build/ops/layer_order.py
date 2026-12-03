# -*- coding: utf-8 -*-
# layer_ops の処理「layer_order」: レイヤーの重ね順を、置き直す
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・CHAR・np・cv2 など）。
# 前は s85_layer_order.py の、いちばん外のループだった（Unlimited のリファクタリングの段階 2 で、中身を変えずに関数にした。continue → return）

# ---------- レイヤーの重ね順を、置き直す（char.json の layer_ops の {"op": "layer_order", ...}、前の書き方では layer_order。書かなければ、しない = 前と同じ）
#   [{"name": 動かすレイヤー, "under": 相手}, {"name": 動かすレイヤー, "over": 相手}, ...]（書いた順に行う。under = 相手のすぐ下、over = 相手のすぐ上）
#   房の重ね順は、道具が、絵から決める。髪の間を通る硬い物（ヘッドホンのバンドの上に、まん中の前髪の根元が掛かる、など）は、
#   基準画像の重なりを見て、ここで決める。房の名前は、model.json の hairClumps か、char.json の hair.front・back の layers の name で見る（重なりは hair/layers/_layers_overlay.png）
def op_layer_order(mv_, k_):
    names_ = [n_ for n_, *_ in spec]
    tgt_ = mv_.get("under") or mv_.get("over")
    if mv_.get("name") not in names_ or tgt_ not in names_ or mv_.get("name") == tgt_:
        print("layer_order: %s は動かしません（%s が、モデルにありません。名前を確かめます）" % (mv_.get("name"), " と ".join(n_ for n_ in (mv_.get("name"), tgt_) if n_ not in names_) or tgt_))
        return
    it_ = spec.pop(names_.index(mv_["name"]))
    j_ = [n_ for n_, *_ in spec].index(tgt_)
    spec.insert(j_ if mv_.get("under") else j_ + 1, it_)
    print("layer_order: %s を、%s のすぐ%sへ移しました" % (mv_["name"], tgt_, "下" if mv_.get("under") else "上"))


LAYER_OP_FUNCS["layer_order"] = op_layer_order
