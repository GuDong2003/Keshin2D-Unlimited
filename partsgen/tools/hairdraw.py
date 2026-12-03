# -*- coding: utf-8 -*-
"""hairdraw.py <キャラ名> <段階> [部分...]   髪を「重ねる層」（層 1 つ = レイヤー 1 つ）で描かせて組む（手順は WORKFLOW.md の段階 5b）

段階（この順）:
  key             髪型を整理した、キャラクターの完成絵（キービジュアル）を描かせる。髪のパーツを作る前に、全体の絵で髪型を決める。
                  指示文は chars/<キャラ名>/prompts/hair_key.txt。00_base_3x.png（PY upscale の出力）と、char.json の hair.back の box・size が要る
  guide <部分>    層ごとに、基準画像（00_base_3x.png。hair.layer_ref: "key" ならキービジュアル）の範囲を切り出した見本と、描く層を薄いピンクで示した目印を作る
                  （描かせない。先に見て確かめる）
  draw <部分>     層を 1 つずつ描かせる（mirror の層は描かせない）。指示文は codex/hair_layer.txt
  locks           描かせた層を置いて、hair/layers/hair_locks.json にする（hairlayers.py）。前の土台の、おでこへのぞく所も抜く（hair_base_clip_gaps）
部分は front（前の髪: 頭頂ベース・前髪・横髪）と back（後ろ髪）。層は char.json の hair.<部分>.layers（くわしくは hairlayers.py と、ひな形・usagi・akuma の char.json）。
房で作る髪の手順（design・parts・map・split・gaps と hairlocks.py・hairclumps.py。前の作り方）は、段階 4 で外した。
作業フォルダは <キャラの作業フォルダ>/hair（src: 描かせた絵、grp: 目印、layers: 出来上がり）。作業フォルダの置き場所は kenv.py（環境変数 KESHIN2D_WORK で変えられる）。
"""
import sys, os, json, glob, shutil, subprocess, threading, time, copy
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

for _f in (sys.stdout, sys.stderr):
    try:
        _f.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
HERE = os.path.dirname(os.path.abspath(__file__))
PARTSGEN = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import kenv
CODEX = os.path.join(HERE, 'codex')


def codex_exe():
    exe = kenv.codex_exe()                           # 探し方は kenv.py（pipeline.py と同じ）
    if not exe:
        sys.exit('Codex CLI が見つかりません。環境変数 CODEX_EXE に codex の実行ファイルを指定してください。')
    return exe


class Ctx:
    def __init__(self, char):
        self.char = char
        self.chardir = os.path.join(PARTSGEN, 'chars', char)
        cfg = os.path.join(self.chardir, 'char.json')
        if not os.path.isfile(cfg):
            sys.exit('キャラの設定がありません: ' + cfg)
        self.conf = json.load(open(cfg, encoding='utf-8'))
        self.hair = self.conf.get('hair') or sys.exit('char.json に "hair" がありません')
        # 完成絵の見本（chara.png）の背景色。char.json の hair.ref_bg: [R, G, B]（書かなければ白 = 前と同じ）。
        # 髪が白・白銀のキャラは、白い背景では、髪の外形（毛先・はねた毛）が背景に溶けて、見本から読み取れない。
        # キャラの絵に無い色（髪より暗く、服より明るい色）にする（WORKFLOW.md の段階 2）
        self.ref_bg = tuple(int(v) for v in self.hair.get('ref_bg', (255, 255, 255)))
        self.work = kenv.char_work(char)
        self.hd = os.path.join(self.work, 'hair')
        for d in ('src', 'grp', 'jobs'):
            os.makedirs(os.path.join(self.hd, d), exist_ok=True)

    def src(self, name):
        return os.path.join(self.hd, 'src', name + '.png')

    def crop(self, stem, part, bg):
        """3 倍の絵の、その部分の範囲を、背景色に重ねて切り出す"""
        pc = self.hair[part]
        p = os.path.join(self.work, stem + '_3x.png')
        if not os.path.isfile(p):
            sys.exit('3 倍の絵がありません（先に PY upscale <キャラ名> を）: ' + p)
        im = Image.open(p).convert('RGBA')
        b = Image.new('RGBA', im.size, tuple(bg) + (255,)); b.alpha_composite(im)
        # 範囲が、絵の外へ出てもよい（外は、背景色で埋める）。髪が、絵の幅いっぱい・絵の上の端まであるキャラ（大きく広がる髪、高いアホ毛）は、
        # 余白を 1 割取ると、範囲が絵からはみ出す。PIL の crop のままだと、はみ出した所が黒くなり、描かせた絵に黒い帯が入る
        x0, y0, x1, y1 = [int(round(v)) for v in pc['box']]
        out = Image.new('RGBA', (x1 - x0, y1 - y0), tuple(bg) + (255,))
        out.paste(b, (-x0, -y0))
        return out.convert('RGB').resize(tuple(pc['size']), Image.LANCZOS)




