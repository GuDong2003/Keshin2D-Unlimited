# -*- coding: utf-8 -*-
"""hairlayers.py <hairlayers.json>   髪を「重ねる層（ミルフィーユ）」で作る（char.json の hair.<部分>.layers。書かなければ使わない）

前の方式（hairdraw.py の design → parts → draw → locks）は、見えている髪を、重ならないように切り分ける（平面のパズル）。
揺れると穴が開き、すき間を埋める細い束・ふた・切り取りを、あとから足すことになった（usagi: 28 枚の房と 9 種類の手直し）。
この方式は、Live2D の作り方と同じに、揺れない土台（頭頂・後頭部）の上に、揺れる房を、決めた重ね順で重ねる:
  1. 層ごとに、基準画像（00_base_3x.png）のその範囲（box）を切り出して、その層 1 つだけを大きく描かせる（hairdraw.py guide・draw）。
     渡す絵は、切り出した基準画像（chara.png）と、描く層を薄いピンクで示した目印（guide.png）。指示文は codex/hair_layer.txt
  2. 描かせた絵を 2 倍にして（Real-ESRGAN）、範囲の大きさへ戻し、そのまま置く。形は変えない（倍率・引き伸ばし・すき間を詰める変形をしない）。
     ずれだけを、基準画像と色が合う所で、±12 画素の中で探して直す（"align": false で、直さない）
  3. "mirror": {"of": 層の名前, "axis": x} の層は、描かせない。もとの層を、x = axis で左右に返して置く（根元・毛先も返す）
  4. 重ね順は、"z"（小さいほど奥。同じなら書いた順）。"role": "base" の層は、揺れない土台（前: 頭頂の下地、後ろ: 後頭部）
  5. 揺れの軸（"root"・"tip"。3 倍の絵の座標）は、書いてあればそのまま。無ければ、絵の上の端・下の端から出す
出力: <out>/hair_locks.json（前の hairlocks.py・hairclumps.py と同じ形。モデルの書き出し（build2.py）は、そのまま読む）、
      <out>/<id>.png、<out>/_layers_sheet_<部分>.png（層ごとの絵・名前・z・揺れの軸）、<out>/_layers_overlay.png（左: 基準画像、中: 層を重ねた絵、右: 違い）

層の設定（char.json の hair.<部分>.layers の 1 つ）:
  {"name": 名前, "id": 作業の名前（英数字。省略で <部分>_lNN）, "role": "base" | "clump", "g": "bangs" | "side" | "back",
   "z": 重ね順, "box": [x0, y0, x1, y1]（3 倍の絵。描かせる範囲。Codex の絵の縦横比 1:1・2:3・3:2 に合うよう、まわりへ広げて使う）,
   "guide_poly": [[x, y], ...]（描く層の、おおよその範囲）, "root": [x, y], "tip": [x, y], "note": この層だけの描き方の注文, "align": true}
"""
import sys, os, json, math, subprocess
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

for _f in (sys.stdout, sys.stderr):
    try:
        _f.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = [(1024, 1024), (1024, 1536), (1536, 1024)]


def resolve(part, layers):
    """層の設定を、そろえる（id・z・描かせる大きさ size・広げた範囲 ebox）。mirror の層は、そのまま（もとの層は、あとで探す）"""
    out = []
    for i, L in enumerate(layers):
        e = dict(L); e['part'] = part; e.setdefault('z', i + 1); e['order'] = i
        e.setdefault('role', 'clump'); e.setdefault('g', 'back' if part == 'back' else 'side')
        if e.get('mirror'):
            out.append(e); continue
        e.setdefault('id', '%s_l%02d' % (part, i))
        x0, y0, x1, y1 = [float(v) for v in e['box']]; w, h = x1 - x0, y1 - y0
        size = tuple(e.get('size') or min(SIZES, key=lambda s: abs(math.log((s[0] / s[1]) / (w / h)))))
        ar = size[0] / float(size[1])
        if w / h < ar:
            nw = h * ar; x0 -= (nw - w) / 2; x1 = x0 + nw
        else:
            nh = w / ar; y0 -= (nh - h) / 2; y1 = y0 + nh
        e['ebox'] = [int(round(v)) for v in (x0, y0, x1, y1)]; e['size'] = [int(size[0]), int(size[1])]
        out.append(e)
    return out


