# -*- coding: utf-8 -*-
"""extras.py <作業フォルダ> <番号>=<出力の名前> ...
   extras.py <作業フォルダ> --fullfit      全身の基準画像（00f_full）と基準画像（00_base）の重ね合わせを求め直す（_full_fit.json・_check/full_fit.png）

追加で描かせた絵（揺れ物など。char.json の extras.jobs）を、もとの絵の中の位置へ置く。

描かせた絵は、見本（_ref_<番号>.png = もとの絵のその部分の拡大）と同じ物を、大きく清書したもの。
見本と描かせた絵の間で、同じ模様の点を対応させ（SIFT + RANSAC）、拡大率・回転・位置を求めて、
（模様の少ない小さな絵は点が取れないので、形と色を、大きさを変えながら見本の上で探す）
3 倍の絵と同じ大きさのキャンバスへ置く（<名前>_placed.png）。位置を合わせて描かせるより、位置も質も確実。
見本の範囲を、全身の基準画像（ref の "from": "00f_full"）の上で決めた絵は、00f の座標で置いてから、00 の座標へ写す（full_fit）。

対応が取れないとき（模様の少ない小さな絵など）は、char.json の extras.jobs.<番号>.place = [拡大率, 左, 上]（3 倍の絵での値）で手で置く。
確認用に、もとの絵と重ねて比べる絵を _check/p_<番号>.png に出す（左: もとの絵、中: 置いた絵、右: 交互に重ねた絵）。

付け根の描き足し（char.json の extras.jobs.<番号>.root。書かなければ、しない = 前と同じ）:
  "root": {"poly": [[x, y], …], "cover": ["03_front_hair"], "feather": 6}
  頭に付いた物（ケモ耳など）を描かせると、髪の下へもぐる付け根が、もとの絵より短く・細く描かれることがある（丸い端で終わる）。
  置いた絵は、もとの絵と付け根の形が違うので、正面でも、付け根の端が髪のふちの外に見え、後ろの髪や背景が、すき間からのぞく。
  poly（3 倍の絵の画素。付け根のまわりを囲む多角形）の中を、次のように作り直す:
    - cover の絵（髪だけの絵など。名前は _3x.png を除いた部分）に覆われていない所 = もとの絵で、その物が見えている所は、**もとの絵の画素**にする
      （置いた絵との境目は、feather 画素でなじませる。境目は、もとの絵と置いた絵の両方で、同じ色の面になる所に引く）
    - cover に覆われている所は、置いた絵があればそのまま、無ければ、いちばん近い「見えている所」の色を延ばして塗る（髪の下にかくれる、のりしろ。
      ふちの線・帯が、覆いの下まで続く。"fill": [R, G, B] と書くと、その 1 色で塗る。平らな色で塗ると、帯が、覆いのふちの手前で切れて見えた）
  多角形の辺のうち、物の外形をまたぐ辺は、背景（もとの絵で透明な所）か、cover の下に置く（もとの絵の、別の物を拾わないように）。
  多角形は、rootgrid.py（置いた絵と、もとの絵の、外形の端の差の数字と、目盛りつきの絵）で決め、モデルの正面・左右いっぱいで確かめる。

置いたあとの仕上げ（どちらも、書かなければ、しない = 前と同じ。置く → bg_key → patch → root → extend_top の順）:
  "bg_key": {"rgb": [R, G, B], "near": 22, "far": 55, "despill": true, "largest": true}
    画像生成が、背景を透明にせず、単色（ref.bg の色など）で返したとき、その色を抜く。色の距離が near 以下は透明、far 以上は不透明、
    その間はなめらかに。despill: ふちに残る背景の色を、不透明度で割り戻して取る。largest: いちばん大きい塊（と、そのまわり 2 画素）だけ残す。
  "patch": {"onto": "_orig_53", "boxes": [[x0, y0, x1, y1], …], "where": {…}, "grow": 12, "feather": 3, "gain": 1.2}
    描かせた絵（置いた絵）を、そのまま使わず、もとの絵（作業フォルダの <onto>_3x.png）の一部だけを、描かせた絵で置き換える。
    「飾りを取り除いた体」を描かせると、取り除いた物のほかに、文字・柄・すその線が少しずつ変わる。取り除いた物の所だけを置き換えれば、ほかは、もとのまま。
    置き換える所: boxes（3 倍の絵の画素）の中で、もとの絵の色が where に当たる画素を、grow 画素広げ、feather 画素ぼかし、gain 倍した重み（1 で頭打ち）。
    where: {"alpha_gt": 128, "rgb_gt": [R, G, B], "rgb_lt": [R, G, B], "minus_gt": [[ch1, ch2, 差], …]}（どれも省略できる。ch は 0 = R・1 = G・2 = B。
    rgb_gt・rgb_lt で、条件を付けない色は -1・256 と書く）。色の代わりに "poly": [[x, y], …] で、置き換える所を多角形で決めることもできる。
    不透明度は、もとの絵のまま。
"""
import sys, os, json
import numpy as np
import cv2
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # python -I では、このフォルダが読み込み先に入らない
from charfmt import with_defaults

