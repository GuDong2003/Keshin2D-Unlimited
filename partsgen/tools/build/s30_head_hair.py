# -*- coding: utf-8 -*-
# build2.py の段階: 頭・眉・耳の差し替え、前髪・横の髪・後ろ髪、口の中と舌
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 556〜821 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）

# ---------- 頭・眉・耳を「大きく清書させた絵」に差し替える（HEAD・BROW・EAR）。目と同じ考え方で、切り抜きは位置と大きさを知るためだけに使う
if os.environ.get("HEAD"):
    # 頭だけ（耳・目・眉・鼻・口・首なし）を、輪郭線が一周つながった絵として大きく描かせたもの。
    # 切り抜いた頭は、耳を切り離した所の輪郭線が途切れ、欠けやにじみが残っていた。
    # 切り抜いた頭の「左右の端・てっぺん・あご先」にぴったり合わせて置く（縦横は別々の倍率。顔の中のパーツの位置を変えないため）
    v_ = imread_rgba(os.environ["HEAD"])
    if v_ is None or v_.ndim != 3 or v_.shape[2] != 4:
        raise SystemExit("頭の絵が読めないか、透過ではありません: " + os.environ["HEAD"])
    hm_ = largest(v_[..., 3] > 127)
    bx0, bx1, by0, by1 = _bbox(hm_)
    v_ = (v_.astype(np.float32) * hm_[..., None])[by0:by1, bx0:bx1]
    ox0, ox1, oy0, oy1 = _bbox(L["10_head"][1] > 0.5)
    # char.json の head_fit_pad: [左, 上, 右, 下]（3 倍の絵の画素。書かなければ 0 = 前と同じ）。切り抜いた頭の範囲を、このぶん広げてから、描かせた頭を合わせる。
    # あごの輪郭線が、首の影とつながった太い黒で描かれた絵柄では、切り抜いた頭が、あごの線の内側（肌の端）で終わる。描かせた頭は、線の外側を
    # そこへ合わせるので、あごが、線の太さのぶん短くなる（chiwa: 16 画素。口からあご先までが 1 割短かった）。fidscale.py の顔の拡大で、あご先の線の高さを比べて決める
    hp_ = [int(round(float(t_))) for t_ in (CHAR.get("head_fit_pad") or [0, 0, 0, 0])]
    ox0, oy0, ox1, oy1 = ox0 - hp_[0], oy0 - hp_[1], ox1 + hp_[2], oy1 + hp_[3]
    or_, oa2 = L["10_head"]
    nr_, na_ = _place(_premult(v_[..., :3], v_[..., 3] / 255), int(ox1 - ox0), int(oy1 - oy0), int(ox0), int(oy0))
    if CHAR.get("head_fit_jaw"):
        # char.json の head_fit_jaw: 描かせた頭の左右の位置を、切り抜いた頭の「あごのあたりの、左右のまん中」に合わせる（書かなければ、左右の端に合わせる = 前と同じ）。
        # 切り抜いた頭は、耳を切り離した所（こめかみの高さ）が、左右で同じ幅に切れるとは限らない。片方だけ外へ出ていると、左右の端のまん中が、
        # 顔のまん中からずれ、描かせた頭（左右対称）が、目鼻口に対して横へずれて置かれる（chiwa: 14 画素。横を向いたとき、奥の目と輪郭の余裕が、左右で 21 画素違った）。
        # あごのあたり（頭の高さの 70〜93%）は、耳の切り口の影響を受けない
        def jaw_cx_(a_):
            ysj_ = np.where((a_ > 0.5).any(1))[0]
            tj_, bj_ = int(ysj_.min()), int(ysj_.max())
            rows_ = [np.where(a_[y_] > 0.5)[0] for y_ in range(int(tj_ + 0.70 * (bj_ - tj_)), int(tj_ + 0.93 * (bj_ - tj_)), 10)]
            return float(np.median([(r_.min() + r_.max()) / 2.0 for r_ in rows_ if len(r_)]))
        dxh_ = int(round(jaw_cx_(oa2) - jaw_cx_(na_)))
        if dxh_:
            nr_, na_ = _place(_premult(v_[..., :3], v_[..., 3] / 255), int(ox1 - ox0), int(oy1 - oy0), int(ox0) + dxh_, int(oy0))
        print("head_fit_jaw: 頭を横へ %+d 画素（あごのまん中に合わせた）" % dxh_)
    # 肌のゆるやかな色合い（頬の赤み、額からあごへの濃淡）は、元の絵のものへ戻す。描かせた頭は、赤みが薄く・位置が少し違って出る。
    # 移すのは大きくぼかした差だけなので、切り抜いた頭に残っていた細かい跡は移らない
    both_ = (oa2 > 0.9) & (na_ > 0.9)
    if CHAR.get("head_tone_gain"):
        # char.json の head_tone_gain: 描かせた頭の肌の色を、切り抜いた頭の肌の色（中央値）へ、色ごとの倍率 1 つで合わせる（書かなければ、しない = 前と同じ）。
        # head_tone: 0（場所ごとの色合いを移さない。セル塗り）にしたキャラで、描かせた頭の肌が、全体に少しピンク寄り・黄色寄りになったときに使う。
        # 倍率なので、黒い輪郭線は黒いまま。場所ごとの差は移さないので、切り抜いた頭に残った跡も移らない
        sk_ = both_ & (or_.min(-1) > 150) & (nr_.min(-1) > 150)
        if int(sk_.sum()) > 1000:
            gn_ = np.median(or_[sk_], 0) / np.maximum(np.median(nr_[sk_], 0), 1.0)
            nr_ = np.clip(nr_ * gn_, 0, 255)
            print("head_tone_gain (BGR) %.3f %.3f %.3f" % tuple(float(t_) for t_ in gn_))
    sg_ = 0.018 * (oy1 - oy0)
    wb_ = cv2.GaussianBlur(both_.astype(np.float32), (0, 0), sg_)
    dl_ = cv2.GaussianBlur((or_ - nr_) * both_[..., None], (0, 0), sg_) / np.maximum(wb_[..., None], 1e-3)
    L["10_head"] = (np.clip(nr_ + dl_ * CHAR.get("head_tone", 1.0), 0, 255), na_)
    print("head scale %.3f %.3f" % ((ox1 - ox0) / float(v_.shape[1]), (oy1 - oy0) / float(v_.shape[0])))
