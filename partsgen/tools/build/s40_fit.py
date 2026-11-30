# -*- coding: utf-8 -*-
# build2.py の段階: エンジンの座標系へ合わせ、レイヤーの並び（spec）を作る
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 822〜1152 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）

# ---------- エンジンの座標系へ合わせる（頭頂 y=111、あご先 y=1167、顔の中心 x=1500。最初のモデル（パーツ分け済みの PSD）の座標）
S = 1056.0 / (chin - head_top)
OW, OH, YMAX = 3000, 2362, 2360
# 全身（char.json の body_ymax。書かなければ 2360 = 胸の下で切る、前と同じ）: 体の絵を、この高さ（モデルの座標）まで入れる。
# 体の動きの支点（エンジンの bodyPivot）は 2360 のまま（上半身の動きは前と同じ。それより下は、なだらかに動かなくなる）
if CHAR.get("body_ymax"):
    YMAX = int(CHAR["body_ymax"]); OH = YMAX + 2
PADY = int(CHAR.get('pad_top', 0))      # 頭頂より上へはみ出すパーツ（帽子など）のための余白。レイヤーの y は負になる
ox, oy = int(round(1500 - S * cxm)), int(round(111 - S * head_top))
sw, sh = int(round(Ww * S)), int(round(Hh * S))


def place(rgb, a):
    pm = np.dstack([rgb * a[..., None], a * 255]).astype(np.float32)
    # もとの絵と同じ大きさの絵は、前と同じ（sw × sh）。下へはみ出す絵（全身の脚など。幅は同じで、高さだけ大きい）は、同じ倍率で縮める
    sm = cv2.resize(pm, (sw, sh if pm.shape[0] == Hh else int(round(pm.shape[0] * sh / Hh))), interpolation=cv2.INTER_AREA)
    c = np.zeros((OH + PADY, OW, 4), np.float32)
    yo = oy + PADY
    x0, y0 = max(0, ox), max(0, yo)
    x1, y1 = min(OW, ox + sw), min(OH + PADY, yo + sm.shape[0])
    c[y0:y1, x0:x1] = sm[y0 - yo:y1 - yo, x0 - ox:x1 - ox]
    al = c[..., 3] / 255
    return np.where(al[..., None] > 1e-4, c[..., :3] / np.maximum(al[..., None], 1e-4), 0), al


EMPTY = (np.zeros((Hh, Ww, 3), np.float32), np.zeros((Hh, Ww), np.float32))
fr_rgb, fr_a = L["front"]
# 「前髪だけ」「左右の横髪だけ」を別々に描かせた絵があれば、房ごとに別レイヤーにする（BANGS_ONLY・SIDE_ONLY）
SIDE_R = SIDE_L = HAIR_BASE = None
if os.environ.get("BANGS_ONLY") and os.environ.get("SIDE_ONLY"):
    # 髪の下地: 分ける前の前髪の絵の、耳より上の部分。前髪と横髪が別々に動いてすき間ができたとき、
    # 頭の肌ではなく髪が見えるようにする（横を向くと、こめかみに肌色が見えた）
    # 髪のふちを、はっきりさせる。描かせた絵は、毛先や房のふちの不透明度がぼけていて（半透明の毛先・もや・細いひげ）、
    # 肌の上で毛先が透けて見えた。不透明度 0.5 の線で切り、細いひげを落として、ふちだけを 1px ほどなめらかにする
    def harden(a, r=5, keep=400):
        m = cv2.morphologyEx((a > 0.5).astype(np.uint8), cv2.MORPH_OPEN, ell(r))
        n_, lab_, st_, _ = cv2.connectedComponentsWithStats(m)
        m = np.isin(lab_, [i for i in range(1, n_) if st_[i, cv2.CC_STAT_AREA] >= keep])
        return soft(m, 1.0).astype(np.float32)
    base_rgb, base_a = fr_rgb, fr_a
    fr_rgb, fr_a = load(os.environ["BANGS_ONLY"])
    fr_a[fr_a < 0.03] = 0
    sd_rgb, sd_a = load(os.environ["SIDE_ONLY"])
    sd_a[sd_a < 0.03] = 0
    if not CHAR.get("hair_soft_edge"):
        fr_a, sd_a = harden(fr_a), harden(sd_a)
    # 髪の下地は、前髪のまわり（こめかみのすき間）だけにする。前は、横髪の写しを下までぼかして敷いていたので、
    # 横髪が揺れると、動かない写しのぼけた切れ目が、ほおの上に見えた
    # 広げるのは横へだけ（下へ広げると、前髪の毛先の下に、切り口の平らな髪が出る）
    br = int(CHAR.get("hair_base_grow", 16))
    near_bangs = cv2.dilate((fr_a > 0.5).astype(np.uint8), np.ones((5, 2 * br + 1), np.uint8)) > 0
    HAIR_BASE = (base_rgb, (harden(base_a) if not CHAR.get("hair_soft_edge") else base_a) * soft(near_bangs, 1.2))
    SIDE_R = (sd_rgb, sd_a * (xx < cxm))
    SIDE_L = (sd_rgb, sd_a * (xx >= cxm))