sys.stdout.reconfigure(encoding="utf-8"); sys.stderr.reconfigure(encoding="utf-8")
CHAR = with_defaults(json.load(open(os.environ["CHARCFG"], encoding="utf-8")) if os.environ.get("CHARCFG") else {})   # "format": 2 なら初期値を入れる（charfmt.py）
JOBS = (CHAR.get("extras") or {}).get("jobs") or {}


def premult(im):
    a = im[..., 3:4].astype(np.float32) / 255
    return np.dstack([im[..., :3].astype(np.float32) * a, a * 255])


def unpremult(pm):
    a = pm[..., 3:4] / 255
    rgb = np.where(a > 1e-4, pm[..., :3] / np.maximum(a, 1e-4), 0)
    return np.clip(np.dstack([rgb, pm[..., 3:4]]), 0, 255).astype(np.uint8)


def on_gray(rgba, bg=128):
    a = rgba[..., 3:4].astype(np.float32) / 255
    return (rgba[..., :3].astype(np.float32) * a + bg * (1 - a)).astype(np.uint8)


def add_root(res, base, root, work):
    """付け根を、もとの絵から描き足す（extras.jobs.<番号>.root。冒頭の説明）。res・base は RGBA（置く絵の大きさ。base は、比べる相手 cmp_base）"""
    H, W = res.shape[:2]
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [np.int32(np.round(np.array(root["poly"], np.float32)))], 255)
    inp = m > 0
    cov = np.zeros((H, W), bool)
    for c in root.get("cover", []):
        cp = os.path.join(work, c + "_3x.png")
        if not os.path.isfile(cp):
            sys.exit("extras.jobs の root.cover の絵がありません: " + cp)
        ca = np.asarray(Image.open(cp).convert("RGBA"))[..., 3] > 128
        cov[:min(H, ca.shape[0]), :min(W, ca.shape[1])] |= ca[:H, :W]   # 置く絵より小さい（canvas_h・00f）ときは、はみ出した所を覆いなしに
    cov = cv2.dilate(cov.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0          # 覆いのふちの線・帯を、拾わない
    pa = res[..., 3].astype(np.float32) / 255
    ba = base[..., 3].astype(np.float32) / 255
    vis = inp & ~cov
    src = vis & (ba > 0.9)
    if not src.any():
        sys.exit("extras.jobs の root.poly の中に、もとの絵の見えている所がありません")
    f = float(root.get("feather", 6))
    w = cv2.GaussianBlur(inp.astype(np.float32), (0, 0), f) if f > 0 else inp.astype(np.float32)
    w = np.where(pa > 0.02, w, inp.astype(np.float32)) * vis                       # 置いた絵のある所だけ、境目をなじませる
    out = premult(res) * (1 - w[..., None]) + premult(base) * w[..., None]
    hid = inp & cov & (pa < 0.5)                                                   # 覆いの下で、置いた絵が無い所
    if root.get("fill"):
        out[hid] = np.concatenate([np.array(root["fill"], np.float32), [255.0]])
        how = "色 %s" % [int(v) for v in root["fill"]]
    elif hid.any():
        # いちばん近い「もとの絵から取った所」の色を延ばす（置いた絵の色は、延ばさない: 付け根の丸い端の、濃い輪郭線が、黒いくさびになって延びた）
        ys, xs = np.where(inp)
        y0, y1, x0, x1 = max(0, ys.min() - 8), min(H, ys.max() + 9), max(0, xs.min() - 8), min(W, xs.max() + 9)
        sub = out[y0:y1, x0:x1]
        known = (sub[..., 3] > 250) & src[y0:y1, x0:x1] & (w[y0:y1, x0:x1] > 0.98)
        _, lab = cv2.distanceTransformWithLabels((~known).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        lut = np.zeros((int(lab.max()) + 1, 2), np.int32)
        lut[lab[known]] = np.argwhere(known)
        hy, hx = np.where(hid[y0:y1, x0:x1])
        sy, sx = lut[lab[hy, hx]].T
        sub[hy, hx] = sub[sy, sx]
        how = "近くの色を延ばした"
    else:
        how = "なし"
    print("  root: もとの絵から %d 画素、覆いの下の塗り %d 画素（%s）" % (int((w > 0.5).sum()), int(hid.sum()), how))
    return unpremult(np.clip(out, 0, 255))


def bg_key(res, k):
    """単色の背景を抜く（extras.jobs.<番号>.bg_key。冒頭の説明）。res は RGBA（uint8）"""
    s = res.astype(np.float32)
    bg = np.array(k["rgb"], np.float32)
    near, far = float(k.get("near", 22)), float(k.get("far", 55))
    dist = np.sqrt(((s[..., :3] - bg) ** 2).sum(2))
    al = np.clip((dist - near) / (far - near), 0, 1) * (s[..., 3] / 255.0)
    if k.get("despill", True):
        ka = al[..., None]                                   # ふちに残る背景の色を、不透明度で割り戻す
        rgb = np.where(ka > 0.02, (s[..., :3] - bg * (1 - ka)) / np.maximum(ka, 0.02), 0)
    else:
        rgb = s[..., :3]
    out = np.dstack([np.clip(rgb, 0, 255), al * 255])
    cnt = 1
    if k.get("largest", True):
        cnt, lab, st, _ = cv2.connectedComponentsWithStats((al > 0.5).astype(np.uint8))
        if cnt > 2:                                          # 小さな切れ端を除く（いちばん大きい塊と、そのまわり 2 画素だけ残す）
            big = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
            out[..., 3] *= cv2.dilate((lab == big).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    print("  bg_key: 背景の色 %s を抜いた（塊 %d）" % ([int(v) for v in k["rgb"]], max(0, cnt - 1)))
    return out.astype(np.uint8)


def patch(res, p, work):
    """もとの絵の一部だけを、描かせた絵で置き換える（extras.jobs.<番号>.patch。冒頭の説明）。res は置いた絵（RGBA）"""
    op = os.path.join(work, p["onto"] + "_3x.png")
    if not os.path.isfile(op):
        sys.exit("extras.jobs の patch.onto の絵がありません: " + op)
    o = np.asarray(Image.open(op).convert("RGBA")).astype(np.float32)
    H, W = res.shape[:2]
    if o.shape[:2] != (H, W):
        sys.exit("extras.jobs の patch.onto の絵の大きさ %s が、置いた絵 %s と違います" % (o.shape[1::-1], (W, H)))
    n = res.astype(np.float32)
    m = np.zeros((H, W), np.uint8)
    if p.get("poly"):
        cv2.fillPoly(m, [np.int32(np.round(np.array(p["poly"], np.float32)))], 1)
    else:
        wh = p.get("where") or {}
        sel = o[..., 3] > float(wh.get("alpha_gt", 128))
        for c in range(3):
            if "rgb_gt" in wh:
                sel &= o[..., c] > float(wh["rgb_gt"][c])
            if "rgb_lt" in wh:
                sel &= o[..., c] < float(wh["rgb_lt"][c])
        for c1, c2, v in wh.get("minus_gt", []):
            sel &= o[..., c1] - o[..., c2] > float(v)
        for x0, y0, x1, y1 in p["boxes"]:
            m[y0:y1, x0:x1] = sel[y0:y1, x0:x1]
    g = int(p.get("grow", 12))
    if g > 0:
        m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * g + 1, 2 * g + 1)))
    f = float(p.get("feather", 3))
    w = (cv2.GaussianBlur(m.astype(np.float32), (0, 0), f) if f > 0 else m.astype(np.float32))[..., None]
    w = np.clip(w * float(p.get("gain", 1.0)), 0, 1)
    out = o.copy()
    out[..., :3] = o[..., :3] * (1 - w) + n[..., :3] * w
    print("  patch: %s の %d 画素を、描かせた絵で置き換えた" % (p["onto"], int((w[..., 0] > 0.5).sum())))
    return np.clip(out, 0, 255).astype(np.uint8)


