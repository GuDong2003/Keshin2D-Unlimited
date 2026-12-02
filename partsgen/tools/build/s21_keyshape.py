# -*- coding: utf-8 -*-
# build2.py の段階: キーの形（目と口のキーの絵。key_eye_clean・key_mouth_no_teeth・key_mouth_alias・key_mouth_lighten・key_mouth_scale）
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 285〜479 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）

# ---------- キーの形（keyshape.py の出力。<作業フォルダ>/key）。エンジンが、キーとキーの間を、線の変形でつなぐ
# 目: key/eye.json と key/eye_<名前>.png（まつげだけ）、key/eye_under.png（下まつげ・目尻の線・二重の線）。画面左の目の見本の範囲へ置き、
#     画面右の目へは、左右を返して、瞳の中心を合わせて置く。線（T・B・L）は、書き出しの最後に、モデルの座標へ直す
# 口: key/mouth.json と key/mouth_<名前>.png
KEY_DIR = os.environ.get("KEY_DIR", "")
KEY_CLEAN_CHK_ = {}                      # key_eye_clean の確認の絵（消す前と、あと）
KEY_EYE, KEY_EYE_IMG, KEY_EYE_POS, KEY_MOUTH, KEY_MOUTH_IMG = None, {}, None, None, {}
# char.json の key_eye_adjust: {"キーの名前": {"sx": 横の倍率, "sy": 縦の倍率, "dx": 画素, "dy": 画素}}（書かなければ、しない = 前と同じ）。
# そのキーの絵と線だけを、key_eye_scale・key_eye_dy に重ねて、瞳の中心を軸に縮め・ずらす（3 倍の絵の画素）。dx は、鼻の側（目頭の側）が +、外が −
#（画面右の目には、左右を返して効く）。dy は + で下。"crease"・"under"・"corner"（二重の線・下まつげ・目尻の線の絵）にも書ける。
# 描かせたシートの閉じた目（closed・smileClosed）が、開いた目より目頭の側へ寄って・大きく描かれ、目を閉じると、目と目が近く・大きく見えたとき（akuma）
def key_eye_adj_(nm_):
    a_ = (CHAR.get("key_eye_adjust") or {}).get(nm_)
    if not a_:
        return None
    return float(a_.get("sx", 1.0)), float(a_.get("sy", 1.0)), float(a_.get("dx", 0.0)), float(a_.get("dy", 0.0))
