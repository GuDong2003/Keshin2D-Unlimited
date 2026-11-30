# -*- coding: utf-8 -*-
# layer_ops の処理「underlay」: 胴を、腕の下へ延ばす
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・CHAR・np・cv2 など）。
# 前は s70_layer_ops.py の、いちばん外のループだった（Unlimited のリファクタリングの段階 2 で、中身を変えずに関数にした。continue → return）

# ---------- 胴を、腕の下へ延ばす（char.json の layer_ops の {"op": "underlay", ...}、前の書き方では underlay。書かなければ何もしない）
#   [{"layer": "胴", "under": ["腕左", "腕右"], "reach": 0.5}]: 行ごとに、胴の外のふちから、腕の内側のふちから腕の幅の reach（書かなければ 0.5 = まん中）の所まで、胴の色（ふちの少し内側の色）を横へ延ばす。
#   腕を揺らして、胴から離れたとき、脇のすき間に、背景ではなく服の色が見える（腕の外側までは延ばさない。腕が内へ振れたとき、はみ出さない）
def op_underlay(ul_, k_):
    names_ = [n_ for n_, *_ in spec]
    if ul_["layer"] not in names_ or spec[names_.index(ul_["layer"])][2] is None:
        print("underlay: %s はありません" % ul_["layer"]); return
    i_ = names_.index(ul_["layer"]); r0_, a0_ = spec[i_][2]; r0_ = r0_.copy(); a0_ = a0_.copy()
    to_ = a0_ > 0.5
    txs_ = np.where(to_.any(0))[0]; tcx_ = (txs_.min() + txs_.max()) / 2.0
    n_fill_ = 0
    for an_ in ul_.get("under", []):
        if an_ not in names_ or spec[names_.index(an_)][2] is None:
            continue
        aa_ = spec[names_.index(an_)][2][1][:a0_.shape[0]] > 0.5
        axs_ = np.where(aa_.any(0))[0]
        left_ = (axs_.min() + axs_.max()) / 2.0 < tcx_
        # max_gap（書かなければ、全部の行）: 胴の外のふちと、腕の内側のふちが、この画素より離れている行は延ばさない
        #（脇より下の、もとから背景が見えている行まで延ばすと、腕が振れたとき、腰の横に、胴の色の板が飛び出した）。
        # max_ext: 延ばす長さの上限（画素）。y_max: この高さ（3 倍の絵の y）より下の行は延ばさない（腰のベルトの横。腕が振れると、ベルトの色の板と、
        # ブラウスのすその線が、横縞になって見えた）。fade: 延ばす行のいちばん下から、この画素だけ上へ向けて、延ばす長さをすぼめる（横にすぱっと切れない）
        gap_ = ul_.get("max_gap"); ext_ = ul_.get("max_ext"); fade_ = int(ul_.get("fade", 0)); ymax_ = ul_.get("y_max")
        rows_ = []
        for y_ in np.where(aa_.any(1) & to_.any(1))[0]:
            if ymax_ is not None and y_ > ymax_:
                continue
            if ul_.get("y_min") is not None and y_ < ul_["y_min"]:
                continue                                     # y_min: この高さより上（肩の上の端）は延ばさない
            xa_ = np.where(aa_[y_])[0]; xt_ = np.where(to_[y_])[0]
            if gap_ is not None and (xt_.min() - xa_.max() if left_ else xa_.min() - xt_.max()) > gap_:
                continue
            if left_:
                edge_ = xt_.min(); mid_ = int(xa_.max() - float(ul_.get("reach", 0.5)) * (xa_.max() - xa_.min())); src_ = min(edge_ + int(ul_.get("inset", 14)), xt_.max())
            else:
                edge_ = xt_.max(); mid_ = int(xa_.min() + float(ul_.get("reach", 0.5)) * (xa_.max() - xa_.min())); src_ = max(edge_ - int(ul_.get("inset", 14)), xt_.min())
            rows_.append((y_, edge_, mid_, src_))
        ylast_ = rows_[-1][0] if rows_ else 0
        for y_, edge_, mid_, src_ in rows_:
            n_ = (edge_ - mid_) if left_ else (mid_ - edge_ - 1)
            if ext_ is not None:
                n_ = min(n_, int(ext_))
            if fade_ > 0 and y_ > ylast_ - fade_:
                n_ = int(n_ * (ylast_ - y_) / float(fade_))
            if n_ <= 0:
                continue
            if left_:
                r0_[y_, edge_ - n_:edge_] = r0_[y_, src_]; a0_[y_, edge_ - n_:edge_] = 1.0
            else:
                r0_[y_, edge_ + 1:edge_ + 1 + n_] = r0_[y_, src_]; a0_[y_, edge_ + 1:edge_ + 1 + n_] = 1.0
            n_fill_ += n_
    r0_ = np.where((a0_ > 0.5)[..., None] & ~to_[..., None], cv2.GaussianBlur(r0_, (0, 0), 2.0), r0_)
    if ul_.get("as_layer"):
        # as_layer: 名前（書かなければ、胴そのものを延ばす）: 延ばした所だけを、別のレイヤーにして、腕のすぐ下へ入れる
        #（腕が胴の後ろにあるとき。胴そのものを延ばすと、延ばした所が、腕の上にかぶさる）
        add_ = (a0_ > 0.5) & ~to_
        arms_ = [names_.index(an_) for an_ in ul_.get("under", []) if an_ in names_]
        spec.insert(min(arms_) if arms_ else i_, (ul_["as_layer"], spec[i_][1], (r0_, add_.astype(np.float32)), False))
    else:
        spec[i_] = spec[i_][:2] + ((r0_, a0_),) + spec[i_][3:]
    print("underlay: %s を、%s の下へ延ばした（%d 画素）" % (ul_["layer"], "・".join(ul_.get("under", [])), n_fill_))


LAYER_OP_FUNCS["underlay"] = op_underlay
