# -*- coding: utf-8 -*-
# build2.py の段階: 目のパーツの差し替え（大きく清書させた絵・閉じた目・笑った目）
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 81〜284 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）

# ---------- 目のパーツを「大きく清書させた絵」に差し替える（EYE_FRAME・IRIS_BASE）
# 髪なしの絵から色で切り抜いた目のパーツは、上まつげの下端がギザつき、瞳のふちが角ばり、まつげに隠れた側の瞳は作り物の模様になる。
# 片目を大きく描かせた絵（瞳なしの目の枠／瞳だけ）を、切り抜きで分かった左右の目の位置と大きさへ合わせて置く。
# 切り抜いたパーツは、位置と大きさを知るためだけに使う。
def _place(pm, nw, nh, px0, py0):
    """乗算済み BGRA（float）を nw×nh に縮めて、全体のキャンバスの (px0, py0) に置く。色と不透明度を返す"""
    pm = cv2.resize(pm, (max(1, nw), max(1, nh)), interpolation=cv2.INTER_AREA)
    full = np.zeros((Hh, Ww, 4), np.float32)
    x0, y0 = max(0, px0), max(0, py0)
    x1, y1 = min(Ww, px0 + nw), min(Hh, py0 + nh)
    full[y0:y1, x0:x1] = pm[y0 - py0:y1 - py0, x0 - px0:x1 - px0]
    fa = full[..., 3] / 255
    return np.where(fa[..., None] > 1e-3, full[..., :3] / np.maximum(fa[..., None], 1e-3), 0), fa


def _premult(rgb, a):
    return np.dstack([rgb * a[..., None], a * 255]).astype(np.float32)


def _bbox(m):
    ys_, xs_ = np.where(m)
    return xs_.min(), xs_.max() + 1, ys_.min(), ys_.max() + 1