if KEY_DIR and os.path.isfile(os.path.join(KEY_DIR, "eye.json")) and os.path.isfile(os.path.join(pdir, "manifest.json")):
    KEY_EYE = json.load(open(os.path.join(KEY_DIR, "eye.json")))
    kb_ = KEY_EYE["box"]
    nt_ = json.load(open(os.path.join(pdir, "manifest.json"), encoding="utf-8"))["notes"]
    cxL_, cyL_ = nt_["eye_L"]["box"][0] + nt_["eye_L"]["iris_circle_in_box"][0], nt_["eye_L"]["box"][1] + nt_["eye_L"]["iris_circle_in_box"][1]
    cxR_, cyR_ = nt_["eye_R"]["box"][2] - nt_["eye_R"]["iris_circle_in_box"][0], nt_["eye_R"]["box"][1] + nt_["eye_R"]["iris_circle_in_box"][1]
    x0R_, dyR_ = int(round(cxR_ - (kb_[2] - cxL_))), int(round(cyR_ - cyL_))
    KEY_EYE_POS = (x0R_, dyR_)
    # キーの絵と線を、上下にずらす（3 倍の絵の画素。char.json の key_eye_dy。＋で下へ）。描かせたシートの目は、基準画像の目と、高さが少しずれる
    # （kurage02: 上まぶた・下まぶたとも、基準より 6〜10 画素高かった）。fidscale.py で、基準画像と同じ縮尺に並べて測って決める
    KDY_ = int(round(float(CHAR.get("key_eye_dy", 0))))
    # キーの絵と線を、瞳の中心を軸に縮める（char.json の key_eye_scale。数 1 つか [横, 縦]。書かなければ 1 = 前と同じ）。
    # 描かせたシートの目が、基準画像の目より大きく描かれたとき（例: 横 1.15 倍・縦 1.3 倍）。fidscale.py の目の拡大で測って決める
    KSC_ = CHAR.get("key_eye_scale", 1.0)
    KSX_, KSY_ = (float(KSC_[0]), float(KSC_[1])) if isinstance(KSC_, list) else (float(KSC_), float(KSC_))
    kw_, kh_ = kb_[2] - kb_[0], kb_[3] - kb_[1]
    kwS_, khS_ = int(round(kw_ * KSX_)), int(round(kh_ * KSY_))
    kxL_ = int(round(cxL_ - (cxL_ - kb_[0]) * KSX_)); kxR_ = int(round(cxR_ - (cxR_ - x0R_) * KSX_))
    kyL_ = int(round(cyL_ - (cyL_ - kb_[1]) * KSY_))
    if auto_on_("closed"):
        # auto_calib の closed: 目を閉じた・細めたキーの、まつげの目頭の端が、開いた目より鼻の側へ出ていたら、その分だけ外へずらす（key_eye_adjust の dx）。
        # 目を閉じたとき・まばたきの途中・照れで、両目が寄って見えた（akuma: 目頭どうしの間が 18〜28 画素 狭かった）。char.json に、そのキーを書いてあれば、しない
        def kxmax_(nm_):
            fp_ = os.path.join(KEY_DIR, "eye_%s.png" % nm_)
            if not os.path.isfile(fp_):
                return None
            a_ = imread_rgba(fp_)[..., 3] > 128
            xs_ = np.where(a_.sum(0) >= 3)[0]
            return int(xs_.max()) if len(xs_) else None
        xo_ = kxmax_("open")
        radj_ = RAW_CHAR.get("key_eye_adjust") or {}
        def x3_(nm_, xk_):
            """シートの列 xk_ を、そのキーを置いたときの 3 倍の絵の x にする（key_eye_adjust の sx・dx も入れる）"""
            ad_ = (CHAR.get("key_eye_adjust") or {}).get(nm_) or {}
            return cxL_ + (kb_[0] + (xk_ + 0.5) * kw_ / float(KEY_EYE["canvas"][0]) - cxL_) * KSX_ * float(ad_.get("sx", 1.0)) + float(ad_.get("dx", 0.0))
        for nm_ in KEY_EYE["keys"]:
            # char.json に、そのキーの dx を書いてあれば、しない。sx・sy だけ書いたキー（閉じた目を手で縮めた）は、縮めたあとの目頭で dx を決める
            if nm_ == "open" or "dx" in (radj_.get(nm_) or {}) or xo_ is None:
                continue
            xk_ = kxmax_(nm_)
            if xk_ is None:
                continue
            ov_ = x3_(nm_, xk_) - x3_("open", xo_)
            if ov_ >= 8:
                adj_all_ = CHAR.get("key_eye_adjust") or {}
                adj_all_[nm_] = dict(adj_all_.get(nm_) or {}, dx=-int(round(ov_)))
                CHAR["key_eye_adjust"] = adj_all_
                AUTO_LOG.setdefault("key_eye_adjust", {})[nm_] = {"dx": -int(round(ov_))}
                print("auto_calib: key_eye_adjust.%s.dx = %d（目頭の端が、開いた目より %.0f 画素 鼻の側）" % (nm_, -int(round(ov_)), ov_))
    for nm_ in list(KEY_EYE["keys"]) + ["crease", "under", "corner"]:
        fp_ = os.path.join(KEY_DIR, "eye_%s.png" % nm_)
        if not os.path.isfile(fp_):
            continue
        v_ = imread_rgba(fp_)
        if nm_ == "crease" and CHAR.get("key_eye_crease_tint"):
            # char.json の key_eye_crease_tint: [R, G, B]（書かなければ、しない = 前と同じ）。二重の線の、赤い所の色を、この色にする（不透明度は、そのまま）。
            # 目のシートの二重の線が、基準画像の線（淡いピンク）より、赤く濃く描かれたときに使う（開発中のキャラ kurochiwa: シート 232,48,59・基準 245,171,169。
            # 目の上に、赤い線が 1 本、はっきり見えた）。色は、probe.py で、基準画像（01_base_nohair）の二重の線を測って書く。
            # 線の、目頭の側の濃い所（こげ茶・黒）は、変えない: 赤み（R − B）が 40 より大きい画素から寄せはじめ、120 以上で、その色にする
            tc_ = np.array([float(t_) for t_ in CHAR["key_eye_crease_tint"]][::-1], np.float32)      # 絵は BGR の順
            c_ = v_[..., :3].astype(np.float32)
            wr_ = np.clip((c_[..., 2] - c_[..., 0] - 40.0) / 80.0, 0, 1)[..., None]
            v_ = v_.copy()
            v_[..., :3] = np.clip(c_ * (1 - wr_) + tc_ * wr_, 0, 255).astype(v_.dtype)
            print("key_eye_crease_tint: 二重の線の赤い所（%d 画素）を、RGB %s に" % (int(((wr_[..., 0] > 0.5) & (v_[..., 3] > 127)).sum()), [int(t_) for t_ in CHAR["key_eye_crease_tint"]]))
        kec_ = CHAR.get("key_eye_clean")
        if kec_ and (nm_ in (kec_.get("keys") or []) or any(er_.get("key") == nm_ for er_ in kec_.get("erase") or [])):
            # char.json の key_eye_clean（書かなければ、しない = 前と同じ）: 目のキーの絵のごみを消す。
            #   keys: この絵は、いちばん大きい塊（まつげの帯。grow 画素ふくらませてつながる物）のほかを消す（目尻の外の、顔の輪郭線のかすれ・下に浮いた細い線）
            #   erase: [{"key": 名前, "poly": [[x, y], ...]（シートの絵の座標）}]: その範囲を消す（閉じた目の下にぶら下がった ▽ と赤いとげ）
            v0_ = v_.copy(); v_ = v_.copy()
            if nm_ in (kec_.get("keys") or []):
                am_ = (v_[..., 3] > 20).astype(np.uint8)
                g_ = int(kec_.get("grow", 6))
                n2_, lb2_, st2_, _ = cv2.connectedComponentsWithStats(cv2.dilate(am_, ell(2 * g_ + 1)), connectivity=8)
                if n2_ > 2:
                    big2_ = 1 + int(np.argmax(st2_[1:, cv2.CC_STAT_AREA]))
                    v_[..., 3] = np.where(lb2_ == big2_, v_[..., 3], 0)
            for er_ in kec_.get("erase") or []:
                if er_.get("key") == nm_:
                    em_ = np.zeros(v_.shape[:2], np.uint8)
                    cv2.fillPoly(em_, [np.round(np.array(er_["poly"], np.float32)).astype(np.int32)], 255)
                    v_[..., 3] = np.where(em_ > 0, 0, v_[..., 3])
            KEY_CLEAN_CHK_[nm_] = (v0_, v_)
            print("key_eye_clean: %s から %d 画素を消した" % (nm_, int(((v0_[..., 3] > 20) & (v_[..., 3] <= 20)).sum())))
        pm_ = _premult(v_[..., :3].astype(np.float32), v_[..., 3].astype(np.float32) / 255)
        adj_ = key_eye_adj_(nm_)
        if adj_ is None:
            KEY_EYE_IMG[nm_] = {"L": _place(pm_, kwS_, khS_, kxL_, kyL_ + KDY_),
                                "R": _place(pm_[:, ::-1], kwS_, khS_, kxR_, kyL_ + dyR_ + KDY_)}
        else:
            asx_, asy_, adx_, ady_ = adj_
            ksx_, ksy_ = KSX_ * asx_, KSY_ * asy_
            kwA_, khA_ = int(round(kw_ * ksx_)), int(round(kh_ * ksy_))
            kxLA_ = int(round(cxL_ - (cxL_ - kb_[0]) * ksx_ + adx_)); kxRA_ = int(round(cxR_ - (cxR_ - x0R_) * ksx_ - adx_))
            kyLA_ = int(round(cyL_ - (cyL_ - kb_[1]) * ksy_ + ady_))
            KEY_EYE_IMG[nm_] = {"L": _place(pm_, kwA_, khA_, kxLA_, kyLA_ + KDY_),
                                "R": _place(pm_[:, ::-1], kwA_, khA_, kxRA_, kyLA_ + dyR_ + KDY_)}
            print("key_eye_adjust: %s を 横 %.3f・縦 %.3f 倍、dx %+.0f・dy %+.0f" % (nm_, asx_, asy_, adx_, ady_))
    print("key eye: box %s, keys %s, R at x %d dy %+d" % (kb_, " ".join(KEY_EYE["keys"]), x0R_, dyR_))
    if KEY_CLEAN_CHK_ and os.environ.get("EXTRAS_DIR"):
        # 確認の絵: 左が消す前、右が消したあと（背景は緑）
        rows_ = []
        for nm_, (b0_, b1_) in KEY_CLEAN_CHK_.items():
            def on_k_(vv):
                al_ = vv[..., 3:4].astype(np.float32) / 255
                return vv[..., :3].astype(np.float32) * al_ + np.array([180, 230, 200], np.float32) * (1 - al_)
            r_ = np.clip(np.hstack([on_k_(b0_), np.full((b0_.shape[0], 8, 3), 255.0), on_k_(b1_)]), 0, 255).astype(np.uint8)
            cv2.putText(r_, nm_, (8, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 220), 2)
            rows_.append(r_)
        os.makedirs(os.path.join(os.environ["EXTRAS_DIR"], "_check"), exist_ok=True)
        cv2.imwrite(os.path.join(os.environ["EXTRAS_DIR"], "_check", "key_eye_clean.png"), np.clip(np.vstack(rows_), 0, 255).astype(np.uint8))