def register(gen, ref):
    """描かせた絵 gen（RGBA）→ 見本 ref（RGB）への相似変換（2x3）と、対応した点の数"""
    g = cv2.cvtColor(on_gray(gen), cv2.COLOR_RGB2GRAY)
    r = cv2.cvtColor(ref, cv2.COLOR_RGB2GRAY)
    best = (None, 0)
    for sc in (1.0, 0.5):                                   # 大きさがかなり違うときのため、縮めた絵でも試す
        g2 = cv2.resize(g, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA) if sc != 1 else g
        sift = cv2.SIFT_create(nfeatures=6000, contrastThreshold=0.02)
        k1, d1 = sift.detectAndCompute(g2, None)
        k2, d2 = sift.detectAndCompute(r, None)
        if d1 is None or d2 is None or len(k1) < 8 or len(k2) < 8:
            continue
        m = cv2.BFMatcher().knnMatch(d1, d2, k=2)
        good = [a for a, b in (p for p in m if len(p) == 2) if a.distance < 0.78 * b.distance]
        if len(good) < 8:
            continue
        p1 = np.float32([k1[a.queryIdx].pt for a in good]) / sc
        p2 = np.float32([k2[a.trainIdx].pt for a in good])
        M, inl = cv2.estimateAffinePartial2D(p1, p2, method=cv2.RANSAC, ransacReprojThreshold=6.0, maxIters=5000, confidence=0.999)
        n = int(inl.sum()) if inl is not None else 0
        if M is not None and n > best[1]:
            best = (M, n)
    return best


