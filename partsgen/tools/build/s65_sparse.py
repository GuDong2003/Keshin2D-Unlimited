# -*- coding: utf-8 -*-
# build2.py の段階: 切り出した絵（Sparse）と、その置き方
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 1414〜1441 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）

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