def mouth_no_teeth_(v_):
    """char.json の key_mouth_no_teeth: true（書かなければ、しない = 前と同じ）: 開いた口のキーの絵の、白い歯（と、歯の下の仕切りの線）を、
    口の中の色で塗りつぶす。唇の輪郭線（暗い線）は、そのまま。口の中が、ほとんど歯のキー（i・grin）は、上を口の奥の色、下を舌の色のぼかしにする。
    歯が見えないほうが、かわいい（usagi）。返す: 塗った絵（歯が無ければ、もとの絵そのもの）"""
    cfg_ = CHAR.get("key_mouth_no_teeth")
    cfg_ = cfg_ if isinstance(cfg_, dict) else {}
    b_, g_, r_ = [v_[..., c].astype(np.float32) for c in range(3)]
    a_ = v_[..., 3]
    op_ = (a_ > 128).astype(np.uint8)
    if not op_.any():
        return v_
    lum_ = 0.114 * b_ + 0.587 * g_ + 0.299 * r_
    # 唇の輪郭線の芯: 暗い所のうち、口の外のふちから outline_w 画素以内（歯の下の仕切りの線は、内側にあるので、塗りつぶす側）
    dist_ = cv2.distanceTransform(op_, cv2.DIST_L2, 5)
    line_ = (lum_ < float(cfg_.get("line_lum", 120))) & (op_ > 0) & (dist_ <= float(cfg_.get("outline_w", 10)))
    interior_ = (cv2.erode(op_, ell(5)) > 0) & ~line_
    mx_, mn_ = np.maximum(np.maximum(b_, g_), r_), np.minimum(np.minimum(b_, g_), r_)
    teeth_ = interior_ & (mn_ > 180) & (mx_ - mn_ < 48)
    # 大きな塊だけを歯にする（舌の明るい光の小さな点まで歯にすると、舌に暗いしみができた）
    nT_, lT_, sT_, _ = cv2.connectedComponentsWithStats(teeth_.astype(np.uint8), connectivity=8)
    if nT_ < 2:
        return v_
    amax_ = sT_[1:, cv2.CC_STAT_AREA].max()
    teeth_ = np.isin(lT_, [k for k in range(1, nT_) if sT_[k, cv2.CC_STAT_AREA] >= 0.12 * amax_])
    if teeth_.sum() < 30:
        return v_
    # 歯を、下へ多めにふくらませる（歯の下の仕切りの線と、そのふちのにじみまで、塗りつぶす）
    gd_ = int(cfg_.get("grow_down", 12))
    k_ = np.ones((gd_ + 4, 7), np.uint8)                       # 下へ gd_ 画素、上へ 3 画素（cv2.dilate は、基準点の反対側へ広がる）
    rep_ = fill_holes((cv2.dilate(teeth_.astype(np.uint8), k_, anchor=(3, gd_)) > 0) & interior_) & interior_
    ys_ = np.where(interior_.any(1))[0]
    ytop_, ybot_ = ys_.min(), ys_.max()
    inner_src_ = interior_ & ~rep_ & (np.arange(v_.shape[0])[:, None] < ytop_ + (ybot_ - ytop_) * 0.5) & (lum_ < 200)
    inner_ = np.median(v_[..., :3][inner_src_].astype(np.float32), axis=0) if inner_src_.sum() > 30 else np.array(cfg_.get("inner_rgb", [204, 78, 108])[::-1], np.float32)
    tongue_ = np.array(cfg_.get("tongue_rgb", [250, 155, 175])[::-1], np.float32)
    out_ = v_.copy().astype(np.float32)
    if teeth_.sum() / max(1.0, float(interior_.sum())) > 0.45:
        # ほとんど歯の口: 中の全部を、上の口の奥の色から、下の 35% で舌の色へ
        fillm_ = interior_ | rep_
        t_ = np.clip((np.arange(v_.shape[0], dtype=np.float32)[:, None] - (ytop_ + 0.55 * (ybot_ - ytop_))) / max(1.0, 0.35 * (ybot_ - ytop_)), 0, 1)
        col_ = inner_[None, None, :] * (1 - t_[..., None]) + tongue_[None, None, :] * t_[..., None]
    else:
        fillm_ = rep_
        # 上唇のすぐ下は、少しだけ暗く（奥行き）
        t_ = np.clip((np.arange(v_.shape[0], dtype=np.float32)[:, None] - ytop_) / max(1.0, 0.25 * (ybot_ - ytop_)), 0, 1)
        col_ = inner_[None, None, :] * (0.94 + 0.06 * t_[..., None])
    w_ = cv2.GaussianBlur(fillm_.astype(np.float32), (0, 0), 1.5) * interior_
    out_[..., :3] = out_[..., :3] * (1 - w_[..., None]) + col_ * w_[..., None]
    return np.clip(out_, 0, 255).astype(v_.dtype)