# char.json の eye_marks: {"boxes": [[x0, y0, x1, y1], …]}（3 倍の絵の画素。書かなければ、しない = 前と同じ）。
# 頭の絵に描かれている、目のすぐ下の印（ほほの斜線・点・ほくろ）を、別のレイヤー「目の下の印」に分けて、エンジンに、目と一緒に動かさせる（model.json の eyeAttach）。
# 頭の絵（肌）は、輪郭と一緒に動く。目は、顔の中で、肌とは別に動く（下を向くと下へ滑り、上を向くと上へ滑る）。印を肌の絵に入れたままだと、
# 下を向くと、目が印の上へ来て隠れ、上を向くと、印が口の横まで取り残される（chiwa: 目の下の赤い斜線 3 本）。
# 範囲には、肌と印だけを入れる（まつげ・輪郭線・鼻を入れない）。印は、範囲の肌の色（印を消して埋めた肌）との色の差で取り出し、
# ふちの半透明も、肌の色を引いて取る（動いた先の肌の色になじむ。印のまわりに、元の場所の肌の色を持って行かない）
EYE_MARKS = None
EM_ = CHAR.get("eye_marks") or {}
if EM_.get("boxes"):
    hr_, ha_ = L["10_head"]
    hr_ = hr_.copy()
    mk_r_, mk_a_ = np.zeros_like(hr_), np.zeros((Hh, Ww), np.float32)
    thr_, mg_ = float(EM_.get("thr", 14)), 16
    # "shift": [[dx, dy], …]（範囲ごと。3 倍の絵の画素。書かなければ、ずらさない = 前と同じ）: 分けた印を、このぶん動かして置く。
    # 描かせた頭（36）の印が、基準画像の位置から、少しずれて描かれたとき（開発中のキャラ kurochiwa: 目のすぐ下のチークが、15 画素 高く、下まぶたに重なった）。
    # 印の重心を、基準画像（01_base_nohair）と、モデルの頭のレイヤーで測って、差を書く。跡を埋めるのは、もとの場所
    sh_all_ = EM_.get("shift") or []
    for bi_, bx_ in enumerate(EM_["boxes"]):
        x0_, y0_, x1_, y1_ = [int(round(float(t_))) for t_ in bx_]
        X0_, Y0_, X1_, Y1_ = max(x0_ - mg_, 0), max(y0_ - mg_, 0), min(x1_ + mg_, Ww), min(y1_ + mg_, Hh)      # 埋めるときに使う、まわりの肌
        reg_, ra_ = hr_[Y0_:Y1_, X0_:X1_].copy(), ha_[Y0_:Y1_, X0_:X1_]
        inb_ = np.zeros(reg_.shape[:2], bool)
        inb_[y0_ - Y0_:y1_ - Y0_, x0_ - X0_:x1_ - X0_] = True
        ok_ = inb_ & (ra_ > 0.9)
        if int(ok_.sum()) < 50:
            print("eye_marks: 範囲 %s は、頭の絵の外です（とばします）" % bx_)
            continue
        skin0_ = np.median(reg_[ok_], 0)                                        # 範囲の大半は、肌
        m0_ = ok_ & (np.abs(reg_ - skin0_).max(-1) > thr_)
        if not m0_.any():
            print("eye_marks: 範囲 %s に、印が見つかりません（肌との色の差が %g より大きい画素が無い）" % (bx_, thr_))
            continue
        edge_ = m0_ & ~cv2.erode(inb_.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        if edge_.any():
            print("注意: eye_marks の範囲 %s のふちに、肌と違う色がかかっています（%d 画素）。印が切れているか、まつげ・輪郭線が入っています。範囲を直してください" % (bx_, int(edge_.sum())))
        mm_ = cv2.dilate(m0_.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))).astype(bool) & (ra_ > 0.5)
        fill_ = cv2.inpaint(np.clip(reg_, 0, 255).astype(np.uint8), mm_.astype(np.uint8), 7, cv2.INPAINT_TELEA).astype(np.float32)
        d_ = reg_ - fill_
        dn_ = np.sqrt((d_ ** 2).sum(-1))
        core_ = m0_ & (dn_ >= 0.6 * float(dn_[m0_].max()))
        lc_ = np.median(reg_[core_], 0)                                         # 印の芯の色
        v_ = lc_[None, None, :] - fill_
        al_ = np.clip((d_ * v_).sum(-1) / np.maximum((v_ ** 2).sum(-1), 1.0), 0, 1) * mm_
        col_ = np.where((al_ > 0.2)[..., None], np.clip(fill_ + d_ / np.maximum(al_, 0.2)[..., None], 0, 255), lc_[None, None, :])
        err_ = float(np.abs(al_[..., None] * col_ + (1 - al_[..., None]) * fill_ - reg_)[mm_].max())
        n_ = cv2.connectedComponents((al_ > 0.5).astype(np.uint8))[0] - 1
        hr_[Y0_:Y1_, X0_:X1_] = np.where(mm_[..., None], fill_, reg_)
        sh_ = sh_all_[bi_] if bi_ < len(sh_all_) and sh_all_[bi_] else None
        dxs_, dys_ = (int(round(float(sh_[0]))), int(round(float(sh_[1])))) if sh_ else (0, 0)
        if dxs_ or dys_:
            # ずらして置く: 行き先が、絵の外へ出るぶんは、切る
            tx0_, ty0_ = X0_ + dxs_, Y0_ + dys_
            cx0_, cy0_ = max(tx0_, 0), max(ty0_, 0)
            cx1_, cy1_ = min(tx0_ + (X1_ - X0_), Ww), min(ty0_ + (Y1_ - Y0_), Hh)
            sx0_, sy0_ = cx0_ - tx0_, cy0_ - ty0_
            sub_m_ = mm_[sy0_:sy0_ + cy1_ - cy0_, sx0_:sx0_ + cx1_ - cx0_]
            mk_r_[cy0_:cy1_, cx0_:cx1_] = np.where(sub_m_[..., None], col_[sy0_:sy0_ + cy1_ - cy0_, sx0_:sx0_ + cx1_ - cx0_], mk_r_[cy0_:cy1_, cx0_:cx1_])
            mk_a_[cy0_:cy1_, cx0_:cx1_] = np.maximum(mk_a_[cy0_:cy1_, cx0_:cx1_], (al_ * ra_)[sy0_:sy0_ + cy1_ - cy0_, sx0_:sx0_ + cx1_ - cx0_])
            print("eye_marks: 範囲 %s の印を、%+d,%+d ずらして置きました" % (bx_, dxs_, dys_))
        else:
            mk_r_[Y0_:Y1_, X0_:X1_] = np.where(mm_[..., None], col_, mk_r_[Y0_:Y1_, X0_:X1_])
            mk_a_[Y0_:Y1_, X0_:X1_] = np.maximum(mk_a_[Y0_:Y1_, X0_:X1_], al_ * ra_)
        print("eye_marks: 範囲 %s から、印 %d 個（%d 画素。芯の色 BGR %d,%d,%d）を分けました。重ね直した絵と、もとの頭の差は、最大 %.1f"
              % (bx_, n_, int((al_ > 0.5).sum()), lc_[0], lc_[1], lc_[2], err_))
    if mk_a_.max() > 0.5:
        L["10_head"] = (hr_, ha_)
        EYE_MARKS = (mk_r_, mk_a_)
