// キーの形（model.json の keyEye・keyMouth）で、目と口を動かす。
// 差分シートの各コマを「キーの形」（絵 + 線）として持ち、キーとキーの間を、線の変形でつなぐ。絵は入れ替えない:
//   どのキーの絵も、「今の線」へ変形してから、重みを付けて重ねる（同じ線に乗っているので、重ねても二重にならない）。
// Live2D でモデラーが手で作るキーフォームを、画像生成のシートから作ったもの。
//
//   目: キーごとに、上まつげの帯の上のふち T・下のふち B・下まぶたの線 L（白目の列ごと）。絵は、まつげだけ（瞳と白目は別のパーツ）。
//       軸は 開き o（0〜1.2）・笑い s（0〜1）・傾き（−1 困り 〜 +1 にらみ）・ジト目・ぎゅっと閉じる。
//   口: キーごとに、外形の上の線 U・下の線 Lo と、左右の口角。重みは、表情と口パクが決める。
//
// 重ね方: キーの絵を、足して 1 になる重みで「加算」した 1 枚を作ってから、画面に重ねる（makeLayer）。2 枚を半透明で順に重ねると、
// 下の肌が透けて、切り替わりの途中でまつげが薄くなる。

export function setupKeyShapes(env) {
  const { gl, model, byName, eyes, makeTexture, makeMesh, drawRaw, clamp, lerp, sstep, WHITE, pose } = env;
  const out = [0, 0];

  // ---- 目 ----------------------------------------------------------------------
  const BASE = [['closed', 0], ['o20', 0.2], ['o50', 0.5], ['o70', 0.7], ['open', 1], ['wide', 1.2]];
  const ROWS = 8;   // 上の端 / T / T と B のまん中 / B / B〜L を 3 等分する 2 本 / L / 下の端
  function makeKeyEye(key) {
    const KE = model.keyEye && model.keyEye[key];
    if (!KE) return null;
    const e = eyes[key], n = e.n, xa = e.xa;
    const K = {};
    const mk = (nm, L, k, fAbove) => {
      const nx = Math.max(6, Math.ceil(L.w / 9)), nv = (nx + 1) * ROWS;
      const rest = new Float32Array(nv * 2), uv = new Float32Array(nv * 2), col = new Int16Array(nx + 1), idx = [];
      for (let i = 0; i <= nx; i++) {
        const x = L.x + (L.w * i) / nx, j = clamp(Math.round(x - xa), 0, n - 1);
        col[i] = j;
        const T = k.T[j], B = Math.max(k.B[j], T + 1), Lw = Math.max(k.L[j], B);
        const top = Math.min(L.y, T - 1), bot = Math.max(L.y + L.h, Lw + 1);
        const ys = [top, T, (T + B) / 2, B, B + (Lw - B) / 3, B + (2 * (Lw - B)) / 3, Lw, bot];
        for (let r = 0; r < ROWS; r++) {
          const v = i * ROWS + r;
          rest[v * 2] = x; rest[v * 2 + 1] = ys[r];
          uv[v * 2] = i / nx; uv[v * 2 + 1] = (ys[r] - L.y) / L.h;
          if (i < nx && r < ROWS - 1) idx.push(v, v + ROWS, v + 1, v + 1, v + ROWS, v + ROWS + 1);
        }
      }
      const mesh = makeMesh(new Float32Array(nv * 2), uv, new Uint16Array(idx));
      return { nm, L, k, nx, col, rest, mesh, tex: makeTexture(L.img), w: 0, fAbove, closed: !!k.closed };
    };
    const arr = (v) => Float32Array.from(v);
    for (const nm in KE) {
      const L = byName['目キー_' + nm + key];
      if (!L || !KE[nm].T) continue;
      const k = { T: arr(KE[nm].T), B: arr(KE[nm].B), L: arr(KE[nm].L), closed: KE[nm].closed };
      K[nm] = mk(nm, L, k, 1);
    }
    if (!K.open || !K.closed) return null;
    // under: 下まつげと二重の線。二重の線（帯より上）は、帯の動きの 4 割だけついていく（形は変えない）
    // corner: 目尻・目頭の線。目が細くなると、まつげの帯に隠れて消える
    const under = byName['目キー_under' + key] ? mk('under', byName['目キー_under' + key], K.open.k, 0.4) : null;
    const corner = byName['目キー_corner' + key] ? mk('corner', byName['目キー_corner' + key], K.open.k, 1) : null;
    // crease: 二重の線。半目のコマ（model.keyEyeCrease）から取った、端から端まで途切れない 1 本。まつげの下に敷いて、帯の動きの 4 割だけ動かす。
    // 開いた目では、左半分が、まつげの帯とはねの下に隠れる（描かれた絵と同じ）。目を閉じると、帯が下がって、線の全体が、まぶたに残る
    // （開いた目のコマから取ると、見えている右の 4 割しか取れず、閉じた目の上に、短い切れ端が浮いた）
    const ck = model.keyEyeCrease, cL = byName['目キー_crease' + key];
    // model.keyEyeCreaseFollow（char.json。書かなければ 0.4 = 前と同じ）: 二重の線が、帯の動きの何割だけ動くか。二重の幅がせまい絵柄で、
    // 4 割では、目を開けると、半目のコマから取った線が、帯の下に全部隠れた（akuma: 0.88 で、帯の上に見える）
    const cf = typeof model.keyEyeCreaseFollow === 'number' ? clamp(model.keyEyeCreaseFollow, 0, 1.2) : 0.4;
    const crease = cL && ck && K[ck] ? mk('crease', cL, K[ck].k, cf) : null;
    // model.keyEyeCreaseSmooth（char.json。書かなければ false = 前と同じ）: 二重の線を、列ごとに動かさず、目のまん中 76% の列の上下の動きを
    // 2 次の曲線に合わせて、線の全体（白目の外へはみ出した目頭の先も）を、その曲線で動かす。
    // 列ごとだと、白目の外の列は、いちばん端の列の動きのまま（壁）で、閉じた目では、端の手前で線が急に上がってから止まり、目頭の側が「∧」に折れた（akuma）
    let CS = null;
    if (crease && model.keyEyeCreaseSmooth) {
      const pad = Math.floor(n * 0.12), i0 = pad, i1 = n - 1 - pad, hw = Math.max(1, (n - 1) * 0.5), cxj = (n - 1) * 0.5;
      let S0 = 0, S2 = 0, S4 = 0;
      for (let j = i0; j <= i1; j++) { const u = (j - cxj) / hw; S0 += 1; S2 += u * u; S4 += u * u * u * u; }
      CS = { i0, i1, hw, cx: xa + cxj, cxj, S0, S2, S4, D: S0 * S4 - S2 * S2 };
    }
    const has = (nm) => !!K[nm];
    // 途中のキー（o20・o50・o70）を置く「開きの値」は、名前の数字ではなく、その絵の実際の開き（目のまん中あたりの、上下のまぶたの間の高さ ÷ 開いた目の高さ）にする。
    // 描かせたコマは、指示どおりの開きにならない（kurage02: 「ほぼ閉じ（2 割）」のコマの開きが 35% あった）。名前の数字の位置に置くと、
    // 開きの値と見た目の開きが比例せず、閉じる速さが区間ごとに変わる（最後の 0.2 → 0 だけ、ほかの 3 倍の速さで閉じた）。
    // 面積ではなく、高さで測る（面積は、目が細くなると幅も縮むぶん、早く減る。まぶたの動く速さを、そろえたい）
    const area = (nm) => { const k = K[nm].k; let s = 0; for (let i = Math.floor(n * 0.25); i < Math.ceil(n * 0.75); i++) s += Math.max(k.L[i] - k.B[i], 0); return s; };
    let base = BASE.filter(([nm]) => has(nm)).map(([nm, v]) => [nm, v]);
    {
      const a0 = area('open'), mid = base.filter(([nm]) => nm !== 'closed' && nm !== 'open' && nm !== 'wide');
      const cal = mid.map(([nm]) => area(nm) / Math.max(a0, 1));
      if (a0 > 1 && cal.every((v, i) => v > 0.03 && v < 0.97 && (i === 0 || v > cal[i - 1] + 0.03))) mid.forEach((e, i) => { e[1] = cal[i]; });
    }
    const T = new Float32Array(n), B = new Float32Array(n), Lw = new Float32Array(n);
    const ke = { K, under, T, B, Lw, apert: 1 };
    const add = (k, w) => { if (!w) return; for (let i = 0; i < n; i++) { T[i] += w * k.T[i]; B[i] += w * k.B[i]; Lw[i] += w * k.L[i]; } };
    // 開き o での、ふつうの目の線と絵の重み（となりの 2 つのキーの間）
    const baseW = (o, f, wt) => {
      let a = base[0], b = base[0], t = 0;
      if (o >= base[base.length - 1][1]) a = b = base[base.length - 1];
      else for (let i = 0; i < base.length - 1; i++) if (o >= base[i][1] && o <= base[i + 1][1]) { a = base[i]; b = base[i + 1]; t = (o - a[1]) / (b[1] - a[1]); break; }
      wt[a[0]] = (wt[a[0]] || 0) + f * (1 - t); wt[b[0]] = (wt[b[0]] || 0) + f * t;
    };
    const wG = {}, wI = {};
    const REST = clamp(typeof model.keyEyeRest === 'number' ? model.keyEyeRest : 1, 0.6, 1);
    const XF = (t) => sstep(0.38, 0.62, t);                                               // 絵を入れ替える、短い間
    // そのキーで使う絵。途中のキー（o20・o50・o70）と見開き（wide）は、線だけを使い、絵は、開いた目（open）の絵を変形して使う。
    // 絵が替わるのは、閉じる直前（閉じた目のキーと、いちばん近い途中のキーの間のまん中）の 1 回だけ。
    // 途中のキーの絵も使うと、入れ替わる所が増えて、止めた値（半目 0.5 など）が、ちょうど入れ替わりの途中に当たり、2 枚が重なって見える
    const OPEN_PIC = new Set(['o20', 'o50', 'o70', 'wide', ...(Array.isArray(model.keyEyeOpenPic) ? model.keyEyeOpenPic : [])]);
    const pic = (nm) => (OPEN_PIC.has(nm) && K.open ? 'open' : nm);
    ke.update = (o, s, tilt, jito, shut) => {
      o = clamp(o, 0, 1.2); s = has('smileClosed') && has('smileNarrow') ? clamp(s, 0, 1) : 0;
      const o1 = Math.min(o, 1);
      // ふだんの開き（model.keyEyeRest）: 開きの値 1 を、開いた目のキーの REST 倍の開きにする（シートの開いた目が、基準画像より開いて描かれたとき）。
      // 0〜1 は 0〜REST へ、1〜1.2（見開き）は REST〜1.2 へ
      if (REST < 1) o = o <= 1 ? o * REST : REST + (o - 1) * (1.2 - REST) / 0.2;
      const sad = has('sad') ? clamp(-tilt, 0, 1) * o1 : 0, gl_ = has('glare') ? clamp(tilt, 0, 1) * o1 : 0, jt = has('jito') ? clamp(jito, 0, 1) * o1 : 0;
      const sh = has('shut') ? clamp(shut, 0, 1) : 0;
      // --- 線: ふつうの目（開き）と笑った目（開き）を s で混ぜ、傾き・ジト目は、開いた目との差を足す
      for (const k in wG) wG[k] = 0;
      baseW(o, 1 - s, wG);
      if (s > 0) { wG.smileClosed = (wG.smileClosed || 0) + s * (1 - o1); wG.smileNarrow = (wG.smileNarrow || 0) + s * o1; }
      if (sh > 0 && wG.closed) { wG.shut = (wG.shut || 0) + wG.closed * sh; wG.closed *= 1 - sh; }
      T.fill(0); B.fill(0); Lw.fill(0);
      for (const k in wG) if (wG[k]) add(K[k].k, wG[k]);
      const md = sad + gl_ + jt;
      if (md > 0) { add(K.open.k, -md); if (sad) add(K.sad.k, sad); if (gl_) add(K.glare.k, gl_); if (jt) add(K.jito.k, jt); }
      let ap = 0, ap0 = 0;
      const ko = K.open.k;
      for (let i = 0; i < n; i++) {
        if (Lw[i] < B[i]) { const m = (Lw[i] + B[i]) / 2; Lw[i] = B[i] = m; }
        if (T[i] > B[i] - 2) T[i] = B[i] - 2;
        ap += Lw[i] - B[i]; ap0 += ko.L[i] - ko.B[i];
        // 白目: 上のふちは、まつげの帯の下のふちと同じだけ、下のふちは、下まぶたの線と同じだけ動かす
        const hgt = Lw[i] - B[i];
        e.Ut[i] = B[i] - Math.min(4, hgt);            // 開きが無い列（目頭・目尻の外、閉じた目）では、もぐらせない（高さ 0 にして消す）
        e.Lt[i] = Math.max(Lw[i] + Math.min(1.5, hgt), e.Ut[i]);
      }
      ke.apert = ap / Math.max(ap0, 1);
      // --- 絵の重み（足して 1）。2 枚の絵を半々に溶かすと、帯から上へ出る毛（絵ごとに位置が違う）が、二重に薄く見える。
      // 線は、なめらかに動かしたまま、**絵は、いつも 1 枚だけ**にして、切り替わる所の短い間（XF）だけ、重ねて入れ替える。
      // 前は、区間の半分で溶かし、傾き・ジト目・笑いは、強さのぶんだけ溶かしていた: 止めた値（表情の 目の開き 1.1、傾き 0.35、笑い 0.7、
      // カメラで追った半目）で、2 枚が半透明のまま重なって、はねが二重に見えた
      for (const k in wI) wI[k] = 0;
      // (1) ふつうの目: 開き o の、となりの 2 キーの絵。o50・o70・wide は、線だけを使い、絵は、開いた目（open）の絵を変形して使う
      //     （ふだんの開き 0.6〜1.2 を、1 枚の絵だけで通す。絵が替わるのは、まばたきで通りすぎる、半目より下だけ）
      {
        let a = base[0], b = base[0], t = 0;
        if (o >= base[base.length - 1][1]) a = b = base[base.length - 1];
        else for (let i = 0; i < base.length - 1; i++) if (o >= base[i][1] && o <= base[i + 1][1]) { a = base[i]; b = base[i + 1]; t = (o - a[1]) / Math.max(b[1] - a[1], 1e-6); break; }
        const pa = pic(a[0]), pb = pic(b[0]), x = pa === pb ? 0 : XF(t);
        wI[pa] = (wI[pa] || 0) + 1 - x; wI[pb] = (wI[pb] || 0) + x;
      }
      // ぎゅっと閉じる: 閉じた目の絵のぶんを、入れ替える
      if (sh > 0 && wI.closed) { const x = XF(sh); wI.shut = (wI.shut || 0) + wI.closed * x; wI.closed *= 1 - x; }
      // (2) 笑い: 笑った目の絵（開いていれば 細めた目、閉じていれば ⌒）へ、入れ替える
      if (s > 0) {
        const x = XF(s), nr = XF(o1);
        if (x > 0) { for (const k in wI) wI[k] *= 1 - x; wI.smileNarrow = (wI.smileNarrow || 0) + x * nr; wI.smileClosed = (wI.smileClosed || 0) + x * (1 - nr); }
      }
      // (3) 傾き・ジト目: いちばん強いものの絵へ、入れ替える（2 つが同じくらい強いときだけ、分ける）
      if (md > 0) {
        const x = XF(Math.min(md, 1));
        if (x > 0) {
          const p4 = (v) => v * v * v * v, q = p4(sad) + p4(gl_) + p4(jt);
          for (const k in wI) wI[k] *= 1 - x;
          const pSad = pic('sad'), pGl = pic('glare'), pJt = pic('jito');
          if (sad) wI[pSad] = (wI[pSad] || 0) + x * p4(sad) / q;
          if (gl_) wI[pGl] = (wI[pGl] || 0) + x * p4(gl_) / q;
          if (jt) wI[pJt] = (wI[pJt] || 0) + x * p4(jt) / q;
        }
      }
      for (const nm in K) K[nm].w = wI[nm] || 0;
    };
    const place = (q, dy = 0) => {
      const m = q.mesh, d = m.pos, r = q.rest, k = q.k;
      if (q === crease && CS) {
        // 上下の動き dT = 今の T − 線を取ったキーの T を、u（目のまん中から、白目の半分の幅を 1 として）の 2 次の曲線に合わせる（左右対称の区間なので、u と u³ の和は 0）
        let Y0 = 0, Y1 = 0, Y2 = 0;
        for (let j = CS.i0; j <= CS.i1; j++) { const u = (j - CS.cxj) / CS.hw, v = T[j] - k.T[j]; Y0 += v; Y1 += u * v; Y2 += u * u * v; }
        const c0 = (CS.S4 * Y0 - CS.S2 * Y2) / CS.D, c1 = Y1 / CS.S2, c2 = (CS.S0 * Y2 - CS.S2 * Y0) / CS.D;
        for (let i = 0; i <= q.nx; i++) {
          const v0 = i * ROWS, rx = r[v0 * 2], u = (rx - CS.cx) / CS.hw, dCr = (c0 + c1 * u + c2 * u * u) * q.fAbove, x = e.lashX(rx);
          for (let rr = 0; rr < ROWS; rr++) {
            e.group.apply(x, r[(v0 + rr) * 2 + 1] + dCr + dy, out);
            d[(v0 + rr) * 2] = out[0]; d[(v0 + rr) * 2 + 1] = out[1];
          }
        }
        gl.bindBuffer(gl.ARRAY_BUFFER, m.pb); gl.bufferSubData(gl.ARRAY_BUFFER, 0, d);
        return;
      }
      for (let i = 0; i <= q.nx; i++) {
        const j = q.col[i], Tc = T[j], Bc = B[j];
        // このキーで、目の開きが無い列（閉じた目、目頭・目尻の外）は、今の目が開いていても、開きのぶんを引き伸ばさない
        // （帯の下のふちの 1 行が、開きいっぱいに縦へ伸びて、縞になる）。帯の下は、帯と一緒に動かす
        const flat = k.L[j] - k.B[j] < 2, Lc = flat ? Bc : Lw[j];
        const x = e.lashX(r[i * ROWS * 2]);
        const v0 = i * ROWS;
        for (let rr = 0; rr < ROWS; rr++) {
          let y;
          switch (rr) {
            case 0: y = r[v0 * 2 + 1] + (Tc - k.T[j]) * q.fAbove; break;
            case 1: y = k.T[j] + (Tc - k.T[j]) * q.fAbove; break;
            case 2: y = (k.T[j] + (Tc - k.T[j]) * q.fAbove + Bc) / 2; break;
            case 3: y = Bc; break;
            case 4: y = Bc + (Lc - Bc) / 3; break;
            case 5: y = Bc + (2 * (Lc - Bc)) / 3; break;
            case 6: y = Lc; break;
            default: y = r[(v0 + 7) * 2 + 1] + (Lc - Math.max(k.L[j], Math.max(k.B[j], k.T[j] + 1)));
          }
          e.group.apply(x, y + dy, out);
          d[(v0 + rr) * 2] = out[0]; d[(v0 + rr) * 2 + 1] = out[1];
        }
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, m.pb); gl.bufferSubData(gl.ARRAY_BUFFER, 0, d);
    };
    // 下まつげ・目尻の線・二重の線（開いた目から取った 1 枚）。いつも見せる。ふつうに重ねる
    // model.keyEyeUnderFade（[閉じた側, 開いた側]。書かなければ、いつも見せる = 前と同じ）: 目の開きがこの間で、下まつげを消していく
    //（閉じた目・まばたきの途中で、開いた目の形の下まつげが、閉じた目のすぐ下に、ちぎれた破線と赤い点のまま残った）
    const UF = Array.isArray(model.keyEyeUnderFade) ? model.keyEyeUnderFade : null;
    ke.drawUnder = () => {
      if (crease) { place(crease); drawRaw(crease.mesh, crease.tex, 1); }
      const ua = UF ? sstep(UF[0], UF[1], ke.apert) : 1;
      if (under && ua > 0.004) { place(under); drawRaw(under.mesh, under.tex, ua); }
      // 目尻の線と影は、開いた目の形のまま、まつげの帯について動かすだけなので、目が細くなると、白目との境目で、ぎざぎざにずれる。
      // 開きが 9 割を切ったら消しはじめ、6 割で消す（前は 7.5 割〜3 割。半目で、灰色の ぎざぎざ が目尻に残った）
      const ca = sstep(0.62, 0.92, ke.apert);
      if (corner && ca > 0.004) { place(corner); drawRaw(corner.mesh, corner.tex, ca); }
    };
    // まつげ（キーの絵を、重みで加算する。makeLayer の中で呼ぶ）
    ke.drawLash = (dy = 0) => { for (const nm in K) { const q = K[nm]; if (q.w > 0.004) { place(q, dy); drawRaw(q.mesh, q.tex, q.w); } } };
    return ke;
  }

  // ---- 口 ----------------------------------------------------------------------
  const NC = 24, MR = 7, PADX = 9, PADY = 7, STROKE = 6;
  const SHARP = typeof model.mouthKeySharp === 'number' ? model.mouthKeySharp : 0;
  function makeKeyMouth(group) {
    const KM = model.keyMouth;
    if (!KM) return null;
    const K = {}, names = [];
    for (const nm in KM.keys) {
      const L = byName['口キー_' + nm], k = KM.keys[nm];
      if (!L) continue;
      const N = k.U.length, U = Float32Array.from(k.U), Lo = Float32Array.from(k.Lo);
      const cols = NC + 3, nv = cols * MR;   // 左の余白 + NC+1 列 + 右の余白
      const rest = new Float32Array(nv * 2), uv = new Float32Array(nv * 2), uu = new Float32Array(cols), idx = [];
      for (let c = 0; c < cols; c++) {
        const u = clamp((c - 1) / NC, 0, 1), f = u * (N - 1), i0 = Math.min(Math.floor(f), N - 2), t = f - i0;
        const x = c === 0 ? k.xa - PADX : c === cols - 1 ? k.xb + PADX : k.xa + (k.xb - k.xa) * u;
        const Uy = lerp(U[i0], U[i0 + 1], t), Ly = Math.max(lerp(Lo[i0], Lo[i0 + 1], t), Uy + 1), sw = Math.min(STROKE, (Ly - Uy) / 2);
        const ys = [Uy - PADY, Uy, Uy + sw, (Uy + Ly) / 2, Ly - sw, Ly, Ly + PADY];
        uu[c] = c === 0 ? -1 : c === cols - 1 ? 2 : u;
        for (let r = 0; r < MR; r++) {
          const v = c * MR + r;
          rest[v * 2] = x; rest[v * 2 + 1] = ys[r];
          uv[v * 2] = (x - L.x) / L.w; uv[v * 2 + 1] = (ys[r] - L.y) / L.h;
          if (c < cols - 1 && r < MR - 1) idx.push(v, v + MR, v + 1, v + 1, v + MR, v + MR + 1);
        }
      }
      K[nm] = { nm, L, xa: k.xa, xb: k.xb, U, Lo, N, open: !!k.open, cols, uu, mesh: makeMesh(new Float32Array(nv * 2), uv, new Uint16Array(idx)), tex: makeTexture(L.img), wg: 0, wi: 0 };
      names.push(nm);
    }
    if (!K.closed) return null;
    const N = K.closed.N, cur = { xa: 0, xb: 0, U: new Float32Array(N), Lo: new Float32Array(N) };
    const W = {};                      // なめらかに追いかけた重み
    for (const nm of names) W[nm] = nm === 'closed' ? 1 : 0;
    const km = { K, names, W, cur, has: (nm) => !!K[nm], openAmt: 0 };
    // target: { キーの名前: 重み }。rate: 追いかける速さ（1/秒）
    km.step = (target, dt, rate) => {
      let s = 0;
      for (const nm of names) s += Math.max(target[nm] || 0, 0);
      const k = 1 - Math.exp(-dt * rate);
      let sw = 0;
      for (const nm of names) { const tg = s > 1e-4 ? Math.max(target[nm] || 0, 0) / s : (nm === 'closed' ? 1 : 0); W[nm] += (tg - W[nm]) * k; sw += W[nm]; }
      for (const nm of names) W[nm] /= sw || 1;
    };
    km.update = () => {
      // 形: 重みで、口角と上下の線を混ぜる
      cur.xa = cur.xb = 0; cur.U.fill(0); cur.Lo.fill(0);
      let wo = 0, wl = 0;
      for (const nm of names) {
        const w = W[nm], q = K[nm];
        if (w < 1e-4) continue;
        cur.xa += w * q.xa; cur.xb += w * q.xb;
        for (let i = 0; i < N; i++) { cur.U[i] += w * q.U[i]; cur.Lo[i] += w * q.Lo[i]; }
        if (q.open) wo += w; else wl += w;
      }
      km.openAmt = wo;
      // 母音ごとの形の足し（avatar.js の KM_SHAPE。操作パネルの「母音の口の大きさ」）: 重みで混ぜた倍率で、閉じた口のまん中の線から
      // 縦に伸び縮み（開き）、口のまん中から横に伸び縮み（幅）、上下にずらす（口の幅の 0.12 倍が 1）。絵は、この線に沿って変形する
      const SM = km.shapeMod;
      if (SM) {
        let sx = 0, sy = 0, dy = 0, ws = 0;
        for (const nm of names) { const w = W[nm]; if (w < 1e-4) continue; const m = SM[nm]; sx += w * (m ? m.width : 1); sy += w * (m ? m.open : 1); dy += w * (m ? m.y : 0); ws += w; }
        if (ws > 0) { sx /= ws; sy /= ws; dy /= ws; }
        if (Math.abs(sx - 1) > 1e-4 || Math.abs(sy - 1) > 1e-4 || Math.abs(dy) > 1e-4) {
          const c = (cur.xa + cur.xb) / 2, oy = dy * 0.12 * (cur.xb - cur.xa), KC = K.closed;
          cur.xa = c + (cur.xa - c) * sx; cur.xb = c + (cur.xb - c) * sx;
          for (let i = 0; i < N; i++) { const m = (KC.U[i] + KC.Lo[i]) / 2; cur.U[i] = m + (cur.U[i] - m) * sy + oy; cur.Lo[i] = m + (cur.Lo[i] - m) * sy + oy; }
        }
      }
      // 絵: 口の中が見えるキー（open）と、線だけのキーは、半々に溶かさない（口の中が薄く透けて見える）。
      // 開いたキーの重みが少しでも入ったら、開いたキーの絵にする（線だけの絵は、開く所ですぐ消える）
      const f = sstep(0.03, 0.2, wo);
      for (const nm of names) { const q = K[nm]; q.wi = q.open ? (wo > 1e-4 ? (W[nm] / wo) * f : 0) : (wl > 1e-4 ? (W[nm] / wl) * (1 - f) : 0); }
      if (wl <= 1e-4 && wo > 1e-4) for (const nm of names) { const q = K[nm]; if (q.open) q.wi = W[nm] / wo; }
      if (wo <= 1e-4) for (const nm of names) { const q = K[nm]; if (!q.open) q.wi = W[nm] / (wl || 1); }
      // 口の中が見えるキーどうしの絵は、重みの大きい方を優先する（model.mouthKeySharp = べき。書かなければ前と同じ = 重みのまま溶かす）。
      // 閉じた口にも歯が見える絵柄（ギザ歯など）では、閉じた口と開いた口の絵を半々に溶かすと、歯が二重に透けて見えた。形（線）は、重みのまま混ぜる
      if (SHARP > 0) {
        let so = 0, sp = 0;
        for (const nm of names) { const q = K[nm]; if (q.open && q.wi > 0) { so += q.wi; sp += Math.pow(q.wi, SHARP); } }
        if (sp > 0) for (const nm of names) { const q = K[nm]; if (q.open && q.wi > 0) q.wi = so * Math.pow(q.wi, SHARP) / sp; }
      }
    };
    const place = (q) => {
      const m = q.mesh, d = m.pos;
      for (let c = 0; c < q.cols; c++) {
        const u = clamp(q.uu[c], 0, 1), f = u * (N - 1), i0 = Math.min(Math.floor(f), N - 2), t = f - i0;
        const x = q.uu[c] < 0 ? cur.xa - PADX : q.uu[c] > 1 ? cur.xb + PADX : cur.xa + (cur.xb - cur.xa) * u;
        const Uy = lerp(cur.U[i0], cur.U[i0 + 1], t), Ly = Math.max(lerp(cur.Lo[i0], cur.Lo[i0 + 1], t), Uy + 1), sw = Math.min(STROKE, (Ly - Uy) / 2);
        const ys = [Uy - PADY, Uy, Uy + sw, (Uy + Ly) / 2, Ly - sw, Ly, Ly + PADY];
        for (let r = 0; r < MR; r++) {
          group.apply(x, ys[r], out);
          const v = c * MR + r;
          d[v * 2] = out[0]; d[v * 2 + 1] = out[1];
        }
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, m.pb); gl.bufferSubData(gl.ARRAY_BUFFER, 0, d);
    };
    km.draw = () => { for (const nm of names) { const q = K[nm]; if (q.wi > 0.004) { place(q); drawRaw(q.mesh, q.tex, q.wi); } } };

    // ---- 九轴真 3D 马蹄形口腔与上下牙弓（model.mouth3d，含外立面 + 咬合面 + 舌侧内壁 + 深度排序）----
    const M3 = model.mouth3d && typeof model.mouth3d === 'object' ? model.mouth3d : null;
    if (M3 && WHITE && pose) {
      const mkGrid = (nx, ny) => {
        const nv = (nx + 1) * (ny + 1), pos = new Float32Array(nv * 2), uv = new Float32Array(nv * 2), idx = [];
        for (let c = 0; c <= nx; c++) {
          const u = c / nx;
          for (let r = 0; r <= ny; r++) {
            const v = c * (ny + 1) + r;
            uv[v * 2] = u; uv[v * 2 + 1] = r / ny;
            if (c < nx && r < ny) idx.push(v, v + ny + 1, v + 1, v + 1, v + ny + 1, v + ny + 2);
          }
        }
        return { nx, ny, mesh: makeMesh(pos, uv, new Uint16Array(idx)) };
      };
      // 真 3D 马蹄牙弓动态面片网格（每节 3 面: 外立面 / 咬合顶底面 / 舌侧内壁，逐帧按 3D 深度 z 从后到前排序）
      const mkJawMesh = (ns) => {
        const nq = ns * 3, nv = nq * 4, pos = new Float32Array(nv * 2), uv = new Float32Array(nv * 2), idx = new Uint16Array(nq * 6);
        for (let i = 0; i < nq; i++) {
          const v = i * 4, o = i * 6;
          idx[o] = v; idx[o + 1] = v + 1; idx[o + 2] = v + 2;
          idx[o + 3] = v; idx[o + 4] = v + 2; idx[o + 5] = v + 3;
        }
        const mesh = makeMesh(pos, uv, idx);
        const quads = [];
        for (let i = 0; i < nq; i++) quads.push({ z: 0, p: new Float32Array(8), t: new Float32Array(8) });
        return { ns, nq, mesh, quads, ring: new Float32Array((ns + 1) * 4 * 3) };
      };
      // 真 3D 深度排序曲面网格（用于 3D 立体舌头，杜绝左右转头/俯仰时固定列序导致的自遮挡锯齿）
      const mkSortedGrid = (nx, ny) => {
        const nq = nx * ny, nv = nq * 4, pos = new Float32Array(nv * 2), uv = new Float32Array(nv * 2), idx = new Uint16Array(nq * 6);
        for (let i = 0; i < nq; i++) {
          const v = i * 4, o = i * 6;
          idx[o] = v; idx[o + 1] = v + 1; idx[o + 2] = v + 2;
          idx[o + 3] = v; idx[o + 4] = v + 2; idx[o + 5] = v + 3;
        }
        const mesh = makeMesh(pos, uv, idx);
        const quads = [];
        for (let i = 0; i < nq; i++) quads.push({ z: 0, p: new Float32Array(8), t: new Float32Array(8) });
        return { nx, ny, nq, mesh, quads, pts: new Float32Array((nx + 1) * (ny + 1) * 3) };
      };
      const cavGrid = mkGrid(NC, 2);
      const loadLayerTex = (nm) => (nm && byName[nm] && byName[nm].img ? makeTexture(byName[nm].img) : null);
      const tBack = loadLayerTex(M3.back || '口内_奥');
      const tTongue = loadLayerTex(M3.tongue || '口内_舌');
      const tLower = loadLayerTex(M3.lower || '口内_下歯');
      const tUpper = loadLayerTex(M3.upper || '口内_上歯');
      if (tBack || tTongue || tLower || tUpper) {
        const gBack = tBack ? mkGrid(14, 8) : null;
        const gTongue = tTongue ? mkSortedGrid(16, 8) : null;
        const NS = 24;
        const jLower = tLower ? mkJawMesh(NS) : null;
        const jUpper = tUpper ? mkJawMesh(NS) : null;
        const midIdx = (N - 1) >> 1;
        const hwRef = Math.max(20, 0.5 * (K.closed.xb - K.closed.xa));
        const yBiteClosed = 0.5 * (K.closed.U[midIdx] + K.closed.Lo[midIdx]);
        const yOpenRef = K.a ? Math.max(16, K.a.Lo[midIdx] - K.a.U[midIdx]) : 60.0;
        const yMidOpenRef = K.a ? 0.5 * (K.a.U[midIdx] + K.a.Lo[midIdx]) : (yBiteClosed + 5.0);
        const yTipUpOpenWorld = typeof M3.upperY === 'number' ? M3.upperY : (K.a ? K.a.U[midIdx] + (M3.upperShowA ?? 10.2) : K.closed.U[midIdx] - 11.0);
        const yTipLoOpenWorld = typeof M3.lowerOpenY === 'number' ? M3.lowerOpenY : ((K.a ? K.a.Lo[midIdx] : (yBiteClosed + 36)) - (M3.lowerShowA ?? 6.4));
        const yTipUpOpenSkull = yTipUpOpenWorld - group.ay;
        const yTipLoOpenSkull = yTipLoOpenWorld - group.ay;
        const yBiteUpSkull = (typeof M3.biteUpY === 'number' ? M3.biteUpY : (yBiteClosed - 0.8)) - group.ay;
        const yBiteLoSkull = (typeof M3.biteLoY === 'number' ? M3.biteLoY : (yBiteClosed + 3.2)) - group.ay;
        const sampleCurve = (arr, u) => {
          const f = clamp(u, 0, 1) * (N - 1), i0 = Math.min(Math.floor(f), N - 2);
          return lerp(arr[i0], arr[i0 + 1], f - i0);
        };
        const uploadPos = (m) => { gl.bindBuffer(gl.ARRAY_BUFFER, m.pb); gl.bufferSubData(gl.ARRAY_BUFFER, 0, m.pos); };
        const uploadUV = (m) => { gl.bindBuffer(gl.ARRAY_BUFFER, m.ub); gl.bufferSubData(gl.ARRAY_BUFFER, 0, m.uv); };

        // 颅骨刚体单次 3D 投影（直接基于 mouth.group.p，不再经 group.apply 二次 cosY 压扁；
        // 透视缩比按前后纵深 dz 计算，避免侧脸时单侧过度缩窄；俯仰按前后纵深 dz*cy*sp 展开上下后槽牙与 3D 口腔，左右斜切对齐嘴唇 g.sh）
        const perspF = M3.perspF ?? 300;
        const proj3 = (x3, y3, ySort, z3, zPiv, sy, cy, sp, cp, cpHead, o3) => {
          const dz = z3 - zPiv;
          const x1 = x3 * cy + dz * sy;
          const z1 = -x3 * sy + dz * cy;
          const y2 = y3 * cpHead - dz * cy * sp;
          const z2 = ySort * sp + z1 * cp;
          const pr = clamp(1 / (1 - dz / perspF), 0.72, 1.08);
          if (group.applyRigid) group.applyRigid(x1 * pr, y2 * pr, out);
          else group.apply(group.ax + x1 * pr, group.ay + y2 * pr, out);
          o3[0] = out[0]; o3[1] = out[1]; o3[2] = z2;
        };

        // 构建独立于嘴唇的刚体 U 形马蹄牙弓（前段贴合嘴宽，后段磨牙纵深展开，仅支持咬合收敛与轻微整体平移，绝不随嘴型压窄或歪斜）
        const buildJaw = (J, opt, sy, cy, sp, cp, cpHead, zPiv) => {
          const ns = J.ns, ring = J.ring, o3 = [0, 0, 0];
          const angMax = opt.archAng, rx = opt.rx, rz = opt.rz, zFront = opt.zFront, xOff = opt.xOff || 0;
          const yGum0 = opt.yGum, yTip0 = opt.yTip, thkFront = opt.thkFront, thkBack = opt.thkBack;
          const fangPos = opt.fangPos ?? 0.34, hingeLift = opt.hingeLift || 0, backTaper = opt.backTaper ?? 0.14;
          // 4 条沿马蹄脊线的 3D 顶点轨: 0=外牙龈, 1=外牙缘, 2=内牙缘(咬合内缘), 3=内牙龈
          for (let i = 0; i <= ns; i++) {
            const u = i / ns, s = u * 2 - 1, as = Math.abs(s);
            const th = s * angMax, sn = Math.sin(th), cs = Math.cos(th);
            const taper = 1 - backTaper * sstep(0.40, 1.0, as);
            const xOut = rx * sn * taper + xOff;
            const zOut = zFront - rz * (1 - cs);
            const thk = lerp(thkFront, thkBack, sstep(0.24, 0.68, as));
            const nx = -sn, nz = -cs;
            const xIn = xOut + nx * thk;
            const zIn = zOut + nz * thk;
            const backK = 1 - cs;
            const yHinge = -hingeLift * backK;
            const molarLift = (opt.isUpper ? -1.4 : 1.4) * sstep(0.55, 1.0, as);
            const fang = opt.isUpper ? (opt.fangDrop || 0) * Math.exp(-Math.pow(Math.abs(as - fangPos) / 0.044, 1.8)) : 0;
            const yG = yGum0 + yHinge;
            const yT = yTip0 + yHinge + molarLift + fang;
            const ySortG = clamp(yG - yT, -14, 14);
            const base = i * 12;
            proj3(xOut, yG, ySortG, zOut, zPiv, sy, cy, sp, cp, cpHead, o3);
            ring[base] = o3[0]; ring[base + 1] = o3[1]; ring[base + 2] = o3[2];
            proj3(xOut, yT, 0, zOut, zPiv, sy, cy, sp, cp, cpHead, o3);
            ring[base + 3] = o3[0]; ring[base + 4] = o3[1]; ring[base + 5] = o3[2];
            proj3(xIn, yT - fang * 0.55, 0, zIn, zPiv, sy, cy, sp, cp, cpHead, o3);
            ring[base + 6] = o3[0]; ring[base + 7] = o3[1]; ring[base + 8] = o3[2];
            proj3(xIn, yG, ySortG, zIn, zPiv, sy, cy, sp, cp, cpHead, o3);
            ring[base + 9] = o3[0]; ring[base + 10] = o3[1]; ring[base + 11] = o3[2];
          }
          const isUp = opt.isUpper;
          const vOuterGum = isUp ? 0.01 : 0.49, vOuterTip = isUp ? 0.49 : 0.01;
          let qi = 0;
          const pushQ = (a, b, c, d, u0, u1, v0, v1, zBias) => {
            const qd = J.quads[qi++];
            qd.p[0] = ring[a]; qd.p[1] = ring[a + 1];
            qd.p[2] = ring[b]; qd.p[3] = ring[b + 1];
            qd.p[4] = ring[c]; qd.p[5] = ring[c + 1];
            qd.p[6] = ring[d]; qd.p[7] = ring[d + 1];
            qd.t[0] = u0; qd.t[1] = v0;
            qd.t[2] = u1; qd.t[3] = v0;
            qd.t[4] = u1; qd.t[5] = v1;
            qd.t[6] = u0; qd.t[7] = v1;
            qd.z = 0.25 * (ring[a + 2] + ring[b + 2] + ring[c + 2] + ring[d + 2]) + zBias;
          };
          for (let i = 0; i < ns; i++) {
            const b0 = i * 12, b1 = (i + 1) * 12, u0 = i / ns, u1 = (i + 1) / ns;
            // 1) 舌侧内壁 (内牙龈 -> 内牙缘)
            pushQ(b0 + 9, b1 + 9, b1 + 6, b0 + 6, u0, u1, 0.98, 0.74, -2.0);
            // 2) 咬合顶/底面 (外牙缘 -> 内牙缘)
            pushQ(b0 + 3, b1 + 3, b1 + 6, b0 + 6, u0, u1, 0.54, 0.96, 0.4);
            // 3) 外立面 (外牙龈 -> 外牙缘，含柔粉牙龈 + 牙冠 + 白狐小虎牙)
            pushQ(b0, b1, b1 + 3, b0 + 3, u0, u1, vOuterGum, vOuterTip, 2.0);
          }
          J.quads.sort((a, b) => a.z - b.z);
          const pos = J.mesh.pos, uv = J.mesh.uv;
          for (let i = 0; i < J.nq; i++) {
            const qd = J.quads[i], o = i * 8;
            pos.set(qd.p, o); uv.set(qd.t, o);
          }
          uploadPos(J.mesh); uploadUV(J.mesh);
        };

        const drawJawRange = (J, tex, alpha, qStart, qCount) => {
          if (qCount <= 0 || alpha <= 0.003) return;
          drawRaw(J.mesh, tex, alpha, qStart * 6, qCount * 6);
        };

        km.has3d = true;
        km.drawMask = () => {
          const ia = sstep(0.025, 0.16, km.openAmt);
          if (ia <= 0.004) return;
          const d = cavGrid.mesh.pos;
          for (let c = 0; c <= NC; c++) {
            const u = c / NC;
            const x = cur.xa + (cur.xb - cur.xa) * u;
            const Uy = sampleCurve(cur.U, u), Ly = Math.max(sampleCurve(cur.Lo, u), Uy);
            const ins = Math.min(0.15, (Ly - Uy) * 0.04);
            const ys = [Uy + ins, 0.5 * (Uy + Ly), Ly - ins];
            for (let r = 0; r <= 2; r++) {
              group.apply(x, ys[r], out);
              const v = c * 3 + r;
              d[v * 2] = out[0]; d[v * 2 + 1] = out[1];
            }
          }
          uploadPos(cavGrid.mesh);
          drawRaw(cavGrid.mesh, WHITE, ia);
        };

        km.drawInterior = () => {
          const ia = sstep(0.025, 0.16, km.openAmt);
          if (ia <= 0.004) return;
          const yUm = cur.U[midIdx], yLm = cur.Lo[midIdx];
          const openH = Math.max(0, yLm - yUm);
          const openN = clamp(openH / yOpenRef, 0, 1.35);
          const yMid = 0.5 * (yUm + yLm);
          const sinY = pose.sinY || 0, sinP = pose.sinP || 0, cpHead = pose.cosP || 1;
          const yawRad = Math.asin(clamp(sinY, -0.95, 0.95)) * (M3.yawBoost ?? 1.0);
          const pBoost = sinP >= 0 ? (M3.pitchBoostUp ?? M3.pitchBoost ?? 1.65) : (M3.pitchBoostDown ?? M3.pitchBoost ?? 1.55);
          const pitchRad = clamp(Math.asin(clamp(sinP, -0.95, 0.95)) * pBoost, -0.72, 0.56);
          const sy = Math.sin(yawRad), cy = Math.cos(yawRad), sp = Math.sin(pitchRad), cp = Math.cos(pitchRad);
          const zPiv = M3.zPivot ?? 0.0;
          // 纯真实 3D 骨骼＋唇形遮挡关系：牙齿与舌头全程 100% 实体存在（alpha = ia），绝不因嘴型/俯仰突然透明消失或跳变；
          // 上牙固定于上颌颅骨，下牙与舌头随真实下颌张开量 jawDrop 线性连续下移，嘴皮仅作为遮挡窗口！
          const rx = hwRef * (M3.archW ?? 1.12);
          const rz = M3.archDepth ?? 62.0;
          const angMax = M3.archAng ?? 1.54;
          const backTaper = M3.backTaper ?? 0.12;
          const downTongue = sstep(0.02, 0.24, -sinP);
          const upPitch = sstep(0.05, 0.28, sinP);
          const aUpTeeth = ia;
          const aLoTeeth = ia;
          const yUmLocal = yUm - group.ay;
          const yLmLocal = yLm - group.ay;
          // 上牙随上唇抬升连续从闭嘴咬合线（yBiteClosed - 0.5）平滑分开至张大嘴位置，绝不突然淡出或跳变
          const upLiftRaw = Math.max(0, yBiteClosed - yUm);
          const upTrack = M3.upTrack ?? 0.61;
          const yBiteUpBase = (typeof M3.biteUpY === 'number' ? M3.biteUpY : (yBiteClosed + (M3.biteUpOff ?? -0.5))) - group.ay;
          const yTipUp = yBiteUpBase - upLiftRaw * upTrack;
          // 下牙随真实下颌张开量（yLm - yBiteClosed）从闭嘴咬合线（yBiteClosed + 0.3）线性连续下移，闭嘴时上下牙自然轻合
          const jawDropRaw = Math.max(0, yLm - yBiteClosed);
          const jawTrack = M3.jawTrack ?? 0.835;
          const yBiteLoBase = (typeof M3.biteLoY === 'number' ? M3.biteLoY : (yBiteClosed + (M3.biteLoOff ?? 0.3))) - group.ay;
          const yTipLo = yBiteLoBase + jawDropRaw * jawTrack;
          const jawDrop = Math.max(0, yTipLo - yBiteLoBase);
          const tOpenLo = clamp(jawDropRaw / Math.max(12, yOpenRef * 0.65), 0, 1.25);
          const dxJaw = clamp((0.5 * (cur.xa + cur.xb) - group.ax) * (M3.jawFollowX ?? 0.22), -1.6, 1.6);
          const rxLo = rx * 0.94, rzLo = rz * 0.96;
          // 自然轻微覆合＋闭合微前移（闭嘴时下牙轻贴上牙内侧咬合、零穿模；仰头靠真实 3D 透视自然收落至下唇后，低头自然升展）
          const zFrontLo = (M3.zFrontLo ?? -8.5) + lerp(M3.biteSlideZ ?? 1.6, -(M3.openSlideZ ?? 1.2), clamp(tOpenLo, 0, 1));
          const thkFrontLo = M3.frontThkLo ?? 5.4, thkBack = M3.molarThk ?? 12.2;

          // 1) 真 3D 凹面口腔穹顶与咽喉拱门（仰视时平滑抬升喉部拱门到视野中心，清楚展现 上牙 -> 软腭双拱 -> 暖莓深喉）
          if (gBack) {
            const d = gBack.mesh.pos, o3 = [0, 0, 0];
            const upShift = -upPitch * 28.0;
            const bxR = rx * 1.62, byTop = Math.min(yTipUp, yUmLocal) - 56 + upShift, byBot = Math.max(yTipLo, yLmLocal) + 58 + upShift * 0.5;
            const cavDepth = M3.cavityDepth ?? 74.0;
            for (let c = 0; c <= gBack.nx; c++) {
              const u = c / gBack.nx, sx = u * 2 - 1;
              const x3 = sx * bxR;
              for (let r = 0; r <= gBack.ny; r++) {
                const vf = r / gBack.ny, syv = vf * 2 - 1;
                const y3 = lerp(byTop, byBot, vf);
                const r2 = sx * sx * 0.56 + (syv - 0.08) * (syv - 0.08) * 0.48;
                const dome = Math.pow(Math.max(0, 1 - r2), 1.15);
                const z3 = -8.0 - cavDepth * dome;
                proj3(x3, y3, 0, z3, zPiv, sy, cy, sp, cp, cpHead, o3);
                const v = c * (gBack.ny + 1) + r;
                d[v * 2] = o3[0]; d[v * 2 + 1] = o3[1];
              }
            }
            uploadPos(gBack.mesh);
            drawRaw(gBack.mesh, tBack, ia);
          }

          // 2) 构建真 3D 纵深 Live2D 舌头：连续附着于真实下颌骨（yTipLo），靠真实 3D 透视实现平视低平、俯视深展、仰视自沉露喉
          if (gTongue) {
            const pts = gTongue.pts, nx = gTongue.nx, ny = gTongue.ny, o3 = [0, 0, 0];
            const tongueOpen = sstep(0.14, 0.78, openN);
            const zBackT = zFrontLo - rzLo * 1.22;
            const zTipT = zFrontLo - thkFrontLo * 0.78 - (1 - tongueOpen) * 2.5;
            const yFloor = yTipLo + 4.4;
            const domeAmp = lerp(4.5, Math.min(16.2, 8.4 + openN * 6.4), tongueOpen);
            // 前缘防水裙边：绝对低于下唇与下牙并补偿低头透视上抬，任何圆嘴/俯视均零舌底暗缝
            const yApron = Math.max(yTipLo, yLmLocal) + 24.0 + Math.max(0, -sp) * 18.0;
            for (let r = 0; r <= ny; r++) {
              const vf = r / ny;
              const zBase = lerp(zBackT, zTipT, vf);
              const tipCurve = sstep(0.55, 1.0, vf);
              const apron = sstep(0.78, 1.0, vf);
              // 舌背最高点偏向前中段（v≈0.62），后段顺着真实喉腔自然向后下收倾，强化远近纵深感
              const domeLong = Math.pow(Math.sin(Math.PI * clamp(vf * 1.02, 0, 1)), 0.78) * (1 - sstep(0.84, 1.0, vf));
              const rearSlope = (1 - vf) * (1 - vf) * lerp(6.8, 4.2, downTongue);
              for (let c = 0; c <= nx; c++) {
                const u = c / nx, s = u * 2 - 1, as = Math.abs(s);
                const z3 = zBase - 3.2 * s * s * tipCurve * (1 - 0.7 * apron);
                const csT = clamp(1 - (zFrontLo - z3) / Math.max(10, rzLo), 0.02, 0.995);
                const snT = Math.sqrt(Math.max(0, 1 - csT * csT));
                const asT = clamp(Math.acos(csT) / Math.max(0.2, angMax), 0, 1);
                const taperT = 1 - backTaper * sstep(0.40, 1.0, asT);
                const thkT = lerp(thkFrontLo, thkBack, sstep(0.24, 0.68, asT));
                const rxInner = Math.max(8.0, (rxLo * taperT - thkT * 0.76) * snT + 0.5);
                const x3 = s * rxInner + dxJaw;
                const lobeExp = lerp(0.75, 1.05, downTongue);
                const lobeCross = Math.pow(Math.max(0, Math.cos(Math.PI * 0.5 * as)), lobeExp) * (1 - 0.11 * Math.exp(-Math.pow(s / 0.19, 2)));
                const yDome = yFloor + rearSlope - domeLong * lobeCross * domeAmp;
                const y3 = lerp(yDome, yApron, apron);
                const ySortT = clamp((y3 - yTipLo) * 0.55, -8, 4);
                proj3(x3, y3, ySortT, z3, zPiv, sy, cy, sp, cp, cpHead, o3);
                const k = (r * (nx + 1) + c) * 3;
                pts[k] = o3[0]; pts[k + 1] = o3[1]; pts[k + 2] = o3[2] - 3.5;
              }
            }
            let qi = 0;
            const stride = nx + 1;
            for (let r = 0; r < ny; r++) {
              const v0 = r / ny, v1 = (r + 1) / ny;
              for (let c = 0; c < nx; c++) {
                const u0 = c / nx, u1 = (c + 1) / nx;
                const k00 = (r * stride + c) * 3, k10 = k00 + 3;
                const k01 = ((r + 1) * stride + c) * 3, k11 = k01 + 3;
                const qd = gTongue.quads[qi++];
                qd.p[0] = pts[k00]; qd.p[1] = pts[k00 + 1];
                qd.p[2] = pts[k10]; qd.p[3] = pts[k10 + 1];
                qd.p[4] = pts[k11]; qd.p[5] = pts[k11 + 1];
                qd.p[6] = pts[k01]; qd.p[7] = pts[k01 + 1];
                qd.t[0] = u0; qd.t[1] = v0;
                qd.t[2] = u1; qd.t[3] = v0;
                qd.t[4] = u1; qd.t[5] = v1;
                qd.t[6] = u0; qd.t[7] = v1;
                qd.z = 0.25 * (pts[k00 + 2] + pts[k10 + 2] + pts[k11 + 2] + pts[k01 + 2]);
              }
            }
            gTongue.quads.sort((a, b) => a.z - b.z);
            const pos = gTongue.mesh.pos, uv = gTongue.mesh.uv;
            for (let i = 0; i < gTongue.nq; i++) {
              const qd = gTongue.quads[i], o = i * 8;
              pos.set(qd.p, o); uv.set(qd.t, o);
            }
            uploadPos(gTongue.mesh); uploadUV(gTongue.mesh);
          }

          // 3) 构建下排真 3D 马蹄牙弓，并与 3D 舌头按真实 3D 深度 z 归并分段绘制
          if (jLower && aLoTeeth > 0.004) {
            const loH = M3.lowerH ?? 68.0;
            buildJaw(jLower, {
              isUpper: false, archAng: angMax, rx: rxLo, rz: rzLo, zFront: zFrontLo, backTaper, xOff: dxJaw,
              yGum: yTipLo + loH, yTip: yTipLo, thkFront: thkFrontLo, thkBack,
              hingeLift: jawDrop * (M3.hingeBack ?? 0.0),
            }, sy, cy, sp, cp, cpHead, zPiv);
          }
          if (jLower && aLoTeeth > 0.004 && gTongue) {
            let il = 0, it = 0;
            const nl = jLower.nq, nt = gTongue.nq, ql = jLower.quads, qt = gTongue.quads;
            while (il < nl || it < nt) {
              if (it >= nt || (il < nl && ql[il].z <= qt[it].z)) {
                const s0 = il;
                while (il < nl && (it >= nt || ql[il].z <= qt[it].z)) il++;
                drawJawRange(jLower, tLower, aLoTeeth, s0, il - s0);
              } else {
                const s0 = it;
                while (it < nt && (il >= nl || qt[it].z < ql[il].z)) it++;
                drawJawRange(gTongue, tTongue, ia, s0, it - s0);
              }
            }
          } else if (gTongue) {
            drawJawRange(gTongue, tTongue, ia, 0, gTongue.nq);
          } else if (jLower && aLoTeeth > 0.004) {
            drawJawRange(jLower, tLower, aLoTeeth, 0, jLower.nq);
          }

          // 4) 上排真 3D 马蹄牙弓（颅骨水平刚体＋小嘴唇包隐牙＋表情露牙上限，含真牙冠比例后槽牙与白狐小虎牙）
          if (jUpper && aUpTeeth > 0.004) {
            const upH = M3.upperH ?? 64.0;
            buildJaw(jUpper, {
              isUpper: true, archAng: angMax, rx: rx, rz: rz, zFront: M3.zFrontUp ?? -3.5, backTaper,
              yGum: yTipUp - upH, yTip: yTipUp, thkFront: M3.frontThk ?? 6.0, thkBack,
              fangPos: M3.fangPos ?? 0.34, fangDrop: M3.fangDrop ?? 2.6,
            }, sy, cy, sp, cp, cpHead, zPiv);
            drawJawRange(jUpper, tUpper, aUpTeeth, 0, jUpper.nq);
          }
        };
      }
    }
    return km;
  }

  return { makeKeyEye, makeKeyMouth };
}
