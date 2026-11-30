# -*- coding: utf-8 -*-
# layer_ops の処理「layer_peel」: レイヤーの下の部分を、色の領域で、奥の別のレイヤーに分ける
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・CHAR・np・cv2 など）。
# 前は s70_layer_ops.py の、いちばん外のループだった（Unlimited のリファクタリングの段階 2 で、中身を変えずに関数にした。continue → return）

# ---------- レイヤーの下の部分を、色の領域で、奥の別のレイヤーに分ける（char.json の layer_ops の {"op": "layer_peel", ...}、前の書き方では layer_peel。書かなければ、しない = 前と同じ）
#   [{"from": "スカート", "name": "ペチコート", "y_min": 3 倍の絵の y, "gr_max": 6, "lum_min": 150, "line_r": 5, "fill_up": 画素, "fill_feather": 画素}]
#   y_min より下を、輪郭線（暗い線）で区切った塗りの領域に分け、領域の色（中央値）が「G − R が gr_max 以下（青くない）で、明るさが lum_min 以上」の
#   領域（白いペチコートと、そのひだの薄紫の影）を取り出す。輪郭線は、取り出す領域にだけ接する線を取り出し、残す領域にも接する線（青いフリルの
#   すその波線）は、手前に残す。取り出した物は、もとのレイヤーのすぐ下（奥）に入れる。fill_up: 取り出した物の上の端から、列ごとに、
#   その少し下の色を、上へ延ばす（揺れて、手前のすそが持ち上がっても、すき間に背景が見えない）。延ばすのは、もとのレイヤーの外形の内側だけ。
#   確認の絵: 作業フォルダの _check/peel_<番号>.png（左: 残した物、右: 取り出した物）
def op_layer_peel(pl_, k_):
    names_ = [n_ for n_, *_ in spec]
    if pl_["from"] not in names_ or spec[names_.index(pl_["from"])][2] is None:
        print("layer_peel: %s はありません" % pl_["from"]); return
    i_ = names_.index(pl_["from"]); it_ = spec[i_]
    r_, a_ = it_[2]
    rgb_ = r_.astype(np.float32)
    op_ = a_ > 0.5
    lum_ = rgb_ @ np.array([0.114, 0.587, 0.299], np.float32)          # 絵は B・G・R の順（cv2）
    below_ = np.zeros(op_.shape, bool); below_[int(pl_["y_min"]):] = True
    dark_ = op_ & (lum_ < float(pl_.get("line_lum", 150)))
    n_, lab_ = cv2.connectedComponents((op_ & ~dark_ & below_).astype(np.uint8), connectivity=4)
    take_ = np.zeros(op_.shape, bool); keep_ = np.zeros(op_.shape, bool)
    gr_ = rgb_[..., 1] - rgb_[..., 2]
    for k_ in range(1, n_):
        m_ = lab_ == k_
        if m_.sum() < 30:
            continue
        if np.median(gr_[m_]) <= float(pl_.get("gr_max", 6)) and np.median(lum_[m_]) >= float(pl_.get("lum_min", 150)):
            take_ |= m_
        else:
            keep_ |= m_
    keep_ |= op_ & ~dark_ & ~below_
    # 残す物: 残す領域と、それに接する輪郭線（line_r 画素以内。青いフリルのすその波線は、太いので広めに）と、そのふちのにじみ。
    # 取り出す物: y_min より下の、残す物でない全部（取り出す領域・その輪郭線・外のふちのにじみ）
    lr_ = int(pl_.get("line_r", 16))
    stay_ = keep_ | (dark_ & (cv2.dilate(keep_.astype(np.uint8), ell(2 * lr_ + 1)) > 0))
    stay_ = stay_ | ((cv2.dilate(stay_.astype(np.uint8), ell(9)) > 0) & ~take_ & ~op_)
    pm_ = (below_ & (a_ > 0.003) & ~stay_).astype(np.float32)
    pa_ = a_ * pm_
    sa_ = a_ * (1 - pm_)
    pr_ = r_.copy()
    fu_ = int(pl_.get("fill_up", 0))
    if fu_ > 0:
        # 列ごとに、上の端の少し下（明るい所だけ）の色をとり、横に大きくならした色で、上へ延ばす（列ごとの色のまま延ばすと、縦の縞になった）
        inside_ = cv2.erode(op_.astype(np.uint8), ell(9)) > 0
        fe_ = max(1.0, float(pl_.get("fill_feather", 20)))
        W_ = a_.shape[1]; top_ = np.full(W_, -1, np.int32); col_ = np.zeros((W_, 3), np.float32); wt_ = np.zeros(W_, np.float32)
        for x_ in np.where(take_.any(0))[0]:
            ys_ = np.where(take_[:, x_])[0]; y0_ = int(ys_.min()); top_[x_] = y0_
            band_ = ys_[(ys_ < y0_ + 60)]
            br_ = band_[lum_[band_, x_] > np.percentile(lum_[band_, x_], 40)] if len(band_) else band_
            if len(br_):
                col_[x_] = rgb_[br_, x_].mean(0); wt_[x_] = 1
        k1_ = cv2.getGaussianKernel(161, 40).ravel()
        smc_ = np.stack([np.convolve(col_[:, c] * wt_, k1_, 'same') for c in range(3)], 1) / np.maximum(np.convolve(wt_, k1_, 'same'), 1e-3)[:, None]
        for x_ in np.where(top_ >= 0)[0]:
            y0_ = int(top_[x_])
            yb_ = int(np.where(take_[:, x_])[0].max())
            for y_ in range(max(0, y0_ - fu_), yb_):
                if y_ >= y0_ + 4 and not (op_[y_, x_] and pa_[y_, x_] < 0.5):
                    continue                                    # 上の端より下は、残す物（波線など）の後ろの穴だけを埋める
                if not inside_[y_, x_] or pa_[y_, x_] > 0.99:
                    continue
                w_ = min(1.0, (y_ - (y0_ - fu_)) / fe_)
                if w_ > pa_[y_, x_]:
                    pr_[y_, x_] = smc_[x_]; pa_[y_, x_] = w_
    spec[i_] = it_[:2] + ((r_, sa_),) + it_[3:]
    spec.insert(i_, (pl_["name"],) + it_[1:2] + ((pr_, pa_),) + it_[3:])
    if pl_["from"] in EXTRA_NAMES:
        EXTRA_NAMES.add(pl_["name"])
    if check_on_():
        ys_, xs_ = np.where((a_ > 0.02) & below_)
        if len(xs_):
            bx_ = (max(0, xs_.min() - 40), max(0, ys_.min() - fu_ - 60), min(a_.shape[1], xs_.max() + 40), min(a_.shape[0], ys_.max() + 40))
            def on_g_(rr, aa):
                return (rr[bx_[1]:bx_[3], bx_[0]:bx_[2]] * aa[bx_[1]:bx_[3], bx_[0]:bx_[2], None] + 128 * (1 - aa[bx_[1]:bx_[3], bx_[0]:bx_[2], None])).astype(np.uint8)
            sh_ = np.hstack([on_g_(r_, sa_), np.full((bx_[3] - bx_[1], 20, 3), 255, np.uint8), on_g_(pr_, pa_)])
            save_check_("peel_%d.png" % k_, sh_)
    print("layer_peel: %s から %s を、すぐ下（奥）へ分けた（%d 画素）" % (pl_["from"], pl_["name"], int((pm_ > 0).sum())))


LAYER_OP_FUNCS["layer_peel"] = op_layer_peel
