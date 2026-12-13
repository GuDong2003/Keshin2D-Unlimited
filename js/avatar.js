// Keshin2D のエンジン。パーツに分けたキャラクターの絵を、ブラウザ（WebGL2）で動かす。
// models/<名前>/model.json と models/<名前>/parts/*.png を読み（partsgen/tools/pipeline.py が書き出す）、
// レイヤー 1 枚ごとに格子メッシュを張って、毎フレーム頂点を動かして描く。
// 座標は、横 3000 の絵の座標（顔の中心 x=1500、頭頂 y=111、あご先 y=1167。build2.py が、どのキャラもこの位置に合わせる）。
// コメントの中の「目安」「ねらい」は、この動きを作るときに、動かして見ながら決めた、ねらいの値。
// 「PSD」は、この仕組みを作り始めたときの、人が手でパーツ分けした絵のモデル（このリポジトリには入っていない。レイヤーの名前と座標は、そこから来ている）。
//
//   顔の向き : 頭の立体（疑似奥行き）に沿って各パーツをずらす。目・眉・口は歪ませず、
//              その場所での「ずれ・縮み・傾き」だけを掛ける
//   目       : 白目の上端・下端をまぶたの線として、閉じ目（∪）・笑い目（∩）の線へ寄せる
//   口       : 上下の唇の曲線を式で作り、線の画像をその曲線に沿わせる。口の中はマスクで切り抜く
//   髪       : ばね振り子で揺らす。頭の動きと傾きが入力
//   切り抜き : 顔・左右の白目・口の中の 4 つを 1 枚のマスク画像（RGBA の各チャンネル）に描いて使う

// モジュールの分け方（Unlimited のリファクタリングの段階 1。中身は変えずに分けた）: 各ファイルは setupX(env) を 1 つ出し、avatar.js が、
// もとの場所で、使う値と関数を env で渡して呼ぶ（keyshape.js と同じ形）。そのときに変わる値は、getter で渡すか、共有の入れ物 ST に置く。
// presets（表）→ gl → rig → eyes → sway → hair → physics → parts（pin_eyes・rig_leg を読む）→ mouth → render → input → ui の順に読む
const q = new URLSearchParams(location.search);
// あとから読み込む js（keyshape.js・lipsync.js）に付ける印。index.html が付けた ?v= と同じ値（無ければ今の時刻）。
// 印が無いと、ブラウザが前の版をしまったまま使い、強制更新でも古い keyshape.js のままになることがある
const JS_V = new URL(import.meta.url).searchParams.get('v') || String(Date.now());
const $ = (s) => document.querySelector(s);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const DEG = Math.PI / 180;
// いくつもの部分（モジュール）が読み書きする、そのときの値（動かし方・表情・待機中か・描いているコマの時刻など）。
// 前は、ファイルのいちばん外の let だった（モジュールに分けると、別のファイルから書き換えられないので、1 つの入れ物にまとめた）
const ST = {};

// ---- パラメータ ------------------------------------------------------------
// R / L は PSD の名前どおり「キャラクターから見て」。R が画面の左側に映る
// パラメータの表（顔・体の動きの値・調整のつまみ・好み・表情）は presets.js
const i18n = await import('./i18n.js?v=' + JS_V);
i18n.initLang(q);
const { t } = i18n;
const { PARAMS, TUNE, EYE_TUNE, USER_ITEMS, EXPR } = await import('./presets.js?v=' + JS_V);
const target = {}, cur = {}, tune = {}, eyeTune = {};
for (const t of EYE_TUNE) eyeTune[t.key] = t.def;
for (const p of PARAMS) target[p.key] = cur[p.key] = p.def;
for (const t of TUNE) tune[t.key] = t.def;
const USER = {}; for (const u of USER_ITEMS) USER[u.key] = u.def;
// URL の set=（JSON）で、調整の値をまとめて渡せる（「OBS 用の URL をコピー」が作る。ブラウザに保存した値より優先）
const URLSET = (() => { try { return JSON.parse(q.get('set') || 'null') || {}; } catch (e) { return {}; } })();
const urlNum = (group, key, cur, min, max) => { const v = (URLSET[group] || {})[key]; return typeof v === 'number' && isFinite(v) ? Math.min(max, Math.max(min, v)) : cur; };

const EX_KEYS = ['eyeSmile', 'eyeNarrow', 'browY', 'browAngle', 'browShow', 'mouthOpen', 'mouthForm', 'mouthWave', 'mouthTongue', 'eyeTilt', 'eyeJito', 'eyeShut', 'irisSize', 'cheek', 'browForm', 'browYR', 'browYL', 'browAngleR', 'browAngleL', 'browIn'];
const ex = { eyeMul: 1, mouthWidth: 1, eyeMulR: 1, eyeMulL: 1 };
for (const k of EX_KEYS) ex[k] = 0;
const diffW = {};   // 差分レイヤーの濃さ（なめらかに追従した値）
ST.exprName = '通常';
// 表情の切り替わり。全部を同じ速さで動かすと機械的に見えるので、目 → まゆ → 口角 の順に少しずつ遅らせ、
// まゆと口角は、ばねで少し行きすぎてから落ち着かせる（t 遅れ(秒)、f 速さ(Hz)、d 止まりやすさ）。強さは tune.exprLive（0 で前と同じ）
const EX_DYN = {
  eyeSmile: { t: 0, f: 5, d: 0.9 }, browShow: { t: 0, f: 5, d: 1 }, mouthOpen: { t: 0.06, f: 4, d: 0.8 },
  browY: { t: 0.035, f: 4.2, d: 0.5 }, browAngle: { t: 0.035, f: 4.2, d: 0.55 },
  browForm: { t: 0.035, f: 4.2, d: 0.55 }, browIn: { t: 0.035, f: 4.2, d: 0.55 },
  browYR: { t: 0.035, f: 4.2, d: 0.5 }, browYL: { t: 0.035, f: 4.2, d: 0.5 },
  browAngleR: { t: 0.035, f: 4.2, d: 0.55 }, browAngleL: { t: 0.035, f: 4.2, d: 0.55 },
  mouthForm: { t: 0.09, f: 3.6, d: 0.5 },
};
const exV = {}, exFrom = {};
ST.exprT0 = -1e9; ST.exprPrev = '通常'; ST.nowT = 0;
const IRIS_DIFF = /ハート|しいたけ|ぐるぐる|闇|黒/;

ST.mode = q.get('mode') || 'mouse';
ST.mirror = true;
const status = (t) => { $('#status').textContent = t; };

