# -*- coding: utf-8 -*-
# build2.py の段階: model.json を書き出す
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 2415〜2593 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）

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


PHYS_PRESETS_ = json.load(open(os.path.join(STAGE_DIR, "physics_presets.json"), encoding="utf-8"))


def phys_preset_(p):
    """揺れ物の "preset": "<名前>"（physics_presets.json）を広げる。揺れ物に書いていない項目を、"preset" を書いた所へ、初期値の並びで入れる。
    書いた項目は、書いた値・書いた所のまま（書かなければ、前と同じ）。中の物（frame など）は、まるごと入れ替わる（一部だけは混ぜない）"""
    if "preset" not in p:
        return p
    pr = PHYS_PRESETS_.get(p["preset"])
    if pr is None or p["preset"].startswith("_"):
        sys.exit("extras.physics の %s: 揺れ物の初期値 %s はありません（あるのは %s）" % (p.get("id"), p["preset"], "・".join(k for k in PHYS_PRESETS_ if not k.startswith("_"))))
    out = {}
    for k, v in p.items():
        if k == "preset":
            out.update({k2: json.loads(json.dumps(v2)) for k2, v2 in pr.items() if k2 not in p})
        else:
            out[k] = v
    return out


for p_ in [phys_preset_(q_) for q_ in EXTRAS.get("physics", [])]:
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
           "bodyTurn3d", "legCurve", "hipLean", "hipStatic", "mouseRoll", "headSpring", "bodyY", "legIK", "keyEyeUnderFade", "camMouth", "exprAlt", "format"):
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
