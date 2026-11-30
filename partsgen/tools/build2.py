# 生成した差分の絵（前髪・後ろ髪・ツインテール・開いた口）と、切り出し済みの顔・体のパーツから、
# エンジン（js/avatar.js）が読めるモデル（parts/Lxxx.png と model.json）を書き出す
#   python build2.py <nohair3x> <03_front_hair_3x> <04_back_hair_3x> <05_twintails_3x> <06_mouth_open_3x> <切り出し済み parts> <出力モデルフォルダ>
import sys, os, json, numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

fN, f03, f04, f05, f06, pdir, out = sys.argv[1:8]
os.makedirs(os.path.join(out, "parts"), exist_ok=True)


# 描かせた絵は、不透明な所の不透明度が 254 のことがある（255 でない）。そのまま重ねると、どのレイヤーも 0.4% 透けて、
# 顔の下の首の形が、顔を透かしてうっすら見える。char.json の alpha_full（例 250）以上を、完全な不透明として扱う（既定は何もしない）
ALPHA_FULL = CHAR.get("alpha_full")


def load(p):
    im = cv2.imread(p, cv2.IMREAD_UNCHANGED)
    if im.shape[2] == 3:
        return im.astype(np.float32), np.ones(im.shape[:2], np.float32)
    a = im[..., 3].astype(np.float32) / 255
    if ALPHA_FULL:
        a[im[..., 3] >= ALPHA_FULL] = 1.0
    return im[..., :3].astype(np.float32), a


def imread_rgba(p):
    """清書した絵（大きく描かせた絵）を読む。alpha_full があれば、不透明な所を 255 にする"""
    im = cv2.imread(p, cv2.IMREAD_UNCHANGED)
    if ALPHA_FULL and im is not None and im.ndim == 3 and im.shape[2] == 4:
        im = im.copy()
        im[..., 3][im[..., 3] >= ALPHA_FULL] = 255
    return im


def part(name):
    p = os.path.join(pdir, name + ".png")
    if not os.path.exists(p):
        return np.zeros((Hh, Ww, 3), np.float32), np.zeros((Hh, Ww), np.float32)
    return load(p)


def fill_holes(m):
    m = m.astype(np.uint8)
    ff = np.zeros((m.shape[0] + 2, m.shape[1] + 2), np.uint8)
    ff[1:-1, 1:-1] = m
    cv2.floodFill(ff, None, (0, 0), 2)
    return ff[1:-1, 1:-1] != 2


def largest(m):
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    if n < 2:
        return m.astype(bool)
    return lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])


Nrgb, aN = load(fN)
Hh, Ww = aN.shape
yy, xx = np.mgrid[0:Hh, 0:Ww]
L = {}
for n in ["10_head", "11_ears", "12_nose", "13_brow_L", "13_brow_R", "14_mouth_line", "40_neck", "41_body"] + \
         ["%s_%s" % (k, s) for k in ("20_eye_white", "21_iris", "22_lash_upper", "23_lash_lower", "24_eyelid_crease") for s in "LR"]:
    L[n] = part(n)
if os.path.exists(os.path.join(pdir, "17_lip.png")):
    L["17_lip"] = part("17_lip")       # 唇の塗り（口と一緒に動く）