// ---- 読み込み --------------------------------------------------------------
// 先探测是否为加密展示服务（/api/config）；否则走普通静态 models/<名称>/ 加载，100% 向后兼容
const { fetchSecureConfig, loadEncryptedModel } = await import('./crypto_loader.js?v=' + JS_V);
const SECURE_CFG = await fetchSecureConfig();
if (SECURE_CFG && SECURE_CFG.showcase) {
  document.body.classList.add('showcase');
} else {
  document.body.classList.add('author-ui');
}
if (SECURE_CFG && SECURE_CFG.allowCamera === false) document.body.classList.add('no-camera');
if (SECURE_CFG && SECURE_CFG.allowMic === false) document.body.classList.add('no-mic');
const MODEL_NAME = (q.get('model') || (SECURE_CFG && SECURE_CFG.defaultModel) || 'usagi').replace(/[^A-Za-z0-9_\-]/g, '');
const MODEL_DIR = 'models/' + MODEL_NAME;
const model = SECURE_CFG
  ? await loadEncryptedModel(MODEL_NAME, status)
  : await (await fetch(MODEL_DIR + '/model.json')).json();
// 目と口は、キーの形（keyEye・keyMouth）で動かす。無いモデル（もとの Keshin2D の、清書した閉じ目・式で描く口のモデル）は、段階 4 から開けない
if (!model.keyEye || !model.keyMouth) {
  status(t('status.noKey'));
  throw new Error('model.json に keyEye・keyMouth がありません');
}
// モデルごとの調整の初期値（model.json の tune）。あれば既定値を置き換える。「調整を初期値に戻す」もこの値へ戻る
// モデルごとの「表情・向き」の初期値（model.json の params。口の形・口の幅など）
if (model.params) for (const p of PARAMS) if (typeof model.params[p.key] === 'number') { p.def = Math.min(p.max, Math.max(p.min, model.params[p.key])); target[p.key] = cur[p.key] = p.def; }
if (model.eyeTune) for (const t of EYE_TUNE) if (typeof model.eyeTune[t.key] === 'number') { t.def = Math.min(t.max, Math.max(t.min, model.eyeTune[t.key])); eyeTune[t.key] = t.def; }
if (model.tune) for (const t of TUNE) if (typeof model.tune[t.key] === 'number') { t.def = Math.min(t.max, Math.max(t.min, model.tune[t.key])); tune[t.key] = t.def; }
if (model.keyEye || model.keyMouth) {
  // 目: eyeSmile 笑い（開いたままなら細めた目、閉じると ⌒）、eyeTilt 傾き（− 困り / + にらみ）、eyeJito ジト目、eyeShut ぎゅっと閉じる、eyeMul 開き（1.2 で見開き）、
  //     eyeMulR・eyeMulL 片目ずつ（R が画面左）、irisSize 瞳の大きさ。眉: browY・browAngle（+ 怒り / − 困り）・browForm。cheek ほほの赤み。mouth 口のキーの重み
  Object.assign(EXPR, {
    'にこ': { eyeSmile: 1, cheek: 0.35, browY: 0.15, mouth: { closed: 1 } },
    '笑顔': { eyeSmile: 1, eyeMul: 0, cheek: 0.5, browY: 0.3, browForm: 0.3, mouth: { laugh: 1 } },
    'わーい': { eyeMul: 1.15, browY: 0.55, cheek: 0.45, mouth: { tri: 1 } },
    'にしし': { eyeSmile: 1, eyeMul: 0, cheek: 0.5, browY: 0.2, mouth: { grin: 1 } },
    'にやり': { eyeMul: 0.62, eyeTilt: 0.35, browAngle: 0.35, browY: -0.15, cheek: 0.3, mouth: { smug: 1 } },
    'ウインク': { eyeMulR: 0, eyeSmile: 1, cheek: 0.4, browY: 0.2, mouth: { grin: 1 } },
    '閉じ目': { eyeMul: 0 },
    'びっくり': { eyeMul: 1.2, irisSize: -0.6, browY: 0.8, mouth: { round: 1 } },
    'ぽかん': { eyeMul: 1.1, browY: 0.35, mouth: { u: 1 } },
    'ジト目': { eyeJito: 1, browY: -0.3, browAngle: 0.2, mouth: { pout: 1 } },
    '怒り': { eyeTilt: 1, browAngle: 1, browY: -0.45, mouth: { he: 1 } },
    '困り': { eyeTilt: -1, browAngle: -0.9, browY: 0.1, cheek: 0.2, mouth: { wavy: 1 } },
    'ω': { cheek: 0.2, mouth: { omega: 1 } },
    '照れ': { diffs: ['赤面'], eyeSmile: 0.7, browAngle: -0.3, mouth: { omega: 1 } },
    '蔑む': { diffs: ['蔑む', '闇'], eyeJito: 0.8, browAngle: 0.35, browY: -0.3, mouth: { he: 1 } },
    '青ざめ': { diffs: ['青ざめ', '涙'], eyeTilt: -0.8, browAngle: -0.8, mouth: { wavy: 1 } },
    'ハート': { diffs: ['赤面', 'ハート'], mouth: { small: 1 } },
    'キラキラ': { diffs: ['しいたけ'], eyeMul: 1.1, browY: 0.4, mouth: { a: 1 } },
    'ぐるぐる': { diffs: ['ぐるぐる', '汗'], browAngle: -0.8, mouth: { square: 1 } },
    '闇': { diffs: ['黒', '闇'], eyeMul: 0.9, mouth: { closed: 1 } },
  });
  EXPR['てへ'] = { diffs: ['赤面'], eyeMulR: 0, eyeSmile: 1, browAngle: -0.3, mouth: { smug: 1 } };
  if (model.expr) Object.assign(EXPR, model.expr);   // キャラごとの足し・上書き（char.json の expr）
  if (Array.isArray(model.exprHide)) for (const n of model.exprHide) if (n !== '通常') delete EXPR[n];   // キャラに合わない表情を、一覧から外す（char.json の exprHide）
}
const LAYERS = model.layers;
const byName = {};
for (const L of LAYERS) byName[L.name] = L;

// ---- 换装与鞋袜（model.wardrobe，通用数据驱动；无配置时完全透明不生效） ----
const WD_CFG = model.wardrobe && Array.isArray(model.wardrobe.slots) && model.wardrobe.slots.length ? model.wardrobe : null;
const WD_ALL_LAYERS = new Set();
const WD_ACTIVE_LAYERS = new Set();
const WD_STATE = {};
let wdSync = WD_CFG ? WD_CFG.syncDefault !== false : true;
const WD_KEY = MODEL_NAME + '.wardrobe.v1';
const wdListeners = [];
let wdKickFn = null;

