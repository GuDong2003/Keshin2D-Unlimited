# -*- coding: utf-8 -*-
# layer_ops の処理「layer_cut_top」: レイヤーの上の部分を消す
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・CHAR・np・cv2 など）。
# 前は s85_layer_order.py の、いちばん外のループだった（Unlimited のリファクタリングの段階 2 で、中身を変えずに関数にした。continue → return）

# ---------- レイヤーの上の部分を消す（char.json の layer_ops の {"op": "layer_cut_top", ...}、前の書き方では layer_cut_top。書かなければ、しない = 前と同じ）
#   [{"layer": "輪郭ベース", "y": 3 倍の絵の y, "feather": 画素}]: その高さより上を透明にする（境目は feather でぼかす）。
#   いつも髪に隠れている頭のてっぺんの肌の輪郭線が、下を向いたとき、頭頂の髪の上から、赤い線になってのぞいた（usagi）
def op_layer_cut_top(ct_, k_):
    names_ = [n_ for n_, *_ in spec]
    if ct_["layer"] not in names_ or spec[names_.index(ct_["layer"])][2] is None:
        print("layer_cut_top: %s はありません" % ct_["layer"]); return
    j_ = names_.index(ct_["layer"])
    cr_, ca_ = spec[j_][2]
    ramp_ = np.clip((np.arange(ca_.shape[0], dtype=np.float32) - float(ct_["y"])) / max(1.0, float(ct_.get("feather", 20))), 0, 1)[:, None]
    spec[j_] = spec[j_][:2] + ((cr_, ca_ * ramp_),) + spec[j_][3:]
    print("layer_cut_top: %s の y %d より上を消した" % (ct_["layer"], ct_["y"]))


LAYER_OP_FUNCS["layer_cut_top"] = op_layer_cut_top
