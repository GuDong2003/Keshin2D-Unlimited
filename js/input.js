// 入力（マウス・Webカメラ・マイクの口パク・口パクデモ・デモのひとり芝居・自動のまばたきと視線）。avatar.js から分けた（Unlimited のリファクタリングの段階 1。中身は変えていない）。
// env: avatar.js の値と関数（$・DEG・EXPR・EXPR_TEST・JS_V・MODEL_NAME・PARAMS・ST・TAU・URLSET・USER・YAW_TEST・body・clamp・cur・eyeTune・keyMouth・kmVow・lerp・model・q・smoother・sstep・status・target）、そのときの値（getter）: setExpr・setMode
export async function setupInput(env) {
  const { $, DEG, EXPR, EXPR_TEST, JS_V, MODEL_NAME, PARAMS, ST, TAU, URLSET, USER, YAW_TEST, body, clamp, cur, eyeTune, i18n, keyMouth, kmVow, lerp, model, q, smoother, sstep, status, target } = env;
  const { t } = i18n;
  // ---- 入力: マウス / デモ / Webカメラ / マイク / 自動まばたき ----------------
  const mouse = { x: 0, y: 0 };
  ST.previewT0 = -1;   // 「ためしに動かす」を始めた時刻（秒。-1 = していない）
  // ためしに動かす: 手で止めているときは、前の動かし方へ戻してから。マウスのときだけ動く（カメラ・おまかせでは、もう動いている）
  // 始まりの時刻は、次のコマで、コマの時計（time）から決める（-2 = 次のコマで始める）。押した時刻（performance.now）にすると、
  // コマの時計が、押した時刻より少し前のことがあり（コマの始まりの時刻のため）、始まる前に「終わった」として取り消された（重いモデルで、毎回）
  function previewMotion() { if (ST.mode === 'manual') env.setMode(ST.lastLive); if (ST.mode === 'mouse') ST.previewT0 = -2; }
  addEventListener('pointermove', (e) => {
    mouse.x = clamp((e.clientX / innerWidth) * 2 - 1, -1, 1);
    mouse.y = clamp((e.clientY / innerHeight) * 2 - 1, -1, 1);
  });

  // 自動まばたき。閉じるのは加速しながら速く、開くのは減速しながら少しゆっくり。開いた直後に一瞬だけ見開く。
  // 種類は 3 つ（ふつう・二度・長め）で、時間は毎回少し変える（時間と割合は PuruPuruPNGTuber の blinkEventSteps に合わせた）
  const rnd = (a, b) => a + Math.random() * (b - a);
  const blink = { next: 1200, steps: null, i: 0, t0: 0 };
  function blinkSteps() {
    const r = Math.random();   // [閉じる, 閉じたまま, 開く, 次までの間] ms
    if (r < 0.18) return [[rnd(62, 86), rnd(32, 56), rnd(108, 146), rnd(86, 142)], [rnd(58, 82), rnd(30, 52), rnd(118, 158), 0]];
    if (r < 0.27) return [[rnd(72, 98), rnd(120, 210), rnd(150, 210), 0]];
    return [[rnd(62, 90), rnd(32, 66), rnd(122, 178), 0]];
  }
  const BLINK_ANT = 18, BLINK_POP = 95;   // 閉じる前の小さな見開き、開いた直後の見開き（ms）
  function autoBlink(time) {
    if (!blink.steps) {
      if (time < blink.next) return 1;
      blink.steps = blinkSteps(); blink.i = 0; blink.t0 = time;
    }
    const s = blink.steps[blink.i], last = blink.i === blink.steps.length - 1;
    let t = time - blink.t0;
    if (t < s[0]) {
      if (t < BLINK_ANT) return 1 + 0.05 * Math.sin(Math.PI * t / BLINK_ANT);
      const u = (t - BLINK_ANT) / Math.max(1, s[0] - BLINK_ANT);
      return 1 - u * u * u;
    }
    t -= s[0];
    if (t < s[1]) return 0;
    t -= s[1];
    if (t < s[2]) return (1 - Math.pow(1 - t / s[2], 3)) * 1.04;
    t -= s[2];
    const tail = last ? BLINK_POP : s[3];
    if (t < tail) return 1 + 0.04 * (1 - smoother(clamp(t / BLINK_POP, 0, 1)));
    if (last) { blink.steps = null; blink.next = time + (Math.random() < 0.2 ? rnd(850, 1500) : rnd(1900, 4600)); return 1; }
    blink.i++; blink.t0 = time;
    return 1;
  }
  // ときどき視線を小さく動かす
  const saccade = { next: 2000, x: 0, y: 0 };
  function autoGaze(time) {
    if (time > saccade.next) {
      saccade.x = (Math.random() - 0.5) * 0.35; saccade.y = (Math.random() - 0.5) * 0.2;
      saccade.next = time + rnd(1200, 4000);
    }
  }
  // 視線は、ばねで追う（少し行きすぎてから戻る）。f 速さ(Hz)、d 止まりやすさ、r 目標の動きへの先回り
  const MOUSE_ROLL = typeof model.mouseRoll === 'number' ? model.mouseRoll : 1;   // マウスの左右で、首をかしげる量の倍率（書かなければ 1）
  const GAZE_SPRING = { gazeX: { f: 6.2, d: 0.82, r: 0.2, v: 0, pt: null }, gazeY: { f: 5.8, d: 0.84, r: 0.16, v: 0, pt: null } };
  function gazeStep(g, key, dt) {
    const tg = target[key];
    if (g.pt === null) g.pt = tg;
    const b = eyeTune.gazeBounce * USER.puru, d = b <= 1 ? lerp(1, g.d, b) : lerp(g.d, 0.5, b - 1), r = g.r * Math.min(b, 1);
    const n = Math.max(1, Math.ceil(dt / (1 / 120))), h = dt / n, tv = (tg - g.pt) / dt, om = TAU * g.f;
    for (let i = 0; i < n; i++) {
      g.v += (om * om * (tg - cur[key]) + 2 * d * om * (r * tv - g.v)) * h;
      cur[key] += g.v * h;
    }
    cur[key] = clamp(cur[key], -1.2, 1.2);
    g.pt = tg;
  }

  // Webカメラ（MediaPipe Face Landmarker）。同梱の vendor/mediapipe/ から、押したときに 1 回だけ読み込む（ネットは使わない。
  // 版を替えるときは、vendor/mediapipe/ の中身と SHASUMS256.txt、THIRD_PARTY_NOTICES.md も替える）
  const MP_VER = '0.10.14';
  const MP_DIR = new URL(`../vendor/mediapipe/tasks-vision/${MP_VER}/`, import.meta.url).href.replace(/\?.*$/, '');
  const MP_MODEL = new URL('../vendor/mediapipe/face_landmarker/float16/1/face_landmarker.task', import.meta.url).href.replace(/\?.*$/, '');
  const MP_POSE = new URL('../vendor/mediapipe/pose_landmarker_lite/float16/1/pose_landmarker_lite.task', import.meta.url).href.replace(/\?.*$/, '');
  const MP_HAND = new URL('../vendor/mediapipe/hand_landmarker/float16/1/hand_landmarker.task', import.meta.url).href.replace(/\?.*$/, '');
  ST.landmarker = null; ST.camReady = false; ST.camStarting = false; ST.lastVideoTime = -1;
  // 読み取る物の切り替え（顔・体・手）。パネルの「トラッキング」で切り替える。
  // 「カメラ」を押すたびに、顔だけに戻す（ST.resetTrack。ui.js の setMode が呼ぶ）。体と手は、使う人が入れたときだけ読む（ブラウザには覚えない。使う人の希望）。
  // 体と手は、今は確認の小窓に描くだけで、アバターの動きには、まだ使わない（読み取った点は ST.pose・ST.hands に置く。上半身・手を動かすときの足掛かり）。
  // 体と手のモデルは、入れたときに初めて読み込む（入れていなければ、重さは前と同じ）。顔を外すと、カメラでは顔を読まず、正面でまばたきだけする
  try { localStorage.removeItem('keshin2d.ui.camTrack.v1'); } catch (e) { /* 前の版が覚えていた選び方を消す。消せなくても使わない */ }
  ST.track = { face: true, body: false, hand: false };
  ST.pose = null; ST.hands = null; ST.handednesses = null; ST.handWorld = null; ST.handFrameSeq = 0;
  const trk = { mp: null, files: null, body: null, hand: null, loading: { body: false, hand: false }, ms: 0 };
  async function loadTracker(kind) {
    if (!trk.mp || trk[kind] || trk.loading[kind]) return;
    trk.loading[kind] = true;
    try {
      trk[kind] = kind === 'body'
        ? await trk.mp.PoseLandmarker.createFromOptions(trk.files, { baseOptions: { modelAssetPath: MP_POSE, delegate: 'GPU' }, runningMode: 'VIDEO', numPoses: 1 })
        : await trk.mp.HandLandmarker.createFromOptions(trk.files, {
            baseOptions: { modelAssetPath: MP_HAND, delegate: 'GPU' },
            runningMode: 'VIDEO',
            numHands: 2,
            minHandDetectionConfidence: 0.62,
            minHandPresenceConfidence: 0.62,
            minTrackingConfidence: 0.58,
          });
    } catch (err) {
      console.error(err);
      status(t('status.trkFail', { kind: t(kind === 'body' ? 'cam.body' : 'cam.hand'), err: err.message }));
    } finally {
      trk.loading[kind] = false;
    }
  }
  // 顔を外したとき、カメラが動かしていた表情まわりの値を、初期値へ戻す
  function faceRest() {
    if (!ST.micOn) restMouth();
    for (const k of ['mouthForm', 'mouthWidth', 'browY', 'browAngle', 'eyeSmile']) if (P_OF[k]) target[k] = P_OF[k].def;
  }
  ST.setTrack = (kind, on) => {
    if (!(kind in ST.track)) return;
    ST.track[kind] = !!on;
    if (kind === 'face' && !on) faceRest();
    if (kind === 'body' && !on) ST.pose = null;
    if (kind === 'hand' && !on) { ST.hands = null; ST.handednesses = null; ST.handWorld = null; ST.handFrameSeq = (ST.handFrameSeq || 0) + 1; }
    if (on && kind !== 'face') loadTracker(kind);
  };
  ST.resetTrack = () => { ST.setTrack('face', true); ST.setTrack('body', false); ST.setTrack('hand', false); };
  async function startCamera() {
    if (ST.camReady) { status(t('status.camReady')); return; }
    status(t('status.camPrep'));
    // 準備の最中に、もう 1 回呼ばれても、2 重に始めない。2 重に始めると、先の再生が打ち切られて（AbortError）、
    // 動かし方がマウスへ戻るのに、あとの準備が終わって「カメラで追従中」と出る（URL の mode=camera で起きた。起動時に setMode が 2 回呼ばれる）
    if (ST.camStarting) return;
    ST.camStarting = true;
    try {
      const cam = $('#cam');
      cam.srcObject = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 }, audio: false });
      await cam.play();
      const mp = await import(MP_DIR + 'vision_bundle.mjs');
      const files = await mp.FilesetResolver.forVisionTasks(MP_DIR + 'wasm');
      ST.landmarker = await mp.FaceLandmarker.createFromOptions(files, {
        baseOptions: {
          modelAssetPath: MP_MODEL,
          delegate: 'GPU',
        },
        runningMode: 'VIDEO', numFaces: 1, outputFaceBlendshapes: true, outputFacialTransformationMatrixes: true,
      });
      // 確認の小窓に描く線（顔の輪郭・目・眉・唇・瞳）。MediaPipe の決まった組み合わせを使う
      const FL = mp.FaceLandmarker, CON = [];
      for (const k of ['FACE_OVAL', 'LEFT_EYE', 'RIGHT_EYE', 'LEFT_EYEBROW', 'RIGHT_EYEBROW', 'LIPS', 'LEFT_IRIS', 'RIGHT_IRIS']) for (const c of FL['FACE_LANDMARKS_' + k] || []) CON.push(c);
      const pts = new Set(NOSE_PTS); for (const c of CON) { pts.add(c.start); pts.add(c.end); }
      pv.con = CON; pv.pts = [...pts];
      // 体は、上半身（肩・ひじ・手首・腰）の線だけ。手は、指の線を全部
      pv.bodyCon = (mp.PoseLandmarker.POSE_CONNECTIONS || []).filter((c) => BODY_PTS.includes(c.start) && BODY_PTS.includes(c.end));
      pv.handCon = mp.HandLandmarker.HAND_CONNECTIONS || [];
      trk.mp = mp; trk.files = files;
      for (const k of ['body', 'hand']) if (ST.track[k]) loadTracker(k);   // 待たない（顔の追従は、先に始める）
      ST.camReady = true;
      document.body.classList.add('cam-live');   // 確認の小窓は、カメラのときだけ出る（CSS の body.mode-camera.cam-live）
      // 準備の間に、ほかの動かし方へ切り替えられていたら、表示は出さない（次に Web カメラを押したとき、すぐ始まる）
      if (ST.mode === 'camera') status(t('status.camReady'));
    } catch (err) {
      console.error(err);
      if (ST.mode === 'camera') env.setMode('mouse');
      status(t('status.camFail', { err: err.message }));
    } finally {
      ST.camStarting = false;
    }
  }
  // カメラの確認の小窓（右下）。映像そのものは出さず、読み取った点と線だけを描く（配信に、うっかり顔が写らないように）。
  // 顔は青・体は緑・手は赤。左右は、前の小窓（映像を鏡写しで出していた）と同じく、鏡写しで描く
  const NOSE_PTS = [168, 6, 197, 195, 5, 4, 1, 19, 94, 2, 98, 327, 64, 294, 240, 460];   // 鼻すじと小鼻（決まった組み合わせに鼻が無いので、点だけ）
  const BODY_PTS = [11, 12, 13, 14, 15, 16, 23, 24];   // 体の点の番号: 肩・ひじ・手首・腰（左右）
  const COL = { face: ['rgba(70, 130, 220, .75)', '#3f7fd9'], body: ['rgba(40, 170, 90, .8)', '#22a35a'], hand: ['rgba(220, 70, 70, .8)', '#d94040'] };
  const pv = { con: [], pts: [], bodyCon: [], handCon: [], cv: null, g: null, fps: 0, n: 0, t0: 0 };
  function drawMarks(lm, con, pts, col, r, vis) {
    const g = pv.g, W = pv.cv.width, H = pv.cv.height, X = (p) => (ST.mirror ? (1 - p.x) : p.x) * W, Y = (p) => p.y * H;
    // 体の点は、写っていそうな物だけ（vis）。顔と手の点にも visibility は付くが、いつも 0（MediaPipe 0.10.14。値が入るのは体だけ）なので、見ない
    // （前は全部の点で見ていて、顔と手が 1 つも描かれなかった。使う人の報告）
    const ok = (p) => p && (!vis || p.visibility > 0.5);
    g.strokeStyle = col[0]; g.lineWidth = 2; g.lineJoin = 'round';
    g.beginPath();
    for (const c of con) { const a = lm[c.start], b = lm[c.end]; if (!ok(a) || !ok(b)) continue; g.moveTo(X(a), Y(a)); g.lineTo(X(b), Y(b)); }
    g.stroke();
    g.fillStyle = col[1];
    g.beginPath();
    for (const i of pts) { const p = lm[i]; if (!ok(p)) continue; g.moveTo(X(p) + r, Y(p)); g.arc(X(p), Y(p), r, 0, TAU); }
    g.fill();
  }
  const HAND_PTS = Array.from({ length: 21 }, (_, i) => i);
  function drawPreview(face, time) {
    if (!document.body.classList.contains('mode-camera') || document.body.classList.contains('campv-off') || document.body.classList.contains('noui')) return;
    if (!pv.cv) { pv.cv = $('#campv canvas'); pv.g = pv.cv.getContext('2d'); }
    pv.n++; if (time - pv.t0 >= 1000) { pv.fps = Math.round(pv.n * 1000 / (time - pv.t0)); pv.n = 0; pv.t0 = time; }
    const g = pv.g, T = ST.track;
    g.clearRect(0, 0, pv.cv.width, pv.cv.height);
    if (T.body && ST.pose) drawMarks(ST.pose, pv.bodyCon, BODY_PTS, COL.body, 4, true);
    if (T.face && face) drawMarks(face, pv.con, pv.pts, COL.face, 2.6);
    if (T.hand && ST.hands) for (const h of ST.hands) drawMarks(h, pv.handCon, HAND_PTS, COL.hand, 3);
    // 上: 速さと、読み取りにかかった時間（重さの目安）。その下: 見つからない物・準備中の物
    g.font = '22px -apple-system, "PingFang SC", "Microsoft YaHei", "Segoe UI", "Yu Gothic UI", sans-serif'; g.textBaseline = 'top';
    g.fillStyle = '#8a90a2';
    g.fillText(t('status.pvFps', { fps: pv.fps, ms: Math.round(trk.ms) }), 14, 12);
    const msg = [];
    if (!T.face && !T.body && !T.hand) msg.push(t('status.pvNone'));
    if (T.face && !face) msg.push(t('status.pvNoFace'));
    if (T.body) msg.push(!trk.body ? t('status.pvBodyLoad') : !ST.pose ? t('status.pvNoBody') : '');
    if (T.hand) msg.push(!trk.hand ? t('status.pvHandLoad') : !ST.hands ? t('status.pvNoHand') : '');
    g.fillStyle = '#c0605a';
    let y = 40; for (const m of msg) if (m) { g.fillText(m, 14, y); y += 27; }
  }
  function trackCamera(time) {
    const cam = $('#cam');
    if (!ST.camReady || cam.currentTime === ST.lastVideoTime) return;
    ST.lastVideoTime = cam.currentTime;
    const t0 = performance.now();
    const res = ST.track.face ? ST.landmarker.detectForVideo(cam, time) : null;
    if (ST.track.body && trk.body) { const r = trk.body.detectForVideo(cam, time); ST.pose = (r.landmarks && r.landmarks[0]) || null; }
    if (ST.track.hand && trk.hand) {
      const r = trk.hand.detectForVideo(cam, time);
      ST.hands = r.landmarks && r.landmarks.length ? r.landmarks : null;
      ST.handednesses = r.handednesses && r.handednesses.length ? r.handednesses : null;
      ST.handWorld = r.worldLandmarks && r.worldLandmarks.length ? r.worldLandmarks : null;
      ST.handFrameSeq = (ST.handFrameSeq || 0) + 1;
    }
    const ms = performance.now() - t0;
    trk.ms = trk.ms ? lerp(trk.ms, ms, 0.1) : ms;
    const faceLm = res && res.faceLandmarks && res.faceLandmarks[0];
    const camAsp = (cam.videoWidth > 0 && cam.videoHeight > 0) ? (cam.videoWidth / cam.videoHeight) : (4 / 3);
    ST.camAspect = camAsp;
    if (faceLm && faceLm[1]) {
      ST.faceCenterX = typeof ST.faceCenterX === 'number' ? lerp(ST.faceCenterX, faceLm[1].x, 0.14) : faceLm[1].x;
      ST.faceCenterY = typeof ST.faceCenterY === 'number' ? lerp(ST.faceCenterY, faceLm[1].y, 0.14) : faceLm[1].y;
      if (faceLm[10] && faceLm[152] && faceLm[234] && faceLm[454]) {
        const fh = Math.hypot((faceLm[152].x - faceLm[10].x) * camAsp, faceLm[152].y - faceLm[10].y);
        const fw = Math.hypot((faceLm[454].x - faceLm[234].x) * camAsp, faceLm[454].y - faceLm[234].y);
        const fs = 0.55 * fh + 0.45 * fw;
        if (fs > 0.04 && fs < 1.2) ST.faceScale = typeof ST.faceScale === 'number' ? lerp(ST.faceScale, fs, 0.08) : fs;
      }
    }
    drawPreview(faceLm, time);
    if (!res || !res.faceBlendshapes || !res.faceBlendshapes.length) return;
    const b = {};
    for (const c of res.faceBlendshapes[0].categories) b[c.categoryName] = c.score;
    const m = res.facialTransformationMatrixes[0].data; // 列優先の 4x4
    // 向きの符号: 左右（yaw）と上下（pitch）は、使う人が実機のカメラで確かめた（鏡写しで、画面と同じ向きに動く）。
    // 首のかしげ（roll）は、前は −s を掛けていて、逆向きに傾いた（使う人の報告）。カメラの行列の回転は、反時計回りが正（右手系・+Y 上）で、
    // 画面の roll は時計回りが正（+Y 下）なので、ここで 1 回だけ向きを返す（鏡写しのときは s = 1 で、そのまま）
    const s = ST.mirror ? 1 : -1;
    target.yaw = clamp((Math.atan2(m[8], m[10]) / DEG) * -s, -30, 30);
    target.pitch = clamp((Math.asin(clamp(-m[9], -1, 1)) / DEG) * -1, -25, 25);
    target.roll = clamp((Math.atan2(m[1], m[5]) / DEG) * s, -25, 25);
    target.bodyX = clamp(target.yaw / 60, -1, 1);
    const eye = (v) => 1 - clamp((v - 0.12) / 0.45, 0, 1);
    const smile = ((b.mouthSmileLeft || 0) + (b.mouthSmileRight || 0)) / 2;
    const A = ST.mirror ? 'Left' : 'Right', B = ST.mirror ? 'Right' : 'Left';
    target.eyeR = eye(b['eyeBlink' + A] || 0);   // 画面左に映る目
    target.eyeL = eye(b['eyeBlink' + B] || 0);
    target.eyeSmile = clamp((smile - 0.35) / 0.4, 0, 1);
    target.gazeX = clamp((((b.eyeLookInLeft || 0) - (b.eyeLookOutLeft || 0)) + ((b.eyeLookOutRight || 0) - (b.eyeLookInRight || 0))) * 0.8 * s, -1, 1);
    target.gazeY = clamp((((b.eyeLookDownLeft || 0) + (b.eyeLookDownRight || 0)) - ((b.eyeLookUpLeft || 0) + (b.eyeLookUpRight || 0))) * 0.7, -1, 1);
    target.browY = clamp((b.browInnerUp || 0) * 1.4 - ((b.browDownLeft || 0) + (b.browDownRight || 0)) * 0.8, -1, 1);
    target.browAngle = clamp(((b.browDownLeft || 0) + (b.browDownRight || 0)) * 0.9 - (b.browInnerUp || 0) * 0.8, -1, 1);
    // model.camMouth（書かなければ前と同じ: 倍率 1.6・上限 1）: {"dead": この開きまでは閉じたまま, "gain": 倍率, "max": 上限}。
    // ふつうに話しただけで、いちばん大きく開いた口（laugh）まで開いて、かわいくなかった（usagi）
    if (!ST.micOn) {
      const j = b.jawOpen || 0, CM = model.camMouth && typeof model.camMouth === 'object' ? model.camMouth : null;
      target.mouthOpen = CM ? clamp(Math.max(0, j - (CM.dead || 0)) * (typeof CM.gain === 'number' ? CM.gain : 1.6), 0, typeof CM.max === 'number' ? CM.max : 1) : clamp(j * 1.6, 0, 1);
    }
    target.mouthForm = clamp(smile * 1.3 - ((b.mouthFrownLeft || 0) + (b.mouthFrownRight || 0)) * 0.7, -1, 1);
    target.mouthWidth = clamp(1 - (b.mouthPucker || 0) * 0.6 + smile * 0.15, 0.4, 1.3);
  }

  // マイクの音量で口を開ける
  ST.micOn = false; ST.analyser = null; ST.micBuf = null;
  // ---- 口パク（マイクの音 → 母音 → 口の形）------------------------------------
  // js/lipsync.js が、マイクの音から「あ・い・う・え・お」の重みと声の大きさを出す。
  // ここでは、それを口の形（開き・幅・すぼめ・歯）に直す。口角の上がり下がり（mouthForm）は表情の側が持つので、
  // 同じ「あ」でも、笑顔なら弓なりに、怒りなら山形になる
  const LS = await import('./lipsync.js?v=' + JS_V);
  const lipSet = LS.loadSettings();
  ST.lip = null;
  // 母音ごとの、口の開き（mouthOpen）と幅（mouthWidth）。初期値は model.json の mouthShapes（キャラの設定。開き・幅のほかの項目は、
  // 式で描く口（前の作り方。外した）の値で、使わない）。口パクで、どのキーをどれだけ開くかに使う
  const SHAPE_KEYS = [
    { key: 'open', min: 0, max: 1, to: 'mouthOpen' },
    { key: 'width', min: 0.4, max: 1.3, to: 'mouthWidth' },
  ];
  const SHAPE_DEF = {
    a: { open: 0.85, width: 1.05 }, i: { open: 0.3, width: 1.2 }, u: { open: 0.32, width: 0.5 }, e: { open: 0.4, width: 1.2 }, o: { open: 0.75, width: 0.62 },
  };
  const VOWEL_SHAPE = {};
  for (const v of LS.VOWELS) VOWEL_SHAPE[v] = Object.assign({}, SHAPE_DEF[v], (model.mouthShapes || {})[v] || {});
  // キーの形の口の、母音ごとの形の足し（操作パネルの「母音の口の大きさ」。ブラウザに保存する）。
  // 絵の線を、閉じた口のまん中の線から縦に伸び縮み・横に伸び縮み・上下にずらす。
  // 初期値は model.json の keyMouthShapes（char.json の同じ名前）。書かなければ、倍率 1・ずれ 0 = 前と同じ形
  const KM_SHAPE_KEYS = [
    { key: 'open', label: '開き（倍率）', i18nKey: 'km.open', min: 0.4, max: 1.6 },
    { key: 'width', label: '幅（倍率）', i18nKey: 'km.width', min: 0.6, max: 1.4 },
    { key: 'y', label: '上下の位置', i18nKey: 'km.y', min: -1, max: 1 },
  ];
  const KM_SHAPE = {}, KM_SHAPE_KEY = MODEL_NAME + '.keyMouthShapes.v1';
  for (const v of LS.VOWELS) KM_SHAPE[v] = Object.assign({ open: 1, width: 1, y: 0 }, (model.keyMouthShapes || {})[v] || {});
  const KM_SHAPE_INIT = JSON.parse(JSON.stringify(KM_SHAPE));
  try { const sv = JSON.parse(localStorage.getItem(KM_SHAPE_KEY) || '{}'); for (const v of LS.VOWELS) for (const k of KM_SHAPE_KEYS) if (typeof (sv[v] || {})[k.key] === 'number') KM_SHAPE[v][k.key] = clamp(sv[v][k.key], k.min, k.max); } catch (e) { /* 保存が使えない環境では初期値 */ }
  for (const v of LS.VOWELS) {   // URL の set=（OBS 用の URL）
    const sv = (URLSET.vowels || {})[v] || {};
    for (const k of KM_SHAPE_KEYS) if (typeof sv[k.key] === 'number' && isFinite(sv[k.key])) KM_SHAPE[v][k.key] = clamp(sv[k.key], k.min, k.max);
  }
  keyMouth.shapeMod = KM_SHAPE;
  const P_OF = {}; for (const pr of PARAMS) P_OF[pr.key] = pr;
  const P_WIDTH = P_OF.mouthWidth;
  const lipNow = { vol: 0, top: '' };       // 画面の表示用
  // w: 母音の重み、vol: 声の大きさ 0〜1、voiced: 声（母音）らしさ 0〜1。loud を渡すと、声の大きさによらずその開きにする（形の確認用）
  function applyVowels(w, vol, voiced, loud) {
    kmVow.a = w.a || 0; kmVow.i = w.i || 0; kmVow.u = w.u || 0; kmVow.e = w.e || 0; kmVow.o = w.o || 0;   // キーの形の口（keyMouth）用
    kmVow.vol = loud !== undefined ? loud : Math.pow(Math.max(vol, 0), 0.55) * lerp(0.55, 1, voiced);
    let sum = 0, top = '', tv = 0;
    const acc = {}; for (const k of SHAPE_KEYS) acc[k.key] = 0;
    for (const v of LS.VOWELS) { const kw = w[v]; sum += kw; for (const k of SHAPE_KEYS) acc[k.key] += kw * VOWEL_SHAPE[v][k.key]; if (kw > tv) { tv = kw; top = v; } }
    const talk = loud !== undefined ? 1 : sstep(0.02, 0.22, vol);
    if (sum < 1e-3) { sum = 1; for (const k of SHAPE_KEYS) acc[k.key] = k.key === 'open' ? 0.6 : P_OF[k.to].def; }
    for (const k of SHAPE_KEYS) {
      const val = acc[k.key] / sum;
      if (k.key === 'open') target.mouthOpen = clamp(val * (loud !== undefined ? loud : Math.pow(vol, 0.55) * 1.15 * lerp(0.55, 1, voiced)), 0, 1);   // 息だけの音（さ行など）は小さく開く
      else target[k.to] = lerp(P_OF[k.to].def, val, talk);
    }
    lipNow.vol = vol; lipNow.top = talk > 0.3 ? top : '';
  }
  function restMouth() { kmVow.vol = 0; target.mouthOpen = 0; for (const k of SHAPE_KEYS) if (k.key !== 'open') target[k.to] = P_OF[k.to].def; }
  ST.shapeEdit = q.get('vowel') || '';      // 形を調整中の母音（その形のまま止める）。URL の vowel=a などでも指定できる
  async function startMic() {
    try {
      ST.lip = await LS.startLipSync(lipSet);
      ST.micOn = true;
    } catch (err) {
      status(t('status.micFail', { err: err.message }));
      $('#mic').checked = false;
    }
  }
  function stopMic() {
    ST.micOn = false;
    if (ST.lip) { ST.lip.stop(); ST.lip = null; }
    restMouth();
    lipNow.vol = 0; lipNow.top = '';
  }
  function trackMic() {
    const r = ST.lip.read();
    applyVowels(r.w, r.vol, r.voiced);
  }
  // 口パクデモ: 音は出さず、せりふ（ひらがな）の母音どおりに口を動かす。操作パネルのボタン、または ?talkdemo=1
  //   1 文字（1 拍）ごとに母音の形にし、拍の間は少しだけ閉じる。ま行・ば行・ぱ行は、いったん唇を閉じる。
  //   「ん」は小さく開いたまま、「っ」と「、」「。」は閉じて間を取る。「ー」は前の母音をのばす
  const TALK_TEXT = model.talkDemo || 'こんにちは、くらげちゃんです。きょうも いちにち、よろしくおねがいします。えへへ、うまく しゃべれてるかな。みてくれて、ありがとー。';
  const KANA_V = { a: 'あかさたなはまやらわがざだばぱゃぁ', i: 'いきしちにひみりぎじぢびぴぃ', u: 'うくすつぬふむゆるぐずづぶぷゅぅ', e: 'えけせてねへめれげぜでべぺぇ', o: 'おこそとのほもよろをごぞどぼぽょぉ' };
  const KANA_CLOSE = 'まみむめもばびぶべぼぱぴぷぺぽ';
  function buildLine(TEXT) {
    const T = [], acc = [0]; let t = 0, prev = 'a', n = 0;   // acc: 句の頭の時刻（頭の小さなうなずきに使う）
    for (const ch of TEXT) {
      n++;
      const rnd = (k) => { const x = Math.sin(n * 12.9898 + k * 78.233) * 43758.5453; return x - Math.floor(x); };   // 決まった乱れ（毎回同じ動き）
      let v = null;
      for (const k in KANA_V) if (KANA_V[k].includes(ch)) v = k;
      if (v) { const d = 0.125 + 0.035 * rnd(1); T.push({ t0: t, t1: t + d, v, vol: 0.62 + 0.38 * rnd(2), close: KANA_CLOSE.includes(ch) }); t += d; prev = v; }
      else if (ch === 'ー' || ch === '〜') { T.push({ t0: t, t1: t + 0.2, v: prev, vol: 0.7, long: true }); t += 0.2; }
      else if (ch === 'ん') { T.push({ t0: t, t1: t + 0.12, v: 'u', vol: 0.12, long: true }); t += 0.12; }
      else if (ch === 'っ') t += 0.09;
      else if (ch === '、' || ch === ' ' || ch === '　') { t += ch === '、' ? 0.28 : 0.1; acc.push(t); }
      else if (ch === '…') t += 0.3;
      else if (ch === '！' || ch === '？') t += 0.2;
      else if (ch === '。') t += 0.75;
    }
    return { T, len: t + 0.4, end: T.length ? T[T.length - 1].t1 : t, acc };
  }
  const talkLine = buildLine(TALK_TEXT);
  ST.talkDemo = q.has('talkdemo') ? 0 : -1;
  function trackTalkDemo(time) {
    const t = (time / 1000 - ST.talkDemo) % talkLine.len;
    const m = talkLine.T.find((x) => t >= x.t0 && t < x.t1);
    if (!m) { applyVowels(oneHot, 0, 1); return; }
    for (const v of LS.VOWELS) oneHot[v] = v === m.v ? 1 : 0;
    const x = (t - m.t0) / (m.t1 - m.t0);
    let e = m.long ? 1 : 0.55 + 0.45 * Math.sin(Math.PI * x);        // 拍の間は少しだけ閉じる
    if (m.close) e *= sstep(0.15, 0.5, x);                           // ま行・ば行・ぱ行は、いったん閉じてから開く
    applyVowels(oneHot, m.vol * e, 1);
  }
  // 確認用: マイクなしで「あ・い・う・え・お」を順に言わせる（?lipdemo=1、または操作パネルの「あいうえお と言わせる」）
  ST.lipDemo = q.has('lipdemo') ? 0 : -1;
  const oneHot = { a: 0, i: 0, u: 0, e: 0, o: 0 };
  function trackLipDemo(time) {
    const T = 0.5, t = (time / 1000 - ST.lipDemo) / T, k = Math.floor(t);
    if (k >= 10) { ST.lipDemo = q.has('lipdemo') ? time / 1000 : -1; applyVowels(oneHot, 0, 1); return; }
    for (const v of LS.VOWELS) oneHot[v] = 0;
    oneHot[LS.VOWELS[k % 5]] = 1;
    applyVowels(oneHot, Math.pow(Math.sin(Math.PI * clamp((t - k) / 0.85, 0, 1)), 0.6), 1);
  }

  // ---- デモ（ひとり芝居）------------------------------------------------------
  // 人が話しているときの動きを、決まった台本（ACT）と、いつも掛かっている小さな動きの重ね合わせで作る。
  //   ・目が先、頭があと: 見る先（look）が変わると、まず視線が飛び、頭は 0.1 秒ほど遅れて、ゆっくり追いかける。
  //     頭が追いつくにつれて、目は顔の正面へ戻る（視線は、見る先に止まったまま）
  //   ・頭の動きは、動き出しが速く、止まりぎわがゆっくり（mj）。まっすぐでなく、少し沈む弧を通る。横を向くと、少しかしげる
  //   ・大きく視線を動かすときは、まばたきをはさむ
  //   ・話すときは、声の強さに合わせて頭が小さく動き、句の頭で小さくうなずく
  //   ・止まっているときも、ゆっくりした ゆらぎ が掛かっている（同じ周期のくり返しに見えないよう、周期の違う波を重ねる）
  // 台本の 1 行: d 前の行からの秒 / a 前のせりふが終わってからの秒
  //   look [x, y] 見る先（-1〜1。x 右が +、y 上が +）、follow 頭がどれだけそちらを向くか、head [x, y] 頭の向きを直接指定（上目づかい・横目）
  //   dur 頭の動きにかける秒、lag 目から頭までの遅れ、tilt かしげ(°)、lean 体の左右
  //   sink 頭と体を沈める(px。居眠り)
  //   expr 表情、smile 目を開けたままのほほえみ、eye 目の開き、eyeRate その速さ、wink 片目を閉じる、blink 1 まばたきを入れる / 0 入れない
  //   say せりふ（ひらがな。口が母音どおりに動く。画面の下にも出す）
  //   nod うなずき・shake 首を横に振る { n 回数, amp 大きさ(°), per 1 回の秒 }、hop 小さくはねる、laugh 笑って体がゆれる(秒)、spin 目が回る(秒)
  // ダイジェスト版デモ台本（約 14 秒で 1 周。振り向き・かしげの揺れ、口パク、主要表情をテンポよく見せる）
  const ACT = [
    // 1. 気づく → あいさつ（にこ＋うなずき）
    { d: 0, look: [0.45, -0.1], follow: 0.5, dur: 0.01, lag: 0, expr: '通常', eye: 1, smile: 0, tilt: 3, wink: 0, lean: 0, sink: 0, blink: 0 },
    { d: 0.45, look: [0, 0], follow: 0.95, dur: 0.38, expr: 'にこ', say: 'こんにちはー！', nod: { n: 1, amp: 14, per: 0.45 }, tilt: 6 },
    // 2. 左右に振って髪・傘の揺れを見せる → キラキラ
    { a: 0.15, expr: '通常', smile: 0.4, look: [0.85, 0.08], follow: 0.95, dur: 0.42, tilt: -8 },
    { d: 0.95, look: [-0.85, 0.05], follow: 0.95, dur: 0.46, tilt: 9 },
    { d: 1.05, look: [0, 0.05], follow: 0.95, dur: 0.36, expr: 'キラキラ', eye: 1.08, hop: 0.85, tilt: -3, smile: 0.3, say: 'みてみて！' },
    // 3. 照れ → てへ（片目ウインク）
    { a: 0.2, expr: '照れ', eye: 1, look: [-0.45, -0.3], follow: 0.6, dur: 0.42, tilt: -9, smile: 0.2, say: 'えへへ…' },
    { a: 0.15, expr: 'てへ', wink: 1, look: [0, 0], head: [-0.1, -0.04], dur: 0.35, tilt: 10 },
    // 4. びっくり（青ざめ）→ すねる（怒り）
    { d: 1.25, expr: '青ざめ', wink: 0, look: [-0.85, 0.1], follow: 0.8, dur: 0.28, lag: 0.08, eye: 1.12, hop: 0.6, tilt: -4, say: 'わっ！', blink: 0 },
    { a: 0.25, expr: '怒り', eye: 1, look: [0.75, 0.12], follow: 0.85, dur: 0.38, tilt: 7, say: 'もー！' },
    // 5. 笑顔 → ハート → ω
    { a: 0.25, expr: '笑顔', look: [0, 0.04], head: [0.05, 0.06], dur: 0.36, tilt: -5, laugh: 1.1, say: 'あはは！' },
    { a: 0.2, expr: 'ハート', look: [0, 0], head: [0, -0.06], dur: 0.42, tilt: 8, smile: 0.3 },
    { d: 1.2, expr: 'ω', head: [0, 0.03], dur: 0.35, tilt: -6, nod: { n: 1, amp: 10, per: 0.38 } },
    // 6. ぐるぐる → 首振り → おわりのあいさつ（にこ）
    { d: 1.15, expr: 'ぐるぐる', tilt: 0, spin: 1.6 },
    { d: 1.65, expr: '閉じ目', shake: { n: 2, amp: 12, per: 0.24 } },
    { d: 0.6, expr: 'にこ', eye: 1, look: [0, 0], head: [0, 0], dur: 0.38, tilt: 6, say: 'またねー！', nod: { n: 1, amp: 13, per: 0.42 } },
    { a: 0.35, expr: '通常', smile: 0.3, tilt: 0 },
    { d: 0.65 },
  ];
  { // 台本の各行の時刻を決める
    let t = 0, sayEnd = 0;
    for (const c of ACT) {
      t = 'a' in c ? Math.max(t, sayEnd) + c.a : t + (c.d || 0);
      c.t = t;
      if (c.say) { c.line = buildLine(c.say); sayEnd = t + c.line.end; }
    }
  }
  const ACT_LEN = ACT[ACT.length - 1].t;
  const act = { t0: null, i: 0, last: 0, L: [0, 0], hF: [0, 0], hT: [0, 0], hT0: 0, hDur: 0.5, amp: 0, follow: 0.6,
    tilt: 0, tiltNow: 0, lean: 0, leanNow: 0, smile: 0, smileNow: 0, eye: 1, eyeNow: 1, eyeRate: 9, wink: 0, winkNow: 0, sink: 0, sinkNow: 0,
    line: null, lineT0: 0, env: 0, g: {}, eyeR: 1, eyeL: 1, on: false };
  const mj = (x) => { x = Math.pow(clamp(x, 0, 1), 0.82); return x * x * x * (10 - 15 * x + 6 * x * x); };   // 動き出しが速く、止まりぎわがゆっくり
  const wob = (t, s) => 0.5 * Math.sin(t * 0.61 + s) + 0.3 * Math.sin(t * 1.37 + s * 2.1) + 0.2 * Math.sin(t * 2.9 + s * 3.3);   // ゆらぎ（-1〜1）
  const actHead = (t, o) => { const k = mj((t - act.hT0) / act.hDur); o[0] = lerp(act.hF[0], act.hT[0], k); o[1] = lerp(act.hF[1], act.hT[1], k); return o; };
  const hv = [0, 0];
  function actReset(ts) {
    Object.assign(act, { t0: ts, i: 0, last: 0, line: null, env: 0, g: {}, hT0: -9, hDur: 0.01 });
    act.hF = [0, 0]; act.hT = [0, 0]; act.L = [0, 0];
  }
  function actStop() {   // デモをやめたとき、デモが動かしていた値を元へ戻す
    act.on = false; act.t0 = null; act.eyeR = act.eyeL = 1; body.act = 0;
    for (const k of ['mouthForm', 'browY', 'browAngle']) target[k] = P_OF[k].def;
    if (!ST.micOn) restMouth();
  }
  function actFire(c) {
    const tc = c.t;
    if (c.look || c.head || 'follow' in c) {
      actHead(tc, hv); act.hF = [hv[0], hv[1]];
      const oL = act.L;
      if (c.look) act.L = c.look;
      if ('follow' in c) act.follow = c.follow;
      act.hT = c.head ? c.head : [act.L[0] * act.follow, act.L[1] * act.follow];
      act.amp = Math.hypot(act.hT[0] - act.hF[0], act.hT[1] - act.hF[1]);
      act.hT0 = tc + (c.lag ?? 0.1);
      act.hDur = c.dur ?? clamp(0.42 + 0.5 * act.amp, 0.42, 1.0);
      // 大きく視線を動かすときは、まばたきをはさむ
      if (c.blink !== 0 && Math.hypot(act.L[0] - oL[0], act.L[1] - oL[1]) > 0.45 && !blink.steps) blink.next = ST.nowT + 20;
    }
    if (c.blink === 1 && !blink.steps) blink.next = ST.nowT;
    // キャラで外した表情（exprHide）は、model.exprAlt（{"外した表情": "代わりの表情"}。書かなければ無し）の代わりの表情、無ければ、ふだんの顔で代える
    if (c.expr) env.setExpr(EXPR[c.expr] ? c.expr : (model.exprAlt && EXPR[model.exprAlt[c.expr]] ? model.exprAlt[c.expr] : '通常'));
    for (const k of ['tilt', 'lean', 'smile', 'eye', 'wink', 'sink']) if (k in c) act[k] = c[k];
    act.eyeRate = c.eyeRate || 9;
    if (c.line) { act.line = c.line; act.lineT0 = tc; status(c.say); }
    for (const k of ['nod', 'shake', 'hop', 'laugh', 'spin']) if (c[k]) act.g[k] = { t0: tc, v: c[k] };
  }
  function runDemo(time) {
    const ts = time / 1000;
    if (act.t0 === null) actReset(ts);
    let t = ts - act.t0;
    if (t >= ACT_LEN) { actReset(ts); t = 0; }
    act.on = true;
    while (act.i < ACT.length && ACT[act.i].t <= t) actFire(ACT[act.i++]);
    const dt = clamp(t - act.last, 0, 0.1); act.last = t;
    const ease = (k, r) => { act[k + 'Now'] += (act[k] - act[k + 'Now']) * (1 - Math.exp(-dt * r)); };
    ease('tilt', 5); ease('lean', 3); ease('smile', 6); ease('eye', act.eyeRate); ease('wink', 16); ease('sink', 2.5);
    // --- 頭: 見る先へ、遅れて、弧を通って向く
    actHead(t, hv);
    const pr = clamp((t - act.hT0) / act.hDur, 0, 1);
    let yaw = 28 * hv[0], pitch = 25 * hv[1] - 4 * Math.sin(Math.PI * pr) * Math.min(1, act.amp * 1.6);   // 上下は、値いっぱいでも上限の角度が小さいので、大きめに取る
    let roll = act.tiltNow - 0.22 * yaw, by = -act.sinkNow, gx = 0, gy = 0;
    // --- いつも掛かっている、ゆっくりした ゆらぎ
    yaw += 1.5 * wob(t, 1) + 1.2 * wob(t * 0.23, 5); pitch += 2.4 * wob(t, 2.7) + 1.6 * wob(t * 0.2, 9); roll += 1.3 * wob(t * 0.8, 4.1) + 0.8 * wob(t * 0.17, 7);
    // --- せりふ: 口と、声に合わせた頭の動き
    let envT = 0, brow = 0;
    if (!ST.micOn && !ST.shapeEdit) {   // 母音の形を調整中（母音を選んでいる間）は、せりふの口で上書きしない（前は、選んだ母音がすぐ消え、スライダーが効かなかった）
      const L = act.line, lt = t - act.lineT0, m = L && L.T.find((x) => lt >= x.t0 && lt < x.t1);
      if (m) {
        for (const v of LS.VOWELS) oneHot[v] = v === m.v ? 1 : 0;
        const x = (lt - m.t0) / (m.t1 - m.t0);
        let e = m.long ? 1 : 0.55 + 0.45 * Math.sin(Math.PI * x);
        if (m.close) e *= sstep(0.15, 0.5, x);
        applyVowels(oneHot, m.vol * e, 1); envT = m.vol * e;
      } else { applyVowels(oneHot, 0, 1); if (L && lt > L.end + 0.5) { act.line = null; status(''); } }
      if (L) for (const a0 of L.acc) { const x = (lt - a0) / 0.34; if (x > 0 && x < 1) { const k = Math.sin(Math.PI * x) ** 2; pitch -= 6 * k; by -= 1.5 * k; brow += 0.35 * k; } }
    }
    act.env += (envT - act.env) * (1 - Math.exp(-dt * 12));
    pitch -= 4 * act.env; yaw += 0.7 * act.env * Math.sin(t * 5.1);
    // --- しぐさ
    const G = act.g;
    if (G.nod) { const g = G.nod.v, x = (t - G.nod.t0) / g.per; if (x < g.n) { const k = (0.5 - 0.5 * Math.cos(TAU * x)) * Math.pow(0.7, Math.floor(x)); pitch -= g.amp * k; by -= 0.3 * g.amp * k; } }
    if (G.shake) { const g = G.shake.v, x = (t - G.shake.t0) / g.per; if (x < g.n) yaw += g.amp * Math.sin(TAU * x) * (1 - x / g.n); }
    if (G.hop) { const x = (t - G.hop.t0) / 0.3, a = G.hop.v; if (x < 1) { by += 16 * a * Math.sin(Math.PI * x); pitch += 8 * a * Math.sin(Math.PI * x); } else if (x < 1.7) by += 5 * a * Math.sin(Math.PI * (x - 1) / 0.7); }
    if (G.laugh) { const d = G.laugh.v, x = (t - G.laugh.t0) / d; if (x < 1) { const e = sstep(0, 0.12, x) * (1 - sstep(0.6, 1, x)), w = Math.sin(TAU * 4.4 * (t - G.laugh.t0)); by += 6 * e * Math.abs(w); pitch += e * (10 + 4 * w); roll += 1.5 * e * Math.sin(TAU * 1.1 * (t - G.laugh.t0)); } }
    if (G.spin) { const d = G.spin.v, u = t - G.spin.t0; if (u < d) { const e = sstep(0, 0.4, u) * (1 - sstep(d - 0.5, d, u)), ph = TAU * 0.85 * u; yaw += 11 * e * Math.sin(ph); pitch += 12 * e * Math.cos(ph); roll += 8 * e * Math.sin(ph + 1.1); gx = -0.35 * e * Math.sin(ph * 1.7); gy = 0.3 * e * Math.cos(ph * 1.7); } }
    for (const k of ['yaw', 'pitch', 'roll']) { const v = k === 'yaw' ? yaw : k === 'pitch' ? pitch : roll, P = P_OF[k]; target[k] = cur[k] = clamp(v, P.min, P.max); }
    target.bodyX = clamp(hv[0] * 0.45 + act.leanNow, -1, 1);
    body.act = by;
    // --- 目: 見る先から、頭が向いたぶんを引く（頭が追いつくと、目は正面へ戻る）
    autoGaze(time);
    target.gazeX = clamp((act.L[0] - hv[0]) * 1.5 + saccade.x * 0.5 + gx, -1, 1);
    target.gazeY = clamp(-(act.L[1] - hv[1]) * 1.5 + saccade.y * 0.5 + gy, -1, 1);
    act.eyeR = act.eyeNow; act.eyeL = act.eyeNow * (1 - act.winkNow);
    target.mouthForm = clamp(P_OF.mouthForm.def + act.smileNow * 0.42, -1, 1);
    target.browY = brow;
  }

  function updateTargets(time) {
    if (EXPR_TEST && time >= 1000 && ST.exprName !== EXPR_TEST) env.setExpr(EXPR_TEST);   // 確認用（?exprTest=笑顔）: 1 秒の所で、その表情に切り替える
    if (YAW_TEST) {   // 確認用（?yawTest=1）: 1 秒の所で、左いっぱいから右いっぱいへ振り向く。2.2 秒で正面へ戻る
      target.yaw = time < 1000 ? -30 : time < 2200 ? 30 : 0; target.roll = 0; target.pitch = 0; target.bodyX = 0;
      return;
    }
    if (ST.shapeEdit) { for (const v of LS.VOWELS) oneHot[v] = v === ST.shapeEdit ? 1 : 0; applyVowels(oneHot, 1, 1, 1); }
    else if (ST.micOn && ST.lip) trackMic();
    else if (ST.talkDemo >= 0) trackTalkDemo(time);
    else if (ST.lipDemo >= 0) trackLipDemo(time);
    if (ST.mode === 'manual') return;
    if (ST.mode === 'camera') {
      trackCamera(time);
      if (ST.track.face) return;
      // 顔を読まないとき: 正面を向いて、小さく揺れ、まばたきと視線だけ自動で動かす
      autoGaze(time);
      const tw = time / 1000;
      target.yaw = 1.5 * wob(tw, 1) + 1.0 * wob(tw * 0.23, 5);
      target.pitch = 1.1 * wob(tw, 2.7) + 0.7 * wob(tw * 0.2, 9);
      target.roll = 1.3 * wob(tw * 0.8, 4.1) + 0.8 * wob(tw * 0.17, 7);
      target.bodyX = 0; target.gazeX = saccade.x; target.gazeY = saccade.y;
    } else if (ST.mode === 'demo') runDemo(time);
    else {
      // マウス: カーソルの方を向く。体も少しついていく
      autoGaze(time);
      const tw = time / 1000;
      target.yaw = mouse.x * 28 + 1.5 * wob(tw, 1) + 1.0 * wob(tw * 0.23, 5);
      target.pitch = -mouse.y * 20 + 1.1 * wob(tw, 2.7) + 0.7 * wob(tw * 0.2, 9);
      target.roll = mouse.x * -7 * MOUSE_ROLL + 1.3 * wob(tw * 0.8, 4.1) + 0.8 * wob(tw * 0.17, 7);
      target.bodyX = mouse.x * 0.5;
      target.gazeX = clamp(mouse.x * 0.8 + saccade.x, -1, 1);
      target.gazeY = clamp(mouse.y * 0.8 + saccade.y, -1, 1);
      if (ST.previewT0 === -2) ST.previewT0 = tw;
      if (ST.previewT0 >= 0) {   // ためしの動き: 約 2.4 秒。左右に 1 往復半 → うなずき → もとの向きへ
        const u = tw - ST.previewT0, D = 2.4;
        if (u >= D || u < 0) ST.previewT0 = -1;
        else {
          const e = sstep(0, 0.12, u) * (1 - sstep(D - 0.45, D, u));
          target.yaw = lerp(target.yaw, 27 * Math.sin(TAU * u / 1.1) * (1 - sstep(1.3, 1.65, u)), e);
          target.pitch = lerp(target.pitch, -11 * Math.sin(Math.PI * clamp((u - 1.5) / 0.7, 0, 1)), e);
          target.roll = lerp(target.roll, 0, e); target.bodyX = lerp(target.bodyX, 0.3 * Math.sin(TAU * u / 1.1) * (1 - sstep(1.3, 1.65, u)), e);
        }
      }
    }
    const bl = autoBlink(time), ed = ST.mode === 'demo';
    target.eyeR = Math.min(bl * (ed ? act.eyeR : 1), 1.2); target.eyeL = Math.min(bl * (ed ? act.eyeL : 1), 1.2);
  }
  return { GAZE_SPRING, KM_SHAPE, KM_SHAPE_INIT, KM_SHAPE_KEY, KM_SHAPE_KEYS, LS, P_OF, act, actStop, blink, gazeStep, lipNow, lipSet, mouse, previewMotion, restMouth, startCamera, startMic, stopMic, updateTargets };
}
