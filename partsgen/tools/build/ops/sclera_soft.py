# -*- coding: utf-8 -*-
# layer_ops の処理「sclera_soft」: 白目と肌の境目を、肌の色へなじませる
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・CHAR・np・cv2 など）。
# 前は s70_layer_ops.py の、いちばん外の if だった（Unlimited のリファクタリングの段階 2 で、中身を変えずに関数にした。continue → return）

# ---------- 白目と肌の境目を、肌の色へなじませる（char.json の layer_ops の {"op": "sclera_soft", ...}、前の書き方では sclera_soft。書かなければ、しない = 前と同じ）
#   {"tint_px": 15, "strength": 0.72, "blur": 2.5, "top_keep": 0.25, "ref": "輪郭ベース"}（"skin_rgb": [R, G, B] で肌の色を決めてもよい）
#   色: 白目のふちから内側 tint_px 画素で、肌の色へ 2 次の曲線で寄せる（不透明度は変えないので、白目の形で切り抜く瞳は、ふちでも透けない）。
#   不透明度: ふちを、対称のガウスで blur だけぼかす（0.5 の所は動かないので、まぶたの線 lid_curves・まばたきは、ずれない）。
#   白目の上の部分（高さの top_keep より上）と、暗い所（上まぶたの影）は、どちらも変えない。目頭のふちに輪郭線の無い絵で、白目の切り抜きが、
#   肌の上に、くっきり見えた（usagi）
def op_sclera_soft(ss_, k_):
    names_ = [n_ for n_, *_ in spec]
    if ss_.get("skin_rgb"):
        skin_bgr_ = np.array(ss_["skin_rgb"][::-1], np.float32)
    else:
        ref_n_ = ss_.get("ref", LAYER_NAMES["face"])
        skin_bgr_ = None
        if ref_n_ in names_ and spec[names_.index(ref_n_)][2] is not None:
            rb_, ra_ = spec[names_.index(ref_n_)][2]
            rf_ = rb_.astype(np.float32)
            rm_ = (ra_ > 0.94) & (rf_[..., 2] > 200) & (rf_[..., 2] - rf_[..., 0] > 10) & (rf_[..., 2] - rf_[..., 1] > 8)
            skin_bgr_ = np.median(rf_[rm_], axis=0) if rm_.sum() > 50 else None
        if skin_bgr_ is None:
            skin_bgr_ = np.array([232.0, 229.0, 253.0], np.float32)
    tint_px_, strength_ = float(ss_.get("tint_px", 15)), float(ss_.get("strength", 0.72))
    blur_s_, top_k_ = float(ss_.get("blur", 2.5)), float(ss_.get("top_keep", 0.25))
    for wn_ in ss_.get("layers", LAYER_NAMES["sclera"]):
        if wn_ not in names_ or spec[names_.index(wn_)][2] is None:
            print("sclera_soft: %s はありません" % wn_); continue
        idx_ = names_.index(wn_); it_ = spec[idx_]
        bgr_, a_ = it_[2]
        f_ = bgr_.astype(np.float32)
        m_ = (a_ > 0.5).astype(np.uint8)
        ys_ = np.where(m_.any(1))[0]
        if not len(ys_):
            continue
        y0_, y1_ = ys_.min(), ys_.max()
        dist_ = cv2.distanceTransform(m_, cv2.DIST_L2, 5)
        yn_ = (np.arange(a_.shape[0], dtype=np.float32)[:, None] - y0_) / max(1.0, float(y1_ - y0_))
        lum_ = 0.114 * f_[..., 0] + 0.587 * f_[..., 1] + 0.299 * f_[..., 2]
        wz_ = np.clip((yn_ - top_k_) / 0.18, 0.0, 1.0) * np.clip((lum_ - 220.0) / 20.0, 0.0, 1.0)
        t_ = (np.clip(1.0 - dist_ / max(1.0, tint_px_), 0.0, 1.0) ** 2) * strength_ * wz_
        out_f_ = f_ * (1.0 - t_[..., None]) + skin_bgr_[None, None, :] * t_[..., None]
        out_f_ = np.where((a_ > 0.1)[..., None], out_f_, skin_bgr_[None, None, :])     # ぼかして外へ広がる所が、黒ずまないように
        out_a_ = a_
        if blur_s_ > 0:
            ab_ = cv2.GaussianBlur(a_.astype(np.float32), (0, 0), blur_s_)
            wd_ = np.clip(cv2.dilate(wz_.astype(np.float32), ell(15)), 0, 1)
            out_a_ = a_ * (1.0 - wd_) + ab_ * wd_
        spec[idx_] = it_[:2] + ((np.clip(out_f_, 0, 255).astype(np.float32), np.clip(out_a_, 0, 1).astype(np.float32)),) + it_[3:]
        print("sclera_soft: %s の白目のふちを、肌の色 RGB %s へなじませた（tint_px %.0f・blur %.1f）" % (wn_, skin_bgr_[::-1].round(1).tolist(), tint_px_, blur_s_))


LAYER_OP_FUNCS["sclera_soft"] = op_sclera_soft
