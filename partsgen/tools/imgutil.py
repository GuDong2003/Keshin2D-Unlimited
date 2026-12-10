# -*- coding: utf-8 -*-
"""外部・内蔵の画像生成（Antigravity など）が作った絵を、Keshin2D の作業フォルダ用の PNG に整える共通の部品。

  ・すでに透過がある PNG（透明な画素がある）は、透過をそのまま生かす（--bg があっても優先。強制抜きは --force-key）
  ・透過の無い絵（JPEG や不透明 PNG）で、背景を抜く必要がある絵は、単色クロマキー（緑 #00FF00・マゼンタ #FF00FF・青 #0000FF・任意 RGB）から
    透過を作り、背景に接する縁だけ半透明化・デスピルして絵の内側の色を傷めないようにする
  ・市松模様（白とグレーの格子）や単色でない背景を自動判定で検出した場合は、黙って不透明保存せずエラーで止める
  ・透過の不要な絵（シートや髪の key）に透過 PNG が渡された場合は、指定の背景色（既定: 白）へ合成してから RGB にする
  ・拡大・縮小は premultiplied で行い、縁に背景色や黒が残らないようにする

pipeline.py（prep / ingest）と hairdraw.py（prep / ingest）から呼ぶ。単体でも試せる:
  python partsgen/tools/imgutil.py <入力> <出力.png> [--bg auto|green|magenta|blue|R,G,B|none] [--size WxH]
"""
import argparse, math, os, sys
import cv2, numpy as np
from PIL import Image

for _f in (sys.stdout, sys.stderr):
    try:
        _f.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

BG_PRESETS = {
    "green": (0, 255, 0),
    "magenta": (255, 0, 255),
    "blue": (0, 0, 255),
    "white": (255, 255, 255),
}

# 色の完全一致でもプリセット方式（クロマキー）として扱う 3 原色
_CHROMA_RGB_TO_PRESET = {
    (0, 255, 0): "green",
    (255, 0, 255): "magenta",
    (0, 0, 255): "blue",
}

BG_PROMPT_LABEL = {
    "green": "単色の緑 #00FF00",
    "magenta": "単色のマゼンタ #FF00FF",
    "blue": "単色の青 #0000FF",
}


class ChromaKeyError(ValueError):
    """背景の自動判定失敗・市松模様検出など、透過抜きを安全に続行できないときの例外"""


def parse_size(spec):
    """'1024x1536' のようなサイズ指定を (w, h) に直す。不正なら ValueError"""
    if not spec:
        return None
    parts = spec.strip().lower().split("x")
    if len(parts) != 2:
        raise ValueError("大きさの指定が分かりません: %s（例: 1024x1536）" % spec)
    try:
        w, h = int(parts[0]), int(parts[1])
    except ValueError:
        raise ValueError("大きさの指定が分かりません: %s（例: 1024x1536）" % spec)
    if w <= 0 or h <= 0:
        raise ValueError("大きさは 1 以上の整数で指定してください: %s" % spec)
    return (w, h)


def check_aspect(iw, ih, tw, th, tol=0.03):
    """入力 (iw, ih) と標準 (tw, th) の縦横比が割合 tol 以内（既定 約 ±3%）なら True"""
    if iw <= 0 or ih <= 0 or tw <= 0 or th <= 0:
        return False
    return abs(math.log((iw / float(ih)) / (tw / float(th)))) <= tol


def parse_bg(spec):
    """背景指定の文字列を ('auto' | 'none' | ('preset', name, rgb) | ('rgb', name, rgb)) に直す"""
    if not spec or spec == "auto":
        return ("auto", "auto", None)
    s = spec.strip().lower()
    if s in ("none", "keep", "off"):
        return ("none", "none", None)
    if s in BG_PRESETS:
        return ("preset", s, BG_PRESETS[s])
    rgb = None
    label = None
    if s.startswith("#") and len(s) == 7:
        try:
            rgb = (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))
            label = s
        except ValueError:
            pass
    else:
        parts = [p.strip() for p in s.split(",")]
        if len(parts) == 3:
            try:
                rgb = tuple(max(0, min(255, int(p))) for p in parts)
                label = "%d,%d,%d" % rgb
            except ValueError:
                pass
    if rgb is not None:
        if rgb in _CHROMA_RGB_TO_PRESET:
            nm = _CHROMA_RGB_TO_PRESET[rgb]
            return ("preset", nm, rgb)
        return ("rgb", label, rgb)
    raise ValueError("背景色の指定が分かりません: %s（auto / none / green / magenta / blue / #RRGGBB / R,G,B）" % spec)