def split_eye_frame(path):
    """瞳なしの目の枠を、白目・上まつげ（二重の線を含む）・下まつげに分ける。大きい絵のまま返す"""
    im = imread_rgba(path)
    if im is None or im.ndim != 3 or im.shape[2] != 4:
        raise SystemExit("目の枠の絵が読めないか、透過ではありません: " + path)
    a = im[..., 3].astype(np.float32) / 255
    rgb = im[..., :3].astype(np.float32)
    h_, w_ = a.shape
    _, S_, V_ = hsv_of(im[..., :3])
    cf = CHAR.get("eye_frame", {})
    k = max(3, int(round(w_ / 170)) | 1)                     # 絵の大きさに合わせた、ならしの幅
    W = (a > 0.5) & (V_ > cf.get("white_vmin", 0.55)) & (S_ < cf.get("white_smax", 0.30))
    W = largest(cv2.morphologyEx(W.astype(np.uint8), cv2.MORPH_OPEN, ell(k)))
    W = fill_holes(cv2.morphologyEx(W.astype(np.uint8), cv2.MORPH_CLOSE, ell(2 * k + 1)))
    Ws = soft(W, 1.0)
    line_a = a * (1 - Ws)
    # 線の色: 白目との境目の画素は白と混ざっているので、線の芯の色で塗り直す（瞳の上に薄い白いふちが出ないように）
    core = (line_a > 0.97) & ~(cv2.dilate(W.astype(np.uint8), ell(k)) > 0)
    line_rgb = extend_fill(rgb, core, line_a > 0.02)
    # 上と下: 白目の、その列での上下のまん中より上を上まつげ、下を下まつげにする（目頭・目尻の外は、端の列の高さで分ける）
    cols = np.where(W.any(0))[0]
    mid = np.zeros(w_, np.float32)
    for x in cols:
        r = np.where(W[:, x])[0]
        mid[x] = (r.min() + r.max()) / 2.0
    mid[:cols.min()] = mid[cols.min()]
    mid[cols.max() + 1:] = mid[cols.max()]
    mid = cv2.GaussianBlur(mid.reshape(1, -1), (0, 0), k).ravel()
    up = np.clip((mid[None, :] - np.arange(h_, dtype=np.float32)[:, None]) / 4.0 + 0.5, 0, 1)
    # 目尻のはねなど、太い線が上下の境目をまたぐキャラは、境目で 2 枚とも半透明になり、肌が細い線になって透ける。
    # eye_frame.seam_overlap（大きい絵での画素数）だけ、下まつげを上へ重ねて、境目を不透明にする（既定 0 は今までどおり）
    ov_ = float(cf.get("seam_overlap", 0))
    up_lo = np.clip((mid[None, :] - ov_ - np.arange(h_, dtype=np.float32)[:, None]) / 4.0 + 0.5, 0, 1) if ov_ else up
    up_a, lo_a = line_a * up, line_a * (1 - up_lo)
    # 白目のふちに沿って残る、ごく薄い筋を落とす（線として太さのある所と、そのすぐそばだけ残す）
    def _solid(a_):
        keep = cv2.dilate(cv2.morphologyEx((a_ > 0.5).astype(np.uint8), cv2.MORPH_OPEN, ell(3)), ell(2 * k + 1)) > 0
        return a_ * keep
    up_a, lo_a = _solid(up_a), _solid(lo_a)
    # 白目は、上まつげの下へ少しもぐらせる（まつげと白目が別々に動いたとき、すき間から肌や瞳のふちが見えないように）
    thick = cv2.erode((up_a > 0.9).astype(np.uint8), ell(3)) > 0
    Wx = W | ((cv2.dilate(W.astype(np.uint8), ell(4 * k + 1)) > 0) & thick)
    Wx = (cv2.morphologyEx(Wx.astype(np.uint8), cv2.MORPH_CLOSE, ell(2 * k + 1)) > 0) & (a > 0.5)     # 白目と、もぐらせた部分の間のすき間を埋める
    w_rgb = extend_fill(rgb, cv2.erode(W.astype(np.uint8), ell(k)) > 0, Wx)
    return dict(W=W, white=(w_rgb, np.maximum(soft(Wx, 1.0) * (Wx | W), Ws * a)), upper=(line_rgb, up_a), lower=(line_rgb, lo_a))


CLEAN_EYES = bool(os.environ.get("EYE_FRAME"))
if CLEAN_EYES:
    fr_ = split_eye_frame(os.environ["EYE_FRAME"])
    gx0, gx1, gy0, gy1 = _bbox(fr_["W"])
    fh_, fw_ = fr_["W"].shape
    # 切り抜いた白目から使うのは「左右の端」と「下の端」だけ（上の端は、まつげの下へ塗り足してあって当てにならない）。
    # 縦横は同じ倍率にし、左右の目で同じ大きさにする（倍率は左右の平均）
    tb_ = {s_: _bbox(L["20_eye_white_" + s_][1] > 0.5) for s_ in "LR"}
    sc_ = float(np.mean([(tb_[s_][1] - tb_[s_][0]) / float(gx1 - gx0) for s_ in "LR"])) * CHAR.get("eye_frame", {}).get("scale", 1.0)
    nw_, nh_ = int(round(fw_ * sc_)), int(round(fh_ * sc_))
    for s_ in "LR":
        tx0, tx1, ty0, ty1 = tb_[s_]
        tcx = (tx0 + tx1) / 2.0
        for key_, nm_ in (("white", "20_eye_white_"), ("upper", "22_lash_upper_"), ("lower", "23_lash_lower_")):
            r_, a_ = fr_[key_]
            pm_ = _premult(r_, a_)
            gcx = (gx0 + gx1) / 2.0
            if s_ == "R":                                              # 描かせたのは画面左の目。画面右の目は左右を返して使う
                pm_ = pm_[:, ::-1]
                gcx = fw_ - gcx
            L[nm_ + s_] = _place(pm_, nw_, nh_, int(round(tcx - gcx * sc_)), int(round(ty1 - gy1 * sc_)))
        L["24_eyelid_crease_" + s_] = (np.zeros((Hh, Ww, 3), np.float32), np.zeros((Hh, Ww), np.float32))   # 二重の線は上まつげに含める
        print("eye frame %s scale %.3f" % (s_, sc_))
