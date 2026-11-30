# -*- coding: utf-8 -*-
# build2.py の段階: 絵の読み込みと、共通の小さな関数（alpha_full など）
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 10〜80 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）


# 道具が作る、決まった名前のレイヤーのうち、後処理（layer_ops）・ピンの分け方が、書かなかったときの相手として使う物（ひとまとめにした表。
# Unlimited のリファクタリングの段階 2）。キャラに依る名前（腕左・スカートなど）は、道具には書かず、char.json にだけ書く
LAYER_NAMES = {"face": "輪郭ベース", "hat": "帽子", "pin": "髪飾り", "sclera": ["白目R", "白目L"]}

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
