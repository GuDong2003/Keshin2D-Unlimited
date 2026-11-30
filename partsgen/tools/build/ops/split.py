# -*- coding: utf-8 -*-
# layer_ops の処理「split」: レイヤーから、揺らす物を切り分ける
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・CHAR・np・cv2 など）。
# 前は s70_layer_ops.py の、いちばん外のループだった（Unlimited のリファクタリングの段階 2 で、中身を変えずに関数にした。continue → return）

# ---------- レイヤーから、揺らす物を切り分ける（char.json の layer_ops の {"op": "split", ...}、前の書き方では split。書かなければ、何もしない = 前と同じ）
#   [{"name": 新しいレイヤーの名前, "from": [取り出すレイヤー名…（下から上の順）], "poly": [[x, y], …]（3 倍の絵の座標。その物の、隠れた所も含めた外形）,
#     "cover": [[[x, y], …], …]（その物の手前にある物 = 袖・手など。from の上のレイヤーに残す）, "under": このレイヤーのすぐ下へ入れる}]
#   poly の中で、輪郭線で区切られた塗りの領域のうち、肌の色でない領域（スカートの青・ペチコートの白）と、それに接する輪郭線を取り出す
#   （太ももの肌は、残る）。cover の下に隠れていた所は、まわりの色で埋める（揺れてずれても、穴が見えない）。
#   取り出した所は、from のレイヤーから消す。脚の太ももの上の端は、上へ少し延ばす（すそが揺れても、切り口が見えない）
def op_split(sp_, k_):
    names_ = [n_ for n_, *_ in spec]
    srcs_ = [n_ for n_ in sp_["from"] if n_ in names_ and spec[names_.index(n_)][2] is not None]
    if not srcs_ or (sp_.get("under") or sp_.get("over")) not in names_:
        print("split: %s は作りません（レイヤーがありません）" % sp_["name"]); return
    Hs_ = max(spec[names_.index(n_)][2][1].shape[0] for n_ in srcs_)
    crgb_ = np.zeros((Hs_, Ww, 3), np.float32); ca_ = np.zeros((Hs_, Ww), np.float32)
    for n_ in srcs_:                                                        # 下から上へ重ねる
        r0_, a0_ = spec[names_.index(n_)][2]
        h0_ = a0_.shape[0]
        crgb_[:h0_] = crgb_[:h0_] * (1 - a0_[..., None]) + r0_ * a0_[..., None]
        ca_[:h0_] = ca_[:h0_] + a0_ * (1 - ca_[:h0_])
    S_ = np.zeros((Hs_, Ww), np.uint8); cv2.fillPoly(S_, [np.int32(np.round(np.array(sp_["poly"], np.float32)))], 1)
    O_ = np.zeros((Hs_, Ww), np.uint8); OS_ = np.zeros((Hs_, Ww), np.uint8)
    for c_ in sp_.get("cover", []):
        # 多角形（青くない所 = 袖の白・手の肌を手前に残す）か、{"poly": 多角形, "only": "skin"}（肌の色の所だけ = 手。下のペチコートの白は、取り出す側）
        if isinstance(c_, dict):
            cv2.fillPoly(OS_ if c_.get("only") == "skin" else O_, [np.int32(np.round(np.array(c_["poly"], np.float32)))], 1)
        else:
            cv2.fillPoly(O_, [np.int32(np.round(np.array(c_, np.float32)))], 1)
    op_ = ca_ > 0.5
    lum_ = crgb_ @ np.array([0.114, 0.587, 0.299], np.float32)               # BGR
    dark_ = op_ & (lum_ < np.percentile(lum_[op_ & (S_ > 0)], 5) + 35)
    dark_ = cv2.dilate(dark_.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    n__, lab_ = cv2.connectedComponents((op_ & ~dark_ & ((S_ > 0) | (O_ > 0) | (OS_ > 0))).astype(np.uint8), connectivity=4)
    keepr_ = np.zeros((Hs_, Ww), bool); nonb_ = np.zeros((Hs_, Ww), bool); skin__ = np.zeros((Hs_, Ww), bool); skinbig_ = np.zeros((Hs_, Ww), bool)
    for j_ in range(1, n__):
        m_ = lab_ == j_
        b_, g_, r_ = [float(crgb_[..., k_][m_].mean()) for k_ in range(3)]
        if sp_.get("color") == "blue":
            if b_ - r_ > 40 or (sp_.get("white") and min(b_, g_, r_) > 200):   # 青（リボン）。white: true なら、白い所（まん中の飾り）も
                keepr_ |= m_
            else:
                skin__ |= m_
            continue
        if not (r_ - b_ > 12):                                              # 肌（赤みのある色）でない
            keepr_ |= m_
        else:
            skin__ |= m_
            if m_.sum() >= 300:
                skinbig_ |= m_
        if not (b_ - r_ > 40):                                              # 青くない（袖の白・手の肌）
            nonb_ |= m_
    # cover: 多角形の中の、青くない領域（袖・手）と、それに接する輪郭線。スカートの青は、cover の多角形の中でも取り出す
    cov_ = (O_ > 0) & (nonb_ | (dark_ & (cv2.dilate(nonb_.astype(np.uint8), ell(21)) > 0)))
    cov_ |= (OS_ > 0) & (skin__ | (dark_ & (cv2.dilate(skin__.astype(np.uint8), ell(13)) > 0)))
    line_ = dark_ & (cv2.dilate(keepr_.astype(np.uint8), ell(21)) > 0) & (S_ > 0)
    keep_ = (keepr_ | line_) & (S_ > 0) & ~cov_
    # ふちの画素（半透明・輪郭線の外側の 1 画素の縁）も、一緒に取り出す（残すと、揺れたとき、もとの所に薄い線が残る）。肌の大きな領域（太もも）は残す
    keep_ |= (cv2.dilate(keep_.astype(np.uint8), ell(17)) > 0) & (ca_ > 0) & (S_ > 0) & ~cov_ & ~(cv2.dilate(skinbig_.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
    if check_on_():
        # 確認用: 取り出す所（赤）・手前に残す所（青）・外形（黄の線）を、もとの絵に重ねた絵（作業フォルダの _check/split_<番号>.png）
        vis_ = np.clip(crgb_ * ca_[..., None] + 255 * (1 - ca_[..., None]), 0, 255).astype(np.uint8)
        vis_[keep_] = (vis_[keep_] * 0.5 + np.array([0, 0, 255]) * 0.5).astype(np.uint8)
        vis_[cov_] = (vis_[cov_] * 0.5 + np.array([255, 0, 0]) * 0.5).astype(np.uint8)
        cv2.polylines(vis_, [np.int32(np.round(np.array(sp_["poly"], np.float32)))], True, (0, 220, 255), 6)
        save_check_("split_%d.png" % k_, cv2.resize(vis_, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
    # 取り出した絵
    sk_rgb_ = crgb_.copy(); sk_a_ = ca_ * keep_
    # cover の下（袖・手の下）に隠れていた所を、まわりの色で埋める
    # 埋めるのは、その物の本当の外形（fill_poly。書かなければ poly）の中だけ。poly を、ふちの線を拾うために広く取っても、手の外まで埋めない
    SF_ = S_
    if sp_.get("fill_poly"):
        SF_ = np.zeros((Hs_, Ww), np.uint8); cv2.fillPoly(SF_, [np.int32(np.round(np.array(sp_["fill_poly"], np.float32)))], 1)
    fill_ = (SF_ > 0) & cov_
    if fill_.any():
        ys_, xs_ = np.where(fill_ | keep_)
        y0_, y1_, x0_, x1_ = ys_.min(), ys_.max() + 1, xs_.min(), xs_.max() + 1
        sub_ = np.clip(sk_rgb_[y0_:y1_, x0_:x1_] * keep_[y0_:y1_, x0_:x1_, None], 0, 255).astype(np.uint8)
        msk_ = ((~keep_[y0_:y1_, x0_:x1_]) & fill_[y0_:y1_, x0_:x1_]).astype(np.uint8)
        sm_ = 0.25
        small_ = cv2.resize(sub_, None, fx=sm_, fy=sm_, interpolation=cv2.INTER_AREA)
        # 埋める色は、取り出した所（keep）の色からだけ取る（keep の外は黒なので、そこも埋める側に入れる）
        kp_ = cv2.resize(keep_[y0_:y1_, x0_:x1_].astype(np.uint8), (small_.shape[1], small_.shape[0]), interpolation=cv2.INTER_AREA)
        smsk_ = (cv2.erode(kp_, np.ones((3, 3), np.uint8)) == 0).astype(np.uint8)
        inp_ = cv2.inpaint(small_, smsk_, 6, cv2.INPAINT_TELEA)
        inp_ = cv2.resize(inp_, (x1_ - x0_, y1_ - y0_), interpolation=cv2.INTER_LINEAR).astype(np.float32)
        mm_ = msk_ > 0
        sk_rgb_[y0_:y1_, x0_:x1_][mm_] = inp_[mm_]
        sk_a_[y0_:y1_, x0_:x1_][mm_] = 1.0
        # 埋めた所の外のふち（外形の多角形の辺）に、輪郭線を引く（揺れて袖の下から出たとき、線の無い面に見えないように）
        edge_ = (SF_ > 0) & ~(cv2.erode(SF_, ell(9)) > 0) & fill_
        if edge_.any():
            lc_ = np.median(crgb_[dark_ & keep_], axis=0) if (dark_ & keep_).any() else np.array([120, 60, 80], np.float32)
            sk_rgb_[edge_] = lc_; sk_a_[edge_] = 1.0
    # from のレイヤーから消す。脚（肌の色の所）は、上の端を、取り出した所の下へ延ばす
    for n_ in srcs_:
        i_ = names_.index(n_)
        r0_, a0_ = spec[i_][2]
        h0_ = a0_.shape[0]
        a1_ = a0_ * (1 - keep_[:h0_])
        if n_ in (sp_.get("clear") or []):
            # clear: [レイヤー名]（書かなければ消さない）: そのレイヤーでは、外形の中を、手前に残す所（cover）のほかは、全部消す
            #（取り出した物の輪郭線の消し残りが、揺れたとき、もとの所に薄い線で残らないように）
            a1_ = a1_ * (1 - ((S_[:h0_] > 0) & ~cov_[:h0_]))
        if sp_.get("fill_src"):
            # fill_src: true（書かなければ、取り出した所は透明になる）: 取り出した所を、まわりの色で埋めて、不透明なまま残す
            # （胸・袖のリボンなど、下に服がある物。揺れてずれたとき、穴ではなく服の色が見える）
            hole_ = (cv2.dilate(keep_[:h0_].astype(np.uint8), ell(5)) > 0) & (a0_ > 0.5)
            if hole_.any():
                ys_, xs_ = np.where(hole_)
                y0_, y1_, x0_, x1_ = max(0, ys_.min() - 30), min(h0_, ys_.max() + 30), max(0, xs_.min() - 30), min(Ww, xs_.max() + 30)
                sub8_ = np.clip(r0_[y0_:y1_, x0_:x1_], 0, 255).astype(np.uint8)
                # 色を取るのは、服の明るい所だけ（輪郭線・影の濃い色を延ばすと、しみに見える）
                lm_ = r0_[y0_:y1_, x0_:x1_] @ np.array([0.114, 0.587, 0.299], np.float32)
                okc_ = (a0_[y0_:y1_, x0_:x1_] > 0.5) & ~hole_[y0_:y1_, x0_:x1_]
                thr_ = np.percentile(lm_[okc_], 40) if okc_.any() else 0
                bad_ = (hole_[y0_:y1_, x0_:x1_] | (a0_[y0_:y1_, x0_:x1_] <= 0.5) | (lm_ < thr_)).astype(np.uint8)
                bad_ = (cv2.dilate(bad_, np.ones((3, 3), np.uint8)) | hole_[y0_:y1_, x0_:x1_]).astype(np.uint8)
                f_ = 0.5
                sm8_ = cv2.resize(sub8_, None, fx=f_, fy=f_, interpolation=cv2.INTER_AREA)
                smb_ = (cv2.resize(bad_, (sm8_.shape[1], sm8_.shape[0]), interpolation=cv2.INTER_NEAREST) > 0).astype(np.uint8)
                inp_ = cv2.resize(cv2.inpaint(sm8_, smb_, 9, cv2.INPAINT_TELEA), (x1_ - x0_, y1_ - y0_), interpolation=cv2.INTER_LINEAR).astype(np.float32)
                mm_ = hole_[y0_:y1_, x0_:x1_]
                r0_ = r0_.copy(); r0_[y0_:y1_, x0_:x1_][mm_] = inp_[mm_]
                a1_ = a0_.copy()
        if sp_.get("extend") == n_:
            # 太もも: 取り出した所の中で、すぐ下に肌がある列だけ、肌の色を上へ延ばす（extend_px 画素まで。書かなければ 80）
            skin_ = (a0_ > 0.5) & ~keep_[:h0_] & (r0_[..., 2] - r0_[..., 0] > 12)
            ext_ = np.zeros_like(skin_)
            for d_ in range(1, int(sp_.get("extend_px", 80)) + 1):
                ext_[:-d_] |= skin_[d_:] & keep_[:h0_ - d_]
            ext_ &= keep_[:h0_]
            # 太ももの上の端に残る、取り出した物（ペチコート）の輪郭線も、肌の色で塗る（すそが浮いたとき、太ももを横切る線に見えた）
            lm0_ = r0_ @ np.array([0.114, 0.587, 0.299], np.float32)
            near_ = (cv2.dilate(skin_.astype(np.uint8), ell(15)) > 0) & ~skin_ & (a0_ > 0.3) & (S_[:h0_] > 0) & ~cov_[:h0_]
            ext_ |= near_ & (lm0_ < np.percentile(lm0_[skin_], 20)) if skin_.any() else near_
            if ext_.any():
                sub8_ = np.clip(r0_, 0, 255).astype(np.uint8)
                ys_, xs_ = np.where(ext_)
                y0_, y1_, x0_, x1_ = max(0, ys_.min() - 20), min(h0_, ys_.max() + 60), xs_.min(), xs_.max() + 1
                # 延ばす色は、列ごとに、すぐ下の肌の上の端（すその下の影の色）を、そのまま上へ写す
                #（まわりの肌から埋めると、すその下の影が消えて、太ももが、のっぺりした明るい肌色になった）
                r0_ = r0_.copy()
                skok_ = skin_ & (a1_ > 0.5) & ~ext_
                for cx_ in np.unique(xs_):
                    col_ = np.where(ext_[:, cx_])[0]
                    below_ = np.where(skok_[col_.max():, cx_])[0]
                    if not len(below_):
                        continue
                    ys0_ = col_.max() + below_[0]
                    src_ = r0_[min(h0_ - 1, ys0_ + 6), cx_].copy()
                    r0_[col_, cx_] = src_
                    a1_[col_, cx_] = 1.0
                r0_[y0_:y1_, x0_:x1_] = np.where(ext_[y0_:y1_, x0_:x1_, None], cv2.GaussianBlur(r0_[y0_:y1_, x0_:x1_], (0, 0), 1.5), r0_[y0_:y1_, x0_:x1_])
        spec[i_] = spec[i_][:2] + ((r0_, a1_),) + spec[i_][3:]
    if sp_.get("drop"):
        # drop: true（書かなければ、取り出した物を、レイヤーにする）: 取り出した物は捨てる（from のレイヤーから消すだけ。
        # 別に描かせたパーツ = スカートなど があるとき、脚の絵に写っていた同じ物を消す）
        print("split: %s を %s から消した（drop）" % (sp_["name"], "・".join(srcs_)))
        return
    path_ = spec[names_.index(srcs_[-1])][1]
    spec.insert(names_.index(sp_["under"]) if sp_.get("under") else names_.index(sp_["over"]) + 1, (sp_["name"], sp_.get("path", path_), (sk_rgb_, sk_a_), False))
    print("split: %s を %s から取り出した（%s %s）" % (sp_["name"], "・".join(srcs_), sp_.get("under") or sp_.get("over"), "のすぐ下" if sp_.get("under") else "のすぐ上"))


LAYER_OP_FUNCS["split"] = op_split