def bg_prompt_note(bg_spec, has_existing_green=False, avoid_ref_bg=False):
    """外部・内蔵の画像生成ツール向けに、指示文の末尾へ足す「透過 PNG 優先・不可時のみ単色背景」の案内"""
    kind, name, rgb = parse_bg(bg_spec or "green")
    if kind == "none":
        return ""
    if kind == "auto":
        name = "green"
        desc = BG_PROMPT_LABEL["green"]
    elif name in BG_PROMPT_LABEL:
        desc = BG_PROMPT_LABEL[name]
    else:
        desc = "単色 RGB(%d, %d, %d) / #%02X%02X%02X" % (rgb[0], rgb[1], rgb[2], rgb[0], rgb[1], rgb[2])
    lines = [
        "\n\n## 透過 PNG 優先のルール（外部・内蔵の画像生成ツール向け）",
        "- **最優先**: 本物の透過 PNG（4ch RGBA・アルファチャンネル付き、背景は透明）を出力できる場合は、単色背景を塗らずに、そのまま透過 PNG で出力してください。",
        "- **フォールバック（透過 PNG を出力できないツールのみ）**: JPEG 出力固定などツール仕様で透過 PNG を出力できない場合に限り、背景（消した部分や髪のすき間を含む）をすべて均一な %s で塗ってください。"
        "床・影・グラデーション・光のにじみは入れないでください。" % desc,
        "- 市松模様（白とグレーのチェッカー柄）で透明を表さないでください。",
    ]
    if avoid_ref_bg:
        lines.append("- 透過 PNG を出力できない場合、見本（chara.png）の背景色をまねず、必ず %s で塗ってください。" % desc)
    if has_existing_green and name != "green":
        lines.append("- 透過 PNG を出力できない場合のフォールバック先として、上の指示文に「緑」「#00FF00」と書かれている箇所も、このキャラでは %s に読み替えてください。" % desc)
    return "\n".join(lines) + "\n"


def has_meaningful_alpha(im):
    """すでに透過背景を持つ絵かどうか（alpha < 245 の画素が全体の 1% 以上）"""
    if im.mode not in ("RGBA", "LA", "PA") and "transparency" not in im.info:
        return False
    a = np.asarray(im.convert("RGBA"))[..., 3]
    return float((a < 245).mean()) >= 0.01


def _chroma_excess(f, name):
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    if name == "green":
        return g - np.maximum(r, b)
    if name == "magenta":
        return np.minimum(r, b) - g
    if name == "blue":
        return b - np.maximum(r, g)
    raise ValueError("未知のクロマキー色: " + str(name))


def analyze_bg_safety(im_or_path):
    """キャラの絵（00_base や src）で、green / magenta / blue の各クロマキーで抜けてしまいそうな画素の割合（%）を返す。
    返す: (安全な推奨色名, {色名: 危険画素の割合%})"""
    im = Image.open(im_or_path) if isinstance(im_or_path, (str, os.PathLike)) else im_or_path
    rgba = np.asarray(im.convert("RGBA"))
    if has_meaningful_alpha(im):
        fg = rgba[..., 3] > 200
    else:
        # 透過が無い元絵は中央寄りの領域を調べる（背景単色がある場合は除外しやすくする）
        fg = np.ones(rgba.shape[:2], dtype=bool)
        det = detect_chroma_mode(rgba[..., :3])
        if det and det[0] == "preset":
            ex0 = _chroma_excess(rgba[..., :3].astype(np.float32), det[1])
            fg = ex0 <= 45.0
    if not fg.any():
        return "green", {"green": 0.0, "magenta": 0.0, "blue": 0.0}
    f = rgba[..., :3][fg].astype(np.float32)
    risks = {}
    for nm in ("green", "magenta", "blue"):
        ex = _chroma_excess(f, nm)
        risks[nm] = round(float((ex > 60.0).mean()) * 100.0, 2)
    # 緑が十分安全（0.2% 未満）なら既定どおり green、そうでなければ最も危険の少ない色
    if risks["green"] < 0.2:
        rec = "green"
    else:
        rec = min(("green", "magenta", "blue"), key=lambda k: risks[k])
    return rec, risks