function wdNormalizeItem(slot, itemId) {
  const items = slot.items || [];
  if (itemId === 'none') return slot.allowNone ? 'none' : (slot.default || (items[0] && items[0].id) || '');
  if (items.some((x) => x.id === itemId)) return itemId;
  if (slot.default === 'none' && slot.allowNone) return 'none';
  return (items.some((x) => x.id === slot.default) ? slot.default : (items[0] && items[0].id)) || (slot.allowNone ? 'none' : '');
}
function wdRefreshActive() {
  WD_ACTIVE_LAYERS.clear();
  if (!WD_CFG) return;
  for (const slot of WD_CFG.slots) {
    const curId = WD_STATE[slot.id];
    if (!curId || curId === 'none') continue;
    const it = (slot.items || []).find((x) => x.id === curId);
    if (it && Array.isArray(it.layers)) for (const ln of it.layers) WD_ACTIVE_LAYERS.add(ln);
  }
}
function isLayerActive(name) {
  return !WD_ALL_LAYERS.has(name) || WD_ACTIVE_LAYERS.has(name);
}
function saveWardrobe() {
  if (!WD_CFG) return;
  try { localStorage.setItem(WD_KEY, JSON.stringify({ sel: WD_STATE, sync: wdSync })); } catch (e) { /* ignore storage errors */ }
}
function setWardrobe(slotId, itemId, opts) {
  if (!WD_CFG) return;
  const o = opts || {};
  const slot = WD_CFG.slots.find((s) => s.id === slotId);
  if (!slot) return;
  const nextId = wdNormalizeItem(slot, itemId);
  const changed = WD_STATE[slotId] !== nextId;
  WD_STATE[slotId] = nextId;
  if (o.applyRec !== false && wdSync && nextId && nextId !== 'none') {
    const it = (slot.items || []).find((x) => x.id === nextId);
    if (it && it.recommended && typeof it.recommended === 'object') {
      for (const [k, v] of Object.entries(it.recommended)) {
        const s2 = WD_CFG.slots.find((s) => s.id === k);
        if (s2) WD_STATE[k] = wdNormalizeItem(s2, v);
      }
    }
  }
  wdRefreshActive();
  if (o.save !== false) saveWardrobe();
  if (changed && o.kick !== false && wdKickFn) wdKickFn();
  for (const fn of wdListeners) fn(WD_STATE);
}
if (WD_CFG) {
  for (const slot of WD_CFG.slots) {
    for (const it of slot.items || []) {
      for (const ln of it.layers || []) WD_ALL_LAYERS.add(ln);
    }
    WD_STATE[slot.id] = wdNormalizeItem(slot, slot.default);
  }
  try {
    const saved = JSON.parse(localStorage.getItem(WD_KEY) || 'null');
    if (saved && typeof saved === 'object') {
      if (typeof saved.sync === 'boolean') wdSync = saved.sync;
      if (saved.sel && typeof saved.sel === 'object') {
        for (const slot of WD_CFG.slots) if (slot.id in saved.sel) WD_STATE[slot.id] = wdNormalizeItem(slot, saved.sel[slot.id]);
      }
    }
  } catch (e) { /* ignore storage errors */ }
  if (URLSET.wardrobe && typeof URLSET.wardrobe === 'object') {
    for (const slot of WD_CFG.slots) if (slot.id in URLSET.wardrobe) WD_STATE[slot.id] = wdNormalizeItem(slot, URLSET.wardrobe[slot.id]);
  }
  // URL 快捷参数（如 ?outfit=O5&socks=S3&shoes=K4）优先于缓存，且仍严格受 allowNone 约束
  for (const slot of WD_CFG.slots) {
    if (q.has(slot.id)) WD_STATE[slot.id] = wdNormalizeItem(slot, q.get(slot.id));
  }
  wdRefreshActive();
}
status(t('status.loading'));
if (!SECURE_CFG) {
  await Promise.all(LAYERS.map((L) => new Promise((resolve, reject) => {
    const im = new Image();
    im.onload = () => { L.img = im; resolve(); };
    im.onerror = () => reject(new Error('画像を読み込めません: ' + L.src));
    im.src = MODEL_DIR + '/parts/' + L.src;
  })));
}
// PSD のクリッピング（服の影はシャツの形で切る）は、動きが同じなので読み込み時に焼き込む
function bakeClip(L, base) {
  if (!L || !base) return;   // そのレイヤーが無いモデル（体のレイヤーを、別の名前の絵に置き換えたキャラなど）では、何もしない
  const c = document.createElement('canvas');
  c.width = L.w; c.height = L.h;
  const x = c.getContext('2d');
  x.drawImage(L.img, 0, 0);
  x.globalCompositeOperation = 'destination-in';
  x.drawImage(base.img, base.x - L.x, base.y - L.y);
  L.img = c;
}
bakeClip(byName['カーディガン影R'], byName['シャツ']);
bakeClip(byName['カーディガン影L'], byName['シャツ']);

// ---- WebGL は gl.js
const { U, WHITE, gl, gridMesh, makeMesh, makeTexture, prog, stripMesh, uploadAll, uploadPos, view } = (await import('./gl.js?v=' + JS_V)).setupGL({
  $, status, t,
});
// ---- WebGL 全屏自动滚动水印（加密展示模式默认开启，也可在普通模式用 ?wm=GuDong226 预览）
const wmParam = q.get('wm');
const wmCfg = (SECURE_CFG && SECURE_CFG.watermark)
  ? SECURE_CFG.watermark
  : (wmParam && wmParam !== '0' ? { enabled: true, text: wmParam === '1' ? 'GuDong226' : wmParam, opacity: 0.17, speed: 1.0 } : null);
const watermark = wmCfg && wmCfg.enabled
  ? (await import('./watermark.js?v=' + JS_V)).setupWatermark({ gl, mainProg: prog, cfg: wmCfg })
  : null;
// ---- 頭の立体と姿勢 は rig.js
const { BODY_BOTTOM, BODY_FEET, BODY_Y, EDGE_BAND, EYE_XZ, FACE_TOP, FIT_Z, HIP_STATIC, HX, MOUTH_LEAD_FIT, MOUTH_ROUND, PIV, R0, SHELL, SKIN, TILT_K, TILT_Y0, body, bodyT, headPose, makeGroup, pitchY, pose, sm, surfMap } = (await import('./rig.js?v=' + JS_V)).setupRig({
  LAYERS, ST, clamp, lerp, model, q, sstep, tune,
});
// ---- 目 は eyes.js
const { brows, eyes } = (await import('./eyes.js?v=' + JS_V)).setupEyes({
  EXPR, EYE_XZ, HX, R0, byName, clamp, ex, lerp, makeGroup, model, pose, sstep, tune, get F() { return F; },
});
// ---- 髪の揺れ（ばね振り子） は sway.js
const { EXPR_TEST, SWAY, SWAY_INST, TAU, YAW_TEST, clumpSync, forcedSway, smoother, stepSway, swayByLayer, swayInst, swaySpread } = (await import('./sway.js?v=' + JS_V)).setupSway({
  R0, ST, USER, clamp, eyes, lerp, model, pose, q, tune, get stepPhys() { return stepPhys; },
});
// ---- レイヤーごとの動かし方を決める ----------------------------------------
const NECK_COMPLETE = !!(model.neck && model.neck.complete);
const FACE = [1, 0, 0, 0], EYE_R = [0, 1, 0, 0], EYE_L = [0, 0, 1, 0], MOUTH = [0, 0, 0, 1], NONE = [0, 0, 0, 0];
const tmp = [0, 0];
const one = () => 1;
const hang = (y) => sstep(1050, 1600, y) * 0.8;   // 肩より下の髪は、頭より体について動く

