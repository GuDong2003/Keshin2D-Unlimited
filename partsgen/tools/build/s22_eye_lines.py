# -*- coding: utf-8 -*-
# build2.py の段階: 目の線のレイヤーから、肌色で上書きしているだけの画素を外す
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 480〜555 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）

# ---------- 目の線のレイヤーから「肌色で上書きしているだけ」の画素を外す（閉じ目・笑い目で肌色の三角になって見えるため）
for s_ in ("" if CLEAN_EYES else "LR"):
    cover_all = np.zeros((Hh, Ww), np.float32)
    wp_rgb = np.zeros((Hh, Ww, 3), np.float32)      # 線のパーツに紛れていた「白目の色の画素」。白目へ戻す
    wp_a = np.zeros((Hh, Ww), np.float32)
    for k in ("22_lash_upper", "23_lash_lower", "24_eyelid_crease"):
        rgb_, a_ = L["%s_%s" % (k, s_)]
        solid_ = np.zeros((Hh, Ww), bool)
        if k == "22_lash_upper" and CHAR.get('lash_solid'):
            # 上まつげの本体の内側は、元の絵の色のまま不透明にする。まつげの中のつや（瞳と近い色・白い点）が
            # 「瞳で説明できる」「肌で上書きしているだけ」と判定されて、半透明や穴になるのを防ぐ
            # 守るのは「暗いまつげ色の部分」と、それに囲まれた小さなつやだけ（とげの間の肌色は守らない）
            Vn_ = Nrgb.max(-1) / 255.0
            body_l = fill_holes(cv2.morphologyEx(((a_ > 0.5) & (Vn_ < 0.7)).astype(np.uint8), cv2.MORPH_CLOSE, ell(5)))
            solid_ = cv2.erode(body_l.astype(np.uint8), ell(CHAR['lash_solid'])) > 0
            rgb_ = np.where(solid_[..., None], Nrgb, rgb_)
            a_ = np.where(solid_, 1.0, a_).astype(np.float32)
        Hl, Sl, Vl = hsv_of(np.clip(rgb_, 0, 255).astype(np.uint8))
        cover = (Vl > 0.75) & (Sl < 0.5) & (a_ > 0) & ~solid_
        # 明るい画素のうち、肌色のものは「肌で上書きしているだけ」、白っぽいものは「白目の一部」
        light_ = (Vl > 0.75) & (Sl < 0.5) & (a_ > 0) & ~solid_
        skin_ = light_ & skinlike_mask(rgb_)
        white_ = light_ & ~skin_ & (Sl < 0.2)
        cover_all = np.maximum(cover_all, a_ * skin_)
        take_ = white_ & (a_ > wp_a)
        wp_rgb[take_] = rgb_[take_]
        wp_a[take_] = a_[take_]
        # 瞳のふちから紛れ込んだ紫のかけらも外す
        ih_ = CHAR.get('lash_iris_bits')          # [色相の下限, 上限, 明度の下限]。まつげ自体が紫のキャラでは、まつげを消さない範囲にする
        if ih_:
            # まつげ自体が瞳と近い色（紫のつや）を持つキャラ: まつげの内側は消さず、ふちと外側にある瞳の色だけ消す
            inner_ = (cv2.erode((a_ > 0.5).astype(np.uint8), ell(CHAR.get('lash_keep_inner', 13))) > 0) | solid_
            purple = (Hl > ih_[0]) & (Hl < ih_[1]) & (Sl > 0.25) & (Vl > ih_[2]) & ~inner_
        else:
            purple = (Hl > 255) & (Hl < 325) & (Sl > 0.3) & (Vl > 0.25)
        a_ = a_ * ~cover * ~purple
        # 小さな切れ端を落とす
        n_, lab_, st_, _ = cv2.connectedComponentsWithStats((a_ > 0.2).astype(np.uint8))
        keep_ = np.isin(lab_, [i for i in range(1, n_) if st_[i, cv2.CC_STAT_AREA] >= 120])
        a_ = a_ * (cv2.dilate(keep_.astype(np.uint8), ell(3)) > 0)
        L["%s_%s" % (k, s_)] = (rgb_, a_)
    # 上書きが要った所 = 白目と瞳の塗り足しが線の外へはみ出していた所。そこは白目を出さない
    wr, wa_ = L["20_eye_white_" + s_]
    wa_ = wa_ * (1 - np.clip(cv2.dilate(cover_all, ell(3)), 0, 1))
    # 白目の色の画素を白目へ戻す（目頭の白目が欠けて、横を向くと肌色が見えていた）
    wp_a = wp_a * (cv2.morphologyEx((wp_a > 0.3).astype(np.uint8), cv2.MORPH_OPEN, ell(5)) > 0)
    wr = wr * (1 - wp_a[..., None]) + wp_rgb * wp_a[..., None]
    wa_ = np.maximum(wa_, wp_a)
    # 白目のふちをなめらかにする（ガタつきは目を動かしたときに見える）
    wm = cv2.morphologyEx((wa_ > 0.5).astype(np.uint8), cv2.MORPH_CLOSE, ell(9))
    wm = cv2.morphologyEx(wm, cv2.MORPH_OPEN, ell(9))
    wm = cv2.GaussianBlur(wm.astype(np.float32), (0, 0), 3) > 0.5
    wm = largest(wm)                                   # 離れた小さな点は白目にしない
    wfill = extend_fill(wr, wa_ > 0.5, wm)
    # 白目の明るい所がピンクがかっていて、目頭では肌と見分けがつかなかった。
    # 上まぶたの影（暗い所）は残し、明るい所だけ白へ寄せる
    mx_ = wfill.max(-1)
    k_ = (np.clip((mx_ - 205) / 30.0, 0, 1) * 0.85)[..., None]
    wfill = wfill * (1 - k_) + np.array([252, 249, 250], np.float32) * k_
    L["20_eye_white_" + s_] = (wfill, soft(wm, 1.2))
