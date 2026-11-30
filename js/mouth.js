// 口（ベクターの口: 唇の線・口の中・歯・舌）。avatar.js から分けた（Unlimited のリファクタリングの段階 1。中身は変えていない）。
// env: avatar.js の値と関数（FACE・FIT_Z・MOUTH・MOUTH_LEAD_FIT・MOUTH_ROUND・NONE・R0・WHITE・byName・clamp・drawRaw・gl・lerp・makeGroup・makeTexture・model・q・setMask・sstep・stripMesh・uploadAll）、そのときの値（getter）: F・lipNow
export function setupMouth(env) {
  const { FACE, FIT_Z, MOUTH, MOUTH_LEAD_FIT, MOUTH_ROUND, NONE, R0, WHITE, byName, clamp, drawRaw, gl, lerp, makeGroup, makeTexture, model, q, setMask, sstep, stripMesh, uploadAll } = env;
  // ---- 口 --------------------------------------------------------------------
  const mouth = (() => {
    const c = model.curves.mouth, lineL = byName['下唇線'], lipL = byName['リップ'], inL = byName['口内'], tongueL = byName['舌'];
    const cx = (c.xa + c.xb) / 2, hw0 = (c.xb - c.xa) / 2, n = c.Y.length;
    const yc0 = (c.Y[0] + c.Y[n - 1]) / 2;
    const restY = (x) => { const f = clamp(x - c.xa, 0, n - 1), i = Math.min(Math.floor(f), n - 2); return lerp(c.Y[i], c.Y[i + 1], f - i); };
    const sag0 = (u) => restY(cx + u * hw0) - yc0;      // 元絵の口の線のたるみ
    const restLow = Math.max(...c.Y);
    // ベクターの口用: たるみを左右対称にならして、中央の小さな折れを消す
    const sagC = (u) => sag0(clamp(u, -1, 1));
    const sagS = (u) => (sagC(u - 0.2) + sagC(u) + sagC(u + 0.2) + sagC(-u - 0.2) + sagC(-u) + sagC(-u + 0.2)) / 6;
    const group = makeGroup(cx, yc0, 0.92 * R0, 0, 0, { lead: 0.2, leadFit: MOUTH_LEAD_FIT, asym: 1.0, aw: hw0 * 0.5, fit: [FIT_Z, FIT_Z], round: MOUTH_ROUND, mouthPitch: hw0 });
    const QN = 12;                                      // 口の絵（1 枚の四角）を横に分ける数。横向きで左右を別々に伸び縮みさせるので、細かく分ける
    const N = 44, HT = 9;                               // 線の分割数、線画像の半分の太さ
    const up = new Float32Array((N + 1) * 2), lo = new Float32Array((N + 1) * 2);
    const m = {
      group, fill: stripMesh((N + 1) * 2), lineU: stripMesh((N + 1) * 2), lineD: stripMesh((N + 1) * 2),
      inside: stripMesh(4), tongue: stripMesh(4), lip: stripMesh(2 * (QN + 1)),
      tex: { line: makeTexture(lineL.img), lip: makeTexture(lipL.img), inside: makeTexture(inL.img), tongue: makeTexture(tongueL.img) },
      open: 0,
    };
    // ベクターの口（model.json の mouthVector があるとき）。毎フレーム、口の形を 2D キャンバスに曲線で描いて 1 枚の絵として貼る。
    // 画像を引き伸ばさないので、開閉してもふちがなめらか
    const vec = model.mouthVector || null;
    let vcv = null, vctx = null, vsc = 1, vx0 = 0, vy0 = 0, vx1 = 0, vy1 = 0;
    if (vec) {
      vx0 = cx - hw0 * 2.0; vx1 = cx + hw0 * 2.0; vy0 = yc0 - hw0 * 1.0; vy1 = yc0 + hw0 * (vec.style === 2 ? 2.4 : 1.8);
      const vw = vec.style === 2 ? 896 : 640;
      vsc = vw / (vx1 - vx0);
      vcv = document.createElement('canvas'); vcv.width = vw; vcv.height = Math.ceil((vy1 - vy0) * vsc);
      vctx = vcv.getContext('2d');
      m.vecQ = stripMesh(2 * (QN + 1));
      m.tex.vec = makeTexture(vcv);
    }
    // 点列をなめらかな曲線でつなぐ（中点を通る 2 次ベジェ）
    function smoothPath(ctx, pts, n, move) {
      const X = (i) => (pts[i * 2] - vx0) * vsc, Y = (i) => (pts[i * 2 + 1] - vy0) * vsc;
      if (move) ctx.moveTo(X(0), Y(0)); else ctx.lineTo(X(0), Y(0));
      for (let i = 1; i < n; i++) ctx.quadraticCurveTo(X(i), Y(i), (X(i) + X(i + 1)) / 2, (Y(i) + Y(i + 1)) / 2);
      ctx.lineTo(X(n), Y(n));
    }
    // 太さが両端で細くなる線（描いた線のような入り抜き）を、塗りつぶした形として描く
    function taperLine(ctx, pts, w0, color, alpha) {
      if (alpha <= 0.01) return;
      const L = [], Rr = [];
      for (let i = 0; i <= N; i++) {
        const a = Math.max(i - 1, 0), b = Math.min(i + 1, N);
        let tx = pts[b * 2] - pts[a * 2], ty = pts[b * 2 + 1] - pts[a * 2 + 1];
        const l = Math.hypot(tx, ty) || 1; tx /= l; ty /= l;
        const u = -1 + (2 * i) / N, w = w0 * (0.18 + 0.82 * Math.pow(Math.max(0, 1 - u * u), 0.45)) / 2;
        L.push(pts[i * 2] - ty * w, pts[i * 2 + 1] + tx * w); Rr.push(pts[i * 2] + ty * w, pts[i * 2 + 1] - tx * w);
      }
      const rev = []; for (let i = N; i >= 0; i--) rev.push(Rr[i * 2], Rr[i * 2 + 1]);
      ctx.beginPath(); smoothPath(ctx, L, N, true); smoothPath(ctx, rev, N, false); ctx.closePath();
      ctx.globalAlpha = alpha; ctx.fillStyle = color; ctx.fill(); ctx.globalAlpha = 1;
    }
    function drawVector(O, hw, Hm, lowMax, upMin) {
      const ctx = vctx, X = (x) => (x - vx0) * vsc, Y = (y) => (y - vy0) * vsc;
      ctx.clearRect(0, 0, vcv.width, vcv.height);
      const lw = (vec.lineWidth ?? 5) * (1 + 0.25 * sstep(0, 0.4, O));
      if (O > 0.015) {
        const rev = []; for (let i = N; i >= 0; i--) rev.push(lo[i * 2], lo[i * 2 + 1]);
        ctx.save();
        ctx.beginPath(); smoothPath(ctx, up, N, true); smoothPath(ctx, rev, N, false); ctx.closePath();
        const g = ctx.createLinearGradient(0, Y(upMin), 0, Y(lowMax));
        g.addColorStop(0, vec.inside[0]); g.addColorStop(1, vec.inside[1]);
        ctx.fillStyle = g; ctx.fill();
        ctx.clip();
        // 舌: 下からせり上がる丸い形
        const tr = O * Hm * 0.5, tcy = lowMax + tr * 0.25;
        ctx.beginPath(); ctx.ellipse(X(cx), Y(tcy), hw * 0.66 * vsc, Math.max(1, tr) * vsc, 0, 0, Math.PI * 2);
        ctx.fillStyle = vec.tongue; ctx.globalAlpha = sstep(0.12, 0.4, O); ctx.fill(); ctx.globalAlpha = 1;
        // 上の歯: 上の線に沿った白い帯
        const th = Math.min(O * Hm * 0.24, (vec.teethMax ?? 13));
        if (th > 0.6) {
          const band = []; for (let i = N; i >= 0; i--) { const u = -1 + (2 * i) / N; band.push(up[i * 2], up[i * 2 + 1] + th * (0.55 + 0.45 * (1 - u * u))); }
          ctx.beginPath(); smoothPath(ctx, up, N, true); smoothPath(ctx, band, N, false); ctx.closePath();
          ctx.fillStyle = vec.teeth; ctx.fill();
        }
        ctx.restore();
        taperLine(ctx, up, lw, vec.line, sstep(0.02, 0.12, O));
      }
      taperLine(ctx, lo, lw, vec.line, 1);
      gl.bindTexture(gl.TEXTURE_2D, m.tex.vec);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, vcv);
      gl.generateMipmap(gl.TEXTURE_2D);
      quad(m.vecQ, vx0, vy0, vx1, vy1);
    }
    // ---- 口の形 2（mouthVector.style = 2）--------------------------------------
    // 描き方:
    //   ・口角は丸い（上の線が口角を回り込んで、下へ行くほど細くなる）。線は黒でなく、濃いローズ色
    //   ・開いた形は、上がほぼ平らで下がすぼまる「盾」形。すぼめると丸く、笑うと上が弓なり、への字だと山形
    //   ・口の中は、上に暗い帯、下に大きな舌（明るい色から濃い色へのグラデーション）。上の歯は、上の線の下の白いレンズ形
    //   ・歯を見せる口（い・え）は、上下の歯で口の中をふさぐ
    //   ・閉じた線は、端が少し太く丸い。波（ω）を足せる
    const V2 = !!(vec && vec.style === 2);
    const hex = (h) => { const v = parseInt(h.slice(1), 16); return [(v >> 16) & 255, (v >> 8) & 255, v & 255]; };
    const mix = (a, b, t) => { const A = hex(a), B = hex(b); return 'rgb(' + A.map((v, i) => Math.round(v + (B[i] - v) * t)).join(',') + ')'; };
    const v2 = { O: 0, Hc: 0, hw: 0, yTop: 0, yBot: 0, Rd: 0, Tt: 0, closed: 1 };
    function shape2() {
      const O = clamp(env.F.mouthOpen, 0, 1), form = env.F.mouthForm, Fp = Math.max(form, 0), Fn = Math.max(-form, 0), Wd = env.F.mouthWidth;
      const Rd = clamp(env.F.mouthRound, 0, 1), Tt = clamp(env.F.mouthTeeth, 0, 1), Wv = clamp(env.F.mouthWave, 0, 1);
      const Tp = clamp(env.F.mouthTop, -1, 1), Pt = clamp(env.F.mouthPoint, 0, 1);
      // 表情のぶんの口の形は、口角の上がり下がりだけに効かせる。幅・開きの大きさ・まん中の高さは、表情を足す前の形（fb）で決める
      const fb = env.F.mouthFormBase ?? form, Bp = Math.max(fb, 0), Bn = Math.max(-fb, 0), kfB = fb >= 0 ? 1 + 0.6 * Bp : 1 - 1.9 * Bn;
      const hw = hw0 * Wd * (1 + 0.14 * Bp - 0.08 * Bn);
      const Hc = O * hw0 * (vec.openMax ?? 1.45) * (1 - 0.25 * Bn) * (0.75 + 0.25 * Math.min(Wd, 1.1) + 0.2 * Rd);   // 中央の開き
      const yk = yc0 - 6 * Fp + 7 * Fn - 0.06 * Hc;                           // 口角の高さ
      const kf = form >= 0 ? 1 + 0.6 * Fp : 1 - 1.9 * Fn;                     // 閉じた線のたるみ（マイナスでへの字）
      const q = lerp(4.5, 2, Rd), aUp = Hc * (0.08 + 0.3 * Rd + 0.3 * Fn + 0.3 * Math.max(Tp, 0)), aSm = Hc * (0.16 * Fp + 0.25 * Math.max(-Tp, 0));
      const pw = lerp(lerp(lerp(lerp(2.1, 2.6, Fp), 3, Fn), 2, Rd), 1.35, Pt), pe = lerp(lerp(0.58, 0.5, Rd), 0.8, Pt);
      const cr = Math.max(Rd, Tt, vec.cornerRound ?? 0.12);                   // 口角の丸さ（すぼめた口・歯を見せる口は丸い。ほかは、とがる）
      const closed = 1 - sstep(0, 0.22, O);
      let lowMax = -1e9, upMin = 1e9;
      for (let i = 0; i <= N; i++) {
        const u = -Math.cos((Math.PI * i) / N), au = Math.abs(u);            // 口角の近くを細かく取る
        const cs = 1 - Math.sqrt(Math.max(0, 1 - Math.pow(au, q)));          // 中央 0 → 口角 1（口角で縦に立つ）
        const wave = -Wv * hw * 0.11 * (Math.cos(2 * Math.PI * u) - 0.25) * (1 - u * u) * closed;
        const rc = Hc * 0.13 * cr * (1 - Math.sqrt(Math.max(0, 1 - Math.pow(au, 9))));   // 口角のすぐ手前で下へ回り込ませる（開いた口の口角を丸くする）
        const yu = yk + sagS(u) * kf * (1 - 0.85 * sstep(0, 0.5, O)) * (1 - 0.85 * Rd * sstep(0, 0.2, O)) + wave - aUp * (1 - cs) + aSm * (1 - 0.8 * Rd) * (1 - u * u) + rc;
        const yl = yu + Hc * Math.pow(Math.max(0, 1 - Math.pow(au, pw)), pe);
        up[i * 2] = lo[i * 2] = cx + u * hw;
        up[i * 2 + 1] = yu; lo[i * 2 + 1] = yl;
        lowMax = Math.max(lowMax, yl); upMin = Math.min(upMin, yu);
      }
      const mid = N >> 1;
      // 上下の位置: 開いた口は、閉じた線の高さを基準に、開きの mouthLift ぶんだけ上へ、残りは下へ広がる
      // （前は口角の高さが基準で、上の線が山なりの口（「お」など）は、上へだけ広がって見えた）
      const restC = yc0 + sagS(0) * kfB, wOpen = sstep(0, 0.25, O);
      // 閉じた口: 線のまん中の高さを、表情を足す前と同じにする（口角だけが上下する）
      const keep = (yc0 - 6 * Bp + 7 * Bn + sagS(0) * kfB) - (yc0 - 6 * Fp + 7 * Fn + sagS(0) * kf);
      const dyAll = ((restC - clamp(env.F.mouthLift, 0, 1) * Hc) - up[mid * 2 + 1]) * wOpen + keep * (1 - wOpen) + env.F.mouthY * hw0 * 0.5;
      for (let i = 0; i <= N; i++) { up[i * 2 + 1] += dyAll; lo[i * 2 + 1] += dyAll; }
      lowMax += dyAll; upMin += dyAll;
      Object.assign(v2, { O, Hc, hw, yTop: up[mid * 2 + 1], yBot: lo[mid * 2 + 1], Rd, Tt, closed, lowMax, upMin });
    }
    // 太さを場所ごとに決められる線。wf(u) は太さ（u は -1〜1）
    function varLine(ctx, pts, wf, color, alpha) {
      if (alpha <= 0.01) return;
      const L = [], Rr = [];
      for (let i = 0; i <= N; i++) {
        const a = Math.max(i - 1, 0), b = Math.min(i + 1, N);
        let tx = pts[b * 2] - pts[a * 2], ty = pts[b * 2 + 1] - pts[a * 2 + 1];
        const l = Math.hypot(tx, ty) || 1; tx /= l; ty /= l;
        const w = wf(-Math.cos((Math.PI * i) / N)) / 2;
        L.push(pts[i * 2] - ty * w, pts[i * 2 + 1] + tx * w); Rr.push(pts[i * 2] + ty * w, pts[i * 2 + 1] - tx * w);
      }
      const rev = []; for (let i = N; i >= 0; i--) rev.push(Rr[i * 2], Rr[i * 2 + 1]);
      ctx.beginPath(); smoothPath(ctx, L, N, true); smoothPath(ctx, rev, N, false); ctx.closePath();
      ctx.globalAlpha = alpha; ctx.fillStyle = color; ctx.fill(); ctx.globalAlpha = 1;
    }
    // ---- 口の差分シート（口コマ1〜9: 閉じ・あ・い・う・え・お・小さく開いた口・笑っている口・への字）があるモデルは、
    // 式で描く口の代わりに、描かれた口の絵を切り替えて見せる（アニメの口パクと同じ。キャラごとの口の形になる）。
    // 絵は、ベクターの口と同じキャンバスへ描くので、顔の向きの変形・顔の輪郭での切り抜きは、今までと同じ
    const sheetL = {}; for (let k = 1; k <= 9; k++) { const L = byName['口コマ' + k]; if (L && L.img) sheetL[k] = L; }
    const hasSheet = !!(vec && sheetL[1] && sheetL[2]);
    const sheetW = new Float32Array(10);
    const SHEET_NOM = { 2: 0.6, 3: 0.26, 4: 0.4, 5: 0.45, 6: 0.62, 7: 0.28, 8: 0.92 };   // その絵が、いちばん合う開き
    function drawSheet() {
      const ctx = vctx, X = (x) => (x - vx0) * vsc, Y = (y) => (y - vy0) * vsc;
      ctx.clearRect(0, 0, vcv.width, vcv.height);
      const O = clamp(env.F.mouthOpen, 0, 1), form = env.F.mouthForm, Rd = clamp(env.F.mouthRound, 0, 1), Tt = clamp(env.F.mouthTeeth, 0, 1);
      const v = (typeof env.lipNow !== 'undefined' && env.lipNow.top) || '';   // 口パクで、いま いちばん強い母音
      let k;
      if (O < 0.07) k = form < -0.3 ? 9 : 1;
      else if (v === 'i' || (!v && Tt > 0.55 && O < 0.45)) k = 3;
      else if (v === 'u' || (!v && Rd > 0.6 && O < 0.5)) k = 4;
      else if (v === 'o' || (!v && Rd > 0.6)) k = 6;
      else if (v === 'e') k = O < 0.22 ? 7 : 5;
      else k = O < 0.3 ? 7 : O < 0.84 ? 2 : 8;
      if (!sheetL[k]) k = O < 0.07 ? 1 : 2;
      let k1 = 0, k2 = 0;
      for (let i = 1; i <= 9; i++) {
        sheetW[i] += ((i === k ? 1 : 0) - sheetW[i]) * 0.5;         // 1〜2 コマで切り替える
        if (!k1 || sheetW[i] > sheetW[k1]) { k2 = k1; k1 = i; } else if (!k2 || sheetW[i] > sheetW[k2]) k2 = i;
      }
      const put = (i, a) => {
        const L = sheetL[i]; if (!L || a < 0.03) return;
        // 開きに合わせて、上のふちを動かさずに、縦に少しだけ伸び縮みさせる（絵と絵のあいだを、なめらかにつなぐ）
        const nom = SHEET_NOM[i], sy = nom ? clamp(lerp(1, O / nom, 0.45), 0.82, 1.15) : 1;
        ctx.globalAlpha = Math.min(1, a);
        ctx.drawImage(L.img, X(L.x), Y(L.y), L.w * vsc, L.h * vsc * sy);
      };
      put(k1, 1);
      if (k2 && k2 !== k1) put(k2, sheetW[k2] / Math.max(sheetW[k1], 1e-3));
      ctx.globalAlpha = 1;
      gl.bindTexture(gl.TEXTURE_2D, m.tex.vec);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, vcv);
      gl.generateMipmap(gl.TEXTURE_2D);
      quad(m.vecQ, vx0, vy0, vx1, vy1);
    }
    function drawVector2() {
      if (hasSheet) return drawSheet();
      const ctx = vctx, X = (x) => (x - vx0) * vsc, Y = (y) => (y - vy0) * vsc;
      const { O, Hc, hw, yTop, yBot, Rd, Tt, closed } = v2;
      ctx.clearRect(0, 0, vcv.width, vcv.height);
      const lw = (vec.lineWidth ?? 5) * (1 + 0.15 * sstep(0, 0.4, O));
      const openA = 1 - closed;
      const gl0 = vec.gloss ?? 0.6;
      if (gl0 > 0.01) {
        const gy = Y(v2.lowMax + lw * 0.5 + hw0 * 0.1), gr = hw0 * 0.62 * vsc, gx = X(cx);
        const gg = ctx.createRadialGradient(gx, gy, 0, gx, gy, gr);
        gg.addColorStop(0, vec.glossColor || 'rgba(255,150,165,0.42)'); gg.addColorStop(1, 'rgba(255,150,165,0)');
        ctx.save(); ctx.globalAlpha = gl0; ctx.translate(0, gy); ctx.scale(1, 0.55); ctx.translate(0, -gy);
        ctx.fillStyle = gg; ctx.fillRect(gx - gr, gy - gr, gr * 2, gr * 2); ctx.restore();
        ctx.globalAlpha = gl0; ctx.fillStyle = '#ffffff';
        ctx.beginPath(); ctx.ellipse(gx, Y(v2.lowMax + lw * 0.5 + hw0 * 0.11), hw0 * 0.075 * vsc, hw0 * 0.04 * vsc, 0, 0, Math.PI * 2); ctx.fill();
        ctx.globalAlpha = 1;
      }
      const tongueLight = vec.tongueLight || mix(vec.tongue, '#ffe3d2', 0.5), lowLine = vec.lowLine || mix(vec.line, vec.tongue, 0.35);
      if (O > 0.012) {
        const rev = []; for (let i = N; i >= 0; i--) rev.push(lo[i * 2], lo[i * 2 + 1]);
        ctx.save();
        ctx.beginPath(); smoothPath(ctx, up, N, true); smoothPath(ctx, rev, N, false); ctx.closePath();
        const g = ctx.createLinearGradient(0, Y(yTop), 0, Y(yBot));
        g.addColorStop(0, vec.inside[0]); g.addColorStop(1, vec.inside[1]);
        ctx.fillStyle = g; ctx.fill();
        ctx.clip();
        // 舌: 口の下側を大きく占める。小さく開いた口は、ほぼ全部が舌の色
        const band = Hc * lerp(0.2, 0.44, sstep(0.2, 0.7, O));
        const tTop = yTop + band, ry = Math.max(2, yBot - tTop) * 1.1, rx = hw * 1.04;
        const tg = ctx.createLinearGradient(0, Y(tTop), 0, Y(yBot));
        tg.addColorStop(0, tongueLight); tg.addColorStop(1, vec.tongue);
        ctx.beginPath(); ctx.ellipse(X(cx), Y(tTop + ry), rx * vsc, ry * vsc, 0, 0, Math.PI * 2);
        ctx.fillStyle = tg; ctx.fill();
        const hr = hw * 0.55 * vsc, hx = X(cx - hw * 0.12), hy = Y(tTop + (yBot - tTop) * 0.42);
        const hg = ctx.createRadialGradient(hx, hy, 0, hx, hy, hr);
        hg.addColorStop(0, 'rgba(255,255,255,0.20)'); hg.addColorStop(1, 'rgba(255,255,255,0)');
        ctx.fillStyle = hg; ctx.fillRect(hx - hr, hy - hr, hr * 2, hr * 2);
        // 上の歯: 上の線のすぐ下の、白いレンズ形
        // 下の歯（両わきの小さな白）: 大きく開いた、すぼめていない口だけ
        const sa = sstep(0.5, 0.75, O) * (1 - Rd) * (1 - Tt) * sstep(0.85, 1.0, hw / hw0);
        if (sa > 0.01) {
          ctx.globalAlpha = sa; ctx.fillStyle = vec.teeth;
          for (const sg of [-1, 1]) { ctx.beginPath(); ctx.ellipse(X(cx + sg * hw * 0.66), Y(tTop + (yBot - tTop) * 0.2), hw * 0.055 * vsc, hw * 0.085 * vsc, sg * 0.5, 0, Math.PI * 2); ctx.fill(); }
          ctx.globalAlpha = 1;
        }
        // 上の歯: 上の線に沿った、白い三日月
        const ta = sstep(0.16, 0.4, O) * (1 - Tt);
        if (ta > 0.01) {
          const th = Math.min(Hc * 0.15, vec.teethMax ?? 16), cres = [];
          for (let i = N; i >= 0; i--) { const u = -Math.cos((Math.PI * i) / N); cres.push(up[i * 2], up[i * 2 + 1] + th * Math.pow(Math.max(0, 1 - Math.pow(u / 0.86, 2)), 0.7)); }
          ctx.globalAlpha = ta; ctx.fillStyle = vec.teeth;
          ctx.beginPath(); smoothPath(ctx, up, N, true); smoothPath(ctx, cres, N, false); ctx.closePath(); ctx.fill();
          ctx.globalAlpha = 1;
        }
        // 八重歯: 上の線から下がる、小さな三角（画面右側）。口を開けたときだけ見える
        const Fg = clamp(env.F.mouthFang, 0, 1) * sstep(0.1, 0.3, O) * (1 - Tt);
        if (Fg > 0.02) {
          const yUp = (u) => { const f = clamp((N * Math.acos(clamp(-u, -1, 1))) / Math.PI, 0, N - 1e-6), i = Math.floor(f); return lerp(up[i * 2 + 1], up[i * 2 + 3], f - i); };
          const u0 = 0.36, u1 = 0.64, fh = Math.min(Hc * 0.46, hw * 0.34);
          ctx.globalAlpha = Fg; ctx.fillStyle = vec.teeth;
          ctx.beginPath();
          ctx.moveTo(X(cx + u0 * hw), Y(yUp(u0) - 1));
          ctx.lineTo(X(cx + u1 * hw), Y(yUp(u1) - 1));
          ctx.quadraticCurveTo(X(cx + (u0 * 0.35 + u1 * 0.65) * hw), Y(yUp(0.5) + fh * 0.55), X(cx + (u0 * 0.55 + u1 * 0.45) * hw), Y(yUp(0.5) + fh));
          ctx.quadraticCurveTo(X(cx + (u0 * 0.8 + u1 * 0.2) * hw), Y(yUp(0.5) + fh * 0.45), X(cx + u0 * hw), Y(yUp(u0) - 1));
          ctx.closePath(); ctx.fill(); ctx.globalAlpha = 1;
        }
        // 歯を見せる口: 上下の歯で口の中をふさぐ
        if (Tt > 0.02) {
          const bu = [], bl = [];
          for (let i = N; i >= 0; i--) { const u = -Math.cos((Math.PI * i) / N), k = 0.75 + 0.25 * (1 - u * u); bu.push(up[i * 2], up[i * 2 + 1] + Tt * Hc * 0.56 * k); bl.push(lo[i * 2], lo[i * 2 + 1] - sstep(0.5, 0.9, Tt) * Hc * 0.5 * k); }
          ctx.fillStyle = vec.teeth;
          ctx.beginPath(); smoothPath(ctx, up, N, true); smoothPath(ctx, bu, N, false); ctx.closePath(); ctx.fill();
          ctx.beginPath(); smoothPath(ctx, lo, N, true); smoothPath(ctx, bl, N, false); ctx.closePath(); ctx.fill();
          // かみ合わせの線（薄く）
          const mid = []; for (let i = 0; i <= N; i++) mid.push(up[i * 2], up[i * 2 + 1] + Tt * Hc * 0.56 * (0.75 + 0.25 * (1 - Math.pow(Math.cos((Math.PI * i) / N), 2))));
          varLine(ctx, mid, () => lw * 0.3, mix(vec.line, vec.teeth, 0.55), sstep(0.5, 0.9, Tt) * 0.8);
        }
        ctx.restore();
        // 輪郭: 下の線は、口角で太く、下へ行くほど細く薄い。上の線は太いまま口角を回り込む
        const lowW = vec.lowWidth ?? 0.72;
        varLine(ctx, lo, (u) => lw * (lowW + (1 - lowW) * Math.pow(Math.abs(u), 2.2)), vec.line, openA);
        varLine(ctx, up, () => lw, vec.line, openA);
        // 口角: 上下の線の端を、丸でつなぐ（端が角ばって飛び出さないように）
        ctx.globalAlpha = openA; ctx.fillStyle = vec.line;
        for (const i of [0, N]) { ctx.beginPath(); ctx.arc(X(up[i * 2]), Y(up[i * 2 + 1]), lw * 0.5 * vsc, 0, Math.PI * 2); ctx.fill(); }
        ctx.globalAlpha = 1;
      }
      const Tg = clamp(env.F.mouthTongue, 0, 1) * closed;
      if (Tg > 0.02) {
        // 舌を出す: 閉じた線のまん中より少し画面右の下に、舌の先（半分の だ円）。線は上から重ねて描く
        const ut = 0.18, f = clamp((N * Math.acos(-ut)) / Math.PI, 0, N - 1e-6), it = Math.floor(f);
        const ty = lerp(lo[it * 2 + 1], lo[it * 2 + 3], f - it), tx = cx + ut * hw, rx = hw * 0.27, ry = hw * 0.36 * Tg;
        const tg2 = ctx.createLinearGradient(0, Y(ty), 0, Y(ty + ry));
        tg2.addColorStop(0, vec.tongue); tg2.addColorStop(1, tongueLight);
        ctx.globalAlpha = Math.min(1, Tg * 3);
        ctx.beginPath(); ctx.ellipse(X(tx), Y(ty), rx * vsc, ry * vsc, 0, 0, Math.PI); ctx.closePath();
        ctx.fillStyle = tg2; ctx.fill();
        ctx.lineWidth = lw * 0.7 * vsc; ctx.strokeStyle = lowLine; ctx.lineJoin = 'round';
        ctx.beginPath(); ctx.ellipse(X(tx), Y(ty), rx * vsc, ry * vsc, 0, 0, Math.PI); ctx.stroke();
        ctx.lineWidth = lw * 0.35 * vsc; ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(X(tx), Y(ty + ry * 0.2)); ctx.lineTo(X(tx), Y(ty + ry * 0.62)); ctx.stroke();
        ctx.globalAlpha = 1;
      }
      if (closed > 0.01) {
        // 閉じた線: 端が少し太く、丸く止まる
        varLine(ctx, lo, (u) => lw * (0.78 + 0.3 * Math.pow(Math.abs(u), 4)), vec.line, closed);
        ctx.globalAlpha = closed; ctx.fillStyle = vec.line;
        for (const i of [0, N]) { ctx.beginPath(); ctx.arc(X(lo[i * 2]), Y(lo[i * 2 + 1]), lw * (0.5 + 0.22 * (vec.cornerDot ?? 0.6)) * vsc, 0, Math.PI * 2); ctx.fill(); }
        ctx.globalAlpha = 1;
      }
      gl.bindTexture(gl.TEXTURE_2D, m.tex.vec);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, vcv);
      gl.generateMipmap(gl.TEXTURE_2D);
      quad(m.vecQ, vx0, vy0, vx1, vy1);
    }
    const out = [0, 0];
    function quad(mesh, x0, y0, x1, y1) {
      if (mesh.pos.length >= 4 * (QN + 1)) {   // 横に細かく分けた四角
        for (let i = 0; i <= QN; i++) for (let s = 0; s < 2; s++) {
          const k = i * 2 + s, u = i / QN;
          group.apply(lerp(x0, x1, u), s ? y1 : y0, out);
          mesh.pos[k * 2] = out[0]; mesh.pos[k * 2 + 1] = out[1];
          mesh.uv[k * 2] = u; mesh.uv[k * 2 + 1] = s;
        }
        for (let i = 0; i < QN; i++) { const a = i * 2; mesh.idx.set([a, a + 2, a + 1, a + 2, a + 3, a + 1], i * 6); }
        uploadAll(mesh, 2 * (QN + 1), QN * 6);
        return;
      }
      const P = [[x0, y0], [x1, y0], [x0, y1], [x1, y1]];
      for (let i = 0; i < 4; i++) {
        group.apply(P[i][0], P[i][1], out);
        mesh.pos[i * 2] = out[0]; mesh.pos[i * 2 + 1] = out[1];
        mesh.uv[i * 2] = i % 2; mesh.uv[i * 2 + 1] = i < 2 ? 0 : 1;
      }
      mesh.idx.set([0, 1, 2, 1, 3, 2]);
      uploadAll(mesh, 4, 6);
    }
    // 曲線 pts に沿って線の画像を貼る。開くほど画像の両端（細くなる部分）を使わない
    function line(mesh, pts, thick, trim) {
      for (let i = 0; i <= N; i++) {
        const a = Math.max(i - 1, 0), b = Math.min(i + 1, N);
        let tx = pts[b * 2] - pts[a * 2], ty = pts[b * 2 + 1] - pts[a * 2 + 1];
        const l = Math.hypot(tx, ty) || 1; tx /= l; ty /= l;
        const texX = lerp(c.xa, c.xb, lerp(trim, 1 - trim, i / N)), texY = restY(texX);
        for (let s = 0; s < 2; s++) {
          const d = (s ? 1 : -1) * HT, k = i * 2 + s;
          group.apply(pts[i * 2] - ty * d * thick, pts[i * 2 + 1] + tx * d * thick, out);
          mesh.pos[k * 2] = out[0]; mesh.pos[k * 2 + 1] = out[1];
          mesh.uv[k * 2] = (texX - lineL.x) / lineL.w; mesh.uv[k * 2 + 1] = (texY + d - lineL.y) / lineL.h;
        }
      }
      let ni = 0;
      for (let i = 0; i < N; i++) { const k = i * 2; mesh.idx.set([k, k + 1, k + 2, k + 1, k + 3, k + 2], ni); ni += 6; }
      uploadAll(mesh, (N + 1) * 2, ni);
    }
    m.update = () => {
      const O = env.F.mouthOpen, Fp = Math.max(env.F.mouthForm, 0), Fn = Math.max(-env.F.mouthForm, 0), Wd = env.F.mouthWidth;
      m.open = O;
      group.update();
      if (V2) {
        shape2();
        const f2 = m.fill;
        for (let i = 0; i <= N; i++) {
          group.apply(up[i * 2], up[i * 2 + 1], out); f2.pos[i * 4] = out[0]; f2.pos[i * 4 + 1] = out[1];
          group.apply(lo[i * 2], lo[i * 2 + 1], out); f2.pos[i * 4 + 2] = out[0]; f2.pos[i * 4 + 3] = out[1];
        }
        let n2 = 0;
        for (let i = 0; i < N; i++) { const k = i * 2; f2.idx.set([k, k + 1, k + 2, k + 1, k + 3, k + 2], n2); n2 += 6; }
        uploadAll(f2, (N + 1) * 2, n2);
        const sx2 = v2.hw / hw0, dy2 = v2.lowMax - restLow;
        quad(m.lip, cx + (lipL.x - cx) * sx2, lipL.y + dy2, cx + (lipL.x + lipL.w - cx) * sx2, lipL.y + lipL.h + dy2);
        drawVector2(); return;
      }
      const hw = hw0 * Wd * (1 + 0.14 * Fp + 0.12 * O * Fp - 0.1 * Fn);
      const yc = yc0 - 5 * Fp + 6 * Fn - 3 * O;                         // 口角の高さ
      const kf = env.F.mouthForm >= 0 ? 1 + 0.6 * Fp : 1 - 1.9 * Fn;        // 閉じた線のたるみ（マイナスでへの字）
      const Hm = 72 * (1 - 0.4 * Fn) * (0.7 + 0.3 * Math.min(Wd, 1.1)); // いちばん開いたときの高さ
      const narrow = clamp((1 - Wd) / 0.5, 0, 1);                       // すぼめた口（「お」「う」）
      const pw = lerp(lerp(2.3, 2.8, Fp), 2, narrow), pe = lerp(lerp(0.62, 0.55, Fp), 0.5, narrow);   // 笑うほど下側が丸い D 形になる
      let lowMax = -1e9, upMin = 1e9;
      for (let i = 0; i <= N; i++) {
        const u = -1 + (2 * i) / N, arch = 1 - u * u;
        const yu = yc + (vec ? sagS(u) : sag0(u)) * kf * (1 - 0.85 * O) - O * (2 + 14 * Fn + 34 * narrow) * arch;
        const yl = yu + O * Hm * Math.pow(Math.max(0, 1 - Math.pow(Math.abs(u), pw)), pe);
        up[i * 2] = lo[i * 2] = cx + u * hw;
        up[i * 2 + 1] = yu; lo[i * 2 + 1] = yl;
        lowMax = Math.max(lowMax, yl); upMin = Math.min(upMin, yu);
      }
      // 口の中のマスク（上下の線に挟まれた形）
      const f = m.fill;
      for (let i = 0; i <= N; i++) {
        group.apply(up[i * 2], up[i * 2 + 1], out); f.pos[i * 4] = out[0]; f.pos[i * 4 + 1] = out[1];
        group.apply(lo[i * 2], lo[i * 2 + 1], out); f.pos[i * 4 + 2] = out[0]; f.pos[i * 4 + 3] = out[1];
      }
      let ni = 0;
      for (let i = 0; i < N; i++) { const k = i * 2; f.idx.set([k, k + 1, k + 2, k + 1, k + 3, k + 2], ni); ni += 6; }
      uploadAll(f, (N + 1) * 2, ni);
      if (vec) {
        // ベクターの口でも、唇の塗り（リップ）があれば口と一緒に動かす（無いモデルは透明のダミーなので何も出ない）
        const sxv = hw / hw0, dyv = lowMax - restLow;
        quad(m.lip, cx + (lipL.x - cx) * sxv, lipL.y + dyv, cx + (lipL.x + lipL.w - cx) * sxv, lipL.y + lipL.h + dyv);
        drawVector(O, hw, Hm, lowMax, upMin); return;
      }
      quad(m.inside, cx - hw - 10, upMin - 10, cx + hw + 10, lowMax + 10);
      const tw = hw * 1.15, th = tw * 0.52, ttop = lowMax - Math.min(th * 0.8, O * Hm * 0.42);
      quad(m.tongue, cx - tw, ttop, cx + tw, ttop + th * 2 * 0.52);
      const sx = hw / hw0, dy = lowMax - restLow;
      quad(m.lip, cx + (lipL.x - cx) * sx, lipL.y + dy, cx + (lipL.x + lipL.w - cx) * sx, lipL.y + lipL.h + dy);
      const thick = 1 + 0.3 * sstep(0, 0.4, O), trim = 0.22 * sstep(0, 0.35, O);
      line(m.lineD, lo, thick, trim);
      line(m.lineU, up, thick, trim);
    };
    m.drawMask = () => { drawRaw(m.fill, WHITE, 1); };
    m.draw = () => {
      const O = m.open;
      if (vec) { setMask(FACE, NONE); drawRaw(m.lip, m.tex.lip, byName['リップ'].opacity * (1 - sstep(0, 0.35, O))); drawRaw(m.vecQ, m.tex.vec, 1); return; }
      if (O > 0.01) {
        setMask(MOUTH, FACE);
        drawRaw(m.inside, m.tex.inside, 1);
        drawRaw(m.tongue, m.tex.tongue, sstep(0.3, 0.65, O));
      }
      setMask(FACE, NONE);
      drawRaw(m.lip, m.tex.lip, byName['リップ'].opacity * (1 - sstep(0, 0.35, O)));
      drawRaw(m.lineD, m.tex.line, 1);
      drawRaw(m.lineU, m.tex.line, sstep(0.02, 0.12, O));
    };
    return m;
  })();
  return { mouth };
}