// 髪。横・上下の向きは房の上から下まで同じだけ動かす。
// かしげだけは、肩より下の毛先が頭についていかずに垂れるよう、下へ行くほど回転を弱める
function hairPose(x, y, out) {
  const h = hang(y);
  const a = lerp(Math.atan2(pose.sr, pose.cr), body.roll, h), ca = Math.cos(a), sa = Math.sin(a);
  const rx = out[0] - PIV[0], ry = out[1] - PIV[1];
  bodyT(x, y, tmp);
  out[0] = PIV[0] + rx * ca - ry * sa + lerp(pose.ox, tmp[0] - x, h);
  out[1] = PIV[1] + rx * sa + ry * ca + lerp(pose.oy, tmp[1] - y, h);
}
function hairPart(L, grp, S, root, len, amp = 1) {   // amp: 揺れの大きさの倍率（帽子のふちなど、少しだけ揺らすもの）
  // bangs（前髪・髪の下地・帽子）は、重なって 1 つに見える物なので、同じばねを使う。ずれると、下地が前髪のふちからのぞく
  let s = !SWAY[grp] ? null : grp === 'bangs' ? (swayByLayer['#bangs'] || (swayByLayer['#bangs'] = swayInst(grp))) : swayInst(grp);
  if (s && L.w > 900 && (grp === 'back' || grp === 'tail')) {
    // 幅の広い後ろ髪: 左半分と右半分で別のばね。まん中の 600px でなめらかにつなぐ
    const a = s, b = swayInst(grp), m = { phi: 0, w: 0, phi2: 0, w2: 0, by: 0 };
    s = { at(x) { const t = sstep(HX - 300, HX + 300, x); for (const k in m) m[k] = lerp(a[k], b[k], t); return m; } };
  }
  if (s) swayByLayer[L.name] = s;
  // レイヤー（房）ごとに、遅れと振れ幅を少し変える。同じ種類の髪が一斉に同じ動きをしないようにする。
  // レイヤーの中では同じ値なので、絵は崩れない
  const cxL = (L.x + L.w / 2 - HX) / R0;
  const lagL = 0.035 * Math.sin(cxL * 2.3 + L.y * 0.004) + 0.02 * cxL;
  const ampL = 1 + 0.18 * Math.sin(cxL * 3.1 + 1.3);
  return {
    cell: 40,
    deform: (x, y, out) => {
      const t = clamp((y - root) / len, 0, 1);
      // 房ごとに動きをずらす（ねらい: さらさら + 弾力）。
      // 横位置 x で決まる「遅れ」と「振れ幅」を持たせ、隣り合う房が少しずつ違うタイミングで動くようにする。
      // 遅れは、ばねの速さ w を使って「少し前の振れ角」を近似する。毛先は行きすぎたぶんだけ余計にしなる
      let sx = x;
      const s0 = s; { const s = s0 && s0.at ? s0.at(x) : s0;
      if (s) {
        // 横位置ごとに遅れを変える方式は、1 枚の絵の中で房が押し合って崩れたのでやめた。
        // 房ごとに動かすには、房を別レイヤーに分ける必要がある
        const phiE = (s.phi - s.w * lagL) * ampL;
        const phi2E = (s.phi2 - s.w2 * lagL * 1.5) * ampL + (s.phi2 - 1.7 * s.phi) * 0.25 * t;
        sx = x + amp * len * (phiE * 0.7 * Math.pow(t, 1.6) + phi2E * 0.5 * t * t * t);
      }
      surfMap(S, sx, y, out);
      hairPose(sx, y, out);
      if (s) out[1] += amp * len * s.by * Math.pow(t, 1.3);   // 上下のはずみ（毛先ほど大きい）
      }
    },
  };
}
// ---- 髪の房（model.json の hairClumps） は hair.js
const { CLUMPS, CLUMP_BEND, CLUMP_DEF, HAIR_SHELL, HAT_SWAY, bangsGroup, clumpPart, clumpPose } = (await import('./hair.js?v=' + JS_V)).setupHair({
  HX, PIV, R0, SHELL, ST, SWAY, SWAY_INST, TILT_Y0, body, bodyT, clamp, clumpSync, ex, forcedSway, hairPose, lerp, model, pitchY, pose, q, sstep, step,
  surfMap, swayInst, swaySpread, tmp, tune,
});
// ---- 揺れ物（model.json の physics） は physics.js
const { PHYS, PHYS_BY_LAYER, PHYS_SLIDERS, kickWardrobePhys, physPart, stepPhys } = (await import('./physics.js?v=' + JS_V)).setupPhysics({
  DEG, HX, SHELL, SKIN, USER, body, bodyT, byName, clamp, forcedSway, getSleevePose: (side) => getSleevePose(side), hairPose, headPose, isLayerActive, lerp, makeFrame: (...a) => makeFrame(...a), model,
  pinFrame: (n) => pinFrame(n), pose, q, sstep, surfMap, get exprName() { return ST.exprName; }, get headVX() { return ST.headVX; },
  get idle() { return ST.idle; }, get mouthOpen() { return Math.max(cur.mouthOpen || 0, kmVow.vol || 0); }, get pin() { return pin; },
});
wdKickFn = kickWardrobePhys;
// 表示範囲（PSD 座標）。提前计算 VIEW，供 3D 手部模块共用同一套画布坐标系
const MV = model.view || {};
const VIEW = { cx: +(q.get('cx') || MV.cx || 1500), cy: +(q.get('cy') || MV.cy || 1010), half: 1060 / +(q.get('zoom') || MV.zoom || 1) };
// ---- WebGL2 三渲二 3D 手臂与五指捕捉（model.json の handRig3d。无配置时零开销） は hand3d.js
const { HAS_HAND_RIG, hasRest2DLayer, is2DArmHidden, get2DArmAlpha, getSleevePose, stepHands, drawHands3D, handAPI } = await (await import('./hand3d.js?v=' + JS_V)).setupHand3D({
  DEG, JS_V, ST, TAU, VIEW, bodyT, clamp, gl, lerp, model, prog, q, sstep, view,
});
// ---- レイヤーごとの動かし方（目・眉・肌・体の部品、硬い小物の板、髪飾りの目と脚の屈伸の読み込み、classify） は parts.js
const { cheeks, classify, makeFrame, nose, pin, pinFrame, stepPinEyes } = await (await import('./parts.js?v=' + JS_V)).setupParts({
  CLUMPS, CLUMP_BEND, CLUMP_DEF, DEG, EDGE_BAND, EYE_L, EYE_R, FACE, FIT_Z, HAIR_SHELL, HAT_SWAY, HX, JS_V, LAYERS, NECK_COMPLETE,
  NONE, PHYS_BY_LAYER, PIV, R0, SHELL, SKIN, ST, SWAY, TAU, TILT_Y0, USER, bangsGroup, body, bodyT, brows, byName, clamp, clumpPart,
  clumpPose, cur, diffW, eyeTune, eyes, get2DArmAlpha, getSleevePose, hairPart, hairPose, hasRest2DLayer, headPose, lerp, makeGroup, model, one, physPart, pitchY, pose, q, sstep,
  surfMap, swayByLayer, tmp, get F() { return F; }, get mouse() { return mouse; },
});
// ---- 口 は mouth.js
const { mouth } = (await import('./mouth.js?v=' + JS_V)).setupMouth({
  FIT_Z, MOUTH_LEAD_FIT, MOUTH_ROUND, R0, makeGroup, model,
});
// ---- キーの形で動く目・口（model.json の keyEye・keyMouth。js/keyshape.js）------------
const KS = (model.keyEye || model.keyMouth) ? (await import('./keyshape.js?v=' + JS_V)).setupKeyShapes({ gl, model, byName, eyes, makeTexture, makeMesh, drawRaw: (m, t, a, f, c) => drawRaw(m, t, a, null, f, c), clamp, lerp, sstep, WHITE, pose }) : null;
if (KS && model.keyEye) for (const k of ['R', 'L']) eyes[k].ke = KS.makeKeyEye(k);
const keyMouth = KS && model.keyMouth ? KS.makeKeyMouth(mouth.group) : null;
// 口のキーの重みの決め方（表情 → 口パク → 手動の「口の開き」の順に重ねる）
const kmT = {}, exMouth = {};                    // 目標の重み / 表情のぶん（なめらかに追いかけた値）
ST.kmDirect = null;                             // 台本（決まった動きの再生）が、口のキーの重みを直接決めるとき。null なら、表情と母音から決める
const kmVow = { a: 0, i: 0, u: 0, e: 0, o: 0, vol: 0 };
function keyMouthStep(dt) {
  const km = keyMouth, names = km.names;
  if (ST.kmDirect) { km.step(ST.kmDirect, dt, 60); return; }
  // 表情のぶん
  const em = (EXPR[ST.exprName] && EXPR[ST.exprName].mouth) || { closed: 1 };
  const k = dt > 1e-5 ? 1 - Math.exp(-dt * 13) : 1;
  let se = 0;
  for (const nm of names) { const c0 = exMouth[nm] ?? (nm === 'closed' ? 1 : 0); exMouth[nm] = c0 + ((em[nm] || 0) - c0) * k; se += exMouth[nm]; }
  for (const nm of names) kmT[nm] = exMouth[nm] / (se || 1);
  // 口角が下がる値（mouthForm がマイナス）は、への字へ
  const neg = km.has('he') ? sstep(0.25, 0.8, -(cur.mouthForm - (P_OF.mouthForm ? P_OF.mouthForm.def : 0))) : 0;
  if (neg > 0) { for (const nm of names) kmT[nm] *= 1 - neg; kmT.he = (kmT.he || 0) + neg; }
  // 口パク（母音）と、手動の「口の開き」
  const v = clamp(kmVow.vol * 1.2, 0, 1), vs = kmVow.a + kmVow.i + kmVow.u + kmVow.e + kmVow.o;
  if (v > 0.01 && vs > 0.01) {
    for (const nm of names) kmT[nm] *= 1 - v;
    for (const c of ['a', 'i', 'u', 'e', 'o']) if (km.has(c)) kmT[c] = (kmT[c] || 0) + v * kmVow[c] / vs;
  } else if (cur.mouthOpen > 0.01 && !Object.keys(em).some((n) => n !== 'closed' && km.K[n] && km.K[n].open)) {
    // 閉じた口（closed）は、歯が見える絵柄（ギザ歯など）でも、口の開きで開ける（中が見えるキーとして数えると、開きが効かなかった）
    const O = clamp(cur.mouthOpen, 0, 1), a = km.has('small') ? 'small' : 'a', hl = km.has('laugh');
    const wS = O < 0.4 ? O / 0.4 : O < 0.75 ? 1 - (O - 0.4) / 0.35 : 0;
    const wA = O < 0.4 ? 0 : O < 0.75 ? (O - 0.4) / 0.35 : hl ? 1 - (O - 0.75) / 0.25 : 1;
    const wL = O > 0.75 && hl ? (O - 0.75) / 0.25 : 0;
    const tot = Math.min(wS + wA + wL, 1);
    for (const nm of names) kmT[nm] *= 1 - tot;
    kmT[a] = (kmT[a] || 0) + wS; kmT.a = (kmT.a || 0) + wA; if (wL) kmT.laugh = (kmT.laugh || 0) + wL;
  }
  km.step(kmT, dt, dt > 1e-5 ? 30 : 1e9);
}
// キーの絵を重ねる用の描画先（画面と同じ大きさ）。足して 1 になる重みで加算してから、画面へ重ねる
const layerTex = gl.createTexture(), layerFbo = gl.createFramebuffer();
const fsQuad = makeMesh(new Float32Array([-1, 1, 1, 1, -1, -1, 1, -1]), new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), new Uint16Array([0, 1, 2, 1, 3, 2]));
function makeLayer(drawFn, sel1, sel2, alpha = 1) {
  gl.bindFramebuffer(gl.FRAMEBUFFER, layerFbo);
  gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
  gl.uniform1i(U.uMode, 0); gl.blendFunc(gl.ONE, gl.ONE);
  setMask(NONE, NONE);
  drawFn();
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  setBlend(false); setMask(sel1, sel2);
  gl.uniform4f(U.uView, 0, 0, 1, 1);
  drawRaw(fsQuad, layerTex, alpha);
  gl.uniform4f(U.uView, VIEW.cx, VIEW.cy, 1 / (VIEW.half * (view.width / view.height)), 1 / VIEW.half);
}