def extend_fill(rgb, mask, grow):
    """grow のうち mask の外を、いちばん近い mask 内の色で埋める"""
    src = mask.astype(np.uint8)
    dist, lab = cv2.distanceTransformWithLabels(1 - src, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    ys_, xs_ = np.where(src > 0)
    lut = np.zeros((lab.max() + 1, 2), np.int32)
    lut[lab[ys_, xs_]] = np.c_[ys_, xs_]
    out = rgb.copy()
    gy, gx = np.where(grow & ~mask)
    out[gy, gx] = rgb[lut[lab[gy, gx], 0], lut[lab[gy, gx], 1]]
    return out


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
    for s_ in "LR":
        cyi = circ_[s_][1]
        if CLEAN_EYES:
            # 高さは、目の開いている範囲（上まつげの下端〜下まぶた）のまん中に瞳の中心を置く。
            # 当てはめた円の中心は、見えているふちが左右の弧だけなので上下にずれやすい（クラゲちゃんでは、瞳孔より 0.22 半径ぶん上になった）
            col_ = np.where(L["20_eye_white_" + s_][1][:, int(round(circ_[s_][0]))] > 0.5)[0]
            if len(col_):
                cyi = (col_.min() + col_.max()) / 2.0 + 3
        cyi += CHAR.get("iris_dy", 0)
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

# ---------- キーの形（keyshape.py の出力。<作業フォルダ>/key）。エンジンが、キーとキーの間を、線の変形でつなぐ
# 目: key/eye.json と key/eye_<名前>.png（まつげだけ）、key/eye_under.png（下まつげ・目尻の線・二重の線）。画面左の目の見本の範囲へ置き、
#     画面右の目へは、左右を返して、瞳の中心を合わせて置く。線（T・B・L）は、書き出しの最後に、モデルの座標へ直す
# 口: key/mouth.json と key/mouth_<名前>.png
KEY_DIR = os.environ.get("KEY_DIR", "")
KEY_CLEAN_CHK_ = {}                      # key_eye_clean の確認の絵（消す前と、あと）
KEY_EYE, KEY_EYE_IMG, KEY_EYE_POS, KEY_MOUTH, KEY_MOUTH_IMG = None, {}, None, None, {}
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
        KEY_EYE_IMG[nm_] = {"L": _place(pm_, kwS_, khS_, kxL_, kyL_ + KDY_),
                            "R": _place(pm_[:, ::-1], kwS_, khS_, kxR_, kyL_ + dyR_ + KDY_)}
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

# ---------- 前髪の影（前髪の形を少し下へずらして、肌に落ちる影にする）
Hf = chin - head_top
bang_a = fr_a if SIDE_R is not None else fr_a * (yy < head_top + 0.62 * Hf)
shad = cv2.warpAffine(bang_a, np.float32([[1, 0, 0], [0, 1, 0.022 * Hf]]), (Ww, Hh))
shad = cv2.GaussianBlur(shad, (0, 0), 0.004 * Hf)
shadow_rgb = np.empty((Hh, Ww, 3), np.float32)
shadow_rgb[:] = (188, 170, 232)                     # BGR。肌より少し暗いピンク
# char.json の bang_shadow: {"color": [R, G, B], "opacity": 0〜1}（書かなければ、ピンク・0.75 = 前と同じ）。
# 肌が黄みのあるクリーム色で、髪の影を顔に落とさない絵柄（セル塗り）では、ピンクの影が、目のまわりの薄紫のしみに見える。
# 基準画像に影が無ければ opacity 0、あれば、その影の色を color に書く
BS_ = CHAR.get("bang_shadow") or {}
if BS_.get("color"):
    shadow_rgb[:] = tuple(float(v_) for v_ in BS_["color"][::-1])
spec.insert([n_ for n_, *_ in spec].index("輪郭ベース") + 1, ("前髪1影", "頭/顔/輪郭/前髪影", (shadow_rgb, shad * 0.9), False, {"opacity": float(BS_.get("opacity", 0.75))}))
if EYE_MARKS is not None:
    # 目の下の印（char.json の eye_marks）: 肌のすぐ上・前髪の影の下。目のパーツ（白目・まつげ）より下なので、目に重なる所は、目に隠れる
    spec.insert([n_ for n_, *_ in spec].index("輪郭ベース") + 1, ("目の下の印", "頭/顔/印", EYE_MARKS, False))
# ---------- 表情差分（乗算で顔に重ねる。顔の形での切り抜きはエンジンがする）
def eye_c(nm):
    ys_, xs_ = np.where(L[nm][1] > 0.5)
    return float(xs_.mean()), float(ys_.mean())
blush = np.zeros((Hh, Ww), np.float32)
lines = np.zeros((Hh, Ww), np.uint8)
for nm in ("21_iris_L", "21_iris_R"):
    ex_, ey_ = eye_c(nm)
    ccx, ccy = ex_, ey_ + 0.135 * Hf
    blush = np.maximum(blush, np.exp(-(((xx - ccx) / (0.105 * Hf)) ** 2 + ((yy - ccy) / (0.045 * Hf)) ** 2)))
    for k_ in range(-2, 3):                          # 斜めの短い線
        x0_ = ccx + k_ * 0.028 * Hf
        cv2.line(lines, (int(x0_ + 0.012 * Hf), int(ccy - 0.022 * Hf)), (int(x0_ - 0.012 * Hf), int(ccy + 0.022 * Hf)), 255, max(2, int(0.0045 * Hf)), cv2.LINE_AA)
blush_rgb = np.empty((Hh, Ww, 3), np.float32); blush_rgb[:] = (170, 150, 255)
la = lines.astype(np.float32) / 255
if CHAR.get("blush_lines") is False:
    la = np.zeros_like(la)          # char.json の blush_lines: false で、赤面（ほほの赤み）の斜めの短い線を描かない（書かなければ、線あり = 前と同じ）
blush_rgb = blush_rgb * (1 - la[..., None]) + np.array([140, 105, 240], np.float32) * la[..., None]
spec.append(("赤面", "表情差分", (blush_rgb, np.clip(blush * 0.85 + la * 0.6, 0, 1)), True, {"opacity": 0.7, "blend": "multiply"}))
headm = soft(L["10_head"][1] > 0.3, 2.0)
# パーツ分け済みの PSD（最初のモデル）と同じ作り: 額から目の下まではっきり掛かり、鼻の下で消える（顔の高さの 56%〜84% で薄くなる）
def shade_layer(name, bgr, y_full=0.56, y_end=0.84, opacity=0.6):
    t_ = (yy - head_top) / float(Hf)
    g_ = np.clip((y_end - t_) / (y_end - y_full), 0, 1)
    g_ = g_ * g_ * (3 - 2 * g_)
    c_ = np.empty((Hh, Ww, 3), np.float32); c_[:] = bgr
    spec.append((name, "表情差分", (c_, (g_ * headm).astype(np.float32)), True, {"opacity": opacity, "blend": "multiply"}))
sh_ = CHAR.get("shade", {})
shade_layer("青ざめ", sh_.get("pale", (170, 110, 90)))            # BGR。青みのある影
shade_layer("黒", sh_.get("dark", (35, 22, 28)))                  # 目のまわりまで落ちる暗い影
shade_layer("蔑む", sh_.get("scorn", (150, 105, 120)), 0.50, 0.80)  # 額から目にかかる影

# ---------- 涙・汗（そのものだけを透過で描かせた絵。肌の面と一緒に動く）
if TEARS_EYE:      # 片目の拡大の上に描かせた涙（左右の目の位置へ道具が置く）。全体の絵に位置を合わせて描かせた涙（20）は、ずれるので使わない
    tr_ = np.where((TEARS_EYE["L"][1] >= TEARS_EYE["R"][1])[..., None], TEARS_EYE["L"][0], TEARS_EYE["R"][0])
    ta_ = np.maximum(TEARS_EYE["L"][1], TEARS_EYE["R"][1])
    sh_ = CHAR.get("tears_shift")
    if sh_:
        Mt = np.float32([[1, 0, sh_[0]], [0, 1, sh_[1]]])
        tr_, ta_ = cv2.warpAffine(tr_, Mt, (Ww, Hh)), cv2.warpAffine(ta_, Mt, (Ww, Hh))
    spec.append(("涙", "表情差分", (tr_, ta_), True))
for env_, nm_ in (("TEARS", "涙"), ("SWEAT", "汗")):
    if env_ == "TEARS" and TEARS_EYE:
        continue
    if os.environ.get(env_):
        r_, a_ = load(os.environ[env_])
        a_[a_ < 0.03] = 0
        # しずく以外に残った小さなごみを落とす
        n_, lab_, st_, _ = cv2.connectedComponentsWithStats((a_ > 0.1).astype(np.uint8))
        a_ = a_ * (cv2.dilate(np.isin(lab_, [i for i in range(1, n_) if st_[i, cv2.CC_STAT_AREA] >= 300]).astype(np.uint8), ell(5)) > 0)
        # 描かれた位置が指示とずれたときの直し（char.json の tears_shift・sweat_shift。[x, y]、3 倍の絵での画素）
        sh_ = CHAR.get(env_.lower() + "_shift")
        if sh_:
            Mt = np.float32([[1, 0, sh_[0]], [0, 1, sh_[1]]])
            r_, a_ = cv2.warpAffine(r_, Mt, (Ww, Hh)), cv2.warpAffine(a_, Mt, (Ww, Hh))
        spec.append((nm_, "表情差分", (r_, a_), True))

# ---------- 瞳の差分（ハート・しいたけ・ぐるぐる・闇）。「瞳を 1 つ大きく描かせた絵」を、左右の瞳の位置と大きさへ合わせて置く。
# 瞳の外形とふちは、もとの瞳のものをそのまま使う（描かせた絵の縦横比が少し違っても、目の中での大きさと輪郭が変わらない）
def iris_variant(path, nm):
    v = imread_rgba(path)
    if v is None or v.ndim != 3 or v.shape[2] != 4:
        raise SystemExit("瞳の差分の絵が読めないか、透過ではありません: " + path)
    va = v[..., 3].astype(np.float32) / 255
    ys_, xs_ = np.where(va > 0.5)
    v = v[ys_.min():ys_.max() + 1, xs_.min():xs_.max() + 1].astype(np.float32)
    ch_, cw_ = v.shape[:2]
    irgb, ia = L[nm]
    ys_, xs_ = np.where(ia > 0.5)
    tx0, tx1, ty0, ty1 = xs_.min(), xs_.max() + 1, ys_.min(), ys_.max() + 1
    s_ = max((tx1 - tx0) / float(cw_), (ty1 - ty0) / float(ch_)) * 1.02     # 瞳をすっかり覆う大きさ
    nw, nh = int(round(cw_ * s_)), int(round(ch_ * s_))
    pm = np.dstack([v[..., :3] * (v[..., 3:] / 255), v[..., 3]])
    pm = cv2.resize(pm, (nw, nh), interpolation=cv2.INTER_AREA)
    px0, py0 = int(round((tx0 + tx1) / 2 - nw / 2)), int(round((ty0 + ty1) / 2 - nh / 2))
    full = np.zeros((Hh, Ww, 4), np.float32)
    sx0, sy0 = max(0, -px0), max(0, -py0)
    full[max(0, py0):py0 + nh, max(0, px0):px0 + nw] = pm[sy0:, sx0:][:Hh - max(0, py0), :Ww - max(0, px0)]
    fa = full[..., 3] / 255
    frgb = np.where(fa[..., None] > 1e-3, full[..., :3] / np.maximum(fa[..., None], 1e-3), 0)
    frgb = extend_fill(frgb, fa > 0.5, ia > 0.02)
    # ふちは元の瞳へなめらかに戻す
    d_ = cv2.distanceTransform((ia > 0.5).astype(np.uint8), cv2.DIST_L2, 5)
    rim = np.clip(1 - d_ / (0.07 * (tx1 - tx0)), 0, 1)[..., None]
    rim = rim * rim * (3 - 2 * rim)
    return frgb * (1 - rim) + irgb * rim, ia.copy()

for env_, nm_ in (("IRIS_HEART", "ハート"), ("IRIS_STAR", "しいたけ"), ("IRIS_SWIRL", "ぐるぐる"), ("IRIS_DARK", "闇")):
    if os.environ.get(env_):
        for tom, mine in (("R", "L"), ("L", "R")):
            spec.append((nm_ + tom, "表情差分", iris_variant(os.environ[env_], "21_iris_" + mine), True))

# ---------- 揺れ物など、追加で描かせて置いた絵（char.json の extras.layers。絵は pipeline.py place が <名前>_placed.png にしたもの）
#   {"name": レイヤー名, "job": 番号, "replace": 置き換えるレイヤー名, "path": パス（省略で、置き換えるレイヤーと同じ）}
#   同じ replace を持つものを、書いた順（下から上）に、置き換えるレイヤーの場所へ入れる。絵が 1 枚でも足りなければ、その組は置き換えない
EXTRAS = CHAR.get("extras") or {}
EXTRA_NAMES = set()


def clip_x_(a_, e_):
    """extras.layers の "clip_x": [x0, x1]（3 倍の絵の x。書かなければ切らない = 前と同じ）: その範囲の外を透明にする。
    1 枚に描かせた両脚を、体のまん中の線で、左右別々のレイヤー（脚左・脚右）に分ける。右だけ、左を返した絵（"mirror"）から取れば、左右対称になる"""
    cx_ = e_.get("clip_x")
    if not cx_:
        return a_
    a_ = a_.copy(); a_[:, :max(0, int(cx_[0]))] = 0; a_[:, max(0, int(cx_[1])):] = 0
    return a_

if os.environ.get("EXTRAS_DIR"):
    groups = {}
    for e_ in EXTRAS.get("layers", []):
        if e_.get("replace"):
            groups.setdefault(e_["replace"], []).append(e_)
    for rep_, es_ in groups.items():
        # extras.jobs に、まだその番号が無いとき（"dump": true で、見本のもとだけ先に書き出すとき）は、絵が無い物として扱う（止まらない）
        files_ = [os.path.join(os.environ["EXTRAS_DIR"], (EXTRAS.get("jobs", {}).get(e_["job"]) or {}).get("out", "_no_job_%s" % e_["job"]) + "_placed.png") for e_ in es_]
        names_ = [n_ for n_, *_ in spec]
        # "dump": 置き換える前のレイヤーを、3 倍の絵と同じ大きさで作業フォルダへ書き出す（_orig_<番号>_3x.png）。
        # 見本にするため。もとの絵には別のレイヤーの物（体の絵の首など）が入っていて、それを見本にすると、描かせた絵にも入ってしまう
        for e_ in es_:
            if e_.get("dump") and rep_ in names_ and spec[names_.index(rep_)][2] is not None and e_["name"] not in EXTRA_NAMES:
                cv2.imwrite(os.path.join(os.environ["EXTRAS_DIR"], "_orig_%s_3x.png" % e_["job"]), rgba(*spec[names_.index(rep_)][2]))
                print("extras: %s を _orig_%s_3x.png に書き出しました（見本のもと）" % (rep_, e_["job"]))
        if rep_ not in names_ or not all(os.path.isfile(f_) for f_ in files_):
            print("extras: %s は置き換えません（絵が足りないか、レイヤーがありません）" % rep_)
            continue
        i_ = names_.index(rep_)
        path_ = spec[i_][1]
        new_ = []
        for e_, f_ in zip(es_, files_):
            r_, a_ = load(f_)
            a_[a_ < 0.03] = 0
            a_ = clip_x_(a_, e_)
            if rep_ == "シャツ":
                r_, a_ = cut_neck_slivers(r_, a_, e_["name"])  # 体を描き直させた絵にも、首の線の切れ端が写って残る（char.json の neck_clean）
            new_.append((e_["name"], e_.get("path", path_), (r_, a_), False))
            EXTRA_NAMES.add(e_["name"])
        spec[i_:i_ + 1] = new_
        print("extras: %s -> %s" % (rep_, " ".join(n_ for n_, *_ in new_)))
    # "after": 置き換えずに、指定したレイヤーのすぐ上へ足す（アホ毛など、もとのレイヤーに入れずに別に描かせた物）
    #   {"name": レイヤー名, "job": 番号, "after": その上に重ねるレイヤー名, "path": パス（省略で、そのレイヤーと同じ）,
    #    "cut_from": [レイヤー名...]（その絵の形を、挙げたレイヤーから抜く。髪の下地に残ったアホ毛の写しなど。揺らすと、下に動かない写しが見えるため）}
    for e_ in EXTRAS.get("layers", []):
        if not e_.get("after"):
            continue
        f_ = os.path.join(os.environ["EXTRAS_DIR"], (EXTRAS.get("jobs", {}).get(e_["job"]) or {}).get("out", "_no_job_%s" % e_["job"]) + "_placed.png")
        names_ = [n_ for n_, *_ in spec]
        if e_["after"] not in names_ or not os.path.isfile(f_):
            print("extras: %s は足しません（絵が無いか、レイヤーがありません）" % e_["name"])
            continue
        i_ = names_.index(e_["after"])
        r_, a_ = load(f_)
        a_[a_ < 0.03] = 0
        a_ = clip_x_(a_, e_)
        for c_ in e_.get("cut_from", []):
            if c_ in names_ and spec[names_.index(c_)][2] is not None:
                j_ = names_.index(c_)
                cr_, ca_ = spec[j_][2]
                spec[j_] = spec[j_][:2] + ((cr_, ca_ * (1 - np.clip(soft(cv2.dilate((a_ > 0.3).astype(np.uint8), ell(9)), 1.5), 0, 1))),) + spec[j_][3:]
        # "behind": {"box": [x0, y0, x1, y1], "cut": [x0, y0, x1, y1]}（その絵の、不透明な所の箱の中の割合。書かなければ、分けない = 前と同じ）。
        # 絵のうち、box に入る所を、別のレイヤー「<名前>奥」にして、"after" のレイヤーの「すぐ下」へ入れる。もとのレイヤー（すぐ上）からは、cut に入る所を抜く。
        # 耳たぶを通る輪（ピアス）: 輪の奥の側の弧を耳の下へ、手前の側の弧を耳の上へ置くと、輪が、耳たぶを通って見える。輪の全部を耳の上に置くと、
        # 輪が、耳たぶの前に貼り付いて見える（chiwa）。
        # cut は、box の中で、"after" のレイヤー（耳）に隠れる所だけにする（省略すると box と同じ）。box を cut より広く取ると、その差の所は、
        # 奥と手前の両方に同じ絵が入る。見えている所で 2 枚をぴったり切り分けると、つなぎ目に、薄い筋が出た（2 枚を別々に拡大・縮小するため）
        if e_.get("behind"):
            ysb_, xsb_ = np.where(a_ > 0.5)
            if len(ysb_):
                bx0_, by0_, bw_, bh_ = int(xsb_.min()), int(ysb_.min()), int(xsb_.max() - xsb_.min() + 1), int(ysb_.max() - ysb_.min() + 1)
                bh_spec_ = e_["behind"] if isinstance(e_["behind"], dict) else {"box": e_["behind"]}

                def frac_mask_(f_):
                    m_ = np.zeros(a_.shape, bool)
                    m_[max(0, int(round(by0_ + float(f_[1]) * bh_))):int(round(by0_ + float(f_[3]) * bh_)), max(0, int(round(bx0_ + float(f_[0]) * bw_))):int(round(bx0_ + float(f_[2]) * bw_))] = True
                    return m_
                mb_ = frac_mask_(bh_spec_["box"])
                mc_ = frac_mask_(bh_spec_.get("cut", bh_spec_["box"])) & mb_
                spec.insert(i_, (e_["name"] + "奥", e_.get("path", spec[i_][1]), (r_, a_ * mb_), False))
                EXTRA_NAMES.add(e_["name"] + "奥")
                print("extras: %s の下に %s（%d 画素。手前から抜いた所 %d 画素）" % (e_["after"], e_["name"] + "奥", int((a_ * mb_ > 0.5).sum()), int((a_ * mc_ > 0.5).sum())))
                a_ = a_ * ~mc_
                i_ += 1
        spec.insert(i_ + 1, (e_["name"], e_.get("path", spec[i_][1]), (r_, a_), False))
        EXTRA_NAMES.add(e_["name"])
        print("extras: %s の上に %s" % (e_["after"], e_["name"]))

# char.json の neck_fit: {"y": 行, "x": [左, 右]}（3 倍の絵の画素。書かなければ、しない = 前と同じ）
#   首の絵を、横にだけ伸び縮みさせて、その行での左右の端（輪郭線の外側）を、基準画像（01_base_nohair）の首の端に合わせる。
#   首から下を描かせた絵（11）の首は、基準より細く・横へずれて描かれることがある（kurage02: 右の端が 35〜42 画素 内側。あご先が、首のまん中から
#   ずれ、右を向いたときだけ、あごが首からはみ出した）。y は、あごより下・えりより上の、首だけが写っている行。x は、基準画像のその行の、首の左右の端。
#   体の絵（シャツ）は、首のあった所が、首の形の穴になっているので、広げた首の形に合わせて、穴も広げる（えりの裏側の、首の横の所を抜く）。
#   首の下の端の数画素（手前のえりの、上のふちの線のそば）は、抜かない
nf_ = CHAR.get("neck_fit")
if nf_ and NECK_MASK is not None:
    names_ = [n_ for n_, *_ in spec]
    row_ = np.where(NECK_MASK[int(nf_["y"])])[0]
    if "首" in names_ and len(row_):
        x0_, x1_ = float(row_.min()), float(row_.max())
        t0_, t1_ = float(nf_["x"][0]), float(nf_["x"][1])
        sx_ = (t1_ - t0_) / max(x1_ - x0_, 1.0)
        M_ = np.float32([[sx_, 0, t0_ - sx_ * x0_], [0, 1, 0]])
        iN_ = names_.index("首")
        nr_, na_ = spec[iN_][2]
        wa_ = cv2.warpAffine(na_.astype(np.float32), M_, (Ww, Hh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        wr_ = cv2.warpAffine(nr_.astype(np.float32), M_, (Ww, Hh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        spec[iN_] = (spec[iN_][0], spec[iN_][1], (wr_, wa_)) + tuple(spec[iN_][3:])
        old_ = NECK_MASK
        NECK_MASK = cv2.warpAffine(old_.astype(np.uint8), M_, (Ww, Hh), flags=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0) > 0
        # 体の穴を広げる: 首の左右の帯（前の端の少し内側から、新しい端の少し外まで）を、体の絵から抜く。
        # 帯の下の端は、前の穴の下のふち（手前のえりの、上のふちの線）の、端での高さから、外へ行くほど上げる（えりのふちの線は、
        # 外へ向かって上がる。まっすぐ延ばした線まで抜くと、ふちの黒い線を 8 画素ぶん削った。neck_fit の rise: 1 画素 外へ行くごとに、上げる画素。既定 0.5）。
        # 広げた首の形そのもので抜くと、えりの切れ込みの中に見えていた肌も横へずれるので、手前のえりに、穴が開いた
        cut_ = np.zeros((Hh, Ww), bool)
        rise_ = float(nf_.get("rise", 0.5))
        for side_, xe_, te_ in ((-1, x0_, t0_), (1, x1_, t1_)):
            bs_ = [int(np.where(old_[:, x_])[0].max()) for x_ in (int(round(xe_ - side_ * d_)) for d_ in range(6, 22, 3)) if old_[:, x_].any()]
            if not bs_:
                continue
            be_ = float(np.median(bs_))
            xa_, xb_ = sorted((int(round(xe_ - side_ * 5)), int(round(te_ + side_ * 3))))
            for x_ in range(max(xa_, 0), min(xb_, Ww - 1) + 1):
                c_ = np.where(NECK_MASK[:, int(np.clip(x_, min(t0_, t1_) + 2, max(t0_, t1_) - 2))])[0]
                if len(c_):
                    cut_[c_.min():max(int(be_ - 2 - rise_ * max(0.0, (x_ - xe_) * side_)), c_.min()), x_] = True
        n_cut_ = 0
        for i_ in range(len(spec)):
            if spec[i_][0] == "シャツ" and spec[i_][2] is not None:
                r_, a_ = spec[i_][2]
                n_cut_ += int((cut_ & (a_ > 0.5)).sum())
                spec[i_] = (spec[i_][0], spec[i_][1], (r_, a_ * (1 - soft(cut_, 0.8)))) + tuple(spec[i_][3:])
        print("neck_fit: 首を横へ %.3f 倍（%d〜%d → %d〜%d）。体の絵から抜いた画素 %d" % (sx_, x0_, x1_, t0_, t1_, n_cut_))
    else:
        print("neck_fit: しません（首のレイヤーが無いか、指定の行に、首がありません）")

# えりの裏を、首の下に敷く（char.json の neck_clean。体の絵が決まったあとで作る）。
# char.json の neck_back: これだけを使う（neck_clean のほかの直しは、輪郭線が赤茶の絵柄用で、服が赤・肌色・クリーム色のキャラでは使えない。
# 首の後ろを回るバンド・えりがあるキャラは、首をかしげると、首と、バンドの切り口の間に、すき間が開いて、背景や後ろ髪がのぞく）
if (CHAR.get("neck_clean") or CHAR.get("neck_back")) and NECK_MASK is not None:
    names_ = [n_ for n_, *_ in spec]
    if "シャツ" in names_ and "首" in names_ and spec[names_.index("シャツ")][2] is not None:
        cb_ = collar_back(*spec[names_.index("シャツ")][2])
        if cb_ is not None:
            spec.insert(names_.index("首"), ("えり裏", "上半身", cb_, False))

# ---------- 毛束に分けた髪（tools/hairlocks.py の出力。環境変数 HAIR_LOCKS = hair_locks.json）
# 髪を「毛束 1 つ = レイヤー 1 枚」にしたもの。前髪・横髪・髪の下地・後ろ髪のレイヤーを、毛束のレイヤーに置き換える。
# 絵は、3 倍の絵の座標での「切り出した絵 + 左上の位置」で持つ（毛束が多いので、1 枚ずつ全体の大きさの絵にはしない）
class Sparse:
    def __init__(self, path, x, y):
        im = cv2.imread(path, cv2.IMREAD_UNCHANGED).astype(np.float32)
        self.rgb, self.a, self.x, self.y = im[..., :3], im[..., 3] / 255.0, int(x), int(y)

    def full_alpha(self):
        f = np.zeros((Hh, Ww), np.float32)
        h_, w_ = self.a.shape
        x0, y0, x1, y1 = max(self.x, 0), max(self.y, 0), min(self.x + w_, Ww), min(self.y + h_, Hh)
        f[y0:y1, x0:x1] = self.a[y0 - self.y:y1 - self.y, x0 - self.x:x1 - self.x]
        return f


def place_sparse(sp):
    """切り出した絵を、モデルの座標へ縮めて置く。返すのは（色, 不透明度, 左上 x, 左上 y）。y は余白 PADY を足した値"""
    pm = np.dstack([sp.rgb * sp.a[..., None], sp.a * 255]).astype(np.float32)
    fx0, fy0 = ox + S * sp.x, oy + PADY + S * sp.y
    ix0, iy0 = int(np.floor(fx0)), int(np.floor(fy0))
    w_, h_ = int(np.ceil(sp.a.shape[1] * S + 2)), int(np.ceil(sp.a.shape[0] * S + 2))
    M_ = np.float32([[S, 0, fx0 - ix0], [0, S, fy0 - iy0]])
    sm = cv2.warpAffine(cv2.resize(pm, None, fx=1, fy=1), M_, (w_, h_), flags=cv2.INTER_AREA if S < 0.6 else cv2.INTER_LINEAR)
    al = sm[..., 3] / 255
    return np.where(al[..., None] > 1e-4, sm[..., :3] / np.maximum(al[..., None], 1e-4), 0), al, ix0, iy0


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

LOCK_META = {}
if os.environ.get("HAIR_LOCKS") and os.path.isfile(os.environ["HAIR_LOCKS"]):
    man_ = json.load(open(os.environ["HAIR_LOCKS"], encoding="utf-8"))
    hd_ = os.path.dirname(os.environ["HAIR_LOCKS"])
    sp_ = lambda e_: Sparse(os.path.join(hd_, e_["file"]), e_["x"], e_["y"])
    names_ = [n_ for n_, *_ in spec]
    rigid_ = []
    # 房（tools/hairclumps.py が、毛束を前髪 5・横髪 4・後ろ髪 8 くらいにまとめたもの）があれば、毛束の代わりに房を入れる。
    # 房のモデルでは、前髪の下地は入れない（房のすき間からは、顔が見えるのが正しい）。HAIR_CLUMPS=0 で、毛束のまま
    CLUMP_ = bool(man_.get("clumps_front") or man_.get("clumps_back")) and os.environ.get("HAIR_CLUMPS", "1") != "0"
    if CLUMP_:
        man_ = dict(man_, front=man_.get("clumps_front", []), back=man_.get("clumps_back", []))
        man_.pop("front_base", None); man_.pop("back_under", None)
        if man_.get("clump_front_top"):
            man_["front_base"] = man_["clump_front_top"]          # 頭頂の下地（房の根元の下。頭に付けたまま）
        if man_.get("clump_back_under"):
            man_["back_under"] = man_["clump_back_under"]         # 後ろ髪の下地（内側の髪。房と同じように曲げる）
        # 外す房（char.json の hair_drop: ["後房04", …]。書かなければ全部入れる）: 別の房と同じ形の毛束が重なって、二重に見えるとき
        drop_ = set((CHAR.get("hair_drop") or []))
        if drop_:
            for k_ in ("front", "back"):
                left_ = [e_ for e_ in man_[k_] if e_["name"] not in drop_]
                for e_ in man_[k_]:
                    if e_["name"] in drop_:
                        print("hair: %s を外しました（hair_drop）" % e_["name"])
                man_[k_] = left_
            man_["back_covers"] = [c_ for c_ in man_.get("back_covers") or [] if c_.get("over") not in drop_]
    if man_.get("back"):
        new_ = []
        if man_.get("back_under"):
            new_.append((man_["back_under"]["name"], "後ろ髪", sp_(man_["back_under"]), False))
        if man_.get("back_cap"):
            new_.append(("後頭部", "後ろ髪", sp_(man_["back_cap"]), False))
        new_ += [(e_["name"], "後ろ髪", sp_(e_), False) for e_ in man_["back"]]
        for c_ in man_.get("back_covers") or []:                 # 後ろ髪のふた（hair.back.covers）: over に書いた房のすぐ上へ
            nm_ = [n_ for n_, *_ in new_]
            j_ = nm_.index(c_["over"]) + 1 if c_.get("over") in nm_ else len(new_)
            new_.insert(j_, (c_["name"], "後ろ髪", sp_(c_), False))
            if c_.get("over") not in nm_:
                print("hair: %s の over（%s）は、後ろ髪にありません。後ろ髪のいちばん上に入れました" % (c_["name"], c_.get("over")))
        i_ = names_.index("後ろ髪2")
        spec[i_:i_ + 1] = new_
    if man_.get("front"):
        names_ = [n_ for n_, *_ in spec]
        i_ = names_.index("前髪2")
        fr_ = [sp_(e_) for e_ in man_["front"]]
        new_ = []
        if man_.get("front_base"):
            new_.append((man_["front_base"]["name"], "頭/前髪", sp_(man_["front_base"]), False))
        new_ += [(e_["name"], "頭/前髪", f_, False) for e_, f_ in zip(man_["front"], fr_)]
        if man_.get("front_cover"):
            new_.append((man_["front_cover"]["name"], "頭/前髪", sp_(man_["front_cover"]), False))   # 頭頂のふた（hair.front.top_cover）: 前の髪の房の全部より上
        spec[i_:i_ + 4] = new_                                  # 前髪2・前髪6・前髪7・前髪1 を置き換える
        # 前髪の影は、前髪の毛束（毛先が目より上の束）を全部重ねた形から作り直す
        ba_ = np.zeros((Hh, Ww), np.float32)
        for e_, f_ in zip(man_["front"], fr_):
            if e_["g"] == "bangs":
                ba_ = np.maximum(ba_, f_.full_alpha())
        shad = cv2.GaussianBlur(cv2.warpAffine(ba_, np.float32([[1, 0, 0], [0, 1, 0.022 * Hf]]), (Ww, Hh)), (0, 0), 0.004 * Hf)
        names_ = [n_ for n_, *_ in spec]
        j_ = names_.index("前髪1影")
        spec[j_] = spec[j_][:2] + ((shadow_rgb, shad * 0.9),) + spec[j_][3:]
    # extras.layers の "under": 追加の絵を、房に置き換えたあとのレイヤー（前房08 など）の「すぐ下」へ移す（書かなければ、"after" で入れた場所のまま = 前と同じ）。
    # "after": "前髪1" で足した絵は、前の髪の房の全部より上に来る。アホ毛のように、髪の中から生えている物は、根元の切り口が、髪の上に乗って見える。
    # 根元を覆う房（つむじの巻き毛など）の名前を書いて、その下へ入れる。房の名前は、model.json の hairClumps か、hair/locks/_clumps_front.png で見る
    for e_ in (CHAR.get("extras") or {}).get("layers", []):
        if e_.get("under"):
            names_ = [n_ for n_, *_ in spec]
            if e_["name"] in names_ and e_["under"] in names_:
                it_ = spec.pop(names_.index(e_["name"]))
                spec.insert([n_ for n_, *_ in spec].index(e_["under"]), it_)
                print("extras: %s を、%s のすぐ下へ移しました" % (e_["name"], e_["under"]))
            elif e_["name"] in names_:
                print("extras: %s の under（%s）は、モデルにありません（房の名前を確かめます）" % (e_["name"], e_["under"]))
    for e_ in man_.get("front", []) + man_.get("back", []) + ([man_["back_under"]] if CLUMP_ and man_.get("back_under") else []):
        LOCK_META[e_["name"]] = {"g": e_["g"], "d": e_.get("d", 0), "shared": bool(e_.get("shared")),
                                 "root": [round(ox + S * e_["root"][0], 1), round(oy + S * e_["root"][1], 1)],
                                 "tip": [round(ox + S * e_["tip"][0], 1), round(oy + S * e_["tip"][1], 1)]}
        if isinstance(e_.get("wrap"), (int, float)):
            LOCK_META[e_["name"]]["wrap"] = float(e_["wrap"])   # 房ごとの hairWrap（hairlayers.py の層の "wrap"。書かなければ、モデルの hairWrap）
    # 下地（毛束に分ける前の髪の絵の全体）は、エンジンが、毛束と同じ「流れ」で動かす（hairBases）。流れの根元の高さと長さ（hairField）は、モデルの座標へ直す
    HAIR_BASES = {}
    if man_.get("front_base"):
        HAIR_BASES[man_["front_base"]["name"]] = "front"
    if man_.get("back_under"):
        HAIR_BASES[man_["back_under"]["name"]] = "back"
    HAIR_FIELD = {}
    if man_.get("field_front"):
        f_ = man_["field_front"]
        HAIR_FIELD["front"] = {"top": round(oy + S * f_["top"], 1), "bangsLen": round(S * f_["bangs_len"], 1), "sideLen": round(S * f_["side_len"], 1),
                               "sideX0": round(S * f_["side_x0"], 1), "sideX1": round(S * f_["side_x1"], 1)}
    if man_.get("field_back"):
        f_ = man_["field_back"]
        HAIR_FIELD["back"] = {"top": round(oy + S * f_["top"], 1), "len": round(S * f_["len"], 1)}
    print("hair %s: front %d back %d" % ("clumps" if CLUMP_ else "locks", len(man_.get("front", [])), len(man_.get("back", []))))
    # 頭頂の肌を、後頭部の髪の絵で塗る（char.json の head_scalp: true。書かなければ前と同じ）。
    # 上下の回転では、手前の物ほど大きく動くので、下を向くと、前の髪の上の端が頭の肌より下へずれて、頭頂の肌が三日月形にのぞく
    # （帽子の無い、下向きの上限が大きいキャラで、下 25°で見つかった）。前の髪にいつも完全に隠れている所だけを塗るので、正面の見た目は変わらない
    if CHAR.get("head_scalp") and man_.get("front_base") and man_.get("back_cap"):
        names_ = [n_ for n_, *_ in spec]
        if "輪郭ベース" in names_:
            j_ = names_.index("輪郭ベース")
            hr_, ha_ = spec[j_][2]
            base_a_ = sp_(man_["front_base"]).full_alpha()
            cov_ = base_a_.copy()
            for e_ in man_["front"]:
                cov_ = np.maximum(cov_, sp_(e_).full_alpha())
            # 塗るのは、前髪の下地の所（頭頂）と、こめかみの上（眉のまん中の高さより上で、頭の左右の端寄り。斜め下で、頭の端の肌がのぞいた）。
            # 額と、目のまわりは塗らない（前髪・横髪のすき間から見えるのは、肌が正しい。耳の上端までにすると、目尻のすぐ上まで塗った）
            hb_ = np.where((ha_ > 0.5).any(0))[0]
            cxh_, hw_ = (hb_.min() + hb_.max()) / 2.0, (hb_.max() - hb_.min()) / 2.0
            by_ = np.where((L["13_brow_L"][1] > 0.3).any(1))[0]
            ylim_ = (by_.min() + by_.max()) / 2.0 if len(by_) else 0
            side_ = (np.abs(np.arange(Ww, dtype=np.float32)[None, :] - cxh_) > 0.62 * hw_) & (np.arange(Hh)[:, None] < ylim_)
            m_ = ((base_a_ > 0.98) | side_) & (cov_ > 0.98) & (cv2.erode((ha_ > 0.99).astype(np.uint8), ell(13)) > 0)
            m_ = cv2.erode(m_.astype(np.uint8), ell(9)) > 0
            cap_ = sp_(man_["back_cap"])
            cr_ = np.zeros((Hh, Ww, 3), np.float32); ca_ = cap_.full_alpha()
            ch_, cw_ = cap_.a.shape
            x0_, y0_, x1_, y1_ = max(cap_.x, 0), max(cap_.y, 0), min(cap_.x + cw_, Ww), min(cap_.y + ch_, Hh)
            cr_[y0_:y1_, x0_:x1_] = cap_.rgb[y0_ - cap_.y:y1_ - cap_.y, x0_ - cap_.x:x1_ - cap_.x]
            fill_ = np.where(ca_[..., None] > 0.5, cr_, np.median(cr_[ca_ > 0.5], axis=0) if (ca_ > 0.5).any() else 0)
            k_ = cv2.GaussianBlur(m_.astype(np.float32), (0, 0), 4)[..., None]
            spec[j_] = spec[j_][:2] + ((hr_ * (1 - k_) + fill_ * k_, ha_),) + spec[j_][3:]
            print("head_scalp: 頭頂の肌を、後頭部の髪の色で塗った画素", int(m_.sum()))

# ---------- レイヤーの上の部分を消す（char.json の layer_cut_top。書かなければ、しない = 前と同じ）
#   [{"layer": "輪郭ベース", "y": 3 倍の絵の y, "feather": 画素}]: その高さより上を透明にする（境目は feather でぼかす）。
#   いつも髪に隠れている頭のてっぺんの肌の輪郭線が、下を向いたとき、頭頂の髪の上から、赤い線になってのぞいた（usagi）
for ct_ in CHAR.get("layer_cut_top") or []:
    names_ = [n_ for n_, *_ in spec]
    if ct_["layer"] not in names_ or spec[names_.index(ct_["layer"])][2] is None:
        print("layer_cut_top: %s はありません" % ct_["layer"]); continue
    j_ = names_.index(ct_["layer"])
    cr_, ca_ = spec[j_][2]
    ramp_ = np.clip((np.arange(ca_.shape[0], dtype=np.float32) - float(ct_["y"])) / max(1.0, float(ct_.get("feather", 20))), 0, 1)[:, None]
    spec[j_] = spec[j_][:2] + ((cr_, ca_ * ramp_),) + spec[j_][3:]
    print("layer_cut_top: %s の y %d より上を消した" % (ct_["layer"], ct_["y"]))

# ---------- 帽子の絵の一部を、別のレイヤーに分ける（char.json の hat_parts。書かなければ、しない = 前と同じ）
#   [{"name": レイヤー名, "box": [x0, y0, x1, y1], "cut": [x0, y0, x1, y1]}, ...]（3 倍の絵の画素）
#   同じ 1 つの硬い物でも、髪との重なりが、場所で違う物に使う（ヘッドホン: 頭の上のバンドと金具は髪の上、耳のカップは、外側の髪の手前・顔の横の房の奥）。
#   box に入る所を、別のレイヤー（パスは帽子と同じ = エンジンは、同じ面・同じ式で動かす。分けた所のつなぎ目は、ずれない）にして、帽子のすぐ下へ入れる。
#   帽子からは、cut に入る所を抜く（省略で box と同じ）。box を cut より広く取ると、その差の所は、両方のレイヤーに同じ絵が入る
#   （2 枚は、別々の網で動かすので、ぴったり切り分けると、つなぎ目に、細いすき間が出ることがある）。重ね順は、下の layer_order で決める。
#   エンジンには、分けたレイヤーの名前を hatParts として渡す（帽子のドームの高さを、分けた全部を合わせた範囲で決める）
HAT_PARTS = []
for hp_ in CHAR.get("hat_parts") or []:
    names_ = [n_ for n_, *_ in spec]
    if "帽子" not in names_ or spec[names_.index("帽子")][2] is None:
        print("hat_parts: 帽子のレイヤーが無いので、%s は分けません" % hp_.get("name"))
        continue
    i_ = names_.index("帽子")
    r_, a_ = spec[i_][2]

    def hat_box_(b_):
        m_ = np.zeros(a_.shape, bool)
        m_[max(0, int(b_[1])):max(0, int(b_[3])), max(0, int(b_[0])):max(0, int(b_[2]))] = True
        return m_
    mb_ = hat_box_(hp_["box"])
    mc_ = hat_box_(hp_.get("cut", hp_["box"])) & mb_
    if not (a_ * mb_ > 0.5).any():
        print("hat_parts: %s の box に、帽子の絵がありません（範囲を確かめます）" % hp_["name"])
        continue
    spec.insert(i_, (hp_["name"], spec[i_][1], (r_, a_ * mb_), False))
    spec[i_ + 1] = spec[i_ + 1][:2] + ((r_, a_ * ~mc_),) + spec[i_ + 1][3:]
    HAT_PARTS.append(hp_["name"])
    print("hat_parts: 帽子から %s を分けた（%d 画素。帽子から抜いた所 %d 画素）" % (hp_["name"], int((a_ * mb_ > 0.5).sum()), int((a_ * mc_ > 0.5).sum())))

# ---------- レイヤーの重ね順を、置き直す（char.json の layer_order。書かなければ、しない = 前と同じ）
#   [{"name": 動かすレイヤー, "under": 相手}, {"name": 動かすレイヤー, "over": 相手}, ...]（書いた順に行う。under = 相手のすぐ下、over = 相手のすぐ上）
#   房の重ね順は、道具が、絵から決める。髪の間を通る硬い物（ヘッドホンのバンドの上に、まん中の前髪の根元が掛かる、など）は、
#   基準画像の重なりを見て、ここで決める。房の名前は、model.json の hairClumps か、hair/locks/_clumps_front.png で見る（房を作り直すと、番号が変わることがある）
for mv_ in CHAR.get("layer_order") or []:
    names_ = [n_ for n_, *_ in spec]
    tgt_ = mv_.get("under") or mv_.get("over")
    if mv_.get("name") not in names_ or tgt_ not in names_ or mv_.get("name") == tgt_:
        print("layer_order: %s は動かしません（%s が、モデルにありません。名前を確かめます）" % (mv_.get("name"), " と ".join(n_ for n_ in (mv_.get("name"), tgt_) if n_ not in names_) or tgt_))
        continue
    it_ = spec.pop(names_.index(mv_["name"]))
    j_ = [n_ for n_, *_ in spec].index(tgt_)
    spec.insert(j_ if mv_.get("under") else j_ + 1, it_)
    print("layer_order: %s を、%s のすぐ%sへ移しました" % (mv_["name"], tgt_, "下" if mv_.get("under") else "上"))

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
    if name == "髪飾り" and CHAR.get("pin_split"):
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


# ---------- 曲線
def smooth(v, sig):
    v = np.asarray(v, np.float32)
    r = max(1, int(sig * 3))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sig) ** 2)
    k /= k.sum()
    return np.convolve(np.pad(v, r, mode="edge"), k, mode="valid")


def fix(v):
    bad = np.isnan(v)
    v[bad] = np.interp(np.where(bad)[0], np.where(~bad)[0], v[~bad])
    return v


def lid_curves(name):
    a, px, py = alpha_of[name]
    cols = np.where((a > 0.5).any(0))[0]
    xa, xb = cols.min(), cols.max()
    U, Lo = [], []
    for c in range(xa, xb + 1):
        r = np.where(a[:, c] > 0.5)[0]
        U.append(r.min() if len(r) else np.nan)
        Lo.append(r.max() + 1 if len(r) else np.nan)
    U, Lo = fix(np.array(U, np.float32)), fix(np.array(Lo, np.float32))
    return {"xa": int(px + xa), "xb": int(px + xb), "U": [round(float(t), 1) for t in smooth(U, 3) + py],
            "L": [round(float(t), 1) for t in smooth(Lo, 3) + py]}


def center_line(name):
    a, px, py = alpha_of[name]
    cols = np.where((a > 0.3).any(0))[0]
    xa, xb = cols.min(), cols.max()
    yv = np.arange(a.shape[0], dtype=np.float32)
    ys2 = []
    for c in range(xa, xb + 1):
        w = a[:, c]
        ws = np.where(w > 0.35, w, 0)          # 線のはっきりした画素だけで重心を取る（線の下の淡い色に引っ張られて、曲線が尖るのを防ぐ）
        if ws.sum() > 0.3:
            w = ws
        ys2.append((w * yv).sum() / max(w.sum(), 1e-6) if w.sum() > 0.05 else np.nan)
    ys2 = fix(np.array(ys2, np.float32))
    return {"xa": int(px + xa), "xb": int(px + xb), "Y": [round(float(t), 1) for t in smooth(ys2, CHAR.get('mouth_smooth', 2)) + py]}


def bottom_edge(name):
    a, px, py = alpha_of[name]
    cols = np.where((a > 0.5).any(0))[0]
    xa, xb = cols.min(), cols.max()
    ys2 = []
    for c in range(xa, xb + 1):
        r = np.where(a[:, c] > 0.5)[0]
        ys2.append(r.max() + 1 if len(r) else np.nan)
    ys2 = fix(np.array(ys2, np.float32))
    return {"xa": int(px + xa), "xb": int(px + xb), "Y": [round(float(t), 1) for t in smooth(ys2, 5) + py]}


def row_halfwidth(name):
    a, px, py = alpha_of[name]
    rows = np.where((a > 0.5).any(1))[0]
    ya, yb = rows.min(), rows.max()
    hw, cx = [], []
    for r in range(ya, yb + 1):
        c = np.where(a[r] > 0.5)[0]
        hw.append((c.max() - c.min() + 1) / 2)
        cx.append((c.max() + c.min() + 1) / 2 + px)
    return {"y0": int(py + ya), "R": [round(float(t), 1) for t in smooth(hw, 6)], "cx": round(float(np.median(cx)), 1)}


def centroid(name):
    a, px, py = alpha_of[name]
    ys2, xs2 = np.where(a > 0.5)
    return [round(float(px + xs2.mean()), 1), round(float(py + ys2.mean()), 1)]


curves = {
    "eyeR": dict(lid_curves("白目R"), iris=centroid("瞳ベースR"), lash=bottom_edge("アイライン線R")),
    "eyeL": dict(lid_curves("白目L"), iris=centroid("瞳ベースL"), lash=bottom_edge("アイライン線L")),
    "mouth": center_line("下唇線"),
    "face": row_halfwidth("輪郭ベース"),
    "browR": centroid("眉毛R"),
    "browL": centroid("眉毛L"),
}
# 調整の初期値（char.json の tune・params で置き換える。無ければ、最初のモデルで動かしながら決めた値）
TUNE = CHAR.get("tune", {"yawMax": 10, "upMax": 5, "downMax": 5, "rollMax": 18, "depth": 1.0, "sway": 2.5})
PARAMS_DEF = CHAR.get("params", {"mouthForm": -0.1, "mouthWidth": 0.85})     # 口の形・口の幅の初期値
# 口の色と線。設定に無いときは、新しい描き方（style 2）と、kurage02 で決めた色で始める
MOUTH_VEC = CHAR.get("mouthVector", {"style": 2, "line": "#9a3a40", "lineWidth": 3.5, "inside": ["#c94f5e", "#d45c68"], "tongue": "#ff8a92", "tongueLight": "#ff9aa0", "teeth": "#ffffff", "teethMax": 16})
MODEL = {"view": CHAR["view"]} if CHAR.get("view") else {}
MODEL["fit"] = {"s": round(float(S), 6), "ox": ox, "oy": oy}      # 3 倍の絵の座標 → モデルの座標（x' = ox + s・x）。基準画像と同じ縮尺で並べる道具（fidscale.py）が使う
MODEL.update({"size": [OW, max(6000, YMAX + 200)], "yMax": YMAX, "tune": TUNE, "params": PARAMS_DEF, "neck": {"complete": bool(os.environ.get("NECKDOWN") or os.environ.get("NECK_ONLY"))}, "mouthVector": MOUTH_VEC, "layers": layers, "curves": curves})
# 揺れ物の動かし方（エンジンの physics）。レイヤーがそろっているものだけ渡す。physics_tune は、画面の「今の調整値を書き出す」で出した値
PHYS = []
LAYER_NAMES_ = {l_["name"] for l_ in layers}
LAYER_BY_ = {l_["name"]: l_ for l_ in layers}
FRONT_CLUMPS_ = [n_ for n_, m_ in LOCK_META.items() if m_.get("g") != "back"] if LOCK_META and CLUMP_ else []


def cover_clump_(ax, ay):
    """その点を覆う、いちばん上（あとに描く）の前の髪の房。無ければ None（エンジンは、頭の髪の面で動かす）"""
    best = None
    for l_ in layers:
        if l_["name"] in FRONT_CLUMPS_ and l_["name"] in alpha_of:
            a_, x0_, y0_ = alpha_of[l_["name"]]
            ix, iy = int(round(ax - x0_)), int(round(ay - y0_))
            if 0 <= iy < a_.shape[0] and 0 <= ix < a_.shape[1] and a_[max(0, iy - 3):iy + 4, max(0, ix - 3):ix + 4].max() > 0.5:
                best = l_["name"]
    return best


for p_ in EXTRAS.get("physics", []):
    # "base": true の揺れ物は、追加で描かせたレイヤーでなくても（結んだ髪 後ろ髪1R・1L など、元からあるレイヤーでも）、モデルにあれば渡す。書かなければ前と同じ
    if not all(n_ in EXTRA_NAMES or (p_.get("base") and n_ in LAYER_NAMES_) for n_ in p_["layers"]):
        # 入れない揺れ物を、黙って落とさない
        miss_ = [n_ for n_ in p_["layers"] if n_ not in EXTRA_NAMES and n_ not in LAYER_NAMES_]
        if miss_:
            print("extras: 揺れ物 %s は入れません（レイヤー %s が、モデルにありません。extras.layers の絵が、まだ置かれていないか、名前が違います）" % (p_.get("id"), "・".join(miss_)))
        else:
            print("extras: 揺れ物 %s は入れません（レイヤー %s は、extras.layers で足した絵ではなく、元からあるレイヤーです。揺らすなら、この揺れ物に \"base\": true を付けます）"
                  % (p_.get("id"), "・".join(n_ for n_ in p_["layers"] if n_ not in EXTRA_NAMES)))
    if all(n_ in EXTRA_NAMES or (p_.get("base") and n_ in LAYER_NAMES_) for n_ in p_["layers"]):
        e_ = dict(p_, **(CHAR.get("physics_tune", {}).get(p_["id"], {})))
        if isinstance(e_.get("frame"), dict):
            # 固い板（エンジンの makeFrame）: 付いている点を、支点（最初のレイヤーの箱の中の割合）から出し、"follow": "auto" なら、その点を覆う房を選ぶ
            fr_, l0_, pv_ = dict(e_["frame"]), LAYER_BY_[e_["layers"][0]], e_.get("pivot", [0.5, 0])
            if fr_.get("pin"):
                # "frame": {"pin": <レイヤーの名前>}: extras.pins に書いた飾り（花など）と、同じ板に乗る（付いている点・房は、その飾りの物を使う）
                print("frame: %s は、飾り %s の板に乗る" % (e_["id"], fr_["pin"]))
            else:
                if "anchor" not in fr_:
                    fr_["anchor"] = [round(l0_["x"] + pv_[0] * l0_["w"], 1), round(l0_["y"] + pv_[1] * l0_["h"], 1)]
                if fr_.get("follow") == "auto":
                    fr_["follow"] = cover_clump_(*fr_["anchor"])
                print("frame: %s 付いている点 %s 房 %s" % (e_["id"], fr_["anchor"], fr_.get("follow")))
            e_["frame"] = fr_
        PHYS.append(e_)
if PHYS:
    MODEL["physics"] = PHYS
if PIN_EYES_META:
    # ピンの飾りの目（エンジンの model.pinEyes）。左から side −1・1
    for k2_, it2_ in enumerate(sorted(PIN_EYES_META, key=lambda e: e["center"][0])):
        it2_["side"] = -1 if k2_ == 0 else 1
        it2_["rx"], it2_["ry"] = PIN_EYES_CFG.get("rx", 14), PIN_EYES_CFG.get("ry", 8)
    MODEL["pinEyes"] = dict({k_: v_ for k_, v_ in PIN_EYES_CFG.items() if k_ not in ("pins", "rx", "ry")}, items=PIN_EYES_META)
if PIN_PIECES:
    MODEL["rigidPins"] = {n_: {"anchor": c_, "follow": cover_clump_(*c_)} for n_, c_ in PIN_PIECES.items()}
    # pin_frames（書かなければ前と同じ）: {"髪飾り1": {"surf": "side", "z": 0.28, "zx": 0.65}} のように、ピンごとの板の動かし方を足す・上書きする
    #（頭の横に張り出したピン。頭の髪の面の端では、横を向いたときの大きさの差・奥への回り込みが弱い）
    for n_, fv_ in (CHAR.get("pin_frames") or {}).items():
        if n_ in MODEL["rigidPins"]:
            MODEL["rigidPins"][n_].update(fv_)
    print("rigidPins:", {n_: v_["follow"] for n_, v_ in MODEL["rigidPins"].items()})
# char.json の extras.pins: {"<レイヤーの名前>": {"follow": "auto", "anchor": [0.5, 0.5]}}（書かなければ前と同じ）
#   追加で描かせた髪飾り（花など、揺らさない本体）を、留めている房に付いた固い板にする（エンジンの rigidPins。pin_split と同じ動き）。
#   anchor は、付いている点（そのレイヤーの箱の中の割合。書かなければ、まん中）。follow は、房の名前か "auto"（その点を覆う、いちばん上の前の髪の房）。
#   同じ飾りに付いた揺れ物（リボン・鎖）は、extras.physics に "frame": {"pin": "<レイヤーの名前>"} と書いて、同じ板に乗せる。
#   前は、髪飾りの全部を、エンジンの決まった 1 点で動かしていて、横を向くと、留めている髪より約 40 画素 遅れて動いた（付け根が滑る）
for n_, sp_ in (EXTRAS.get("pins") or {}).items():
    if n_ not in LAYER_BY_:
        print("extras.pins: %s は入れません（その名前のレイヤーが、モデルにありません）" % n_)
        continue
    l_, pv_ = LAYER_BY_[n_], sp_.get("anchor", [0.5, 0.5])
    a_ = [round(l_["x"] + pv_[0] * l_["w"], 1), round(l_["y"] + pv_[1] * l_["h"], 1)]
    fo_ = sp_.get("follow", "auto")
    MODEL.setdefault("rigidPins", {})[n_] = {"anchor": a_, "follow": cover_clump_(*a_) if fo_ == "auto" else fo_}
    print("extras.pins: %s 付いている点 %s 房 %s" % (n_, a_, MODEL["rigidPins"][n_]["follow"]))
if CHAR.get("talkDemo"):
    MODEL["talkDemo"] = CHAR["talkDemo"]            # 「口パクデモ」のせりふ（ひらがな）
if CHAR.get("mouthShapes"):
    MODEL["mouthShapes"] = CHAR["mouthShapes"]      # 母音ごとの口の形（画面の「母音の口の形」で決めて書き出した値）
if CHAR.get("body_ymax"):
    MODEL["bodyPivot"] = 2360                       # 体の動きの支点（全身でも、上半身の動きは前と同じにする）
if CHAR.get("eyeTune"):
    MODEL["eyeTune"] = CHAR["eyeTune"]              # 瞳の動き（ぷるん・うるみ・視線のはずみ。画面の「瞳の動き」で決めて書き出した値）
if LOCK_META and CLUMP_:
    MODEL["hairClumps"] = LOCK_META                 # 房ごとの、揺れ方の種類・根元・毛先（エンジンが、この軸に沿って、長さを変えずに曲げる）
elif LOCK_META:
    MODEL["hairLocks"] = LOCK_META                  # 毛束ごとの、揺れ方の種類・根元・毛先
    MODEL["hairField"] = HAIR_FIELD                 # 髪の全体の「流れ」の、根元の高さと長さ
    MODEL["hairBases"] = HAIR_BASES                 # 下地のレイヤー（流れだけで動かす）
if LOCK_META and CLUMP_:
    CHAR["hair_rigid"] = list(CHAR.get("hair_rigid", [])) + ["前髪下地"]
if LOCK_META and man_.get("front_cover"):
    CHAR["hair_rigid"] = list(CHAR.get("hair_rigid", [])) + [man_["front_cover"]["name"]]   # 頭頂のふたは、頭に付けたまま
if LOCK_META and man_.get("back_covers"):
    CHAR["hair_rigid"] = list(CHAR.get("hair_rigid", [])) + [c_["name"] for c_ in man_["back_covers"]]   # 後ろ髪のふたも、頭に付けたまま
if CHAR.get("hair_rigid"):
    MODEL["hairRigid"] = CHAR["hair_rigid"]        # 頭に付けたまま動かす髪のレイヤー名（編み込み・お団子など。揺らすと、ぶらぶらして見える）
if CHAR.get("hat"):
    MODEL["hat"] = CHAR["hat"]          # 帽子のふちの揺れ（{"sway": 前髪の揺れに対する倍率}）
if [n_ for n_ in HAT_PARTS if n_ in LAYER_NAMES_]:
    MODEL["hatParts"] = [n_ for n_ in HAT_PARTS if n_ in LAYER_NAMES_]   # 帽子から分けたレイヤー（char.json の hat_parts）。エンジンは、帽子のドームの高さを、帽子と、これらを合わせた範囲で決める
if KEY_EYE and KEY_EYE_IMG:
    kb_ = KEY_EYE["box"]; kcw_, kch_ = KEY_EYE["canvas"]
    sxk_, syk_ = (kb_[2] - kb_[0]) / float(kcw_), (kb_[3] - kb_[1]) / float(kch_)
    KE_ = {}
    for tom in "RL":                                   # R = 画面左（見本のまま）、L = 画面右（左右を返して置いた）
        c_ = curves["eye" + tom]
        xs_ = np.arange(c_["xa"], c_["xb"] + 1)
        KE_[tom] = {}
        for nm_, k_ in KEY_EYE["keys"].items():
            kx_ = np.arange(k_["xa"], k_["xb"] + 1, dtype=np.float32)
            if tom == "R":
                wx_, wdy_ = cxL_ + (kb_[0] + (kx_ + 0.5) * sxk_ - cxL_) * KSX_, 0.0
            else:
                wx_, wdy_ = cxR_ + (KEY_EYE_POS[0] + (kb_[2] - kb_[0]) - (kx_ + 0.5) * sxk_ - cxR_) * KSX_, float(KEY_EYE_POS[1])
            mx_ = ox + S * wx_
            od_ = np.argsort(mx_)
            conv_ = lambda arr: [round(float(t), 1) for t in np.interp(xs_, mx_[od_], (oy + S * (cyL_ + (kb_[1] + np.asarray(arr, np.float32) * syk_ - cyL_) * KSY_ + KDY_ + wdy_))[od_])]
            KE_[tom][nm_] = {"T": conv_(k_["T"]), "B": conv_(k_["B"]), "L": conv_(k_["L"]), "closed": bool(k_.get("closed"))}
            if CHAR.get("key_eye_trim"):
                # キーの線が無い列（シートの白目の外）では、目の開き（L − B）を 0 にする（char.json の key_eye_trim: true。書かなければ前と同じ）。
                # モデルの白目の絵（目の枠の絵から取る）が、シートの白目より、目頭・目尻の側へ広いと、線の無い列は、端の値のまま平らに延びる。
                # まつげの帯は、そこで細くなって下がるので、帯の上・外に、白目が、薄い色のかけらとして出る（目頭で、幅 20・高さ 10 ほど出た例がある）
                out_ = (xs_ < mx_.min()) | (xs_ > mx_.max())
                KE_[tom][nm_]["L"] = [b_ if o_ else l_ for b_, l_, o_ in zip(KE_[tom][nm_]["B"], KE_[tom][nm_]["L"], out_)]
            if CHAR.get("key_eye_slope"):
                # 目の開き（L − B）が、目尻・目頭の端から増える速さに上限を付ける（char.json の key_eye_slope = 1 列あたりのモデルの画素。書かなければ前と同じ）。
                # 白目の端が縦にまっすぐ切れて取れたキー（にらみの目: 目尻の影の所で、開きが 1 列で 65 画素とんだ例がある）で、白目が目尻の外へ四角くはみ出すのを、くさび形に閉じる
                ms_ = float(CHAR["key_eye_slope"])
                Bv_ = np.asarray(KE_[tom][nm_]["B"], np.float32); o_ = np.maximum(np.asarray(KE_[tom][nm_]["L"], np.float32) - Bv_, 0)
                for rng_ in (range(len(o_)), range(len(o_) - 1, -1, -1)):
                    prev_ = 0.0                                      # 端の外は、開き 0（目尻・目頭で、白目を閉じる）
                    for i_ in rng_:
                        if o_[i_] > prev_ + ms_:
                            o_[i_] = prev_ + ms_
                        prev_ = o_[i_]
                KE_[tom][nm_]["L"] = [round(float(b_ + v_), 1) for b_, v_ in zip(Bv_, o_)]
    MODEL["keyEye"] = KE_
    if (KEY_EYE.get("crease") or {}).get("key") in KEY_EYE["keys"] and "crease" in KEY_EYE_IMG:
        MODEL["keyEyeCrease"] = KEY_EYE["crease"]["key"]       # 二重の線（目キー_crease）を取ったコマの名前。エンジンは、そのコマの線を基準に動かす
    if CHAR.get("key_eye_rest") is not None:
        # ふだんの目の開き（開きの値 1）を、シートの「開いた目」のコマの何割にするか。シートの開いた目が、基準画像より開いて描かれたときに、1 より小さくする
        MODEL["keyEyeRest"] = float(CHAR["key_eye_rest"])
if KEY_MOUTH and KEY_MOUTH_IMG:
    mb2_ = KEY_MOUTH["box"]; kcw_, kch_ = KEY_MOUTH["canvas"]
    syk_ = (mb2_[3] - mb2_[1]) / float(kch_)
    kmb_ = {nm_: key_mouth_box(nm_) for nm_ in KEY_MOUTH["keys"]}            # キーごとの、左の端・上の端・幅・高さ（key_mouth_scale）
    MODEL["keyMouth"] = {"keys": {nm_: {"xa": round(ox + S * (kmb_[nm_][0] + k_["xa"] * kmb_[nm_][2] / float(kcw_)), 1),
                                        "xb": round(ox + S * (kmb_[nm_][0] + (k_["xb"] + 1) * kmb_[nm_][2] / float(kcw_)), 1),
                                        "U": [round(float(oy + S * (kmb_[nm_][1] + v_ * kmb_[nm_][3] / float(kch_))), 1) for v_ in k_["U"]],
                                        "Lo": [round(float(oy + S * (kmb_[nm_][1] + v_ * kmb_[nm_][3] / float(kch_))), 1) for v_ in k_["Lo"]], "open": bool(k_["open"])}
                                  for nm_, k_ in ((n_, KEY_MOUTH["keys"][km_src(n_)]) for n_ in KEY_MOUTH["keys"])}}   # key_mouth_alias: 線も、使う絵のキーのもの
# eyeLineClip: true で、下まつげ・目尻の線・二重の線を、顔の輪郭の内側だけに描く（奥の目が輪郭をまたぐキャラ。書かなければ前と同じ）
# diffAttach: {"涙": "eye", "汗": "eye"} のように、表情の差分を、目と同じ動きにする（目のすぐ下に描いた涙・汗の粒。書かなければ、肌の面）
# hairWrap: 後ろの房を、形を保ったまま、頭のまわりを回る塊として動かす強さ（0〜1。エンジンの HAIR_WRAP。頭の横に大きく張り出した房があるキャラ）
# bodyTurn3d・legCurve・hipLean・hipStatic・mouseRoll・headSpring・bodyY・legIK: 体のひねり・脚の重心・首のかしげ・頭の追いかけ方（エンジンの同じ名前の項目。書かなければ前と同じ）
for k_ in ("browAmp", "browTint", "lashOver", "lidShadow", "expr", "exprHide", "pinAttach", "mouthKeySharp", "keyMouthShapes", "noseAxis", "hairWrap", "diffAttach", "eyeLineClip", "hatDome",
           "bodyTurn3d", "legCurve", "hipLean", "hipStatic", "mouseRoll", "headSpring", "bodyY", "legIK", "keyEyeUnderFade", "camMouth"):
    if CHAR.get(k_) is not None:
        MODEL[k_] = CHAR[k_]                        # 眉の動きの大きさ、キャラごとの表情の足し・上書き。pinAttach: 髪飾りの動き（"skin" = 頭の面に沿う）
if CHAR.get("iris_hl_split"):
    MODEL["hlFollow"] = float(CHAR.get("hl_follow", 1.0))   # 瞳の光を、下りてきた上まぶたの下へ押し下げる強さ（エンジン。0〜1）
if EYE_MARKS is not None and "目の下の印" in LAYER_NAMES_:
    MODEL["eyeAttach"] = ["目の下の印"]             # エンジンが、このレイヤーを、目と同じ動きにする（顔の輪郭の内側だけに描く）
json.dump(MODEL,
          open(os.path.join(out, "model.json"), "w", encoding="utf-8"), ensure_ascii=False)
f = curves["face"]
print("head ratio (height / half width) %.3f" % ((chin - head_top) * S / max(f["R"])))
print("scale %.4f offset %d,%d  head_top %d chin %d cx %.1f" % (S, ox, oy, head_top, chin, cxm))
print("face y0", f["y0"], "rows", len(f["R"]), "Rmax", max(f["R"]), "cx", f["cx"])
print("iris", curves["eyeR"]["iris"], curves["eyeL"]["iris"], "brow", curves["browR"], curves["browL"],
      "mouth y", round(float(np.mean(curves["mouth"]["Y"])), 1), "x", curves["mouth"]["xa"], curves["mouth"]["xb"])
print("hair px", int(hm.sum()), "mouth open px", int(mo.sum()), "tongue px", int(tongue.sum()), "dy", dy)
for l in layers:
    print(l["name"], l["path"], l["x"], l["y"], l["w"], l["h"])
