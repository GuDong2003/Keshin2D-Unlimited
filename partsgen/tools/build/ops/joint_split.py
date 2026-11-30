# -*- coding: utf-8 -*-
# layer_ops の処理「joint_split」: 腕・脚を、関節で 2 つのレイヤーに分ける
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・CHAR・np・cv2 など）。
# 前は s70_layer_ops.py の、いちばん外のループだった（Unlimited のリファクタリングの段階 2 で、中身を変えずに関数にした。continue → return）

# ---------- 腕・脚を、関節で 2 つのレイヤーに分ける（char.json の layer_ops の {"op": "joint_split", ...}、前の書き方では joint_split。書かなければ、しない = 前と同じ）
#   [{"from": "腕左", "upper": "上腕左", "lower": "前腕左", "cut": [[x, y], ...]（3 倍の絵。左から右への折れ線。端より外は、端の高さのまま）,
#     "overlap": 画素, "feather": 画素, "lower_front": false}]
#   折れ線より上を upper、下を lower にする。lower には、折れ線より overlap だけ上まで、もとの絵を残す（関節の差し込み代。upper の裏に隠れる。
#   関節が曲がっても、すき間が開かない）。重ね順は、lower が奥、upper が手前（lower_front: true で逆）。どちらも、もとのレイヤーと同じ場所に入る。
#   脚は、ひざの上の色の切り替えの線、腕は、肘の袖の絞りの線で切ると、切り口が、もとの絵の線になる（usagi）
def op_joint_split(js_, k_):
    names_ = [n_ for n_, *_ in spec]
    if js_["from"] not in names_ or spec[names_.index(js_["from"])][2] is None:
        print("joint_split: %s はありません" % js_["from"]); return
    i_ = names_.index(js_["from"]); it_ = spec[i_]
    r_, a_ = it_[2]
    pts_ = sorted([(float(x), float(y)) for x, y in js_["cut"]])
    cy_ = np.interp(np.arange(a_.shape[1], dtype=np.float32), [p[0] for p in pts_], [p[1] for p in pts_])[None, :]
    yy_ = np.arange(a_.shape[0], dtype=np.float32)[:, None]
    fe_ = max(1.0, float(js_.get("feather", 3)))
    up_a_ = a_ * np.clip((cy_ - yy_) / fe_ + 0.5, 0, 1)
    lo_a_ = a_ * np.clip((yy_ - (cy_ - float(js_.get("overlap", 100)))) / fe_ + 0.5, 0, 1)
    up_ = (js_["upper"],) + it_[1:2] + ((r_, up_a_),) + it_[3:]
    lo_ = (js_["lower"],) + it_[1:2] + ((r_.copy(), lo_a_),) + it_[3:]
    spec[i_:i_ + 1] = [up_, lo_] if js_.get("lower_front") else [lo_, up_]
    if js_["from"] in EXTRA_NAMES:                       # 追加で描かせた絵から分けた物は、揺れ物（extras.physics）に使える
        EXTRA_NAMES.update([js_["upper"], js_["lower"]])
    print("joint_split: %s -> %s（奥）・%s（手前）" % (js_["from"], *( (js_["upper"], js_["lower"]) if js_.get("lower_front") else (js_["lower"], js_["upper"]))))


LAYER_OP_FUNCS["joint_split"] = op_joint_split