# char.json の neck_clean: 体の絵に残った「首の輪郭線の切れ端」を消す。
# 首と体を分けるとき、首の輪郭線の外側が、体の側に細い縦の線で残ることがある（えりの中。左右 1 本ずつ）。体だけを描き直させた絵（extras）にも、
# 見本から写って残る。この線は体について動くので、首が動くと、首のふちが 2 本に見える（「首が二重」）。
# 直すのは、首のそば（首の形から 30 画素以内）にあって、色が首の線・肌に近い（赤み。服の色ではない）所だけ:
#   服の外へ細く出ている所（幅 17 画素未満）は、消す。服の中（えりの裏など）に入っている所は、穴にせず、となりの服の色で塗る
# 服そのものが赤・肌色のキャラでは、服まで直してしまうので、使わない（neck_clean を書かない）
NECK_MASK = None
def cut_neck_slivers(rgb_, a_, name_):
    if NECK_MASK is None or not CHAR.get("neck_clean"):
        return rgb_, a_
    near_ = cv2.dilate(NECK_MASK.astype(np.uint8), ell(61)) > 0
    op_ = a_ > 0.5
    b_, g_, r_ = rgb_[..., 0], rgb_[..., 1], rgb_[..., 2]
    red_ = op_ & near_ & (r_ - b_ > 20) & (r_ - g_ > 20) & (r_ > 90)           # 首の輪郭線（赤茶）・肌の色。紺・黒・白の服は入らない
    if not red_.any():
        return rgb_, a_
    red_ = (cv2.dilate(red_.astype(np.uint8), ell(5)) > 0) & near_ & (a_ > 0.02)      # 服の色とまじった、ふちの画素も
    wide_ = cv2.morphologyEx((op_ & ~red_).astype(np.uint8), cv2.MORPH_OPEN, ell(17)) > 0
    inside_ = red_ & (cv2.morphologyEx((wide_ | red_).astype(np.uint8), cv2.MORPH_OPEN, ell(17)) > 0)   # 服の中に入っている所
    # 首の形（輪郭線を含む）と重なる所は、塗らずに消す（塗ると、その下にある首の輪郭線が、服の色で隠れて、線が途切れる）
    inside_ &= ~(cv2.dilate(NECK_MASK.astype(np.uint8), ell(3)) > 0)
    out_ = red_ & ~inside_                                                              # 服の外へ、細く出ている所・首と重なる所
    rgb2_ = extend_fill(rgb_, op_ & ~red_, red_)
    ys_, xs_ = np.where(red_)
    print("neck_clean: %s に残っていた、首の線の切れ端を直しました（%d 画素。x %d〜%d y %d〜%d。消した %d・服の色で塗った %d）" % (
        name_, int(red_.sum()), xs_.min(), xs_.max(), ys_.min(), ys_.max(), int(out_.sum()), int(inside_.sum())))
    return rgb2_, a_ * (1 - np.clip(soft(out_, 0.7) * 1.6, 0, 1) * (~(inside_ | wide_)))