// ---- 描画リストを組む ------------------------------------------------------
const draws = [];      // 描く順
const parts = [];      // 毎フレーム頂点を更新するもの
function buildScramble(sc) {
  if (!sc || !Array.isArray(sc.map)) return null;
  const map = new Int32Array(64);
  for (let i = 0; i < Math.min(sc.map.length, 64); i++) map[i] = sc.map[i];
  return {
    grid: new Float32Array([sc.gx, sc.gy, sc.ow / (sc.gx * sc.tw), sc.oh / (sc.gy * sc.th)]),
    cell: new Float32Array([sc.pad / sc.cw, sc.pad / sc.ch, sc.tw / sc.cw, sc.th / sc.ch]),
    map,
  };
}
function addPart(L) {
  const p = classify(L);
  if (!p) return null;
  p.L = L;
  p.mesh = gridMesh(L, p.cell);
  p.sc = buildScramble(L._sc);
  p.tex = makeTexture(L.img, p.sc ? { scrambled: true } : null);
  p.alpha = p.alpha || one;
  p.sel1 = p.sel1 || NONE; p.sel2 = p.sel2 || NONE;
  parts.push(p);
  return p;
}
{
  const diffs = LAYERS.filter((L) => L.path.startsWith('表情差分')).map(addPart);
  const irisDiff = (key) => diffs.filter((p) => p.sel2 !== NONE && (key === 'R' ? p.sel2 === EYE_R : p.sel2 === EYE_L));
  const faceDiff = diffs.filter((p) => p.sel2 === NONE);
  let mouthDone = false, diffDone = false;
  const browParts = [];
  let hand3dBackInserted = false;
  const hand3dAnchor = HAS_HAND_RIG && model.handRig3d && model.handRig3d.backInsertAfter ? model.handRig3d.backInsertAfter : '原画左臂';
  const earOverParts = [];
  const hairOverLineParts = [];
  const earOverFace = !!(model.earHide && model.earHide.overFace);
  const earBetween = !!(model.earHide && model.earHide.betweenFaceAndLine);
  const earOverThr = earOverFace && typeof model.earHide.overThr === 'number' ? Math.max(0, model.earHide.overThr) : 0;
  const hairBehindEar = (earOverFace || earBetween) && Array.isArray(model.earHide.hairBehindEar) ? new Set(model.earHide.hairBehindEar) : null;
  const earOverAnchor = earOverFace
    ? LAYERS.reduce((acc, L) => (L.name === '輪郭ベース' || L.name === '輪郭線' || L.name.startsWith('輪郭線_') ? L.name : acc), '輪郭ベース')
    : null;
  const earBetweenAnchor = earBetween
    ? (LAYERS.some((L) => L.name === '頬ベース') ? '頬ベース' : (LAYERS.some((L) => L.name === '顔影') ? '顔影' : '輪郭ベース'))
    : null;
  const hairOverAnchor = earBetween
    ? LAYERS.reduce((acc, L) => (L.name === '輪郭線' || L.name.startsWith('輪郭線_') ? L.name : acc), '輪郭線')
    : earOverAnchor;
  const keyDone = {};
  for (const L of LAYERS) {
    if (L.path.startsWith('表情差分')) continue;
    if (L.name.startsWith('目キー_')) {   // キーの形の目の絵。左右それぞれ、最初の 1 枚の位置で、まとめて描く
      const k = L.name.endsWith('R') ? 'R' : 'L';
      if (eyes[k].ke && !keyDone[k]) { keyDone[k] = true; draws.push({ keyEye: k }); }
      continue;
    }
    if (L.path.startsWith('頭/顔/口')) { if (!mouthDone) { draws.push({ mouth: true }); mouthDone = true; } continue; }
    if (L.path === '頭/前髪' && !diffDone) { diffDone = true; for (const p of faceDiff) draws.push({ p }); }   // 差分は眉の上・前髪（いちばん下のレイヤー）の下
    const p = addPart(L);
    if (!p) continue;
    if (hairBehindEar && hairBehindEar.has(L.name)) {
      const hSgn = L.x + L.w / 2 < HX ? -1 : 1;
      if (earBetween) {
        // 近側・正面は顔皮と耳の後ろに置き、遠側のみ輪郭線の上へ回して顔線が遠側横髪を押さえないようにする
        draws.push({ p, alpha: () => (hSgn * pose.sinY <= 0.03 ? p.alpha() : 0) });
        hairOverLineParts.push({ p, sgn: hSgn });
      } else {
        draws.push({ p, alpha: () => (Math.abs(pose.sinY) <= earOverThr ? p.alpha() : 0) });
        hairOverLineParts.push({ p, sgn: 0 });
      }
    } else if ((earOverFace || earBetween) && L.path === '頭/耳') {
      const sgn = L.x + L.w / 2 < HX ? -1 : 1;
      if (earBetween) {
        // 遠側耳のみ顔皮の後ろへ収め、近側・正面耳は最初から「顔皮＋頬ベースの上・輪郭線の下」に常駐（跨顔皮切層ゼロ！）
        draws.push({ p, alpha: () => (sgn * pose.sinY > 0 ? p.alpha() : 0) });
        earOverParts.push({ p, sgn });
      } else {
        draws.push({ p, alpha: () => (sgn * pose.sinY >= -earOverThr ? p.alpha() : 0) });
        earOverParts.push({ p, sgn });
      }
    } else {
      draws.push({ p });
    }
    if (HAS_HAND_RIG && !hand3dBackInserted && L.name === hand3dAnchor) {
      hand3dBackInserted = true;
      draws.push({ hand3d: 'back' });
    }
    if (earBetween && L.name === earBetweenAnchor) {
      for (const e of earOverParts) draws.push({ p: e.p, alpha: () => (e.sgn * pose.sinY <= 0 ? e.p.alpha() : 0) });
    }
    if (earBetween && L.name === hairOverAnchor) {
      for (const h of hairOverLineParts) draws.push({ p: h.p, alpha: () => (h.sgn * pose.sinY > 0.03 ? h.p.alpha() : 0) });
    }
    if (!earBetween && earOverAnchor && L.name === earOverAnchor) {
      for (const h of hairOverLineParts) draws.push({ p: h.p, alpha: () => (Math.abs(pose.sinY) > earOverThr ? h.p.alpha() : 0) });
      for (const e of earOverParts) draws.push({ p: e.p, alpha: () => (e.sgn * pose.sinY < -earOverThr ? e.p.alpha() : 0) });
    }
    if (L.name === 'ハイライト1R') for (const d of irisDiff('R')) draws.push({ p: d });
    if (L.name === 'ハイライト1L') for (const d of irisDiff('L')) draws.push({ p: d });
    if (L.path === '頭/顔/眉毛') browParts.push(p);
  }
  // まつげを、髪の上にも重ねる（キーの形の目だけ。model.json の lashOver）
  const lashOver = q.has('lashOver') ? +q.get('lashOver') : model.lashOver;   // ?lashOver= で試せる
  if (lashOver > 0) for (const k of ['R', 'L']) if (eyes[k].ke) draws.push({ keyEye: k, over: lashOver });
  // 眉は髪の上にも重ねて描ける（怒り・蔑むで、眉の角度が、髪に隠れずに見えるように）
  for (const p of browParts) draws.push({ p, alpha: () => F.browShow * 0.92, tint: Array.isArray(model.browTint) ? model.browTint : null });
  // 三渲二 3D 前景手臂与五指（从短袖袖口下沿连续延伸至肘、腕、五指，干净叠加在衣服与脸前）
  if (HAS_HAND_RIG) {
    if (!hand3dBackInserted) draws.push({ hand3d: 'all' });
    else draws.push({ hand3d: 'front' });
  }
}
const pFace = parts.find((p) => p.L.name === '輪郭ベース');
const pWhiteR = parts.find((p) => p.L.name === '白目R'), pWhiteL = parts.find((p) => p.L.name === '白目L');
// 所有贴图已上传至 GPU，加密模式下立刻释放内存中的 ImageBitmap
if (SECURE_CFG && typeof ImageBitmap !== 'undefined') {
  for (const L of LAYERS) {
    if (L.img instanceof ImageBitmap) { L.img.close(); L.img = null; }
  }
}

