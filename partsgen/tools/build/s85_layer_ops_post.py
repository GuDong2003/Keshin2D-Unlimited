# -*- coding: utf-8 -*-
# build2.py の段階: レイヤーの後処理（char.json の layer_ops）の、髪のあとの分を行う（layer_cut_top・hat_parts・layer_order など）。
# 髪より前の分と、layer_ops の書き方は s70_layer_ops.py。処理の中身は build/ops/<名前>.py
# build2.py が、ほかの段階と同じ名前の場所（globals）で、順に実行する（ここだけで単独には動かない）。

run_layer_ops_(LAYER_OPS_POST)