# ---------- 自動の合わせ（char.json の auto_calib。書かなければ、しない = 前と同じ）
# 基準画像の目（目の枠の絵 31・瞳の記録）と、描かせたシート（目・口）を測って、手で書いていた値を決める。
# char.json に、その項目を自分で書いてあれば、書いた値を使う（自動で上書きしない）。auto_calib: true で全部、{"eye_dy": false, ...} で、その項目だけ切る。
# 項目: eye_dy（目の高さ key_eye_dy）・eye_rest（ふだんの目の開き key_eye_rest）・closed（閉じた目・細めた目の目頭 key_eye_adjust の dx）・
#       mouth（口のキーの大きさ key_mouth_scale）・crease（二重の線の動く割合 keyEyeCreaseFollow）。決めた値は model_out.log と _check/auto_calib.json
try:
    RAW_CHAR = json.load(open(os.environ["CHARCFG"], encoding="utf-8"))
except Exception:
    RAW_CHAR = {}
AUTO_LOG = {}


def auto_on_(item_):
    a_ = CHAR.get("auto_calib")
    if not a_:
        return False
    return a_.get(item_, True) is not False if isinstance(a_, dict) else True


def key_eye_open3_():
    """目のシートの開いた目の線を、3 倍の絵の座標にする関数と、画面左の目の瞳の中心。キーが無ければ None（s21_keyshape.py と同じ置き方）"""
    kd_ = os.environ.get("KEY_DIR", "")
    jp_ = os.path.join(kd_, "eye.json")
    mp_ = os.path.join(pdir, "manifest.json")
    if not kd_ or not os.path.isfile(jp_) or not os.path.isfile(mp_):
        return None
    ke_ = json.load(open(jp_))
    if "open" not in ke_.get("keys", {}):
        return None
    e_ = json.load(open(mp_, encoding="utf-8"))["notes"]["eye_L"]
    cxL_, cyL_ = e_["box"][0] + e_["iris_circle_in_box"][0], e_["box"][1] + e_["iris_circle_in_box"][1]
    kb_ = ke_["box"]; kcw_, kch_ = ke_["canvas"]
    sxk_, syk_ = (kb_[2] - kb_[0]) / float(kcw_), (kb_[3] - kb_[1]) / float(kch_)
    ksc_ = CHAR.get("key_eye_scale", 1.0)
    ksx_, ksy_ = (float(ksc_[0]), float(ksc_[1])) if isinstance(ksc_, list) else (float(ksc_), float(ksc_))
    adj_ = (CHAR.get("key_eye_adjust") or {}).get("open") or {}
    ksx_, ksy_ = ksx_ * float(adj_.get("sx", 1.0)), ksy_ * float(adj_.get("sy", 1.0))
    adx_, ady_ = float(adj_.get("dx", 0.0)), float(adj_.get("dy", 0.0))
    ko_ = ke_["keys"]["open"]
    xs_ = np.arange(ko_["xa"], ko_["xb"] + 1, dtype=np.float32)
    def at_(name_, x3_):
        """3 倍の絵の列 x3_ での、線 name_（"T"・"B"・"L"）の高さ（3 倍の絵。key_eye_dy は入れない）"""
        kx_ = ((np.asarray(x3_, np.float32) - adx_ - cxL_) / ksx_ + cxL_ - kb_[0]) / sxk_ - 0.5
        v_ = np.interp(kx_, xs_, np.asarray(ko_[name_], np.float32))
        return cyL_ + (kb_[1] + v_ * syk_ - cyL_) * ksy_ + ady_
    return at_, cxL_, cyL_