if KEY_DIR and os.path.isfile(os.path.join(KEY_DIR, "mouth.json")):
    KEY_MOUTH = json.load(open(os.path.join(KEY_DIR, "mouth.json")))
    mb2_ = KEY_MOUTH["box"]
    if auto_on_("mouth") and "key_mouth_scale" not in RAW_CHAR and "closed" in KEY_MOUTH["keys"]:
        # auto_calib の mouth: 閉じた口の幅を、基準画像の口の幅（face/manifest.json の mouth.width。髪なしの絵から測った物）に合わせる倍率を、
        # 全部の口のキーに掛ける（縦は 1.05 倍。描かせたシートの口は、基準より 1.2〜1.3 倍 大きく描かれることが多い。usagi・akuma）
        try:
            mw_ = float(json.load(open(os.path.join(pdir, "manifest.json"), encoding="utf-8"))["notes"]["mouth"]["width"])
        except Exception:
            mw_ = 0.0
        kc_ = KEY_MOUTH["keys"]["closed"]
        kw3_ = (kc_["xb"] - kc_["xa"] + 1) * (mb2_[2] - mb2_[0]) / float(KEY_MOUTH["canvas"][0])
        if mw_ > 0 and kw3_ > 0:
            r_ = mw_ / kw3_
            print("auto_calib: 閉じた口の幅 %.0f、基準画像の口 %.0f（3 倍の絵。%.2f 倍）" % (kw3_, mw_, r_))
            if abs(r_ - 1) > 0.07:
                sc_ = [round(max(0.72, min(1.25, r_)), 2), round(max(0.75, min(1.25, r_ * 1.05)), 2)]
                CHAR["key_mouth_scale"] = {nm_: list(sc_) for nm_ in KEY_MOUTH["keys"]}
                AUTO_LOG["key_mouth_scale"] = sc_
                print("auto_calib: key_mouth_scale = %s（全部の口のキー）" % sc_)
    # char.json の key_mouth_scale: {"キーの名前": 横の倍率 か [横, 縦]}（書かなければ 1 = 前と同じ）。そのキーの絵と線を、口のまん中を軸に、横へ縮める・広げる。
    # 描かせたシートの「閉じた口」（closed）が、基準画像の口より幅広く描かれたときに使う（fidscale.py の口の拡大で、幅を比べて決める）。
    # 数 1 つなら、高さは変えない（口の位置を動かさない）。[横, 縦] の縦は、そのキーの上唇の高さ（U の平均）を軸に縮める（上唇の位置は動かない。
    # 開いた口が大きすぎるキャラで、口を小さくする）。開いた口の大きさは、画面の「母音の口の大きさ」（keyMouthShapes）でも決められる
    # char.json の key_mouth_alias: {"キーの名前": "使う絵のキーの名前"}（書かなければ、そのキー自身 = 前と同じ）。そのキーの絵と線に、別のキーの絵と線を使う
    #（口角が外へはねた a・laugh・i の代わりに、口角が丸い e・small を使う。倍率 key_mouth_scale は、もとのキーの名前のものを使う）
    def km_src(nm_):
        s_ = (CHAR.get("key_mouth_alias") or {}).get(nm_, nm_)
        return s_ if s_ in KEY_MOUTH["keys"] else nm_

    def key_mouth_box(nm_):
        """そのキーの絵を置く (左, 上, 幅, 高さ)（3 倍の絵）"""
        sc_ = (CHAR.get("key_mouth_scale") or {}).get(nm_, 1.0)
        sx_, sy_ = (float(sc_[0]), float(sc_[1])) if isinstance(sc_, (list, tuple)) else (float(sc_), 1.0)
        bw_, bh_ = mb2_[2] - mb2_[0], mb2_[3] - mb2_[1]
        k_ = KEY_MOUTH["keys"][km_src(nm_)]
        x0_, nw_, y0_, nh_ = mb2_[0], bw_, mb2_[1], bh_
        if sx_ != 1.0:
            cx_ = mb2_[0] + (k_["xa"] + k_["xb"] + 1) / 2.0 * bw_ / float(KEY_MOUTH["canvas"][0])
            nw_ = int(round(bw_ * sx_)); x0_ = int(round(cx_ - (cx_ - mb2_[0]) * sx_))
        if sy_ != 1.0:
            uy_ = mb2_[1] + float(np.nanmean(np.array(k_["U"], np.float32))) * bh_ / float(KEY_MOUTH["canvas"][1])
            nh_ = int(round(bh_ * sy_)); y0_ = int(round(uy_ - (uy_ - mb2_[1]) * sy_))
        return x0_, y0_, nw_, nh_
    KM_CHK_ = {}
    for nm_ in KEY_MOUTH["keys"]:
        v_ = imread_rgba(os.path.join(KEY_DIR, "mouth_%s.png" % km_src(nm_)))
        v0_ = v_
        if CHAR.get("key_mouth_no_teeth") and KEY_MOUTH["keys"][km_src(nm_)].get("open"):
            v_ = mouth_no_teeth_(v_)
        kl_ = CHAR.get("key_mouth_lighten")
        if kl_ and KEY_MOUTH["keys"][km_src(nm_)].get("open"):
            # char.json の key_mouth_lighten: {"lift": 0.45, "target": [R, G, B]}（書かなければ、しない = 前と同じ）。開いた口の中の、赤み〜ピンクの塗りだけを、
            # target の色へ lift だけ寄せて、薄くする（R が 145 より大きく、R − B が 22 より大きい所。唇の紫の輪郭線は、そのまま）
            f_ = v_[..., :3].astype(np.float32)
            w_ = (np.clip((f_[..., 2] - 145.0) / 35.0, 0, 1) * np.clip((f_[..., 2] - f_[..., 0] - 22.0) / 25.0, 0, 1) * float(kl_.get("lift", 0.45)))[..., None]
            tg_ = np.array(kl_.get("target", [255, 224, 232])[::-1], np.float32)[None, None, :]
            v_ = v_.copy(); v_[..., :3] = np.clip(f_ * (1 - w_) + tg_ * w_, 0, 255).astype(v_.dtype)
        if v_ is not v0_:
            KM_CHK_[nm_ if km_src(nm_) == nm_ else "%s (%s)" % (nm_, km_src(nm_))] = (imread_rgba(os.path.join(KEY_DIR, "mouth_%s.png" % nm_)), v_)
        pm_ = _premult(v_[..., :3].astype(np.float32), v_[..., 3].astype(np.float32) / 255)
        kx0_, ky0_, kbw_, kbh_ = key_mouth_box(nm_)
        KEY_MOUTH_IMG[nm_] = _place(pm_, kbw_, kbh_, kx0_, ky0_)
    if KM_CHK_ and os.environ.get("EXTRAS_DIR"):
        # 確認の絵: 左が歯を消す前、右があと（背景は緑。口のまわりだけ）
        rows_ = []
        for nm_, (b0_, b1_) in KM_CHK_.items():
            ys_, xs_ = np.where(b0_[..., 3] > 20)
            y0c_, y1c_, x0c_, x1c_ = max(0, ys_.min() - 12), ys_.max() + 13, max(0, xs_.min() - 12), xs_.max() + 13

            def on_m_(vv):
                c_ = vv[y0c_:y1c_, x0c_:x1c_]; al_ = c_[..., 3:4].astype(np.float32) / 255
                return c_[..., :3].astype(np.float32) * al_ + np.array([200, 230, 200], np.float32) * (1 - al_)
            r_ = np.clip(np.hstack([on_m_(b0_), np.full((y1c_ - y0c_, 8, 3), 255.0), on_m_(b1_)]), 0, 255).astype(np.uint8)
            r_ = cv2.copyMakeBorder(r_, 30, 4, 0, 900 - r_.shape[1] if r_.shape[1] < 900 else 0, cv2.BORDER_CONSTANT, value=(255, 255, 255))
            cv2.putText(r_, nm_, (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 220), 2)
            rows_.append(r_)
        wmax_ = max(r_.shape[1] for r_ in rows_)
        rows_ = [cv2.copyMakeBorder(r_, 0, 0, 0, wmax_ - r_.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255)) for r_ in rows_]
        os.makedirs(os.path.join(os.environ["EXTRAS_DIR"], "_check"), exist_ok=True)
        cv2.imwrite(os.path.join(os.environ["EXTRAS_DIR"], "_check", "key_mouth_cute.png"), np.vstack(rows_))
    print("key mouth: box %s, keys %s" % (mb2_, " ".join(KEY_MOUTH["keys"])))
