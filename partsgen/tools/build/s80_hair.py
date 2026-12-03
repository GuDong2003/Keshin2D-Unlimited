# -*- coding: utf-8 -*-
# build2.py の段階: 房・層に分けた髪（hair_locks.json）を、レイヤーの並びへ入れる
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 1970〜2095 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）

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
    # 根元を覆う房（つむじの巻き毛など）の名前を書いて、その下へ入れる。層の名前は、char.json の hair.front.layers の name（重なりは hair/layers/_layers_overlay.png）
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
    # char.json の hair_clump_tune（書かなければ何もしない = 前と同じ）: 房ごとの揺れの調整。{"<レイヤー名>": {...}}
    #   amp: 曲がる大きさの倍率・strand: この房のばらつきの倍率（0〜1）・sync: true で、種類ごとに 1 つの「まん中の値」のばねを一緒に使う・wrap: 房ごとの hairWrap
    #   房ではないレイヤー（後頭部 = 長い後ろ髪の土台）も、g・root・tip（3 倍の絵の座標）を書けば、房として揺れる（頭に付けたままにしない）。
    #   長い後ろ髪の両側だけが大きく揺れて、まん中の後頭部との間が開いた（akuma）。後頭部を、両側と同じ高さの軸・同じばねで揺らす
    for nm_, ct_ in (CHAR.get("hair_clump_tune") or {}).items():
        if not isinstance(ct_, dict):
            continue
        if nm_ not in LOCK_META:
            if not (ct_.get("g") and ct_.get("root") and ct_.get("tip")) or nm_ not in [n_ for n_, *_ in spec]:
                print("hair_clump_tune: %s は房ではなく、g・root・tip がそろっていないか、レイヤーがありません。飛ばします" % nm_)
                continue
            LOCK_META[nm_] = {"g": ct_["g"], "d": float(ct_.get("d", 0.0)), "shared": False}
        for pk_ in ("root", "tip"):
            if ct_.get(pk_):
                LOCK_META[nm_][pk_] = [round(ox + S * ct_[pk_][0], 1), round(oy + S * ct_[pk_][1], 1)]
        for fk_ in ("amp", "strand", "wrap"):
            if isinstance(ct_.get(fk_), (int, float)):
                LOCK_META[nm_][fk_] = float(ct_[fk_])
        if ct_.get("sync"):
            LOCK_META[nm_]["sync"] = True
        print("hair_clump_tune: %s %s" % (nm_, {k_: v_ for k_, v_ in LOCK_META[nm_].items() if k_ not in ("d", "shared")}))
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
