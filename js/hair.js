// 髪の毛束と房（model.json の hairLocks・hairField・hairBases・hairClumps）。avatar.js から分けた（Unlimited のリファクタリングの段階 1。中身は変えていない）。
// env: avatar.js の値と関数（HX・PIV・R0・SHELL・ST・SWAY・SWAY_INST・TILT_Y0・body・bodyT・clamp・ex・forcedSway・hairPose・lerp・model・pitchY・pose・q・sstep・step・surfMap・swayInst・swaySpread・tmp・tune）
export function setupHair(env) {
  const { HX, PIV, R0, SHELL, ST, SWAY, SWAY_INST, TILT_Y0, body, bodyT, clamp, ex, forcedSway, hairPose, lerp, model, pitchY, pose, q, sstep, step, surfMap, swayInst, swaySpread, tmp, tune } = env;
  // ---- 毛束（model.json の hairLocks・hairField・hairBases）----------------------
  // 髪を「毛束 1 つ = レイヤー 1 枚」に分けたモデル用。動きは 2 段になっている。
  //  (1) 流れ: 髪の全体で、なめらかにつながった 1 つのしなり（場所の関数）。種類（前髪・横髪・後ろ髪）ごとに、左・まん中・右の 3 つのばねを持ち、
  //      横位置でなめらかに混ぜる。となりの束は、ほとんど同じに動く（束どうしが逆に動いて、すき間が開くことがない）。
  //      下地（毛束に分ける前の髪の絵の全体。hairBases）も、同じ流れで動かすので、束のすき間からは、いつも同じ髪の絵が見える。
  //  (2) 毛先: 束ごとの小さなばね。流れの毛先を、束ごとに少し違う速さで追いかける。その差のぶんだけ、束の軸に直角な向きへ、毛先だけを余計にしならせる
  //      （さらっとした、束ごとの遅れ。止まっているときは 0）。
  // 束ごとに奥行きを変えること（視差）は、やめた。振り向いたとき、束どうしがずれて、すき間と切り口が見えた。
  //   hairLocks[名前] = { g: 種類（'bangs'・'side'・'back'）, root・tip: 根元と毛先 }
  //   hairField = { front: { top, bangsLen, sideLen, sideX0, sideX1 }, back: { top, len } }   流れの、根元の高さと長さ（モデルの座標）
  //   hairBases[名前] = 'front' か 'back'
  // tune.fluff（毛束のふわふわ）: 毛先の束ごとの遅れの大きさ、左右へ伝わる遅れ、上下に弾んだときの広がり、待機中のそよぎ
  const LOCKS = model.hairLocks || {}, HFIELD = model.hairField || null, HBASES = model.hairBases || {};
  const FIELD_S = {};
  function fieldSprings(grp) {
    if (!FIELD_S[grp]) FIELD_S[grp] = [-1, 0, 1].map((u) => { const s = swayInst(grp); s.field = true; s.vk = 0.5 * u; s.vc = -0.4 * u; s.vg = 0.3 * u; s.ds = 0.6 * u; return s; });
    return FIELD_S[grp];
  }
  const mixA = { phi: 0, w: 0, phi2: 0, w2: 0, by: 0 }, mixB = { phi: 0, w: 0, phi2: 0, w2: 0, by: 0 };
  function fieldAt(S3, u, o) {            // u: -1（画面左の端）… 0 … +1（右の端）
    const a = u < 0 ? S3[0] : S3[2], c = S3[1], t = sstep(0, 1, Math.abs(u));
    o.phi = lerp(c.phi, a.phi, t); o.w = lerp(c.w, a.w, t); o.phi2 = lerp(c.phi2, a.phi2, t); o.w2 = lerp(c.w2, a.w2, t); o.by = lerp(c.by, a.by, t);
    return o;
  }
  // その場所での流れ（前の髪は、前髪と横髪を、顔の中心からの距離でなめらかに混ぜる）。返り値は mixA、長さは fieldLen
  ST.fieldLen = 0;
  function fieldMix(part, x) {
    const F = HFIELD[part], u = clamp((x - HX) / (1.15 * R0), -1, 1);
    if (part === 'back') { ST.fieldLen = F.len; return fieldAt(fieldSprings('back'), u, mixA); }
    // 前の髪は、前髪も横髪も、同じ 1 つの流れで動かす（長さは、横髪の毛先まで。前髪は、その途中までなので、小さく動く）。
    // 前髪と横髪で、ばねと長さを横位置で切り替えたら、境目で束が押し合って、振り向いたとき、顔の横の髪がぐしゃぐしゃになった
    ST.fieldLen = F.sideLen;
    return fieldAt(fieldSprings('side'), u, mixA);
  }
  const fs = [0, 0, 0];
  function fieldShift(part, x, y, o) {   // o[0]: しなったあとの x、o[1]: 流れの中での位置 t、o[2]: 上下のはずみ
    const m = fieldMix(part, x), len = ST.fieldLen, F = HFIELD[part], u = clamp((x - HX) / (1.15 * R0), -1, 1), f = tune.fluff;
    const t = clamp((y - F.top) / len, 0, 1.25);
    const lag = 0.028 * u * (1 + 0.6 * f);                                                      // 揺れが、まん中から左右へ、少し遅れて伝わる
    const wind = forcedSway !== null ? 0 : f * (ST.idle ? 1 : 0.35) * 0.014 * Math.sin(ST.frameT * 0.00115 + u * 2.2);   // 待機中のそよぎ（髪を横切る、ゆっくりした波）
    const phiE = m.phi - m.w * lag + wind;
    const phi2E = m.phi2 - m.w2 * lag * 1.5 + wind * 1.6 + (m.phi2 - 1.7 * m.phi) * 0.25 * t;
    o[0] = x + len * (phiE * 0.7 * Math.pow(t, 1.6) + phi2E * 0.5 * t * t * t + m.by * u * 1.2 * f * Math.pow(t, 1.5));   // 最後の項: 上下に弾むと、外へ広がって戻る
    o[1] = t;
    o[2] = len * m.by * Math.pow(t, 1.3);
  }
  // 毛先のばね（束ごと）
  const LOCK_CH = [];
  function stepLockChildren(dt) {
    if (!LOCK_CH.length) return;
    const steps = Math.max(1, Math.ceil(dt / 0.008)), h = dt / steps;
    for (const c of LOCK_CH) {
      if (forcedSway !== null) { c.d = clamp(forcedSway * swaySpread * 0.8 * c.vk, -0.15, 0.15); continue; }
      const m = fieldMix(c.part, c.x), g = SWAY[c.g], K = g.k * 0.55 * (1 + 0.35 * c.vk), C = g.c * 0.42 * (1 + 0.3 * c.vc), tgt = 1.7 * m.phi;
      for (let i = 0; i < steps; i++) { c.wp += (-K * (c.psi - tgt) - C * c.wp) * h; c.psi += c.wp * h; }
      c.psi = clamp(c.psi, -0.75, 0.75);
      c.d = clamp(c.psi - m.phi2, -0.15, 0.15);
    }
  }
  function lockPart(L, k) {
    const back = L.path === '後ろ髪', part = back ? 'back' : 'front', S = back ? SHELL.back2 : SHELL.bangs;
    const rx = k.root[0], ry = k.root[1], dx0 = k.tip[0] - rx, dy0 = k.tip[1] - ry, len = Math.max(40, Math.hypot(dx0, dy0)), ux = dx0 / len, uy = dy0 / len;
    const i = LOCK_CH.length;
    const c = { part, g: SWAY[k.g] ? k.g : 'bangs', x: (rx + k.tip[0]) / 2, psi: 0, wp: 0, d: 0, vk: Math.sin(i * 2.4 + 0.5), vc: Math.sin(i * 4.1 + 1.1) };
    LOCK_CH.push(c);
    return {
      cell: 28,
      deform: (x, y, out) => {
        fieldShift(part, x, y, fs);
        // 毛先の遅れ: 束の軸に直角な向きへ、毛先だけ（下へ垂れた束なら横へ、横へはねた束なら縦へ）
        const t = clamp(((x - rx) * ux + (y - ry) * uy) / len, 0, 1.2);
        // 大きさは控えめに（長い束でも、毛先で 30px ほど）。大きいと、束どうしと下地の線が交差して、ぐしゃぐしゃに見える
        const b = Math.min(len, 700) * c.d * 0.3 * tune.fluff * t * t * Math.sqrt(t);
        const sx = fs[0] + b * uy, sy = y - b * ux * 0.85, by = fs[2];
        surfMap(S, sx, sy, out);
        hairPose(sx, sy, out);
        out[1] += by;
      },
    };
  }
  // 下地（毛束に分ける前の髪の絵の全体）。流れだけで動かす
  function basePart(L, part) {
    const S = part === 'back' ? SHELL.back2 : SHELL.bangs;
    return {
      cell: 32,
      deform: (x, y, out) => {
        fieldShift(part, x, y, fs);
        const sx = fs[0], by = fs[2];
        surfMap(S, sx, y, out);
        hairPose(sx, y, out);
        out[1] += by;
      },
    };
  }
  // ---- 房（model.json の hairClumps）----------------------------------------------
  // 毛束を「房」（前髪 5・横髪 4・後ろ髪 8 くらい）にまとめたモデル用。Live2D の髪の作り方（房ごとのパーツ + 振り子）と同じ考え方。
  //  - 房 1 つ = レイヤー 1 枚 = ばね 1 つ（根元の振れ角 phi と、毛先の遅れ phi2 の 2 段の振り子）。房の中の毛束どうしは、ずれない。
  //  - 房は、根元から毛先への軸に沿って、「長さを変えずに」曲げる（軸の上の各点での向きを決め、それを根元から足し合わせて位置を出す）。
  //    横へずらすだけの変形（前の版）は、大きく揺れると毛先が最大 1.7 倍に伸びて、ゴムのように見えた。
  //  - 根元から t0 までは、頭に付いたまま動かさない（頭の丸みに乗っている部分）。そこから先が、しなる。
  //  - 房どうしは、少しずつ違う速さ・大きさで揺れる（tune.strand）。房のすき間からは、下にある物（顔・後ろの房・後頭部）が見える。
  //   hairClumps[名前] = { g: 種類（'bangs'・'side'・'back'）, root・tip: 根元と毛先（モデルの座標） }
  // ?hairBend= で、曲がる大きさの倍率を試せる
  const CLUMPS = model.hairClumps || null;
  const HAIR_BEND = q.has('hairBend') ? +q.get('hairBend') : 1;
  // model.json の hairWrap（0〜1。書かなければ 0 = 前と同じ。?hairWrap= で試せる）: 後ろの房を、形を保ったまま、頭のまわりを回る塊として動かす。
  // 房ごとに、奥行きを 1 つ決める（房の左右のまん中が、頭の中心線から遠いほど浅い。まうしろで 0.5·R0、半幅 1.75·R0 の楕円）。
  // 横を向くと、房の全体が、(まん中の横位置)·(cos − 1) + 奥行き·sin だけ、横へ動く（幅は変えない）:
  //   奥の側の房は、顔の後ろへ大きく回り込み（見える所が小さくなる）、手前の側の房は、少し寄るだけで、幅を保つ。
  // 前（殻に、点ごとに沿わせる）は、頭の横に大きく張り出した房で、手前の房が狭く・奥の房が広くなった（立体として逆）
  const HAIR_WRAP = clamp(q.has('hairWrap') ? +q.get('hairWrap') : (typeof model.hairWrap === 'number' ? model.hairWrap : 0), 0, 1);
  const CL_N = 24;
  function clumpPose(x, y, out) {
    const h = sstep(1260, 1750, y) * 0.7;   // 肩より上の横髪は途中で折れず頭に自然についていく
    const a = lerp(Math.atan2(pose.sr, pose.cr), body.roll, h), ca = Math.cos(a), sa = Math.sin(a);
    const rx = out[0] - PIV[0], ry = out[1] - PIV[1];
    bodyT(x, y, tmp);
    out[0] = PIV[0] + rx * ca - ry * sa + lerp(pose.ox, tmp[0] - x, h);
    out[1] = PIV[1] + rx * sa + ry * ca + lerp(pose.oy, tmp[1] - y, h);
  }
  function clumpPart(L, k) {
    const back = k.g === 'back', S = back ? SHELL.clumpBack : SHELL.clumpFront;
    const rx = k.root[0], ry = k.root[1], dx0 = k.tip[0] - rx, dy0 = k.tip[1] - ry, len = Math.max(40, Math.hypot(dx0, dy0));
    const ux = dx0 / len, uy = dy0 / len, wx = uy, wy = -ux;          // u: 軸の向き、w: 軸に直角（垂れた房なら、画面の右）
    // shared: 下地（房のすき間から見える、内側の髪）。種類ごとのばね（房のばねの、まん中の値）で動かす
    const grp = SWAY[k.g] ? k.g : 'bangs';
    const s = k.shared ? SWAY[grp] : swayInst(grp, true);
    const u = clamp((k.tip[0] - HX) / (1.15 * R0), -1, 1), t0 = back ? 0.08 : 0.20, ph = SWAY_INST.length * 1.3;
    const span = len * 1.35, step = span / CL_N;
    // 振れ角の上限（ラジアン）。前髪はコンパクトに、横髪・後ろ髪も形を壊さない範囲でコシのある揺れに
    const AMAX = k.g === 'bangs' ? 0.26 : k.g === 'side' ? 0.42 : 0.46, IN_MAX = 0.09, sgIn = k.g === 'side' ? (u < 0 ? -1 : 1) : 0;
    const tab = new Float32Array((CL_N + 1) * 3);                     // 軸の上の点ごとの（軸方向の位置、直角方向の位置、向き）
    // hairWrap 用: 房の左右のまん中（頭の中心線から）と、その奥行き
    const wcx = L.x + L.w / 2 - HX, wz = -0.5 * R0 * Math.sqrt(Math.max(0, 1 - (wcx / (1.75 * R0)) ** 2));
    // hairClumps[名前].wrap（書かなければ、モデルの hairWrap）: 房ごとに、頭のまわりを回る強さを変える（髪留めから下がる房は、髪留めと同じ奥行きで動かす）
    const wrap = back && !k.shared ? (typeof k.wrap === 'number' ? clamp(k.wrap, 0, 1) : HAIR_WRAP) : 0;
    let stamp = -1;
    const update = () => {
      stamp = ST.frameT;
      const f = tune.fluff, sp = forcedSway !== null ? 1 + swaySpread * (s.vk || 0) : 1;
      const lag = 0.022 * u * (1 + 0.5 * f);                                                         // 揺れが、まん中から左右へ、少し遅れて伝わる
      const wind = forcedSway !== null ? 0 : f * (ST.idle ? 1 : 0.35) * 0.009 * Math.sin(ST.frameT * 0.00125 + u * 2.2 + ph);   // 待機中のそよぎ
      const phi = (s.phi - s.w * lag) * sp + wind, phi2 = (s.phi2 - s.w2 * lag * 1.4) * sp + wind * 1.5, by = s.by * u * 1.3;
      let X = 0, Y = 0, a0 = 0;
      tab[0] = 0; tab[1] = 0; tab[2] = 0;
      for (let i = 1; i <= CL_N; i++) {
        const tt = clamp((i * step / len - t0) / (1 - t0), 0, 1.3);
        // 向き: tt=0 で傾き 0 から滑らかに立ち上がる片持ち梁の曲線（途中でカクッと折れない）
        let a = HAIR_BEND * (phi * Math.pow(tt, 1.55) + phi2 * 0.72 * Math.pow(tt, 2.3) + by * tt * tt);
        a = AMAX * Math.tanh(a / AMAX);                                        // 振れ角の上限（なめらかに頭打ち）
        if (sgIn && a * sgIn < 0) a = -sgIn * IN_MAX * Math.tanh(-a * sgIn / IN_MAX);   // 顔の横の房は、顔の側へは少ししか入らない（顔に当たる）
        const am = (a + a0) / 2;
        X += Math.cos(am) * step; Y += Math.sin(am) * step; a0 = a;
        tab[i * 3] = X; tab[i * 3 + 1] = Y; tab[i * 3 + 2] = a;
      }
    };
    const part = {
      cell: 24,
      deform: (x, y, out) => {
        if (stamp !== ST.frameT) update();
        const a = (x - rx) * ux + (y - ry) * uy, n = (x - rx) * wx + (y - ry) * wy;
        let sx = x, sy = y;
        if (a > 0) {
          const fi = Math.min(a / step, CL_N - 1e-3), i = Math.floor(fi), fr = fi - i, j = i * 3;
          const th = tab[j + 2] + (tab[j + 5] - tab[j + 2]) * fr, c = Math.cos(th), sn = Math.sin(th);
          const ex = a - Math.min(a, span);                                    // 表の先は、先の向きのまま、まっすぐ
          const X = tab[j] + (tab[j + 3] - tab[j]) * fr + ex * c - n * sn, Y = tab[j + 1] + (tab[j + 4] - tab[j + 1]) * fr + ex * sn + n * c;
          sx = rx + ux * X + wx * Y; sy = ry + uy * X + wy * Y;
        }
        surfMap(S, sx, sy, out);
        if (wrap > 0) {
          const z = wz * tune.depth;
          out[0] = lerp(out[0], sx + wcx * (pose.cosY - 1) + z * pose.sinY + ST.tiltT * (sy - TILT_Y0), wrap);
          out[1] = lerp(out[1], pitchY(sy, z * pose.cosY), wrap);
        }
        clumpPose(sx, sy, out);
      },
    };
    CLUMP_DEF[L.name] = part.deform;   // 硬い小物（ヘアピンなど）が、留めている房と同じ動きを、付いている点で使う（makeFrame）
    return part;
  }
  const CLUMP_DEF = {};
  const HAIR_SHELL = {
    '後頭部': SHELL.cap, '後ろ髪2': SHELL.back2, '後ろ髪1R': SHELL.back1, '後ろ髪1L': SHELL.back1,
    '横髪R': SHELL.side, '横髪L': SHELL.side, '下髪': SHELL.bun, 'お団子': SHELL.bun, 'アホ毛': SHELL.bun,
  };
  const HAT_SWAY = q.has('hatSway') ? +q.get('hatSway') : (model.hat && typeof model.hat.sway === 'number' ? model.hat.sway : 0.25);   // 帽子のふちの揺れ（前髪の揺れに対する倍率）
  const bangsGroup = (name) => (/前髪[67]|エアインテーク/.test(name) ? 'side' : 'bangs');
  return { CLUMPS, CLUMP_DEF, HAIR_SHELL, HAT_SWAY, HBASES, HFIELD, LOCKS, bangsGroup, basePart, clumpPart, clumpPose, lockPart, stepLockChildren };
}