def crop_base(base_rgba, ebox, size, bg):
    """基準画像（3 倍）の ebox を、背景色に重ねて切り出し、size にする（範囲は、絵の外へ出てもよい。外は背景色）"""
    x0, y0, x1, y1 = ebox
    b = Image.new('RGBA', base_rgba.size, tuple(bg) + (255,)); b.alpha_composite(base_rgba)
    out = Image.new('RGB', (x1 - x0, y1 - y0), tuple(bg)); out.paste(b.convert('RGB'), (-x0, -y0))
    return out.resize(tuple(size), Image.LANCZOS)


def guide_image(chara, e):
    """目印: chara の上に、描く層の範囲（guide_poly）を、薄いピンク（下の線が読める濃さ）と、点線の枠で示す"""
    x0, y0, x1, y1 = e['ebox']; s = e['size'][0] / float(x1 - x0)
    g = chara.convert('RGBA')
    poly = e.get('guide_poly')
    if poly:
        pts = [((px - x0) * s, (py - y0) * s) for px, py in poly]
        ov = Image.new('RGBA', g.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
        d.polygon(pts, fill=(255, 70, 160, 72))
        g.alpha_composite(ov)
        d = ImageDraw.Draw(g)
        for k in range(len(pts)):
            (ax, ay), (bx, by) = pts[k], pts[(k + 1) % len(pts)]
            n = max(1, int(math.hypot(bx - ax, by - ay) / 14))
            for j in range(0, n, 2):                                    # 点線
                t0, t1 = j / float(n), min(1.0, (j + 1) / float(n))
                d.line([(ax + (bx - ax) * t0, ay + (by - ay) * t0), (ax + (bx - ax) * t1, ay + (by - ay) * t1)], fill=(230, 0, 120, 255), width=3)
    return g.convert('RGB')


def font(size):
    for p in (r"C:\Windows\Fonts\meiryo.ttc", r"C:\Windows\Fonts\YuGothM.ttc", r"C:\Windows\Fonts\msgothic.ttc"):
        if os.path.isfile(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


def upscale2(srcs, tmp):
    """描かせた層の絵を、Real-ESRGAN で 2 倍に（upscale.py）。もう作ってあれば使う（前の hairlocks.py から移した。中身は同じ）"""
    os.makedirs(tmp, exist_ok=True)
    need = []
    for s in srcs:
        d = os.path.join(tmp, os.path.splitext(os.path.basename(s))[0] + '_2x.png')
        if not os.path.isfile(d) or os.path.getmtime(d) < os.path.getmtime(s):
            need.append(s)
    if need:
        r = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'upscale.py')] + need + ['--scale', '2', '--out', tmp, '--force'])
        if r.returncode:
            sys.exit('拡大に失敗しました')
    return {s: os.path.join(tmp, os.path.splitext(os.path.basename(s))[0] + '_2x.png') for s in srcs}


def premult_resize(img, size):
    pm = img.astype(np.float32).copy(); pm[..., :3] *= pm[..., 3:4] / 255
    o = cv2.resize(pm, size, interpolation=cv2.INTER_AREA if size[0] < img.shape[1] else cv2.INTER_LANCZOS4)
    a = np.maximum(o[..., 3:4], 1e-3) / 255
    o[..., :3] = np.clip(o[..., :3] / a, 0, 255); o[..., 3] = np.clip(o[..., 3], 0, 255)
    return o


