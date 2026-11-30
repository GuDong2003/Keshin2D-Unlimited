# 生成した差分の絵（前髪・後ろ髪・ツインテール・開いた口）と、切り出し済みの顔・体のパーツから、
# エンジン（js/avatar.js）が読めるモデル（parts/Lxxx.png と model.json）を書き出す
#   python build2.py <nohair3x> <03_front_hair_3x> <04_back_hair_3x> <05_twintails_3x> <06_mouth_open_3x> <切り出し済み parts> <出力モデルフォルダ>
import sys, os, json, numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

fN, f03, f04, f05, f06, pdir, out = sys.argv[1:8]
os.makedirs(os.path.join(out, "parts"), exist_ok=True)

# 段階ごとのファイル（partsgen/tools/build/s*.py）を、この名前の場所（globals）で、順に実行する。
# 段階どうしは、同じ変数（spec・layers・MODEL など）を引き継ぐ。順番を変えると、出力が変わる
STAGE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build")
STAGES = ["s10_setup.py", "s20_eye_parts.py", "s21_keyshape.py", "s22_eye_lines.py", "s30_head_hair.py", "s40_fit.py", "s50_face_diffs.py", "s60_extras.py", "s65_sparse.py", "s70_layer_ops.py", "s80_hair.py", "s85_layer_ops_post.py", "s90_write.py", "s95_curves.py", "s99_model.py"]
for st_ in STAGES:
    p_ = os.path.join(STAGE_DIR, st_)
    exec(compile(open(p_, encoding="utf-8").read(), p_, "exec"), globals())