def auto_eye_calib_():
    """auto_calib の eye_dy・eye_rest: シートの開いた目と、目の枠の絵（31）の白目を、まん中の 5 割の列で比べる（PY calib と同じ測り方）"""
    if not CHAR.get("auto_calib") or not CLEAN_EYES or "20_eye_white_L" not in L:
        return
    r_ = key_eye_open3_()
    if r_ is None:
        return
    at_, cxL_, cyL_ = r_
    wa_ = L["20_eye_white_L"][1] > 0.5
    cols_ = np.where(wa_.any(0))[0]
    q_ = len(cols_) // 4
    cols_ = cols_[q_:len(cols_) - q_]
    wU_ = np.array([np.where(wa_[:, c])[0].min() for c in cols_], np.float32)
    wL_ = np.array([np.where(wa_[:, c])[0].max() + 1 for c in cols_], np.float32)
    kB_, kL_ = at_("B", cols_), at_("L", cols_)
    kdy0_ = float(CHAR.get("key_eye_dy", 0))
    dB_ = float(np.mean(kL_ + kdy0_ - wL_))
    oh_, fh_ = float(np.mean(kL_ - kB_)), float(np.mean(wL_ - wU_))
    print("auto_calib: 目のシートの開いた目 − 目の枠の絵（3 倍の絵）: 下まぶた %+.1f、開き %.1f / %.1f（%.2f 倍）" % (dB_, oh_, fh_, oh_ / max(fh_, 1)))
    if auto_on_("eye_dy") and "key_eye_dy" not in RAW_CHAR and abs(dB_) >= 3:
        v_ = int(round(max(-35.0, min(35.0, kdy0_ - dB_))))
        CHAR["key_eye_dy"] = v_; AUTO_LOG["key_eye_dy"] = v_
        print("auto_calib: key_eye_dy = %d（下まぶたを、目の枠の絵の高さに合わせる）" % v_)
    if auto_on_("eye_rest") and "key_eye_rest" not in RAW_CHAR and oh_ / max(fh_, 1) > 1.07:
        v_ = round(max(0.8, min(0.96, fh_ / oh_)), 2)
        CHAR["key_eye_rest"] = v_; AUTO_LOG["key_eye_rest"] = v_
        print("auto_calib: key_eye_rest = %.2f（シートの開いた目が、%.2f 倍 見開いている）" % (v_, oh_ / fh_))


auto_eye_calib_()