def register_shape(gen, ref):
    """模様の少ない小さな絵（花・リボン・玉の並びなど）用: 描かせた絵の形と色を、大きさを変えながら見本の上で探す（回転なし）。
    戻り値は、相似変換（2x3）と、一致の度合い（-1〜1）"""
    a = gen[..., 3] > 128
    ys, xs = np.where(a)
    bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    g = on_gray(gen)[by0:by1, bx0:bx1]
    m = (a[by0:by1, bx0:bx1] * 255).astype(np.uint8)
    gl = max(g.shape[:2])

    def search(f, scales):
        r = cv2.resize(ref, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        best = (-2, None)
        for sc in scales:
            w, h = int(round(g.shape[1] * sc * f)), int(round(g.shape[0] * sc * f))
            if w < 12 or h < 12 or w > r.shape[1] or h > r.shape[0]:
                continue
            t = cv2.resize(g, (w, h), interpolation=cv2.INTER_AREA)
            tm = cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA)
            res = cv2.matchTemplate(r, t, cv2.TM_CCOEFF_NORMED, mask=tm)
            res[~np.isfinite(res)] = -2
            _, v, _, loc = cv2.minMaxLoc(res)
            if v > best[0]:
                best = (v, (sc, loc[0] / f, loc[1] / f))
        return best

    rl = max(ref.shape[:2])
    f0 = 320.0 / rl
    v, b = search(f0, np.geomspace(0.12 * rl / gl, 1.0 * rl / gl, 60))
    if b is None:
        return None, -2
    f1 = min(1.0, 800.0 / rl)
    v, b = search(f1, b[0] * np.linspace(0.93, 1.07, 29))
    sc, tx, ty = b
    return np.float64([[sc, 0, tx - sc * bx0], [0, sc, ty - sc * by0]]), v


FULL = "00f_full"          # 全身の基準画像（段階 1。頭から足の先まで）