if os.environ.get("BROW"):
    v_ = imread_rgba(os.environ["BROW"])
    if v_ is None or v_.ndim != 3 or v_.shape[2] != 4:
        raise SystemExit("眉の絵が読めないか、透過ではありません: " + os.environ["BROW"])
    bx0, bx1, by0, by1 = _bbox(v_[..., 3] > 127)
    v_ = v_[by0:by1, bx0:bx1].astype(np.float32)
    pmb = _premult(v_[..., :3], v_[..., 3] / 255)
    # 切り抜いた眉は、中が半透明に抜け、ふちに切れ端が散っている。薄い所もつないでから、太さのあるいちばん大きな塊の範囲を使う
    def _brow_box(a_):
        m_ = cv2.morphologyEx((a_ > 0.2).astype(np.uint8), cv2.MORPH_CLOSE, ell(15))
        return _bbox(largest(cv2.morphologyEx(m_, cv2.MORPH_OPEN, ell(5))))
    bb_ = {s_: _brow_box(L["13_brow_" + s_][1]) for s_ in "LR"}
    sc_ = float(np.mean([bb_[s_][1] - bb_[s_][0] for s_ in "LR"])) * CHAR.get("brow_scale", 1.0) / float(v_.shape[1])
    nw_, nh_ = int(round(v_.shape[1] * sc_)), int(round(v_.shape[0] * sc_))
    for s_ in "LR":
        tx0, tx1, ty0, ty1 = bb_[s_]
        L["13_brow_" + s_] = _place(pmb[:, ::-1] if s_ == "R" else pmb, nw_, nh_,
                                    int(round((tx0 + tx1) / 2.0 - nw_ / 2.0)), int(round((ty0 + ty1) / 2.0 - nh_ / 2.0)))
    print("brow scale %.3f size %dx%d" % (sc_, nw_, nh_))
