# -*- coding: utf-8 -*-
# layer_ops の処理「skin_match」: レイヤーの肌の色を、基準のレイヤーの色にそろえる
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・CHAR・np・cv2 など）。
# 前は s70_layer_ops.py の、いちばん外のループだった（Unlimited のリファクタリングの段階 2 で、中身を変えずに関数にした。continue → return）

# ---------- 指定したレイヤーの肌の色を、基準のレイヤー（顔の肌）の色にそろえる（char.json の skin_match。書かなければ、しない = 前と同じ）
#   [{"layers": ["前腕左", "前腕右"], "ref": "輪郭ベース", "strength": 1.0, "rb_min": 5, "rg_min": 4, "lum_min": 165}]
#   肌の画素（R − B・R − G・明るさの 3 つの条件のやわらかい重み）だけを、白（255）からの距離に倍率を掛けて、基準の肌の中央値の色へ寄せる
#   （ハイライトが白く飛ばず、指先の淡いピンクや影の濃さの比が保たれる）。袖の白・水色・輪郭線は、重みが 0 なので変わらない。
#   確認の絵: 作業フォルダの _check/skin_match.png（左: 顔の肌、中: 直す前、右: 直したあと）
def skin_med_(bgr_, a_, rb_min_, rg_min_, lum_min_):
    f_ = bgr_.astype(np.float32); b_, g_, r_ = f_[..., 0], f_[..., 1], f_[..., 2]
    lum_ = 0.114 * b_ + 0.587 * g_ + 0.299 * r_
    m_ = (a_ > 0.94) & (r_ > 170) & (r_ - b_ > rb_min_ + 5) & (r_ - g_ > rg_min_ + 4) & (lum_ > lum_min_ + 20)
    return (np.median(f_[m_], axis=0) if m_.sum() > 50 else None), m_


def op_skin_match(sm_, k_):
    names_ = [n_ for n_, *_ in spec]
    ref_n_ = sm_.get("ref", LAYER_NAMES["face"])
    if ref_n_ not in names_ or spec[names_.index(ref_n_)][2] is None:
        print("skin_match: 基準 %s がありません" % ref_n_); return
    rb_min_, rg_min_, lum_min_ = float(sm_.get("rb_min", 5)), float(sm_.get("rg_min", 4)), float(sm_.get("lum_min", 165))
    st_ = float(sm_.get("strength", 1.0))
    ref_bgr_, ref_m_ = skin_med_(*spec[names_.index(ref_n_)][2], rb_min_, rg_min_, lum_min_)
    if ref_bgr_ is None:
        print("skin_match: 基準 %s の肌が見つかりません" % ref_n_); return
    tiles_ = []
    for ln_ in sm_.get("layers") or []:
        if ln_ not in names_ or spec[names_.index(ln_)][2] is None:
            print("skin_match: %s はありません" % ln_); continue
        idx_ = names_.index(ln_); it_ = spec[idx_]
        bgr_, a_ = it_[2]
        src_bgr_, _ = skin_med_(bgr_, a_, rb_min_, rg_min_, lum_min_)
        if src_bgr_ is None:
            print("skin_match: %s に肌が見つかりません" % ln_); continue
        f_ = bgr_.astype(np.float32); b_, g_, r_ = f_[..., 0], f_[..., 1], f_[..., 2]
        lum_ = 0.114 * b_ + 0.587 * g_ + 0.299 * r_
        w_ = (np.clip((r_ - b_ - rb_min_) / 10.0, 0, 1) * np.clip((r_ - g_ - rg_min_) / 10.0, 0, 1) * np.clip((lum_ - lum_min_) / 30.0, 0, 1) * st_)[..., None]
        ratio_ = np.clip((255.0 - ref_bgr_) / np.maximum(255.0 - src_bgr_, 1.0), 0.45, 1.35)
        out_ = np.clip(f_ * (1 - w_) + (255.0 - (255.0 - f_) * ratio_[None, None, :]) * w_, 0, 255).astype(np.float32)
        spec[idx_] = it_[:2] + ((out_, a_),) + it_[3:]
        aft_, _ = skin_med_(out_, a_, rb_min_, rg_min_, lum_min_)
        print("skin_match: %s RGB %s -> %s（基準 %s）" % (ln_, src_bgr_[::-1].round(1).tolist(), (aft_[::-1].round(1).tolist() if aft_ is not None else None), ref_bgr_[::-1].round(1).tolist()))
        # 確認の絵: 肌の画素のある所（手）のまわり
        ys_, xs_ = np.where(w_[..., 0] > 0.3)
        if len(xs_):
            cy_, cx_ = int(np.median(ys_)), int(np.median(xs_))
            y0_, x0_ = max(0, cy_ - 220), max(0, cx_ - 220)
            def tile_(rr, aa):
                c_ = rr[y0_:y0_ + 440, x0_:x0_ + 440]; al_ = aa[y0_:y0_ + 440, x0_:x0_ + 440, None]
                t_ = np.full((440, 440, 3), 128, np.float32); t_[:c_.shape[0], :c_.shape[1]] = c_ * al_ + 128 * (1 - al_)
                return t_
            tiles_.append(np.hstack([tile_(bgr_, a_), np.full((440, 10, 3), 255, np.float32), tile_(out_, a_)]))
    if tiles_ and check_on_():
        rb_, ra_ = spec[names_.index(ref_n_)][2]
        ys_, xs_ = np.where(ref_m_)
        cy_, cx_ = int(np.median(ys_)), int(np.median(xs_))
        face_ = np.full((440, 440, 3), 128, np.float32)
        c_ = rb_[max(0, cy_ - 220):cy_ + 220, max(0, cx_ - 220):cx_ + 220]; al_ = ra_[max(0, cy_ - 220):cy_ + 220, max(0, cx_ - 220):cx_ + 220, None]
        face_[:c_.shape[0], :c_.shape[1]] = c_ * al_ + 128 * (1 - al_)
        rows_ = [np.hstack([face_, np.full((440, 10, 3), 255, np.float32), t_]) for t_ in tiles_]
        save_check_("skin_match.png", np.vstack(rows_).astype(np.uint8))


LAYER_OP_FUNCS["skin_match"] = op_skin_match