def find_shift(img, ref, r=24):
    """描かせた層（img: RGBA float、ebox の大きさ）を、基準画像の同じ範囲（ref: RGB）に合わせる、ずれだけを探す（半分の大きさで）。
    描いた層の不透明な所のうち、基準画像と色が近い画素の割合が、いちばん多いずれ。倍率は変えない"""
    h, w = img.shape[:2]
    a = cv2.resize((img[..., 3] > 128).astype(np.float32), (w // 2, h // 2), interpolation=cv2.INTER_AREA) > 0.5
    c = cv2.resize(img[..., :3], (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    R = cv2.resize(ref.astype(np.float32), (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    best = (-1, 0, 0)
    for dy in range(-r // 2, r // 2 + 1):
        for dx in range(-r // 2, r // 2 + 1):
            M = np.float32([[1, 0, dx], [0, 1, dy]])
            a2 = cv2.warpAffine(a.astype(np.float32), M, (w // 2, h // 2)) > 0.5
            c2 = cv2.warpAffine(c, M, (w // 2, h // 2))
            same = a2 & (np.abs(c2 - R).max(-1) < 28)
            v = same.sum() / max(a2.sum(), 1) - 0.004 * (abs(dx) + abs(dy))
            if v > best[0]:
                best = (v, dx, dy)
    return best[1] * 2, best[2] * 2, best[0]


def auto_axis(a, x0, y0):
    """揺れの軸（書いていないとき）: 根元 = 上の端の行の、まん中。毛先 = いちばん下の画素"""
    ys, xs = np.where(a > 128)
    top = ys.min(); band = xs[ys < top + max(6, (ys.max() - top) * 0.04)]
    bot = ys.max(); bx = xs[ys > bot - 6]
    return [float(x0 + band.mean()), float(y0 + top)], [float(x0 + bx.mean()), float(y0 + bot)]


def clip_base_gaps(placed, bn, clump_names, opt, out):
    """前の土台（頭頂ベース）の、前髪のすき間からおでこへのぞく所を、透明にする（char.json の hair_base_clip_gaps。"format": 2 の初期値に入っている）。
    土台は、前髪の裏を埋めるための物なのに、おでこまで下りて描かれると、前髪の毛先どうしのすき間から、髪の色（紫など）がのぞき、
    おでこが髪の色に染まって見える（akuma。usagi は erase を 3 つ書いてしのいでいた）。
    やり方: 前の房（前髪・横髪）の無い所のうち、髪のシルエットの左右の幅の中で、下の端（顔の側）とつながる所 = おでこと、毛先どうしのすき間。
    そこを margin 画素ふくらませ、feather 画素ぼかして、土台から抜く。頭の外側（背景）は、幅の外なので、たどらない（頭頂の外周を削らない）。
    土台に erase を書いた層（usagi）は、"clip_gaps": true と書かない限り、しない（前と同じ）。"clip_gaps": false でも、しない"""
    img, bx0, by0, root, tip, be = placed[bn]
    cg = be.get('clip_gaps')
    if cg is False or (cg is None and be.get('erase')):
        print('  %-12s おでこのくり抜き: しない（%s）' % (bn, 'clip_gaps: false' if cg is False else 'erase を書いた層'))
        return
    margin, feather = int(opt.get('margin', 24)), float(opt.get('feather', 12))
    boxes = [(placed[n][1], placed[n][2], placed[n][1] + placed[n][0].shape[1], placed[n][2] + placed[n][0].shape[0]) for n in [bn] + clump_names]
    X0, Y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    X1, Y1 = max(b[2] for b in boxes), max(b[3] for b in boxes) + 40
    W, H = X1 - X0, Y1 - Y0
    base_a = np.zeros((H, W), np.float32); clump_a = np.zeros((H, W), np.float32)
    base_a[by0 - Y0:by0 - Y0 + img.shape[0], bx0 - X0:bx0 - X0 + img.shape[1]] = img[..., 3] / 255
    for n in clump_names:
        ci, cx0, cy0 = placed[n][0], placed[n][1], placed[n][2]
        sl = (slice(cy0 - Y0, cy0 - Y0 + ci.shape[0]), slice(cx0 - X0, cx0 - X0 + ci.shape[1]))
        clump_a[sl] = np.maximum(clump_a[sl], ci[..., 3] / 255)
    hair = (base_a > 0.5) | (clump_a > 0.5)
    in_span = np.zeros((H, W), bool)
    rows = np.where(hair.any(1))[0]
    last = None
    for y in range(H):
        if hair[y].any():
            xs = np.where(hair[y])[0]; last = (xs.min(), xs.max())
        if last is not None and y >= rows.min():
            in_span[y, last[0]:last[1] + 1] = True               # 髪の下の余白の行は、すぐ上の行の幅のまま延ばす
    free = ((clump_a <= 0.5) & in_span).astype(np.uint8)
    n_, lab = cv2.connectedComponents(free, connectivity=4)
    # 起点: 土台の下の端より下の、髪の幅の中の空き（顔の側）。そこから、前の房の無い所をたどって、つながる所（おでこ・毛先どうしのすき間）
    yb = int(np.where((base_a > 0.5).any(1))[0].max()) + 1
    low = np.unique(lab[yb:][free[yb:] > 0])
    fore = np.isin(lab, low[low > 0])
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * margin + 1,) * 2)
    cut = cv2.dilate(fore.astype(np.uint8), k).astype(np.float32)
    if feather > 0:
        cut = cv2.GaussianBlur(cut, (0, 0), feather)
    cut_b = cut[by0 - Y0:by0 - Y0 + img.shape[0], bx0 - X0:bx0 - X0 + img.shape[1]]
    a0 = img[..., 3].copy()
    img[..., 3] = a0 * (1 - cut_b)
    gone = int(((a0 > 128) & (img[..., 3] <= 128)).sum())
    print('  %-12s おでこのくり抜き: 前髪のすき間から、おでこへのぞく所を %d 画素 透明にした（margin %d・feather %.0f）' % (bn, gone, margin, feather))
    # 確認の絵: 左 = 切る前、中 = 切ったあと、右 = 赤が切った所（背景は緑）
    def on_bg(a, rgb):
        return rgb * (a[..., None] / 255) + np.array([140, 200, 150], np.float32) * (1 - a[..., None] / 255)
    rgb = img[..., :3]                                              # 色は、不透明度を掛けていない色
    before, after = on_bg(a0, rgb), on_bg(img[..., 3], rgb)
    red = before.copy(); m_ = (a0 > 128) & (img[..., 3] <= 128); red[m_] = red[m_] * 0.4 + np.array([255, 0, 0]) * 0.6
    sheet = np.hstack([before, np.full((img.shape[0], 8, 3), 255.0), after, np.full((img.shape[0], 8, 3), 255.0), red])
    s_ = 1800.0 / sheet.shape[1]
    Image.fromarray(np.clip(sheet, 0, 255).astype(np.uint8)).resize((1800, int(sheet.shape[0] * s_)), Image.LANCZOS).save(os.path.join(out, '_layers_base_clip.png'))


def main():
    cfg_p = sys.argv[1]
    cfg = json.load(open(cfg_p, encoding='utf-8'))
    base_dir = os.path.dirname(os.path.abspath(cfg_p))
    out = os.path.join(base_dir, cfg.get('out', 'layers'))
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        if f.endswith('.png') and not f.startswith('_'):
            os.remove(os.path.join(out, f))
    sys.path.insert(0, HERE)
    base = Image.open(cfg['base']).convert('RGBA')
    baseA = np.asarray(base).astype(np.float32)
    bg = cfg.get('ref_bg', [157, 184, 160])
    HR, BY = float(cfg['head_r']), float(cfg['bangs_tip_y'])
    man = {}
    placed = {}                                                  # 名前 → (RGBA float, x, y, root, tip)
    sheet_rows = {}
    for part, layers in cfg['parts'].items():
        print('[%s]' % part)
        L = resolve(part, layers)
        srcs = [os.path.join(cfg['src'], e['id'] + '.png') for e in L if not e.get('mirror')]
        miss = [s for s in srcs if not os.path.isfile(s)]
        if miss:
            sys.exit('描かせた絵がありません（先に hairdraw.py draw を）: ' + ' '.join(miss))
        up = upscale2(srcs, os.path.join(out, '_2x'))
        for e in L:
            if e.get('mirror'):
                continue
            x0, y0, x1, y1 = e['ebox']; w, h = x1 - x0, y1 - y0
            g = np.asarray(Image.open(up[os.path.join(cfg['src'], e['id'] + '.png')]).convert('RGBA')).astype(np.float32)
            img = premult_resize(g, (w, h))
            dx = dy = 0
            if e.get('align', True):
                ref = np.asarray(crop_base(base, e['ebox'], (w, h), bg)).astype(np.float32)
                dx, dy, v = find_shift(img, ref, int(e.get("align_r", 24)))
                print('  %-12s %s  ずれ %+d,%+d（色が合う割合 %.2f）' % (e['name'], e['id'], dx, dy, v))
            if dx or dy:
                img = cv2.warpAffine(img, np.float32([[1, 0, dx], [0, 1, dy]]), (w, h))
            # "patch_base": [{"poly": [[x, y], ...], "feather": 画素, "white": 230, "white_grow": 9, "inpaint_r": 9, "shift": [dx, dy], "ring_px": 0}]（3 倍の絵の座標。書かなければしない）:
            # その範囲を、基準画像（00_base_3x）の絵で置き換える（描かせた絵で、毛束の根元・輪郭線が、薄く消えていた所）。
            # 範囲に入った、髪でない白い物（髪留めの白い顔とその輪郭線。white より明るい所を white_grow 画素ふくらませた所）は、まわりの髪の色で埋める
            #（髪留めの裏へ、髪が続く。差し込み代）。mirror の層には、返した形で効く
            for pb in e.get('patch_base') or []:
                mk = np.zeros((h, w), np.uint8)
                cv2.fillPoly(mk, [np.round(np.array(pb['poly'], np.float32) - [x0, y0]).astype(np.int32)], 255, lineType=cv2.LINE_AA)
                mf = mk.astype(np.float32) / 255
                if float(pb.get('feather', 2)) > 0:
                    mf = cv2.GaussianBlur(mf, (0, 0), float(pb.get('feather', 2)))
                bc = np.asarray(crop_base(base, e['ebox'], (w, h), bg)).astype(np.float32)
                ba = np.zeros((h, w), np.float32)
                bA = np.asarray(base)[..., 3].astype(np.float32)
                yy0, xx0 = max(0, y0), max(0, x0)
                ba[yy0 - y0:min(bA.shape[0], y1) - y0, xx0 - x0:min(bA.shape[1], x1) - x0] = bA[yy0:min(bA.shape[0], y1), xx0:min(bA.shape[1], x1)] / 255
                # 白い物は、範囲の外も含めて全部を埋める所にする（範囲の中だけにすると、すぐ外の白から、白い色が、埋めた所へ流れ込んだ）。
                # 背景（基準画像の透明な所）も、埋める色の手がかりにしない
                wht = (bc.min(-1) > float(pb.get('white', 230))) & (ba > 0.5)
                # 大きな白い面だけ（髪留めの顔）。輪郭線のふちの、細い白い光は、白い物に入れない（入れると、輪郭線がぎざぎざに欠けた）
                nW, lW, sW, _ = cv2.connectedComponentsWithStats(wht.astype(np.uint8), connectivity=4)
                wht = np.isin(lW, [k for k in range(1, nW) if sW[k, cv2.CC_STAT_AREA] >= int(pb.get('white_area', 1500))])
                if int(pb.get('ring_px', 0)) > 0:
                    # ring_px（書かなければ 0）: 白い面のまわりの、暗い輪郭線（髪留めのふち）も、埋める所に入れる（この画素まで）。
                    # 入れないと、埋めた所に、ふちの紫が流れ込み、髪留めが少し動くと、そのまわりに紫のかたまりがのぞく
                    rk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(pb['ring_px']) + 1,) * 2)
                    lumb = bc @ np.array([0.299, 0.587, 0.114], np.float32)
                    wht = wht | ((cv2.dilate(wht.astype(np.uint8), rk) > 0) & (lumb < float(pb.get('ring_lum', 160))) & (ba > 0.5))
                wht = cv2.dilate(wht.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(pb.get('white_grow', 9)) + 1,) * 2)) > 0
                fill = cv2.inpaint(np.clip(bc, 0, 255).astype(np.uint8), (wht | (ba < 0.5)).astype(np.uint8), int(pb.get('inpaint_r', 9)), cv2.INPAINT_TELEA).astype(np.float32)
                bc = np.where(wht[..., None], fill, bc); ba = np.where(wht, 1.0, ba)
                if pb.get('shift'):
                    # shift: [dx, dy]（書かなければ 0）: 写す基準画像の絵を、ずらす（描かせた絵の線と、つなぎ目で、ぴったり合わせる）
                    Ms = np.float32([[1, 0, float(pb['shift'][0])], [0, 1, float(pb['shift'][1])]])
                    bc = cv2.warpAffine(bc, Ms, (w, h), borderMode=cv2.BORDER_REPLICATE); ba = cv2.warpAffine(ba, Ms, (w, h))
                # 範囲の中は、描かせた絵を、基準画像の絵に置き換える（重ねるのではない。描かせた絵の、薄く消えかけた根元が残らない）
                pa = ba * mf
                na = pa + img[..., 3] / 255 * (1 - mf)
                img[..., :3] = np.where(na[..., None] > 1e-4, (bc * pa[..., None] + img[..., :3] * (img[..., 3:4] / 255) * (1 - mf[..., None])) / np.maximum(na[..., None], 1e-4), img[..., :3])
                img[..., 3] = na * 255
            # "erase": [{"poly": [[x, y], ...], "feather": 画素}]（3 倍の絵の座標。書かなければ消さない）: 描いた層の、その範囲を透明にする
            #（髪留めの外へのぞく、根元の描き足しなど）。mirror の層には、返した形で効く
            for er in e.get('erase') or []:
                mk = np.zeros((h, w), np.uint8)
                cv2.fillPoly(mk, [np.round(np.array(er['poly'], np.float32) - [x0, y0]).astype(np.int32)], 255, lineType=cv2.LINE_AA)
                mf = mk.astype(np.float32) / 255
                if er.get('feather', 8) > 0:
                    mf = cv2.GaussianBlur(mf, (0, 0), float(er.get('feather', 8)))
                img[..., 3] *= 1 - mf
            # "trim_top": {"px": 画素, "feather": 画素, "x": [x0, x1]}（書かなければしない）: 列ごとに、上の端を px だけ下げる（形の丸みに沿って、内側へ）。
            # 上の端の feather 画素は、だんだん透明に。土台（後頭部）の上の端が、下を向いたとき、頭頂の土台の上から、二重の線になってのぞくのを防ぐ
            tt = e.get('trim_top')
            if tt:
                a_ = img[..., 3]; px_, fe_ = float(tt.get('px', 50)), max(1.0, float(tt.get('feather', 20)))
                xr_ = tt.get('x', [x0, x1])
                yy_ = np.arange(h, dtype=np.float32)[:, None]
                top_ = np.where((a_ > 128).any(0), np.argmax(a_ > 128, axis=0), h).astype(np.float32)[None, :]
                ramp_ = np.clip((yy_ - (top_ + px_)) / fe_, 0, 1)
                cols_ = (np.arange(w) + x0 >= xr_[0]) & (np.arange(w) + x0 < xr_[1])
                img[..., 3] = np.where(cols_[None, :], a_ * ramp_, a_)
            if not (img[..., 3] > 128).any():
                sys.exit('%s: 描かせた絵に、不透明な所がありません' % e['name'])
            root, tip = auto_axis(img[..., 3], x0, y0)
            root = [float(v) for v in e['root']] if e.get('root') else root
            tip = [float(v) for v in e['tip']] if e.get('tip') else tip
            placed[e['name']] = (img, x0, y0, root, tip, e)
        for e in L:
            if not e.get('mirror'):
                continue
            src = placed.get(e['mirror']['of'])
            if not src:
                sys.exit('%s: mirror の of（%s）が、ありません（mirror でない、同じ部分の層の名前を書きます）' % (e['name'], e['mirror']['of']))
            img, x0, y0, root, tip, se = src
            ax = float(e['mirror'].get('axis', cfg['center_x']))
            w = img.shape[1]
            nx0 = int(round(2 * ax - (x0 + w)))                     # 画素 x → 2・axis − x − 1。左の端は 2・axis − (x0 + w)
            mi = img[:, ::-1].copy()
            mr = [2 * ax - root[0], root[1]]; mt = [2 * ax - tip[0], tip[1]]
            ee = dict(se, **{k: v for k, v in e.items() if k not in ('mirror',)}); ee['id'] = se['id'] + '_m'
            placed[e['name']] = (mi, nx0, y0, e.get('root') or mr, e.get('tip') or mt, ee)
            print('  %-12s %s を、x=%.0f で左右に返した' % (e['name'], e['mirror']['of'], ax))
        # 重ね順: z、同じなら書いた順
        names = [e['name'] for e in sorted(L, key=lambda e: (e['z'], e['order']))]
        bases = [n for n in names if placed[n][5].get('role') == 'base']
        if len(bases) > 1:
            sys.exit('%s: role "base" の層は、1 つだけにします（%s）' % (part, '・'.join(bases)))
        if part == 'front' and bases and isinstance(cfg.get('base_clip_gaps'), dict):
            clip_base_gaps(placed, bases[0], [n for n in names if n not in bases], cfg['base_clip_gaps'], out)
        ents = []
        for n in names:
            img, x0, y0, root, tip, e = placed[n]
            a = img[..., 3]
            ys, xs = np.where(a > 2)
            cx0, cy0, cx1, cy1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
            fn = e['id'] + '.png'
            Image.fromarray(np.clip(img[cy0:cy1, cx0:cx1], 0, 255).astype(np.uint8)).save(os.path.join(out, fn))
            ent = {'name': n, 'file': fn, 'x': int(x0 + cx0), 'y': int(y0 + cy0)}
            if e.get('role') == 'base':
                if part == 'front':
                    man['front_base'] = ent; man['clump_front_top'] = dict(ent)
                else:
                    man['back_cap'] = dict(ent, name='後頭部')        # 後ろの土台は「後頭部」（モデルの書き出しが、この名前で入れる）
                continue
            ent.update({'g': e.get('g', 'back' if part == 'back' else 'side'), 'root': [round(v, 2) for v in root], 'tip': [round(v, 2) for v in tip], 'd': 0.0, 'members': [n]})
            if isinstance(e.get('wrap'), (int, float)):
                ent['wrap'] = float(e['wrap'])                       # 房ごとの hairWrap（書かなければ、モデルの hairWrap）
            ents.append(ent)
        man['clumps_' + part] = ents
        man[part] = [dict(x) for x in ents]
        # 流れ（エンジンが、土台を、房と同じしなりで動かす。前の hairlocks.py と同じ決め方）
        allA = [placed[n] for n in names]
        top = min(p[2] + int(np.where((p[0][..., 3] > 128).any(1))[0].min()) for p in allA)
        bot = max(p[2] + int(np.where((p[0][..., 3] > 128).any(1))[0].max()) for p in allA)
        if part == 'front':
            man['field_front'] = {'top': float(top), 'bangs_len': float(BY - top), 'side_len': float(bot - top), 'side_x0': float(0.72 * HR), 'side_x1': float(1.0 * HR)}
        else:
            man['field_back'] = {'top': float(top + 0.30 * (bot - top)), 'len': float(0.70 * (bot - top))}
        sheet_rows[part] = names
        print('  重ね順（奥 → 手前）: %s' % ' → '.join(names))
    json.dump(man, open(os.path.join(out, 'hair_locks.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    # 確認の絵: 層ごと（名前・z・g・揺れの軸）
    f = font(26)
    for part, names in sheet_rows.items():
        tiles = []
        for n in names:
            img, x0, y0, root, tip, e = placed[n]
            t = np.full(img.shape[:3][:2] + (3,), bg, np.float32)
            al = img[..., 3:4] / 255; t = img[..., :3] * al + t * (1 - al)
            im = Image.fromarray(t.astype(np.uint8)); d = ImageDraw.Draw(im)
            if e.get('role') != 'base':
                r = (root[0] - x0, root[1] - y0); p = (tip[0] - x0, tip[1] - y0)
                d.line([r, p], fill=(230, 0, 0), width=6); d.ellipse([r[0] - 12, r[1] - 12, r[0] + 12, r[1] + 12], fill=(230, 0, 0))
            s = 360.0 / max(im.size); im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
            tile = Image.new('RGB', (380, 430), (255, 255, 255)); tile.paste(im, ((380 - im.width) // 2, 60))
            ImageDraw.Draw(tile).text((8, 6), '%s\nz %s  %s' % (n, e.get('z'), 'base' if e.get('role') == 'base' else e.get('g')), fill=(0, 0, 0), font=f)
            tiles.append(np.asarray(tile))
        Image.fromarray(np.hstack(tiles)).save(os.path.join(out, '_layers_sheet_%s.png' % part))
    # 重ねた絵: 後ろ（奥 → 手前）→ 前（奥 → 手前）を、背景色の上に。基準画像の髪のまわりと並べる
    H, W = baseA.shape[:2]
    comp = np.zeros((H, W, 4), np.float32)
    for part in ('back', 'front'):
        for n in sheet_rows.get(part, []):
            img, x0, y0, *_ = placed[n]
            h, w = img.shape[:2]
            sx0, sy0 = max(0, -x0), max(0, -y0); dx0, dy0 = max(0, x0), max(0, y0)
            dx1, dy1 = min(W, x0 + w), min(H, y0 + h)
            if dx1 <= dx0 or dy1 <= dy0:
                continue
            s_ = img[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0]; a = s_[..., 3:4] / 255
            comp[dy0:dy1, dx0:dx1, :3] = s_[..., :3] * a + comp[dy0:dy1, dx0:dx1, :3] * (1 - a)
            comp[dy0:dy1, dx0:dx1, 3:4] = np.maximum(comp[dy0:dy1, dx0:dx1, 3:4], s_[..., 3:4])
    ys, xs = np.where(comp[..., 3] > 8)
    bx = [max(0, xs.min() - 60), max(0, ys.min() - 60), min(W, xs.max() + 60), min(H, ys.max() + 60)]
    def on_bg(A):
        a = A[..., 3:4] / 255
        return A[..., :3] * a + np.array(bg, np.float32) * (1 - a)
    left = on_bg(baseA)[bx[1]:bx[3], bx[0]:bx[2]]; mid = on_bg(comp)[bx[1]:bx[3], bx[0]:bx[2]]
    diff = np.clip(np.abs(left - mid).max(-1, keepdims=True) * 2, 0, 255).repeat(3, -1)
    sh = Image.fromarray(np.hstack([left, mid, diff]).astype(np.uint8))
    if sh.width > 3600:
        sh = sh.resize((3600, int(sh.height * 3600 / sh.width)), Image.LANCZOS)
    sh.save(os.path.join(out, '_layers_overlay.png'))
    print('->', os.path.join(out, 'hair_locks.json'))
    print('確認の絵:', os.path.join(out, '_layers_sheet_<部分>.png'), os.path.join(out, '_layers_overlay.png'))


if __name__ == '__main__':
    main()
