# -*- coding: utf-8 -*-
"""base_calib.py <キャラ名> <モデル名> <作業フォルダ>   （pipeline.py calib <キャラ名> [モデル名] から呼ぶ）

基準画像（00_base / 01_base_nohair から作った目の枠・瞳・口の記録）と、書き出したモデル（models/<モデル名>）を、数字で照らし合わせる。
モデルも char.json も、何も変えない（読むだけ）。段階 6（PY model）のあとに走らせる。

  見る所（どれもモデルの画素。R = 画面左の目、L = 画面右の目）:
   1 目の高さと開き       目のシートの開いた目の上まぶた・下まぶた と、目の枠の絵（31 = 基準画像の目）の差。開きの比
   2 瞳とまぶた           ふだんの目で、瞳が上まぶた・下まぶたに、かかっているか（すき間が無いか）
   3 閉じた目の間         目を閉じたキーで、両目の目頭どうしの間が、開いた目より狭くならないか
   4 目頭の段             開いた目の帯だけが細く、ほかのキーの帯は太いままの列（多いと、目を細めたとき、目頭でまつげが折れる）
   5 白目の目頭           開いた目の下まぶたが、目頭の側で、目の枠の絵より大きく上がっていないか（視線で瞳が肌の色で切れる）
   6 二重の線             開いた目・閉じた目で、二重の線が、まつげの帯の上に見えるか（帯の下に隠れていないか）
   7 口                   閉じた口の幅と、基準画像の口の幅。開いた口の幅 ÷ 閉じた口の幅
   8 おでこ               前の土台（頭頂ベース）が、前髪のすき間から、おでこの肌の上に出ていないか
   9 顔の中の位置         瞳・口の、左右のまん中と、基準画像の記録からのずれ

  判定: OK・WARN（見て決める）・FIX（直す）。直し方の候補は、char.json に書く形で出す。結果は <作業フォルダ>/_check/calib.txt にも書く
"""
import sys, os, json
import numpy as np, cv2
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))

char_name, model_name, work = sys.argv[1], sys.argv[2], sys.argv[3]
mdir = os.path.join(ROOT, "models", model_name)
M = json.load(open(os.path.join(mdir, "model.json"), encoding="utf-8"))
RAW = json.load(open(os.path.join(ROOT, "partsgen", "chars", char_name, "char.json"), encoding="utf-8"))
FIT = M.get("fit") or {"s": 1.0, "ox": 0, "oy": 0}
S = float(FIT["s"])
BY = {l["name"]: l for l in M["layers"]}
OUT = []


def say(level, item, text, fix=None):
    line = "[%-4s] %-10s %s" % (level, item, text)
    if fix:
        line += "\n         → " + fix
    OUT.append(line)
    print(line)


def alpha(name):
    """レイヤーの不透明度（0〜1）と、左上の位置。無ければ None"""
    l = BY.get(name)
    if not l:
        return None
    a = np.asarray(Image.open(os.path.join(mdir, "parts", l["src"])).convert("RGBA"))[..., 3].astype(np.float32) / 255
    return a, int(l["x"]), int(l["y"])


def arr(v):
    return np.array([np.nan if t is None else t for t in v], np.float32)


def m50(v):
    v = arr(v); q = len(v) // 4
    return float(np.nanmean(v[q:len(v) - q]))


def xspan(name, thr=0.5):
    r = alpha(name)
    if r is None:
        return None
    a, x0, _ = r
    xs = np.where((a > thr).any(0))[0]
    return (x0 + int(xs.min()), x0 + int(xs.max())) if len(xs) else None


KE = M.get("keyEye") or {}
CV = M.get("curves") or {}
KDY = float(RAW.get("key_eye_dy", 0))
REST = M.get("keyEyeRest")