def run_jobs(c, jobs, par=4):
    """jobs: [(出力の名前, 指示文, {渡す名前: PIL の絵})]。同時に par 個まで。出来た絵は hair/src/<名前>.png"""
    if os.environ.get('HAIR_ONLY'):                 # HAIR_ONLY=front_in_1,back_in_0: その絵だけ描き直す
        jobs = [j_ for j_ in jobs if j_[0] in os.environ['HAIR_ONLY'].split(',')]
    exe = codex_exe(); res = {}; sem = threading.Semaphore(par)

    def one(name, prompt, ins):
        with sem:
            job = os.path.join(c.hd, 'jobs', name)
            shutil.rmtree(job, ignore_errors=True); os.makedirs(job)
            args = []
            for nm, im in ins.items():
                im.save(os.path.join(job, nm + '.png')); args += ['-i', nm + '.png']
            open(os.path.join(job, 'prompt.txt'), 'w', encoding='utf-8').write(prompt)
            t0 = time.time()
            try:
                with open(os.path.join(job, 'out.txt'), 'wb') as log:
                    subprocess.run([exe, 'exec', '--skip-git-repo-check', '-s', 'workspace-write', '-C', job] + args + ['-'],
                                   input=prompt.encode('utf-8'), stdout=log, stderr=subprocess.STDOUT, cwd=job, timeout=420)
            except subprocess.TimeoutExpired:
                pass
            got = os.path.join(job, name + '.png')
            if os.path.isfile(got):
                dst = c.src(name)
                if os.path.isfile(dst):                      # やり直しのときは、前の絵を残す
                    os.makedirs(os.path.join(c.hd, '_tries'), exist_ok=True)
                    shutil.move(dst, os.path.join(c.hd, '_tries', '%s_%d.png' % (name, int(os.path.getmtime(dst)))))
                shutil.copy(got, dst)
                im = Image.open(dst).convert('RGBA')
                n = cv2.connectedComponentsWithStats((np.asarray(im)[..., 3] > 128).astype(np.uint8))[0] - 1
                b = Image.new('RGBA', im.size, (0, 200, 0, 255)); b.alpha_composite(im)
                os.makedirs(os.path.join(c.hd, '_check'), exist_ok=True)
                b.convert('RGB').save(os.path.join(c.hd, '_check', 'v_' + name + '.png'))
                res[name] = '%3d 秒  大きさ %s  塊 %d' % (time.time() - t0, im.size, n)
            else:
                res[name] = '%3d 秒  失敗（記録: %s）' % (time.time() - t0, os.path.join(job, 'out.txt'))

    th = [threading.Thread(target=one, args=j) for j in jobs]
    for t in th: t.start()
    for t in th: t.join()
    for name, _, _ in jobs:
        print('%-16s %s' % (name, res.get(name)))
    print('緑の背景に重ねた確認画像:', os.path.join(c.hd, '_check'))


def tpl(name, **kw):
    s = open(os.path.join(CODEX, name), encoding='utf-8').read()
    for k, v in kw.items():
        s = s.replace('{' + k + '}', str(v))
    return s




def key(c, part):
    """髪型を整理した、キャラクターの完成絵（キービジュアル）を描かせる。髪のパーツを作る前に、顔・帽子・服と合わせた全体の絵で、髪型を決める。
    （髪だけの絵を、前と後ろで別々に描かせてからパーツにしたら、塗り・動き・パーツ分けは良くても、髪型の全体としてのまとまりが足りなかった）
    HAIR_KEY_N=2 で、案を 2 枚。出来た絵は hair/src/key_1.png …（範囲は、後ろ髪の範囲 = 頭のまわりの全体）"""
    if part != 'back':
        return
    kp = os.path.join(c.chardir, 'prompts', 'hair_key.txt')
    if not os.path.isfile(kp):
        sys.exit('指示文がありません: ' + kp)
    pr = open(kp, encoding='utf-8').read()
    if '{OUT}' not in pr:
        sys.exit('hair_key.txt に {OUT} がありません。保存する名前を {OUT}.png と書いてください（同じ指示文で、案を key_1・key_2 … と描かせます）')
    chara = c.crop('00_base', 'back', c.ref_bg)
    run_jobs(c, [('key_%d' % (i + 1), pr.replace('{OUT}', 'key_%d' % (i + 1)), {'chara': chara}) for i in range(int(os.environ.get('HAIR_KEY_N', 2)))])














