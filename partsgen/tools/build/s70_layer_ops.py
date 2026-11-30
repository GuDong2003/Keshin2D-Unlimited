# -*- coding: utf-8 -*-
# build2.py の段階: レイヤーの後処理（underlay・split・joint_split・layer_cut_curve・layer_inpaint・skin_match・sclera_soft・layer_peel）
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 1442〜1969 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）

# ---------- 胴を、腕の下へ延ばす（char.json の underlay。書かなければ何もしない）
#   [{"layer": "胴", "under": ["腕左", "腕右"], "reach": 0.5}]: 行ごとに、胴の外のふちから、腕の内側のふちから腕の幅の reach（書かなければ 0.5 = まん中）の所まで、胴の色（ふちの少し内側の色）を横へ延ばす。
#   腕を揺らして、胴から離れたとき、脇のすき間に、背景ではなく服の色が見える（腕の外側までは延ばさない。腕が内へ振れたとき、はみ出さない）
for ul_ in (CHAR.get("underlay") or []):
    names_ = [n_ for n_, *_ in spec]
    if ul_["layer"] not in names_ or spec[names_.index(ul_["layer"])][2] is None:
        print("underlay: %s はありません" % ul_["layer"]); continue
    i_ = names_.index(ul_["layer"]); r0_, a0_ = spec[i_][2]; r0_ = r0_.copy(); a0_ = a0_.copy()
    to_ = a0_ > 0.5
    txs_ = np.where(to_.any(0))[0]; tcx_ = (txs_.min() + txs_.max()) / 2.0
    n_fill_ = 0
    for an_ in ul_.get("under", []):
        if an_ not in names_ or spec[names_.index(an_)][2] is None:
            continue
        aa_ = spec[names_.index(an_)][2][1][:a0_.shape[0]] > 0.5
        axs_ = np.where(aa_.any(0))[0]
        left_ = (axs_.min() + axs_.max()) / 2.0 < tcx_
        # max_gap（書かなければ、全部の行）: 胴の外のふちと、腕の内側のふちが、この画素より離れている行は延ばさない
        #（脇より下の、もとから背景が見えている行まで延ばすと、腕が振れたとき、腰の横に、胴の色の板が飛び出した）。
        # max_ext: 延ばす長さの上限（画素）。y_max: この高さ（3 倍の絵の y）より下の行は延ばさない（腰のベルトの横。腕が振れると、ベルトの色の板と、
        # ブラウスのすその線が、横縞になって見えた）。fade: 延ばす行のいちばん下から、この画素だけ上へ向けて、延ばす長さをすぼめる（横にすぱっと切れない）
        gap_ = ul_.get("max_gap"); ext_ = ul_.get("max_ext"); fade_ = int(ul_.get("fade", 0)); ymax_ = ul_.get("y_max")
        rows_ = []
        for y_ in np.where(aa_.any(1) & to_.any(1))[0]:
            if ymax_ is not None and y_ > ymax_:
                continue
            if ul_.get("y_min") is not None and y_ < ul_["y_min"]:
                continue                                     # y_min: この高さより上（肩の上の端）は延ばさない
            xa_ = np.where(aa_[y_])[0]; xt_ = np.where(to_[y_])[0]
            if gap_ is not None and (xt_.min() - xa_.max() if left_ else xa_.min() - xt_.max()) > gap_:
                continue
            if left_:
                edge_ = xt_.min(); mid_ = int(xa_.max() - float(ul_.get("reach", 0.5)) * (xa_.max() - xa_.min())); src_ = min(edge_ + int(ul_.get("inset", 14)), xt_.max())
            else:
                edge_ = xt_.max(); mid_ = int(xa_.min() + float(ul_.get("reach", 0.5)) * (xa_.max() - xa_.min())); src_ = max(edge_ - int(ul_.get("inset", 14)), xt_.min())
            rows_.append((y_, edge_, mid_, src_))
        ylast_ = rows_[-1][0] if rows_ else 0
        for y_, edge_, mid_, src_ in rows_:
            n_ = (edge_ - mid_) if left_ else (mid_ - edge_ - 1)
            if ext_ is not None:
                n_ = min(n_, int(ext_))
            if fade_ > 0 and y_ > ylast_ - fade_:
                n_ = int(n_ * (ylast_ - y_) / float(fade_))
            if n_ <= 0:
                continue
            if left_:
                r0_[y_, edge_ - n_:edge_] = r0_[y_, src_]; a0_[y_, edge_ - n_:edge_] = 1.0
            else:
                r0_[y_, edge_ + 1:edge_ + 1 + n_] = r0_[y_, src_]; a0_[y_, edge_ + 1:edge_ + 1 + n_] = 1.0
            n_fill_ += n_
    r0_ = np.where((a0_ > 0.5)[..., None] & ~to_[..., None], cv2.GaussianBlur(r0_, (0, 0), 2.0), r0_)
    if ul_.get("as_layer"):
        # as_layer: 名前（書かなければ、胴そのものを延ばす）: 延ばした所だけを、別のレイヤーにして、腕のすぐ下へ入れる
        #（腕が胴の後ろにあるとき。胴そのものを延ばすと、延ばした所が、腕の上にかぶさる）
        add_ = (a0_ > 0.5) & ~to_
        arms_ = [names_.index(an_) for an_ in ul_.get("under", []) if an_ in names_]
        spec.insert(min(arms_) if arms_ else i_, (ul_["as_layer"], spec[i_][1], (r0_, add_.astype(np.float32)), False))
    else:
        spec[i_] = spec[i_][:2] + ((r0_, a0_),) + spec[i_][3:]
    print("underlay: %s を、%s の下へ延ばした（%d 画素）" % (ul_["layer"], "・".join(ul_.get("under", [])), n_fill_))