// ---- マスク用の描画先 ------------------------------------------------------
const maskTex = gl.createTexture();
const maskFbo = gl.createFramebuffer();
function resize() {
  const dpr = Math.min(devicePixelRatio || 1, 2);
  const w = Math.max(2, Math.round(innerWidth * dpr)), h = Math.max(2, Math.round(innerHeight * dpr));
  if (view.width === w && view.height === h) return;
  view.width = w; view.height = h;
  gl.bindTexture(gl.TEXTURE_2D, maskTex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.bindFramebuffer(gl.FRAMEBUFFER, maskFbo);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, maskTex, 0);
  gl.bindTexture(gl.TEXTURE_2D, layerTex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.bindFramebuffer(gl.FRAMEBUFFER, layerFbo);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, layerTex, 0);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
}
addEventListener('resize', resize);
resize();

function setMask(s1, s2) { gl.uniform4fv(U.uSel1, s1); gl.uniform4fv(U.uSel2, s2); }
let lastSc = false;
function drawRaw(mesh, tex, alpha, sc, first, count) {
  if (alpha <= 0.003) return;
  if (sc) {
    gl.uniform1i(U.uScramble, 1);
    gl.uniform4fv(U.uTileGrid, sc.grid);
    gl.uniform4fv(U.uTileCell, sc.cell);
    gl.uniform1iv(U.uTileMap, sc.map);
    lastSc = true;
  } else if (lastSc) {
    gl.uniform1i(U.uScramble, 0);
    lastSc = false;
  }
  gl.uniform1f(U.uAlpha, alpha);
  gl.activeTexture(gl.TEXTURE0);
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.bindVertexArray(mesh.vao);
  gl.drawElements(gl.TRIANGLES, count || mesh.count, gl.UNSIGNED_SHORT, (first || 0) * 2);
}
function setBlend(multiply) {
  gl.uniform1i(U.uMode, multiply ? 1 : 0);
  if (multiply) gl.blendFuncSeparate(gl.DST_COLOR, gl.ZERO, gl.ZERO, gl.ONE);
  else gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
}