if os.environ.get("EAR"):
    # 片耳（画面左の耳）を、頭に隠れる付け根の側まで大きく描かせた絵。切り抜いた耳の「外側の端・上端・下端」に合わせて置く。
    # 画面右の耳は左右を返して使う。大きさは左右で同じ（高さの平均）
    v_ = imread_rgba(os.environ["EAR"])
    if v_ is None or v_.ndim != 3 or v_.shape[2] != 4:
        raise SystemExit("耳の絵が読めないか、透過ではありません: " + os.environ["EAR"])
    bx0, bx1, by0, by1 = _bbox(v_[..., 3] > 127)
    v_ = v_[by0:by1, bx0:bx1].astype(np.float32)
    pme = _premult(v_[..., :3], v_[..., 3] / 255)
    hx0, hx1, _, _ = _bbox(L["10_head"][1] > 0.5)
    hcx = (hx0 + hx1) // 2
    oa_ = L["11_ears"][1] > 0.5
    eb_ = [_bbox(oa_ & ((xx < hcx) if i_ == 0 else (xx >= hcx))) for i_ in (0, 1)]
    sc_ = float(np.mean([b_[3] - b_[2] for b_ in eb_])) * CHAR.get("ear_scale", 1.0) / float(v_.shape[0])
    nw_, nh_ = int(round(v_.shape[1] * sc_)), int(round(v_.shape[0] * sc_))
    er_, ea_ = np.zeros((Hh, Ww, 3), np.float32), np.zeros((Hh, Ww), np.float32)
    for i_, (ox0, ox1, oy0, oy1) in enumerate(eb_):
        r_, a_ = _place(pme if i_ == 0 else pme[:, ::-1], nw_, nh_, int(ox0) if i_ == 0 else int(ox1 - nw_), int(round((oy0 + oy1) / 2.0 - nh_ / 2.0)))
        take = a_ > ea_
        er_[take] = r_[take]
        ea_ = np.maximum(ea_, a_)
    L["11_ears"] = (er_, ea_)
    print("ear scale %.3f size %dx%d" % (sc_, nw_, nh_))