# ---------- レイヤーから、揺らす物を切り分ける（char.json の split。書かなければ、何もしない = 前と同じ）
#   [{"name": 新しいレイヤーの名前, "from": [取り出すレイヤー名…（下から上の順）], "poly": [[x, y], …]（3 倍の絵の座標。その物の、隠れた所も含めた外形）,
#     "cover": [[[x, y], …], …]（その物の手前にある物 = 袖・手など。from の上のレイヤーに残す）, "under": このレイヤーのすぐ下へ入れる}]
#   poly の中で、輪郭線で区切られた塗りの領域のうち、肌の色でない領域（スカートの青・ペチコートの白）と、それに接する輪郭線を取り出す
#   （太ももの肌は、残る）。cover の下に隠れていた所は、まわりの色で埋める（揺れてずれても、穴が見えない）。
#   取り出した所は、from のレイヤーから消す。脚の太ももの上の端は、上へ少し延ばす（すそが揺れても、切り口が見えない）
for sp_ in (CHAR.get("split") or []):
    names_ = [n_ for n_, *_ in spec]
    srcs_ = [n_ for n_ in sp_["from"] if n_ in names_ and spec[names_.index(n_)][2] is not None]
    if not srcs_ or (sp_.get("under") or sp_.get("over")) not in names_:
        print("split: %s は作りません（レイヤーがありません）" % sp_["name"]); continue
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
    if os.environ.get("EXTRAS_DIR"):
        # 確認用: 取り出す所（赤）・手前に残す所（青）・外形（黄の線）を、もとの絵に重ねた絵（作業フォルダの _check/split_<番号>.png）
        vis_ = np.clip(crgb_ * ca_[..., None] + 255 * (1 - ca_[..., None]), 0, 255).astype(np.uint8)
        vis_[keep_] = (vis_[keep_] * 0.5 + np.array([0, 0, 255]) * 0.5).astype(np.uint8)
        vis_[cov_] = (vis_[cov_] * 0.5 + np.array([255, 0, 0]) * 0.5).astype(np.uint8)
        cv2.polylines(vis_, [np.int32(np.round(np.array(sp_["poly"], np.float32)))], True, (0, 220, 255), 6)
        os.makedirs(os.path.join(os.environ["EXTRAS_DIR"], "_check"), exist_ok=True)
        cv2.imwrite(os.path.join(os.environ["EXTRAS_DIR"], "_check", "split_%d.png" % (CHAR.get("split") or []).index(sp_)), cv2.resize(vis_, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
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
        continue
    path_ = spec[names_.index(srcs_[-1])][1]
    spec.insert(names_.index(sp_["under"]) if sp_.get("under") else names_.index(sp_["over"]) + 1, (sp_["name"], sp_.get("path", path_), (sk_rgb_, sk_a_), False))
    print("split: %s を %s から取り出した（%s %s）" % (sp_["name"], "・".join(srcs_), sp_.get("under") or sp_.get("over"), "のすぐ下" if sp_.get("under") else "のすぐ上"))

# ---------- 腕・脚を、関節で 2 つのレイヤーに分ける（char.json の joint_split。書かなければ、しない = 前と同じ）
#   [{"from": "腕左", "upper": "上腕左", "lower": "前腕左", "cut": [[x, y], ...]（3 倍の絵。左から右への折れ線。端より外は、端の高さのまま）,
#     "overlap": 画素, "feather": 画素, "lower_front": false}]
#   折れ線より上を upper、下を lower にする。lower には、折れ線より overlap だけ上まで、もとの絵を残す（関節の差し込み代。upper の裏に隠れる。
#   関節が曲がっても、すき間が開かない）。重ね順は、lower が奥、upper が手前（lower_front: true で逆）。どちらも、もとのレイヤーと同じ場所に入る。
#   脚は、ひざの上の色の切り替えの線、腕は、肘の袖の絞りの線で切ると、切り口が、もとの絵の線になる（usagi）
for js_ in CHAR.get("joint_split") or []:
    names_ = [n_ for n_, *_ in spec]
    if js_["from"] not in names_ or spec[names_.index(js_["from"])][2] is None:
        print("joint_split: %s はありません" % js_["from"]); continue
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

# ---------- レイヤーの、折れ線より上を消し、見える区間の切り口に輪郭線を引く（char.json の layer_cut_curve。書かなければ、しない = 前と同じ）
#   [{"layer": "上腕左", "pts": [[x, y], ...]（3 倍の絵。左から右へ）, "feather": 1.5, "line_x": [x0, x1], "line_width": 9, "line_color": [R, G, B]}]
#   折れ線の x の範囲だけで、折れ線より上を透明にする。line_x の区間だけ、切り口のすぐ下に、輪郭線を引き直す（line_color を書かなければ、
#   折れ線の始まりのまわりの、そのレイヤーの暗い線の色）。描かせた袖の、肩の付け根の描き足しが、胴の肩の線より上へ、白いお山になって
#   はみ出し、袖の上の線と、胴の肩の角が、段差になった（usagi）。確認の絵: 作業フォルダの _check/cut_curve_<番号>.png
for ci_, cc_ in enumerate(CHAR.get("layer_cut_curve") or []):
    names_ = [n_ for n_, *_ in spec]
    if cc_["layer"] not in names_ or spec[names_.index(cc_["layer"])][2] is None:
        print("layer_cut_curve: %s はありません" % cc_["layer"]); continue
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
    if os.environ.get("EXTRAS_DIR"):
        bx_ = (int(max(0, pts_[0][0] - 60)), int(max(0, min(p_[1] for p_ in pts_) - 90)), int(min(w_, pts_[-1][0] + 40)), int(min(h_, max(p_[1] for p_ in pts_) + 90)))

        def on_g2_(rr, aa):
            return (rr[bx_[1]:bx_[3], bx_[0]:bx_[2]] * aa[bx_[1]:bx_[3], bx_[0]:bx_[2], None] + 128 * (1 - aa[bx_[1]:bx_[3], bx_[0]:bx_[2], None]))
        sh_ = np.hstack([on_g2_(cr_.astype(np.float32), ca_), np.full((bx_[3] - bx_[1], 8, 3), 255.0), on_g2_(nr_, na_)])
        os.makedirs(os.path.join(os.environ["EXTRAS_DIR"], "_check"), exist_ok=True)
        cv2.imwrite(os.path.join(os.environ["EXTRAS_DIR"], "_check", "cut_curve_%d.png" % ci_), cv2.resize(np.clip(sh_, 0, 255).astype(np.uint8), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
    print("layer_cut_curve: %s を折れ線で整えた（x %.0f〜%.0f）" % (cc_["layer"], pts_[0][0], pts_[-1][0]))

# ---------- レイヤーの、楕円（か多角形）の中を、まわりの明るい色から、なめらかに埋める（char.json の layer_inpaint。書かなければ、しない = 前と同じ）
#   [{"layer": "胸リボン", "oval": [x0, y0, x1, y1]（3 倍の絵）か "poly": [[x, y], ...], "iters": 90, "ring_lum_min": 180}]
#   まわりの、明るい所（ring_lum_min より明るい。外の輪郭線は使わない）の色を初めの値にして、まわりの値の平均をくり返し入れる（ラプラスの埋め方）。
#   胸のうさぎのブローチの顔（中途半端に残った線と、紫のにじみ）を消して、顔なしにした（usagi）。確認の絵: 作業フォルダの _check/inpaint_<番号>.png
for ii_, ip_ in enumerate(CHAR.get("layer_inpaint") or []):
    names_ = [n_ for n_, *_ in spec]
    if ip_["layer"] not in names_ or spec[names_.index(ip_["layer"])][2] is None:
        print("layer_inpaint: %s はありません" % ip_["layer"]); continue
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
        print("layer_inpaint: %s の範囲・まわりの色が取れません" % ip_["layer"]); continue
    ys_, xs_ = np.where(mk_)
    by0_, by1_, bx0_, bx1_ = max(0, ys_.min() - 12), min(h_, ys_.max() + 13), max(0, xs_.min() - 12), min(w_, xs_.max() + 13)
    sub_ = f_[by0_:by1_, bx0_:bx1_].copy(); msub_ = mk_[by0_:by1_, bx0_:bx1_]
    sub_[msub_] = np.median(f_[ring_], axis=0)
    for _ in range(int(ip_.get("iters", 90))):
        nb_ = (np.roll(sub_, 1, 0) + np.roll(sub_, -1, 0) + np.roll(sub_, 1, 1) + np.roll(sub_, -1, 1)) * 0.25
        sub_[msub_] = nb_[msub_]
    out_ = f_.copy(); out_[by0_:by1_, bx0_:bx1_] = sub_
    spec[j_] = spec[j_][:2] + ((out_, ca_),) + spec[j_][3:]
    if os.environ.get("EXTRAS_DIR"):
        def on_i_(rr):
            al_ = ca_[by0_ - 30:by1_ + 30, bx0_ - 30:bx1_ + 30, None]
            return rr[by0_ - 30:by1_ + 30, bx0_ - 30:bx1_ + 30] * al_ + 128 * (1 - al_)
        sh_ = np.hstack([on_i_(f_), np.full((by1_ - by0_ + 60, 8, 3), 255.0), on_i_(out_)])
        os.makedirs(os.path.join(os.environ["EXTRAS_DIR"], "_check"), exist_ok=True)
        cv2.imwrite(os.path.join(os.environ["EXTRAS_DIR"], "_check", "inpaint_%d.png" % ii_), cv2.resize(np.clip(sh_, 0, 255).astype(np.uint8), None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC))
    print("layer_inpaint: %s の %d 画素を、まわりの色で埋めた" % (ip_["layer"], int(mk_.sum())))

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


for sm_ in CHAR.get("skin_match") or []:
    names_ = [n_ for n_, *_ in spec]
    ref_n_ = sm_.get("ref", "輪郭ベース")
    if ref_n_ not in names_ or spec[names_.index(ref_n_)][2] is None:
        print("skin_match: 基準 %s がありません" % ref_n_); continue
    rb_min_, rg_min_, lum_min_ = float(sm_.get("rb_min", 5)), float(sm_.get("rg_min", 4)), float(sm_.get("lum_min", 165))
    st_ = float(sm_.get("strength", 1.0))
    ref_bgr_, ref_m_ = skin_med_(*spec[names_.index(ref_n_)][2], rb_min_, rg_min_, lum_min_)
    if ref_bgr_ is None:
        print("skin_match: 基準 %s の肌が見つかりません" % ref_n_); continue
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
    if tiles_ and os.environ.get("EXTRAS_DIR"):
        rb_, ra_ = spec[names_.index(ref_n_)][2]
        ys_, xs_ = np.where(ref_m_)
        cy_, cx_ = int(np.median(ys_)), int(np.median(xs_))
        face_ = np.full((440, 440, 3), 128, np.float32)
        c_ = rb_[max(0, cy_ - 220):cy_ + 220, max(0, cx_ - 220):cx_ + 220]; al_ = ra_[max(0, cy_ - 220):cy_ + 220, max(0, cx_ - 220):cx_ + 220, None]
        face_[:c_.shape[0], :c_.shape[1]] = c_ * al_ + 128 * (1 - al_)
        rows_ = [np.hstack([face_, np.full((440, 10, 3), 255, np.float32), t_]) for t_ in tiles_]
        os.makedirs(os.path.join(os.environ["EXTRAS_DIR"], "_check"), exist_ok=True)
        cv2.imwrite(os.path.join(os.environ["EXTRAS_DIR"], "_check", "skin_match.png"), np.vstack(rows_).astype(np.uint8))

# ---------- 白目と肌の境目を、肌の色へなじませる（char.json の sclera_soft。書かなければ、しない = 前と同じ）
#   {"tint_px": 15, "strength": 0.72, "blur": 2.5, "top_keep": 0.25, "ref": "輪郭ベース"}（"skin_rgb": [R, G, B] で肌の色を決めてもよい）
#   色: 白目のふちから内側 tint_px 画素で、肌の色へ 2 次の曲線で寄せる（不透明度は変えないので、白目の形で切り抜く瞳は、ふちでも透けない）。
#   不透明度: ふちを、対称のガウスで blur だけぼかす（0.5 の所は動かないので、まぶたの線 lid_curves・まばたきは、ずれない）。
#   白目の上の部分（高さの top_keep より上）と、暗い所（上まぶたの影）は、どちらも変えない。目頭のふちに輪郭線の無い絵で、白目の切り抜きが、
#   肌の上に、くっきり見えた（usagi）
if CHAR.get("sclera_soft"):
    ss_ = CHAR["sclera_soft"]
    names_ = [n_ for n_, *_ in spec]
    if ss_.get("skin_rgb"):
        skin_bgr_ = np.array(ss_["skin_rgb"][::-1], np.float32)
    else:
        ref_n_ = ss_.get("ref", "輪郭ベース")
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
    for wn_ in ss_.get("layers", ["白目R", "白目L"]):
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

# ---------- レイヤーの下の部分を、色の領域で、奥の別のレイヤーに分ける（char.json の layer_peel。書かなければ、しない = 前と同じ）
#   [{"from": "スカート", "name": "ペチコート", "y_min": 3 倍の絵の y, "gr_max": 6, "lum_min": 150, "line_r": 5, "fill_up": 画素, "fill_feather": 画素}]
#   y_min より下を、輪郭線（暗い線）で区切った塗りの領域に分け、領域の色（中央値）が「G − R が gr_max 以下（青くない）で、明るさが lum_min 以上」の
#   領域（白いペチコートと、そのひだの薄紫の影）を取り出す。輪郭線は、取り出す領域にだけ接する線を取り出し、残す領域にも接する線（青いフリルの
#   すその波線）は、手前に残す。取り出した物は、もとのレイヤーのすぐ下（奥）に入れる。fill_up: 取り出した物の上の端から、列ごとに、
#   その少し下の色を、上へ延ばす（揺れて、手前のすそが持ち上がっても、すき間に背景が見えない）。延ばすのは、もとのレイヤーの外形の内側だけ。
#   確認の絵: 作業フォルダの _check/peel_<番号>.png（左: 残した物、右: 取り出した物）
for pl_ in CHAR.get("layer_peel") or []:
    names_ = [n_ for n_, *_ in spec]
    if pl_["from"] not in names_ or spec[names_.index(pl_["from"])][2] is None:
        print("layer_peel: %s はありません" % pl_["from"]); continue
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
    if os.environ.get("EXTRAS_DIR"):
        ys_, xs_ = np.where((a_ > 0.02) & below_)
        if len(xs_):
            bx_ = (max(0, xs_.min() - 40), max(0, ys_.min() - fu_ - 60), min(a_.shape[1], xs_.max() + 40), min(a_.shape[0], ys_.max() + 40))
            def on_g_(rr, aa):
                return (rr[bx_[1]:bx_[3], bx_[0]:bx_[2]] * aa[bx_[1]:bx_[3], bx_[0]:bx_[2], None] + 128 * (1 - aa[bx_[1]:bx_[3], bx_[0]:bx_[2], None])).astype(np.uint8)
            sh_ = np.hstack([on_g_(r_, sa_), np.full((bx_[3] - bx_[1], 20, 3), 255, np.uint8), on_g_(pr_, pa_)])
            os.makedirs(os.path.join(os.environ["EXTRAS_DIR"], "_check"), exist_ok=True)
            cv2.imwrite(os.path.join(os.environ["EXTRAS_DIR"], "_check", "peel_%d.png" % (CHAR.get("layer_peel") or []).index(pl_)), sh_)   # 名前は英数字（cv2 は日本語のパスに書けない）
    print("layer_peel: %s から %s を、すぐ下（奥）へ分けた（%d 画素）" % (pl_["from"], pl_["name"], int((pm_ > 0).sum())))
