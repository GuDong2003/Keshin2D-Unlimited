# -*- coding: utf-8 -*-
# layer_ops の処理「hat_parts」: 帽子の絵の一部を、別のレイヤーに分ける
# 実行役は build/s70_layer_ops.py（char.json の layer_ops の順に呼ぶ）。ほかの段階と同じ名前の場所（globals）で動く（spec・CHAR・np・cv2 など）。
# 前は s85_layer_order.py の、いちばん外のループだった（Unlimited のリファクタリングの段階 2 で、中身を変えずに関数にした。continue → return）

# ---------- 帽子の絵の一部を、別のレイヤーに分ける（char.json の hat_parts。書かなければ、しない = 前と同じ）
#   [{"name": レイヤー名, "box": [x0, y0, x1, y1], "cut": [x0, y0, x1, y1]}, ...]（3 倍の絵の画素）
#   同じ 1 つの硬い物でも、髪との重なりが、場所で違う物に使う（ヘッドホン: 頭の上のバンドと金具は髪の上、耳のカップは、外側の髪の手前・顔の横の房の奥）。
#   box に入る所を、別のレイヤー（パスは帽子と同じ = エンジンは、同じ面・同じ式で動かす。分けた所のつなぎ目は、ずれない）にして、帽子のすぐ下へ入れる。
#   帽子からは、cut に入る所を抜く（省略で box と同じ）。box を cut より広く取ると、その差の所は、両方のレイヤーに同じ絵が入る
#   （2 枚は、別々の網で動かすので、ぴったり切り分けると、つなぎ目に、細いすき間が出ることがある）。重ね順は、下の layer_order で決める。
#   エンジンには、分けたレイヤーの名前を hatParts として渡す（帽子のドームの高さを、分けた全部を合わせた範囲で決める）
HAT_PARTS = []


def op_hat_parts(hp_, k_):
    names_ = [n_ for n_, *_ in spec]
    if LAYER_NAMES["hat"] not in names_ or spec[names_.index(LAYER_NAMES["hat"])][2] is None:
        print("hat_parts: 帽子のレイヤーが無いので、%s は分けません" % hp_.get("name"))
        return
    i_ = names_.index(LAYER_NAMES["hat"])
    r_, a_ = spec[i_][2]

    def hat_box_(b_):
        m_ = np.zeros(a_.shape, bool)
        m_[max(0, int(b_[1])):max(0, int(b_[3])), max(0, int(b_[0])):max(0, int(b_[2]))] = True
        return m_
    mb_ = hat_box_(hp_["box"])
    mc_ = hat_box_(hp_.get("cut", hp_["box"])) & mb_
    if not (a_ * mb_ > 0.5).any():
        print("hat_parts: %s の box に、帽子の絵がありません（範囲を確かめます）" % hp_["name"])
        return
    spec.insert(i_, (hp_["name"], spec[i_][1], (r_, a_ * mb_), False))
    spec[i_ + 1] = spec[i_ + 1][:2] + ((r_, a_ * ~mc_),) + spec[i_ + 1][3:]
    HAT_PARTS.append(hp_["name"])
    print("hat_parts: 帽子から %s を分けた（%d 画素。帽子から抜いた所 %d 画素）" % (hp_["name"], int((a_ * mb_ > 0.5).sum()), int((a_ * mc_ > 0.5).sum())))


LAYER_OP_FUNCS["hat_parts"] = op_hat_parts
