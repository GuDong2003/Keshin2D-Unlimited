# -*- coding: utf-8 -*-
# layer_ops の処理が、共通で使う物。実行役（build/s70_layer_ops.py）が、ほかの処理より先に読み込む。
# 確認の絵は、作業フォルダ（EXTRAS_DIR）の _check/ に書く。作業フォルダの無い書き出し（EXTRAS_DIR が無い）では、作らない


def check_on_():
    """確認の絵を作るか（作業フォルダがあるとき）"""
    return bool(os.environ.get("EXTRAS_DIR"))


def save_check_(name, img):
    """確認の絵を、作業フォルダの _check/<name> に書く（cv2.imwrite と同じ中身。日本語のパスにも書ける）"""
    d_ = os.path.join(os.environ["EXTRAS_DIR"], "_check")
    os.makedirs(d_, exist_ok=True)
    ok_, buf_ = cv2.imencode(os.path.splitext(name)[1] or ".png", img)
    if ok_:
        buf_.tofile(os.path.join(d_, name))
