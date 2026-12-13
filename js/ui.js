// 操作パネル（設定の表示と保存・表情のボタン・OBS 用の URL）。avatar.js から分けた（Unlimited のリファクタリングの段階 1。中身は変えていない）。
// env: avatar.js の値と関数（$・EX_KEYS・HAT_SWAY・IRIS_DIFF・KM_SHAPE・KM_SHAPE_INIT・KM_SHAPE_KEY・KM_SHAPE_KEYS・LAYERS・LS・MODEL_NAME・P_OF・ST・URLSET・USER・VIEW・act・actStop・blink・body・clamp・cur・diffW・ex・exFrom・eyeTune・keyMouth・lipNow・lipSet・model・parts・previewMotion・q・restMouth・startCamera・startMic・status・step・stopMic・target・tune・urlNum）、そのときの値（getter）: EXPR・EYE_TUNE・PARAMS・PHYS・PHYS_BY_LAYER・PHYS_SLIDERS・TUNE・USER_ITEMS
export function setupUI(env) {
  const { $, EX_KEYS, HAS_HAND_RIG, HAT_SWAY, IRIS_DIFF, KM_SHAPE, KM_SHAPE_INIT, KM_SHAPE_KEY, KM_SHAPE_KEYS, LAYERS, LS, MODEL_NAME, P_OF, SECURE_CFG, ST, URLSET, USER, VIEW, WD_CFG, WD_STATE, act, actStop, blink, body, clamp, cur, diffW, ex, exFrom, eyeTune, getWdSync, handAPI, i18n, keyMouth, lipNow, lipSet, model, onWardrobeChange, parts, previewMotion, q, restMouth, setWardrobe, setWdSync, startCamera, startMic, status, step, stopMic, target, tune, urlNum } = env;
  const { t, exprLabel, vowelLabel, getLang, setLang, onLangChange, DIRS_LABELS } = i18n;
  const isShowcase = !!(SECURE_CFG && SECURE_CFG.showcase);
  if (isShowcase) document.body.classList.add('showcase');
  if (SECURE_CFG && SECURE_CFG.allowCamera === false) document.body.classList.add('no-camera');
  if (SECURE_CFG && SECURE_CFG.allowMic === false) document.body.classList.add('no-mic');
  const langUpdaters = [];
  const onLang = (fn) => { langUpdaters.push(fn); fn(); };
  onLangChange(() => { for (const fn of langUpdaters) fn(); });
  if ($('#langbtn')) $('#langbtn').addEventListener('click', () => setLang(getLang() === 'zh' ? 'ja' : 'zh'));
  // ---- UI --------------------------------------------------------------------
  function setExpr(name) {
    if (!env.EXPR[name]) return;
    if (name !== ST.exprName) {
      for (const k of EX_KEYS) exFrom[k] = env.EXPR[ST.exprName][k] || 0;
      ST.exprPrev = ST.exprName; ST.exprT0 = ST.nowT;
      // 瞳の絵が替わる表情は、まばたきの間に替える（開いたまま絵が溶けて替わるのを見せない）
      const irisSet = (e) => (e.diffs || []).filter((d) => IRIS_DIFF.test(d)).join();
      if (tune.exprLive > 0 && ST.mode !== 'manual' && irisSet(env.EXPR[name]) !== irisSet(env.EXPR[ST.exprName]) && !blink.steps) blink.next = ST.nowT;
    }
    ST.exprName = name;
    for (const b of document.querySelectorAll('#exprs button')) b.classList.toggle('on', b.dataset.name === name);
  }
  ST.lastLive = 'mouse';   // 手で止める前の動かし方（「止めるのをやめる」で戻る先）
  function updateModeStatus() {
    if (ST.mode === 'camera') { if (ST.camReady) status(t('status.camReady')); return; }
    status({ mouse: t('status.mouse'), demo: t('status.demo'), manual: t('status.manual') }[ST.mode] || '');
  }
  onLang(updateModeStatus);
  function setMode(m) {
    if (ST.mode === 'demo' && m !== 'demo') setExpr('通常');   // おまかせ（ひとり芝居）が出していた表情を、残さない
    ST.mode = m;
    if (m !== 'manual') ST.lastLive = m;
    for (const o of document.querySelectorAll('#dirs button')) o.classList.remove('on');
    ST.idle = !(m === 'manual' && ST.fixed);
    for (const b of document.querySelectorAll('#modes button')) b.classList.toggle('on', b.dataset.mode === m);
    document.body.classList.toggle('mode-camera', m === 'camera');   // トラッキング・鏡映し・確認の小窓の切り替えは、カメラのときだけ出す
    document.body.classList.toggle('mode-manual', m === 'manual');   // 「止めるのをやめる」は、手で止めているときだけ出す
    if (m === 'camera') startCamera();   // 確認の小窓は、CSS で、カメラのときだけ出る（body.mode-camera.cam-live）
    else updateModeStatus();
    if (m !== 'demo' && act.on) actStop();
    if (m === 'demo') act.t0 = null;
  }
  function buildSliders(root, list, store, onInput) {
    for (const p of list) {
      const l = document.createElement('label');
      l.className = 'sl';
      const step = p.step || (p.max - p.min) / 200;
      const lbl = p.i18nKey ? t(p.i18nKey) : p.label;
      l.innerHTML = `<span${p.i18nKey ? ` data-i18n="${p.i18nKey}"` : ''}>${lbl}</span><input type="range" min="${p.min}" max="${p.max}" step="${step}" value="${store[p.key]}"><span></span>`;
      const inp = l.children[1], val = l.children[2];
      const show = () => { val.textContent = p.fmt ? p.fmt(+inp.value) : (+inp.value).toFixed(p.max > 5 ? 0 : 2); };
      inp.addEventListener('input', () => { store[p.key] = +inp.value; show(); if (onInput) onInput(); });
      show();
      p.input = inp; p.show = show;
      root.appendChild(l);
    }
  }
  const pct = (v) => Math.round(v * 100) + '%';
  // ---- 操作パネルの「折りたたみの項目」（好みに合わせる・キャラを作る人向けと、その中の項目）。ふだんは閉じておき、開閉はブラウザに覚えさせる
  const SEC_KEY = 'keshin2d.ui.sections.v1';
  ST.secOpen = {};
  try { ST.secOpen = JSON.parse(localStorage.getItem(SEC_KEY) || '{}'); } catch (e) { /* 保存が使えない環境では全部閉じたまま */ }
  // （<details> は使わない。全部を閉じた状態で、ヘッドレス Chrome での撮影が固まった）
  function wireSection(d) {
    const set = (on) => d.classList.toggle('open', on);
    const byUrl = (q.get('open') || '').split(',').includes(d.dataset.sec);   // URL の open=prefs,export でも開ける（確認用）
    const defOpen = d.dataset.sec === 'prefs' && !(d.dataset.sec in ST.secOpen);
    set(defOpen || !!ST.secOpen[d.dataset.sec] || byUrl);
    if (byUrl) for (let p = d.parentElement.closest('.sec'); p; p = p.parentElement.closest('.sec')) p.classList.add('open');   // 中の項目を開くときは、外側も開く
    d.querySelector('.sechead').addEventListener('click', () => {
      set(!d.classList.contains('open'));
      ST.secOpen[d.dataset.sec] = d.classList.contains('open');
      try { localStorage.setItem(SEC_KEY, JSON.stringify(ST.secOpen)); } catch (e) { /* 保存できなくても動作は続ける */ }
    });
  }
  for (const d of document.querySelectorAll('.sec')) wireSection(d);
  function uiSection(id, titleKey, titleVars) {
    const d = document.createElement('div'); d.className = 'sec'; d.dataset.sec = id;
    const hd = document.createElement('button'); hd.className = 'sechead';
    onLang(() => { hd.textContent = t(titleKey, titleVars); });
    d.appendChild(hd);
    const body = document.createElement('div'); body.className = 'secbody'; d.appendChild(body);
    ($('#sections') || $('#ui')).appendChild(d);
    wireSection(d);
    return body;
  }
  const secManual = document.querySelector('.sec[data-sec="manual"]');
  buildSliders($('#sliders'), env.PARAMS, target, () => { if (ST.mode !== 'manual') setMode('manual'); });
  // 調整値はブラウザに保存する（次に開いたときも同じ値で動く）
  const TUNE_KEY = MODEL_NAME + '.tune.v1';
  try { const saved = JSON.parse(localStorage.getItem(TUNE_KEY) || '{}'); for (const t of env.TUNE) if (typeof saved[t.key] === 'number') tune[t.key] = clamp(saved[t.key], t.min, t.max); } catch (e) { /* 保存が使えない環境では既定値のまま */ }
  for (const t of env.TUNE) tune[t.key] = urlNum('tune', t.key, tune[t.key], t.min, t.max);   // URL の set=（OBS 用の URL）
  const saveTune = () => { try { localStorage.setItem(TUNE_KEY, JSON.stringify(tune)); } catch (e) { /* 保存できなくても動作は続ける */ } };
  const PREF_RESETS = [];   // 「好みを全部もとに戻す」が呼ぶ、項目ごとの戻し方
  // ---- 好みに合わせる: 動きの好み（揺れ・体・瞳）。キャラの初期の動きに対する割合で決める。値はモデルごとにブラウザへ保存する
  const USER_KEY = MODEL_NAME + '.user.v1';
  try {
    const saved = JSON.parse(localStorage.getItem(USER_KEY) || '{}');
    for (const u of env.USER_ITEMS) if (typeof saved[u.key] === 'number') USER[u.key] = clamp(saved[u.key], u.min, u.max);
    for (const p of env.PHYS) if (typeof (saved.phys || {})[p.id] === 'number') p.ug = clamp(saved.phys[p.id], 0, 2);
  } catch (e) { /* 保存が使えない環境では 100% のまま */ }
  for (const u of env.USER_ITEMS) USER[u.key] = urlNum('user', u.key, USER[u.key], u.min, u.max);
  for (const p of env.PHYS) p.ug = urlNum('uphys', p.id, p.ug, 0, 2);
  const saveUser = () => { try { const o = Object.assign({ phys: {} }, USER); for (const p of env.PHYS) o.phys[p.id] = p.ug; localStorage.setItem(USER_KEY, JSON.stringify(o)); } catch (e) { /* 保存できなくても動作は続ける */ } };
  {
    const root = $('#p_feel');
    root.insertAdjacentHTML('beforeend', '<h3 data-i18n="feel.title"></h3>');
    const PRESETS = [['feel.calm', { sway: 0.5, body: 0.6, puru: 0.6 }], ['feel.normal', { sway: 1, body: 1, puru: 1 }], ['feel.lively', { sway: 1.5, body: 1.4, puru: 1.4 }]];
    const row = document.createElement('div'); row.className = 'row'; row.id = 'presets'; row.style.marginBottom = '6px'; root.appendChild(row);
    const mark = () => { for (const b of row.querySelectorAll('button[data-i]')) b.classList.toggle('on', env.USER_ITEMS.every((u) => Math.abs(USER[u.key] - PRESETS[+b.dataset.i][1][u.key]) < 0.005)); };
    const setAll = (o) => { for (const u of env.USER_ITEMS) { USER[u.key] = o[u.key]; u.input.value = o[u.key]; u.show(); } saveUser(); mark(); };
    // 揺れ方の違いは、キャラが動いたときにしか見えない。まとめボタンを押したとき・つまみを離したときに、ためしの動き（左右に振って、うなずく）を入れる
    PRESETS.forEach(([key], i) => { const b = document.createElement('button'); b.dataset.i18n = key; b.textContent = t(key); b.dataset.i = i; b.addEventListener('click', () => { setAll(PRESETS[i][1]); previewMotion(); }); row.appendChild(b); });
    const pv = document.createElement('button'); pv.id = 'feelpreview'; pv.className = 'ghost'; pv.dataset.i18n = 'feel.preview'; pv.dataset.i18nTitle = 'feel.preview.title'; pv.textContent = t('feel.preview');
    pv.title = t('feel.preview.title');
    pv.addEventListener('click', previewMotion); row.appendChild(pv);
    for (const u of env.USER_ITEMS) u.fmt = pct;
    buildSliders(root, env.USER_ITEMS, USER, () => { saveUser(); mark(); });
    for (const u of env.USER_ITEMS) u.input.addEventListener('change', previewMotion);   // つまみを離したとき
    const note = document.createElement('div'); note.className = 'hint'; note.dataset.i18n = 'feel.note'; note.textContent = t('feel.note');
    root.appendChild(note);
    mark();
    PREF_RESETS.push(() => setAll(PRESETS[1][1]));
    // このキャラの飾り（model.json の physics。キャラごとに、数も名前も違う）を、1 つずつ決められる。無いキャラには、この欄そのものを出さない
    const uiPhys = env.PHYS.filter((p) => !p.uiHide);
    if (uiPhys.length) {
      const tg = document.createElement('button'); tg.id = 'physuser'; tg.className = 'ghost'; tg.style.marginTop = '4px';
      const box = document.createElement('div'); box.id = 'physuserbox'; box.style.display = 'none';
      const lists = uiPhys.map((p) => ({ p, it: { key: 'ug', label: p.label || p.id, min: 0, max: 2, def: 1, step: 0.05, fmt: pct } }));
      for (const { p, it } of lists) { buildSliders(box, [it], p, saveUser); it.input.addEventListener('change', previewMotion); }
      let open = false;
      const show = () => { box.style.display = open ? '' : 'none'; tg.textContent = (open ? '▾ ' : '▸ ') + t('feel.physToggle', { n: uiPhys.length }); };
      tg.addEventListener('click', () => { open = !open; show(); });
      root.appendChild(tg); root.appendChild(box); onLang(show);
      PREF_RESETS.push(() => { for (const { p, it } of lists) { p.ug = 1; it.input.value = 1; it.show(); } saveUser(); });
    }
  }
  // 9 方向ボタン。押すと、顔をその向きの「上限いっぱい」で止める（マウス追従などは止まる）。
  // 止めたまま下の上限スライダーを動かすと、その場で顔が変わるので、崩れない所まで下げて決められる
  {
    const root = $('#p_limits');
    root.insertAdjacentHTML('beforeend', '<h3 data-i18n="limits.title"></h3>');
    const note = document.createElement('div');
    note.dataset.i18n = 'limits.note'; note.textContent = t('limits.note');
    note.className = 'hint'; note.style.cssText = 'margin:0 0 6px';
    root.appendChild(note);
    const grid = document.createElement('div');
    grid.id = 'dirs';
    grid.style.cssText = 'display:grid;grid-template-columns:repeat(3,54px);gap:4px;margin-bottom:8px';
    const DIRS = [[-1, 1], [0, 1], [1, 1], [-1, 0], [0, 0], [1, 0], [-1, -1], [0, -1], [1, -1]];
    const dirBtns = [];
    DIRS.forEach(([dx, dy], idx) => {
      const b = document.createElement('button');
      b.style.cssText = 'padding:6px 0;text-align:center';
      b.addEventListener('click', () => {
        setMode('manual');
        const set = { yaw: dx * 30, pitch: dy * 25, roll: 0, bodyX: 0 };
        for (const pr of env.PARAMS) if (pr.key in set) { target[pr.key] = set[pr.key]; pr.input.value = set[pr.key]; pr.show(); }
        for (const o of grid.children) o.classList.toggle('on', o === b);
      });
      grid.appendChild(b); dirBtns.push(b);
    });
    onLang(() => { const L = DIRS_LABELS[getLang()] || DIRS_LABELS.zh; dirBtns.forEach((b, i) => { b.textContent = L[i]; b.title = L[i]; }); });
    root.appendChild(grid);
    const LIMITS = env.TUNE.slice(0, 4);   // 左右・上・下・かしげの上限
    buildSliders(root, LIMITS, tune, saveTune);
    const back = document.createElement('button');
    back.id = 'dirback'; back.dataset.i18n = 'limits.back'; back.dataset.i18nTitle = 'limits.back.title'; back.textContent = t('limits.back'); back.style.marginTop = '6px';
    back.title = t('limits.back.title');
    back.addEventListener('click', () => setMode(ST.lastLive));
    root.appendChild(back);
    PREF_RESETS.push(() => { for (const t of LIMITS) { tune[t.key] = t.def; t.input.value = t.def; t.show(); } saveTune(); });
  }
  buildSliders($('#tune'), env.TUNE.slice(4), tune, saveTune);   // 残りは「キャラを作る人向け」
  {
    const b = document.createElement('button');
    b.dataset.i18n = 'tune.reset'; b.textContent = t('tune.reset');
    b.style.marginTop = '6px';
    b.addEventListener('click', () => { for (const t of env.TUNE) { tune[t.key] = t.def; t.input.value = t.def; t.show(); } saveTune(); });
    $('#tune').appendChild(b);
  }
  // ---- 揺れ物（model.json の physics があるモデルだけ）。値はモデルごとにブラウザへ保存する（モデルの初期値が変わったら、前に保存した値は使わない。瞳の動きと同じ）。
  // 前は、初期値が変わっても、ブラウザに残った前の値が優先され、モデルを作り直しても、その人の画面では動きが変わらなかった
  ST.physHash = 0; for (const ch of JSON.stringify(env.PHYS.map((s) => [s.id, s.type, s.def]))) ST.physHash = (ST.physHash * 31 + ch.charCodeAt(0)) >>> 0;
  const PHYS_KEY = MODEL_NAME + '.phys.v1.' + ST.physHash.toString(36);
  if (env.PHYS.length) {
    try {
      const saved = JSON.parse(localStorage.getItem(PHYS_KEY) || '{}');
      for (const s of env.PHYS) for (const sl of env.PHYS_SLIDERS) { const v = (saved[s.id] || {})[sl.key]; if (typeof v === 'number') s[sl.key] = clamp(v, sl.min, sl.max); }
    } catch (e) { /* 保存が使えない環境では初期値のまま */ }
    for (const s of env.PHYS) for (const sl of env.PHYS_SLIDERS) { const v = ((URLSET.phys || {})[s.id] || {})[sl.key]; if (typeof v === 'number' && isFinite(v)) s[sl.key] = clamp(v, sl.min, sl.max); }   // URL の set=
    const physOut = () => { const o = {}; for (const s of env.PHYS) { o[s.id] = {}; for (const sl of env.PHYS_SLIDERS) o[s.id][sl.key] = Math.round(s[sl.key] * 100) / 100; } return o; };
    const savePhys = () => { try { localStorage.setItem(PHYS_KEY, JSON.stringify(physOut())); } catch (e) { /* 同上 */ } };
    model.physicsOut = physOut;
    const root = uiSection('physics', 'sec.physics', { n: env.PHYS.filter((p) => !p.uiHide).length });   // 1 つずつの名前（model.json の physics の label）は、下の各行に出す
    const lists = [];
    for (const s of env.PHYS) {
      if (s.uiHide) continue;
      const ttl = document.createElement('div'); ttl.textContent = s.label || s.id; ttl.style.cssText = 'margin-top:6px;color:#cfd3e0';
      root.appendChild(ttl);
      const list = env.PHYS_SLIDERS.map((sl) => Object.assign({}, sl));
      buildSliders(root, list, s, savePhys);
      lists.push([s, list]);
    }
    const b = document.createElement('button');
    b.dataset.i18n = 'phys.reset'; b.textContent = t('phys.reset'); b.style.marginTop = '6px';
    b.addEventListener('click', () => { for (const [s, list] of lists) for (const sl of list) { s[sl.key] = s.def[sl.key]; sl.input.value = s[sl.key]; sl.show(); } savePhys(); });
    root.appendChild(b);
  }
  // ---- 瞳の動き。値はモデルごとにブラウザへ保存する（モデルの初期値が変わったら、前に保存した値は使わない）
  {
    let hsh = 0; for (const ch of JSON.stringify(env.EYE_TUNE.map((t) => t.def))) hsh = (hsh * 31 + ch.charCodeAt(0)) >>> 0;
    const EKEY = MODEL_NAME + '.eye.v1.' + hsh.toString(36);
    try { const saved = JSON.parse(localStorage.getItem(EKEY) || '{}'); for (const t of env.EYE_TUNE) if (typeof saved[t.key] === 'number') eyeTune[t.key] = clamp(saved[t.key], t.min, t.max); } catch (e) { /* 保存が使えない環境では初期値のまま */ }
    for (const t of env.EYE_TUNE) if (q.has(t.key)) eyeTune[t.key] = +q.get(t.key);
    for (const t of env.EYE_TUNE) eyeTune[t.key] = urlNum('eye', t.key, eyeTune[t.key], t.min, t.max);   // URL の set=
    const saveEye = () => { try { localStorage.setItem(EKEY, JSON.stringify(eyeTune)); } catch (e) { /* 同上 */ } };
    const root = uiSection('eye', 'sec.eye');
    const note = document.createElement('div');
    note.dataset.i18n = 'eye.note'; note.textContent = t('eye.note');
    note.style.cssText = 'color:#9aa0b0;margin-bottom:6px';
    root.appendChild(note);
    const bb = document.createElement('button'); bb.id = 'blinkNow'; bb.dataset.i18n = 'eye.blink'; bb.textContent = t('eye.blink'); bb.style.marginBottom = '6px';
    bb.addEventListener('click', () => { if (ST.mode === 'manual' || ST.mode === 'camera') setMode('mouse'); if (!blink.steps) blink.next = 0; });
    root.appendChild(bb);
    buildSliders(root, env.EYE_TUNE, eyeTune, saveEye);
    const b = document.createElement('button');
    b.dataset.i18n = 'eye.reset'; b.textContent = t('eye.reset'); b.style.marginTop = '6px';
    b.addEventListener('click', () => { for (const t of env.EYE_TUNE) { eyeTune[t.key] = t.def; t.input.value = t.def; t.show(); } saveEye(); });
    root.appendChild(b);
  }
  // ---- 母音の口の大きさ（好みに合わせる）。母音を選ぶと、その形のまま口が止まり、スライダーで形を決められる
  ST.vowelsOut = null;   // 「OBS 用の URL」に入れる、母音の形（初期値と違う物だけ）
  {
    const root = $('#vowels');
    root.insertAdjacentHTML('beforeend', '<h3 data-i18n="vowels.title"></h3>');
    const note = document.createElement('div'); note.className = 'hint'; note.style.cssText = 'margin:0 0 6px';
    note.dataset.i18n = 'vowels.note'; note.textContent = t('vowels.note');
    root.appendChild(note);
    const row = document.createElement('div'); row.className = 'row'; row.id = 'vowelrow'; root.appendChild(row);
    const box = document.createElement('div'); box.style.marginTop = '6px'; root.appendChild(box);
    const S_KEYS = KM_SHAPE_KEYS, S_VAL = KM_SHAPE, S_INIT = KM_SHAPE_INIT, S_STORE = KM_SHAPE_KEY;
    const saveShapes = () => { try { localStorage.setItem(S_STORE, JSON.stringify(S_VAL)); } catch (e) { /* 保存できなくても動作は続ける */ } };
    const shapesOut = () => { const o = {}; for (const v of LS.VOWELS) { o[v] = {}; for (const k of S_KEYS) o[v][k.key] = Math.round(S_VAL[v][k.key] * 100) / 100; } return o; };
    model.keyMouthShapesOut = shapesOut;
    ST.vowelsOut = () => { const o = {}; for (const v of LS.VOWELS) for (const k of S_KEYS) if (Math.abs(S_VAL[v][k.key] - S_INIT[v][k.key]) > 1e-6) (o[v] = o[v] || {})[k.key] = Math.round(S_VAL[v][k.key] * 1000) / 1000; return o; };
    const groups = {}, btns = {};
    const pick = (v) => {
      ST.shapeEdit = ST.shapeEdit === v ? '' : v;
      if (!ST.shapeEdit && !ST.micOn) restMouth();
      for (const k of LS.VOWELS) { const on = k === ST.shapeEdit; btns[k].classList.toggle('on', on); groups[k].el.style.display = on ? '' : 'none'; }
    };
    const rBtns = {};
    for (const v of LS.VOWELS) {
      const b = document.createElement('button'); b.addEventListener('click', () => pick(v)); row.appendChild(b); btns[v] = b;
      const el = document.createElement('div'); el.style.display = 'none'; box.appendChild(el);
      const list = S_KEYS.map((k) => Object.assign({}, k, k.key !== 'y' ? { fmt: pct } : {}));
      buildSliders(el, list, S_VAL[v], saveShapes);
      const resetOne = () => { for (const k of list) { S_VAL[v][k.key] = S_INIT[v][k.key]; k.input.value = S_VAL[v][k.key]; k.show(); } };
      const r = document.createElement('button'); r.style.marginTop = '4px';
      r.addEventListener('click', () => { resetOne(); saveShapes(); });
      el.appendChild(r); rBtns[v] = r;
      groups[v] = { el, resetOne };
    }
    onLang(() => { for (const v of LS.VOWELS) { btns[v].textContent = vowelLabel(v); rBtns[v].textContent = t('vowels.resetOne', { v: vowelLabel(v) }); } });
    PREF_RESETS.push(() => { for (const v of LS.VOWELS) groups[v].resetOne(); saveShapes(); });
    if (ST.shapeEdit) { const v = ST.shapeEdit; ST.shapeEdit = ''; if (btns[v]) pick(v); }
  }
  // ---- マイクの口パク（好みに合わせる）。値はブラウザに保存する（キャラではなく、話す人とマイクに付く値）
  {
    const root = $('#p_lip');
    root.insertAdjacentHTML('beforeend', '<h3 data-i18n="lip.title"></h3>');
    const LIP_ITEMS = [
      { key: 'gain', label: '口パクの大きさ', i18nKey: 'lip.gain', min: 0.3, max: 3, def: 1, fmt: pct },
      { key: 'gate', label: '小さい音を無視', i18nKey: 'lip.gate', min: 0.002, max: 0.06, def: 0.012, fmt: (v) => v.toFixed(3) },
      { key: 'scale', label: '声の高さ', i18nKey: 'lip.scale', min: 0.85, max: 1.5, def: 1.15 },
    ];
    buildSliders(root, LIP_ITEMS, lipSet, () => LS.saveSettings(lipSet));
    PREF_RESETS.push(() => { for (const k of LIP_ITEMS) { lipSet[k.key] = k.def; k.input.value = k.def; k.show(); } LS.saveSettings(lipSet); });
    const note = document.createElement('div'); note.className = 'hint';
    note.dataset.i18n = 'lip.note'; note.textContent = t('lip.note');
    root.appendChild(note);
    const row = document.createElement('div'); row.className = 'row'; row.style.marginTop = '6px';
    const info = document.createElement('div'); info.id = 'lipinfo'; info.className = 'hint'; info.style.minHeight = '1.5em';
    const showCal = () => { const c = lipSet.centers || {}; info.textContent = t('lip.calPrefix') + (LS.VOWELS.filter((v) => c[v]).map((v) => vowelLabel(v)).join(' ') || t('lip.calNone')); };
    const wait = (ms) => new Promise((r) => setTimeout(r, ms));
    let busy = false;
    const learn = async (list, btn) => {
      if (busy) return;
      busy = true; btn.classList.add('on');
      try {
        if (!ST.lip) { $('#mic').checked = true; await startMic(); }
        if (!ST.lip) { info.textContent = t('lip.noMic'); return; }
        for (let i = 0; i < list.length; i++) {
          const v = list[i], cnt = list.length > 1 ? '（' + (i + 1) + ' / ' + list.length + '）' : '';
          let r = null;
          for (let k = 0; k < 2 && !r && ST.lip; k++) {
            info.textContent = t('lip.prompt', { retry: k ? t('lip.retry') : '', v: vowelLabel(v), cnt });
            await wait(700);
            if (ST.lip) r = await ST.lip.calibrate(v, 1300);
          }
          if (!r) { info.textContent = t('lip.fail', { v: vowelLabel(v) }); return; }
        }
        showCal();
      } finally { busy = false; btn.classList.remove('on'); }
    };
    const wiz = document.createElement('button'); wiz.id = 'lipwiz'; wiz.dataset.i18n = 'lip.wiz'; wiz.dataset.i18nTitle = 'lip.wiz.title'; wiz.textContent = t('lip.wiz');
    wiz.title = t('lip.wiz.title');
    wiz.addEventListener('click', () => learn(LS.VOWELS, wiz));
    row.appendChild(wiz);
    const row2 = document.createElement('div'); row2.className = 'row hint'; row2.style.gap = '2px';
    const r2lbl = document.createElement('span'); r2lbl.dataset.i18n = 'lip.relearn'; r2lbl.textContent = t('lip.relearn');
    row2.appendChild(r2lbl);
    const reBtns = {};
    for (const v of LS.VOWELS) {
      const b = document.createElement('button'); b.className = 'ghost mini';
      b.addEventListener('click', () => learn([v], b));
      row2.appendChild(b); reBtns[v] = b;
    }
    const clr = document.createElement('button'); clr.dataset.i18n = 'lip.forget'; clr.textContent = t('lip.forget'); clr.className = 'ghost';
    clr.addEventListener('click', () => { lipSet.centers = null; LS.saveSettings(lipSet); showCal(); });
    row.appendChild(clr);
    root.appendChild(row); root.appendChild(row2); root.appendChild(info);
    onLang(() => { for (const v of LS.VOWELS) { reBtns[v].textContent = vowelLabel(v); reBtns[v].title = t('lip.relearnOne', { v: vowelLabel(v) }); } showCal(); });
    // 口のデモ（音は出さない）: 「口パクデモ」は、ふだんの画面に置く。「あいうえお」は、母音の口の大きさの所に置く
    const demos = $('#demos');
    const talk = document.createElement('button'); talk.id = 'talkdemo'; talk.dataset.i18n = 'lip.talkDemo'; talk.dataset.i18nTitle = 'lip.talkDemo.title'; talk.textContent = t('lip.talkDemo');
    talk.title = t('lip.talkDemo.title');
    const showTalk = () => talk.classList.toggle('on', ST.talkDemo >= 0);
    talk.addEventListener('click', () => { if (ST.talkDemo >= 0) { ST.talkDemo = -1; if (!ST.micOn) restMouth(); } else ST.talkDemo = performance.now() / 1000; showTalk(); });
    demos.appendChild(talk); showTalk();
    const demo = document.createElement('button'); demo.id = 'aiueo'; demo.dataset.i18n = 'lip.aiueo'; demo.dataset.i18nTitle = 'lip.aiueo.title'; demo.textContent = t('lip.aiueo');
    demo.title = t('lip.aiueo.title');
    demo.addEventListener('click', () => { ST.talkDemo = -1; showTalk(); ST.lipDemo = performance.now() / 1000; });
    const vr = $('#vowelrow');
    if (vr) { demo.className = 'ghost'; vr.appendChild(demo); } else demos.appendChild(demo);
  }
  // ---- 「好みを全部もとに戻す」（動きの好み・向きの上限・マイクの口パクの 3 本・母音の口の大きさ。覚えた声は、消さない）
  {
    const b = document.createElement('button'); b.id = 'prefreset'; b.className = 'wide'; b.dataset.i18n = 'prefs.resetAll'; b.dataset.i18nTitle = 'prefs.resetAll.title'; b.textContent = t('prefs.resetAll');
    b.title = t('prefs.resetAll.title');
    b.style.marginTop = '14px';
    b.addEventListener('click', () => { for (const f of PREF_RESETS) f(); });
    $('#p_reset').appendChild(b);
  }
  // ---- 調整した値を、キャラの設定ファイル（partsgen/chars/<キャラ名>/char.json）へ入れる形で書き出す
  {
    const root = uiSection('export', 'sec.export');
    const b = document.createElement('button');
    b.dataset.i18n = 'export.btn'; b.textContent = t('export.btn');
    let ta = null;
    const makeTa = () => {
      ta = document.createElement('textarea');
      ta.readOnly = true; ta.rows = 9; ta.spellcheck = false; ta.style.cssText = 'width:100%;box-sizing:border-box;margin-top:6px;font:11px/1.4 Consolas,monospace;background:#1b1c22;color:#e8e8ea;border:1px solid #474a58;border-radius:6px';
      root.insertBefore(ta, msg);
    };
    const msg = document.createElement('div'); msg.style.cssText = 'color:#9aa0b0;margin-top:4px';
    b.addEventListener('click', () => {
      const r2 = (v) => Math.round(v * 100) / 100;
      const pv = (k) => r2(ST.mode === 'manual' ? target[k] : P_OF[k].def);
      const o = { tune: {}, params: { mouthForm: pv('mouthForm'), mouthWidth: pv('mouthWidth') } };
      for (const t of env.TUNE) o.tune[t.key] = r2(tune[t.key]);
      if (LAYERS.some((L) => L.path === '頭/帽子') && !env.PHYS_BY_LAYER['帽子']) o.hat = { sway: r2(HAT_SWAY) };
      if (model.physicsOut) o.physics_tune = model.physicsOut();
      if (model.keyMouthShapesOut) o.keyMouthShapes = model.keyMouthShapesOut();
      o.eyeTune = {}; for (const t of env.EYE_TUNE) o.eyeTune[t.key] = r2(eyeTune[t.key]);
      if (!ta) makeTa();
      ta.value = JSON.stringify(o, null, 1); ta.select();
      const done = (ok) => { msg.textContent = (ok ? t('export.copied') : t('export.select')) + t('export.note'); };
      done(false);
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(ta.value).then(() => done(true), () => done(false));
    });
    root.appendChild(b); root.appendChild(msg);
  }
  // ---- 表情のボタン。よく使う物を上に並べ、残りは「ほかの表情」に入れる。上の物は、数字キー（1〜9・0）でも切り替えられる
  {
    const haveDiff = new Set(parts.filter((p) => p.diff).map((p) => p.diff));
    const usable = (n) => { const d = env.EXPR[n].diffs || []; return !d.length || (d.some((x) => haveDiff.has(x)) && d.every((x) => !/ハート|しいたけ|ぐるぐる/.test(x) || haveDiff.has(x))); };
    const names = Object.keys(env.EXPR).filter(usable);
    const want = ['通常', 'にこ', '笑顔', '照れ', '怒り', 'びっくり', '困り', 'ウインク'].filter((n) => names.includes(n));
    const favs = want.length >= 5 ? want : names.slice(0, 8);
    const xr = $('#exprs'), fr = xr.querySelector('.favs'), mr = xr.querySelector('.more');
    const exprBtns = [];
    const add = (name, root, key) => {
      const b = document.createElement('button');
      b.dataset.name = name;
      const sp = document.createElement('span'); b.appendChild(sp);
      if (key !== undefined) { const k = document.createElement('kbd'); k.textContent = key; b.appendChild(k); }
      b.addEventListener('click', () => setExpr(name));
      root.appendChild(b);
      exprBtns.push({ b, sp, name, key });
    };
    favs.forEach((n, i) => add(n, fr, i < 10 ? String((i + 1) % 10) : undefined));
    const rest = names.filter((n) => !favs.includes(n));
    for (const n of rest) add(n, mr);
    const tg = $('#exprtoggle'), OPEN_KEY = 'keshin2d.ui.exprs.v1';
    let open = false;
    try { open = localStorage.getItem(OPEN_KEY) === '1'; } catch (e) { /* 保存が使えない環境では閉じたまま */ }
    const show = () => {
      xr.classList.toggle('open', open);
      tg.textContent = open ? t('expr.less') : t('expr.more', { n: rest.length });
    };
    onLang(() => {
      for (const { b, sp, name, key } of exprBtns) {
        sp.textContent = exprLabel(name);
        if (key !== undefined) b.title = t('expr.keyTip', { k: key });
      }
      show();
    });
    tg.addEventListener('click', () => { open = !open; try { localStorage.setItem(OPEN_KEY, open ? '1' : '0'); } catch (e) { /* 同上 */ } show(); });
    if (!rest.length) tg.style.display = 'none';
  }
  // ---- 顶部功能分栏 Tabs（互动 / 动作 / 穿搭 / 设置）
  {
    const TAB_KEY = 'keshin2d.ui.tab.v1';
    const tabBtns = Array.from(document.querySelectorAll('#uitabs button[data-tab]'));
    const tabPanes = Array.from(document.querySelectorAll('.tabpane[data-pane]'));
    const actTabBtn = $('#tab-actions');
    if (actTabBtn) actTabBtn.hidden = !HAS_HAND_RIG;
    const wdTabBtn = $('#tab-wardrobe');
    if (wdTabBtn) wdTabBtn.hidden = !WD_CFG;
    const validTab = (id) => {
      if (id === 'actions' && !HAS_HAND_RIG) return 'play';
      if (id === 'wardrobe' && !WD_CFG) return 'play';
      return tabPanes.some((p) => p.dataset.pane === id) ? id : 'play';
    };
    const setTab = (id, save = true) => {
      const next = validTab(id);
      for (const b of tabBtns) {
        const on = b.dataset.tab === next;
        b.classList.toggle('on', on);
        b.setAttribute('aria-selected', on ? 'true' : 'false');
      }
      for (const p of tabPanes) p.classList.toggle('on', p.dataset.pane === next);
      if (save) try { localStorage.setItem(TAB_KEY, next); } catch (e) { /* ignore */ }
    };
    for (const b of tabBtns) b.addEventListener('click', () => setTab(b.dataset.tab, true));
    let initTab = 'play';
    try { const sv = localStorage.getItem(TAB_KEY); if (sv) initTab = sv; } catch (e) { /* ignore */ }
    const openQs = (q.get('open') || '').split(',').filter(Boolean);
    if (openQs.length) initTab = 'settings';
    if (q.get('tab')) initTab = q.get('tab');
    setTab(initTab, false);
    window.__setTab = (id) => setTab(id, false);
  }
  // ---- 独立动作 Tab（仅当模型提供 model.handRig 时显示）
  if (HAS_HAND_RIG && handAPI && $('#actions-wrap') && $('#actions')) {
    const wrap = $('#actions-wrap'), root = $('#actions');
    wrap.hidden = false;

    // 卡片 1：实时捕捉状态 + 一键开启手部捕捉
    const stCard = document.createElement('div'); stCard.className = 'card';
    const stHd = document.createElement('div'); stHd.className = 'card-hd';
    const stTtl = document.createElement('span'); stTtl.className = 'card-title'; stTtl.dataset.i18n = 'actions.stateCard';
    const stBadge = document.createElement('span'); stBadge.className = 'card-badge';
    stHd.appendChild(stTtl); stHd.appendChild(stBadge);
    stCard.appendChild(stHd);

    const stSum = document.createElement('div'); stSum.className = 'wd-summary';
    stCard.appendChild(stSum);

    const camBtn = document.createElement('button');
    camBtn.id = 'act-cam-btn'; camBtn.className = 'wide'; camBtn.dataset.i18n = 'actions.camBtn';
    camBtn.addEventListener('click', () => {
      if (ST.mode !== 'camera') setMode('camera');
      ST.setTrack('hand', true);
      const cb = document.querySelector('#trks input[data-trk="hand"]');
      if (cb) cb.checked = true;
    });
    stCard.appendChild(camBtn);

    const camTip = document.createElement('div'); camTip.className = 'hint'; camTip.dataset.i18n = 'actions.camTip';
    stCard.appendChild(camTip);
    root.appendChild(stCard);

    // 卡片 2：快捷手势（由同一套真实双面五指驱动）
    const prCard = document.createElement('div'); prCard.className = 'card';
    const prHd = document.createElement('div'); prHd.className = 'card-hd';
    const prTtl = document.createElement('span'); prTtl.className = 'card-title'; prTtl.dataset.i18n = 'actions.presets';
    prHd.appendChild(prTtl);
    prCard.appendChild(prHd);

    // 左/右/双手切换
    const sideRow = document.createElement('div'); sideRow.className = 'act-subrow';
    const sideLbl = document.createElement('span'); sideLbl.className = 'act-lbl'; sideLbl.dataset.i18n = 'actions.side';
    const sideSeg = document.createElement('div'); sideSeg.className = 'seg';
    const sideBtns = [];
    for (const [val, ik] of [['R', 'actions.sideR'], ['L', 'actions.sideL'], ['both', 'actions.sideBoth']]) {
      const b = document.createElement('button');
      b.dataset.hside = val; b.dataset.i18n = ik;
      b.addEventListener('click', () => handAPI.setPresetSide(val));
      sideSeg.appendChild(b); sideBtns.push({ b, val });
    }
    sideRow.appendChild(sideLbl); sideRow.appendChild(sideSeg);
    prCard.appendChild(sideRow);

    // 掌心 / 侧掌 / 掌背切换（真 3D 连续翻转）
    const faceRow = document.createElement('div'); faceRow.className = 'act-subrow';
    const faceLbl = document.createElement('span'); faceLbl.className = 'act-lbl'; faceLbl.dataset.i18n = 'actions.face';
    const faceSeg = document.createElement('div'); faceSeg.className = 'seg';
    const faceBtns = [];
    for (const [val, ik] of [[null, 'actions.faceAuto'], ['palm', 'actions.facePalm'], ['side', 'actions.faceSide'], ['back', 'actions.faceBack']]) {
      const b = document.createElement('button');
      b.dataset.hface = val || 'auto'; b.dataset.i18n = ik;
      b.addEventListener('click', () => handAPI.setFaceOverride(val));
      faceSeg.appendChild(b); faceBtns.push({ b, val });
    }
    faceRow.appendChild(faceLbl); faceRow.appendChild(faceSeg);
    prCard.appendChild(faceRow);

    // 3D 连续翻掌角度滑块（-180°..+180° 自由 360° 查看任意手势！）
    let yawInp = null, yawVal = null;
    if (handAPI.setYawOffset) {
      const yl = document.createElement('label'); yl.className = 'sl'; yl.style.marginTop = '7px';
      const ysp = document.createElement('span'); ysp.dataset.i18n = 'actions.yaw';
      yawInp = document.createElement('input'); yawInp.type = 'range'; yawInp.min = '-180'; yawInp.max = '180'; yawInp.step = '2'; yawInp.value = '0';
      yawVal = document.createElement('span'); yawVal.textContent = '0°';
      yawInp.addEventListener('input', () => { handAPI.setYawOffset(+yawInp.value); });
      yl.appendChild(ysp); yl.appendChild(yawInp); yl.appendChild(yawVal);
      prCard.appendChild(yl);
    }

    // 快捷姿势按钮网格
    const grid = document.createElement('div'); grid.className = 'act-grid';
    const prBtns = [];
    for (const pr of handAPI.PRESETS) {
      const b = document.createElement('button');
      b.dataset.hpreset = pr.id;
      const ic = document.createElement('span'); ic.textContent = pr.icon;
      const tx = document.createElement('span');
      b.appendChild(ic); b.appendChild(tx);
      b.addEventListener('click', () => {
        const curSt = handAPI.getStatus();
        handAPI.setPreset(curSt.preset === pr.id ? null : pr.id);
      });
      grid.appendChild(b);
      prBtns.push({ b, tx, pr });
    }
    prCard.appendChild(grid);

    // 复原按钮
    const rst = document.createElement('button');
    rst.className = 'wide act-reset'; rst.dataset.i18n = 'actions.reset';
    rst.addEventListener('click', () => handAPI.setPreset(null));
    prCard.appendChild(rst);

    // 保持姿势勾选
    const holdRow = document.createElement('div'); holdRow.className = 'row'; holdRow.style.marginTop = '8px';
    const holdLbl = document.createElement('label'); holdLbl.className = 'chk'; holdLbl.style.fontSize = '12px'; holdLbl.style.color = 'var(--dim)';
    const holdChk = document.createElement('input'); holdChk.type = 'checkbox'; holdChk.checked = true;
    holdChk.addEventListener('change', () => handAPI.setHold(holdChk.checked));
    const holdSp = document.createElement('span'); holdSp.dataset.i18n = 'actions.hold';
    holdLbl.appendChild(holdChk); holdLbl.appendChild(holdSp); holdRow.appendChild(holdLbl);
    prCard.appendChild(holdRow);

    root.appendChild(prCard);

    const syncHandUi = () => {
      const s = handAPI.getStatus();
      const ja = getLang() === 'ja';
      for (const it of sideBtns) it.b.classList.toggle('on', s.presetSide === it.val);
      for (const it of faceBtns) it.b.classList.toggle('on', s.faceOverride === it.val);
      for (const it of prBtns) it.b.classList.toggle('on', s.preset === it.pr.id);
      holdChk.checked = !!s.hold;
      if (yawInp && yawVal) {
        const yv = Math.round(s.yawOffset || 0);
        if (+yawInp.value !== yv) yawInp.value = String(yv);
        yawVal.textContent = yv + '°';
      }

      if (s.mode === 'camera') stSum.textContent = t('actions.stCam');
      else if (s.mode === 'hold_lost') stSum.textContent = t('actions.stHoldLost');
      else if (s.mode === 'preset' && s.preset) {
        const pr = handAPI.PRESETS.find((x) => x.id === s.preset);
        const pname = pr ? (ja ? pr.labelJa : pr.label) : s.preset;
        stSum.textContent = t('actions.stPreset', { name: pname });
      } else stSum.textContent = t('actions.stIdle');

      if (s.activeSides.length) {
        stBadge.textContent = s.activeSides.map((x) => {
          const fk = x.face === 'back' ? 'actions.backTag' : (x.face === 'side' ? 'actions.sideTag' : 'actions.palmTag');
          return (x.side === 'R' ? 'R:' : 'L:') + t(fk);
        }).join(' · ');
      } else {
        stBadge.textContent = ja ? '待機' : '待机';
      }
    };
    const syncHandLang = () => {
      const ja = getLang() === 'ja';
      for (const it of prBtns) it.tx.textContent = ja ? it.pr.labelJa : it.pr.label;
      syncHandUi();
    };
    handAPI.onChange(syncHandUi);
    onLang(syncHandLang);
    syncHandUi();
  }

  // ---- 换装与鞋袜（仅当 model.wardrobe 存在时渲染，卡片式清晰分区）
  if (WD_CFG && $('#wardrobe-wrap') && $('#wardrobe')) {
    const wrap = $('#wardrobe-wrap'), root = $('#wardrobe');
    wrap.hidden = false;
    const wdBtns = [];
    const wdHeaders = [];
    const hasRec = WD_CFG.slots.some((s) => (s.items || []).some((it) => it.recommended && Object.keys(it.recommended).length));

    // 顶部摘要 + 联动推荐卡片
    const sumCard = document.createElement('div'); sumCard.className = 'card';
    const sumBox = document.createElement('div'); sumBox.className = 'wd-summary';
    sumCard.appendChild(sumBox);
    let syncSpan = null;
    if (hasRec) {
      const syRow = document.createElement('div'); syRow.className = 'row wd-sync';
      const syLbl = document.createElement('label'); syLbl.className = 'chk';
      const syChk = document.createElement('input'); syChk.type = 'checkbox'; syChk.id = 'wdsync'; syChk.checked = getWdSync ? getWdSync() : true;
      syChk.addEventListener('change', () => { if (setWdSync) setWdSync(syChk.checked); });
      syncSpan = document.createElement('span');
      syLbl.appendChild(syChk); syLbl.appendChild(syncSpan); syRow.appendChild(syLbl);
      sumCard.appendChild(syRow);
    }
    root.appendChild(sumCard);

    for (const slot of WD_CFG.slots) {
      const card = document.createElement('div'); card.className = 'card wd-card';
      const hd = document.createElement('div'); hd.className = 'card-hd';
      const ttl = document.createElement('span'); ttl.className = 'card-title';
      const badge = document.createElement('span'); badge.className = 'card-badge';
      hd.appendChild(ttl); hd.appendChild(badge);
      card.appendChild(hd);
      wdHeaders.push({ ttl, badge, slot });
      const grid = document.createElement('div'); grid.className = 'wd-grid'; grid.dataset.slot = slot.id;
      const addBtn = (itemId, zh, ja, isNone) => {
        const b = document.createElement('button');
        b.dataset.slot = slot.id; b.dataset.item = itemId;
        if (isNone) b.className = 'wd-none';
        b.addEventListener('click', () => setWardrobe(slot.id, itemId, { applyRec: true }));
        grid.appendChild(b);
        wdBtns.push({ b, slotId: slot.id, itemId, zh, ja });
      };
      for (const it of slot.items || []) addBtn(it.id, it.label || it.id, it.labelJa || it.label || it.id, false);
      if (slot.allowNone) addBtn('none', slot.noneLabel || t('wardrobe.none'), slot.noneLabelJa || slot.noneLabel || 'なし', true);
      card.appendChild(grid);
      root.appendChild(card);
    }
    const updateSummary = () => {
      const ja = getLang() === 'ja';
      const partsTxt = [];
      for (const slot of WD_CFG.slots) {
        const curId = WD_STATE[slot.id];
        if (!curId || curId === 'none') {
          partsTxt.push(ja ? (slot.noneLabelJa || 'なし') : (slot.noneLabel || t('wardrobe.none')));
        } else {
          const it = (slot.items || []).find((x) => x.id === curId);
          if (it) partsTxt.push(ja ? (it.labelJa || it.label || it.id) : (it.label || it.id));
        }
      }
      sumBox.textContent = t('wardrobe.cur');
      const bEl = document.createElement('b');
      bEl.textContent = partsTxt.join(' · ');
      sumBox.appendChild(bEl);
    };
    const syncUi = () => {
      for (const it of wdBtns) it.b.classList.toggle('on', WD_STATE[it.slotId] === it.itemId);
      updateSummary();
    };
    const syncLang = () => {
      const ja = getLang() === 'ja';
      for (const { ttl, badge, slot } of wdHeaders) {
        ttl.textContent = ja ? (slot.labelJa || slot.label || slot.id) : (slot.label || slot.id);
        const n = (slot.items || []).length;
        badge.textContent = t(slot.allowNone ? 'wardrobe.opt' : 'wardrobe.req', { n });
      }
      for (const it of wdBtns) it.b.textContent = ja ? it.ja : it.zh;
      if (syncSpan) syncSpan.textContent = ja ? (WD_CFG.syncLabelJa || t('wardrobe.sync')) : (WD_CFG.syncLabel || t('wardrobe.sync'));
      updateSummary();
    };
    if (onWardrobeChange) onWardrobeChange(syncUi);
    onLang(syncLang);
    syncUi();
  }
  {
    const br = $('.brand'), nm = $('#modelname');
    if (SECURE_CFG && SECURE_CFG.brand && br) {
      br.textContent = SECURE_CFG.brand;
      if (SECURE_CFG.title) {
        const sm = document.createElement('small');
        sm.id = 'modelname';
        sm.textContent = SECURE_CFG.title;
        br.appendChild(sm);
      }
    } else if (nm) {
      nm.textContent = (SECURE_CFG && SECURE_CFG.title) || MODEL_NAME;
    }
  }
  // モデルを選ぶ欄。models/index.json（{"models": [{"name": フォルダ名, "label": 表示名}, …]}）に 2 体以上あれば、名前の表示の代わりに出す。
  // 展示加密模式下可从 SECURE_CFG.models 切换，或单一展示隐藏下拉
  const modelListPromise = SECURE_CFG && Array.isArray(SECURE_CFG.models)
    ? Promise.resolve({ models: SECURE_CFG.models })
    : (isShowcase ? Promise.resolve(null) : fetch('models/index.json').then((r) => (r.ok ? r.json() : null)));
  modelListPromise.then((j) => {
    const sel = $('#modelsel'), nm = $('#modelname');
    const list = (j && Array.isArray(j.models) ? j.models : []).filter((m) => m && /^[A-Za-z0-9_\-]+$/.test(m.name || ''));
    if (!sel || !list.length) return;
    if (!list.some((m) => m.name === MODEL_NAME)) list.push({ name: MODEL_NAME });   // 一覧に無いモデルを開いているときも、選ばれた状態で出す
    if (list.length < 2) return;
    for (const m of list) { const o = document.createElement('option'); o.value = m.name; o.textContent = m.label || m.name; o.title = m.name; sel.appendChild(o); }
    sel.value = MODEL_NAME; sel.hidden = false; if (nm) nm.hidden = true;
    // 選んだら、そのモデルで開き直す。配置・表情・調整の指定は、モデルごとの物なので引き継がない（髪の表示と背景だけ引き継ぐ）
    sel.addEventListener('change', () => { const p = new URLSearchParams(); p.set('model', sel.value); for (const k of ['hair', 'bg', 'lang']) if (q.has(k)) p.set(k, q.get(k)); location.search = p.toString(); });
  }).catch(() => { /* 一覧が無ければ、名前の表示だけ */ });
  // 「マウス」を押したら、表情も通常に戻す（いつでも、最初の状態へ戻れるように）
  // 「カメラ」を押したときは、トラッキングを顔だけに戻す（ほかの動かし方から切り替えたときだけ。カメラの最中にもう 1 回押しても、選んだ物はそのまま）
  const syncTrk = () => { for (const c of document.querySelectorAll('#trks input[data-trk]')) c.checked = !!ST.track[c.dataset.trk]; };
  for (const b of document.querySelectorAll('#modes button')) b.addEventListener('click', () => {
    if (b.dataset.mode === 'mouse') setExpr('通常');
    if (b.dataset.mode === 'camera' && ST.mode !== 'camera') { ST.resetTrack(); syncTrk(); }
    setMode(b.dataset.mode);
  });
  $('#mic').addEventListener('change', (e) => { if (e.target.checked) startMic(); else stopMic(); });
  { // マイクの音の大きさと、いま聞こえている母音（ふだんの画面）
    const bar = $('#micmeter i'), vw = $('#micvowel');
    let last = '';
    setInterval(() => {
      const w = ST.micOn ? Math.round(100 * clamp(Math.sqrt(lipNow.vol) * 1.8, 0, 1)) + '%' : '0';
      if (w !== last) { bar.style.width = w; last = w; }
      const t = ST.micOn ? (lipNow.top ? vowelLabel(lipNow.top) : '') : '';
      if (vw.textContent !== t) vw.textContent = t;
    }, 80);
  }
  $('#mirror').addEventListener('change', (e) => { ST.mirror = e.target.checked; });
  { // カメラの確認の小窓（右下。読み取った点と線だけ）: ✕ で消し、パネルの「カメラの確認を右下に出す」で出す。出すかどうかは、ブラウザに覚えさせる
    const PV_KEY = 'keshin2d.ui.camPreview.v1', box = $('#campvon');
    const setPv = (on, save) => {
      document.body.classList.toggle('campv-off', !on); box.checked = on;
      if (save) try { localStorage.setItem(PV_KEY, on ? '1' : '0'); } catch (e) { /* 保存できなくても動作は続ける */ }
    };
    let on = true;
    try { on = localStorage.getItem(PV_KEY) !== '0'; } catch (e) { /* 保存が使えない環境では出す */ }
    setPv(on, false);
    box.addEventListener('change', () => setPv(box.checked, true));
    $('#campv .cpvx').addEventListener('click', () => setPv(false, true));
  }
  // カメラで読み取る物（顔・体・手）。値の持ち方と読み込みは input.js（ST.track・ST.setTrack）
  syncTrk();
  for (const c of document.querySelectorAll('#trks input[data-trk]')) c.addEventListener('change', () => ST.setTrack(c.dataset.trk, c.checked));
  const BGS = ['room', 'dark', 'white', 'green', 'transparent'];
  const setBg = (v) => {
    if (!BGS.includes(v)) return;
    document.body.className = document.body.className.replace(/bg-\w+/, 'bg-' + v);
    for (const b of document.querySelectorAll('#bgs button')) b.classList.toggle('on', b.dataset.bg === v);
  };
  for (const b of document.querySelectorAll('#bgs button')) b.addEventListener('click', () => setBg(b.dataset.bg));
  setBg('room');
  // パネルを隠す・出す。隠したあとは、マウス・タップで隅に「出す」ボタンが出る（触屏端末では常駐表示。URL の ui=0 で開いたときは出さない）
  let peekTimer = 0;
  const triggerPeek = () => {
    if (!document.body.classList.contains('noui') || document.body.classList.contains('pure')) return;
    document.body.classList.add('peek');
    clearTimeout(peekTimer);
    peekTimer = setTimeout(() => document.body.classList.remove('peek'), 3000);
  };
  const toggleUi = () => {
    const hidden = document.body.classList.toggle('noui');
    if (hidden) triggerPeek();
    else { clearTimeout(peekTimer); document.body.classList.remove('peek'); }
  };
  $('#hide').addEventListener('click', toggleUi);
  $('#showui').addEventListener('click', toggleUi);
  addEventListener('mousemove', triggerPeek, { passive: true });
  addEventListener('pointerdown', triggerPeek, { passive: true });
  addEventListener('touchstart', triggerPeek, { passive: true });
  addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    const el = e.target || {}, tag = el.tagName || '';
    if (tag === 'TEXTAREA' || tag === 'SELECT' || (tag === 'INPUT' && el.type !== 'range' && el.type !== 'checkbox')) return;   // 文字を打つ欄では、効かせない
    if (e.key === 'h' || e.key === 'H') { toggleUi(); return; }
    if (/^[0-9]$/.test(e.key)) { const b = document.querySelectorAll('#exprs .favs button')[(+e.key + 9) % 10]; if (b) setExpr(b.dataset.name); }   // 1〜9・0 = 上に並んだ表情
  });
  // ---- OBS 用の URL: 今の配置・動かし方と、調整した値（キャラの初期値と違う物だけ）を入れた URL を作る。
  // 調整した値はブラウザに覚えるだけなので、OBS のブラウザソース（別の保存場所）には、そのままでは引き継がれない
  $('#obsurl').addEventListener('click', () => {
    const r3 = (v) => Math.round(v * 1000) / 1000;
    const set = {};
    const put = (g, k, v) => { (set[g] = set[g] || {})[k] = r3(v); };
    for (const u of env.USER_ITEMS) if (Math.abs(USER[u.key] - u.def) > 1e-6) put('user', u.key, USER[u.key]);
    for (const t of env.TUNE) if (Math.abs(tune[t.key] - t.def) > 1e-6) put('tune', t.key, tune[t.key]);
    for (const t of env.EYE_TUNE) if (Math.abs(eyeTune[t.key] - t.def) > 1e-6) put('eye', t.key, eyeTune[t.key]);
    for (const s of env.PHYS) for (const sl of env.PHYS_SLIDERS) if (Math.abs(s[sl.key] - s.def[sl.key]) > 1e-6) { set.phys = set.phys || {}; (set.phys[s.id] = set.phys[s.id] || {})[sl.key] = r3(s[sl.key]); }
    for (const ph of env.PHYS) if (Math.abs(ph.ug - 1) > 1e-6) put('uphys', ph.id, ph.ug);
    if (ST.vowelsOut) { const vo = ST.vowelsOut(); if (Object.keys(vo).length) set.vowels = vo; }
    if (WD_CFG) {
      const wd = {};
      for (const slot of WD_CFG.slots) if (WD_STATE[slot.id] !== slot.default) wd[slot.id] = WD_STATE[slot.id];
      if (Object.keys(wd).length) set.wardrobe = wd;
    }
    const p = new URLSearchParams();
    p.set('model', MODEL_NAME); p.set('ui', '0'); p.set('bg', 'transparent');
    if (!ST.showHair) p.set('hair', '0');
    if (ST.mode === 'camera' || ST.mode === 'demo') p.set('mode', ST.mode);
    p.set('cx', Math.round(VIEW.cx)); p.set('cy', Math.round(VIEW.cy)); p.set('zoom', r3(1060 / VIEW.half));
    if (Object.keys(set).length) p.set('set', JSON.stringify(set));
    const url = location.origin + location.pathname + '?' + p.toString();
    const msg = $('#obsmsg');
    let box = $('#obsbox');
    if (!box) {   // 文字の欄は、押されたときに初めて作る（最初から置くと、ヘッドレス Chrome での撮影が時々固まった）
      box = document.createElement('input'); box.id = 'obsbox'; box.type = 'text'; box.readOnly = true; box.spellcheck = false;
      box.style.cssText = 'width:100%;box-sizing:border-box;margin-top:6px;font:11px/1.4 Consolas,monospace;background:#1b1c22;color:#e8e8ea;border:1px solid #474a58;border-radius:6px;padding:4px 6px';
      msg.parentElement.insertBefore(box, msg);
    }
    box.value = url; box.select();
    const done = (ok) => { msg.textContent = (ok ? t('obs.copied') : t('obs.select')) + t('obs.tail'); };
    done(false);   // 先に案内を出す（コピーの結果が返ってこない環境がある）
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(() => done(true), () => done(false));
  });
  i18n.applyDomLang();

  // URL で初期状態を指定できる。例: ?bg=transparent&ui=0&mode=camera / ?yaw=20&eyeR=0.3&exp=笑顔
  if (q.get('bg')) setBg(q.get('bg'));
  if (q.get('ui') === '0') document.body.classList.add('noui', 'pure');
  ST.fixed = false;
  for (const p of env.PARAMS) {
    if (q.has(p.key)) { target[p.key] = cur[p.key] = clamp(+q.get(p.key), p.min, p.max); ST.fixed = true; }
  }
  for (const t of env.TUNE) if (q.has(t.key)) tune[t.key] = +q.get(t.key);
  if (q.has('exp')) { ST.fixed = true; }
  setMode(ST.fixed ? 'manual' : ST.mode);
  setExpr(q.get('exp') || '通常');
  if (ST.fixed) {   // 固定表示のときは、表情を最初から掛けきった状態にする（確認用の撮影で使う）
    const e = env.EXPR[ST.exprName];
    for (const k of EX_KEYS) ex[k] = e[k] || 0;
    ex.eyeMul = e.eyeMul ?? 1; ex.mouthWidth = e.mouthWidth ?? 1; ex.eyeMulR = e.eyeMulR ?? 1; ex.eyeMulL = e.eyeMulL ?? 1;
    for (const d of e.diffs || []) diffW[d] = 1;
  }
  return { secManual, setExpr, setMode };
}