# ---------------------------------------------------------------- layers（重ねる層の方式。hair.<部分>.layers）
ROLE_LAYER = {
    ('front', 'base'): '### このパーツの役目: 頭頂の土台（揺れない）\n頭の上をおおう、髪の面の土台です。この上に、前髪・横の房が重なります。ピンクの範囲いっぱいを、つながった 1 枚の髪の面として描きます。'
                       '角・ケモ耳・帽子・髪飾りなどの小物は描かず、その下に隠れていた髪を、まわりと同じ絵柄で補って描きます。下の端は、前髪の毛先どうしのすき間（おでこが見える高さ）より上で終わらせ、前髪の根元の裏だけで、輪郭線を引かず、透明へやわらかく消します（おでこまで伸ばしません）。輪郭線を描くのは、頭の外側（上・左右）だけです。',
    ('back', 'base'): '### このパーツの役目: 後頭部と背中の土台（揺れない）\n頭の後ろと、首・肩の後ろをおおう、後ろ髪の土台です。この上に、後ろの房が重なります（大きく揺れても、背景の穴が開かないための土台）。'
                      'ピンクの範囲いっぱいを、つながった 1 枚の髪の面として描きます。顔・首・服・角・ケモ耳・帽子・髪飾りなどの小物の裏に隠れていた所も、髪で補って描きます。下の端は、ピンクの範囲の下の端（服の裏に隠れる高さ）で、ゆるい波の形で自然に終わらせます。',
    ('front', 'clump'): '### このパーツの役目: 揺れる房 1 つ（顔より手前）\n根元を支点に、1 つの房として揺れます。房の全体を、ちぎれず、つながった 1 つの形で描きます。',
    ('back', 'clump'): '### このパーツの役目: 揺れる房 1 つ（顔と体より奥）\n根元を支点に、1 つの房として揺れます。房の全体を、ちぎれず、つながった 1 つの形で描きます。',
}


def layer_list(c, part):
    sys.path.insert(0, HERE)
    import hairlayers
    return hairlayers, hairlayers.resolve(part, c.hair[part]['layers'])


