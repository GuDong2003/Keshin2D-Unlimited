# -*- coding: utf-8 -*-
# build2.py の段階: レイヤーの絵を書き出す（髪飾りのピン分け・pin_eyes を含む）
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 2154〜2326 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）

layers, alpha_of = [], {}
PIN_PIECES = {}                          # ピンごとに分けた髪飾りの、付いている点（モデルの座標。pin_split）
PIN_EYES_META = []                       # ピンの飾りの目（pin_eyes）。エンジンの model.pinEyes.items
PIN_EYES_CFG = CHAR.get("pin_eyes") or None


def pin_eyes_split_(rp_, apc_):
    """ピンの飾り（白いうさぎ）の絵から、目（白い顔の中に離れてある、暗い小さな塊 2 つ）を取り出す。
    返す: (目を白で埋めた絵, (目の色, 目の不透明度), 目の中心 [(x, y), (x, y)]（絵の中の座標・左から）) か None"""
    lum_ = rp_ @ np.array([0.114, 0.587, 0.299], np.float32)
    dark_ = ((lum_ < 210) & (apc_ > 0.5)).astype(np.uint8)
    n_, lab_, st_, cen_ = cv2.connectedComponentsWithStats(dark_, connectivity=4)
    if n_ < 3:
        return None
    big_ = 1 + int(np.argmax(st_[1:, cv2.CC_STAT_AREA]))              # いちばん大きい塊 = 外の輪郭線
    h_, w_ = dark_.shape
    cands_ = []
    for j_ in range(1, n_):
        x_, y_, ww_, hh_, ar_ = st_[j_]
        if j_ == big_ or not (40 <= ar_ <= 1000) or x_ <= 1 or y_ <= 1 or x_ + ww_ >= w_ - 1 or y_ + hh_ >= h_ - 1:
            continue
        cands_.append((ar_, j_))
    if len(cands_) < 2:
        return None
    js_ = sorted([j for _, j in sorted(cands_, reverse=True)[:2]], key=lambda j: cen_[j][0])
    core_ = np.isin(lab_, js_).astype(np.uint8)
    dil_ = cv2.dilate(core_, ell(5)) > 0
    ring_ = (cv2.dilate(core_, ell(11)) > 0) & ~dil_ & (apc_ > 0.9)
    bg_ = np.median(rp_[ring_], axis=0) if ring_.any() else np.array([252, 252, 253], np.float32)
    dist_ = np.linalg.norm(rp_ - bg_[None, None, :], axis=-1)
    ea_ = (np.clip(dist_ / 120.0, 0, 1) * dil_).astype(np.float32)
    eb_ = np.clip((rp_ - bg_[None, None, :] * (1 - ea_[..., None])) / np.maximum(ea_[..., None], 0.05), 0, 255).astype(np.float32)
    fill_ = cv2.inpaint(np.clip(rp_, 0, 255).astype(np.uint8), dil_.astype(np.uint8), 5, cv2.INPAINT_TELEA).astype(np.float32)
    filled_ = np.where(dil_[..., None], fill_, rp_)
    return filled_, (eb_, ea_), [(float(cen_[j][0]), float(cen_[j][1])) for j in js_]


def imwrite_u_(path_, img_):
    """日本語のパスにも書く（cv2.imwrite は、Windows で日本語のパスに書けない）"""
    ok_, buf_ = cv2.imencode(".png", img_)
    if ok_:
        buf_.tofile(path_)
