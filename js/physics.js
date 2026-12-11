// 揺れ物（model.json の physics）。avatar.js から分けた（Unlimited のリファクタリングの段階 1。中身は変えていない）。
// env: avatar.js の値と関数（DEG・HX・SHELL・SKIN・USER・body・bodyT・byName・clamp・forcedSway・hairPose・headPose・lerp・makeFrame・model・pinFrame・pose・q・sstep・surfMap）、そのときの値（getter）: exprName・headVX・idle・pin
export function setupPhysics(env) {
  const { DEG, HX, SHELL, SKIN, USER, body, bodyT, byName, clamp, forcedSway, hairPose, headPose, lerp, makeFrame, model, pinFrame, pose, q, sstep, surfMap } = env;
  // ---- 揺れ物（model.json の physics）------------------------------------------
  // 髪のほかに揺らしたい物（帽子、髪飾りの鎖、胸のリボンなど）を、キャラごとの設定で指定する。エンジンはキャラを知らない。
  //   id・label   操作パネル（「飾りごとに決める」「揺れ物」）と書き出しで使う名前。label は、使う人が読んで分かる言葉にする
  //   layers      動かすレイヤーの名前（複数可。最初の 1 枚の箱を、支点と長さの基準にする）
  //   attach      何に付いているか。'hat' 頭（帽子と同じ動き）/ 'pin' 頭（髪飾りと同じ。向きで曲げない）/ 'body' 体
  //   type        'jelly'    ぷるんと弾む。支点より上は伸び縮みしながら遅れて揺れ、支点より下（ふち）はさらに遅れて波打つ
  //               'cloth'    布のようにしなる（支点から先へ行くほど大きく、遅れて揺れる）
  //               'pendulum' 長さを保って吊り下がる（絵を伸ばさず、弧を描いて曲がる。かしげると真下へ垂れる）
  //               'sprout'   根元（支点）から上へ伸びる毛（アホ毛・立った毛束）。根元は動かさず、根元のまわりに、重さのある毛束として揺れる:
  //                          根元で phi、根元から遠い所ほど phi2（少し遅れて、少し行きすぎる）だけ回す。輪・巻いた毛の形は、つぶさない。
  //                          上下に動くと、少し縮んで太り、伸びて細る（squash）。frame（"follow": "auto"）と組にして、根元を、生えている所の房に乗せる
  //   pivot       支点。基準の箱の中での割合 [x, y]（左上が 0,0）。len: 支点から先の長さ（箱の高さに対する割合。省略で箱の下端まで）
  //   parent      別の揺れ物の id。その揺れ物の変形に乗る（傘のふちに付いた垂れ、など）
  //   gain 大きさ / k 速さ（ばね）/ c 止まりやすさ（減衰）/ grav かしげたとき垂れる量 / tip 先の行きすぎ / squash 伸び縮み / pulse 待機中の脈動
  //   expr        表情ごとの向き {"表情の名前": 角度（度。＋で、画面で時計回り）}（書かなければ前と同じ）。その表情の間、止まる向きを、この角度だけずらす
  //               （ケモ耳: 困ると外へ寝かせ、驚くと立てる）。切り替わりは、ばねが運ぶので、ぴょこんと弾んで向きが変わる
  //   k2・c2      先（phi2）のばねの速さ・止まりやすさ。根元の k・c に掛ける倍率（書かなければ前と同じ: sprout 1.8・1.3、ほか 0.55・0.45）
  //   twitch      ときどき、ぴくっと動く {"every": [最短, 最長]（秒）, "kick": 速さ（ラジアン毎秒。＋で時計回り）, "n": 回数（省略 1）, "gap": 間（秒。省略 0.13）}
  //               （書かなければ前と同じ）。待機中（手で止めていないとき）だけ。速さを足すだけで、あとは、ばねが戻す
  const PHYS_DEF = {
    jelly: { k: 120, c: 6, gain: 1, grav: 0, tip: 1.6, squash: 1, pulse: 0, max: 0.35 },
    cloth: { k: 110, c: 8, gain: 1, grav: 0.3, tip: 1.7, squash: 1, pulse: 0, max: 0.5 },
    pendulum: { k: 75, c: 3.2, gain: 1, grav: 1, tip: 1.3, squash: 0, pulse: 0, max: 1.0 },
    // 'rigid' 固い物（アンテナなど）。曲げず、支点のまわりに回るだけ（はずみ）。max は回る角度の上限（ラジアン）
    rigid: { k: 160, c: 9, gain: 0.5, grav: 0, tip: 1, squash: 0, pulse: 0, max: 0.08 },
    // 'sprout' 根元から上へ伸びる毛。ねらいは「重さとこしのある毛束」: 1 秒に約 1.5 往復の速さで、1 回だけ行きすぎて、0.7〜0.9 秒で止まる
    // （止まりやすさの比 ζ = c / (2√k) ≈ 0.35）。grav は小さく（かしげても、少し倒れるだけ）。
    // 前の値（k 150・c 5・先の行きすぎ 1.6、先のばねは布と同じ式）は、先だけが最大 ±29°で、1 秒たっても ±14°で揺れ続け（根元は ±7〜12°）、薄い紙がぺらぺら動くように見えた
    sprout: { k: 90, c: 6.6, gain: 1.3, grav: 0.15, tip: 1.25, squash: 2.5, pulse: 0, max: 0.32 },
    // 'skirt' 腰から下がる、広いスカート（書かなければ使わない）。腰の真下へ重力で垂れ、本体は長さを保つ弧で振れ、すそは少し遅れて波打ち、
    // 振れていく側の外ふちが、空気でふわっと浮いて広がる（下へは伸びない）。cloth（同じ高さを、同じだけ横へずらす）は、すそだけが横へ引き伸ばされて見えた
    skirt: { k: 36, c: 4.6, gain: 1.6, grav: 0, tip: 1.3, squash: 0, pulse: 0, max: 0.35 },
    // 'arm' 肩から下がる腕（書かなければ使わない）。肩（支点）のまわりに、長さを保って回る。肩口は固く、肘から先ほど少し遅れてしなる（phi → phi2）。
    // 胴の側（内側）へは inMax（省略で max の 0.42 倍）で、外へは max で、やわらかく頭打ちにする（内へ振れた腕が、スカートの前へ深くかぶさらない）。
    // side: -1 画面の左の腕 / 1 右の腕（省略で、支点が顔の中心線のどちらにあるかで決める）。turn: 体の向き（body.tw）に合わせて、止まる向きをずらす量
    arm: { k: 55, c: 6.4, gain: 1, grav: 0.35, tip: 1.2, squash: 0, pulse: 0, max: 0.095 },
    // 'tail' 弯曲脊线三段耦合波浪兽尾（書かなければ使わない）。沿 spine 曲线做无折痕线性混合蒙皮（LBS），
    // 支持自主呼吸摆尾、表情情绪联动、转头/晃动惯性甩尾与说话微摇
    tail: { k: 26, c: 4.6, gain: 1.35, grav: 0.12, tip: 1.32, tip3: 1.28, squash: 0.25, pulse: 0, max: 0.32,
      k2: 0.62, c2: 0.68, k3: 0.52, c3: 0.60, wagFreq: 0.58, wagAmp: 0.11, flow: 1.1 },
  };
  // 揺れ物の付き方を「固い板」にする（spec.frame。書かなければ前と同じ attach の動き）: 付いている点（frame.anchor。省略で支点）の動きだけを、
  // 揺れ物の全体に一次の変換として掛ける（makeFrame）。点ごとに頭の面へ沿わせないので、硬い物（ヘッドホン・アンテナ・ピアス）の形が曲がらない。
  // 振り子の spec.stiff: true は、弧に曲げず、まっすぐのまま振れる（鎖・ピアス）
  const PHYS_SLIDERS = [
    { key: 'gain', label: '大きさ', i18nKey: 'ph.gain', min: 0, max: 3 },
    { key: 'k', label: '速さ', i18nKey: 'ph.k', min: 15, max: 300 },
    { key: 'c', label: '止まりやすさ', i18nKey: 'ph.c', min: 0.5, max: 25 },
  ];
  const PHYS = [], PHYS_BY_ID = {}, PHYS_BY_LAYER = {};
  for (const spec of model.physics || []) {
    const base = byName[(spec.layers || [])[0]];
    if (!base || !PHYS_DEF[spec.type]) continue;
    const s = Object.assign({}, PHYS_DEF[spec.type], spec, { phi: 0, w: 0, phi2: 0, w2: 0, by: 0, wy: 0, seed: PHYS.length * 1.7, ug: 1 });   // ug: 使う人の好みの倍率（「好みに合わせる」の、飾りごとの揺れ）
    const pv = spec.pivot || [0.5, 0];
    s.px = base.x + pv[0] * base.w; s.py = base.y + pv[1] * base.h;
    s.len = Math.max(8, (typeof spec.len === 'number' ? spec.len : 1 - pv[1]) * base.h);   // 支点から先（下）の長さ
    // spec.anchorY・lenPx（モデルの座標。書かなければ pivot・len）: スカートから分けた下の部分（ペチコート）を、スカートと同じ腰の支点・同じ長さで振る
    if (typeof spec.anchorY === 'number') s.py = spec.anchorY;
    if (typeof spec.lenPx === 'number') s.len = Math.max(8, spec.lenPx);
    if (Array.isArray(spec.at)) {   // spec.at: [x, y]（モデルの座標。書かなければ pivot の割合）。関節で分けたレイヤー（前腕）の支点を、肘の位置で書く
      s.px = +spec.at[0]; s.py = +spec.at[1];
      if (typeof spec.len !== 'number') s.len = Math.max(8, base.y + base.h - s.py);
    }
    s.up = Math.max(8, s.py - base.y);                                                    // 支点から上の高さ（jelly）
    s.hw = Math.max(8, base.w / 2);
    s.rad = Math.max(s.up, 0.9 * Math.max(s.px - base.x, base.x + base.w - s.px));           // 支点から、いちばん遠い所までの目安（sprout）
    if (spec.ear3d && typeof spec.ear3d === 'object') {
      const e3 = spec.ear3d;
      s.side = typeof spec.side === 'number' ? spec.side : (s.px < HX ? -1 : 1);
      const tx = Array.isArray(e3.tip) ? +e3.tip[0] : (base.x + (s.side < 0 ? 0.15 : 0.85) * base.w);
      const ty = Array.isArray(e3.tip) ? +e3.tip[1] : (base.y + 0.08 * base.h);
      const ex0 = tx - s.px, ey0 = ty - s.py, el = Math.max(24, Math.hypot(ex0, ey0));
      s.ux = ex0 / el; s.uy = ey0 / el;
      s.nx = -s.uy * s.side; s.ny = s.ux * s.side;                                          // 垂直耳轴指向外侧（远离中线）
      s.earLen = el;
      s.fold = 0; s.wf = 0; s.swivel = 0; s.ws = 0;
      s.holdT = 0; s.holdSw = 0; s.holdFd = 0; s.holdPhi = 0;
    }
    if (spec.type === 'tail') {
      const rawSp = Array.isArray(spec.spine) && spec.spine.length >= 3
        ? spec.spine
        : [pv, [lerp(pv[0], 0.5, 0.38), lerp(pv[1], 0.55, 0.38)], [lerp(pv[0], 0.2, 0.72), lerp(pv[1], 0.75, 0.72)], [0.06, 0.5]];
      const pts = rawSp.map((pt) => [base.x + pt[0] * base.w, base.y + pt[1] * base.h]);
      let tot = 0;
      const segs = [];
      for (let i = 0; i < pts.length - 1; i++) {
        const dx = pts[i + 1][0] - pts[i][0], dy = pts[i + 1][1] - pts[i][1], l = Math.max(16, Math.hypot(dx, dy));
        segs.push({ x0: pts[i][0], y0: pts[i][1], dx, dy, l2: dx * dx + dy * dy, len: l });
        tot += l;
      }
      s.px = pts[0][0]; s.py = pts[0][1];
      s.tPts = pts; s.tSegs = segs; s.tLen = Math.max(60, tot);
      s.tSig2 = Math.pow((typeof spec.sigma === 'number' ? spec.sigma : 0.21) * s.tLen, 2) * 2;
      s.tQ = pts.map((p) => [p[0], p[1]]);
      s.tCa = new Float32Array(segs.length); s.tSa = new Float32Array(segs.length);
      s.tCa.fill(1);
      s.phi3 = 0; s.w3 = 0;
      s.wagPh = (PHYS.length + 1) * 0.9; s.wagModPh = 0.4;
      s.mLift = 0; s.mFreq = 1; s.mAmp = 1; s.talkE = 0;
      s.burstT = 0; s.burstA = 0; s.burstCd = 3.5 + (PHYS.length % 3) * 1.4;
    }
    s.def = {}; for (const sl of PHYS_SLIDERS) s.def[sl.key] = s[sl.key];
    PHYS.push(s); PHYS_BY_ID[s.id] = s;
    for (const n of spec.layers) PHYS_BY_LAYER[n] = s;
  }
  const forcedPhys = q.has('physPhi') ? +q.get('physPhi') : null, forcedPhysBy = q.has('physBy') ? +q.get('physBy') : 0;   // 確認用: 揺れを決まった量で止める
  const earTest = q.get('earTest') || null;   // 確認用: ?earTest=in|out|fold|swivel|perk
  const tailTest = q.get('tailTest') || null; // 確認用: ?tailTest=neutral|up|down|waveL|waveR|happy|shy
  const earSim = q.has('sim');
  let physPulse = 0;
  function updateTailBones(s) {
    const segs = s.tSegs, pts = s.tPts, Q = s.tQ, n = segs.length;
    const p1 = s.phi, p2 = s.phi2, p3 = s.phi3;
    const fy = s.by * s.squash * s.tLen * 0.22;
    Q[0][0] = pts[0][0]; Q[0][1] = pts[0][1];
    for (let j = 0; j < n; j++) {
      const f = n > 1 ? j / (n - 1) : 0;
      // 沿脊线平滑插值三段耦合角（根部 p1 -> 中段尾腹 p2 -> 尾尖 p3），保证 S 型波浪无折角
      const ang = f <= 0.5 ? lerp(p1, p2, f * 2) : lerp(p2, p3, (f - 0.5) * 2);
      const ca = Math.cos(ang), sa = Math.sin(ang);
      s.tCa[j] = ca; s.tSa[j] = sa;
      Q[j + 1][0] = Q[j][0] + segs[j].dx * ca - segs[j].dy * sa;
      Q[j + 1][1] = Q[j][1] + segs[j].dx * sa + segs[j].dy * ca + fy * (f + 0.25) / n;
    }
  }
  // 揺れ物の変形（モデルの座標の中で動かす。このあと attach の動きを掛ける）
  function physShift(s, x, y, out) {
    if (s.type === 'tail') {
      const segs = s.tSegs, pts = s.tPts, Q = s.tQ, n = segs.length, invS2 = 1 / s.tSig2;
      let wx = 0, wy = 0, wSum = 0;
      for (let j = 0; j < n; j++) {
        const sg = segs[j], rx = x - sg.x0, ry = y - sg.y0;
        const proj = clamp((rx * sg.dx + ry * sg.dy) / sg.l2, 0, 1);
        const ex = rx - sg.dx * proj, ey = ry - sg.dy * proj;
        const w = Math.exp(-(ex * ex + ey * ey) * invS2);
        const ca = s.tCa[j], sa = s.tSa[j];
        wx += w * (Q[j][0] + rx * ca - ry * sa);
        wy += w * (Q[j][1] + rx * sa + ry * ca);
        wSum += w;
      }
      if (wSum > 1e-6) { out[0] = wx / wSum; out[1] = wy / wSum; }
      else { out[0] = x; out[1] = y; }
      return;
    }
    if (s.type === 'rigid') {   // 固い物: 支点のまわりに回るだけ（曲げない・伸ばさない）
      const c = Math.cos(s.phi), sn = Math.sin(s.phi), dx = x - s.px, dy = y - s.py;
      out[0] = s.px + dx * c - dy * sn; out[1] = s.py + dx * sn + dy * c;
      return;
    }
    if (s.type === 'arm') {
      const side = s.side || (s.px < HX ? -1 : 1), inM = typeof s.inMax === 'number' ? s.inMax : s.max * 0.42;
      // 正の角は、支点より下を画面の左へ回す。画面の左の腕（side −1）は、正が外、負が内
      const soft = (a, outM, inMM) => (a * side > 0 ? side * inMM * Math.tanh((a * side) / inMM) : -side * outM * Math.tanh((-a * side) / outM));
      const dx = x - s.px, dy = y - s.py, t = clamp(dy / s.len, 0, 1);
      const aR = soft(s.phi, s.max, inM), aT = soft(s.phi2, s.max * 1.25, inM * 1.15);
      const a = aR + (aT - aR) * Math.pow(t, 1.5), c = Math.cos(a), sn = Math.sin(a);
      out[0] = s.px + dx * c - dy * sn; out[1] = s.py + dx * sn + dy * c;
      return;
    }
    if (s.type === 'pendulum') {
      const d = y - s.py, l = x - s.px;
      if (d <= 0) { out[0] = x; out[1] = y; return; }
      // 支点での角度 phi、先での角度 phi2。その間は一定の割合で曲がる（弧）。長さは変えない
      const dd = Math.min(d, s.len), kap = (s.phi2 - s.phi) / s.len, a = s.phi + kap * dd;
      let X, Y;
      if (Math.abs(kap * dd) < 1e-4) { X = dd * Math.sin(s.phi); Y = dd * Math.cos(s.phi); }
      else { X = (Math.cos(s.phi) - Math.cos(a)) / kap; Y = (Math.sin(a) - Math.sin(s.phi)) / kap; }
      const ex = d - dd, ca = Math.cos(a), sa = Math.sin(a);                     // 長さより先は、先の向きのまままっすぐ
      out[0] = s.px + X + ex * sa + l * ca; out[1] = s.py + Y + ex * ca - l * sa;
      return;
    }
    if (s.type === 'sprout') {
      // 根元（支点）のまわりに回す。回す角度は、根元で phi、根元から遠い所ほど phi2 へ近づく（根元からの距離で決める。距離は変えない）。
      const dx = x - s.px, dy = y - s.py, q = 0.07 * Math.tanh(s.by * s.squash / 0.07);   // 伸び縮みは、7% で頭打ち（ゴムのように伸ばさない）
      if (s.ear3d) {
        // 拟真兽耳局部形变（硬朗软骨微转/微收：保持三角轮廓不软塌，仅做克制 3D 耳廓透视收窄与轻微前倾/后收）
        const e3 = s.ear3d, firm = !!e3.firm;
        let along = dx * s.ux + dy * s.uy, across = dx * s.nx + dy * s.ny;
        const t = clamp(along / s.earLen, 0, 1.25);
        const wRoot = sstep(0.04, 0.24, t), tPow = Math.pow(clamp(t, 0, 1.15), 1.45) * wRoot;
        const fd = clamp(s.fold || 0, -0.45, 0.85), sw = clamp(s.swivel || 0, -1, 1);
        const fLen = firm ? (fd >= 0 ? 0.09 : 0.07) : (fd >= 0 ? 0.24 : 0.16);
        const sWid = firm ? (sw >= 0 ? 0.08 : 0.13) : (sw >= 0 ? 0.12 : 0.15);
        const sShr = firm ? 0.055 : 0.10;
        const fBow = firm ? 0.0 : 0.12;
        const fAng = firm ? 0.06 : (fd >= 0 ? 0.20 : 0.12);
        along = along * (1 + q * wRoot) * (1 - fLen * fd * wRoot) + sShr * sw * across * wRoot;
        across = across * (1 - 0.35 * q * wRoot) * (1 + sWid * sw * wRoot) + (fd > 0 ? fBow * fd * s.earLen * tPow : 0);
        const X = along * s.ux + across * s.nx, Y = along * s.uy + across * s.ny;
        const rr = Math.min(Math.hypot(dx, dy) / s.rad, 1);
        const aBase = s.phi + (s.phi2 - s.phi) * (s.bendPow ? Math.pow(rr, s.bendPow) : rr);
        const a = (aBase + s.side * fAng * fd * tPow) * wRoot;
        const ca = Math.cos(a), sa = Math.sin(a);
        out[0] = s.px + X * ca - Y * sa; out[1] = s.py + X * sa + Y * ca;
        return;
      }
      // bendPow（書かなければ 1 = 前と同じ）: 1 より大きいと、根元の側は頭について動かず、先の側（垂れ耳の、折れ目から先）ほど大きくしなる
      const rr = Math.min(Math.hypot(dx, dy) / s.rad, 1), a = s.phi + (s.phi2 - s.phi) * (s.bendPow ? Math.pow(rr, s.bendPow) : rr), ca = Math.cos(a), sa = Math.sin(a);
      const X = dx * (1 - 0.5 * q), Y = dy * (1 + q);
      out[0] = s.px + X * ca - Y * sa; out[1] = s.py + X * sa + Y * ca;
      return;
    }
    if (s.type === 'skirt') {
      const t = clamp((y - s.py) / s.len, 0, 1), u = clamp((x - s.px) / s.hw, -1, 1), d = Math.max(0, y - s.py);
      const frillW = sstep(0.45, 1.0, t), energy = Math.min(1, Math.abs(s.w2) * 0.5 + Math.abs(s.phi2) * 2.5);
      // phaseOffset（ラジアン）・rippleMul（書かなければ 0・1）: 波打ちの位相と大きさ（2 枚に分けたすそを、別の波で揺らす）
      const ripple = frillW * 0.04 * (typeof s.rippleMul === 'number' ? s.rippleMul : 1) * Math.sin(u * 4.2 - (s.phase || 0) + (s.phaseOffset || 0)) * energy;   // すその波打ち（左右で、少しずつ遅れる）
      const aMid = s.phi * Math.pow(t, 1.15), aTip = (s.phi2 - s.phi) * Math.pow(t, 2.3) + ripple;
      const aU = aMid + aTip * (1 + 0.16 * u * u - 0.10 * u * Math.tanh(s.w2 * 1.5));
      const angX = 0.52 * aMid + 0.38 * (aU - aMid), angY = 0.55 * aMid + 0.35 * (aU - aMid);
      const arcX = d * Math.sin(angX), arcY = -d * (1 - Math.cos(angY));                       // 長さを保つ弧（横へ振れると、少し持ち上がる）
      const lead = u * angX, outerW = 0.35 + 0.65 * u * u;                                     // 振れていく側の外ふちが浮く（太ももの上は、あまり上げない）
      const tiltY = -s.hw * (0.12 * lead + 0.07 * Math.abs(lead)) * Math.pow(t, 1.4) * outerW;
      const air = clamp(s.lift || 0, 0, 0.22);                                                 // 空気で、すそが外へ広がり、わずかに浮く（下へは伸ばさない）
      // flareMul（書かなければ 1）: すその横への広がりの倍率（小さくすると、すそのひだが、横へ引き伸ばされて見えない）
      const flareX = ((x - s.px) * (0.14 * air * Math.pow(t, 1.5)) + s.hw * (0.035 * Math.abs(angX) * u * Math.pow(t, 1.6))) * (typeof s.flareMul === 'number' ? s.flareMul : 1);
      const flareY = -s.len * (0.040 * air * Math.pow(t, 1.4)) * outerW;
      out[0] = x + arcX + flareX; out[1] = y + arcY + Math.min(0, tiltY) * 1 + Math.max(0, tiltY) * 0.4 + flareY;
      return;
    }
    if (s.type === 'cloth') {
      const t = clamp((y - s.py) / s.len, 0, 1);
      out[0] = x + s.len * (s.phi * 0.7 * Math.pow(t, 1.6) + s.phi2 * 0.5 * t * t * t);
      out[1] = y + s.len * s.by * s.squash * Math.pow(t, 1.3);
      return;
    }
    // jelly（支点の上下で幅・傾きが連続になるようにし、傘のドームやふちが折れずにぷるんと柔らかく弾む）
    const sq = s.by * s.squash - 0.010 * s.pulse * physPulse, u = (x - s.px) / s.hw;
    const baseScale = 1 - 0.20 * sq + 0.012 * s.pulse * physPulse;
    if (y <= s.py) {
      const t = Math.min((s.py - y) / s.up, 1.2);
      out[0] = s.px + (x - s.px) * (baseScale - 0.25 * sq * t - 0.012 * s.pulse * physPulse * t)
        + s.up * (s.phi * 0.35 * Math.pow(t, 1.6) + (s.phi2 - s.phi * s.tip) * 0.10 * Math.sin(Math.PI * Math.min(t, 1)));
      out[1] = s.py - (s.py - y) * (1 + sq * 0.85);
    } else {
      const r = Math.min((y - s.py) / s.len, 1), r2 = r * r;
      out[0] = s.px + (x - s.px) * baseScale + s.len * (s.phi2 * 0.65 * r2) + s.hw * u * (0.04 * r2) * s.pulse * physPulse;
      out[1] = y + s.len * (s.by * s.squash * 1.1 + 0.018 * s.pulse * physPulse) * r2 * (0.6 + 0.4 * u * u);
    }
  }
  const tmpP = [0, 0];
  function physPart(L, s) {
    const chain = [s];
    for (let p = PHYS_BY_ID[s.parent]; p && chain.length < 4; p = PHYS_BY_ID[p.parent]) chain.push(p);
    const att = s.attach || 'hat', rootS = chain[chain.length - 1];
    // 固い板（spec.frame）: いちばん根元の揺れ物（親をたどった先）の frame を使う。鎖は、アンテナの板に乗る
    let fo = null;
    for (const c of chain) if (c.frame) fo = c;
    // frame.pin: 髪飾りの板（model.json の rigidPins。花など、揺れ物でないレイヤー）に乗る。その飾りと、同じ板を使う
    const fr = fo ? (fo.frameObj || (fo.frameObj = (fo.frame.pin && pinFrame(fo.frame.pin)) || makeFrame(fo.frame, fo.px, fo.py, fo.type === 'sprout'))) : null;
    // hang: true（書かなければ前と同じ）: 板には、支点だけで乗る。形には、板の伸び縮みを写さず、頭のかしげだけを写す（飾りから下がっている鎖・しずく。
    // 飾りは、髪の面に寝ているので、奥へ向くと幅が縮むが、そこから下がっている真珠は、丸いまま）
    const hang = !!(s.hang && fr);
    return {
      cell: s.cell || (s.type === 'pendulum' || s.type === 'sprout' ? 14 : s.type === 'cloth' ? 24 : s.type === 'skirt' || s.type === 'arm' ? 28 : 40), phys: s,
      deform: (x, y, out) => {
        if (hang) {
          physShift(s, x, y, tmpP);
          const lx = tmpP[0] - s.px, ly = tmpP[1] - s.py;
          let qx = s.px, qy = s.py;
          for (let i = 1; i < chain.length; i++) { physShift(chain[i], qx, qy, tmpP); qx = tmpP[0]; qy = tmpP[1]; }
          fr.apply(qx, qy, out);
          const a = Math.atan2(pose.sr, pose.cr), ca = Math.cos(a), sa = Math.sin(a);
          out[0] += lx * ca - ly * sa; out[1] += lx * sa + ly * ca;
          return;
        }
        tmpP[0] = x; tmpP[1] = y;
        for (const c of chain) physShift(c, tmpP[0], tmpP[1], tmpP);
        const sx = tmpP[0], sy = tmpP[1];
        if (fr) fr.apply(sx, sy, out);
        else if (att === 'body' && rootS.type === 'skirt') {
          // 腰の真下へ垂らす: 腰の継ぎ目（t 0〜0.14）だけ体の動き（bodyT）に合わせ、そこから下は、腰の高さでの動きを、そのまま平行に写す
          //（bodyT は、腰から下を、足元へ向けて弱める。そのまま掛けると、すそが足首の側へ引っ張られて、斜めの板に見えた）。
          // スカートに乗った物（parent をたどった先がスカート）も、同じ垂らし方にする（前は、飾りの下半分だけが足首の側へ引っ張られ、スカートからずれた）
          bodyT(sx, sy, out); const bx = out[0], by = out[1];
          bodyT(sx, rootS.py, out); const wx = out[0], wy = out[1] + (sy - rootS.py);
          const gw = sstep(0, 0.14, (y - rootS.py) / rootS.len);
          out[0] = lerp(bx, wx, gw); out[1] = lerp(by, wy, gw);
        }
        else if (att === 'body' && rootS.type === 'tail') {
          // 兽尾挂载在尾椎支点（bodyT(px, py)），整体随腰部与呼吸平移，避免被下半身腿部变形往脚踝拉扯
          bodyT(rootS.px, rootS.py, out);
          out[0] += sx - rootS.px; out[1] += sy - rootS.py;
        }
        else if (att === 'body') bodyT(sx, sy, out);
        else if (att === 'skin') { surfMap(SKIN, sx, sy, out); headPose(out); }   // 頭の面に沿う（耳と同じ。頭の横の結び目など。頭の端の外の物は、端と一緒に動く）
        else if (att === 'pin') env.pin.apply(sx, sy, out);
        else { surfMap(SHELL.hat, sx, sy, out); hairPose(sx, sy, out); }
      },
    };
  }
  let bodyVX = 0, lastBodyX = null, bodyVY = 0, lastBodyY = null;
  function stepPhys(dt, dv, dvy, roll, time) {
    if (!PHYS.length) return;
    const bx = body.sway + body.hip * 1.4, bvx = lastBodyX === null ? 0 : (bx - lastBodyX) / dt;
    lastBodyX = bx;
    const dvB = bvx - bodyVX; bodyVX = bvx;
    const byy = -body.breath * 7 + body.by, bvy = lastBodyY === null ? 0 : (byy - lastBodyY) / dt;
    lastBodyY = byy;
    const dvyB = bvy - bodyVY; bodyVY = bvy;
    physPulse = env.idle ? Math.sin(time * 0.0023) : 0;
    const steps = Math.max(1, Math.ceil(dt / 0.008)), h = dt / steps;
    for (const s of PHYS) {
      if (s.ear3d && earTest) {
        const sd = s.side;
        s.by = 0;
        if (earTest === 'in') { s.phi = s.phi2 = -sd * 0.10; s.fold = -0.14; s.swivel = 0.45; }
        else if (earTest === 'out') { s.phi = s.phi2 = sd * 0.13; s.fold = 0.18; s.swivel = -0.62; }
        else if (earTest === 'fold') { s.phi = s.phi2 = sd * 0.18; s.fold = 0.35; s.swivel = -0.40; }
        else if (earTest === 'swivel') { s.phi = s.phi2 = sd < 0 ? -0.12 : -0.08; s.fold = sd < 0 ? 0.14 : -0.10; s.swivel = sd < 0 ? -0.68 : 0.50; }
        else if (earTest === 'perk') { s.phi = s.phi2 = -sd * 0.11; s.fold = -0.20; s.swivel = 0.42; }
        continue;
      }
      if (forcedPhys !== null || forcedSway !== null) {
        s.phi = s.phi2 = forcedPhys !== null ? forcedPhys : forcedSway; s.by = forcedPhysBy;
        if (s.ear3d) { s.fold = 0; s.swivel = 0; }
        if (s.type === 'tail') { s.phi2 = s.phi * 1.25; s.phi3 = s.phi * 1.5; updateTailBones(s); }
        if (s.type === 'skirt') { s.lift = Math.min(0.18, Math.abs(s.phi) * 0.4); s.phase = 0; }
        continue;
      }
      if (s.type === 'tail') {
        if (tailTest) {
          s.by = 0;
          if (tailTest === 'neutral') { s.phi = 0; s.phi2 = 0; s.phi3 = 0; }
          else if (tailTest === 'up') { s.phi = 0.16; s.phi2 = 0.24; s.phi3 = 0.32; }
          else if (tailTest === 'down') { s.phi = -0.15; s.phi2 = -0.22; s.phi3 = -0.28; }
          else if (tailTest === 'waveL') { s.phi = 0.15; s.phi2 = -0.04; s.phi3 = -0.24; }
          else if (tailTest === 'waveR') { s.phi = -0.14; s.phi2 = 0.06; s.phi3 = 0.28; }
          else if (tailTest === 'happy') { s.phi = 0.20; s.phi2 = 0.30; s.phi3 = 0.42; }
          else if (tailTest === 'shy') { s.phi = -0.17; s.phi2 = -0.24; s.phi3 = -0.18; }
          updateTailBones(s);
          continue;
        }
        if (forcedPhys !== null || forcedSway !== null) {
          const fp = forcedPhys !== null ? forcedPhys : forcedSway;
          s.phi = fp; s.phi2 = fp * 1.25; s.phi3 = fp * 1.5; s.by = forcedPhysBy;
          updateTailBones(s);
          continue;
        }
        const sg = s.gain * USER.sway * s.ug;
        const md = (s.mood && s.mood[env.exprName]) || null;
        const exLift = (md && typeof md.lift === 'number' ? md.lift : (s.expr ? (s.expr[env.exprName] || 0) : 0)) * DEG;
        const tFreq = md && typeof md.freq === 'number' ? md.freq : 1.0;
        const tAmp = md && typeof md.amp === 'number' ? md.amp : 1.0;
        const kSm = 1 - Math.exp(-dt * 4.5);
        s.mLift += (exLift - s.mLift) * kSm;
        s.mFreq += (tFreq - s.mFreq) * kSm;
        s.mAmp += (tAmp - s.mAmp) * kSm;
        const mOpen = clamp(env.mouthOpen || 0, 0, 1);
        s.talkE += (mOpen - s.talkE) * (1 - Math.exp(-dt * (mOpen > s.talkE ? 10 : 3.5)));
        // 偶尔自发来一次轻快的小幅连摇（约每 5~9 秒一次，模拟真实狐狸的灵动情绪）
        const nextRnd = (i) => {
          if (!earSim) return Math.random();
          const v = Math.sin((s.seed + 3.7) * 12.9898 + i * 78.233) * 43758.5453;
          return v - Math.floor(v);
        };
        if (env.idle) {
          if (s.burstT > 0) {
            s.burstT -= dt;
            s.burstA += (1 - s.burstA) * (1 - Math.exp(-dt * 5.0));
          } else {
            s.burstA += (0 - s.burstA) * (1 - Math.exp(-dt * 2.5));
            s.burstCd -= dt;
            if (s.burstCd <= 0) {
              s.twI = (s.twI || 0) + 1;
              s.burstT = 1.15 + 0.95 * nextRnd(s.twI);
              s.burstCd = 4.8 + 4.8 * nextRnd(++s.twI);
            }
          }
        } else {
          s.burstA *= Math.exp(-dt * 4.0);
        }
        const curFreq = (s.wagFreq || 0.58) * s.mFreq * (1 + 0.36 * s.talkE + 0.42 * s.burstA);
        const curAmp = (s.wagAmp || 0.11) * s.mAmp * (1 + 0.28 * s.talkE + 0.52 * s.burstA) * clamp(0.45 + 0.55 * USER.sway * s.ug, 0.2, 2.2);
        if (env.idle) {
          s.wagPh += dt * Math.PI * 2 * curFreq;
          s.wagModPh += dt * 0.72;
        }
        // 双频自然韵律 + 慢速强弱呼吸调制（不机械卡拍）
        const envMod = 0.78 + 0.22 * Math.sin(s.wagModPh);
        const wagRaw = env.idle ? (Math.sin(s.wagPh) + 0.26 * Math.sin(s.wagPh * 0.47 + 1.15) + 0.14 * Math.sin(s.wagPh * 1.92 + 2.3)) * envMod : 0;
        const wag = wagRaw * curAmp;
        // 姿态联动：转头/转身产生立体反向视差与惯性甩尾，抬头微扬、低头微垂
        const turnPose = (typeof s.turnPose === 'number' ? s.turnPose : 0.24) * pose.sinY + (typeof s.turn === 'number' ? s.turn : 0.8) * body.tw;
        const pitchPose = (typeof s.pitchPose === 'number' ? s.pitchPose : 0.14) * pose.sinP;
        const talkLift = 0.045 * s.talkE;
        const restBase = s.mLift + turnPose + pitchPose + talkLift + body.roll * (s.grav || 0.12);
        const rest = restBase + wag;
        // 混合腰部与头部加速度，轻轻晃鼠标就能带出连贯甩尾波浪
        const aMix = dvB * 0.85 + dv * 0.48;
        const vMix = bodyVX * 0.65 + env.headVX * 0.42;
        const flow = s.flow ? clamp(-vMix * 0.00026 * s.flow * sg, -0.18, 0.18) : 0;
        s.w -= (aMix * sg) / 430;
        s.wy -= (dvyB * sg) / 950 + (Math.abs(aMix) * sg) / 7500;
        const k2 = s.k * (s.k2 || 0.62), c2 = s.c * (s.c2 || 0.68);
        const k3 = s.k * (s.k3 || 0.52), c3 = s.c * (s.c3 || 0.60);
        const tip1 = s.tip || 1.32, tip2 = s.tip3 || 1.28;
        for (let i = 0; i < steps; i++) {
          s.w += (-s.k * (s.phi - rest - flow * 0.35) - s.c * s.w) * h;
          s.phi += s.w * h;
          const tg2 = restBase + (s.phi - restBase) * tip1 + flow * 0.72;
          s.w2 += (-k2 * (s.phi2 - tg2) - c2 * s.w2) * h;
          s.phi2 += s.w2 * h;
          const tg3 = restBase + (s.phi2 - restBase) * tip2 + flow * 1.15;
          s.w3 += (-k3 * (s.phi3 - tg3) - c3 * s.w3) * h;
          s.phi3 += s.w3 * h;
          const byT = 0.025 * Math.sin(s.wagPh * 2 - 0.6) * clamp(curAmp / 0.11, 0, 1.8) * (env.idle ? 1 : 0);
          s.wy += (-s.k * 1.1 * (s.by - byT) - s.c * 0.9 * s.wy) * h;
          s.by += s.wy * h;
        }
        const mx = s.max || 0.32;
        s.phi = clamp(s.phi, restBase - mx, restBase + mx);
        s.phi2 = clamp(s.phi2, restBase - mx * 1.55, restBase + mx * 1.55);
        s.phi3 = clamp(s.phi3, restBase - mx * 2.1, restBase + mx * 2.1);
        s.by = clamp(s.by, -0.09, 0.09);
        updateTailBones(s);
        continue;
      }
      if (s.type === 'skirt') {
        // 重みのある 2 段のばね（本体 phi・すそ phi2）。腰が横へ動くと、空気の抵抗で、すそが後ろへたなびく（flow）。
        // すその止まりやすさを上げて（c × 0.78）、腰のゆれ（約 1.1 Hz）と共振して、すそだけが長く揺れ続けないようにする
        const sg = s.gain * USER.sway * s.ug, ex = s.expr ? (s.expr[env.exprName] || 0) * DEG : 0;
        const flow = clamp(-bvx * 0.00038 * sg, -0.14, 0.14);
        const rest = 0.006 * Math.sin(time * 0.0013 + s.seed) * (env.idle ? 1 : 0) + ex;
        s.w -= (dvB * sg) / 480;
        for (let i = 0; i < steps; i++) {
          s.w += (-s.k * (s.phi - (rest + flow * 0.55)) - s.c * s.w) * h;
          s.phi += s.w * h;
          const tg2 = rest + (s.phi - rest) * s.tip + flow * 0.65;
          s.w2 += (-s.k * 0.55 * (s.phi2 - tg2) - s.c * 0.78 * s.w2) * h;
          s.phi2 += s.w2 * h;
        }
        s.phi = clamp(s.phi, ex - s.max, ex + s.max);
        s.phi2 = clamp(s.phi2, ex - s.max * 1.35, ex + s.max * 1.35);
        // 空気の浮き（上がるのは速く、重力で落ちるのは、ゆっくり）と、すその波の位相
        // spec.vdown（書かなければ 0）: 体が下へ沈むときも、すそが空気をはらんで広がる
        const v2 = s.w2 * s.w2 * 0.16 + s.phi2 * s.phi2 * 1.4 + Math.max(0, Math.abs(bvx) - 35) * 0.00022 + (s.vdown ? Math.max(0, bvy - 20) * 0.00055 * s.vdown : 0);
        const liftT = clamp(v2 * Math.min(sg, 2.2), 0, 0.22);
        s.lift = (s.lift || 0) + (liftT - (s.lift || 0)) * (1 - Math.exp(-dt * (liftT > (s.lift || 0) ? 10.0 : 3.2)));
        s.phase = (s.phase || 0) + dt * (2.6 + Math.min(4.0, Math.abs(s.w2) * 3.0));
        continue;
      }
      const onBody = s.attach === 'body';
      const a = onBody ? dvB : dv, ay = onBody ? dvyB : dvy;
      // 振り子は、頭（体）の傾きと同じ向きに振ると真下へ垂れる（headPose・bodyT は、roll が正で時計回り）。
      // 前は、振り子も布と同じ −roll で、傾きの 2 倍、横へ倒れていた（鎖・ピアスなど）。布の向きは、目で合わせてあるので変えない
      // 上へ伸びる毛（sprout）も、振り子と同じ向き（傾けた側へ、先が少し倒れる）
      const ex = s.expr ? (s.expr[env.exprName] || 0) * DEG : 0;   // 表情ごとの向き（spec.expr）
      let rest = -(onBody ? body.roll : roll) * s.grav * (s.type === 'pendulum' || s.type === 'sprout' ? -1 : 1) + 0.004 * Math.sin(time * 0.0013 + s.seed) * (env.idle ? 1 : 0) + ex;
      if (s.turn) rest += s.turn * body.tw;
      if (s.liftY && onBody) {   // spec.liftY（書かなければ 0）: 体が沈む（下へ動く）とき、腕が、空気を受けたように、外へふわっと浮く
        const sd = s.side || (s.px < HX ? -1 : 1);
        rest += -sd * clamp(bvy * 0.00028 * s.liftY, -0.07, 0.07);
      }   // spec.turn: 体の向きに合わせて、止まる向きをずらす（腕: 右を向くと、両腕が少し左へ = 奥の腕は胴の後ろへ、手前の腕は外へ）
      const sg = s.gain * USER.sway * s.ug;   // 大きさ = キャラの初期値 × 使う人の好み（全体 × 飾りごと）
      // spec.flow（書かなければ 0 = 前と同じ）: 頭が横へ動く速さに合わせて、空気の抵抗で、先が後ろへたなびく（垂れ耳。ゆっくり動かしても、ふわっと遅れる）
      const flow = s.flow ? clamp(-(onBody ? bodyVX : env.headVX) * 0.00022 * s.flow * sg, -0.10, 0.10) : 0;
      s.w -= (a * sg) / 550;
      if (s.ear3d) {
        const e3 = s.ear3d, sd = s.side, firm = !!e3.firm;
        const exFd = e3.exprFold ? (e3.exprFold[env.exprName] || 0) : 0;
        // 姿态联动：近耳微展、远耳轻后旋；抬头微后收、低头微前立
        const yawNear = -sd * pose.sinY;
        const swPose = yawNear * (e3.yawSwivel ?? 0.55);
        const fdPose = (pose.sinP > 0 ? pose.sinP * (e3.pitchUpFold ?? 0.28) : pose.sinP * (e3.pitchDownFold ?? 0.20));
        const brIdle = env.idle ? 1 : 0;
        const brFd = brIdle * (firm ? 0.015 : 0.035) * Math.sin(time * 0.0016 + s.seed * 1.4);
        const brSw = brIdle * (firm ? 0.032 : 0.065) * Math.sin(time * 0.0012 + s.seed * 2.3 + 0.9);
        if (s.holdT > 0) {
          s.holdT -= dt;
          if (s.holdT <= 0) { s.holdSw = 0; s.holdFd = 0; s.holdPhi = 0; }
        }
        rest += s.holdPhi;
        if (s.twitch && env.idle) {
          const tw = s.twitch, ev = tw.every || [2.6, 6.0];
          const nextRnd = (i) => {
            if (!earSim) return Math.random();
            const v = Math.sin((s.seed + 1) * 12.9898 + i * 78.233) * 43758.5453;
            return v - Math.floor(v);
          };
          if (s.twT === undefined) { s.twI = 0; s.twL = 0; s.twMode = 0; s.twT = ev[0] * 0.65 + (ev[1] - ev[0]) * nextRnd(0); }
          s.twT -= dt;
          if (s.twT <= 0) {
            const kick = Math.abs(tw.kick || 1.15) * (0.85 + 0.30 * nextRnd(++s.twI));
            if (firm) {
              // 硬朗狐耳模式：克制的「向外微转听声 / 向内微收警觉 / 偶尔短促轻抖」，干脆不发软
              const r = nextRnd(++s.twI);
              if (r < 0.46) {
                // 向外稍微转一下（微转 6~8° + 耳廓轻微收窄，停 0.45~0.85s 利落回正）
                s.holdSw = -(0.52 + 0.18 * nextRnd(++s.twI));
                s.holdFd = 0.14 + 0.06 * nextRnd(++s.twI);
                s.holdPhi = sd * (0.105 + 0.035 * nextRnd(++s.twI));
                s.holdT = 0.45 + 0.40 * nextRnd(++s.twI);
                s.ws -= 1.6;
              } else if (r < 0.80) {
                // 向内稍微收一下（微收 5~6° + 微微绷挺，停 0.35~0.70s 利落回正）
                s.holdSw = 0.38 + 0.16 * nextRnd(++s.twI);
                s.holdFd = -(0.10 + 0.05 * nextRnd(++s.twI));
                s.holdPhi = -sd * (0.085 + 0.028 * nextRnd(++s.twI));
                s.holdT = 0.35 + 0.35 * nextRnd(++s.twI);
                s.ws += 1.4;
              } else {
                // 偶尔一次极干脆的短促微抖（随机向内或向外，0.15s 内收稳）
                const dir = nextRnd(++s.twI) < 0.5 ? -1 : 1;
                s.w += dir * sd * kick; s.w2 += dir * sd * kick * 1.1;
                s.ws -= dir * 2.2; s.wf += dir * 0.9;
                s.holdT = 0; s.holdSw = 0; s.holdFd = 0; s.holdPhi = 0;
              }
              s.twT = (s.holdT || 0) + ev[0] + (ev[1] - ev[0]) * nextRnd(++s.twI);
            } else {
              if (s.twL === 0) {
                const r = nextRnd(++s.twI);
                s.twMode = r < 0.32 ? 0 : r < 0.64 ? 1 : r < 0.86 ? 2 : 3;
              }
              if (s.twMode === 0) {
                s.w += -sd * kick * 1.05; s.w2 += -sd * kick * 1.35;
                s.wf -= 2.1; s.ws += 2.6;
                s.twL = 0; s.twT = ev[0] + (ev[1] - ev[0]) * nextRnd(++s.twI);
              } else if (s.twMode === 1) {
                const amp = s.twL === 0 ? 1.10 : 0.88;
                s.w += sd * kick * amp; s.w2 += sd * kick * 1.35 * amp;
                s.wf += 2.4 * amp; s.ws -= 2.5 * amp;
                if (++s.twL < 2) s.twT = tw.gap || 0.11;
                else { s.twL = 0; s.twT = ev[0] + (ev[1] - ev[0]) * nextRnd(++s.twI); }
              } else if (s.twMode === 2) {
                const dir = nextRnd(++s.twI) < 0.5 ? -1 : 1;
                s.holdSw = dir * (0.58 + 0.22 * nextRnd(++s.twI));
                s.holdFd = dir < 0 ? 0.22 : -0.14;
                s.holdPhi = -dir * sd * 0.085;
                s.holdT = 0.65 + 0.50 * nextRnd(++s.twI);
                s.ws += dir * 1.8;
                s.twL = 0; s.twT = s.holdT + ev[0] + (ev[1] - ev[0]) * nextRnd(++s.twI);
              } else {
                const dir = s.twL === 0 ? -1 : 1;
                s.w += dir * sd * kick * 0.92; s.w2 += dir * sd * kick * 1.25;
                s.wf += dir * 1.6; s.ws -= dir * 2.2;
                if (++s.twL < 2) s.twT = 0.095;
                else { s.twL = 0; s.twT = ev[0] + (ev[1] - ev[0]) * nextRnd(++s.twI); }
              }
            }
          }
        }
        // 点头与转头惯性（firm 模式下大幅收敛，保持软骨硬朗不发晃）
        const inScale = firm ? 0.28 : 1.0;
        s.wf += ((ay * sg) / 950 + (Math.abs(a) * sg) / 5500) * inScale;
        s.ws -= ((sd * a * sg) / 900) * inScale;
        const fdRest = clamp(exFd + fdPose + s.holdFd + brFd, -0.35, 0.60);
        const swRest = clamp(swPose + s.holdSw + brSw, -0.85, 0.85);
        const kf = e3.kf ?? (firm ? 140 : 72), cf = e3.cf ?? (firm ? 12.5 : 6.2);
        const ks = e3.ks ?? (firm ? 125 : 64), cs = e3.cs ?? (firm ? 11.0 : 5.6);
        for (let i = 0; i < steps; i++) {
          s.wf += (-kf * (s.fold - fdRest) - cf * s.wf) * h;
          s.fold += s.wf * h;
          s.ws += (-ks * (s.swivel - swRest) - cs * s.ws) * h;
          s.swivel += s.ws * h;
        }
        s.fold = clamp(s.fold, -0.45, 0.75);
        s.swivel = clamp(s.swivel, -1, 1);
      } else if (s.twitch && env.idle) {   // ときどきの「ぴくっ」（spec.twitch）。間は、揺れ物ごとに決まった並び（撮り直しても同じ）
        const tw = s.twitch, ev = tw.every || [4, 9], rnd = (i) => { const v = Math.sin((s.seed + 1) * 12.9898 + i * 78.233) * 43758.5453; return v - Math.floor(v); };
        if (s.twT === undefined) { s.twI = 0; s.twL = 0; s.twT = ev[0] + (ev[1] - ev[0]) * rnd(0); }
        s.twT -= dt;
        if (s.twT <= 0) {
          s.w += tw.kick; s.w2 += tw.kick * 1.3;
          if (++s.twL < (tw.n || 1)) s.twT = tw.gap || 0.13;
          else { s.twL = 0; s.twT = ev[0] + (ev[1] - ev[0]) * rnd(++s.twI); }
        }
      }
      s.wy -= (ay * sg) / 1100 + (Math.abs(a) * sg) / 9000;      // 横に動いたときも、少し縦に弾む
      const sprout = s.type === 'sprout';
      // 先のばねの速さ・止まりやすさ（根元の k・c に掛ける倍率。spec.k2・spec.c2。書かなければ前と同じ: 毛 1.8・1.3、ほか 0.55・0.45）。
      // 布の先は、根元の約 0.74 倍の速さで、止まりにくい。根元の k が 80 前後だと、先が、腰のゆれ（約 1.1 Hz）と同じ速さになって共振し、長く揺れ続けた
      const k2 = typeof s.k2 === 'number' ? s.k2 : sprout ? 1.8 : 0.55, c2 = typeof s.c2 === 'number' ? s.c2 : sprout ? 1.3 : 0.45;
      for (let i = 0; i < steps; i++) {
        s.w += (-s.k * (s.phi - rest - flow * 0.4) - s.c * s.w) * h;
        s.phi += s.w * h;
        if (sprout) {
          // 上へ伸びる毛: 先は、根元のすぐあとを追い、行きすぎは小さく、根元と同じくらい早く止まる（ばねを固く、止まりやすく）。
          // 上下のはずみも、1 回で止める。布と同じ式（下）では、先と、上下のはずみだけが、長く揺れ続けた
          s.w2 += (-s.k * k2 * (s.phi2 - (rest + (s.phi - rest) * s.tip + flow)) - s.c * c2 * s.w2) * h;
          s.phi2 += s.w2 * h;
          s.wy += (-s.k * 1.3 * s.by - s.c * 1.2 * s.wy) * h;
        } else {
          s.w2 += (-s.k * k2 * (s.phi2 - (rest + (s.phi - rest) * s.tip)) - s.c * c2 * s.w2) * h;
          s.phi2 += s.w2 * h;
          s.wy += (-s.k * 1.3 * s.by - s.c * 0.5 * s.wy) * h;
        }
        s.by += s.wy * h;
      }
      s.phi = clamp(s.phi, ex - s.max, ex + s.max);
      s.phi2 = clamp(s.phi2, ex - s.max * 1.6, ex + s.max * 1.6);
      s.by = clamp(s.by, -0.09, 0.09);
      if (s.stiff) { s.phi2 = s.phi; s.w2 = s.w; }   // まっすぐのまま振れる（先の遅れを持たない）
    }
  }
  return { PHYS, PHYS_BY_LAYER, PHYS_SLIDERS, physPart, stepPhys };
}