else:
    # ---------- 耳の、頭に隠れる側の塗り足しをなめらかな肌色にする
    er, ea = L["11_ears"]
    He, Se, Ve = hsv_of(np.clip(er, 0, 255).astype(np.uint8))
    ed_ = CHAR.get('ear_dark', [0.4, 0.45])           # [明度の上限, 彩度の上限]
    darkbit = cv2.dilate(((Ve < ed_[0]) & (Se < ed_[1]) & (ea > 0.2)).astype(np.uint8), ell(7)) > 0   # 耳に付いたまつげのかけら
    # かけらは消さずに、まわりの耳の色で塗りつぶす（形は残す）。耳の本体から離れた切れ端だけ落とす
    er = extend_fill(er, (ea > 0.5) & ~darkbit, darkbit & (ea > 0.2))
    body_ = cv2.morphologyEx(((ea > 0.5) & ~darkbit).astype(np.uint8), cv2.MORPH_OPEN, ell(15))
    ea = ea * (cv2.dilate(body_, ell(21)) > 0)
    # 頭に隠れる側は、耳の明るい肌色で塗り、内側へ向かって薄く消す（濃い板に見えないように）
    hidm = (L["10_head"][1] > 0.9) & (ea > 0.02)
    vis_ = (ea > 0.5) & ~hidm
    He, Se, Ve = hsv_of(np.clip(er, 0, 255).astype(np.uint8))
    skinc = np.median(er[vis_ & (Ve > 0.9)], axis=0) if (vis_ & (Ve > 0.9)).any() else np.array([225, 215, 250], np.float32)
    dv = cv2.distanceTransform((~vis_).astype(np.uint8), cv2.DIST_L2, 5)
    fade = np.clip(1 - dv / 28.0, 0, 1)
    er2 = er.copy()
    er2[hidm] = skinc
    L["11_ears"] = (er2, np.where(hidm, ea * fade, ea))