def full_fit(work, force=False):
    """全身の基準画像（00f_full）の 3 倍の絵 → 基準画像（00_base）の 3 倍の絵 への相似変換（2x3）を、重なる所（頭〜太もも）の
    同じ模様の点（SIFT + RANSAC）で求め、<作業フォルダ>/_full_fit.json に残す（あれば、それを使う。force で求め直す）。
    00 は、00f の上の部分を、比率を変えずに大きく清書させた絵なので、倍率と位置だけで重なる（脚・しっぽなど 00 の外の物は、
    00f の上で範囲を決めて描かせ、この変換で 00 の座標へ写して置く。頭身や脚の長さを、推測で決めない）。
    確認の絵: _check/full_fit.png（左: 00、中: 00 の位置へ写した 00f、右: 交互に重ねた絵。ずれていると、ます目の境で線が食い違う）"""
    jp = os.path.join(work, "_full_fit.json")
    if os.path.isfile(jp) and not force:
        return np.float32(json.load(open(jp))["T"])
    def load3(stem):
        p3 = os.path.join(work, stem + "_3x.png")
        if os.path.isfile(p3):
            return Image.open(p3).convert("RGBA"), 1.0
        p1 = os.path.join(work, stem + ".png")
        if not os.path.isfile(p1):
            sys.exit("絵がありません: " + p1)
        return Image.open(p1).convert("RGBA"), 3.0         # 拡大していない絵は、座標を 3 倍に直す
    base, kb = load3("00_base")
    full, kf = load3(FULL)
    # 大きい絵どうしは、点の対応に時間がかかるので、長辺 1600 ほどに縮めて合わせ、倍率を戻す
    fb, ff = min(1.0, 1600.0 / max(base.size)), min(1.0, 1600.0 / max(full.size))
    bs = np.asarray(base.resize((int(base.width * fb), int(base.height * fb)), Image.LANCZOS))
    fs = np.asarray(full.resize((int(full.width * ff), int(full.height * ff)), Image.LANCZOS))
    M, cnt = register(bs, on_gray(fs))                     # 00（縮めた）→ 00f（縮めた）
    if M is None or cnt < 40:
        sys.exit("全身の基準画像（%s）と基準画像（00_base）の重なりが取れません（対応 %d 点）。00 を、00f の上の部分の清書として描き直します" % (FULL, cnt))
    # 3 倍の絵どうしの変換に直す: 00（3 倍）→ 00 縮め → 00f 縮め → 00f（3 倍）
    S1 = np.float64([[fb / kb, 0, 0], [0, fb / kb, 0], [0, 0, 1]])
    S2 = np.float64([[kf / ff, 0, 0], [0, kf / ff, 0], [0, 0, 1]])
    Mb2f = S2 @ np.vstack([M.astype(np.float64), [0, 0, 1]]) @ S1
    T = np.linalg.inv(Mb2f)[:2]                            # 00f（3 倍）→ 00（3 倍）
    sc = float(np.hypot(T[0, 0], T[1, 0]))
    json.dump({"T": T.tolist(), "points": cnt, "scale": sc, "rot_deg": float(np.degrees(np.arctan2(T[1, 0], T[0, 0])))}, open(jp, "w"), indent=1)
    # 確認の絵（縮めて）
    W0, H0 = int(base.width * kb), int(base.height * kb)
    f3 = np.asarray(full.resize((int(full.width * kf), int(full.height * kf)), Image.LANCZOS)) if kf != 1 else np.asarray(full)
    b3 = np.asarray(base.resize((W0, H0), Image.LANCZOS)) if kb != 1 else np.asarray(base)
    wf = cv2.warpAffine(premult(f3), T.astype(np.float32), (W0, H0), flags=cv2.INTER_AREA)
    a = on_gray(b3, 90); b = on_gray(unpremult(np.clip(wf, 0, 255)), 90)
    yy, xx = np.mgrid[0:H0, 0:W0]
    chk = np.where((((xx // 160) + (yy // 160)) % 2 == 0)[..., None], a, b)
    im = Image.fromarray(np.hstack([a, b, chk]))
    im = im.resize((2400, int(im.height * 2400 / im.width)), Image.LANCZOS)
    os.makedirs(os.path.join(work, "_check"), exist_ok=True)
    im.save(os.path.join(work, "_check", "full_fit.png"))
    print("全身の基準画像 → 基準画像: 対応 %d 点、倍率 %.3f、回転 %.2f°、ずらし %.0f,%.0f（3 倍の絵）。00f の高さは、00 の座標で %.0f 画素"
          % (cnt, sc, np.degrees(np.arctan2(T[1, 0], T[0, 0])), T[0, 2], T[1, 2], full.height * kf * sc))
    return np.float32(T)


def main():
    work = sys.argv[1]
    os.makedirs(os.path.join(work, "_check"), exist_ok=True)
    if sys.argv[2:3] == ["--fullfit"]:
        full_fit(work, force=True)
        return
    bad = 0
    for arg in sys.argv[2:]:
        n, out = arg.split("=")
        mir = JOBS.get(n, {}).get("mirror")
        if mir:
            # 左右で対になる物は、片方だけ描かせて、左右を返して使う。{"of": もとの番号, "axis": 返す軸の x（3 倍の絵で）。省略は "around" の絵の左右のまん中}
            srcp = Image.open(os.path.join(work, JOBS[mir["of"]]["out"] + "_placed.png")).convert("RGBA")
            ax = mir.get("axis")
            if ax is None:
                al = np.asarray(Image.open(os.path.join(work, JOBS[mir["around"]]["out"] + "_placed.png")).convert("RGBA"))[..., 3]
                xs = np.where(al.max(0) > 8)[0]
                ax = (xs.min() + xs.max() + 1) / 2.0
            Wm = srcp.width
            fl = srcp.transpose(Image.FLIP_LEFT_RIGHT)          # x -> Wm-1-x。軸 ax で返すには、さらに 2*ax-(Wm-1) だけずらす
            res_ = Image.new("RGBA", srcp.size, (0, 0, 0, 0))
            res_.paste(fl, (int(round(2 * ax - Wm)), 0))
            res_.save(os.path.join(work, out + "_placed.png"))
            print("%s %s: %s を左右に返して置いた（軸 x=%.1f）" % (n, out, JOBS[mir["of"]]["out"], ax))
            continue
        meta = json.load(open(os.path.join(work, "_ref_%s.json" % n)))
        src = os.path.join(work, out + "_3x.png")
        up = 3.0 if os.path.isfile(src) else 1.0            # Real-ESRGAN で拡大した絵があれば、それを置く
        if up == 1.0:
            src = os.path.join(work, out + ".png")
        gen = np.asarray(Image.open(src).convert("RGBA"))
        base = Image.open(os.path.join(work, meta["from"] + "_3x.png")).convert("RGBA")
        W, H = base.size
        TF = None
        if meta["from"] == FULL:
            # 全身の基準画像（00f）の上で範囲を決めた絵: 00f の座標で置いてから、00 の座標へ写す（full_fit）。キャンバスは 00 の大きさで、
            # 下は、00f の足の先まで入る高さ（canvas_h が大きければ、そちら）
            TF = full_fit(work).astype(np.float64)
            full_src = base
            fh = base.height
            base = Image.open(os.path.join(work, "00_base_3x.png")).convert("RGBA")
            W, H = base.size
            H = max(H, int(np.ceil(TF[1, 1] * fh + TF[1, 2])) + 40)
        # canvas_h（3 倍の絵の画素。書かなければ、もとの絵と同じ高さ）: 置く絵の高さ。もとの絵より下へはみ出す物（全身の脚など）を置くとき
        H = max(H, int(JOBS.get(n, {}).get("canvas_h", 0)))
        # 比べる相手（確認の絵と、root の付け根の描き足しに使う）。置く絵と同じ (H, W) にする。00f の絵は、00 の座標へ写して、00 の外を埋める
        #（00 の下の脚・足の先・しっぽも、全身の基準画像と比べられる）。00f でない絵は、下を透明で足す（canvas_h のとき、前は root で落ちた）
        cmp_base = np.zeros((H, W, 4), np.uint8)
        b_ = np.asarray(base)
        cmp_base[:min(H, b_.shape[0]), :min(W, b_.shape[1])] = b_[:H, :W]
        if TF is not None:
            fw_ = unpremult(np.clip(cv2.warpAffine(premult(np.asarray(full_src)), TF.astype(np.float32), (W, H), flags=cv2.INTER_AREA,
                                                   borderMode=cv2.BORDER_CONSTANT, borderValue=0), 0, 255))
            a_ = cmp_base[..., 3:4].astype(np.float32) / 255
            cmp_base = unpremult(np.clip(premult(cmp_base) + premult(fw_) * (1 - a_), 0, 255))
        x0, y0 = meta["box"][0], meta["box"][1]
        manual = JOBS.get(n, {}).get("place")
        if manual:
            # [拡大率, 左, 上]。4 つ書くと [横の拡大率, 縦の拡大率, 左, 上]（描かせた絵の縦横の比が、もとの絵と数 % 違うとき。3 つなら前と同じ）
            # ref の from が 00f_full の絵は、00f_full_3x の座標で書く（そのあと、ほかの絵と同じく、full_fit で 00 の座標へ写す）
            if len(manual) == 4:
                s, s2, tx, ty = manual
            else:
                s, tx, ty = manual; s2 = s
            A = np.float32([[s / up, 0, tx], [0, s2 / up, ty]]); info = "手置き"
        else:
            small = np.asarray(Image.open(os.path.join(work, out + ".png")).convert("RGBA"))
            ref = np.asarray(Image.open(os.path.join(work, "_ref_%s.png" % n)).convert("RGB"))
            M, cnt = register(small, ref)
            how = "対応 %d 点" % cnt
            if M is None or cnt < 40:                       # 模様の少ない絵は、点の対応が当てにならない。形と色で探す
                M, v = register_shape(small, ref)
                how = "形で合わせた（一致 %.2f）" % v
                if M is None or v < 0.25:
                    print("%s %s: 見本との対応が取れません（%s）。extras.jobs.%s.place で手で置いてください" % (n, out, how, n)); bad += 1; continue
            # 描かせた絵 → 見本 → 3 倍の絵。見本は、範囲 box を scale 倍したもの
            A = M.astype(np.float64) / meta["scale"]
            A[0, 2] += x0; A[1, 2] += y0
            A[:, :2] /= up
            A = A.astype(np.float32)
            sc = float(np.hypot(M[0, 0], M[1, 0])) / meta["scale"]
            info = "%s  拡大率 %.3f  回転 %.2f°" % (how, sc, np.degrees(np.arctan2(M[1, 0], M[0, 0])))
            if sc > 1.15 and up == 1.0:
                info += "  ※ 引き伸ばして置いています（先に upscale で拡大すると、線がくっきりします）"
        if TF is not None:
            A = (np.vstack([TF, [0, 0, 1]]) @ np.vstack([A.astype(np.float64), [0, 0, 1]]))[:2].astype(np.float32)
            info += "  → 全身の基準画像から 00 の座標へ"
        sc_net = float(np.hypot(A[0, 0], A[1, 0]))
        placed = cv2.warpAffine(premult(gen), A, (W, H), flags=cv2.INTER_AREA if sc_net < 0.7 else cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        res = unpremult(np.clip(placed, 0, 255))
        if JOBS.get(n, {}).get("bg_key"):
            res = bg_key(res, JOBS[n]["bg_key"])
        if JOBS.get(n, {}).get("patch"):
            res = patch(res, JOBS[n]["patch"], work)
        if JOBS.get(n, {}).get("root"):
            res = add_root(res, cmp_base, JOBS[n]["root"], work)
        if JOBS.get(n, {}).get("extend_top"):
            # extend_top: 画素（3 倍の絵。書かなければ延ばさない）。列ごとに、いちばん上の不透明な所の少し下の色を、上へ延ばす
            #（スカートの後ろに隠れる、脚の上の端。描かせた絵の上の端が、すその下から見えないように。脚のように縦にまっすぐな物だけ）
            # 延ばすのは、上の端がいちばん上の行から 30 画素以内の列だけ（ひざの横・靴のリボンの上など、途中から始まる列は延ばさない）
            N = int(JOBS[n]["extend_top"]); al_ = res[..., 3]
            cols_ = np.where((al_ > 200).any(0))[0]
            tops_ = {int(x_): int(np.argmax(al_[:, x_] > 200)) for x_ in cols_}
            ymin_ = min(tops_.values()) if tops_ else 0
            for x_, y0_ in tops_.items():
                if y0_ > ymin_ + 30:
                    continue
                ys_ = min(res.shape[0] - 1, y0_ + 4); top_ = max(0, y0_ - N)
                res[top_:ys_, x_] = res[ys_, x_]
        Image.fromarray(res).save(os.path.join(work, out + "_placed.png"))
        # 確認: もとの絵・置いた絵・市松に交互に重ねた絵（ずれていると、ます目の境で線が食い違う）
        ys, xs = np.where(res[..., 3] > 8)
        bx = [max(0, xs.min() - 40), max(0, ys.min() - 40), min(W, xs.max() + 40), min(H, ys.max() + 40)]
        a = on_gray(cmp_base[bx[1]:bx[3], bx[0]:bx[2]], 90); b = on_gray(res[bx[1]:bx[3], bx[0]:bx[2]], 90)
        yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
        chk = np.where((((xx // 80) + (yy // 80)) % 2 == 0)[..., None], a, b)
        sheet = np.hstack([a, b, chk])
        im = Image.fromarray(sheet)
        if im.width > 3000:
            im = im.resize((3000, int(im.height * 3000 / im.width)), Image.LANCZOS)
        im.save(os.path.join(work, "_check", "p_%s.png" % n))
        print("%s %s: %s  範囲 %d,%d-%d,%d" % (n, out, info, xs.min(), ys.min(), xs.max(), ys.max()))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