# ---------- 1 目の高さと開き
if "R" in KE and "open" in KE["R"] and "eyeR" in CV:
    for side in "RL":
        ko, cv = KE[side]["open"], CV["eye" + side]
        dT, dB = m50(ko["B"]) - m50(cv["U"]), m50(ko["L"]) - m50(cv["L"])
        oh = m50(arr(ko["L"]) - arr(ko["B"])); fh = m50(arr(cv["L"]) - arr(cv["U"]))
        ratio = oh / max(fh, 1)
        txt = "%s: 上まぶた %+.1f・下まぶた %+.1f（+ で下）、開き %.1f / %.1f = %.2f 倍" % (side, dT, dB, oh, fh, ratio)
        if abs(dB) >= 6:
            say("FIX", "1 目の高さ", txt, '"key_eye_dy": %d（今 %d。3 倍の絵の画素）' % (round(KDY - dB / S), round(KDY)))
        else:
            say("OK", "1 目の高さ", txt)
        if side == "R":
            if REST is not None and REST < 0.95 and ratio <= 1.06:
                say("FIX", "1 目の開き", "シートの開いた目は見開いていない（%.2f 倍）のに keyEyeRest %.2f（上まぶたが下がり、平らに見える）" % (ratio, REST), '"key_eye_rest" を消す')
            elif REST is None and ratio > 1.08:
                say("WARN", "1 目の開き", "シートの開いた目が見開いている（%.2f 倍）" % ratio, '"key_eye_rest": %.2f（目安 = 目の枠の開き ÷ シートの開き）' % max(0.8, min(0.96, fh / oh)))
else:
    say("WARN", "1 目の高さ", "キーの形の目（keyEye）が無い。段階 5c の key/ が出来ていない")

# ---------- 2 瞳とまぶた
ir = alpha("瞳ベースR")
if ir is not None and "R" in KE and "open" in KE["R"]:
    a, x0, y0 = ir
    cols = np.where((a > 0.5).any(0))[0]
    cx = x0 + int((cols.min() + cols.max()) / 2)
    rows = np.where(a[:, cx - x0] > 0.5)[0]
    itop, ibot = y0 + rows.min(), y0 + rows.max()
    cv = CV["eyeR"]; ko = KE["R"]["open"]
    i = int(round(cx - cv["xa"]))
    B, L = float(ko["B"][i]), float(ko["L"][i])
    if REST is not None and REST < 1:
        B = L - REST * (L - B)
    up, dn = B - itop, ibot - L
    w = (cols.max() - cols.min()) + 1
    txt = "瞳 %d〜%d（%d×%d、縦横 %.2f）、上まぶた %.1f・下まぶた %.1f → 上のかかり %+.1f・下のかかり %+.1f（− はすき間）" % (itop, ibot, w, ibot - itop + 1, (ibot - itop + 1) / float(w), B, L, up, dn)
    if up < -2 or dn < -2:
        fit_off = ("iris_scale" in RAW or "iris_dy" in RAW) and "iris_fit_lid" not in RAW
        say("WARN", "2 瞳", txt, "iris_fit_lid（初期値）が効いていない: char.json の iris_scale・iris_dy を消す" if fit_off else "iris_fit_lid の top_overlap・bot_overlap を上げる")
    else:
        say("OK", "2 瞳", txt)

# ---------- 3 閉じた目の間（両目の目頭どうしの間）
gaps = {}
for k in ("open", "closed", "smileClosed", "o20", "smileNarrow"):
    r_, l_ = xspan("目キー_%sR" % k), xspan("目キー_%sL" % k)
    if r_ and l_:
        gaps[k] = l_[0] - r_[1]
if "open" in gaps:
    adj = RAW.get("key_eye_adjust") or {}
    for k, g in gaps.items():
        if k == "open":
            continue
        d = gaps["open"] - g
        txt = "%-11s 目頭どうしの間 %d（開いた目 %d より %d %s）" % (k, g, gaps["open"], abs(d), "狭い" if d > 0 else "広い")
        if d >= 16:
            dx = -round(d / 2.0 / S) + float((adj.get(k) or {}).get("dx", 0))
            say("WARN", "3 閉じた目", txt, '"key_eye_adjust": {"%s": {"dx": %d}}（片目ずつ外へ。sx も合わせて縮めてよい）' % (k, dx))
        else:
            say("OK", "3 閉じた目", txt)

