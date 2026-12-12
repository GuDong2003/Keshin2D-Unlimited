// 頭の立体と姿勢（頭の面・回転・体の動き bodyT）。avatar.js から分けた（Unlimited のリファクタリングの段階 1。中身は変えていない）。
// env: avatar.js の値と関数（LAYERS・ST・clamp・lerp・model・q・sstep・tune）
export function setupRig(env) {
  const { LAYERS, ST, clamp, lerp, model, q, sstep, tune } = env;
  // ---- 頭の立体と姿勢 --------------------------------------------------------
  // 顔の各点に奥行き z（画面手前が +）を持たせ、首の軸まわりに
  // 本当に 3D 回転させてから正面へ投影する:  x' = x cosθ + z sinθ
  // 奥行きの目安は（顔の半幅を R として）目 0.75R・眉 0.94R・鼻 1.2R・口 0.88R・あご先 0.74R。
  // 奥行きが違うので、鼻＞眉＞目≒口＞あご の順に大きく動く。
  const HX = model.curves.face.cx;       // 顔の中心線（回転軸の x）
  const PY = 820;                        // 上下の回転軸の高さ = 目・耳の高さ（ここを軸にすると、上でも下でも顔が縮む）
  const FACE_TOP = model.curves.face.y0, FACE_H = model.curves.face.R.length;
  const PIV = [1500, 1140];              // かしげの回転中心
  const pose = { sinY: 0, cosY: 1, sinP: 0, cosP: 1, sr: 0, cr: 1, ox: 0, oy: 0, down: 0 };
  const body = { breath: 0, sway: 0, roll: 0, act: 0, tw: 0, sh: 0, sv: 0, sx: null, rv: 0, rx: null, tv: 0, hb: 0, hip: 0, hv: 0, by: 0, byv: 0 };
  const FACE_ROWS = model.curves.face, R0 = Math.max(...FACE_ROWS.R);
  const knots = (pts) => (y) => {         // なめらかな折れ線
    if (y <= pts[0][0]) return pts[0][1];
    for (let i = 1; i < pts.length; i++) if (y <= pts[i][0]) return lerp(pts[i - 1][1], pts[i][1], sstep(pts[i - 1][0], pts[i][0], y));
    return pts[pts.length - 1][1];
  };
  // 顔の面の変形。Live2D のワープデフォーマと同じ考え方で、面全体を「なめらかな 1 つの変形」として動かす。
  // ある高さ y の断面を「半幅 R、中心の奥行き Zc、端の奥行き Z0」で表し、横向きのずれを次の和にする:
  //   (1) 奥行きによるずれ   z(u)·sinθ      z(u) = Z0 + (Zc - Z0)·(1 - |u|^1.5)   u = (x - 中心)/R
  //   (2) 手前側の端の引っ込み  R·(1 - cosθ)   手前の端で最大、奥の端で 0
  // 奥の端はほぼ動かず、中央が大きく動くので、奥半分は一様に詰まり、手前半分は伸びる。
  // 元の輪郭をなめらかな式で写すだけなので、輪郭の形は崩れない（前の版は行ごとに稜線を解いていて、こぶができた）。
  // 顔の端から EDGE_BAND px の帯は伸び縮みさせず端と一緒に動かす（輪郭線の太さを保ち、線と肌のふちをずらさない）
  const EDGE_BAND = 44;
  // tune.faceDown の調整値（?fdA= などで試せる）。a・b: ほお骨の高さ（745）と、ほほの下（880）の、端の奥行き（R0 の倍率）。
  // k: 斜め下で、奥の端を、向きに応じて深くする量（奥の輪郭は、ほほの前の面でできる。R0·sin(左右) の倍率）。g: 斜め下での、奥のほほのふくらみの足し
  // s: 左右の向きに対する、k・g の立ち上がりの速さ（小さいほど、少し横を向いただけで効く。目は、少し横を向いただけで、奥の輪郭へ寄るので、
  // 向きの sin に比例させると、左右 10〜20°のときに、いちばん余裕が小さくなった）
  const FD = { a: q.has('fdA') ? +q.get('fdA') : 0.5, b: q.has('fdB') ? +q.get('fdB') : 0.72, k: q.has('fdK') ? +q.get('fdK') : 0.8, g: q.has('fdG') ? +q.get('fdG') : 0.14, s: q.has('fdS') ? +q.get('fdS') : 0.25 };
  ST.z0pFn = null;
  const SKIN = {
    R: (y) => { const f = clamp(y - FACE_ROWS.y0, 0, FACE_ROWS.R.length - 1), i = Math.min(Math.floor(f), FACE_ROWS.R.length - 2); return Math.max(lerp(FACE_ROWS.R[i], FACE_ROWS.R[i + 1], f - i) - EDGE_BAND, 6); },
    Zc: knots([[111, 0], [300, 0.8 * R0], [582, 1.02 * R0], [820, 0.98 * R0], [945, 1.15 * R0], [1020, 1.0 * R0], [1167, 0.8 * R0]]),
    Z0: (y) => 0.8 * R0 * Math.pow(clamp((y - 880) / 287, 0, 1), 1.3),   // 頬の高さから下は、あご先へ向かって前に出る（横を向くと、幅を保ったまま向いた側へずれる）
    Z0P: (y) => (ST.z0pFn || (ST.z0pFn = knots([[586, 0], [745, -0.6 * R0], [871, -0.75 * R0], [1019, 0], [1167, PITCH.chinUp * R0]])))(y),
    Z0D: knots([[745, 0], [880, 0.1 * R0], [980, 0.85 * R0], [1167, 0.95 * R0]]),
    // tune.faceDown のときの、下向きの端の奥行き: こめかみから下を、なだらかに深くする（ほお骨のあたりで 0.4〜0.6·R0）。
    // 上の Z0D は、ほお（745〜880）がほとんど動かず、その下（880〜980）だけが 2 倍に伸びるので、下を向くと、顔のいちばん広い所が上に残り、
    // 目（150 画素 下がる）が、あごへ向かって細くなる所まで来て、白目の外の端が、輪郭の外へ出た
    Z0D2: knots([[600, 0], [745, FD.a * R0], [880, FD.b * R0], [980, 0.85 * R0], [1167, 0.95 * R0]]),
    crown: true,
    band: EDGE_BAND, k: 1,
    bulge: (y) => 0.17 + 0.1 * Math.exp(-(((y - 960) / 170) ** 2)),
  };
  // 髪の殻。前髪は顔と同じように動き、顔の横（もみあげ）へ行くほど奥行きが小さい。
  // 後ろ髪は頭の後ろ側（奥行きがマイナス）なので、顔と逆向きに動く。
  // 半幅を高さによらず一定にしてあるので、縦に垂れた房は上から下まで同じだけ動く（途中で曲がらない）
  const crown = (r) => (y) => (y < 300 ? r * Math.sqrt(Math.max(0.04, 1 - ((300 - y) / 262) ** 2)) : r);
  // model.json の hatDome（書かなければ、無し = 前と同じ。true か、値を書いた {}。?hatDome=1 で試せる）: 帽子を、丸いドームとして動かす
  // （てっぺんほど、頭の回る軸に近く、前のふちほど、手前にある）。前は、帽子の全部が、同じ奥行きの 1 枚の板だった:
  //   下を向くと、てっぺんが大きく下がって、前のふちは少ししか下がらず、ドームが平たくつぶれて、ふちの下に、髪が長くのぞいた（上から見えるはずの、帽子の上の面が、見えてこない）。
  //   上を向くと、前髪が、ふちの下へ潜った。左右を向くと、前のふちが、その下の前髪より遅れて動いた（帽子が、髪より奥にあるように見えた）。
  //   top・brim      下を向いたときの奥行き（R0 の倍率）: 帽子のてっぺん / 前のふち。ふちは、その下の前髪より、少し余分に下がる（帽子が、額にかぶさる）
  //   upTop・upBrim  上を向いたときの奥行き。差を小さくしてある（下から見ると、ドームは平たく見えるが、帽子の裏は描けないので、つぶしすぎない）
  //   yawTop・yawBrim  左右を向いたときの奥行き。前のふちは、その下の前髪と、ほぼ同じだけ動く
  //   at             前のふちの高さ（帽子の絵の高さに対する割合。上の端が 0）。p: てっぺんからふちへの、奥行きの立ち上がり（大きいほど、てっぺんの近くで急に深くなる）
  // model.json の hatParts（書かなければ、無し = 前と同じ）: 帽子の絵を、重ね順の違う何枚かに分けたモデル（ヘッドホンのバンドは髪の上・カップは横の房の奥、など）。
  // どれも同じ面（SHELL.hat）で動かすので、分けた所のつなぎ目は、ずれない。ドームの高さ（y0・h）は、分けた全部を合わせた範囲で決める
  // （分けないモデルは、前と同じく、最初の 1 枚の範囲）
  const HAT_L = (() => {
    const a = LAYERS.filter((L) => L.path === '頭/帽子');
    if (!Array.isArray(model.hatParts) || a.length < 2) return a[0];
    const b = a.filter((L) => L.name === '帽子' || model.hatParts.includes(L.name));
    if (b.length < 2) return a[0];
    const y0 = Math.min(...b.map((L) => L.y)), y1 = Math.max(...b.map((L) => L.y + L.h));
    return { y: y0, h: y1 - y0 };
  })();
  const HD = (() => {
    const d = q.has('hatDome') ? (+q.get('hatDome') ? {} : null) : model.hatDome === true ? {} : (model.hatDome || null);
    if (!d || !HAT_L) return null;
    const num = (k, def) => (q.has('hd_' + k) ? +q.get('hd_' + k) : typeof d[k] === 'number' ? d[k] : def);
    const o = { top: num('top', 0.12), brim: num('brim', 1.0), upTop: num('upTop', 0.6), upBrim: num('upBrim', 0.95), yawTop: num('yawTop', 0.3), yawBrim: num('yawBrim', 0.78), p: num('p', 1.8) };
    o.y0 = HAT_L.y; o.h = Math.max(1, HAT_L.h * num('at', 0.75));
    o.f = (y) => 1 - Math.pow(1 - clamp((y - o.y0) / o.h, 0, 1), o.p);   // 0（てっぺん）〜 1（前のふちから下）
    return o;
  })();
  const zero = () => 0;
  const shell = (r, zc, k) => ({ R: crown(r), Zc: (y) => zc * R0 * sstep(40, 420, y), Z0: zero, band: 0, k, bulge: () => 0.1 });
  const SHELL = {
    bangs: shell(440, 1.1, 1), side: shell(508, 1.1, 0.2), cap: shell(508, -0.1, 1),
    back1: shell(508, -0.3, 1), back2: shell(508, -0.5, 1), bun: shell(508, -0.25, 1),
    // 房モデル用: 半幅を広く取り、頭頂から前髪・横髪にかけて奥行きが急変しないようにする（横向き時の途中ゆがみを防ぐ）
    // 前の髪（前髪・横髪・前髪下地）は同じ殻を使い、横向きで房どうしがずれてすき間が開かないようにする
    clumpFront: { R: () => 640, Zc: (y) => lerp(0.55, 0.90, sstep(40, 620, y)) * R0, Z0: zero, band: 0, k: 1, bulge: () => 0.08 },
    clumpBack:  { R: () => 680, Zc: (y) => lerp(-0.22, -0.46, sstep(40, 620, y)) * R0, Z0: zero, band: 0, k: 1, bulge: () => 0.08 },
    // 帽子: 上から下まで同じ奥行き・広い半幅（クラゲの傘・垂れの端まで歪まず一体で頭と一緒に動く）
    hat: HD ? { R: () => 960, Zc: (y) => lerp(HD.yawTop, HD.yawBrim, HD.f(y)) * R0, Z0: zero, band: 0, k: 1, bulge: () => 0.05,
      // 上向きと下向きで、奥行きが違う。正面を通るとき、動く速さが急に変わらないように、正面の近く（上下 約 4°）で、なめらかに切り替える
      ZP: (y) => { const f = HD.f(y); return lerp(lerp(HD.top, HD.brim, f), lerp(HD.upTop, HD.upBrim, f), sstep(-0.07, 0.07, pose.sinP)) * R0; } }
      : { R: () => 960, Zc: () => 0.50 * R0, Z0: zero, band: 0, k: 1, bulge: () => 0.05 },
  };
  // 上下の向きの調整値（?pTop= などで試せる）
  //   top: 下向きで頭頂を下げる量（0 にすると頭頂が残り、頭が縦に伸びて見える = 頭のてっぺんが見えてくる）
  //   upK / downK: 目・眉・鼻・口が頭の中で上下に滑る量の倍率
  //   chinUp: 上向きであご先が上がる量（奥行き、R0 の倍率）
  const PITCH = { top: q.has('pTop') ? +q.get('pTop') : 0.0, upK: q.has('pUpK') ? +q.get('pUpK') : 1.3, downK: q.has('pDownK') ? +q.get('pDownK') : 1.35, chinUp: q.has('pChin') ? +q.get('pChin') : 0.35 };
  // 斜めを向いたときの、顔の中心線の傾き（tune.headTilt）。
  // 前は、左右の位置が、上下の向きによらなかった（左右へ回してから、画面の横軸で上下に回す順）。斜め下では、目・口・あご先が、正面と同じ縦の並びのまま横へ動き、
  // 目より、あごと口が先へ出て、あごのしゃくれた顔に見える。
  // ねらい（目安の値）: あご先に対する両目の中点は、真横で 0、下を向くと +0.20E 先へ（E = 両目の間隔）、上を向くと −0.12E。
  // 頭を、先に上下へ回してから左右へ回す（頭を立体として回す）と、高さ y の点は、奥行きが (y − 支点)·sinP だけ変わり、横へ (y − 支点)·sinP·sinY ずれる。
  // 支点は、あご先（あご先は、上下を向いても、ほぼ動かさない。首とのつなぎ目も変わらない）。強さ TILT_K は、目安の大きさに合わせた（剛体の 0.6 倍）
  const TILT_K = q.has('tiltK') ? +q.get('tiltK') : 0.6, TILT_Y0 = FACE_TOP + FACE_H - 1;
  // model.pitchTaper（書かなければ無し = 前と同じ）: 抬头（pose.sinP > 0）时将耳根以上脸部平滑向中线收窄，模拟仰视透视
  const PT = model.pitchTaper && typeof model.pitchTaper === 'object' ? {
    up: typeof model.pitchTaper.up === 'number' ? model.pitchTaper.up : 0.45,
    nearBoost: typeof model.pitchTaper.nearBoost === 'number' ? model.pitchTaper.nearBoost : 0.9,
    yTop: typeof model.pitchTaper.yTop === 'number' ? model.pitchTaper.yTop : 540,
    yBot: typeof model.pitchTaper.yBot === 'number' ? model.pitchTaper.yBot : 890,
  } : null;
  ST.tiltT = 0;                           // 今の姿勢の傾き（高さ 1 あたりの、横のずれ）。毎フレーム、姿勢と一緒に決める
  const sm = [0, 0];
  function surfMap(S, x, y, out) {
    const R = S.R(y), dx = x - HX;
    const u = clamp(dx / R, -1, 1), over = dx - u * R;
    const sY = pose.sinY, as = Math.abs(sY), sg = sY < 0 ? -1 : 1, us = u * sg;   // us: -1 手前の端 … +1 奥の端
    const z0 = S.Z0(y) * S.k * tune.depth;
    let A = (S.Zc(y) - S.Z0(y)) * S.k * tune.depth;
    // 面が折り返さない上限。幅が狭いところ（頭のてっぺん・あご先）では奥行きの差も小さくする。
    // これがないと、てっぺんで中央だけが飛び出して切れ込みになる
    const lim = Math.min((0.8 * R) / (1.5 * Math.max(as, 1e-4)), 1.2 * R);
    if (A > lim) A = lim; else if (A < -lim) A = -lim;
    const bell = 1 - Math.pow(Math.abs(u), 1.5);
    const z = z0 + A * bell;
    const near = Math.pow((1 - us) / 2, 1.5), far = ((1 + us) / 2) ** 2;
    // 上下用の奥行き（輪郭の端だけ別の値。中央は同じ）
    let zP = z, fdG = 0;
    if (S.Z0P) {
      let e = pose.down > 0 && S.Z0D ? S.Z0D(y) : S.Z0P(y);
      if (tune.faceDown > 0 && pose.down > 0 && S.Z0D && S.Z0D2) {   // 下向きで、ほほの輪郭を、目と一緒に下げる（斜め下では、奥のほほを、さらに下げてふくらませる）
        const fw = sstep(600, 760, y) * (1 - sstep(980, 1120, y)) * far, asF = 0.5 * Math.tanh(as / FD.s) / Math.tanh(0.5 / FD.s);
        e = lerp(e, S.Z0D2(y), Math.min(tune.faceDown, 1)) + tune.faceDown * FD.k * R0 * asF * fw;
        fdG = tune.faceDown * FD.g * -pose.sinP * fw * asF;
      }
      e *= tune.depth;
      const Ap = clamp(S.Zc(y) * tune.depth - e, -1.2 * R, Math.max(1.2 * R, A)); zP = e + Ap * bell;
    }
    if (S.ZP) zP = S.ZP(y) * S.k * tune.depth * bell;   // 上下だけ、別の奥行き（帽子のドーム。model.json の hatDome）
    const topW = S.crown ? 1 - sstep(FACE_TOP + 0.06 * FACE_H, FACE_TOP + 0.41 * FACE_H, y) : 0;
    const crownX = sg * as * R0 * topW * 0.2;
    // (3) 奥側の端のふくらみ: 奥を向いた側は頬の丸みが輪郭になるので、少し外へ出る（最大 +0.11R）
    let baseDx = u * R + over;
    if (PT && S.crown && pose.sinP > 0 && y < PT.yBot) {
      const wUp = 1 - sstep(PT.yTop, PT.yBot, y);
      const tap = clamp(PT.up * pose.sinP * wUp * (1 + PT.nearBoost * as * near), 0, 0.32);
      baseDx *= 1 - tap;
    }
    out[0] = HX + baseDx + z * sY + sg * (R + S.band) * ((1 - pose.cosY) * near + S.bulge(y) * as * far * (1 - topW) + fdG * (1 - topW)) + crownX + ST.tiltT * (y - TILT_Y0);
    out[1] = pitchY(y, zP * pose.cosY);
  }
  // 上下の回転。軸は目の高さ。上を向くと手前（奥行き +）は上がり、後ろ（耳）は下がる
  function pitchY(y, z1) {
    if (pose.down > 0 && z1 < 0) z1 = 0;                      // 下向きでは、後ろ側は下がったままにしない（耳は動かない）
    const topDrop = pose.down * PITCH.top * FACE_H * (1 - sstep(FACE_TOP, FACE_TOP + 0.3 * FACE_H, y));
    return PY + (y - PY) * pose.cosP - z1 * pose.sinP + topDrop;
  }
  // 奥行き z が決まっている点の回転
  function rotMap(x, y, z, out) {
    const dx = x - HX;
    out[0] = HX + dx * pose.cosY + z * pose.sinY + ST.tiltT * (y - TILT_Y0);
    out[1] = pitchY(y, z * pose.cosY * (pose.sinP > 0 ? PITCH.upK : PITCH.downK));
  }
  // かしげの回転と、体に乗っている分の移動
  function headPose(out) {
    const rx = out[0] - PIV[0], ry = out[1] - PIV[1];
    out[0] = PIV[0] + rx * pose.cr - ry * pose.sr + pose.ox;
    out[1] = PIV[1] + rx * pose.sr + ry * pose.cr + pose.oy;
  }
  // 体。下端（腰）を支点に、絵を歪ませず穏やかな剛体回転と呼吸の上下だけで自然に動かす
  // 全身のモデル（model.bodyPivot。書かなければ yMax = 前と同じ）: 支点は胸の下のまま。それより下（スカート・脚）は、
  // BODY_FADE の幅で、なだらかに動かなくなる（立っている足は、床から離れない）
  const BODY_BOTTOM = typeof model.bodyPivot === 'number' ? model.bodyPivot : model.yMax;
  const BODY_FADE = 900;
  const BODY_FEET = model.yMax;
  const BODY_Y = model.bodyY && typeof model.bodyY === 'object' ? model.bodyY : null;   // 体の上下（{up, down, lrDip, breath, f, d}。書かなければ動かさない）
  // model.bodyY.noFade（書かなければ前と同じ）: 体の上下（body.by）を、胸の下から下（BODY_FADE）でも弱めない。腰より下まである服（パーカー・コート）の裾・しっぽ・
  //   長い後ろ髪が、胴と一緒に上下する（前は、裾だけ画面に止まって見えた）。脚は legIK が受け取る（rig_leg.js）。横のゆれ・向きは、前と同じに弱まる
  const BODY_Y_NOFADE = !!(BODY_Y && BODY_Y.noFade);
  const HIP_STATIC = typeof model.hipStatic === 'number' ? model.hipStatic : 1;   // 腰のゆれの行き先の倍率（端で止まったときの傾き。書かなければ 1）
  const LEG_CURVE = typeof model.legCurve === 'number' ? model.legCurve : 1, HIP_LEAN = typeof model.hipLean === 'number' ? model.hipLean : 0.45;
  // model.bodyTurn3d（書かなければ前と同じ）: 体の向き（tune.bodyTurn）を、円筒のまわりに回るように見せる。{"r": 胴の半幅, "edge": 胴のふちの寄りの減り（0〜1）,
  //   "asym": 手前の側が広がり、奥の側が詰まる強さ, "shY": 肩の上下差（画素。奥の肩が下がる）}。前の式（半幅 900 相当・ふち 0.55）は、胴の幅（半幅 約 480）より広く、
  //   ボタンの列と胴のふちが、ほぼ同じだけ寄って、正面のまま横へすべって見えた
  const BT3 = model.bodyTurn3d && typeof model.bodyTurn3d === 'object' ? Object.assign({ r: 500, edge: 0.72, asym: 0.14, shY: 0 }, model.bodyTurn3d) : null;
  function bodyT(x, y, out) {
    if (y > BODY_BOTTOM && BODY_BOTTOM < model.yMax) {
      bodyT0(x, BODY_BOTTOM, out);
      const w = clamp(1 - (y - BODY_BOTTOM) / BODY_FADE, 0, 1), s = w * w * (3 - 2 * w);
      out[0] = x + (out[0] - x) * s; out[1] = y + (out[1] - BODY_BOTTOM) * s;
    } else bodyT0(x, y, out);
    if (body.hip && BODY_BOTTOM < BODY_FEET) {
      // 足元からのゆれ（tune.legSway）: 足の裏を支点に、腰が body.hip だけ横へ寄る。脚は傾き（足元 0 → 腰 1）、腰より上は、同じだけ寄って、少し同じ向きへ傾く
      // model.legCurve（書かなければ 1 = 前と同じ、足元から腰までまっすぐ）: 1 より大きいと、足首の側は床に踏んばり、膝から腰の側で重心が乗る（棒が斜めに倒れて見えない）。
      // model.hipLean（書かなければ 0.45）: 腰より上が、腰と同じ向きへ傾く強さ
      const L = BODY_FEET - BODY_BOTTOM, w0 = clamp((BODY_FEET - y) / L, 0, 1), w = LEG_CURVE === 1 ? w0 : Math.pow(w0, LEG_CURVE);
      out[0] += body.hip * w + (y < BODY_BOTTOM ? (BODY_BOTTOM - y) * (body.hip / L) * HIP_LEAN : 0);
      out[1] += body.hip * body.hip / (2 * L) * w;   // 傾くと、腰がわずかに下がる（画面は +y が下）
    }
    if (body.by && BODY_Y_NOFADE) out[1] += body.by;   // 体の上下を、どの高さにも同じだけ（model.bodyY.noFade）
  }
  function bodyT0(x, y, out) {
    const k = clamp((BODY_BOTTOM - y) / 1200, 0, 1.3);
    const dx = x - 1500, dy = y - BODY_BOTTOM;
    const cr = Math.cos(body.roll), sr = Math.sin(body.roll);
    // 体の左右ひねり歪み（tw）や強い斜めシアーは入れず、ごく軽い平行追従＋剛体回転＋呼吸の上下のみ
    // ※ body.sway 自体は stepPhys のアクセサリー揺れ駆動のため維持する
    let sx = body.sway * 0.18 * Math.min(k, 1), shY = 0;
    if (tune.bodyTurn > 0) {   // body.tw = sin(向き)×0.1×体の動き（ばねで遅れる）。胸から腰までが、ほぼ同じだけ寄り（腰の下から、なだらかに弱まる）、胴のふちは中ほどより少なく寄る
      const wT = clamp((BODY_BOTTOM + 540 - y) / 900, 0, 1);
      if (BT3) {
        const u = clamp(dx / BT3.r, -1, 1), tw1 = tune.bodyTurn * body.tw * 10, ws = wT * wT * (3 - 2 * wT);
        sx += tw1 * ws * (150 * (1 - BT3.edge * u * u) - BT3.asym * BT3.r * u * Math.abs(u));   // 胴の幅より外（腕）は、ふちと同じだけ動く（横へ伸ばさない）
        shY = BT3.shY * tw1 * u * ws;
      } else sx += tune.bodyTurn * body.tw * 10 * 150 * wT * wT * (3 - 2 * wT) * (1 - 0.55 * Math.min((dx / 900) ** 2, 1));
    }
    out[0] = 1500 + dx * cr - dy * sr + sx + dx * 0.003 * body.breath * k;
    out[1] = BODY_BOTTOM + dx * sr + dy * cr - body.breath * 6 * k - body.act * Math.min(k, 1) - body.sh * Math.min(Math.abs(dx) / 600, 1.0) * Math.min(k, 1) * 0.5;
    if (shY) out[1] += shY;
    if (body.by && !BODY_Y_NOFADE) out[1] += body.by;   // 体の上下（model.bodyY。書かなければ 0。noFade のときは bodyT の最後で足す）
  }

  // 目・眉・口・鼻などの「パーツ」。絵は曲げない。基準点を 3D 回転で動かし、形には、向きに応じた縮みだけを掛ける。
  //   z    基準点の奥行き。数値なら固定、面 S を渡すとその面の上の位置になる
  //   zx   横向きのときの幅の変わり方。幅の倍率 = cosθ ∓ zx·sinθ（奥側で縮み、手前側で広がる）
  // 目安（約 41°）: 目 手前 ×1.05・奥 ×0.59 → zx 0.35 / 眉 ×1.19・×0.55 → zx 0.5 / 口 ×0.7 → zx 0
  //   opt.lead  横向きで、基準点を余分にずらす割合（奥行きを lead 倍ぶん深く見せる。tune.solid が掛かる）
  //   opt.asym  横向きで、基準点より奥の側を詰め、手前の側を伸ばす強さ。opt.aw は、その切り替わりの幅(px)
  //             （丸い面に乗った物は、向いた側の半分が詰まって見える。左右の上限が小さくても立体に見えるよう、実際より強めに掛ける）
  //   opt.fit   [上向き, 下向き] の「上下の動きだけの奥行き」。tune.faceFit の割合で、z の代わりに使う（鼻と口。目の zPitch と同じ式）。
  //             z のままだと、鼻（1.25）と口（0.92）は、目（0.75）より深いうえに倍率（upK・downK）も掛かり、目の 1.6〜2.2 倍 上下に滑る。
  //             上限が 5°のころは「立体に見える」味付けだったが、上 16°・下 28°まで広げると、上向きで鼻が目の高さへ上がり、下向きで鼻が口に重なる。
  //             斜めでは、左右のずれ（鼻は、奥の目の下まで行く）と重なって、鼻が目や口にぶつかる（顔が崩れて見える）。
  //             目安: 下 26〜30°で、目〜口の間隔は 0.87〜0.89 倍（= 向きの cos。目と一緒に動く）、目〜鼻は 0.54〜0.6 倍。
  //             鼻も口も、目より下へは滑らない。ここでは、目と同じ奥行き（間隔が cos で詰まるだけ）にする
  const FIT_Z = 0.75 * R0;                 // 目の「上下の動き」の奥行き（makeEye の zPitch と同じ値）
  //   opt.round 口の乗っている面の、左右の丸みの半径(px)。tune.mouthFit の割合で、asym の代わりに使う（口）。
  //             asym は、基準点を境に、手前の側を伸ばし、奥の側を詰める。左右の上限が 14°のころに「立体に見える」よう、実際より強くした味付けで、
  //             30°では、手前の半分が奥の半分の 3 倍になる（口角は、どちらも手前へずれ、口のまん中だけが残る）。笑った口は、底が奥へ寄って
  //             奥の口角だけが跳ね上がり、開いた口は、底が向いた側へ突き出て、あごがしゃくれた人の口に見える。
  //             丸い面に乗った物の、実際のずれは sinθ × (基準点からの距離)² ÷ (2 × 丸みの半径)。口の幅では、30°でも、手前の半分は奥の半分の 1.2 倍ほど。
  //             ねらい: 左右 20°前後でも、口は、ほぼ左右対称のまま、位置が動いて幅が詰まるだけ
  const MOUTH_ROUND = (q.has('mRound') ? +q.get('mRound') : 0.75) * R0;
  //   opt.xz    目と眉を、左右にだけ余分に動かす奥行き(px)。tune.eyeFit の割合で足す。
  //   opt.leadFit  口を余分にずらす割合（lead）の、目安に合わせた値。tune.mouthFit の割合で、lead から切り替わる。
  //             目安の値（左右いっぱい。正面からのずれ ÷ 両目の間隔 E。向いた側が +）:
  //               両目の中点 +0.506、あご先 +0.507（差 0）、口 +0.610（目より +0.104 先）、鼻 +0.821（+0.315 先）。目のずれを 1 とすると、口 1.20・鼻 1.62・あご先 1.00。
  //             前のモデル（kurage02。30°）は、口 1.65・鼻 2.11・あご先 1.24: あご・口・鼻が、目より先へ出すぎ（= 目が遅れている）。
  //             頭の輪郭を基準にすると、鼻とあご先は目安どおりで、目と眉が 0.074R（29 画素）遅れ、口が 0.033R（13 画素）出すぎ。
  //             そこで、目と眉を xz ぶん先へ動かして、あご先の真上に置き、口は lead を小さくして、あご先より 0.078E（30°のとき）だけ先に置く
  const EYE_XZ = (q.has('eyeXz') ? +q.get('eyeXz') : 0.154) * R0, MOUTH_LEAD_FIT = q.has('mLead') ? +q.get('mLead') : 0.077;
  function makeGroup(ax, ay, z, zx, zPitch, opt) {
    const g = { ax, ay, p: [0, 0], sx: 1, sy: 1, sh: 0, A: 0, Q: 0, qk: 0, ql: 0, aw: (opt && opt.aw) || 1, px: opt && typeof opt.px === 'number' ? opt.px : ax };
    const side = ax < HX - 20 ? -1 : ax > HX + 20 ? 1 : 0;
    g.update = () => {
      if (typeof z === 'number') {
        rotMap(ax, ay, z * tune.depth, g.p);
        // 余分なずれは左右だけ（上下の動きは変えない）。口は、tune.mouthFit で、目安の位置（opt.leadFit）へ寄せる
        if (opt && opt.lead) g.p[0] += z * tune.depth * (typeof opt.leadFit === 'number' ? lerp(opt.lead, opt.leadFit, clamp(tune.mouthFit, 0, 1)) : opt.lead) * tune.solid * pose.sinY;
        if (opt && opt.xz && tune.eyeFit > 0) g.p[0] += opt.xz * tune.eyeFit * tune.depth * pose.sinY;   // 目と眉を、あご先に合わせて、左右にだけ余分に動かす
      }
      else surfMap(z, ax, ay, g.p);
      if (zPitch) g.p[1] = pitchY(ay, zPitch * tune.depth * pose.cosY * (pose.sinP > 0 ? 1 : PITCH.downK));   // 上下だけ別の奥行きで動かす
      if (opt && opt.fit && tune.faceFit > 0) g.p[1] = lerp(g.p[1], pitchY(ay, opt.fit[pose.sinP > 0 ? 0 : 1] * tune.depth * pose.cosY * (pose.sinP > 0 ? 1 : PITCH.downK)), Math.min(tune.faceFit, 1));
      g.sx = Math.max(0.35, pose.cosY - zx * side * pose.sinY);
      g.sy = pose.cosP;
      g.ms = 1;
      if (opt && opt.mouthPitch) {   // 口: 下向きで小さく（tune.mouthDownSize）、上下の向きで曲げる（tune.mouthPitchBend。口の半幅 opt.hw の割合）
        const ms = Math.max(0.5, 1 - tune.mouthDownSize * Math.max(0, -pose.sinP));
        g.ms = ms; g.sx *= ms; g.sy *= ms;
        g.mb = tune.mouthPitchBend * pose.sinP * opt.mouthPitch;
      }
      g.sh = 0.25 * pose.sinY * pose.sinP;   // 斜めを向いたとき、パーツの並びがほんの少し傾く
      g.A = opt && opt.asym ? clamp(opt.asym * tune.solid * pose.sinY, -0.7 * g.sx, 0.7 * g.sx) : 0;
      if (opt && typeof opt.pxR === 'number') g.px = pose.sinY > 0 ? opt.pxR : opt.px;   // 右を向くときだけ、別の軸（鼻の model.noseAxis = [左, 右]）
      // 顔の丸みのぶんのずれ（opt.round）。ql より外は、傾きを変えずにまっすぐ延ばす（面が折り返さない）
      g.qk = opt && opt.round ? clamp(tune.mouthFit, 0, 1) : 0;
      g.Q = g.qk > 0 ? tune.solid * pose.sinY / (2 * opt.round) : 0;
      g.ql = 0.3 * g.sx / Math.max(Math.abs(g.Q), 1e-9);
    };
    g.apply = (x, y, out) => {
      const lx = x - ax, ly = y - ay;
      let bx = 0;
      if (g.A) { const la = x - g.px; bx = g.A * la * la / Math.sqrt(la * la + g.aw * g.aw); }
      if (g.qk > 0) { const la = Math.abs(x - g.px), l2 = Math.min(la, g.ql); bx = lerp(bx, g.Q * l2 * (2 * la - l2), g.qk); }
      out[0] = g.p[0] + g.sx * lx - bx + ST.tiltT * ly;   // パーツの中も、頭の全体と同じだけ傾ける（基準点だけ動かすと、目や口が、まわりの肌とずれる）
      out[1] = g.p[1] + g.sh * lx + g.sy * ly;
      if (g.mb) { const u = lx / opt.mouthPitch; out[1] += g.mb * u * u; }   // 口角ほど上下へ（下向き: sinP < 0 で上へ。g.mb は、口の半幅を掛けた画素）
      headPose(out);
    };
    g.applyRigid = (dx, dy, out) => {
      const m = g.ms || 1, x = dx * m, y = dy * m;
      out[0] = g.p[0] + x + ST.tiltT * y;
      out[1] = g.p[1] + g.sh * x + y;
      headPose(out);
    };
    return g;
  }
  return { BODY_BOTTOM, BODY_FEET, BODY_Y, EDGE_BAND, EYE_XZ, FACE_TOP, FIT_Z, HIP_STATIC, HX, MOUTH_LEAD_FIT, MOUTH_ROUND, PIV, R0, SHELL, SKIN, TILT_K, TILT_Y0, body, bodyT, headPose, makeGroup, pitchY, pose, sm, surfMap };
}