def _is_checker_patch(patch):
    """1 つの正方パッチが、透過をまねた白・グレーの市松模様（チェッカー柄）かを判定する"""
    p = patch.astype(np.float32)
    sat = p.max(axis=2) - p.min(axis=2)
    luma = 0.299 * p[..., 0] + 0.587 * p[..., 1] + 0.114 * p[..., 2]
    neutral_bright = (sat <= 28.0) & (luma >= 120.0)
    if float(neutral_bright.mean()) < 0.85:
        return False
    p15, p85 = float(np.percentile(luma, 15)), float(np.percentile(luma, 85))
    gap = p85 - p15
    if gap < 18.0 or gap > 130.0:
        return False
    mid = 0.5 * (p15 + p85)
    lo = luma < (mid - 4.0)
    hi = luma > (mid + 4.0)
    if float(lo.mean()) < 0.30 or float(hi.mean()) < 0.30:
        return False
    if float(np.std(luma[lo])) > 14.0 or float(np.std(luma[hi])) > 14.0:
        return False
    b = (luma > mid).astype(np.int8)
    tx = float(np.abs(np.diff(b, axis=1)).mean())
    ty = float(np.abs(np.diff(b, axis=0)).mean())
    return (0.02 <= tx <= 0.35) and (0.02 <= ty <= 0.35)