# ---------- 前髪と横の髪: 「03（髪なし + 前の髪）」と髪なしの差
A, aA = load(f03)
A8 = np.clip(A, 0, 255).astype(np.uint8)
diff = np.abs(A - Nrgb).max(-1)
Hc, Sc, Vc = hsv_of(A8)
hm = (aA > 0.5) & ((aN < 0.5) | (diff > 22))
hm = cv2.morphologyEx(hm.astype(np.uint8), cv2.MORPH_OPEN, ell(3)) > 0
thick = cv2.morphologyEx(hm.astype(np.uint8), cv2.MORPH_OPEN, ell(11))
near_thick = cv2.dilate(thick, ell(25)) > 0
# 髪の塗り = はっきりしたピンク。髪の線 = 赤紫がかった濃い色で、髪の塗りのすぐそばにあるもの
# （耳や肌の薄いピンク、まつげや服の黒、輪郭線の描き直しの差は髪にしない）
pinkish = (Hc > 290) & (Hc < 355) & (Sc > 0.38) & (Vc > 0.3)
fillpx = cv2.morphologyEx((hm & pinkish).astype(np.uint8), cv2.MORPH_OPEN, ell(5))
near_fill = cv2.dilate(fillpx, ell(13)) > 0
hairline = (Vc < 0.6) & (Sc > 0.3) & (Hc > 295) & (Hc < 358) & near_fill
hm &= pinkish | hairline | (aN < 0.5)
eyes = (L["20_eye_white_L"][1] > 0.3) | (L["20_eye_white_R"][1] > 0.3)
hm &= ~(cv2.dilate(eyes.astype(np.uint8), ell(5)) > 0)
# 耳の上では、濃いピンクの髪と、そのすぐそばの線だけを髪にする（耳の影や耳の輪郭線を拾わない）
earm = cv2.dilate((L["11_ears"][1] > 0.3).astype(np.uint8), ell(9)) > 0
strong = cv2.morphologyEx((pinkish & (Sc > 0.5)).astype(np.uint8), cv2.MORPH_OPEN, ell(7))
hm &= ~earm | (strong > 0) | (hairline & (cv2.dilate(strong, ell(9)) > 0))
hm = cv2.morphologyEx(hm.astype(np.uint8), cv2.MORPH_OPEN, ell(3)) > 0
holes = fill_holes(hm) & ~hm & (aA > 0.5)
n, lab, st, _ = cv2.connectedComponentsWithStats(holes.astype(np.uint8))
hm |= np.isin(lab, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] < 90000])
# いちばん大きな塊（頭の髪）につながっている所だけを髪にする。服のピンクの拾いすぎを落とす
hm = largest(cv2.morphologyEx(hm.astype(np.uint8), cv2.MORPH_CLOSE, ell(9))) & hm
# 細いひげ状の拾いすぎを落とす（太さ 5px 以上の所と、その近くだけ残す）
hm &= cv2.dilate(cv2.morphologyEx(hm.astype(np.uint8), cv2.MORPH_OPEN, ell(5)), ell(11)) > 0
front_a = soft(hm, 0.9) * aA
front_a[cv2.erode(hm.astype(np.uint8), ell(3)) > 0] = aA[cv2.erode(hm.astype(np.uint8), ell(3)) > 0]
L["front"] = (A, front_a)
# 「前髪だけを透過で描いた絵」があれば、差から取ったものの代わりにそれを使う（ふちがきれい）
if os.environ.get("FRONT_ONLY"):
    F_, aF_ = load(os.environ["FRONT_ONLY"])
    aF_[aF_ < 0.03] = 0
    L["front"] = (F_, aF_)
