# -*- coding: utf-8 -*-
# build2.py の段階: 追加で描かせて置いた絵（extras.layers）
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。
# もとは build2.py の 1262〜1413 行目（Unlimited のリファクタリングの段階 1 で、書き方を変えずに分けた）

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
    # "before": 置き換えずに、指定したレイヤーのすぐ下へ足す（書かなければ何もしない = 前と同じ）。
    #   {"name": レイヤー名, "job": 番号, "before": その下に入れるレイヤー名, "path": パス（省略で、そのレイヤーと同じ）}
    #   背中の羽のように、後ろ髪（いちばん下の「後ろ髪2」。髪の段階で、髪の層・房に置き換わる場所）より奥に置く物。
    #   動きは path で決まる（羽は "上半身"。書かないと、後ろ髪と同じ、頭の動きになる）。同じ before を何枚か書くと、書いた順（下から上）に並ぶ
    for e_ in EXTRAS.get("layers", []):
        if not e_.get("before") or e_.get("after"):
            continue
        f_ = os.path.join(os.environ["EXTRAS_DIR"], (EXTRAS.get("jobs", {}).get(e_["job"]) or {}).get("out", "_no_job_%s" % e_["job"]) + "_placed.png")
        names_ = [n_ for n_, *_ in spec]
        if e_["before"] not in names_ or not os.path.isfile(f_):
            print("extras: %s は足しません（絵が無いか、レイヤーがありません）" % e_["name"])
            continue
        i_ = names_.index(e_["before"])
        r_, a_ = load(f_)
        a_[a_ < 0.03] = 0
        a_ = clip_x_(a_, e_)
        spec.insert(i_, (e_["name"], e_.get("path", spec[i_][1]), (r_, a_), False))
        EXTRA_NAMES.add(e_["name"])
        print("extras: %s の下に %s" % (e_["before"], e_["name"]))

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