// ---- 配置（位置と大きさ）をマウスで変える は render.js
const { F, render } = (await import('./render.js?v=' + JS_V)).setupRender({
  $, BODY_BOTTOM, BODY_FEET, BODY_Y, DEG, EYE_L, EYE_R, FACE, HIP_STATIC, MODEL_NAME, MOUTH, NONE, PARAMS, PIV, ST, TAU, TILT_K, U, USER, VIEW, body,
  bodyT, brows, cheeks, clamp, cur, drawHands3D, drawRaw, draws, ex, eyes, gl, is2DArmHidden, isLayerActive, keyMouth, keyMouthStep, lerp, makeLayer, maskFbo, maskTex, model, mouth,
  nose, pFace, pWhiteL, pWhiteR, parts, pin, pose, q, setBlend, setMask, stepHands, stepSway, tmp, tune, uploadPos, view, watermark,
});
// ---- 入力: マウス / デモ / Webカメラ / マイク / 自動まばたき は input.js
const { GAZE_SPRING, KM_SHAPE, KM_SHAPE_INIT, KM_SHAPE_KEY, KM_SHAPE_KEYS, LS, P_OF, act, actStop, blink, gazeStep, lipNow, lipSet, mouse, previewMotion, restMouth, startCamera, startMic, stopMic, updateTargets } = await (await import('./input.js?v=' + JS_V)).setupInput({
  $, DEG, EXPR, EXPR_TEST, JS_V, MODEL_NAME, PARAMS, ST, TAU, URLSET, USER, YAW_TEST, body, clamp, cur, eyeTune, i18n, keyMouth, kmVow, lerp, model,
  q, smoother, sstep, status, target, get setExpr() { return setExpr; }, get setMode() { return setMode; },
});
// ---- UI は ui.js
const { secManual, setExpr, setMode } = (await import('./ui.js?v=' + JS_V)).setupUI({
  $, EX_KEYS, HAS_HAND_RIG, HAT_SWAY, IRIS_DIFF, KM_SHAPE, KM_SHAPE_INIT, KM_SHAPE_KEY, KM_SHAPE_KEYS, LAYERS, LS, MODEL_NAME, P_OF, SECURE_CFG,
  ST, URLSET, USER, VIEW, WD_CFG, WD_STATE, act, actStop, blink, body, clamp, cur, diffW, ex, exFrom, eyeTune, getWdSync: () => wdSync, handAPI, i18n, keyMouth, lipNow, lipSet,
  model, onWardrobeChange: (fn) => wdListeners.push(fn), parts, previewMotion, q, restMouth, setWardrobe, setWdSync: (v) => { wdSync = !!v; saveWardrobe(); }, startCamera, startMic, status, step, stopMic, target, tune, urlNum, get EXPR() { return EXPR; },
  get EYE_TUNE() { return EYE_TUNE; }, get PARAMS() { return PARAMS; }, get PHYS() { return PHYS; },
  get PHYS_BY_LAYER() { return PHYS_BY_LAYER; }, get PHYS_SLIDERS() { return PHYS_SLIDERS; }, get TUNE() { return TUNE; },
  get USER_ITEMS() { return USER_ITEMS; },
});
// ---- メインループ ----------------------------------------------------------
// model.headSpring（書かなければ前と同じ）: {"f": 速さ(Hz), "d": 止まりやすさ}。マウスとデモのときだけ、頭の向き（yaw・pitch・roll）を、2 次のばねで追わせる。
// 前の追い方（1 次の遅れ）は、マウスが動いた瞬間から最も速く動き出し、あとはだらだら止まる。ばねだと、動き出しは 0 からなめらかに速くなるので、
// 視線（6.2 Hz のばね）が先に動いて、頭が、ひと呼吸おいて重さをもって追いかける（d は 0.86 以上。小さいと、小刻みに振ったとき、頭が揺れ続ける）
const HEAD_SPRING = model.headSpring && typeof model.headSpring.f === 'number' ? model.headSpring : null, HEAD_V = { yaw: 0, pitch: 0, roll: 0 };
function step(time, dt) {
  updateTargets(time);
  stepPinEyes(time, dt);
  const hs = HEAD_SPRING && (ST.mode === 'mouse' || ST.mode === 'demo') && dt > 0 && dt < 0.5;
  for (const p of PARAMS) {
    if (GAZE_SPRING[p.key]) gazeStep(GAZE_SPRING[p.key], p.key, dt);
    else if (hs && p.key in HEAD_V) {
      const om = TAU * HEAD_SPRING.f, d = typeof HEAD_SPRING.d === 'number' ? HEAD_SPRING.d : 0.9, n = Math.max(1, Math.ceil(dt / 0.008)), h = dt / n;
      for (let i = 0; i < n; i++) { HEAD_V[p.key] += (om * om * (target[p.key] - cur[p.key]) - 2 * d * om * HEAD_V[p.key]) * h; cur[p.key] += HEAD_V[p.key] * h; }
    }
    else {
      cur[p.key] += (target[p.key] - cur[p.key]) * (1 - Math.exp(-dt * p.k));
      if (HEAD_SPRING && p.key in HEAD_V) HEAD_V[p.key] = 0;
    }
    if (ST.mode !== 'manual' && p.input && (!secManual || secManual.classList.contains('open'))) { p.input.value = cur[p.key]; p.show(); }   // 閉じている間は、スライダーを書き換えない
  }
  // 表情はなめらかに切り替える
  ST.nowT = time;
  const e = EXPR[ST.exprName], kx = 1 - Math.exp(-dt * 11), xl = tune.exprLive, tEx = (time - ST.exprT0) / 1000;
  if (xl <= 0) for (const k of EX_KEYS) ex[k] += ((e[k] || 0) - ex[k]) * kx;
  else {
    const nS = Math.max(1, Math.ceil(dt / 0.008)), hS = dt / nS, x1 = Math.min(xl, 1);
    for (const k of EX_KEYS) {
      const D = EX_DYN[k] || EX_DYN.mouthOpen, tg = tEx < D.t * x1 ? (exFrom[k] ?? (e[k] || 0)) : (e[k] || 0);
      const om = TAU * D.f, d = xl <= 1 ? lerp(1, D.d, xl) : lerp(D.d, D.d * 0.6, xl - 1);
      let v = exV[k] || 0;
      for (let i = 0; i < nS; i++) { v += (om * om * (tg - ex[k]) - 2 * d * om * v) * hS; ex[k] += v * hS; }
      exV[k] = v;
    }
  }
  ex.eyeMul += ((e.eyeMul ?? 1) - ex.eyeMul) * (1 - Math.exp(-dt * 22));
  ex.eyeMulR += ((e.eyeMulR ?? 1) - ex.eyeMulR) * (1 - Math.exp(-dt * 22)); ex.eyeMulL += ((e.eyeMulL ?? 1) - ex.eyeMulL) * (1 - Math.exp(-dt * 22));
  ex.mouthWidth += ((e.mouthWidth ?? 1) - ex.mouthWidth) * kx;
  // 差分の絵（瞳・赤面など）: まばたきで隠して替えるときは、目が閉じるまで待ってから、すばやく替える
  const hideSwap = xl > 0 && ST.mode !== 'manual' && tEx < 0.4 && !!blink.steps;
  const on = new Set(((hideSwap && tEx < 0.075 ? EXPR[ST.exprPrev] : e).diffs) || []);
  const kd = hideSwap ? 1 - Math.exp(-dt * 40) : kx;
  for (const p of parts) if (p.diff) diffW[p.diff] = (diffW[p.diff] || 0) + ((on.has(p.diff) ? 1 : 0) - (diffW[p.diff] || 0)) * kd;
  resize();
  render(time, dt);
}
let last = performance.now();
function frame(time) {
  const dt = clamp((time - last) / 1000, 0.001, 0.1);
  last = time;
  step(time, dt);
  requestAnimationFrame(frame);
}
status('');
setMode(ST.fixed ? 'manual' : ST.mode);
// 確認用: ?dir=0〜8 で方向ボタンを押した状態から始める
if (q.has('dir')) { const d = document.querySelectorAll('#dirs button')[+q.get('dir')]; if (d) d.click(); }
if (q.has('sim')) {
  // 確認用: ?mode=demo&sim=7.5 のように指定すると、その秒数ぶんを一気に進めた瞬間の絵で止まる
  // （mx / my でマウス位置も指定できる）
  if (q.has('mx')) mouse.x = +q.get('mx');
  if (q.has('my')) mouse.y = +q.get('my');
  const n = Math.round(+q.get('sim') * 60);
  const hold = () => { render(n * 1000 / 60, 1e-6); requestAnimationFrame(hold); };
  requestAnimationFrame(() => { for (let i = 1; i <= n; i++) { ST.skipDraw = i < n; step(i * 1000 / 60, 1 / 60); } hold(); });
} else requestAnimationFrame(frame);
window.__ready = true;
window.__state = () => ({ mode: ST.mode, expr: ST.exprName, yaw: cur.yaw, pitch: cur.pitch, user: Object.assign({}, USER), wardrobe: WD_CFG ? Object.assign({}, WD_STATE) : null });   // 確認の道具（uicheck.mjs）が読む
window.__wardrobe = () => (WD_CFG ? Object.assign({}, WD_STATE) : null);
window.__setWardrobe = (slotId, itemId, opts) => setWardrobe(slotId, itemId, opts);
window.__hand = handAPI;
// 揺れ物の今の状態（確認の道具 livecap.mjs --probe が読む。何回揺れて、何秒で止まるかを、数字で見るため）。J は、固い板（frame）の一次の変換
window.__phys = () => PHYS.map((s) => ({ id: s.id, phi: s.phi, phi2: s.phi2, by: s.by, J: s.frameObj ? Array.from(s.frameObj.J) : null }));