def iris_fit_lid_(circ_, nw0_, nh0_):
    """瞳を、目のシートの開いた目の、上まぶた（帯の下のふち B）と下まぶた（L）に、くっつける大きさと高さ（3 倍の絵の画素）。
    char.json の iris_fit_lid（"format": 2 の初期値 {"top_overlap": 4, "bot_overlap": 4, "max_aspect": 1.18, "min_scale": 1.0}。null で、しない）。
    瞳の大きさと高さは、目の枠の絵（31）から決めていたので、実際に描く目のシートのまぶたとずれ、瞳の下に白目のすき間が出た（akuma: 6〜9 画素）。
    瞳を置く前に決めるので、表情の瞳（ハート・キラキラ…）と瞳の光も、同じ大きさ・高さになる。
    char.json に iris_scale か iris_dy を自分で書いたキャラ（usagi）は、iris_fit_lid も書かない限り、しない（前と同じ）。返す: None か {"nw", "nh", "cy": {"L", "R"}}"""
    opt_ = CHAR.get("iris_fit_lid")
    if not opt_:
        return None
    try:
        raw_ = json.load(open(os.environ["CHARCFG"], encoding="utf-8"))
    except Exception:
        raw_ = {}
    if ("iris_scale" in raw_ or "iris_dy" in raw_) and "iris_fit_lid" not in raw_:
        print("iris_fit_lid: しない（char.json に iris_scale・iris_dy が書いてある）")
        return None
    opt_ = opt_ if isinstance(opt_, dict) else {}
    kd_ = os.environ.get("KEY_DIR", "")
    jp_ = os.path.join(kd_, "eye.json")
    if not kd_ or not os.path.isfile(jp_):
        return None
    ke_ = json.load(open(jp_))
    if "open" not in ke_.get("keys", {}):
        return None
    kb_ = ke_["box"]; kcw_, kch_ = ke_["canvas"]
    sxk_, syk_ = (kb_[2] - kb_[0]) / float(kcw_), (kb_[3] - kb_[1]) / float(kch_)
    ksc_ = CHAR.get("key_eye_scale", 1.0)
    ksx_, ksy_ = (float(ksc_[0]), float(ksc_[1])) if isinstance(ksc_, list) else (float(ksc_), float(ksc_))
    adj_ = (CHAR.get("key_eye_adjust") or {}).get("open") or {}
    ksx_, ksy_ = ksx_ * float(adj_.get("sx", 1.0)), ksy_ * float(adj_.get("sy", 1.0))
    kdy_ = int(round(float(CHAR.get("key_eye_dy", 0)))) + float(adj_.get("dy", 0.0))
    ko_ = ke_["keys"]["open"]
    cxL_, cyL_ = circ_["L"][0], circ_["L"][1]
    # 瞳の中心の列（画面左の目。キーの絵は、瞳の中心を軸に縮めて置く: s21_keyshape.py と同じ）
    kx_ = ((cxL_ - float(adj_.get("dx", 0.0)) - cxL_) / ksx_ + cxL_ - kb_[0]) / sxk_ - 0.5
    xs_ = np.arange(ko_["xa"], ko_["xb"] + 1, dtype=np.float32)
    toy_ = lambda v: cyL_ + (kb_[1] + float(np.interp(kx_, xs_, np.asarray(v, np.float32))) * syk_ - cyL_) * ksy_ + kdy_
    Bo_, Lo_ = toy_(ko_["B"]), toy_(ko_["L"])
    rest_ = CHAR.get("key_eye_rest")
    if rest_ is not None and float(rest_) < 1:
        Bo_ = Lo_ - float(rest_) * (Lo_ - Bo_)              # ふだんの目の開き（おおよそ。開きを rest 倍に）
    tov_, bov_ = float(opt_.get("top_overlap", 4)), float(opt_.get("bot_overlap", 4))
    if opt_.get("mode") == "match_base" and CLEAN_EYES and "22_lash_upper_L" in L and "20_eye_white_L" in L:
        # mode "match_base": 瞳が、まぶたにどれだけ隠れるかを、基準画像の目（瞳の記録の円と、目の枠の絵の上まつげの下のふち・白目の下のふち）と同じにする
        #（三白眼・小さい瞳・上が大きく隠れる絵柄。書かなければ "touch_lids" = 上下のまぶたに top_overlap・bot_overlap だけかける）
        c_ = int(round(cxL_)); rad_ = float(circ_["L"][2])
        ua_ = np.where(L["22_lash_upper_L"][1][:, c_] > 0.5)[0]; wa_ = np.where(L["20_eye_white_L"][1][:, c_] > 0.5)[0]
        if len(ua_) and len(wa_):
            tov_ = max(-30.0, min(60.0, float(ua_.max() + 1) - (cyL_ - rad_)))
            bov_ = max(-30.0, min(60.0, (cyL_ + rad_) - float(wa_.max() + 1)))
            print("iris_fit_lid: match_base（基準画像の瞳は、上まぶたに %.1f・下まぶたに %.1f かかる）" % (tov_, bov_))
    top_ = Bo_ - tov_; bot_ = Lo_ + bov_
    th_ = bot_ - top_
    nh_ = int(round(max(nh0_ * float(opt_.get("min_scale", 1.0)), th_)))
    nw_ = int(round(max(nw0_, nh_ / float(opt_.get("max_aspect", 1.18)))))
    cy_ = (top_ + bot_) / 2.0
    out_ = {"nw": nw_, "nh": nh_, "cy": {"L": cy_, "R": cy_ + (circ_["R"][1] - cyL_)}}
    print("iris_fit_lid: 上まぶた B %.1f・下まぶた L %.1f（3 倍の絵）→ 瞳 %.1f〜%.1f、大きさ %dx%d → %dx%d（縦横 %.2f）"
          % (Bo_, Lo_, cy_ - nh_ / 2.0, cy_ + nh_ / 2.0, nw0_, nh0_, nw_, nh_, nh_ / float(nw_)))
    return out_


