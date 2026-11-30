// 目と眉（まぶたの線・閉じ目・笑い目）。avatar.js から分けた（Unlimited のリファクタリングの段階 1。中身は変えていない）。
// env: avatar.js の値と関数（EXPR・EYE_XZ・HX・R0・byName・clamp・ex・lerp・makeGroup・model・pose・sstep・tune）、そのときの値（getter）: F
export function setupEyes(env) {
  const { EXPR, EYE_XZ, HX, R0, byName, clamp, ex, lerp, makeGroup, model, pose, sstep, tune } = env;
  // ---- 目 --------------------------------------------------------------------
  // 目パチの絵を切り替える開き: [開いた目のパーツ, 目コマ2, 目コマ3, 目コマ4, 閉じ目]
  const EYE_KEYS = [0.86, 0.68, 0.48, 0.22, 0];
  function makeEye(c) {
    const n = c.U.length;
    const e = { xa: c.xa, xb: c.xb, n, U: Float32Array.from(c.U), L: Float32Array.from(c.L),
      Ut: new Float32Array(n), Lt: new Float32Array(n), Cc: new Float32Array(n), Cs: new Float32Array(n),
      open: 1, smile: 0, gx: 0, gy: 0 };
    const yT = Math.min(...c.U), yB = Math.max(...c.L), H = yB - yT;
    const y0 = (c.U[0] + c.L[0]) / 2, y1 = (c.U[n - 1] + c.L[n - 1]) / 2;
    // 閉じたときの線。u は目頭〜目尻を -1..1 とした位置（外側へ少しはみ出してもよい）
    // 清書した閉じ目（閉じ目R/L・笑い目R/L）があるモデルは、その絵の帯の位置を、閉じたときの線にする（開いた目のまつげが、その絵へ向かって下りる）
    const isR = c === model.curves.eyeR, bc = byName[isR ? '閉じ目R' : '閉じ目L'], bs = byName[isR ? '笑い目R' : '笑い目L'];
    const closedY = (u, smile) => {
      const base = lerp(y0, y1, (u + 1) / 2), arch = 1 - u * u;
      if (bc) {
        const yc = bc.y + bc.h * (0.36 + 0.3 * arch);   // 帯そのもの（端 0.15・まん中 0.75）より平らにする。途中で両端が立って見えないように
        const ys = bs ? bs.y + bs.h * (0.95 - 0.8 * arch) : base + H * (0.28 - 0.26 * arch);
        return lerp(yc, ys, smile);
      }
      return base + H * lerp(0.30 + 0.10 * arch,    // 閉じ目: 下まぶたの近くで浅くたるむ弧（∪）。目安の位置に合わせた
        0.28 - 0.26 * arch, smile);                 // 笑い目: 上へふくらむ弧（∩）
    };
    for (let i = 0; i < n; i++) { const u = (i / (n - 1)) * 2 - 1; e.Cc[i] = closedY(u, 0); e.Cs[i] = closedY(u, 1); }
    const lash = c.lash, xm = (c.xa + c.xb) / 2, xh = (c.xb - c.xa) / 2;
    // アイライン・まつげ用のずれ。線の下のふちが、閉じたときの線にぴったり乗るように動かす
    e.lineDy = (x) => {
      // 清書した閉じ目があるモデル: まつげを、上まぶたのなめらかな曲線（白目の上のふち）と同じだけ下ろす。目の幅の外（目尻のはね・目頭へ下がるまつげ）は、
      // 端の列と同じだけ動かす。まつげの下のふちは、はねや切り口でガタつくので、それを基準にすると、列ごとにずれ方が変わって塊になる
      if (bc) { const j = clamp(Math.round(x - e.xa), 0, n - 1); return e.Ut[j] - e.U[j]; }
      const i = clamp(Math.round(x - lash.xa), 0, lash.Y.length - 1);
      return (closedY(clamp((x - xm) / xh, -1.45, 1.45), e.smile) - lash.Y[i]) * (1 - e.open);
    };
    e.H = H;
    e.hasClosed = !!byName[c === model.curves.eyeR ? '閉じ目R' : '閉じ目L'];
    e.hasSmile = !!byName[c === model.curves.eyeR ? '笑い目R' : '笑い目L'];
    e.hasFrames = e.hasClosed && [2, 3, 4].every((k) => !!byName['目コマ' + k + (c === model.curves.eyeR ? 'R' : 'L')]);
    e.fw = new Float32Array(EYE_KEYS.length); e.ob = 1; e.nw = 0;
    e.hasNarrow = e.hasFrames && !!byName['目コマ6' + (c === model.curves.eyeR ? 'R' : 'L')];
    // 差分シートのあるモデルは、「にこ」と「笑顔」を別の顔にする（どちらも同じ「笑って閉じた目 + 口角」だと、同じ表情に見える）。
    // にこ = 笑って細めた目（開いたまま）+ 閉じた口。笑顔 = 笑って閉じた目 + 開いた口（口のコマがあるモデル）
    if (e.hasNarrow) EXPR['にこ'] = { eyeNarrow: 1, mouthForm: 0.2 };
    if (e.hasFrames && byName['口コマ2']) EXPR['笑顔'] = { eyeSmile: 1, eyeMul: 0, mouthOpen: 0.62, browY: 0.25 };
    e.cb = 0;
    e.group = makeGroup(c.iris[0], c.iris[1], 0.65 * R0, 0.55, 0.75 * R0, { xz: EYE_XZ });
    e.cx = c.iris[0]; e.cy = c.iris[1];
    // まつげの張り出し: 横を向くと、奥側の目は幅が縮む（顔の面に貼り付いた絵として縮む）。まつげは顔の面から立っている毛なので、
    // 目尻より外のまつげ（はね）は縮めず、もとの長さのまま外へ出す。顔の輪郭の線を越えて、外へはみ出して見える（手描きの絵と同じ）。
    // 白目と瞳には使わない（輪郭の外へ出ると変）。強さは tune.lash（0 で無し）
    e.side = c.iris[0] < HX ? -1 : 1;
    e.lashX = (x) => {
      if (!tune.lash) return x;
      const far = clamp(e.side * pose.sinY, 0, 1);
      if (far <= 0) return x;
      const corner = e.side < 0 ? e.xa + 0.12 * n : e.xa + 0.88 * n, d = (x - corner) * e.side;   // 目尻の少し内側から外
      if (d <= 0) return x;
      const k = lerp(1, 1 / Math.max(e.group.sx, 0.35), Math.min(tune.lash, 1.5) * sstep(0, 0.25, far));
      return corner + e.side * d * k;
    };
    // 瞳のぷるん。jx・jy は位置のゆれ(px。ばね)。px・py はまばたきのあとの伸び縮み（横・縦。0 が元の大きさ）、sh はうるみのゆらめき
    e.jig = { jx: 0, jy: 0, vx: 0, vy: 0, pgx: 0, pgy: 0, armed: false, t0: -9, px: 0, py: 0, sh: 0 };
    // 瞳の中のふくらみ（レンズ）の範囲。瞳の絵より少し広い だ円
    { const b = byName[c === model.curves.eyeR ? '瞳ベースR' : '瞳ベースL']; e.lrx = (b ? b.w / 2 : 78) * 1.12; e.lry = (b ? b.h / 2 : 78) * 1.12; }
    e.update = (open, smile, gx, gy) => {
      e.open = open; e.smile = smile; e.gx = gx; e.gy = gy;
      // 下まぶたは閉じきる直前まで動かさない（半目で瞳が下から削れないように）。笑い目のときは頬に押されて早めに上がる
      const o1 = Math.min(1, open * 3);
      e.lowOpen = o1;
      e.close = 1 - Math.min(open, 1);
      // 清書した閉じ目（閉じ目R/L・笑い目R/L）があるモデルは、閉じきる直前に、開いた目のパーツをそれと入れ替える。
      // 開いた目のまつげを変形するだけでは、目頭へ下がる長いまつげが塊になり、はねが太いまま残る（ねらいの、1 本の帯にならない）
      e.cb = e.hasClosed ? 1 - sstep(0.04, 0.12, open) : 0;
      // 差分シートの途中のコマ（目コマ2〜4。開きの 7 割・半分・2 割の絵）があるモデルは、まばたきを、アニメの目パチのように、
      // 描かれた絵を順に見せて作る（開いた目 → コマ 2 → 3 → 4 → 閉じた目）。となりの絵へは、短く重ねて切り替える
      // （片方が消えきる前に、もう片方を出しきる。両方を半透明にすると、下の肌が透ける。重ねる区間は短くして、止めたときは、ほぼいつも 1 枚の絵にする）。
      if (e.hasFrames) {
        const K = EYE_KEYS, o = Math.min(open, 1), W = e.fw;
        W.fill(0);
        if (o >= K[0]) W[0] = 1;
        else if (o <= 0) W[K.length - 1] = 1;
        else for (let i = 0; i < K.length - 1; i++) if (o <= K[i] && o >= K[i + 1]) {
          const t = (K[i] - o) / (K[i] - K[i + 1]);
          W[i] = 1 - sstep(0.5, 0.62, t); W[i + 1] = sstep(0.38, 0.5, t); break;   // 区間のまん中の 2 割ほどで切り替える。ほかは 1 枚の絵だけ
        }
        // 笑って細めた目（目コマ6。表情の eyeNarrow）: 目を開けているあいだだけ見せる。まばたきで閉じるときは、ふつうのコマへ戻る
        e.nw = e.hasNarrow ? clamp(ex.eyeNarrow || 0, 0, 1) * sstep(0.4, 0.6, o) : 0;
        if (e.nw > 0) { const r = 1 - sstep(0.5, 1, e.nw); for (let i = 0; i < W.length; i++) W[i] *= r; }
        e.ob = W[0]; e.cb = W[K.length - 1];
      } else e.ob = 1 - e.cb;
      for (let i = 0; i < n; i++) {
        const u = (i / (n - 1)) * 2 - 1;
        const C = lerp(e.Cc[i], e.Cs[i], smile);
        e.Ut[i] = C + (e.U[i] - C) * open;                       // 1 を超えると見開く
        const raised = e.L[i] - (smile * 0.05 + (e.lift || 0)) * H * (1 - u * u);  // 笑うと下まぶたが少し上がる
        e.Lt[i] = C + (raised - C) * o1;
      }
      // キーの形で動く目（model.json の keyEye）: まぶたの線を、キーから作る（上の式の線は使わない）
      if (e.ke) { e.ke.update(open, smile, env.F.eyeTilt || 0, env.F.eyeJito || 0, env.F.eyeShut || 0); e.ob = 1; e.cb = 0; }
      e.group.update();
    };
    // まぶたに合わせた上下のずれ。上まぶたより上は上まぶたと一緒に、下まぶたより下は下まぶたと一緒に動く
    e.lidDy = (x, y) => {
      const i = clamp(Math.round(x - e.xa), 0, n - 1);
      const Uy = e.U[i], Ly = e.L[i];
      const t = e.ke ? clamp((y - Uy) / Math.max(Ly - Uy, 1), 0, 1) : sstep(0, 1, (y - Uy) / Math.max(Ly - Uy, 24));
      return lerp(e.Ut[i] - Uy, e.Lt[i] - Ly, t);
    };
    return e;
  }
  const eyes = { R: makeEye(model.curves.eyeR), L: makeEye(model.curves.eyeL) };
  const brows = { R: makeGroup(model.curves.browR[0], model.curves.browR[1], 0.94 * R0, 0.5, 0, { xz: EYE_XZ }), L: makeGroup(model.curves.browL[0], model.curves.browL[1], 0.94 * R0, 0.5, 0, { xz: EYE_XZ }) };
  return { brows, eyes };
}