# 肩にかかる横の髪（あごより下）は別レイヤーにして、前髪より大きく揺らす
ys = np.where((L["10_head"][1] > 0.5).any(1))[0]
head_top, chin = int(ys.min()), int(ys.max())
cut = chin - int(0.10 * (chin - head_top))
wgt = np.clip((yy - cut) / 40.0, 0, 1).astype(np.float32)

# ---------- 後ろ髪・ツインテール: 生成した絵をそのまま使う
B4, a4 = load(f04)
a4[a4 < 0.03] = 0
L["back"] = (B4, a4)
T5, a5 = load(f05) if f05 != 'none' else (np.zeros((Hh, Ww, 3), np.float32), np.zeros((Hh, Ww), np.float32))
a5[a5 < 0.03] = 0
cxm = float(np.median([(np.where(r > 0.5)[0].min() + np.where(r > 0.5)[0].max()) / 2
                       for r in L["10_head"][1][head_top + 50:chin - 50:20]]))
L["tail_R"] = (T5, a5 * (xx < cxm))        # R = 画面左（キャラから見て右）
L["tail_L"] = (T5, a5 * (xx >= cxm))

# ---------- 口の中と舌: 「06（口を開けた絵）」から
if f06 == 'none':          # 開いた口の絵が無い（口はベクターで描く）。エンジンが名前で探すので空のレイヤーを置く
    L['mouth_in'] = L['tongue'] = (np.zeros((Hh, Ww, 3), np.float32), np.zeros((Hh, Ww), np.float32))
    mo = tongue = np.zeros((Hh, Ww), bool); dy = 0
else:
    M, aM = load(f06)
    ml = L["14_mouth_line"][1]
    mys, mxs = np.where(ml > 0.5)
    mcx, mcy, mw = (mxs.min() + mxs.max()) / 2, float(np.median(mys)), mxs.max() - mxs.min()
    bx0, bx1 = int(mcx - mw * 1.1), int(mcx + mw * 1.1)
    by0, by1 = int(mcy - mw * 0.75), int(mcy + mw * 1.25)
    box = np.zeros((Hh, Ww), bool)
    box[by0:by1, bx0:bx1] = True
    M8 = np.clip(M, 0, 255).astype(np.uint8)
    Hm_, Sm_, Vm_ = hsv_of(M8)
    dm = np.abs(M - Nrgb).max(-1)
    mo = box & (dm > 30) & ~skinlike_mask(M)
    mo = fill_holes(largest(cv2.morphologyEx(mo.astype(np.uint8), cv2.MORPH_CLOSE, ell(15))))
    mo = cv2.morphologyEx(mo.astype(np.uint8), cv2.MORPH_OPEN, ell(7)) > 0
    tongue = mo & (Vm_ > 0.72) & (Sm_ > 0.22) & (Sm_ < 0.75) & (yy > np.where(mo.any(1))[0].mean())
    tongue = fill_holes(largest(cv2.morphologyEx(tongue.astype(np.uint8), cv2.MORPH_OPEN, ell(9))))
    tg = cv2.dilate(tongue.astype(np.uint8), ell(9))
    inner8 = cv2.inpaint(M8, (tg & mo).astype(np.uint8) * 255, 7, cv2.INPAINT_TELEA)
    top_mo = int(np.where(mo.any(1))[0].min())
    dy = int(mcy - 14 - top_mo)                      # 開いた口の上端を、閉じた口の線のすぐ上へ寄せる
    Ms = np.float32([[1, 0, 0], [0, 1, dy]])
    def shift(img):
        return cv2.warpAffine(img, Ms, (Ww, Hh))
    L["mouth_in"] = (shift(inner8.astype(np.float32)), shift(soft(mo, 1.0)))
    L["tongue"] = (shift(M), shift(soft(tongue, 1.0)))