// ---- 計測用（?probe=1）: 今の姿勢で、頭の輪郭・あご先・瞳が画面のどこへ行くかをページのタイトルに書き出す。
// 顔のパーツの位置関係を、姿勢ごとに数字で比べるためのもの（読むのは partsgen/tools/ref/probe.mjs。奥の目と輪郭は eyeedge.py）
if (q.has('probe')) {
  setTimeout(() => {
    const o = [0, 0], Rr = model.curves.face.R, pts = [];
    for (let i = 0; i < Rr.length; i += 4) {
      const y = FACE_TOP + i;
      surfMap(SKIN, HX - Rr[i], y, o); const xl = o[0], yl = o[1];
      surfMap(SKIN, HX + Rr[i], y, o);
      pts.push([xl, yl, o[0], o[1]]);
    }
    surfMap(SKIN, HX, FACE_TOP, o); const top = [o[0], o[1]];
    surfMap(SKIN, HX, FACE_TOP + Rr.length - 1, o); const chin = [o[0], o[1]];
    const e = {};
    for (const k of ['R', 'L']) { eyes[k].group.apply(eyes[k].cx, eyes[k].cy, o); e[k] = [o[0], o[1]]; }
    // 鼻と口（基準点と、口の左右の端）。目・あご先との位置関係を、数字で比べるため
    const mg = mouth.group, mc = model.curves.mouth;
    nose.apply(nose.ax, nose.ay, o); const nz = [o[0], o[1]];
    mg.apply(mg.ax, mg.ay, o); const mo = [o[0], o[1]];
    mg.apply(mc.xa, mg.ay, o); const mL = [o[0], o[1]];
    mg.apply(mc.xb, mg.ay, o); const mR = [o[0], o[1]];
    document.title = 'PROBE' + JSON.stringify({ top, chin, e, pts, nose: nz, mouth: mo, mouthL: mL, mouthR: mR, R0, HX });
  }, 1500);
}