comp = np.zeros((OH + PADY, OW, 3), np.float32)
ca = np.zeros((OH + PADY, OW), np.float32)
for i, (name, path, src, hidden, *ex) in enumerate(spec):
    fn = "L%03d.png" % i
    opt = ex[0] if ex else {}
    OP, BL = opt.get("opacity", 1.0), opt.get("blend", "normal")
    if src is None:                      # エンジンが名前で探すので、透明の小さな画像を置く
        cv2.imwrite(os.path.join(out, "parts", fn), np.zeros((4, 4, 4), np.uint8))
        layers.append(dict(id=i, name=name, path=path, src=fn, x=1498, y=1000, w=4, h=4, opacity=OP,
                           blend=BL, clip=False, hidden=hidden))
        alpha_of[name] = (np.zeros((4, 4), np.float32), 1498, 1000)
        continue
    if isinstance(src, Sparse):
        r_, a_, x0, y0 = place_sparse(src)
        ys_, xs_ = np.where(a_ > 0.004)
        if len(ys_):
            cx0, cy0, cx1, cy1 = xs_.min(), ys_.min(), xs_.max() + 1, ys_.max() + 1
            # モデルの絵の範囲（左右 0〜OW、上は余白まで、下は YMAX）からはみ出す分は切る
            gx0, gy0 = max(x0 + cx0, 0), max(y0 + cy0, 0)
            gx1, gy1 = min(x0 + cx1, OW), min(y0 + cy1, YMAX + PADY)
            if gx1 > gx0 and gy1 > gy0:
                r_, a_ = r_[gy0 - y0:gy1 - y0, gx0 - x0:gx1 - x0], a_[gy0 - y0:gy1 - y0, gx0 - x0:gx1 - x0]
                cv2.imwrite(os.path.join(out, "parts", fn), rgba(r_, a_))
                layers.append(dict(id=i, name=name, path=path, src=fn, x=int(gx0), y=int(gy0) - PADY, w=int(gx1 - gx0), h=int(gy1 - gy0),
                                   opacity=OP, blend=BL, clip=False, hidden=hidden))
                alpha_of[name] = (a_, int(gx0), int(gy0) - PADY)
                aa = a_ * OP
                comp[gy0:gy1, gx0:gx1] = comp[gy0:gy1, gx0:gx1] * (1 - aa[..., None]) + r_ * aa[..., None]
                ca[gy0:gy1, gx0:gx1] = ca[gy0:gy1, gx0:gx1] + aa * (1 - ca[gy0:gy1, gx0:gx1])
                continue
        cv2.imwrite(os.path.join(out, "parts", fn), np.zeros((4, 4, 4), np.uint8))
        layers.append(dict(id=i, name=name, path=path, src=fn, x=1498, y=1000, w=4, h=4, opacity=OP, blend=BL, clip=False, hidden=hidden))
        alpha_of[name] = (np.zeros((4, 4), np.float32), 1498, 1000)
        continue
    rgb, a = place(*src)
    if name == LAYER_NAMES["pin"] and CHAR.get("pin_split"):
        # 髪飾りを、ピンごとの層に分ける（char.json の pin_split: true。書かなければ前と同じ 1 枚）。エンジンが、1 本ずつ、
        # 留めている房に付いた固い板として動かす（model.json の rigidPins）。1 枚のままだと、左右のピンが 1 つの基準点で動き、髪とずれた
        m_ = cv2.dilate((a > 0.25).astype(np.uint8), ell(7))
        n_, lab_, st_, _ = cv2.connectedComponentsWithStats(m_, connectivity=8)
        k_ = 0
        for j_ in sorted(range(1, n_), key=lambda j: (st_[j, cv2.CC_STAT_LEFT], st_[j, cv2.CC_STAT_TOP])):
            if st_[j_, cv2.CC_STAT_AREA] < 200:
                continue
            ap_ = a * (lab_ == j_)
            ys_, xs_ = np.where(ap_ > 0.004)
            x0, y0 = max(0, xs_.min() - 2), max(0, ys_.min() - 2)
            x1, y1 = min(OW, xs_.max() + 3), min(YMAX + PADY, ys_.max() + 3)
            k_ += 1
            nm_, fn_ = "髪飾り%d" % k_, "L%03d_%d.png" % (i, k_)
            pe_res_ = None
            if PIN_EYES_CFG and nm_ in (PIN_EYES_CFG.get("pins") or []):
                # char.json の pin_eyes（書かなければ、しない = 前と同じ）: ピンの飾りの目を、別のレイヤー（<名前>目）に分け、ピンの目の所は白で埋める。
                # エンジンが、目だけを動かす（きょろきょろ・まばたき。model.pinEyes）
                pe_res_ = pin_eyes_split_(rgb[y0:y1, x0:x1].astype(np.float32), ap_[y0:y1, x0:x1])
                if pe_res_ is None:
                    print("pin_eyes: %s の目が見つかりません" % nm_)
            if pe_res_ is not None:
                org_ = rgb[y0:y1, x0:x1].copy()
                prgb_, (eb_, ea_), ecs_ = pe_res_
                rgb = rgb.copy(); rgb[y0:y1, x0:x1] = np.where((ap_[y0:y1, x0:x1] > 0)[..., None], prgb_, rgb[y0:y1, x0:x1])
            cv2.imwrite(os.path.join(out, "parts", fn_), rgba(rgb[y0:y1, x0:x1], ap_[y0:y1, x0:x1]))
            layers.append(dict(id=10000 + i * 20 + k_, name=nm_, path=path, src=fn_, x=int(x0), y=int(y0) - PADY, w=int(x1 - x0), h=int(y1 - y0),
                               opacity=OP, blend=BL, clip=False, hidden=hidden))
            alpha_of[nm_] = (ap_[y0:y1, x0:x1], int(x0), int(y0) - PADY)
            PIN_PIECES[nm_] = [round((x0 + x1) / 2.0, 1), round((y0 + y1) / 2.0 - PADY, 1)]   # 付いている点 = ピンのまん中
            if not hidden:
                comp = comp * (1 - ap_[..., None]) + rgb * ap_[..., None]
                ca = ca + ap_ * (1 - ca)
            if pe_res_ is not None:
                ys2_, xs2_ = np.where(ea_ > 0.004)
                ex0_, ey0_ = max(0, xs2_.min() - 2), max(0, ys2_.min() - 2)
                ex1_, ey1_ = min(ea_.shape[1], xs2_.max() + 3), min(ea_.shape[0], ys2_.max() + 3)
                efn_ = "L%03d_%d_eye.png" % (i, k_)
                cv2.imwrite(os.path.join(out, "parts", efn_), rgba(eb_[ey0_:ey1_, ex0_:ex1_], ea_[ey0_:ey1_, ex0_:ex1_]))
                layers.append(dict(id=10500 + i * 20 + k_, name=nm_ + "目", path=path, src=efn_, x=int(x0 + ex0_), y=int(y0 + ey0_) - PADY,
                                   w=int(ex1_ - ex0_), h=int(ey1_ - ey0_), opacity=OP, blend=BL, clip=False, hidden=hidden))
                alpha_of[nm_ + "目"] = (ea_[ey0_:ey1_, ex0_:ex1_], int(x0 + ex0_), int(y0 + ey0_) - PADY)
                if not hidden:
                    fa_ = np.zeros_like(ca); fa_[y0:y1, x0:x1] = ea_
                    fc_ = np.zeros_like(comp); fc_[y0:y1, x0:x1] = eb_
                    comp = comp * (1 - fa_[..., None]) + fc_ * fa_[..., None]; ca = ca + fa_ * (1 - ca)
                (cx0_, cy0_), (cx1_, cy1_) = ecs_
                PIN_EYES_META.append({"layer": nm_ + "目", "pin": nm_, "center": [round(x0 + (cx0_ + cx1_) / 2, 1), round(y0 - PADY + (cy0_ + cy1_) / 2, 1)],
                                      "tilt": round(float(np.arctan2(cy1_ - cy0_, cx1_ - cx0_)), 4), "halfGap": round(float(np.hypot(cx1_ - cx0_, cy1_ - cy0_)) / 2, 1)})
                print("pin_eyes: %s 目の中心 %s 傾き %.1f° 間 %.1f" % (nm_, PIN_EYES_META[-1]["center"], np.degrees(PIN_EYES_META[-1]["tilt"]), 2 * PIN_EYES_META[-1]["halfGap"]))
                if os.environ.get("EXTRAS_DIR"):
                    # 確認の絵: もとの絵｜目を白で埋めた絵｜目を横へずらした絵（+12, −5）｜まばたき（目ごとに、縦 0.2 倍・横 1.15 倍）
                    apc2_ = ap_[y0:y1, x0:x1][..., None]
                    hh2_, ww2_ = ea_.shape

                    def on_(c_):
                        return c_ * apc2_ + 128 * (1 - apc2_)

                    def over_(base_, M_, am_=None):
                        a2_ = cv2.warpAffine(ea_ if am_ is None else ea_ * am_, M_, (ww2_, hh2_)); c2_ = cv2.warpAffine(eb_, M_, (ww2_, hh2_))
                        return base_ * (1 - a2_[..., None]) + c2_ * a2_[..., None]
                    look_ = over_(prgb_, np.float32([[1, 0, 12], [0, 1, -5]]))
                    lm_ = np.zeros_like(ea_); lm_[:, :int((cx0_ + cx1_) / 2)] = 1
                    blk_ = prgb_.copy()
                    for (cx_, cy_), am_ in (((cx0_, cy0_), lm_), ((cx1_, cy1_), 1 - lm_)):
                        blk_ = over_(blk_, np.float32([[1.15, 0, cx_ * (1 - 1.15)], [0, 0.2, cy_ * (1 - 0.2)]]), am_)
                    gap_ = np.full((hh2_, 6, 3), 255.0)
                    row_ = np.hstack([on_(org_), gap_, on_(prgb_), gap_, on_(look_), gap_, on_(blk_)])
                    os.makedirs(os.path.join(os.environ["EXTRAS_DIR"], "_check"), exist_ok=True)
                    imwrite_u_(os.path.join(os.environ["EXTRAS_DIR"], "_check", "pin_eyes_%s.png" % nm_),
                               cv2.resize(np.clip(row_, 0, 255).astype(np.uint8), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
        print("pin_split: 髪飾りを %d 本に分けた" % k_)
        continue
    ys_, xs_ = np.where(a > 0.004)
    if not len(ys_):
        cv2.imwrite(os.path.join(out, "parts", fn), np.zeros((4, 4, 4), np.uint8))
        layers.append(dict(id=i, name=name, path=path, src=fn, x=1498, y=1000, w=4, h=4, opacity=OP,
                           blend=BL, clip=False, hidden=hidden))
        alpha_of[name] = (np.zeros((4, 4), np.float32), 1498, 1000)
        continue
    x0, y0 = max(0, xs_.min() - 2), max(0, ys_.min() - 2)
    x1, y1 = min(OW, xs_.max() + 3), min(YMAX + PADY, ys_.max() + 3)
    cv2.imwrite(os.path.join(out, "parts", fn), rgba(rgb[y0:y1, x0:x1], a[y0:y1, x0:x1]))
    layers.append(dict(id=i, name=name, path=path, src=fn, x=int(x0), y=int(y0) - PADY, w=int(x1 - x0), h=int(y1 - y0),
                       opacity=OP, blend=BL, clip=False, hidden=hidden))
    alpha_of[name] = (a[y0:y1, x0:x1], int(x0), int(y0) - PADY)
    if not hidden and BL == "normal":
        aa = a * OP
        if name.startswith("瞳ベース"):
            aa = a * place(*L["20_eye_white_" + ("L" if name.endswith("R") else "R")])[1]
        comp = comp * (1 - aa[..., None]) + rgb * aa[..., None]
        ca = ca + aa * (1 - ca)
cv2.imwrite(os.path.join(out, "_composite.png"), rgba(comp, ca))