def layer_guides(c, part):
    """層ごとの見本（chara）と目印（guide）。hair/grp/layer_<id>_chara.png・_guide.png と、一覧 hair/grp/_layer_guides_<部分>.png"""
    hl, L = layer_list(c, part)
    p = os.path.join(c.work, '00_base_3x.png')
    if not os.path.isfile(p):
        sys.exit('基準画像（3 倍）がありません: ' + p)
    base = Image.open(p).convert('RGBA')
    if c.hair.get('layer_ref') == 'key':
        # hair.layer_ref: "key"（書かなければ、基準画像 = 前と同じ）: 層の見本を、選んだキービジュアル（hair/src/key.png）から切り出す。
        # キービジュアルは、後ろ髪の範囲（hair.back.box）で描いてあるので、3 倍の絵の座標へ置き直してから切り出す。
        # 選んでもらった髪の描き方（房のまとまり・色）を、層の絵に写させる（akuma）。置くときの位置合わせ（HD locks）は、基準画像のまま
        if not os.path.isfile(c.src('key')):
            sys.exit('hair.layer_ref が "key" ですが、キービジュアルがありません: ' + c.src('key'))
        kb = c.hair['back']['box']
        k = Image.open(c.src('key')).convert('RGBA').resize((int(kb[2] - kb[0]), int(kb[3] - kb[1])), Image.LANCZOS)
        kbase = Image.new('RGBA', base.size, tuple(c.ref_bg) + (255,))
        kbase.alpha_composite(k, (int(kb[0]), int(kb[1]))) if kb[0] >= 0 and kb[1] >= 0 else kbase.paste(k, (int(kb[0]), int(kb[1])))
        base = kbase
        print('層の見本: キービジュアル（hair/src/key.png）から切り出す')
    tiles = []; f = hl.font(24); res = {}
    for e in L:
        if e.get('mirror'):
            print('%-14s 描かせない（%s を x=%s で左右に返す）' % (e['name'], e['mirror']['of'], e['mirror'].get('axis', c.hair.get('center_x'))))
            continue
        chara = hl.crop_base(base, e['ebox'], e['size'], c.ref_bg)
        guide = hl.guide_image(chara, e)
        chara.save(os.path.join(c.hd, 'grp', 'layer_%s_chara.png' % e['id'])); guide.save(os.path.join(c.hd, 'grp', 'layer_%s_guide.png' % e['id']))
        res[e['id']] = (chara, guide)
        t = guide.copy(); s_ = 520.0 / max(t.size); t = t.resize((int(t.width * s_), int(t.height * s_)), Image.LANCZOS)
        tile = Image.new('RGB', (540, 600), (255, 255, 255)); tile.paste(t, ((540 - t.width) // 2, 70))
        ImageDraw.Draw(tile).text((8, 4), '%s  (%s)\nz %s  %s  範囲 %s' % (e['name'], e['id'], e['z'], e['role'] if e['role'] == 'base' else e['g'], e['ebox']), fill=(0, 0, 0), font=f)
        tiles.append(np.asarray(tile))
        print('%-14s %s  描かせる大きさ %s  範囲（広げたあと） %s' % (e['name'], e['id'], e['size'], e['ebox']))
    if tiles:
        rows = [np.hstack(tiles[i:i + 5] + [np.full_like(tiles[0], 255)] * (5 - len(tiles[i:i + 5]))) for i in range(0, len(tiles), 5)]
        Image.fromarray(np.vstack(rows)).save(os.path.join(c.hd, 'grp', '_layer_guides_%s.png' % part))
        print('一覧:', os.path.join(c.hd, 'grp', '_layer_guides_%s.png' % part))
    return L, res


def layer_draw(c, part):
    L, res = layer_guides(c, part)
    jobs = []
    for e in L:
        if e.get('mirror'):
            continue
        chara, guide = res[e['id']]
        pr = tpl('hair_layer.txt', OUT=e['id'], NAME=e['name'], W=e['size'][0], H=e['size'][1],
                 ROLE=ROLE_LAYER[(part, 'base' if e['role'] == 'base' else 'clump')], NOTE=e.get('note') or '（とくになし）')
        jobs.append((e['id'], pr, {'chara': chara, 'guide': guide}))
    run_jobs(c, jobs)


def layer_locks(c):
    h = c.hair
    cfg = {'out': 'layers', 'center_x': h['center_x'], 'head_r': h['head_r'], 'bangs_tip_y': h['bangs_tip_y'], 'ref_bg': list(c.ref_bg),
           'base': os.path.join(c.work, '00_base_3x.png'), 'src': os.path.join(c.hd, 'src'),
           'parts': {part: h[part]['layers'] for part in ('front', 'back') if part in h and h[part].get('layers')}}
    # 前の土台の、おでこへのぞく所を抜く（char.json の hair_base_clip_gaps。"format": 2 の初期値 {"margin": 24, "feather": 12}。null で、しない）
    sys.path.insert(0, HERE)
    from charfmt import with_defaults
    bcg = with_defaults(copy.deepcopy(c.conf)).get('hair_base_clip_gaps')
    if isinstance(bcg, dict):
        cfg['base_clip_gaps'] = bcg
    p = os.path.join(c.hd, 'hairlayers.json')
    json.dump(cfg, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    sys.exit(subprocess.run([sys.executable, '-I', os.path.join(HERE, 'hairlayers.py'), p]).returncode)


# ---------------------------------------------------------------- locks


def locks(c):
    """描かせた層を置いて、hair/layers/hair_locks.json にする（hairlayers.py）。房で作る髪の手順（前の作り方）は、段階 4 で外した"""
    h = c.hair
    if not any(part in h and h[part].get('layers') for part in ('front', 'back')):
        sys.exit('char.json の hair.front・hair.back に "layers" がありません（髪は、重ねる層の方式で作ります。WORKFLOW.md の段階 5b）')
    layer_locks(c)


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    c = Ctx(sys.argv[1]); st = sys.argv[2]; parts = sys.argv[3:] or [p for p in ('front', 'back') if p in c.hair]
    if st == 'locks':
        locks(c)
    for part in parts:
        if st == 'key':
            key(c, part)
        elif st in ('guide', 'draw'):
            if not c.hair[part].get('layers'):
                sys.exit('char.json の hair.%s に "layers" がありません（髪は、重ねる層の方式で作ります）' % part)
            (layer_guides if st == 'guide' else layer_draw)(c, part)
        else:
            sys.exit('知らない段階: %s（使えるのは key・guide・draw・locks）' % st)