if os.environ.get("IRIS_BASE"):
    v_ = imread_rgba(os.environ["IRIS_BASE"])
    if v_ is None or v_.ndim != 3 or v_.shape[2] != 4:
        raise SystemExit("瞳の絵が読めないか、透過ではありません: " + os.environ["IRIS_BASE"])
    bx0, bx1, by0, by1 = _bbox(v_[..., 3] > 127)
    v_ = v_[by0:by1, bx0:bx1].astype(np.float32)
    pmv = _premult(v_[..., :3], v_[..., 3] / 255)
    # 元の絵の瞳は、上をまつげに、下を下まぶたに隠された大きな円。切り抜きのとき、見えているふちに当てはめた円
    # （face/manifest.json の iris_circle_in_box）の中心と半径に合わせて置く。左右で同じ大きさにする（半径は左右の平均）
    man_ = json.load(open(os.path.join(pdir, "manifest.json"), encoding="utf-8")) if os.path.isfile(os.path.join(pdir, "manifest.json")) else {}
    man_ = man_.get("notes", man_)
    circ_ = {}
    for s_ in "LR":
        e_ = man_.get("eye_" + s_)
        if e_:
            cx_, cy_, r_ = e_["iris_circle_in_box"]; bx_ = e_["box"]
            circ_[s_] = ((bx_[2] - cx_) if s_ == "R" else (bx_[0] + cx_), bx_[1] + cy_, r_)   # 画面右の目は、左右を返した絵で測ってある
        else:                                         # 記録が無いとき: 切り抜いた瞳の幅と、いちばん幅の広い行
            tx0, tx1, ty0, ty1 = _bbox(L["21_iris_" + s_][1] > 0.5)
            circ_[s_] = ((tx0 + tx1) / 2.0, ty0 + int(np.argmax((L["21_iris_" + s_][1][ty0:ty1] > 0.5).sum(1))), (tx1 - tx0) / 2.0)
    # char.json の iris_scale: 数 1 つなら、縦横とも同じ倍率（前と同じ）。[横, 縦] なら、横と縦を別々の倍率にする
    # （清書した瞳が丸く、基準画像の瞳が縦長の楕円で、上がまつげ・下が下まぶたに隠れる絵柄。usagi）
    isc_ = CHAR.get("iris_scale", 1.0)
    isx_, isy_ = (float(isc_[0]), float(isc_[1])) if isinstance(isc_, (list, tuple)) else (1.0, 1.0)
    sc_ = 2 * float(np.mean([circ_[s_][2] for s_ in "LR"])) * (1.0 if isinstance(isc_, (list, tuple)) else isc_) / float(v_.shape[1])
    nw_, nh_ = int(round(v_.shape[1] * sc_ * isx_)), int(round(v_.shape[0] * sc_ * isy_))
    fit_ = iris_fit_lid_(circ_, nw_, nh_)
    if fit_:
        nw_, nh_ = fit_["nw"], fit_["nh"]
    for s_ in "LR":
        cyi = circ_[s_][1]
        if CLEAN_EYES:
            # 高さは、目の開いている範囲（上まつげの下端〜下まぶた）のまん中に瞳の中心を置く。
            # 当てはめた円の中心は、見えているふちが左右の弧だけなので上下にずれやすい（クラゲちゃんでは、瞳孔より 0.22 半径ぶん上になった）
            col_ = np.where(L["20_eye_white_" + s_][1][:, int(round(circ_[s_][0]))] > 0.5)[0]
            if len(col_):
                cyi = (col_.min() + col_.max()) / 2.0 + 3
        cyi += CHAR.get("iris_dy", 0)
        if fit_:
            cyi = fit_["cy"][s_]
        circ_[s_] = (circ_[s_][0], cyi, circ_[s_][2])
        # char.json の iris_mirror: 画面右の瞳は、左右を返した絵にする（書かなければ、左右とも同じ向き = 前と同じ）。
        # 瞳孔や光が、瞳のまん中から鼻の側へ寄っている絵柄（左右の瞳が、鏡写し）で使う。同じ向きのままだと、画面右の目だけ、外を見ているように見える。
        # 光が、左右の瞳で同じ側（光源の側）にある絵柄では、使わない
        pm_ = pmv[:, ::-1] if (s_ == "R" and CHAR.get("iris_mirror")) else pmv
        L["21_iris_" + s_] = _place(pm_, nw_, nh_, int(round(circ_[s_][0] - nw_ / 2.0)), int(round(cyi - nh_ / 2.0)))
    print("iris scale %.3f size %dx%d centers" % (sc_, nw_, nh_), [tuple(round(float(t), 1) for t in circ_[s_]) for s_ in "LR"])
    if CHAR.get("iris_hl_split"):
        # char.json の iris_hl_split: true で、瞳の光（白に近い、色味の少ない所）を、瞳の絵から取り出して「ハイライト1」のレイヤーにする
        # （書かなければ、光は瞳の絵の中のまま = 前と同じ）。エンジンは、model.json の hlFollow で、光を、下りてきた上まぶたの下へ押し下げる。
        # 光が瞳の上の端に描かれた絵柄では、にこ（笑って細めた目）・ウインクで、光がまぶたに隠れて、目が怖く見えた（usagi）
        hs_ = CHAR["iris_hl_split"] if isinstance(CHAR["iris_hl_split"], dict) else {}
        lum_min_, sat_max_ = float(hs_.get("lum", 225)), float(hs_.get("sat", 0.2))
        for s_ in "LR":
            irgb_, ia_ = L["21_iris_" + s_]
            mx_, mn_ = irgb_.max(2), irgb_.min(2)
            lum_ = irgb_ @ np.array([0.299, 0.587, 0.114], np.float32)
            hm_ = ((lum_ > lum_min_) & ((mx_ - mn_) / np.maximum(mx_, 1) < sat_max_) & (ia_ > 0.5)).astype(np.uint8)
            iy_ = np.where((ia_ > 0.5).any(1))[0]
            hm_[int((iy_.min() + iy_.max()) / 2):] = 0          # 瞳の上半分の光だけ（下の照り返しは、瞳の絵に残す）
            hm_ = cv2.morphologyEx(hm_, cv2.MORPH_OPEN, ell(3))
            ha_ = np.clip(cv2.GaussianBlur(cv2.dilate(hm_, ell(3)).astype(np.float32), (0, 0), 1.0), 0, 1) * ia_
            # 光を抜いた所は、まわりの瞳の色で埋める（光が下へずれたとき、瞳に白い穴が残らないように）
            fill_ = cv2.inpaint(np.clip(irgb_, 0, 255).astype(np.uint8), cv2.dilate(hm_, ell(7)), 6, cv2.INPAINT_TELEA).astype(np.float32)
            L["hl_" + s_] = (irgb_.copy(), ha_)
            L["21_iris_" + s_] = (fill_, ia_)
            print("iris highlight %s: %d px" % (s_, int(hm_.sum())))

