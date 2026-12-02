# -*- coding: utf-8 -*-
# layer_ops の処理「layer_cut_curve」: レイヤーの、折れ線より上を消し、切り口に輪郭線を引く
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・CHAR・np・cv2 など）。
# 前は s70_layer_ops.py の、いちばん外のループだった（Unlimited のリファクタリングの段階 2 で、中身を変えずに関数にした。continue → return）

# ---------- レイヤーの、折れ線より上を消し、見える区間の切り口に輪郭線を引く（char.json の layer_ops の {"op": "layer_cut_curve", ...}、前の書き方では layer_cut_curve。書かなければ、しない = 前と同じ）
#   [{"layer": "上腕左", "pts": [[x, y], ...]（3 倍の絵。左から右へ）, "feather": 1.5, "line_x": [x0, x1], "line_width": 9, "line_color": [R, G, B], "side": "below"}]
#   side: "below" で、折れ線より下を消す（書かなければ、上を消す = 前と同じ）
#   折れ線の x の範囲だけで、折れ線より上を透明にする。line_x の区間だけ、切り口のすぐ下に、輪郭線を引き直す（line_color を書かなければ、
#   折れ線の始まりのまわりの、そのレイヤーの暗い線の色）。描かせた袖の、肩の付け根の描き足しが、胴の肩の線より上へ、白いお山になって
#   はみ出し、袖の上の線と、胴の肩の角が、段差になった（usagi）。確認の絵: 作業フォルダの _check/cut_curve_<番号>.png
def op_layer_cut_curve(cc_, ci_):
    names_ = [n_ for n_, *_ in spec]
    if cc_["layer"] not in names_ or spec[names_.index(cc_["layer"])][2] is None:
        print("layer_cut_curve: %s はありません" % cc_["layer"]); return
    j_ = names_.index(cc_["layer"])
    cr_, ca_ = spec[j_][2]
    pts_ = sorted([(float(x), float(y)) for x, y in cc_["pts"]])
    h_, w_ = ca_.shape[:2]
    xs_ = np.arange(w_, dtype=np.float32)
    cy_ = np.interp(xs_, [p_[0] for p_ in pts_], [p_[1] for p_ in pts_])
    yy_ = np.arange(h_, dtype=np.float32)[:, None]
    in_x_ = (xs_ >= pts_[0][0]) & (xs_ <= pts_[-1][0])
    fe_ = max(0.5, float(cc_.get("feather", 1.5)))
    keep_ = np.where(in_x_[None, :], np.clip((yy_ - cy_[None, :]) / fe_ + 0.5, 0.0, 1.0), 1.0)
    if cc_.get("side") == "below":
        # "side": "below"（書かなければ "above" = 前と同じ）: 折れ線より下を消す。体の絵（シャツ）の、服のすそより下に写っている太ももを消して、
        # 脚は、別に描かせた脚の絵（すその後ろ）だけから出す（体の絵の下の端で、太ももが平らに切れて、継ぎ目になるため。akuma）
        keep_ = np.where(in_x_[None, :], np.clip((cy_[None, :] - yy_) / fe_ + 0.5, 0.0, 1.0), 1.0)
    na_ = (ca_ * keep_).astype(np.float32)
    nr_ = cr_.astype(np.float32).copy()
    if cc_.get("line_x") and float(cc_.get("line_width", 0)) > 0:
        lx0_, lx1_ = float(cc_["line_x"][0]), float(cc_["line_x"][1])
        lw_ = int(round(float(cc_["line_width"])))
        if cc_.get("line_color"):
            lc_ = np.array(cc_["line_color"][::-1], np.float32)          # R・G・B → B・G・R
        else:
            px_, py_ = int(pts_[0][0]), int(np.interp(pts_[0][0], [p_[0] for p_ in pts_], [p_[1] for p_ in pts_]))
            win_ = cr_[max(0, py_ - 30):py_ + 30, max(0, px_ - 40):px_ + 10].astype(np.float32); wa_ = ca_[max(0, py_ - 30):py_ + 30, max(0, px_ - 40):px_ + 10]
            lum_ = win_ @ np.array([0.114, 0.587, 0.299], np.float32)
            dk_ = (lum_ < 110) & (wa_ > 0.9)
            lc_ = np.median(win_[dk_], axis=0) if dk_.sum() > 20 else np.array([142, 52, 102], np.float32)
        sx_ = np.linspace(lx0_, lx1_, max(8, int(lx1_ - lx0_) // 2))
        sy_ = np.interp(sx_, [p_[0] for p_ in pts_], [p_[1] for p_ in pts_]) + lw_ * 0.5
        lm_ = np.zeros((h_, w_), np.uint8)
        cv2.polylines(lm_, [np.round(np.stack([sx_, sy_], 1) * 4).astype(np.int32)], False, 255, thickness=lw_, lineType=cv2.LINE_AA, shift=2)
        la_ = (lm_.astype(np.float32) / 255.0) * np.clip(na_ * 2.0, 0.0, 1.0)
        nr_ = nr_ * (1.0 - la_[..., None]) + lc_[None, None, :] * la_[..., None]
    spec[j_] = spec[j_][:2] + ((nr_, na_),) + spec[j_][3:]
    if check_on_():
        bx_ = (int(max(0, pts_[0][0] - 60)), int(max(0, min(p_[1] for p_ in pts_) - 90)), int(min(w_, pts_[-1][0] + 40)), int(min(h_, max(p_[1] for p_ in pts_) + 90)))

        def on_g2_(rr, aa):
            return (rr[bx_[1]:bx_[3], bx_[0]:bx_[2]] * aa[bx_[1]:bx_[3], bx_[0]:bx_[2], None] + 128 * (1 - aa[bx_[1]:bx_[3], bx_[0]:bx_[2], None]))
        sh_ = np.hstack([on_g2_(cr_.astype(np.float32), ca_), np.full((bx_[3] - bx_[1], 8, 3), 255.0), on_g2_(nr_, na_)])
        save_check_("cut_curve_%d.png" % ci_, cv2.resize(np.clip(sh_, 0, 255).astype(np.uint8), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
    print("layer_cut_curve: %s を折れ線で整えた（x %.0f〜%.0f）" % (cc_["layer"], pts_[0][0], pts_[-1][0]))


LAYER_OP_FUNCS["layer_cut_curve"] = op_layer_cut_curve