# ---------- 4 目頭の段（R の目頭 = 右の端）
if "R" in KE and "open" in KE["R"]:
    ko = KE["R"]["open"]
    tho = arr(ko["B"]) - arr(ko["T"]); n = len(tho)
    half = 0.5 * float(np.nanmedian(tho[n // 4:3 * n // 4]))
    for k in ("o70", "o50", "smileNarrow", "jito"):
        if k not in KE["R"]:
            continue
        kk = KE["R"][k]; thk = arr(kk["B"]) - arr(kk["T"])
        cnt = int(sum(1 for i in range(int(0.7 * n), n) if tho[i] < half and thk[i] >= half))
        txt = "%-11s 開いた目の帯だけが細い列 %d（目頭の側 3 割の中）" % (k, cnt)
        if cnt >= 14:
            say("WARN", "4 目頭の段", txt, "keyshape.py eye の末尾に --no-edge-erode を付けて、キーを取り直す")
        else:
            say("OK", "4 目頭の段", txt)
    # 目頭の手前 30 列での、上まつげの上のふちの段（そのキーの線 − 開いた目の線 が、目頭の端より手前で、どれだけ大きいか）。
    # 大きいと、まばたきの途中・半目で、開いた目の絵が、目頭で上へ引き伸ばされて、先がはねる（akuma: 段 34〜45 画素。目頭まで届かない線を、
    # 端の値のまま平らに延ばしていた）。jito・glare は、目頭の形が開いた目と違う絵なので、測らない
    To = arr(ko["T"])
    for k in ("o70", "o50", "o20", "smileNarrow"):
        if k not in KE["R"]:
            continue
        kk = KE["R"][k]; dT = arr(kk["T"]) - To
        cliff = float(np.nanmax(dT[-30:]) - dT[-1])
        thr = float((kk["B"][-1] - kk["T"][-1]) / max(1.0, ko["B"][-1] - ko["T"][-1]))
        txt = "%-11s 目頭の手前 30 列での、上のふちの段 %.1f・目頭の端の帯の太さ（開いた目の何倍か）%.2f" % (k, cliff, thr)
        if cliff >= 30:
            say("WARN", "4 目頭の段", txt, "そのキーの線が目頭まで届いているか見る（key_eye_adjust の dx で外へずらしたキーは、書き出しが、開いた目の線に沿って延ばす）")
        else:
            say("OK", "4 目頭の段", txt)

# ---------- 5 白目の目頭（R の目頭 = 右の端 25%）
if "R" in KE and "open" in KE["R"]:
    ko, cv = KE["R"]["open"], CV["eyeR"]
    n = len(ko["L"]); lo = int(0.75 * n)
    up = float(np.nanmax(arr(cv["L"])[lo:] - arr(ko["L"])[lo:]))
    txt = "開いた目の下まぶたが、目頭の側で、目の枠の絵より 最大 %.1f 上（+ で上）" % up
    if up >= 10:
        sl = RAW.get("key_eye_slope")
        say("FIX" if isinstance(sl, (int, float)) else "WARN", "5 白目", txt,
            '"key_eye_slope" を、キーと片側の指定にする（{"glare": {"outer": 3.5}}）' if isinstance(sl, (int, float)) else "視線を左右に振って、瞳が肌の色で切れないか見る（gazeX=±1）")
    else:
        say("OK", "5 白目", txt)

# ---------- 6 二重の線
cr = alpha("目キー_creaseR")
ck = M.get("keyEyeCrease")
if cr is not None and ck and "R" in KE and ck in KE["R"]:
    a, x0, y0 = cr
    f = float(M.get("keyEyeCreaseFollow", 0.4))
    xa = CV["eyeR"]["xa"]
    yc, To, Tc, Tk = [], [], [], {"closed": [], "smileClosed": []}
    for c in range(a.shape[1]):
        col = a[:, c]
        if col.sum() < 1:
            continue
        x = x0 + c; i = x - xa
        if not (0 <= i < len(KE["R"]["open"]["T"])):
            continue
        yc.append(y0 + float((np.arange(len(col)) * col).sum() / col.sum()))
        To.append(KE["R"]["open"]["T"][i]); Tc.append(KE["R"][ck]["T"][i])
        for k in Tk:
            Tk[k].append(KE["R"][k]["T"][i] if k in KE["R"] else np.nan)
    yc, To, Tc = arr(yc), arr(To), arr(Tc)
    clear = lambda T: float(np.nanmedian(T - (yc + (T - Tc) * f)))
    co = clear(To)
    cs = {k: clear(arr(v)) for k, v in Tk.items() if np.isfinite(arr(v)).any()}
    wcr = xspan("目キー_creaseR"); wop = xspan("目キー_openR")
    cover = (wcr[1] - wcr[0]) / float(max(1, wop[1] - wop[0])) if wcr and wop else 0
    txt = "線は %s から・動く割合 %.2f: 帯の上のふちより上に、開いた目 %+.1f、%s（線の幅は、開いた目の %.0f%%）" % (
        ck, f, co, "・".join("%s %+.1f" % (k, v) for k, v in cs.items()), 100 * cover)
    if co < 3:
        tgt = 10.0
        fs = float(np.nanmedian(To - yc) - tgt) / float(np.nanmedian(To - Tc)) if np.nanmedian(To - Tc) != 0 else 0.4
        say("FIX", "6 二重の線", txt + "。開いた目で、帯の下に隠れる", '"keyEyeCreaseFollow": %.2f（開いた目で、帯の上に約 10 画素）' % max(0.4, min(0.92, fs)))
    else:
        say("OK", "6 二重の線", txt)

# ---------- 7 口
mn = None
try:
    mn = json.load(open(os.path.join(work, "face", "manifest.json"), encoding="utf-8"))
    mn = mn.get("notes", mn)
except Exception:
    pass
wc = xspan("口キー_closed")
if wc and mn and mn.get("mouth"):
    wb = float(mn["mouth"]["width"]) * S
    wk = float(wc[1] - wc[0] + 1)
    r = wk / wb
    txt = "閉じた口の幅 %.0f、基準画像の口 %.0f（%.2f 倍）" % (wk, wb, r)
    if r < 0.9 or r > 1.1:
        say("WARN", "7 口", txt, "key_mouth_scale を、全部の口のキーで %.2f 倍にする（今の値に掛ける）" % (1.0 / r))
    else:
        say("OK", "7 口", txt)
    for k in ("a", "e", "laugh", "i"):
        w_ = xspan("口キー_" + k)
        if w_:
            rk = (w_[1] - w_[0] + 1) / wk
            say("WARN" if rk > 1.1 else "OK", "7 口", "%-6s の幅 ÷ 閉じた口 = %.2f%s" % (k, rk, "（開いた口が、閉じた口より広い。カートゥーン風に見える）" if rk > 1.1 else ""))

# ---------- 8 おでこ
base = alpha("頭頂ベース"); skin = alpha("輪郭ベース")
if base is not None and skin is not None:
    sz = M.get("size") or [3000, 3000]
    W_, H_ = (int(sz[0]), int(sz[1])) if isinstance(sz, list) else (int(sz.get("w", 3000)), int(sz.get("h", 3000)))
    def canvas(r):
        c = np.zeros((H_, W_), np.float32)
        a, x0, y0 = r
        h, w = a.shape
        ys, xs = max(0, y0), max(0, x0)
        c[ys:min(H_, y0 + h), xs:min(W_, x0 + w)] = a[ys - y0:min(H_, y0 + h) - y0, xs - x0:min(W_, x0 + w) - x0]
        return c
    bA, sA = canvas(base), canvas(skin)
    cov = np.zeros_like(bA)
    for l in M["layers"]:
        if l["path"] == BY["頭頂ベース"]["path"] and l["name"] != "頭頂ベース":
            cov = np.maximum(cov, canvas(alpha(l["name"])))
    btop = min((alpha(n)[2] + int(np.where((alpha(n)[0] > 0.5).any(1))[0].min()) for n in ("眉毛R", "眉毛L") if alpha(n) is not None), default=0)
    ymin = max(0, btop - 120)
    m_ = (bA > 0.1) & (sA > 0.5) & (cov < 0.5)
    m_[:ymin] = False
    # おでこの肌（髪に覆われず、見えている肌）のすぐ上（60 画素以内）に出ている所だけ（こめかみの、髪どうしのすき間は数えない。そこは髪の色で正しい）
    vis_ = ((sA > 0.5) & (cov < 0.5) & (bA < 0.1)).astype(np.uint8)
    near_ = cv2.dilate(vis_, np.ones((61, 1), np.uint8), anchor=(0, 0)) > 0          # 下へ 60 画素までの見えている肌を、上へ広げる
    m_ &= near_
    px = int(m_.sum())
    if px:
        # 確認の絵: 出ている所を赤で（出ている所のまわりを切り出す）
        ys_, xs_ = np.where(m_)
        y0_, y1_, x0_, x1_ = max(0, ys_.min() - 150), min(H_, ys_.max() + 150), max(0, xs_.min() - 150), min(W_, xs_.max() + 150)
        v_ = np.dstack([sA * 230 + (1 - sA) * 120, sA * 200 + (1 - sA) * 120, sA * 190 + (1 - sA) * 120])
        v_ = v_ * (1 - cov[..., None] * 0.6) + np.array([150, 130, 220]) * cov[..., None] * 0.6
        v_[m_] = (v_[m_] * 0.3 + np.array([255, 0, 0]) * 0.7)
        os.makedirs(os.path.join(work, "_check"), exist_ok=True)
        Image.fromarray(np.clip(v_[y0_:y1_, x0_:x1_], 0, 255).astype(np.uint8)).save(os.path.join(work, "_check", "calib_forehead.png"))
    txt = "前髪のすき間から、おでこの肌の上に出ている土台 %d 画素（眉の上 120 画素より下・見えている肌のすぐ上。赤で _check/calib_forehead.png）" % px
    if px > 100:
        say("FIX", "8 おでこ", txt, '"hair_base_clip_gaps" を確かめる（HD locks をやり直す・margin を増やす。土台に erase を書いたなら "clip_gaps": true）')
    else:
        say("OK", "8 おでこ", txt)

# ---------- 9 顔の中の位置
fc = CV.get("face", {}).get("cx")
cen = {}
for side, nm in (("R", "瞳ベースR"), ("L", "瞳ベースL")):
    r = alpha(nm)
    if r is not None:
        a, x0, y0 = r
        ys, xs = np.where(a > 0.5)
        cen[side] = (x0 + float(xs.mean()), y0 + float(ys.mean()))
if mn and len(cen) == 2:
    for side, key in (("R", "eye_L"), ("L", "eye_R")):          # 記録の eye_L は画面左 = モデルの R
        e = mn.get(key)
        if not e:
            continue
        bx, ci = e["box"], e["iris_circle_in_box"]
        bxm = (bx[0] + ci[0]) if key == "eye_L" else (bx[2] - ci[0])
        bxm, bym = FIT["ox"] + S * bxm, FIT["oy"] + S * (bx[1] + ci[1])
        dx, dy = cen[side][0] - bxm, cen[side][1] - bym
        say("WARN" if abs(dx) > 8 else "OK", "9 位置", "瞳%s の中心: 基準画像の記録から 横 %+.1f（縦 %+.1f は参考。目の高さ・瞳をまぶたに合わせると動く）" % (side, dx, dy))
    mid = (cen["R"][0] + cen["L"][0]) / 2
    if fc is not None:
        say("WARN" if abs(mid - fc) > 8 else "OK", "9 位置", "両目のまん中 %.1f・顔のまん中 %.1f（%+.1f）" % (mid, fc, mid - fc))
    if wc:
        mc = (wc[0] + wc[1]) / 2
        say("WARN" if abs(mc - mid) > 8 else "OK", "9 位置", "閉じた口のまん中 %.1f・両目のまん中 %.1f（%+.1f）" % (mc, mid, mc - mid))

os.makedirs(os.path.join(work, "_check"), exist_ok=True)
p = os.path.join(work, "_check", "calib.txt")
open(p, "w", encoding="utf-8", newline="\n").write("基準画像とモデルの照らし合わせ（%s / models/%s）\n\n" % (char_name, model_name) + "\n".join(OUT) + "\n")
n_fix = sum(1 for l in OUT if l.startswith("[FIX"))
n_warn = sum(1 for l in OUT if l.startswith("[WARN"))
print("\nFIX %d・WARN %d。結果: %s" % (n_fix, n_warn, p))