# ---------- 片目の拡大の上に描かせた絵（閉じた目・笑って閉じた目・片目の涙）を、左右の目の位置へ置く
# 見本（_eyec_ref.png）は、画面左の目のまわりを横 3:縦 2 で切り出したもの。描かせた絵は、それと同じキャンバス・同じ位置に描いてある。
# 切り出した範囲（_eyec_ref.json）へ縮めて置き、画面右の目へは、左右を返して、瞳の中心を合わせて置く
def eye_canvas(env_name):
    path = os.environ.get(env_name)
    jp = os.path.join(os.environ.get("EXTRAS_DIR", ""), "_eyec_ref.json")
    mp = os.path.join(pdir, "manifest.json")
    if not path or not os.path.isfile(jp) or not os.path.isfile(mp):
        return None
    v = imread_rgba(path)
    if v is None or v.ndim != 3 or v.shape[2] != 4:
        raise SystemExit("絵が読めないか、透過ではありません: " + path)
    ref = json.load(open(jp))
    x0, y0, x1, y1 = ref["box"]
    cxL, cyL = ref["center"]
    eR = json.load(open(mp, encoding="utf-8"))["notes"]["eye_R"]
    cxR, cyR = eR["box"][2] - eR["iris_circle_in_box"][0], eR["box"][1] + eR["iris_circle_in_box"][1]     # 画面右の目は、左右を返した絵で測ってある
    pm = _premult(v[..., :3].astype(np.float32), v[..., 3].astype(np.float32) / 255)
    nw, nh = x1 - x0, y1 - y0
    out = {"L": _place(pm, nw, nh, x0, y0)}
    out["R"] = _place(pm[:, ::-1], nw, nh, int(round(cxR - (x1 - cxL))), int(round(y0 + (cyR - cyL))))
    for s_ in "LR":                                       # 帯から離れた小さなごみを落とす
        r_, a_ = out[s_]
        n_, lab_, st_, _ = cv2.connectedComponentsWithStats((a_ > 0.1).astype(np.uint8))
        keep_ = np.isin(lab_, [i for i in range(1, n_) if st_[i, cv2.CC_STAT_AREA] >= 60])
        out[s_] = (r_, a_ * (cv2.dilate(keep_.astype(np.uint8), ell(3)) > 0))
    print("eye canvas %s -> box %s, R center %.1f %.1f" % (env_name, ref["box"], cxR, cyR))
    return out


