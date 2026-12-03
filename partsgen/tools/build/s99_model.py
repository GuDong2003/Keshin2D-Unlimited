# -*- coding: utf-8 -*-
# build2.py の段階: model.json を書き出す
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 2415〜2593 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）

MODEL = {"view": CHAR["view"]} if CHAR.get("view") else {}
MODEL["fit"] = {"s": round(float(S), 6), "ox": ox, "oy": oy}      # 3 倍の絵の座標 → モデルの座標（x' = ox + s・x）。基準画像と同じ縮尺で並べる道具（fidscale.py）が使う
MODEL.update({"size": [OW, max(6000, YMAX + 200)], "yMax": YMAX, "tune": TUNE, "params": PARAMS_DEF, "neck": {"complete": bool(os.environ.get("NECKDOWN") or os.environ.get("NECK_ONLY"))}, "layers": layers, "curves": curves})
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
    RNG_ = {}                                          # キーの線が届いている x の範囲（モデルの画素）
    for tom in "RL":                                   # R = 画面左（見本のまま）、L = 画面右（左右を返して置いた）
        c_ = curves["eye" + tom]
        xs_ = np.arange(c_["xa"], c_["xb"] + 1)
        KE_[tom] = {}
        for nm_, k_ in KEY_EYE["keys"].items():
            kx_ = np.arange(k_["xa"], k_["xb"] + 1, dtype=np.float32)
            adj_ = key_eye_adj_(nm_)                     # key_eye_adjust（s21_keyshape.py）。絵と同じだけ、線も縮め・ずらす
            if adj_ is None:
                if tom == "R":
                    wx_, wdy_ = cxL_ + (kb_[0] + (kx_ + 0.5) * sxk_ - cxL_) * KSX_, 0.0
                else:
                    wx_, wdy_ = cxR_ + (KEY_EYE_POS[0] + (kb_[2] - kb_[0]) - (kx_ + 0.5) * sxk_ - cxR_) * KSX_, float(KEY_EYE_POS[1])
                ksy_ = KSY_
            else:
                asx_, asy_, adx_, ady_ = adj_
                ksx_, ksy_ = KSX_ * asx_, KSY_ * asy_
                if tom == "R":
                    wx_, wdy_ = cxL_ + (kb_[0] + (kx_ + 0.5) * sxk_ - cxL_) * ksx_ + adx_, ady_
                else:
                    wx_, wdy_ = cxR_ + (KEY_EYE_POS[0] + (kb_[2] - kb_[0]) - (kx_ + 0.5) * sxk_ - cxR_) * ksx_ - adx_, float(KEY_EYE_POS[1]) + ady_
            mx_ = ox + S * wx_
            od_ = np.argsort(mx_)
            conv_ = lambda arr: [round(float(t), 1) for t in np.interp(xs_, mx_[od_], (oy + S * (cyL_ + (kb_[1] + np.asarray(arr, np.float32) * syk_ - cyL_) * ksy_ + KDY_ + wdy_))[od_])]
            KE_[tom][nm_] = {"T": conv_(k_["T"]), "B": conv_(k_["B"]), "L": conv_(k_["L"]), "closed": bool(k_.get("closed"))}
            RNG_[(tom, nm_)] = (float(mx_.min()), float(mx_.max()), adj_)
            if CHAR.get("key_eye_trim"):
                # キーの線が無い列（シートの白目の外）では、目の開き（L − B）を 0 にする（char.json の key_eye_trim: true。書かなければ前と同じ）。
                # モデルの白目の絵（目の枠の絵から取る）が、シートの白目より、目頭・目尻の側へ広いと、線の無い列は、端の値のまま平らに延びる。
                # まつげの帯は、そこで細くなって下がるので、帯の上・外に、白目が、薄い色のかけらとして出る（目頭で、幅 20・高さ 10 ほど出た例がある）
                out_ = (xs_ < mx_.min()) | (xs_ > mx_.max())
                KE_[tom][nm_]["L"] = [b_ if o_ else l_ for b_, l_, o_ in zip(KE_[tom][nm_]["B"], KE_[tom][nm_]["L"], out_)]
            ksl_ = CHAR.get("key_eye_slope")
            if ksl_:
                # 目の開き（L − B）が、目尻・目頭の端から増える速さに上限を付ける（char.json の key_eye_slope = 1 列あたりのモデルの画素。書かなければ前と同じ）。
                # 白目の端が縦にまっすぐ切れて取れたキー（にらみの目: 目尻の影の所で、開きが 1 列で 65 画素とんだ例がある）で、白目が目尻の外へ四角くはみ出すのを、くさび形に閉じる。
                # 数 1 つなら、全部のキーの両端（前と同じ）。{"glare": {"outer": 3.5}} のように書くと、そのキーの、目尻（outer）・目頭（inner）・両方（both）だけ
                #（"default" に書いた物は、書かなかったキーに効く）。数 1 つで、開いた目の目頭まで削ると、視線を動かしたとき、瞳が肌の色で切れた（usagi・akuma）
                if isinstance(ksl_, dict):
                    sd_ = ksl_.get(nm_, ksl_.get("default"))
                    sd_ = {"both": sd_} if isinstance(sd_, (int, float)) else (sd_ or {})
                else:
                    sd_ = {"both": ksl_}
                Bv_ = np.asarray(KE_[tom][nm_]["B"], np.float32); o_ = np.maximum(np.asarray(KE_[tom][nm_]["L"], np.float32) - Bv_, 0)
                o0_ = o_.copy()
                fwd_, bwd_ = range(len(o_)), range(len(o_) - 1, -1, -1)
                # 画面左の目（R）は、左の端が目尻。画面右の目（L）は、左の端が目頭
                sweeps_ = [("outer", fwd_), ("inner", bwd_)] if tom == "R" else [("inner", fwd_), ("outer", bwd_)]   # 左の端から先（前と同じ順）
                for side_, rng_ in sweeps_:
                    v_ = sd_.get(side_, sd_.get("both"))
                    if v_ is None:
                        continue
                    ms_ = float(v_); prev_ = 0.0                         # 端の外は、開き 0（目尻・目頭で、白目を閉じる）
                    for i_ in rng_:
                        if o_[i_] > prev_ + ms_:
                            o_[i_] = prev_ + ms_
                        prev_ = o_[i_]
                KE_[tom][nm_]["L"] = [round(float(b_ + v_), 1) for b_, v_ in zip(Bv_, o_)]
                cut_ = float((o0_ - o_).max()) if len(o_) else 0.0
                if nm_ == "open" and cut_ >= 10:
                    print("注意: key_eye_slope が、開いた目（%s）の白目を、最大 %.0f 画素 削りました。視線を動かすと、瞳が肌の色で切れます。"
                          "{\"glare\": {\"outer\": 3.5}} のように、キーと片側を指定します" % (tom, cut_))
    # key_eye_adjust の dx で横へずらしたキー（auto_calib の closed が足した物も）: 線が目の端まで届かない列は、端の値のまま平らに延びていた
    # （np.interp）。開いた目の線は、目頭で下へ曲がって細くなるので、その差だけ、開いた目の絵が、目頭で上へ引き伸ばされた（akuma: まばたきの途中・
    # 半目で、目頭の先が上へはねた。目頭の手前 30 列での段差 20〜45 画素）。届かない列は、端の値から、開いた目の線の変わり方に沿って延ばす。
    # そのキーの絵は、そこに何も描かれていないので、変わらない。dx を書かなければ（auto_calib も足さなければ）、前と同じ
    for tom in "RL":
        if "open" not in KE_[tom]:
            continue
        cv_ = curves["eye" + tom]; xs_ = np.arange(cv_["xa"], cv_["xb"] + 1, dtype=np.float32)
        ko_ = {c_: np.asarray(KE_[tom]["open"][c_], np.float32) for c_ in "TBL"}
        for nm_, k_ in KE_[tom].items():
            lo_, hi_, adj_ = RNG_[(tom, nm_)]
            if nm_ == "open" or adj_ is None or not adj_[2]:
                continue
            v_ = {c_: np.asarray(k_[c_], np.float32) for c_ in "TBL"}
            ins_ = np.where((xs_ >= lo_) & (xs_ <= hi_))[0]
            if not len(ins_):
                continue
            n_ext_ = 0
            for e_, idx_ in ((int(ins_[-1]), np.arange(int(ins_[-1]) + 1, len(xs_))), (int(ins_[0]), np.arange(0, int(ins_[0])))):
                if not len(idx_):
                    continue
                n_ext_ += len(idx_)
                # 上のふち T は、開いた目の線と同じだけ動かし、帯の太さ（B − T）は、端の列での、開いた目との太さの比のまま（形の相似）
                th_o_ = ko_["B"] - ko_["T"]
                r_ = float(v_["B"][e_] - v_["T"][e_]) / max(float(th_o_[e_]), 1.0)
                v_["T"][idx_] = v_["T"][e_] + (ko_["T"][idx_] - ko_["T"][e_])
                v_["B"][idx_] = v_["T"][idx_] + np.maximum(th_o_[idx_] * r_, 2.0)
                if CHAR.get("key_eye_trim"):
                    v_["L"][idx_] = v_["B"][idx_]          # 線の無い列は、目の開き 0（上の key_eye_trim と同じ）
                else:
                    v_["L"][idx_] = np.maximum(v_["L"][e_] + (ko_["L"][idx_] - ko_["L"][e_]), v_["B"][idx_])
            for c_ in "TBL":
                k_[c_] = [round(float(t_), 1) for t_ in v_[c_]]
            if n_ext_:
                print("目キー %s%s: 線の届かない %d 列を、開いた目の線に沿って延ばしました（key_eye_adjust の dx %+d）" % (nm_, tom, n_ext_, int(adj_[2])))
    MODEL["keyEye"] = KE_
    if "open" in KE_.get("R", {}) and "U" in curves.get("eyeR", {}):
        # 目のシートの開いた目と、目の枠の絵（31。基準画像の目の位置と開き）の、高さと開きの比べ（モデルの画素。まん中の 5 割の平均）
        cv_ = curves["eyeR"]; ko_ = KE_["R"]["open"]
        def m50_(v_):
            v_ = np.asarray(v_, np.float32); q_ = len(v_) // 4
            return float(np.mean(v_[q_:len(v_) - q_]))
        dT_ = m50_(ko_["B"]) - m50_(cv_["U"]); dB_ = m50_(ko_["L"]) - m50_(cv_["L"])
        oh_ = m50_(np.asarray(ko_["L"]) - np.asarray(ko_["B"])); fh_ = m50_(np.asarray(cv_["L"]) - np.asarray(cv_["U"]))
        print("目の高さ（シートの開いた目 − 目の枠の絵 31、モデルの画素。+ で下）: 上まぶた %+.1f・下まぶた %+.1f、開き %.1f / %.1f（%.2f 倍）" % (dT_, dB_, oh_, fh_, oh_ / max(fh_, 1)))
        if abs(dB_) >= 6:
            print("  → key_eye_dy を %+d にすると、目の枠の絵の高さに合う（3 倍の絵の画素。今 %+d）" % (int(round(float(CHAR.get("key_eye_dy", 0)) - dB_ / S)), int(round(float(CHAR.get("key_eye_dy", 0))))))
        if oh_ / max(fh_, 1) <= 1.06 and CHAR.get("key_eye_rest") is not None and float(CHAR["key_eye_rest"]) < 0.95:
            print("  注意: シートの開いた目は、見開いていません（%.2f 倍）。key_eye_rest %.2f は、上まぶたを下げすぎ、細めた目を混ぜて平らにします" % (oh_ / max(fh_, 1), float(CHAR["key_eye_rest"])))
    if (KEY_EYE.get("crease") or {}).get("key") in KEY_EYE["keys"] and "crease" in KEY_EYE_IMG:
        MODEL["keyEyeCrease"] = KEY_EYE["crease"]["key"]       # 二重の線（目キー_crease）を取ったコマの名前。エンジンは、そのコマの線を基準に動かす
        if auto_on_("crease") and "keyEyeCreaseFollow" not in RAW_CHAR and os.path.isfile(os.path.join(KEY_DIR, "eye_crease.png")):
            # auto_calib の crease: 二重の線が、目を開けたとき、帯の上に見える動く割合（keyEyeCreaseFollow）を決める（シートの絵の座標で測る）。
            # 0.4（エンジンの既定）で、開いた目の帯の上のふちとの余裕が、モデルで 6 画素に足りなければ、余裕が約 10 画素になる割合（0.4〜0.92）
            ck_ = KEY_EYE["crease"]["key"]; ko_, kc_ = KEY_EYE["keys"]["open"], KEY_EYE["keys"][ck_]
            ca_ = imread_rgba(os.path.join(KEY_DIR, "eye_crease.png"))[..., 3].astype(np.float32)
            A_, D_ = [], []
            for x_ in range(max(ko_["xa"], kc_["xa"]), min(ko_["xb"], kc_["xb"]) + 1):
                col_ = ca_[:, x_]
                if col_.sum() < 255:
                    continue
                yc_ = float((np.arange(len(col_)) * col_).sum() / col_.sum())
                to_, tc_ = ko_["T"][x_ - ko_["xa"]], kc_["T"][x_ - kc_["xa"]]
                A_.append(to_ - yc_); D_.append(to_ - tc_)
            if A_:
                pm_ = syk_ * KSY_ * S                                    # シートの 1 画素 = モデルの何画素か
                A_, D_ = float(np.median(A_)), float(np.median(D_))
                g4_ = (A_ - D_ * 0.4) * pm_
                print("auto_calib: 二重の線の、開いた目での余裕（0.4 のとき）%+.1f（モデルの画素）" % g4_)
                if g4_ < 6 and D_ != 0:
                    f_ = round(max(0.4, min(0.92, (A_ - 10.0 / pm_) / D_)), 2)
                    MODEL["keyEyeCreaseFollow"] = f_; AUTO_LOG["keyEyeCreaseFollow"] = f_
                    print("auto_calib: keyEyeCreaseFollow = %.2f（開いた目で、帯の上に約 10 画素）" % f_)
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
           "bodyTurn3d", "legCurve", "hipLean", "hipStatic", "mouseRoll", "headSpring", "bodyY", "legIK", "keyEyeUnderFade", "camMouth", "exprAlt", "format", "keyEyeCreaseFollow", "keyEyeCreaseSmooth", "puruCamSync"):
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
if AUTO_LOG and os.environ.get("EXTRAS_DIR"):
    # auto_calib で決めた値（char.json に書いていない物だけ）。手で決めるときは、この値を char.json に写して直す
    os.makedirs(os.path.join(os.environ["EXTRAS_DIR"], "_check"), exist_ok=True)
    json.dump(AUTO_LOG, open(os.path.join(os.environ["EXTRAS_DIR"], "_check", "auto_calib.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
