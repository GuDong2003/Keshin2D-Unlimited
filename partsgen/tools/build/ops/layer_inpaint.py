# -*- coding: utf-8 -*-
# layer_ops の処理「layer_inpaint」: レイヤーの、楕円（か多角形）の中を、まわりの色で埋める
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・CHAR・np・cv2 など）。
# 前は s70_layer_ops.py の、いちばん外のループだった（Unlimited のリファクタリングの段階 2 で、中身を変えずに関数にした。continue → return）

# ---------- レイヤーの、楕円（か多角形）の中を、まわりの明るい色から、なめらかに埋める（char.json の layer_ops の {"op": "layer_inpaint", ...}、前の書き方では layer_inpaint。書かなければ、しない = 前と同じ）
#   [{"layer": "胸リボン", "oval": [x0, y0, x1, y1]（3 倍の絵）か "poly": [[x, y], ...], "iters": 90, "ring_lum_min": 180}]
#   まわりの、明るい所（ring_lum_min より明るい。外の輪郭線は使わない）の色を初めの値にして、まわりの値の平均をくり返し入れる（ラプラスの埋め方）。
#   胸のうさぎのブローチの顔（中途半端に残った線と、紫のにじみ）を消して、顔なしにした（usagi）。確認の絵: 作業フォルダの _check/inpaint_<番号>.png
def op_layer_inpaint(ip_, ii_):
    names_ = [n_ for n_, *_ in spec]
    if ip_["layer"] not in names_ or spec[names_.index(ip_["layer"])][2] is None:
        print("layer_inpaint: %s はありません" % ip_["layer"]); return
    j_ = names_.index(ip_["layer"])
    cr_, ca_ = spec[j_][2]
    h_, w_ = ca_.shape[:2]
    if ip_.get("oval"):
        x0_, y0_, x1_, y1_ = [float(v) for v in ip_["oval"]]
        cx_, cy_, rx_, ry_ = (x0_ + x1_) / 2, (y0_ + y1_) / 2, max(1.0, (x1_ - x0_) / 2), max(1.0, (y1_ - y0_) / 2)
        yy_, xx_ = np.mgrid[0:h_, 0:w_]
        mk_ = ((((xx_ - cx_) / rx_) ** 2 + ((yy_ - cy_) / ry_) ** 2) <= 1.0) & (ca_ > 0.5)
    else:
        m8_ = np.zeros((h_, w_), np.uint8)
        cv2.fillPoly(m8_, [np.round(np.array(ip_["poly"], np.float32)).astype(np.int32)], 255)
        mk_ = (m8_ > 0) & (ca_ > 0.5)
    f_ = cr_.astype(np.float32)
    lum_ = 0.114 * f_[..., 0] + 0.587 * f_[..., 1] + 0.299 * f_[..., 2]
    ring_ = (cv2.dilate(mk_.astype(np.uint8), ell(9)) > 0) & ~mk_ & (ca_ > 0.9) & (lum_ > float(ip_.get("ring_lum_min", 180)))
    if not mk_.any() or not ring_.any():
        print("layer_inpaint: %s の範囲・まわりの色が取れません" % ip_["layer"]); return
    ys_, xs_ = np.where(mk_)
    by0_, by1_, bx0_, bx1_ = max(0, ys_.min() - 12), min(h_, ys_.max() + 13), max(0, xs_.min() - 12), min(w_, xs_.max() + 13)
    sub_ = f_[by0_:by1_, bx0_:bx1_].copy(); msub_ = mk_[by0_:by1_, bx0_:bx1_]
    sub_[msub_] = np.median(f_[ring_], axis=0)
    for _ in range(int(ip_.get("iters", 90))):
        nb_ = (np.roll(sub_, 1, 0) + np.roll(sub_, -1, 0) + np.roll(sub_, 1, 1) + np.roll(sub_, -1, 1)) * 0.25
        sub_[msub_] = nb_[msub_]
    out_ = f_.copy(); out_[by0_:by1_, bx0_:bx1_] = sub_
    spec[j_] = spec[j_][:2] + ((out_, ca_),) + spec[j_][3:]
    if check_on_():
        def on_i_(rr):
            al_ = ca_[by0_ - 30:by1_ + 30, bx0_ - 30:bx1_ + 30, None]
            return rr[by0_ - 30:by1_ + 30, bx0_ - 30:bx1_ + 30] * al_ + 128 * (1 - al_)
        sh_ = np.hstack([on_i_(f_), np.full((by1_ - by0_ + 60, 8, 3), 255.0), on_i_(out_)])
        save_check_("inpaint_%d.png" % ii_, cv2.resize(np.clip(sh_, 0, 255).astype(np.uint8), None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC))
    print("layer_inpaint: %s の %d 画素を、まわりの色で埋めた" % (ip_["layer"], int(mk_.sum())))


LAYER_OP_FUNCS["layer_inpaint"] = op_layer_inpaint
