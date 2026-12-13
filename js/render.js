// 描画（配置の変更・コマごとの姿勢の計算・描く）。avatar.js から分けた（Unlimited のリファクタリングの段階 1。中身は変えていない）。
// env: avatar.js の値と関数（$・BODY_BOTTOM・BODY_FEET・BODY_Y・DEG・EYE_L・EYE_R・FACE・HIP_STATIC・MODEL_NAME・NONE・PARAMS・PIV・ST・TAU・TILT_K・U・USER・VIEW・body・bodyT・brows・cheeks・clamp・cur・drawRaw・draws・ex・eyes・gl・keyMouth・keyMouthStep・lerp・makeLayer・maskFbo・maskTex・model・mouth・nose・pFace・pWhiteL・pWhiteR・parts・pin・pose・q・setBlend・setMask・stepSway・tmp・tune・uploadPos・view）
export function setupRender(env) {
  const { $, BODY_BOTTOM, BODY_FEET, BODY_Y, DEG, EYE_L, EYE_R, FACE, HIP_STATIC, MODEL_NAME, MOUTH, NONE, PARAMS, PIV, ST, TAU, TILT_K, U, USER, VIEW, body, bodyT, brows, cheeks, clamp, cur, drawHands3D = () => {}, drawRaw, draws, ex, eyes, gl, is2DArmHidden = () => false, isLayerActive = () => true, keyMouth, keyMouthStep, lerp, makeLayer, maskFbo, maskTex, model, mouth, nose, pFace, pWhiteL, pWhiteR, parts, pin, pose, q, setBlend, setMask, stepHands = () => {}, stepSway, tmp, tune, uploadPos, view, watermark } = env;
  // ---- 配置（位置と大きさ）をマウスで変える ------------------------------------
  //   ドラッグ: 位置を動かす / ホイール: カーソルの場所を中心に大きさを変える / ダブルクリック: 初期の配置に戻す
  // 配置はモデルごとにブラウザへ保存する。URL で cx・cy・zoom を指定したとき（確認用の撮影など）は、保存した配置を使わない
  {
    const VIEW0 = { cx: VIEW.cx, cy: VIEW.cy, half: VIEW.half }, VKEY = MODEL_NAME + '.view.v1';
    const fixedView = q.has('cx') || q.has('cy') || q.has('zoom');
    if (!fixedView) {
      try { const v = JSON.parse(localStorage.getItem(VKEY) || 'null'); if (v && [v.cx, v.cy, v.half].every((n) => typeof n === 'number' && isFinite(n))) Object.assign(VIEW, { cx: v.cx, cy: v.cy, half: clamp(v.half, 60, 6000) }); } catch (e) { /* 保存が使えない環境では初期の配置 */ }
    }
    const saveView = () => { if (!fixedView) try { localStorage.setItem(VKEY, JSON.stringify(VIEW)); } catch (e) { /* 保存できなくても動作は続ける */ } };
    const upp = () => (2 * VIEW.half) / innerHeight;          // 画面の 1 ピクセルが、モデルの座標でいくつか
    let drag = null;
    view.style.cursor = 'grab'; view.style.touchAction = 'none';
    view.addEventListener('pointerdown', (e) => { if (e.button !== 0) return; drag = { x: e.clientX, y: e.clientY }; view.setPointerCapture(e.pointerId); view.style.cursor = 'grabbing'; });
    view.addEventListener('pointermove', (e) => {
      if (!drag) return;
      const k = upp();
      VIEW.cx -= (e.clientX - drag.x) * k; VIEW.cy -= (e.clientY - drag.y) * k;
      drag.x = e.clientX; drag.y = e.clientY;
    });
    const end = () => { if (drag) { drag = null; view.style.cursor = 'grab'; saveView(); } };
    view.addEventListener('pointerup', end); view.addEventListener('pointercancel', end);
    view.addEventListener('wheel', (e) => {
      e.preventDefault();
      const k0 = upp(), px = e.clientX - innerWidth / 2, py = e.clientY - innerHeight / 2;
      const wx = VIEW.cx + px * k0, wy = VIEW.cy + py * k0;          // カーソルの下にある、モデルの点
      VIEW.half = clamp(VIEW.half * Math.exp(e.deltaY * 0.0012), 60, 6000);
      const k1 = upp();
      VIEW.cx = wx - px * k1; VIEW.cy = wy - py * k1;
      saveView();
    }, { passive: false });
    const resetView = () => { Object.assign(VIEW, VIEW0); saveView(); };
    view.addEventListener('dblclick', resetView);
    const rb = $('#viewreset');
    if (rb) rb.addEventListener('click', resetView);
  }
  const F = {};          // 表情プリセットを足し込んだ、最終的なパラメータ
  const smileSide = { R: 1, L: 1 };   // 笑いの目の、片目ずつの効き（台本で、ウインクの開けている方の目を細めないために使う。ふだんは 1）
  const browSp = { x: null, v: 0 };   // まゆのはずみ（tune.browBounce）のばね
  ST.idle = true;       // 呼吸などの自動の動きを入れるか
  ST.showHair = q.get('hair') !== '0';   // 髪を描くか（既定は描く。?hair=0 で髪なし = 顔の確認用）
  { // 古い index.html がブラウザに残っているとチェックボックスが無いので、無くても止まらないようにする
    const box = $('#hair');
    if (box) { box.checked = ST.showHair; box.addEventListener('change', (e) => { ST.showHair = e.target.checked; }); }
  }
  ST.skipDraw = false;  // 確認用の早送り中は、計算だけして描かない

  ST.frameT = 0;   // いま描いているフレームの時刻（ミリ秒）。毛束のそよぎに使う
  function render(time, dt) {
    ST.frameT = time;
    // --- 最終パラメータ ---
    for (const p of PARAMS) F[p.key] = cur[p.key];
    const lookDown = 1 - 0.05 * clamp((-cur.pitch / 25) * tune.downMax / 31, 0, 1);
    F.eyeR *= ex.eyeMul * ex.eyeMulR * lookDown; F.eyeL *= ex.eyeMul * ex.eyeMulL * lookDown;
    ST.eyeRest = ex.eyeMul * lookDown;
    F.eyeSmile = clamp(F.eyeSmile + ex.eyeSmile, 0, 1);
    // まゆは、視線・まばたき・見開きについて動く（上を見ると上がり、まばたきで少し下がり、見開くと上がる）
    const eo = (cur.eyeR + cur.eyeL) / 2;
    // 目の開きについて動くぶん。tune.browBounce が 0 なら、そのまま（前と同じ）。0 より大きければ、ばねで追わせる（閉じると少し遅れて下がり、
    // 開くと行きすぎて上がってから戻る）。動きも少し大きくする
    const eyeLinkT = -0.2 * clamp(1 - eo, 0, 1) + 1.6 * Math.max(eo - 1, 0);
    let eyeLink = eyeLinkT;
    const bb = tune.browBounce;
    if (bb > 0) {
      const tg = eyeLinkT * (1 + 0.5 * Math.min(bb, 1));
      if (browSp.x === null) { browSp.x = tg; browSp.v = 0; }
      if (dt > 1e-5) {
        const om = TAU * 4.6, d = bb <= 1 ? lerp(1, 0.42, bb) : lerp(0.42, 0.28, bb - 1), nS = Math.max(1, Math.ceil(dt / 0.008)), hS = dt / nS;
        for (let i = 0; i < nS; i++) { browSp.v += (om * om * (tg - browSp.x) - 2 * d * om * browSp.v) * hS; browSp.x += browSp.v * hS; }
      }
      eyeLink = browSp.x;
    } else browSp.x = null;
    const browLink = tune.link * (0.22 * Math.max(-F.gazeY, 0) - 0.1 * Math.max(F.gazeY, 0) + eyeLink);
    F.browY = clamp(F.browY + ex.browY + browLink, -1.2, 1.2);
    F.browAngle = clamp(F.browAngle + ex.browAngle, -1.2, 1.2);
    F.browShow = clamp(F.browShow + ex.browShow, 0, 1);
    F.browYR = clamp(ex.browYR || 0, -1.2, 1.2); F.browYL = clamp(ex.browYL || 0, -1.2, 1.2);
    F.browAngleR = clamp(ex.browAngleR || 0, -1.2, 1.2); F.browAngleL = clamp(ex.browAngleL || 0, -1.2, 1.2);
    F.browIn = clamp(ex.browIn || 0, -0.6, 1.2);
    F.eyeTilt = clamp(F.eyeTilt + ex.eyeTilt, -1, 1); F.eyeJito = clamp(F.eyeJito + ex.eyeJito, 0, 1); F.eyeShut = clamp(F.eyeShut + ex.eyeShut, 0, 1);
    F.irisSize = clamp(F.irisSize + ex.irisSize, -1, 1); F.cheek = clamp(F.cheek + ex.cheek, 0, 1); F.browForm = clamp(F.browForm + ex.browForm, -1.2, 1.2);
    F.mouthOpen = clamp(F.mouthOpen + ex.mouthOpen * (ST.micOn ? 0.3 : 1), 0, 1);
    F.mouthFormBase = F.mouthForm;   // 表情を足す前の口の形（口の幅・大きさ・位置は、こちらで決める）
    F.mouthForm = clamp(F.mouthForm + ex.mouthForm, -1.2, 1.2);   // 表情の切り替わりで、少しだけ行きすぎる
    F.mouthWidth = F.mouthWidth * ex.mouthWidth;
    F.mouthWave = clamp(F.mouthWave + ex.mouthWave, 0, 1);
    F.mouthTongue = clamp(F.mouthTongue + ex.mouthTongue, 0, 1);

    // --- 体と頭の姿勢 ---
    // 呼吸: 吸うのは速く、吐くのはゆっくり（tune.bodyMove。0 で前と同じ、同じ速さの行き来）
    const bm = tune.bodyMove * USER.body, bm1 = Math.min(bm, 1), bp = time * 0.0018;
    const breath = ST.idle ? Math.sin(bp + 0.45 * bm1 * Math.sin(bp)) : 0;
    body.breath = (breath * 0.5 + 0.5) * (1 + 0.25 * bm1) * USER.body;
    body.sh = ST.idle ? (breath * 0.5 + 0.5) * 3.2 * bm : 0;
    body.hb = ST.idle ? Math.sin(bp - 0.5 * bm1 + 0.45 * bm1 * Math.sin(bp - 0.5 * bm1)) * USER.body : 0;   // 頭は、体より少し遅れて上下する
    // 体は、頭の動きに少し遅れてついてくる（ばね。少し行きすぎてから落ち着く）
    const swayT = F.bodyX * 46 + F.yaw * 0.55 + (ST.idle ? Math.sin(time * 0.0007) * 4 * USER.body : 0), rollT = F.roll * DEG * 0.12 + F.bodyX * 0.02;
    const twT = Math.sin((F.yaw / 30) * tune.yawMax * DEG) * 0.1 * bm;
    if (body.sx === null || bm <= 0) { body.sx = swayT; body.rx = rollT; body.tw = twT; body.sv = body.rv = body.tv = 0; }
    else if (dt > 1e-5) {
      const om = TAU * 1.5, d = 0.62, nS = Math.max(1, Math.ceil(dt / 0.008)), hS = dt / nS;
      for (let i = 0; i < nS; i++) {
        body.sv += (om * om * (swayT - body.sx) - 2 * d * om * body.sv) * hS; body.sx += body.sv * hS;
        body.rv += (om * om * (rollT - body.rx) - 2 * d * om * body.rv) * hS; body.rx += body.rv * hS;
        body.tv += (om * om * (twT - body.tw) - 2 * d * om * body.tv) * hS; body.tw += body.tv * hS;
      }
    }
    body.sway = lerp(swayT, body.sx, bm1);
    if (tune.legSway > 0 && BODY_BOTTOM < BODY_FEET) {
      // 腰のゆれ: マウス・顔の向きについていき、待機中は、ゆっくり左右へ（約 4.5 秒で 1 往復）。少し行きすぎてから戻るばね
      const hipT = tune.legSway * HIP_STATIC * (F.bodyX * 34 + Math.sin((F.yaw / 30) * tune.yawMax * DEG) * 70 + (ST.idle ? Math.sin(time * 0.0014) * 16 * USER.body : 0));
      if (dt > 1e-5 && dt < 0.5) {
        const om = TAU * 1.1, d = 0.45, nS = Math.max(1, Math.ceil(dt / 0.008)), hS = dt / nS;
        for (let i = 0; i < nS; i++) { body.hv += (om * om * (hipT - body.hip) - 2 * d * om * body.hv) * hS; body.hip += body.hv * hS; }
      } else { body.hip = hipT; body.hv = 0; }
    } else { body.hip = 0; body.hv = 0; }
    if (BODY_Y && BODY_BOTTOM < BODY_FEET) {
      // 体の上下（model.bodyY。書かなければ動かさない）: 上を向くと浮き、下を向くと沈む（沈むほうを多めに）。左右へ振ると、途中で少し沈む（U 字）。
      // 待機中は、呼吸に合わせて、ふわっと上下する。少し行きすぎてから止まるばね（f・d）
      // pitchScale（既定 25）: 上下の向きが、この角度で、up・down のいっぱいになる。lrRef（既定 260）: 腰の横の速さが、この値で lrDip のいっぱいになる。
      // shakeDip（既定 0）: 頭を左右に振る速さで沈む。nodKick（既定 0）: うなずく（頭を下へ振る）速さで沈み、上へ振ると浮く（こくん → ふわん）
      const pN = clamp(F.pitch / (BODY_Y.pitchScale || 25), -1, 1), pY = pN >= 0 ? -pN * (BODY_Y.up || 0) : -pN * (BODY_Y.down || 0);
      const yv = body.lyaw === undefined || dt <= 1e-5 ? 0 : (F.yaw - body.lyaw) / dt, pv = body.lpitch === undefined || dt <= 1e-5 ? 0 : (F.pitch - body.lpitch) / dt;
      body.lyaw = F.yaw; body.lpitch = F.pitch;
      const dip = (BODY_Y.lrDip || 0) * Math.min(1, Math.abs(body.hv || 0) / (BODY_Y.lrRef || 260)), brY = ST.idle ? -(body.breath - 0.5) * (BODY_Y.breath || 0) * 2 : 0;
      const shake = BODY_Y.shakeDip ? BODY_Y.shakeDip * Math.min(1, Math.abs(yv) / 70) : 0, nod = BODY_Y.nodKick ? BODY_Y.nodKick * clamp(-pv / 70, -1, 1.3) : 0;
      const byT = (pY + Math.max(dip, shake) + nod + brY) * USER.body;
      if (dt > 1e-5 && dt < 0.5) {
        const om = TAU * (BODY_Y.f || 1.65), d = typeof BODY_Y.d === 'number' ? BODY_Y.d : 0.62, nS = Math.max(1, Math.ceil(dt / 0.008)), hS = dt / nS;
        for (let i = 0; i < nS; i++) { body.byv += (om * om * (byT - body.by) - 2 * d * om * body.byv) * hS; body.by += body.byv * hS; }
      } else { body.by = byT; body.byv = 0; }
    }
    body.roll = lerp(rollT, body.rx, bm1);
    const yaw = (F.yaw / 30) * tune.yawMax * DEG, pitch = (F.pitch / 25) * (F.pitch > 0 ? tune.upMax : tune.downMax) * DEG,
      roll = (F.roll / 25) * tune.rollMax * DEG + body.roll;
    pose.sinY = Math.sin(yaw); pose.cosY = Math.cos(yaw);
    pose.sinP = Math.sin(pitch); pose.cosP = Math.cos(pitch);
    ST.tiltT = tune.headTilt * TILT_K * pose.sinP * pose.sinY;   // 斜めのときの、顔の中心線の傾き（surfMap・rotMap・makeGroup が使う）
    pose.sr = Math.sin(roll); pose.cr = Math.cos(roll);
    pose.down = clamp((-F.pitch / 25) * tune.downMax / 31, 0, 1);
    bodyT(PIV[0], PIV[1], tmp);
    pose.ox = tmp[0] - PIV[0];
    pose.oy = tmp[1] - PIV[1] + (ST.idle ? body.hb * 1.5 : 0);

    stepSway(dt, time);
    stepHands(dt, time);
    if (ST.skipDraw) return;
    // 下まぶたは、口角が上がる・口が大きく開くと、ほおに押されて少し上がる
    eyes.R.lift = eyes.L.lift = tune.link * (0.03 * clamp(F.mouthForm, 0, 1) + 0.022 * clamp(F.mouthOpen, 0, 1));
    eyes.R.update(F.eyeR, F.eyeSmile * smileSide.R, F.gazeX, F.gazeY);
    eyes.L.update(F.eyeL, F.eyeSmile * smileSide.L, F.gazeX, F.gazeY);
    brows.R.update(); brows.L.update(); nose.update(); pin.update(); cheeks[0].update(); cheeks[1].update();
    const o = [0, 0];
    for (const p of parts) {
      if (!isLayerActive(p.L.name) || is2DArmHidden(p.L.name)) continue;
      const m = p.mesh, r = m.rest, d = m.pos;
      for (let k = 0; k < m.n; k++) { p.deform(r[k * 2], r[k * 2 + 1], o); d[k * 2] = o[0]; d[k * 2 + 1] = o[1]; }
      uploadPos(m);
    }
    mouth.group.update(); keyMouthStep(dt); keyMouth.update();   // キーの形の口

    // --- マスク（顔=R、右の白目=G、左の白目=B、口の中=A）---
    const aspect = view.width / view.height;
    gl.viewport(0, 0, view.width, view.height);
    gl.uniform4f(U.uView, VIEW.cx, VIEW.cy, 1 / (VIEW.half * aspect), 1 / VIEW.half);
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, maskFbo);
    gl.colorMask(true, true, true, true);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform1i(U.uMode, 2);
    gl.blendFunc(gl.ONE, gl.ONE);
    gl.blendEquation(gl.MAX);
    gl.colorMask(true, false, false, false); drawRaw(pFace.mesh, pFace.tex, 1, pFace.sc);
    gl.colorMask(false, true, false, false); drawRaw(pWhiteR.mesh, pWhiteR.tex, pWhiteR.alpha(), pWhiteR.sc);
    gl.colorMask(false, false, true, false); drawRaw(pWhiteL.mesh, pWhiteL.tex, pWhiteL.alpha(), pWhiteL.sc);
    if (keyMouth && keyMouth.has3d && keyMouth.openAmt > 0.005) {
      gl.colorMask(false, false, false, true);
      keyMouth.drawMask();
    }
    gl.colorMask(true, true, true, true);
    gl.blendEquation(gl.FUNC_ADD);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, maskTex);

    // --- 本描画 ---
    gl.clear(gl.COLOR_BUFFER_BIT);
    for (const d of draws) {
      if (d.hand3d) {
        drawHands3D(d.hand3d);
        // 3D 渲染合成后确保恢复 2D 视图与掩码绑定
        gl.uniform4f(U.uView, VIEW.cx, VIEW.cy, 1 / (VIEW.half * aspect), 1 / VIEW.half);
        gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, maskTex);
        continue;
      }
      if (d.mouth) {
        setBlend(false);
        if (keyMouth.has3d && keyMouth.openAmt > 0.005) {
          setMask(FACE, MOUTH);
          keyMouth.drawInterior();
        }
        makeLayer(keyMouth.draw, FACE, NONE);
        continue;
      }
      if (d.keyEye) {   // キーの形の目: 下まつげ・二重の線を重ねてから、まつげ（キーの絵を重みで足した 1 枚）を重ねる
        const ke = eyes[d.keyEye].ke, free = tune.lash > 0 ? NONE : FACE;
        if (d.over) { if (ST.showHair) makeLayer(() => ke.drawLash(0), free, NONE, d.over); continue; }
        // model.json の eyeLineClip: 下まつげ・目尻の線・二重の線（肌の上の線）は、顔の輪郭の内側だけに描く（書かなければ、まつげと同じ = 前と同じ）。
        // tune.lash で、上まつげを輪郭の外へ出すモデルでは、奥の目が輪郭をまたぐと、下まぶたの赤い線だけが、輪郭の外の髪の上に浮いて見える
        setBlend(false); setMask(model.eyeLineClip ? FACE : free, NONE); ke.drawUnder();
        if (Array.isArray(model.lidShadow)) makeLayer(() => ke.drawLash(model.lidShadow[0]), d.keyEye === 'R' ? EYE_R : EYE_L, FACE, model.lidShadow[1]);   // 上まぶたの影（白目と瞳の上だけ）
        makeLayer(() => ke.drawLash(0), free, NONE);
        continue;
      }
      const p = d.p, L = p.L;
      if (!isLayerActive(L.name) || is2DArmHidden(L.name)) continue;
      if (!ST.showHair && /^(結び髪|後ろ髪|頭\/前髪|頭\/帽子|頭\/ピン留め|頭\/顔\/輪郭\/前髪影)/.test(L.path)) continue;
      const a = (d.alpha ? d.alpha() : p.alpha() * (L.hidden && !p.diff ? 0 : 1)) * L.opacity;
      if (a <= 0.003) continue;
      setBlend(L.blend === 'multiply');
      setMask(p.lashFree && tune.lash > 0 ? NONE : p.sel1, p.sel2);   // まつげは、顔の輪郭の外へ出てよい（白目と瞳は、顔の中だけ）
      if (d.tint) gl.uniform3fv(U.uTint, d.tint);
      if (p.fadeArc || p.fadeEar) {
        gl.uniform4fv(U.uFadeMap, p.fadeMap);
        if (p.fadeArc) gl.uniform4fv(U.uFadeArc, p.fadeArc());
        if (p.fadeEar) gl.uniform4fv(U.uFadeEar, p.fadeEar());
      }
      drawRaw(p.mesh, p.tex, a, p.sc);
      if (p.fadeArc) gl.uniform4f(U.uFadeArc, 0, 0, 0.25, 0);
      if (p.fadeEar) gl.uniform4f(U.uFadeEar, 0, 0.7, 0.1, 0);
      if (d.tint) gl.uniform3f(U.uTint, 1, 1, 1);
    }
    // WebGL 全屏自动滚动水印（在角色帧末尾直接合成到画布）
    if (watermark) watermark.draw(time, view.width, view.height);
  }
  return { F, render };
}