# char.json の neck_clean: えりの裏（首の後ろに回っている、えりの内側）を、首の下に敷く 1 枚にする（レイヤー「えり裏」。体について動く）。
# 体の絵は、首のあった所が、首の形の穴になっている。止まっていれば首が穴をふさぐが、首は頭について少し動くので（かしげ・横向き）、
# 穴のふちと首の間にすき間が開き、後ろ髪や背景がのぞく。穴を、左右の えり の色でつないで塗った絵を、首の下に置く
def collar_back(rgb_, a_):
    op_ = a_ > 0.5
    ys_, xs_ = np.where(NECK_MASK)
    cx_ = int((xs_.min() + xs_.max()) // 2)
    lim0_, lim1_ = xs_.min() - 60, xs_.max() + 60
    prgb_ = np.zeros_like(rgb_)
    pm_ = np.zeros(a_.shape, bool)
    for y in range(int(ys_.min()), min(int(ys_.max()) + 40, a_.shape[0])):
        row = op_[y]
        if row[cx_]:
            continue                                   # まん中が服 = 穴は、ここで終わり
        lx_ = np.where(row[:cx_])[0]
        rx_ = np.where(row[cx_:])[0]
        if not len(lx_) or not len(rx_):
            continue
        xl_, xr_ = int(lx_.max()), cx_ + int(rx_.min())
        if xl_ < lim0_ or xr_ > lim1_:
            continue                                   # 左右のどちらかに、えりが無い行（えりより上）
        cl_, cr_ = rgb_[y, max(xl_ - 4, 0)], rgb_[y, min(xr_ + 4, a_.shape[1] - 1)]
        a0_, a1_ = max(xl_ - 4, 0), min(xr_ + 5, a_.shape[1])
        t_ = np.linspace(0, 1, a1_ - a0_, dtype=np.float32)[:, None]
        prgb_[y, a0_:a1_] = cl_[None, :] * (1 - t_) + cr_[None, :] * t_
        pm_[y, a0_:a1_] = True
    if not pm_.any():
        return None
    ys2_, xs2_ = np.where(pm_)
    print("えり裏（首の下に敷く絵。neck_clean・neck_back） x %d〜%d y %d〜%d" % (xs2_.min(), xs2_.max(), ys2_.min(), ys2_.max()))
    return prgb_, np.clip(soft(pm_, 0.8) * 1.3 - 0.15, 0, 1) * pm_


# 「首から下だけ」を 1 枚で描かせた絵があれば、首と体をそこから取る（NECKDOWN）。
# 首と体の色・影・線がつながった絵なので、別々に描かせた首より自然になる
if os.environ.get("NECKDOWN"):
    D_rgb, D_a = load(os.environ["NECKDOWN"])
    D_a[D_a < 0.03] = 0
    db, dg, dr = D_rgb[..., 0], D_rgb[..., 1], D_rgb[..., 2]
    # 服が白〜クリーム色のキャラは、赤と緑の差の下限を上げる（tone_rg_min）。肌の影が、青の少ない濃い色のキャラは、青の下限を下げる（tone_bmin。build.py と同じ項目）
    toneD = (dr > CHAR.get('tone_rmin', 200)) & (dg > 125) & (db > CHAR.get('tone_bmin', 130)) & (dr - dg > CHAR.get('tone_rg_min', 8)) & (D_a > 0.9)      # tone_rmin: 肌の影が、赤の少ない色のキャラ（build.py と同じ項目）
    old_a = L["40_neck"][1]
    oy_, ox_ = np.where(old_a > 0.5)
    lab_n, lab_ = cv2.connectedComponents(toneD.astype(np.uint8))
    ids_, cnt_ = np.unique(lab_[oy_, ox_][lab_[oy_, ox_] > 0], return_counts=True)
    K = lab_ == ids_[np.argmax(cnt_)]                       # 首の肌
    cloth = largest(cv2.morphologyEx((~toneD & (D_a > 0.5)).astype(np.uint8), cv2.MORPH_OPEN, ell(15)))
    # char.json の neck_clean: 首の輪郭線のうち、えりの裏（首の後ろに回るえり）と接している所は、服とつながった塊になるので「服」に入ってしまう。
    # すると、その線は体の絵に残り（動かない赤い線）、首のほうは、えりの手前で輪郭線が途切れる。首の肌のすぐ外の、線の色（赤茶）の画素は、首に入れる
    if CHAR.get("neck_clean"):
        nline_ = (cv2.dilate(K.astype(np.uint8), ell(int(CHAR.get("neck_grow", 15)))) > 0) & (D_a > 0.5) & (dr - db > 20) & (dr - dg > 20) & (dr > 90)
        print("neck_clean: 服から首へ移した、輪郭線の画素", int((cloth & nline_).sum()))
        cloth = cloth & ~nline_
    # 首の肌から、輪郭線のぶんだけ外へ広げて首にする。線の太い絵柄では、線の外側が体のレイヤーに細い筋で残り、
    # 首をかしげると、えりの中に動かない線が見える。char.json の neck_grow（既定 15）を大きくする
    ring_ = (cv2.dilate(K.astype(np.uint8), ell(int(CHAR.get("neck_grow", 15)))) > 0) & (D_a > 0.05)
    if CHAR.get("neck_line_lum"):
        # char.json の neck_line_lum: 広げた所へ入れるのは、首の輪郭線（この明るさより暗い画素）だけにする（書かなければ前と同じ）。
        # 輪郭線を黒で描く絵柄で、えり・ヘッドホンなどが首に接しているキャラ用（輪郭線が赤茶の絵柄は neck_clean）。
        #  (1) 「服」は、肌でない所を 15 画素で開いた、いちばん大きい塊。えりがリブ編みで、リブの影の線が肌に近い色だと、えりが影の線で
        #      細かく切れて、首に接した切れ端が服から外れ、首のレイヤーに入る（首をかしげると、えりの切れ端が首と一緒に動く）。
        #      → 明るい画素（えり）は、首に入れない
        #  (2) 輪郭線が、暗い色の服（首の後ろを回るバンド・えりの裏）と接している所は、線と服が 1 つの太い塊になって「服」に入り、
        #      線が体の絵に残る（首の輪郭線に切れ目ができ、首をかしげると、体に残った線の切れ端が見える）。
        #      → char.json の neck_line_black（黒の明るさの上限。書かなければ、しない）: 首の肌の「左右の隣」にある、これより暗い画素（黒い輪郭線）は、
        #        服から外して、首に入れる。こげ茶の服（明るさ 30 前後）は入れない値にする（線の芯は 0〜6。例 12）。
        #        左右の隣だけにするのは、首の下にある服のふちの線（服のもの）を、首へ取らないため
        lum_ = 0.114 * db + 0.587 * dg + 0.299 * dr
        dark_ = ring_ & (lum_ < float(CHAR["neck_line_lum"]))
        edge_ = (cv2.dilate(K.astype(np.uint8), ell(7)) > 0) & (D_a > 0.05)      # 肌と線の境目の、色のまじった画素
        if CHAR.get("neck_line_black"):
            gw_ = int(CHAR.get("neck_grow", 15))
            side_ = cv2.dilate(K.astype(np.uint8), np.ones((1, 2 * gw_ + 1), np.uint8)) > 0
            black_ = ring_ & side_ & (lum_ < float(CHAR["neck_line_black"]))
            cloth = cloth & ~black_
            print("neck_line_black: 服から外して首に入れた輪郭線の画素 %d" % int(black_.sum()))
        grown_ = ring_ & ~cloth & (K | dark_ | edge_)
        print("neck_line_lum: 首に入れた輪郭線の画素 %d" % int((dark_ & ~cloth & ~K).sum()))
    else:
        grown_ = ring_ & ~cloth
    neckm = fill_holes(grown_)
    neckm = largest(neckm)
    bodym = largest((D_a > 0.02) & ~neckm)
    # 襟の下へ少し塗り足す（列ごとに、首の下端の色を下へ延ばす）
    # char.json の neck_clean: 首と、塗り足した所の境目を消す。
    #   首の下の端（えりの線と接する所）の数画素は、えりの線とにじんだ色（明るい線）になっている。前は、下の端から 6 画素上の色を延ばし、
    #   塗り足した所だけを横にならしていたので、境目に明るい線と、色の段が残った。ふだんは えりに隠れているが、首をかしげると、えりの上に出てきて、
    #   首の下に、もう 1 枚 首があるように見える。→ 下の端から 14 画素上の色を、境目の帯ごと下へ延ばし、ならしは、境目から離れるほど強くする
    nk = D_rgb.copy()
    grow_ = np.zeros((Hh, Ww), bool)
    clean_ = bool(CHAR.get("neck_clean"))
    up_ = 14 if clean_ else 6
    deep_ = np.zeros((Hh, Ww), np.float32)                  # 延ばしはじめた行からの距離（neck_clean）
    skrun_ = np.zeros((Hh, Ww), bool)                       # 肌の色を延ばした所（neck_clean）
    okc_ = (toneD | nline_) if clean_ else None            # 延ばしてよい色（肌・首の輪郭線）。えりの黒い線・ボタンの色は、延ばさない
    for x in np.where(neckm.any(0))[0]:
        col = np.where(neckm[:, x])[0]
        b_ = col.max()
        s_ = max(b_ - up_, col.min())
        band_ok_ = clean_
        if clean_:
            # 下の端から 14 画素より上で、いちばん下にある画素。肌を先に探し、無い列（輪郭線の列）だけ、線の色を使う
            # （えりの切れ込みの中では、えりの黒い線と肌のまじった暗い画素が「線の色」に見える。それを延ばすと、切れ込みに暗い縦の筋が出る）
            s0_ = s_
            c0_ = int(col.min())
            sk_r = np.where(toneD[c0_:s0_ + 1, x])[0]
            ln_w = okc_[max(c0_, s0_ - 40):s0_ + 1, x]
            skin_s_ = True
            if len(sk_r) and s0_ - (c0_ + sk_r.max()) <= 40:
                s_ = c0_ + int(sk_r.max())                              # 肌
            elif ln_w.mean() >= 0.6:
                s_ = max(c0_, s0_ - 40) + int(np.where(ln_w)[0].max())  # 輪郭線の列（上から下まで、線の色が続いている）
                skin_s_ = False
            elif len(sk_r):
                s_ = c0_ + int(sk_r.max())                              # 切れ込みの底など（ボタンの色がまじった所）: その列の、いちばん下の肌から延ばす
            else:
                s_ = max(b_ - 6, c0_); band_ok_ = False                 # 見つからない列は、前と同じ
        nk[b_ + 1:b_ + 61, x] = D_rgb[s_, x]
        grow_[b_ + 1:b_ + 61, x] = True
        if band_ok_:
            nk[s_ + 1:b_ + 1, x] = D_rgb[s_, x]
            n_ = min(b_ + 61, Hh) - (s_ + 1)
            deep_[s_ + 1:s_ + 1 + n_, x] = np.arange(1, n_ + 1)
            if skin_s_:
                skrun_[s_ + 1:s_ + 1 + n_, x] = True
    grow_ &= bodym
    # 塗り足した所は、列ごとに色を延ばしただけなので縦すじになる。横にならす（襟に隠れる所だが、体が動くと少し見える）
    nb_ = cv2.GaussianBlur(nk * grow_[..., None], (0, 0), 14) / np.maximum(cv2.GaussianBlur(grow_.astype(np.float32), (0, 0), 14), 1e-3)[..., None]
    if clean_:
        w_ = np.clip((deep_ - up_) / 40.0, 0, 1)[..., None]
        nk = np.where(grow_[..., None], nk * (1 - w_) + nb_ * w_, nk)
        # 肌の色を延ばした所（境目の帯と、えりの切れ込みの中）も、となりの列と色が段になるので、延ばしはじめから離れるほど、肌どうしでならす（輪郭線の列は、ならさない）
        sr_ = skrun_ & (neckm | grow_)
        nb2_ = cv2.GaussianBlur(nk * sr_[..., None], (0, 0), 5) / np.maximum(cv2.GaussianBlur(sr_.astype(np.float32), (0, 0), 5), 1e-3)[..., None]
        w2_ = (np.clip(deep_ / 10.0, 0, 1) * sr_)[..., None]
        nk = nk * (1 - w2_) + nb2_ * w2_
    else:
        nk = np.where(grow_[..., None], nb_, nk)
    na_ = np.maximum(soft(neckm, 0.8) * D_a, soft(grow_, 1.0))
    # 首と、襟の下へ塗り足した部分の間に残る細い筋を埋める
    seam_ = (cv2.morphologyEx((neckm | grow_).astype(np.uint8), cv2.MORPH_CLOSE, ell(11)) > 0) & ~(cv2.erode((neckm | grow_).astype(np.uint8), ell(3)) > 0)
    nk = extend_fill(nk, (neckm | grow_) & ~seam_, seam_)
    na_ = np.maximum(na_, soft(cv2.morphologyEx((neckm | grow_).astype(np.uint8), cv2.MORPH_CLOSE, ell(11)) > 0, 0.8) * (cv2.dilate((na_ > 0.5).astype(np.uint8), ell(9)) > 0))
    # char.json の neck_clean: 首のふちの外に出る、明るい細い筋を消す。
    # 上の「筋を埋める」は、首の形の中を全部 不透明にするので、描かせた絵では半透明だった「輪郭線の外側のふち」まで不透明になる。
    # そこの色は、背景を抜いたあとの残り（明るい色）なので、輪郭線の外に、明るい筋が 1 本出る（首が二重に見える原因の 1 つ）。
    # ふち（描かせた絵が半透明の所）は、描かせた絵の不透明度に戻し、色は、すぐ内側の線の色にする。襟の下へ塗り足した所のそばは、そのまま
    if CHAR.get("neck_clean"):
        half_ = neckm & (D_a < 0.9) & ~(cv2.dilate(grow_.astype(np.uint8), ell(7)) > 0)
        na_ = np.where(half_, np.minimum(na_, D_a), na_)
        nk = extend_fill(nk, (neckm & (D_a >= 0.9)) | grow_, half_)
        print("neck_clean: 首のふちの半透明の画素", int(half_.sum()))
        # 輪郭線の色をそろえる。描かせた絵は、同じ 1 本の線でも、途中から明るい赤になることがある（えりのそばの数十画素）。
        # 行ごと・左右ごとに、線の芯（いちばん緑の少ない画素）の色を見て、基準（線の芯の色の中央値）より明るければ、線の濃さに比例して基準へ寄せる
        band_ = (neckm | grow_) & ~(cv2.erode((neckm | grow_).astype(np.uint8), ell(31)) > 0)      # ふちから 15 画素の帯
        lt_ = np.clip((170.0 - nk[..., 1]) / 130.0, 0, 1) * band_                                  # 線らしさ（緑: 肌 170 以上 → 0、線 40 → 1）
        lt_ = lt_ * ((nk[..., 2] - nk[..., 0] > 20) & (nk[..., 2] - nk[..., 1] > 20))              # 赤茶の線だけ（えりの黒い線とまじった画素は、入れない）
        cx_n = int(np.where(neckm.any(0))[0].mean())
        cores_ = []
        rows_ = np.where(band_.any(1))[0]
        for y in rows_:
            for sl in (slice(0, cx_n), slice(cx_n, Ww)):
                t_ = lt_[y, sl]
                if t_.max() > 0.6:
                    cores_.append((y, sl, nk[y, sl][int(np.argmax(t_))].copy()))
        if cores_:
            ref_ = np.median(np.array([c for _, _, c in cores_]), axis=0)
            nfix_ = 0
            for y, sl, c_ in cores_:
                if c_[2] > ref_[2] + 25:                                                       # 赤が、基準より明るい行
                    nk[y, sl] = np.clip(nk[y, sl] + lt_[y, sl][:, None] * (ref_ - c_)[None, :], 0, 255)
                    nfix_ += 1
            print("neck_clean: 輪郭線の色をそろえた行", nfix_, "基準の色(BGR)", ref_.round(0))
    NECK_MASK = neckm
    L["40_neck"] = (nk, na_)
    ba = soft(bodym, 0.8) * D_a
    inner_ = cv2.erode(bodym.astype(np.uint8), ell(5)) > 0
    ba[inner_] = D_a[inner_]
    L["41_body"] = cut_neck_slivers(D_rgb, ba, "体")
    print("neckdown: neck px", int(neckm.sum()), "body px", int(bodym.sum()))
# 「首だけ」を描かせた絵があれば、あごに隠れる側まで描いてあるそれを使う（NECK_ONLY）
if os.environ.get("NECK_ONLY") and not os.environ.get("NECKDOWN"):
    nk_rgb, nk_a = load(os.environ["NECK_ONLY"])
    nk_a[nk_a < 0.03] = 0
    L["40_neck"] = (nk_rgb, nk_a)
ear_rgb, ear_a = L["11_ears"]
# (名前, パス, 素材, 非表示)   下から上の順
spec = [
    ("後ろ髪2", "後ろ髪", L["back"], False),
    ("後ろ髪1R", "後ろ髪", L["tail_R"], False),
    ("後ろ髪1L", "後ろ髪", L["tail_L"], False),
    ("首", "上半身", L["40_neck"], False),
    ("シャツ", "上半身", L["41_body"], False),
    ("カーディガン影R", "カーディガン", None, False),
    ("カーディガン影L", "カーディガン", None, False),
    ("耳R", "頭/耳", (ear_rgb, ear_a * (xx < cxm)), False),
    ("耳L", "頭/耳", (ear_rgb, ear_a * (xx >= cxm)), False),
    ("輪郭ベース", "頭/顔/輪郭", L["10_head"], False),
    ("鼻", "頭/顔/鼻", L["12_nose"], False),
    ("口内", "頭/顔/口", L["mouth_in"], True),
    ("舌", "頭/顔/口", L["tongue"], True),
    ("下唇線", "頭/顔/口", L["14_mouth_line"], False),
    ("リップ", "頭/顔/口", L.get("17_lip"), False),
] + [("口コマ" + k_, "頭/顔/口", MOUTH_FRAMES[k_], False) for k_ in sorted(MOUTH_FRAMES)] + [("口キー_" + k_, "頭/顔/口", KEY_MOUTH_IMG[k_], True) for k_ in KEY_MOUTH_IMG]
for tom, mine in (("R", "L"), ("L", "R")):       # エンジンの R = 画面左 = こちらの _L
    p = "頭/顔/瞳" + tom
    spec += [
        ("白目" + tom, p, L["20_eye_white_" + mine], False),
        ("瞳ベース" + tom, p, L["21_iris_" + mine], False),
        ("ハイライト1" + tom, p, L.get("hl_" + mine), False),
        ("下まつげ" + tom, p, L["23_lash_lower_" + mine], bool(KEY_EYE_IMG)),
        ("二重" + tom, p, L["24_eyelid_crease_" + mine], bool(KEY_EYE_IMG)),
        ("アイライン線" + tom, p, L["22_lash_upper_" + mine], bool(KEY_EYE_IMG)),
    ]
    # キーの形の目（まつげの絵。エンジンが、今のまぶたの線へ変形して重ねる）。under は、下まつげ・目尻の線・二重の線
    # crease は、二重の線（半目のコマから取った 1 本。まつげの下に敷く）
    for k_ in [k2_ for k2_ in ("crease", "under", "corner") if k2_ in KEY_EYE_IMG] + [k2_ for k2_ in KEY_EYE_IMG if k2_ not in ("crease", "under", "corner")]:
        spec.append(("目キー_" + k_ + tom, p, KEY_EYE_IMG[k_][mine], k_ not in ("open", "crease", "under", "corner")))
    # 清書した「閉じた目」「笑って閉じた目」。エンジンが、目が閉じきる直前に、開いた目のパーツと入れ替える（無ければ、今までどおり上まつげを変形する）
    for k_ in sorted(EYE_FRAMES):
        if EYE_FRAMES[k_]:
            spec.append(("目コマ" + k_ + tom, p, EYE_FRAMES[k_][mine], False))
    if EYE_CLOSED:
        spec.append(("閉じ目" + tom, p, EYE_CLOSED[mine], False))
    if EYE_SMILE:
        spec.append(("笑い目" + tom, p, EYE_SMILE[mine], False))
spec += [
    ("眉毛R", "頭/顔/眉毛", L["13_brow_L"], False),
    ("眉毛L", "頭/顔/眉毛", L["13_brow_R"], False),
    ("前髪2", "頭/前髪", HAIR_BASE, False),               # 髪の下地（頭と一緒に動く）
    ("前髪6", "頭/前髪", SIDE_R, False),                  # 画面左の横髪（前髪より大きく揺れる）
    ("前髪7", "頭/前髪", SIDE_L, False),                  # 画面右の横髪
    ("前髪1", "頭/前髪", (fr_rgb, fr_a), False),          # 前髪と頭頂。途中で切ると継ぎ目が出るので切らない
]
# 帽子（頭頂より上へはみ出してよい。頭と一緒に動き、ふちだけ少し揺れる）と、髪飾り（頭について動く。曲げない）
for env_, nm_, path_ in (("HAT", "帽子", "頭/帽子"), ("ORNAMENT", "髪飾り", "頭/ピン留め")):
    if os.environ.get(env_):
        r_, a_ = load(os.environ[env_])
        a_[a_ < 0.03] = 0
        # 描かれた位置が、基準画像とずれたときの直し（char.json の hat_shift・ornament_shift。[x, y]、3 倍の絵での画素。書かなければ、しない = 前と同じ）。
        # 「基準と同じ場所に」と頼んでも、小さな飾りだけの絵は、ずれて描かれることがある（形と大きさは合っていて、位置だけ 40 画素以上 下、など）。
        # 基準画像の飾りと、描かせた絵の飾りの、同じ色の面の重心を、3 倍の絵で測って、その差を書く（描き直しを重ねない）
        sh_ = CHAR.get(env_.lower() + "_shift")
        if sh_:
            Mt = np.float32([[1, 0, sh_[0]], [0, 1, sh_[1]]])
            r_, a_ = cv2.warpAffine(r_, Mt, (Ww, Hh)), cv2.warpAffine(a_, Mt, (Ww, Hh))
        spec.append((nm_, path_, (r_, a_), False))