EYE_CLOSED, EYE_SMILE, TEARS_EYE = eye_canvas("EYE_CLOSED"), eye_canvas("EYE_SMILE"), eye_canvas("TEARS_EYE")
# 差分シートの途中のコマ（まばたきの途中の目）。エンジンが、開いた目と閉じた目の間に、順に見せる。
# 前の作り方（コマを切り替える目と口）で、今の手順では使わない。コマを切り出す道具は、このリポジトリに入れていない
EYE_FRAMES = {k_: eye_canvas("EYE_FRAME_C" + k_) for k_ in ("2", "3", "4", "6") if os.environ.get("EYE_FRAME_C" + k_)}   # 6 は、笑って細めた目
# 差分シートの口のコマ（閉じ・あ・い・う・え・お・小さく開いた口・笑っている口・への字）。見本の範囲（MOUTH_SHEET_REF の box）へ縮めて置く。
# エンジンが、ベクターの口の代わりに、このコマを切り替えて見せる
MOUTH_FRAMES = {}
if os.environ.get("MOUTH_SHEET_REF") and os.path.isfile(os.environ["MOUTH_SHEET_REF"]):
    mb_ = json.load(open(os.environ["MOUTH_SHEET_REF"]))["box"]
    for k_ in "123456789":
        mp_ = os.environ.get("MOUTH_FRAME_C" + k_)
        if mp_ and os.path.isfile(mp_):
            v_ = imread_rgba(mp_)
            pm_ = _premult(v_[..., :3].astype(np.float32), v_[..., 3].astype(np.float32) / 255)
            MOUTH_FRAMES[k_] = _place(pm_, mb_[2] - mb_[0], mb_[3] - mb_[1], mb_[0], mb_[1])
    print("mouth sheet -> box %s, frames %s" % (mb_, "".join(sorted(MOUTH_FRAMES))))