if KEY_EYE and CHAR.get("key_eye_trim"):
    # char.json の key_eye_trim: true（書かなければ、しない = 前と同じ）。白目の絵を、目のシートの白目の左右の範囲（キーの線がある列）で切る。
    # 白目の絵は、目の枠の絵から取るので、シートの白目より、目頭・目尻の側へ広いことがある。広いぶんには、キーの線が無く（端の値のまま、平らに延びる）、
    # まつげの帯は、そこで細くなって下がるので、帯の上・外に、白目が、薄い色のかけらとして出る（目頭で、幅 20・高さ 10 ほど出た例がある）
    sxk_ = (kb_[2] - kb_[0]) / float(KEY_EYE["canvas"][0])
    ka_, kz_ = min(k_["xa"] for k_ in KEY_EYE["keys"].values()), max(k_["xb"] for k_ in KEY_EYE["keys"].values()) + 1
    xs_ = np.arange(Ww, dtype=np.float32) + 0.5
    for s_ in "LR":                                    # L = 画面左（見本のまま）、R = 画面右（左右を返して置いた）
        if s_ == "L":
            e0_, e1_ = [cxL_ + (kb_[0] + t_ * sxk_ - cxL_) * KSX_ for t_ in (ka_, kz_)]
        else:
            e0_, e1_ = sorted(cxR_ + (KEY_EYE_POS[0] + (kb_[2] - kb_[0]) - t_ * sxk_ - cxR_) * KSX_ for t_ in (ka_, kz_))
        wr_, wa_ = L["20_eye_white_" + s_]
        b0_ = _bbox(wa_ > 0.5)
        L["20_eye_white_" + s_] = (wr_, wa_ * np.clip(np.minimum(xs_ - e0_, e1_ - xs_) / 2.0 + 0.5, 0, 1)[None, :])
        print("key_eye_trim: 白目 %s の左右 %d〜%d を、シートの白目の範囲 %.0f〜%.0f で切る" % (s_, b0_[0], b0_[1], e0_, e1_))