def detect_checkerboard(rgb):
    """外周付近の複数パッチから、透過をまねた白・グレーの市松模様を検出する（下の服のチェック柄を誤検出しないよう上辺を含める）"""
    h, w = rgb.shape[:2]
    s = max(24, min(64, h // 14, w // 14))
    if h < s * 2 or w < s * 2:
        return False
    cx, cy = (w - s) // 2, (h - s) // 2
    top_patches = [
        rgb[:s, :s],
        rgb[:s, cx:cx + s],
        rgb[:s, w - s:],
    ]
    other_patches = [
        rgb[cy:cy + s, :s],
        rgb[cy:cy + s, w - s:],
        rgb[h - s:, :s],
        rgb[h - s:, w - s:],
    ]
    top_hits = sum(1 for pt in top_patches if _is_checker_patch(pt))
    if top_hits == 0:
        return False
    return (top_hits + sum(1 for pt in other_patches if _is_checker_patch(pt))) >= 2


def _border_pixels(rgb):
    """画像の外周（幅 4〜12px の額縁）の画素を (N, 3) float32 で返す"""
    h, w = rgb.shape[:2]
    m = max(4, min(12, h // 60, w // 60))
    top = rgb[:m, :].reshape(-1, 3)
    bot = rgb[h - m:, :].reshape(-1, 3)
    left = rgb[m:h - m, :m].reshape(-1, 3)
    right = rgb[m:h - m, w - m:].reshape(-1, 3)
    return np.concatenate([top, bot, left, right], axis=0).astype(np.float32)


def _classify_solid_rgb(r, g, b):
    if g > 150 and (g - max(r, b)) > 80:
        return ("preset", "green", (int(round(r)), int(round(g)), int(round(b))))
    if r > 150 and b > 150 and (min(r, b) - g) > 80:
        return ("preset", "magenta", (int(round(r)), int(round(g)), int(round(b))))
    if b > 150 and (b - max(r, g)) > 80:
        return ("preset", "blue", (int(round(r)), int(round(g)), int(round(b))))
    return ("rgb", "auto_solid", (int(round(r)), int(round(g)), int(round(b))))


def detect_chroma_mode(rgb):
    """外周全体の多数決から、単色背景の種類（green / magenta / blue / auto_solid）を判定する。
    下の隅に服がかかっていても、外周のまとまった割合が同じ色なら判定できる。単色でなければ None"""
    pts = _border_pixels(rgb)
    # 16 刻みで量子化して最頻の色クラスタを取る
    q = (pts.astype(np.int32) // 16)
    keys = (q[:, 0] << 10) | (q[:, 1] << 5) | q[:, 2]
    uniq, counts = np.unique(keys, return_counts=True)
    dom_key = int(uniq[int(np.argmax(counts))])
    dom_seed = np.array([
        ((dom_key >> 10) & 31) * 16 + 8,
        ((dom_key >> 5) & 31) * 16 + 8,
        (dom_key & 31) * 16 + 8,
    ], dtype=np.float32)
    dist = np.linalg.norm(pts - dom_seed[None, :], axis=1)
    inliers = pts[dist <= 32.0]
    frac = float(len(inliers)) / float(len(pts))
    if frac < 0.40:
        return None
    med = np.median(inliers, axis=0)
    mad = float(np.median(np.abs(inliers - med)))
    if mad > 14.0:
        return None
    return _classify_solid_rgb(float(med[0]), float(med[1]), float(med[2]))


def _preset_mask(pts, preset_name, ex_thresh=95.0, dom_min=130.0):
    """画素配列 (N, 3) float32 のうち、クロマキー色（green / magenta / blue）に合う bool マスクを返す
    （水色の空など淡い色を青クロマキーと誤判定しないよう、主チャネルに対する超過割合 0.5 以上も見る）"""
    ex = _chroma_excess(pts, preset_name)
    if preset_name == "green":
        dom = pts[..., 1]
    elif preset_name == "magenta":
        dom = np.minimum(pts[..., 0], pts[..., 2])
    else:
        dom = pts[..., 2]
    return (ex > ex_thresh) & (dom > dom_min) & (ex >= 0.50 * dom)


def _preset_border_match(rgb, preset_name):
    """外周画素のうち、指定プリセット色（green / magenta / blue）に合う割合を返す"""
    pts = _border_pixels(rgb)
    return float(_preset_mask(pts, preset_name).mean())


def _non_dom_std(pts, preset_name):
    """クロマキー一致画素における非主チャネルの標準偏差の最大値（グラデーション背景を単色クロマキーと誤判定しないため）"""
    if len(pts) == 0:
        return 999.0
    if preset_name == "green":
        return float(max(np.std(pts[:, 0]), np.std(pts[:, 2])))
    if preset_name == "magenta":
        return float(np.std(pts[:, 1]))
    return float(max(np.std(pts[:, 0]), np.std(pts[:, 1])))


def _preset_on_border(rgb, fallback_bg=None, min_frac=0.25):
    """外周の min_frac 以上がクロマキー色（緑・マゼンタ・青）なら、その (kind, name, rgb) を返す。無ければ None。
    fallback_bg が緑・マゼンタ・青のどれかなら、その色だけを見る（prep で選んだ色）"""
    cands = ("green", "magenta", "blue")
    known = False
    if fallback_bg and fallback_bg not in ("auto", "none"):
        try:
            fk, fn, _ = parse_bg(fallback_bg)
        except ValueError:
            fk, fn = None, None
        if fk == "preset" and fn in cands:
            cands, known = (fn,), True
    pts = _border_pixels(rgb)
    h, w = rgb.shape[:2]
    m = max(4, min(12, h // 60, w // 60))
    top = rgb[:m, :].reshape(-1, 3).astype(np.float32)
    # 外周に合う割合の多い色から順に見る（下の辺の青っぽい服などが、いちばん多くなることがある）
    scored = []
    for nm in cands:
        bm = _preset_mask(pts, nm)
        scored.append((float(bm.mean()), nm, bm))
    scored.sort(key=lambda x: -x[0])
    for frac, nm, bm in scored:
        if frac < min_frac:
            break
        if not known:
            # 色が分からないとき（job.json が無い）は、上の辺も見て服の誤検出を防ぎ、
            # さらに非主チャネルのばらつき・他プリセット混在を見てグラデーション背景を弾く
            if float(_preset_mask(top, nm).mean()) < 0.30:
                continue
            if _non_dom_std(pts[bm], nm) > 25.0:
                continue
            if any(o != nm and float(_preset_mask(top, o).mean()) >= 0.15 for o in ("green", "magenta", "blue")):
                continue
        return ("preset", nm, BG_PRESETS[nm])
    return None


def fill_edge_rgb(rgb, alpha_f):
    """透明〜半透明の縁に背景色がにじまないよう、画像全体を TELEA inpaint で補間し、コア外側の 5px 帯に内側の色をブレンドする"""
    core = (alpha_f > 0.85).astype(np.uint8)
    edge = (alpha_f > 0.01) & (alpha_f <= 0.85)
    if not core.any() or not edge.any():
        return rgb
    out = rgb.copy()
    near = (cv2.dilate(core, np.ones((11, 11), np.uint8)) > 0) & (core == 0)
    if near.any():
        inp = cv2.inpaint(np.clip(rgb, 0, 255).astype(np.uint8), (1 - core) * 255, 4, cv2.INPAINT_TELEA).astype(np.float32)
        w = np.clip((0.85 - alpha_f) / 0.85, 0.0, 1.0)[..., None]
        out[near] = out[near] * (1.0 - w[near]) + inp[near] * w[near]
    return np.clip(out, 0, 255)


def count_inner_holes(alpha_u8, min_area=4):
    """外周とつながらない「内側の透明な穴」の (個数, 合計画素数) を返す（キャラの色が誤って抜けたときの気づき用）"""
    trans = (alpha_u8 < 128).astype(np.uint8)
    n_cc, labels, stats, _ = cv2.connectedComponentsWithStats(trans)
    if n_cc <= 1:
        return 0, 0
    h, w = trans.shape
    border_ids = set(np.unique(labels[0, :])) | set(np.unique(labels[h - 1, :])) | set(np.unique(labels[:, 0])) | set(np.unique(labels[:, w - 1]))
    holes, px = 0, 0
    for cid in range(1, n_cc):
        if cid in border_ids:
            continue
        area = int(stats[cid, cv2.CC_STAT_AREA])
        if area >= min_area:
            holes += 1
            px += area
    return holes, px


def chromakey_rgba(rgb, bg_spec="auto", fallback_bg=None):
    """RGB 画像から単色背景を透過抜きし、(RGBA ndarray, 説明文字列) を返す。
    市松模様や単色でない背景を自動判定で検出した場合は ChromaKeyError を投げる"""
    kind, name, bg_rgb = parse_bg(bg_spec)
    if kind == "none":
        a = np.full(rgb.shape[:2], 255, np.uint8)
        return np.dstack([rgb, a]), "背景抜きなし"

    if detect_checkerboard(rgb):
        raise ChromaKeyError(
            "背景が市松模様（白とグレーのチェッカー柄）になっています。透過のつもりで市松模様を描き込んだ絵は抜けません。"
            "単色背景（#00FF00 や #FF00FF など）で描き直させてください"
        )

    if kind == "auto":
        det = detect_chroma_mode(rgb)
        if det is None or det[0] != "preset":
            # 外周の多数決で緑・マゼンタ・青と決まらなかったとき（単色でない・緑以外の単色 auto_solid）。
            # 背景のクロマキー色に明るさのむらがあると、外周でいちばんそろった色が「服」になり、服を背景として抜いてしまう。
            # 外周のまとまった割合（25% 以上）がクロマキー色なら、そちらを背景とする（job.json の recommended_bg があれば、その色だけを見る）
            alt = _preset_on_border(rgb, fallback_bg)
            if alt is not None:
                det = alt
        if det is None:
            raise ChromaKeyError(
                "背景が単色と判定できませんでした（透過抜き不可）。"
                "単色背景で描き直すか、背景色が分かっている場合は --bg green / magenta / blue / #RRGGBB を指定してください"
            )
        kind, name, bg_rgb = det

    f = rgb.astype(np.float32)
    r, g, b = f[..., 0], f[..., 1], f[..., 2]

    if kind == "preset" and name in ("green", "magenta", "blue"):
        ex = _chroma_excess(f, name)
        # 完全に抜けた背景（ex > 60）に接する 3px 帯の中だけ半透明ランプを掛け、絵の内側の淡い同色が半透明化するのを防ぐ
        pure_bg = ex > 60.0
        bg_band = cv2.dilate(pure_bg.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
        alpha_f = np.ones(rgb.shape[:2], dtype=np.float32)
        alpha_f[pure_bg] = 0.0
        ramp = bg_band & (~pure_bg)
        alpha_f[ramp] = np.clip((60.0 - ex[ramp]) / 40.0, 0.0, 1.0)
        # ふちの色かぶり（デスピル）は背景帯の縁全体（不透明な 1〜3px 縁の JPEG にじみを含む）に掛け、背景色成分を残さない
        out = f.copy()
        spill = bg_band & (ex > 0.0)
        if spill.any():
            if name == "green":
                cap = 0.5 * (r + b)
                out[..., 1] = np.where(spill, np.minimum(out[..., 1], cap), out[..., 1])
            elif name == "magenta":
                cap = g
                out[..., 0] = np.where(spill, np.minimum(out[..., 0], cap), out[..., 0])
                out[..., 2] = np.where(spill, np.minimum(out[..., 2], cap), out[..., 2])
            elif name == "blue":
                cap = 0.5 * (r + g)
                out[..., 2] = np.where(spill, np.minimum(out[..., 2], cap), out[..., 2])
        out = fill_edge_rgb(out, alpha_f)
        ja = {"green": "緑", "magenta": "マゼンタ", "blue": "青"}[name]
        desc = "クロマキー透過（%s）" % ja
    else:
        # 任意単色（白やグレー等）: 絵の中にある同色を抜かないよう、外周とつながった領域だけを抜く
        col = np.array(bg_rgb, dtype=np.float32)
        dist = np.linalg.norm(f - col[None, None, :], axis=2)
        bg_cand = (dist < 28.0).astype(np.uint8)
        h, w = bg_cand.shape
        ff = bg_cand.copy()
        mask = np.zeros((h + 2, w + 2), np.uint8)
        for x in range(w):
            if ff[0, x] == 1:
                cv2.floodFill(ff, mask, (x, 0), 2)
            if ff[h - 1, x] == 1:
                cv2.floodFill(ff, mask, (x, h - 1), 2)
        for y in range(h):
            if ff[y, 0] == 1:
                cv2.floodFill(ff, mask, (0, y), 2)
            if ff[y, w - 1] == 1:
                cv2.floodFill(ff, mask, (w - 1, y), 2)
        outer_bg = (ff == 2)
        near_bg = cv2.dilate(outer_bg.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        alpha_f = np.where(outer_bg, 0.0, 1.0).astype(np.float32)
        edge = near_bg & (~outer_bg)
        alpha_f[edge] = np.clip((dist[edge] - 18.0) / 34.0, 0.0, 1.0)
        out = fill_edge_rgb(f, alpha_f)
        desc = "外周単色透過（RGB %s・注意: 閉じたすき間の背景は残る場合あり）" % (bg_rgb,)

    alpha_u8 = np.clip(np.round(alpha_f * 255.0), 0, 255).astype(np.uint8)
    if float((alpha_u8 < 245).mean()) < 0.005:
        raise ChromaKeyError(
            "背景を抜いた結果、透明な画素がほとんどありません（0.5% 未満。指定色 %s が実際の背景色と合っていない可能性があります）" % desc
        )
    return np.dstack([np.clip(np.round(out), 0, 255).astype(np.uint8), alpha_u8]), desc


def resize_rgba_premult(rgba, size):
    """RGBA 配列を premultiplied でリサイズし、透明縁にも内側の色を保って返す（ふちに黒・緑がにじまない）"""
    tw, th = int(size[0]), int(size[1])
    h, w = rgba.shape[:2]
    if (w, h) == (tw, th):
        return rgba
    pm = rgba.astype(np.float32).copy()
    a = pm[..., 3:4] / 255.0
    pm[..., :3] *= a
    interp = cv2.INTER_AREA if tw < w else cv2.INTER_LANCZOS4
    out = cv2.resize(pm, (tw, th), interpolation=interp)
    oa = np.clip(out[..., 3:4], 0.0, 255.0)
    nz = oa > 1.0
    rgb = np.zeros_like(out[..., :3])
    rgb[nz[..., 0]] = np.clip(out[..., :3][nz[..., 0]] / (oa[nz[..., 0]] / 255.0), 0.0, 255.0)
    # 透明〜半透明の縁を内側の色で埋め直し、後段の補間でも黒が出ないようにする
    rgb = fill_edge_rgb(rgb, oa[..., 0] / 255.0)
    return np.dstack([np.round(rgb).astype(np.uint8), np.round(oa).astype(np.uint8)])


def _flatten_to_rgb(im, flatten_bg=(255, 255, 255)):
    """透過のある絵を flatten_bg（既定: 白）へ合成してから RGB Image にする"""
    if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
        rgba = im.convert("RGBA")
        bg_col = tuple(int(v) for v in flatten_bg[:3]) + (255,)
        canvas = Image.new("RGBA", rgba.size, bg_col)
        canvas.alpha_composite(rgba)
        return canvas.convert("RGB"), True
    return im.convert("RGB"), False


def _clean_transparent_edge_rgb(rgba):
    """本物の透過 PNG で、完全透明〜極微弱ノイズ（alpha <= 2）領域の alpha を 0 に整理し、
    不透明〜半透明画素（alpha > 2）は一切変えず、その外側 5px 帯の透明画素 RGB だけを内側の色で埋める"""
    a = rgba[..., 3]
    vis = (a > 2).astype(np.uint8)
    if not vis.any() or vis.all():
        return rgba
    out = rgba.copy()
    # 背景に残る alpha=1..2 の極微弱ノイズを 0 にして、upscale.py（sa==0 固定）や bbox 計算でのノイズ残りを防ぐ
    out[..., 3][vis == 0] = 0
    near_trans = (cv2.dilate(vis, np.ones((11, 11), np.uint8)) > 0) & (vis == 0)
    if not near_trans.any():
        return out
    inp = cv2.inpaint(rgba[..., :3], (1 - vis) * 255, 4, cv2.INPAINT_TELEA)
    out[..., :3][near_trans] = inp[near_trans]
    return out


def ingest_image(src_path, dst_path, need_alpha=True, bg_spec="auto", target_size=None,
                 force_key=False, flatten_bg=(255, 255, 255), fallback_bg=None):
    """外部生成画像を読み込み、必要なら透過抜き＋サイズ正規化して dst_path（PNG）へ保存する。
    返す: (最終サイズ (w, h), 処理メモ文字列)"""
    with Image.open(src_path) as im:
        im.load()
        orig_size = im.size
        notes = []

        if need_alpha:
            if has_meaningful_alpha(im) and not force_key:
                rgba = _clean_transparent_edge_rgb(np.asarray(im.convert("RGBA")))
                notes.append("透過そのまま")
            else:
                rgb = np.asarray(im.convert("RGB"))
                rgba, desc = chromakey_rgba(rgb, bg_spec, fallback_bg=fallback_bg)
                notes.append(desc)
            if target_size and tuple(target_size) != orig_size:
                rgba = resize_rgba_premult(rgba, target_size)
                notes.append("%dx%d -> %dx%d" % (orig_size[0], orig_size[1], target_size[0], target_size[1]))
            holes, hpx = count_inner_holes(rgba[..., 3])
            if holes > 0 and hpx >= 25:
                notes.append("内側の穴 %d 箇所(%d px)" % (holes, hpx))
            out_im = Image.fromarray(rgba, "RGBA")
        else:
            rgb_im, flattened = _flatten_to_rgb(im, flatten_bg=flatten_bg)
            if flattened:
                notes.append("透過を RGB(%d,%d,%d) に合成" % tuple(int(v) for v in flatten_bg[:3]))
            if target_size and tuple(target_size) != orig_size:
                rgb_im = rgb_im.resize(tuple(target_size), Image.LANCZOS)
                notes.append("%dx%d -> %dx%d" % (orig_size[0], orig_size[1], target_size[0], target_size[1]))
            notes.append("透過なし（RGB）")
            out_im = rgb_im

    os.makedirs(os.path.dirname(os.path.abspath(dst_path)), exist_ok=True)
    out_im.save(dst_path)
    return out_im.size, "・".join(notes)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("src", help="入力画像（.jpg / .png / .webp 等）")
    ap.add_argument("dst", help="出力 PNG パス")
    ap.add_argument("--bg", default="auto", help="透過抜きに使う背景色: auto / green / magenta / blue / #RRGGBB / R,G,B / none（none は透過抜きせず alpha=255 の RGBA）")
    ap.add_argument("--keep-bg", action="store_true", help="透過チャネルを持たない RGB PNG として保存する（シート・髪の key 用。透過 PNG は白背景に合成）")
    ap.add_argument("--force-key", action="store_true", help="すでに透過がある PNG でも、透過を捨ててクロマキーで抜き直す")
    ap.add_argument("--size", default=None, help="リサイズ先（例: 1024x1536）")
    o = ap.parse_args()
    try:
        ts = parse_size(o.size)
        sz, note = ingest_image(o.src, o.dst, need_alpha=not o.keep_bg, bg_spec=o.bg, target_size=ts, force_key=o.force_key)
    except ValueError as e:
        sys.exit(str(e))
    print("ok %s  %dx%d  %s" % (o.dst, sz[0], sz[1], note))


if __name__ == "__main__":
    main()
