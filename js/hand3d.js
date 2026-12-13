// WebGL2 三渲二（Cel-Shaded Toon）3D 手臂与五指骨骼蒙皮引擎 + MediaPipe 21 点真 3D 捕捉
// 特性：
//   - 零第三方 3D 库依赖，直接复用现有 WebGL2，通过独立 MSAA 离屏 FBO + 深度缓冲渲染后无干扰叠加到 2D 角色画布
//   - 18 骨骼 GPU 蒙皮（肩→肘→腕→掌→5指×3节真实指骨），任意 360° 翻掌/侧掌/屈指真 3D 自遮挡与透视
//   - 双 Pass 动漫赛璐璐着色：Pass1 暖棕 #5B3530 反面挤出描边（等屏宽线粗），Pass2 双阶平涂肤色+指尖粉晕+淡指甲
//   - 通用数据驱动：仅当 model.handRig3d 存在时启用；待机自然垂手时零开销显示原画 2D 手臂
export async function setupHand3D(env) {
  const { DEG, JS_V, ST, TAU, VIEW, bodyT, clamp, gl, lerp, model, prog, q, sstep, view } = env;
  const CFG = model && model.handRig3d && model.handRig3d.sides ? model.handRig3d : null;
  if (!CFG) {
    return {
      HAS_HAND_RIG: false,
      is2DArmHidden: () => false,
      get2DArmAlpha: () => 1,
      stepHands: () => {},
      drawHands3D: () => {},
      handAPI: null,
    };
  }

  // 加载轻量细分 3D 骨骼手网格（独立通用资产 js/hand3d_mesh.json）
  const meshUrl = new URL('./hand3d_mesh.json?v=' + (JS_V || '1'), import.meta.url).href;
  const MESH = await (await fetch(meshUrl)).json();

  function b64ToBytes(b64) {
    const bin = atob(b64);
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }
  const posRaw = new Int16Array(b64ToBytes(MESH.posB64).buffer);
  const nrmRaw = new Int8Array(b64ToBytes(MESH.nrmB64).buffer);
  const bidxRaw = b64ToBytes(MESH.bidxB64);
  const bwgtRaw = b64ToBytes(MESH.bwgtB64);
  const attrRaw = b64ToBytes(MESH.attrB64);
  const idxRaw = new Uint16Array(b64ToBytes(MESH.idxB64).buffer);
  const VCOUNT = MESH.vCount;
  const ICOUNT = MESH.iCount;
  const POS_SCALE = MESH.posScale || 3000;
  const BONES = MESH.bones;
  const NBONES = BONES.length;

  // 解码基准顶点（右手 R），并对称生成镜像左手 L（翻转 X 且交换三角形绕序保证法线朝外！）
  const posR = new Float32Array(VCOUNT * 3);
  const nrmR = new Float32Array(VCOUNT * 3);
  const posL = new Float32Array(VCOUNT * 3);
  const nrmL = new Float32Array(VCOUNT * 3);
  for (let i = 0; i < VCOUNT; i++) {
    const x = posRaw[i * 3] / POS_SCALE, y = posRaw[i * 3 + 1] / POS_SCALE, z = posRaw[i * 3 + 2] / POS_SCALE;
    const nx = nrmRaw[i * 3] / 127, ny = nrmRaw[i * 3 + 1] / 127, nz = nrmRaw[i * 3 + 2] / 127;
    posR[i * 3] = x; posR[i * 3 + 1] = y; posR[i * 3 + 2] = z;
    nrmR[i * 3] = nx; nrmR[i * 3 + 1] = ny; nrmR[i * 3 + 2] = nz;
    posL[i * 3] = -x; posL[i * 3 + 1] = y; posL[i * 3 + 2] = z;
    nrmL[i * 3] = -nx; nrmL[i * 3 + 1] = ny; nrmL[i * 3 + 2] = nz;
  }
  const idxL = new Uint16Array(ICOUNT);
  for (let i = 0; i < ICOUNT; i += 3) {
    idxL[i] = idxRaw[i];
    idxL[i + 1] = idxRaw[i + 2];
    idxL[i + 2] = idxRaw[i + 1];
  }

  // ---- WebGL2 三渲二 3D 骨骼蒙皮着色器（Pass0 描边 / Pass1 赛璐璐平涂皮肤） ----
  function compileShader(type, src) {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error('hand3d shader: ' + gl.getShaderInfoLog(s));
    return s;
  }
  const prog3d = (() => {
    const p = gl.createProgram();
    gl.attachShader(p, compileShader(gl.VERTEX_SHADER, `#version 300 es
      layout(location = 0) in vec3 aPos;
      layout(location = 1) in vec3 aNrm;
      layout(location = 2) in vec4 aBIdx;
      layout(location = 3) in vec4 aBWgt;
      layout(location = 4) in vec4 aAttr; // x=blush, y=nail, z=outlineScale(0.5=1x), w=1

      uniform mat4 uBones[19];
      uniform vec4 uView;      // (cx, cy, 1/(half*aspect), 1/half) 与 2D 引擎完全同坐标系
      uniform float uOutlineW; // 描边挤出模型像素宽度（>0 为描边 Pass，0 为皮肤 Pass）
      uniform float uPerspK;   // 轻度长焦透视系数（约 1/5200）

      out vec3 vNrm;
      out vec3 vWPos;
      out vec4 vAttr;
      out float vRestY;

      void main() {
        int i0 = int(aBIdx.x + 0.5);
        int i1 = int(aBIdx.y + 0.5);
        int i2 = int(aBIdx.z + 0.5);
        int i3 = int(aBIdx.w + 0.5);
        mat4 M = uBones[i0] * aBWgt.x + uBones[i1] * aBWgt.y + uBones[i2] * aBWgt.z + uBones[i3] * aBWgt.w;

        vec4 wp = M * vec4(aPos, 1.0);
        // 骨骼均包含均匀缩放，直接取 3x3 变换法线再归一化
        vec3 wn = normalize(mat3(M) * aNrm);

        if (uOutlineW > 0.0) {
          float os = aAttr.z * 2.0; // 编码时 128/255 ≈ 0.5 表示 1.0x
          wp.xyz += wn * (uOutlineW * os);
        }

        // 右手 3D 坐标 (+X右, +Y上, +Z朝向观众) 映射到 2D 模型坐标 (+X右, +Y下) 的 NDC + 轻度长焦透视
        float pScale = 1.0 / max(0.45, 1.0 - wp.z * uPerspK);
        vec2 rel = vec2(wp.x - uView.x, (-wp.y) - uView.y) * pScale;
        vec2 ndc = vec2(rel.x * uView.z, -rel.y * uView.w);
        // 越靠近观众 (+Z 越大) -> ndcZ 越小（通过 LEQUAL 深度测试遮挡后方部位）
        float ndcZ = clamp(-wp.z / 2400.0, -0.94, 0.94);
        if (uOutlineW > 0.0) ndcZ += 0.0008;

        vNrm = wn;
        vWPos = wp.xyz;
        vAttr = aAttr;
        vRestY = aPos.y;
        gl_Position = vec4(ndc, ndcZ, 1.0);
      }
    `));
    gl.attachShader(p, compileShader(gl.FRAGMENT_SHADER, `#version 300 es
      precision highp float;
      in vec3 vNrm;
      in vec3 vWPos;
      in vec4 vAttr;
      in float vRestY;
      out vec4 o;

      uniform int uPass;         // 0 = 描边 Pass, 1 = 赛璐璐皮肤 Pass
      uniform float uAlpha;
      uniform float uCutMinY;    // 裁切下界（前景 Pass 用于在短袖口 -3.95 处平滑衔接，避免穿出短袖外）
      uniform float uCutMaxY;    // 裁切上界（背景袖内 Pass 用于补全短袖内部大臂）
      uniform vec3 uColLit;      // 亮部象牙蜜桃肤色
      uniform vec3 uColShd;      // 暗部暖蜜桃阴影色
      uniform vec3 uColBlush;    // 指尖/指节/手肘粉嫩微晕
      uniform vec3 uColNail;     // 极淡少年指甲色
      uniform vec3 uColOutline;  // 暖深棕描边色 #5B3530

      void main() {
        if (vRestY < uCutMinY || vRestY > uCutMaxY) discard;
        // 藏在短袖袖口上方的肩顶柔和淡出，避免穿出领口
        float shFade = smoothstep(-6.95, -5.85, vRestY);
        float a = uAlpha * shFade;
        if (a <= 0.01) discard;

        if (uPass == 0) {
          o = vec4(uColOutline * a, a);
          return;
        }

        vec3 N = normalize(vNrm);
        // 与 Noy 原画一致的柔和正面略偏上补光（右手 3D：+Y 为正上方！）
        vec3 L = normalize(vec3(-0.18, 0.52, 0.83));
        float ndotl = dot(N, L);
        // 双阶二次元赛璐璐过渡带（清透柔和，保留轻微立体圆润感）
        float ramp = smoothstep(-0.18, 0.24, ndotl);
        vec3 col = mix(uColShd, uColLit, ramp);

        // 柔和边缘暖反光（消除 3D 塑料边缘感）
        float rim = pow(1.0 - clamp(N.z, 0.0, 1.0), 2.4);
        col = mix(col, uColShd * 0.985, rim * 0.22);

        // 指尖/指节/手肘淡粉红晕（与 Noy 原画一致的少年嫩肤感）
        float bl = clamp(vAttr.x, 0.0, 1.0);
        col = mix(col, uColBlush, bl * 0.38);

        // 极淡柔和椭圆指甲（仅在指背顶端区域，且加一点清透高光）
        float nl = clamp(vAttr.y, 0.0, 1.0);
        if (nl > 0.02) {
          col = mix(col, uColNail, nl * 0.54);
          float spec = pow(clamp(dot(N, normalize(vec3(-0.15, 0.40, 0.90))), 0.0, 1.0), 18.0);
          col += vec3(0.065, 0.06, 0.055) * spec * nl;
        }

        // 极细柔和内轮廓线加深（让重叠手指之间的边界在亮部也清晰可读）
        float fresnelInk = smoothstep(0.18, 0.03, clamp(N.z, 0.0, 1.0));
        col = mix(col, uColOutline * 1.38, fresnelInk * 0.16);

        o = vec4(col * a, a);
      }
    `));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error('hand3d link: ' + gl.getProgramInfoLog(p));
    return p;
  })();

  const U3 = {};
  for (const k of ['uBones', 'uView', 'uOutlineW', 'uPerspK', 'uPass', 'uAlpha', 'uCutMinY', 'uCutMaxY', 'uColLit', 'uColShd', 'uColBlush', 'uColNail', 'uColOutline']) {
    U3[k] = gl.getUniformLocation(prog3d, k);
  }

  // 合成全屏四边形着色器（将 3D 离屏 FBO 的预乘 RGBA 纹理干净叠加到 2D 主画布）
  const progComp = (() => {
    const p = gl.createProgram();
    gl.attachShader(p, compileShader(gl.VERTEX_SHADER, `#version 300 es
      layout(location = 0) in vec2 aPos;
      out vec2 vUV;
      void main() { vUV = aPos * 0.5 + 0.5; gl_Position = vec4(aPos, 0.0, 1.0); }
    `));
    gl.attachShader(p, compileShader(gl.FRAGMENT_SHADER, `#version 300 es
      precision highp float;
      in vec2 vUV; out vec4 o;
      uniform sampler2D uTex;
      void main() { o = texture(uTex, vUV); }
    `));
    gl.linkProgram(p);
    return p;
  })();
  const uCompTex = gl.getUniformLocation(progComp, 'uTex');
  const compVao = gl.createVertexArray();
  gl.bindVertexArray(compVao);
  const compVb = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, compVb);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  gl.bindVertexArray(null);

  // 为 R 与 L 分别建立 VAO（共用骨骼索引、权重、属性，各自独立位置/法线/索引）
  function makeHandVao(posArr, nrmArr, idxArr) {
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const bindBuf = (loc, data, size, type, norm) => {
      const b = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, b);
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, size, type, norm, 0, 0);
    };
    bindBuf(0, posArr, 3, gl.FLOAT, false);
    bindBuf(1, nrmArr, 3, gl.FLOAT, false);
    bindBuf(2, bidxRaw, 4, gl.UNSIGNED_BYTE, false);
    bindBuf(3, bwgtRaw, 4, gl.UNSIGNED_BYTE, true);
    bindBuf(4, attrRaw, 4, gl.UNSIGNED_BYTE, true);
    const eb = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, eb);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idxArr, gl.STATIC_DRAW);
    gl.bindVertexArray(null);
    return vao;
  }
  const VAO = {
    R: makeHandVao(posR, nrmR, idxRaw),
    L: makeHandVao(posL, nrmL, idxL),
  };

  // 4x MSAA 离屏 FBO（+ Resolve 纹理），确保 3D 描边与边缘极致抗锯齿、且绝不干扰 2D 深度/掩码状态
  const fboMsaa = gl.createFramebuffer();
  const rbCol = gl.createRenderbuffer();
  const rbDep = gl.createRenderbuffer();
  const fboRes = gl.createFramebuffer();
  const texRes = gl.createTexture();
  let fboW = 0, fboH = 0;
  const maxSamp = Math.min(4, gl.getParameter(gl.MAX_SAMPLES) || 0);
  function ensureFbo(w, h) {
    if (w === fboW && h === fboH) return;
    fboW = w; fboH = h;
    gl.bindTexture(gl.TEXTURE_2D, texRes);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.bindFramebuffer(gl.FRAMEBUFFER, fboRes);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texRes, 0);

    gl.bindFramebuffer(gl.FRAMEBUFFER, fboMsaa);
    gl.bindRenderbuffer(gl.RENDERBUFFER, rbCol);
    if (maxSamp >= 2) gl.renderbufferStorageMultisample(gl.RENDERBUFFER, maxSamp, gl.RGBA8, w, h);
    else gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGBA8, w, h);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, rbCol);

    gl.bindRenderbuffer(gl.RENDERBUFFER, rbDep);
    if (maxSamp >= 2) gl.renderbufferStorageMultisample(gl.RENDERBUFFER, maxSamp, gl.DEPTH_COMPONENT24, w, h);
    else gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, w, h);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, rbDep);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }

  // ---- 3D 向量 & 4x4 列主序矩阵数学工具 ----
  const v3 = (x = 0, y = 0, z = 0) => [x, y, z];
  const vSub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const vAdd = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const vScale = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
  const vDot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const vCross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const vLen = (a) => Math.hypot(a[0], a[1], a[2]);
  const vNorm = (a) => { const l = vLen(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
  const vLerp = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];

  function m4Id(o) {
    o.fill(0); o[0] = o[5] = o[10] = o[15] = 1; return o;
  }
  function m4Mul(A, B, o) {
    for (let c = 0; c < 4; c++) {
      const b0 = B[c * 4], b1 = B[c * 4 + 1], b2 = B[c * 4 + 2], b3 = B[c * 4 + 3];
      o[c * 4]     = A[0] * b0 + A[4] * b1 + A[8]  * b2 + A[12] * b3;
      o[c * 4 + 1] = A[1] * b0 + A[5] * b1 + A[9]  * b2 + A[13] * b3;
      o[c * 4 + 2] = A[2] * b0 + A[6] * b1 + A[10] * b2 + A[14] * b3;
      o[c * 4 + 3] = A[3] * b0 + A[7] * b1 + A[11] * b2 + A[15] * b3;
    }
    return o;
  }
  // 从 3 个正交列基向量 (X, Y, Z) + 平移 T + 均匀缩放 S 构建 4x4 矩阵
  function m4Basis(X, Y, Z, T, S, o) {
    o[0] = X[0] * S; o[1] = X[1] * S; o[2] = X[2] * S; o[3] = 0;
    o[4] = Y[0] * S; o[5] = Y[1] * S; o[6] = Y[2] * S; o[7] = 0;
    o[8] = Z[0] * S; o[9] = Z[1] * S; o[10] = Z[2] * S; o[11] = 0;
    o[12] = T[0];    o[13] = T[1];    o[14] = T[2];    o[15] = 1;
    return o;
  }
  // 旋转矩阵（欧拉 ZYX 或绕任意单位轴旋转，用于在局部骨骼坐标系施加屈曲/外展）
  function m4RotAxis(ax, ay, az, rad, o) {
    const c = Math.cos(rad), s = Math.sin(rad), t = 1 - c;
    o[0] = t * ax * ax + c;      o[1] = t * ax * ay + s * az; o[2] = t * ax * az - s * ay; o[3] = 0;
    o[4] = t * ax * ay - s * az; o[5] = t * ay * ay + c;      o[6] = t * ay * az + s * ax; o[7] = 0;
    o[8] = t * ax * az + s * ay; o[9] = t * ay * az - s * ax; o[10] = t * az * az + c;     o[11] = 0;
    o[12] = 0; o[13] = 0; o[14] = 0; o[15] = 1;
    return o;
  }
  // 绕任意轴（沿模型 Y 向下 / +X右 / +Z前）旋转一个基向量数组
  function rotVecAxis(v, ax, rad) {
    const c = Math.cos(rad), s = Math.sin(rad), d = vDot(ax, v), cr = vCross(ax, v);
    return [
      v[0] * c + cr[0] * s + ax[0] * d * (1 - c),
      v[1] * c + cr[1] * s + ax[1] * d * (1 - c),
      v[2] * c + cr[2] * s + ax[2] * d * (1 - c),
    ];
  }
  // Gram-Schmidt 正交化并平滑插值 3x3 旋转基 [X, Y, Z]
  function orthoBasis(X, Y) {
    const y = vNorm(Y);
    const z = vNorm(vCross(X, y));
    const x = vNorm(vCross(y, z));
    return [x, y, z];
  }
  function lerpBasis(A, B, t) {
    const x = vLerp(A[0], B[0], t);
    const y = vLerp(A[1], B[1], t);
    return orthoBasis(x, y);
  }
  // 将向量 a 对齐到向量 b 的局部正交基（保持参考法向 refZ 稳定）
  function basisAlongY(yDir, refZ) {
    const Y = vNorm(yDir);
    let Z = vSub(refZ, vScale(Y, vDot(refZ, Y)));
    if (vLen(Z) < 1e-4) Z = [0, 0, 1];
    Z = vNorm(Z);
    const X = vNorm(vCross(Y, Z));
    Z = vNorm(vCross(X, Y));
    return [X, Y, Z];
  }

  // ---- 预计算每侧骨骼绑定位置（单位：网格本地单位） ----
  const SIDES = ['R', 'L'].filter((s) => CFG.sides[s]);
  const BIND_POS = { R: [], L: [] };
  for (let i = 0; i < NBONES; i++) {
    const p = BONES[i].pos;
    BIND_POS.R.push([p[0], p[1], p[2]]);
    BIND_POS.L.push([-p[0], p[1], p[2]]);
  }
  // 网格本地上臂长与前臂长（Y: shoulder=-7.08 -> elbow=-3.28 -> wrist=0.00）
  const MESH_L1 = Math.abs(BONES[1].pos[1] - BONES[0].pos[1]); // 3.80
  const MESH_L2 = Math.abs(BONES[2].pos[1] - BONES[1].pos[1]); // 3.28

  const FINGERS = ['thumb', 'index', 'middle', 'ring', 'pinky'];
  const F_BONES = { thumb: [3, 4, 5], index: [6, 7, 8], middle: [9, 10, 11], ring: [12, 13, 14], pinky: [15, 16, 17] };

  // ---- 快捷手势预设（全部是真 3D 关节角度：支持任意 360° 翻掌与侧掌审视！） ----
  // pos: [dx, dy, dz] 以臂长 L1+L2 为单位，相对肩部；R 基准（L 自动镜像 X 与 yaw/roll！）
  // rot: [yawDeg, pitchDeg, rollDeg] 相对「掌心朝向观众、手指竖直向上」的 3D 旋转（yaw=绕手轴翻掌，0=掌心, 90=侧掌, 180=掌背！）
  // f: { finger: [mcpFlexDeg, pipFlexDeg, dipFlexDeg, splayDeg] }
  const PRESETS = [
    {
      id: 'wave', label: '挥手', labelJa: '手を振る', icon: '👋',
      pos: [-0.26, 0.00, 0.36], rot: [8, 12, 16], waveAmp: 15, waveHz: 2.2,
      f: { thumb: [12, 8, 8, 8], index: [8, 10, 6, 7], middle: [6, 8, 6, 1], ring: [8, 10, 6, -5], pinky: [10, 14, 8, -11] },
    },
    {
      id: 'open', label: '张开五指', labelJa: 'パー', icon: '🖐️',
      pos: [-0.16, 0.05, 0.42], rot: [6, 10, 8],
      f: { thumb: [8, 6, 4, 12], index: [4, 6, 4, 10], middle: [4, 6, 4, 1], ring: [5, 6, 4, -7], pinky: [6, 8, 4, -14] },
    },
    {
      id: 'peace', label: '比耶', labelJa: 'ピース', icon: '✌️',
      pos: [-0.14, 0.02, 0.44], rot: [12, 10, 8],
      f: { thumb: [56, 48, 36, -32], index: [4, 4, 4, 12], middle: [4, 4, 4, -9], ring: [88, 98, 68, -4], pinky: [90, 96, 66, -8] },
    },
    {
      id: 'fox', label: '狐狸手', labelJa: 'コンコン', icon: '🦊',
      pos: [-0.13, 0.04, 0.44], rot: [14, 14, 6],
      f: { thumb: [50, 40, 28, -28], index: [4, 6, 4, 8], middle: [82, 86, 56, 0], ring: [84, 88, 58, -2], pinky: [4, 6, 4, -12] },
    },
    {
      id: 'thumbsup', label: '点赞', labelJa: 'いいね', icon: '👍',
      pos: [-0.12, 0.08, 0.56], rot: [-8, 56, 80],
      f: { thumb: [-6, -2, -2, -18], index: [92, 106, 78, 0], middle: [92, 106, 78, 0], ring: [92, 106, 78, 0], pinky: [90, 104, 76, 0] },
    },
    {
      id: 'point', label: '指点', labelJa: '指さし', icon: '☝️',
      pos: [-0.15, 0.03, 0.44], rot: [16, 10, 6],
      f: { thumb: [54, 44, 34, -30], index: [4, 4, 4, 2], middle: [88, 100, 70, 0], ring: [90, 102, 72, 0], pinky: [90, 98, 70, 0] },
    },
    {
      id: 'fist', label: '握拳加油', labelJa: 'グー', icon: '✊',
      pos: [-0.14, 0.12, 0.46], rot: [18, 14, 8], waveAmp: 5, waveHz: 1.8,
      f: { thumb: [58, 50, 40, -34], index: [88, 104, 76, 0], middle: [90, 106, 78, 0], ring: [90, 106, 78, 0], pinky: [88, 102, 74, 0] },
    },
    {
      id: 'back', label: '手背翻掌', labelJa: '手の甲', icon: '🤚',
      pos: [-0.15, 0.05, 0.42], rot: [174, 10, 6],
      f: { thumb: [12, 8, 6, 6], index: [8, 10, 6, 6], middle: [6, 8, 6, 0], ring: [8, 10, 6, -5], pinky: [10, 12, 6, -10] },
    },
  ];
  const PRESET_MAP = {};
  for (const pr of PRESETS) PRESET_MAP[pr.id] = pr;

  // ---- 每侧骨骼动态状态 ----
  const S = {};
  for (const side of SIDES) {
    const sc = CFG.sides[side];
    const sh = sc.shoulder, el = sc.elbow, wr = sc.wrist;
    const L1 = Math.hypot(el[0] - sh[0], el[1] - sh[1]);
    const L2 = Math.hypot(wr[0] - el[0], wr[1] - el[1]);
    // 用前臂真实长度校准 3D 网格缩放（1 网格单位 = unitScale 模型像素，保证手腕宽度精确对齐 2D 原画！）
    const unitScale = L2 / MESH_L2;
    const sgn = side === 'R' ? -1 : 1; // R=画面左(-1), L=画面右(+1)
    const mkF = () => ({
      thumb: [0, 0, 0, 0], index: [0, 0, 0, 0], middle: [0, 0, 0, 0], ring: [0, 0, 0, 0], pinky: [0, 0, 0, 0],
    });
    const restBasis = [[1, 0, 0], [0, -1, 0], [0, 0, 1]]; // 模型空间：+X右，-Y上（手指朝上），+Z掌心朝观众！

    S[side] = {
      side, sgn, sc, sh, el, wr, L1, L2, unitScale,
      active: 0, targetActive: 0,
      wx: wr[0], wy: wr[1], wz: 120,
      twx: wr[0], twy: wr[1], twz: 120,
      // 3D 手掌朝向基 [X_right, Y_fingerUp, Z_palmFront]（模型空间，+Y向下，所以手指朝上 = [0,-1,0]！）
      basis: restBasis.map((v) => v.slice()),
      tBasis: restBasis.map((v) => v.slice()),
      fCur: mkF(),
      fTgt: mkF(),
      face: 'palm',
      hasCam: false,
      lastSeenMs: -1e9,
      // GPU 蒙皮矩阵缓冲（18 * 16 floats）
      boneMats: new Float32Array(NBONES * 16),
      shNow: [sh[0], sh[1]],
    };
  }

  // ---- 控制状态（供动作 Tab 与 URL 快捷参数读写） ----
  const UI_ST = {
    preset: null,
    presetSide: 'R',
    yawOffset: 0,      // 手动旋转手掌朝向偏移（0=自动/掌心, 90=侧掌, 180=掌背，方便 360° 检验真 3D 效果！）
    faceOverride: null, // null | 'palm' | 'side' | 'back'
    hold: true,
    presetT0: 0,
    status: 'idle',
  };
  const listeners = [];
  const notify = () => { for (const fn of listeners) fn(getStatus()); };

  function setPreset(id, opts) {
    const o = opts || {};
    if (o.side && (o.side === 'R' || o.side === 'L' || o.side === 'both')) UI_ST.presetSide = o.side;
    if ('face' in o) UI_ST.faceOverride = (o.face === 'palm' || o.face === 'side' || o.face === 'back') ? o.face : null;
    if (typeof o.yaw === 'number') UI_ST.yawOffset = o.yaw;
    if (typeof o.hold === 'boolean') UI_ST.hold = o.hold;
    if (!id || id === 'reset' || !PRESET_MAP[id]) {
      UI_ST.preset = null;
      UI_ST.faceOverride = null;
      UI_ST.yawOffset = 0;
    } else {
      UI_ST.preset = id;
      UI_ST.presetT0 = ST.frameT || performance.now();
    }
    notify();
  }
  function setPresetSide(side) { if (side === 'R' || side === 'L' || side === 'both') { UI_ST.presetSide = side; notify(); } }
  function setFaceOverride(face) {
    UI_ST.faceOverride = (face === 'palm' || face === 'side' || face === 'back') ? face : null;
    if (face === null) UI_ST.yawOffset = 0;
    else if (face === 'palm') UI_ST.yawOffset = 0;
    else if (face === 'side') UI_ST.yawOffset = 68;
    else if (face === 'back') UI_ST.yawOffset = 180;
    notify();
  }
  function setYawOffset(deg) { UI_ST.yawOffset = clamp(+deg || 0, -180, 180); notify(); }
  function setHold(on) { UI_ST.hold = !!on; if (UI_ST.preset) UI_ST.presetT0 = ST.frameT || performance.now(); notify(); }
  function getStatus() {
    const activeSides = [];
    for (const s of SIDES) if (S[s].active > 0.12) activeSides.push({ side: s, face: S[s].face, cam: S[s].hasCam });
    return {
      preset: UI_ST.preset, presetSide: UI_ST.presetSide, faceOverride: UI_ST.faceOverride,
      yawOffset: UI_ST.yawOffset, hold: UI_ST.hold, mode: UI_ST.status, activeSides,
    };
  }

  // ---- 由欧拉角 [yawDeg, pitchDeg, rollDeg] 生成模型空间 3D 手掌基 ----
  // 基准状态（rot=[0,0,0]）：
  //   模型坐标系：+X 右，+Y 下，+Z 朝向观众
  //   手掌默认基准：X_right = [+1, 0, 0]（R手指向拇指侧），Y_up = [0, -1, 0]（指向指尖上方），Z_palm = [0, 0, +1]（掌心朝观众）
  //   注意：在 (+X右, +Y下, +Z前) 右手系？检查 cross([1,0,0], [0,-1,0]) = [0,0,-1]（左手系！）。
  //   网格本地坐标：+X 拇指侧（R右，L左），+Y 指尖向上，+Z 掌心朝观众 -> 右手系 cross(X, Y) = +Z！
  //   所以要保持手性完全正确，模型空间世界坐标中：
  //     R 手 (det=+1 右手系): X=[+1,0,0], Y=[0,-1,0] -> cross(X,Y)=[0,0,-1]！
  //     等等！太关键了！核对一下顶点坐标的行列式：
  //     网格是右手系 (+X右, +Y上, +Z前)。把网格原封不动映射到屏幕 (+X右, +Y下, +Z前) 时：
  //       网格 +Y（指尖向上）必须映射到模型空间的 -Y（屏幕向上）！
  //       同时网格 +X（拇指右）映射到 +X（屏幕右），网格 +Z（掌心前）映射到 +Z（屏幕前）！
  //       此时基底矩阵 M = [ [+1,0,0], [0,-1,0], [0,0,+1] ] 的行列式 det(M) = -1！！
  //     这就是为什么在顶点着色器里，我们在把网格点映射到屏幕时（`-(wp.y - uView.y)` 已经把 +Y 翻成了向上！），
  //     如果整个 3D 物理计算都放在标准**右手 3D 世界坐标 (+X右, +Y上, +Z朝观众)**里，最后只把 `wy_screen = -wy_3d` 传给 NDC，
  //     那么 det 永远为 +1，法线与三角形正面剔除 100% 严丝合缝，绝不反转！！
  //   太棒了！下面全部 3D 计算严格使用**标准右手 3D 坐标**：
  //     x3d = modelX（右正）
  //     y3d = -modelY（上正！）
  //     z3d = modelZ（朝向观众为正！）
  //   顶点着色器只需接收 `uView` 把 `(wp.x - cx)*uz, (wp.y - (-cy))*uw` — 或者直接把 `wp.y = -y3d` 留在骨骼矩阵的最外层？
  //   最干脆：骨骼矩阵输出标准右手 3D 坐标 `(x3d, y3d, z3d)`（其中 `y3d = -modelY`），顶点着色器里把 `rel.y = (-wp.y) - uView.y` -> `ndc.y = (wp.y + uView.y) * uView.w`!!
  //   核对一下：
  //     若模型点在 `modelY = 1500`，`uView.y = 1500`，则 `y3d = -1500`，`wp.y + uView.y = -1500 + 1500 = 0` -> 屏幕正中！
  //     若手指向上移 200px（`modelY = 1300`），`y3d = -1300`，`wp.y + uView.y = +200` -> `ndc.y = +200 * uView.w > 0`（屏幕上方!!）
  //     若指尖绕 +X 旋转 +90°（从 +Y 转向 +Z 掌心前）：右手定则 `cross(+X, +Y) = +Z`，正角弯指天然朝掌心弯曲!!
  //     行列式全程 = +1，法线、描边、剔除 100% 严格右手系，零翻转 bug！！

  function eulerToBasis3D(yawDeg, pitchDeg, rollDeg, side) {
    // 标准右手 3D (+X右, +Y上, +Z前):
    // 基准：X=[1,0,0], Y=[0,1,0] (指尖朝上), Z=[0,0,1] (掌心朝观众)
    const s = side === 'R' ? 1 : -1;
    const yaw = yawDeg * s * DEG;     // 绕手轴 Y 旋：R 正角把掌心转向右(从掌心经侧掌转到掌背)
    const pitch = pitchDeg * DEG;     // 绕 X 旋：正角手指向观众前倾
    const roll = rollDeg * s * DEG;   // 绕 Z 旋：R 负角向外撇（向左歪），L 正角向外撇（向右歪）
    let X = [1, 0, 0], Y = [0, 1, 0], Z = [0, 0, 1];
    // 1. Roll around world Z
    X = rotVecAxis(X, [0, 0, 1], roll);
    Y = rotVecAxis(Y, [0, 0, 1], roll);
    // 2. Pitch around local X
    Y = rotVecAxis(Y, X, pitch);
    Z = rotVecAxis(Z, X, pitch);
    // 3. Yaw around local Y (palm <-> side <-> back!)
    X = rotVecAxis(X, Y, yaw);
    Z = rotVecAxis(Z, Y, yaw);
    return orthoBasis(X, Y);
  }

  // ---- MediaPipe 21 点真 3D 解析（优先使用 worldLandmarks 真实米制 3D 坐标！） ----
  const MP_FINGERS = {
    index:  [5, 6, 7, 8],
    middle: [9, 10, 11, 12],
    ring:   [13, 14, 15, 16],
    pinky:  [17, 18, 19, 20],
  };

  function parseMediaPipe3D() {
    const lms2d = ST.handsSim || (ST.mode === 'camera' && ST.track && ST.track.hand ? ST.hands : null);
    const lms3d = ST.handWorldSim || (ST.mode === 'camera' && ST.track && ST.track.hand ? ST.handWorld : null);
    const hds = ST.handednessesSim || (ST.mode === 'camera' && ST.track && ST.track.hand ? ST.handednesses : null);
    const out = { R: null, L: null };
    if (!lms2d || !lms2d.length) return out;

    const mirror = !!ST.mirror;
    const entries = [];
    for (let i = 0; i < lms2d.length; i++) {
      const lm2 = lms2d[i];
      if (!lm2 || lm2.length < 21) continue;
      const lmW = (lms3d && lms3d[i] && lms3d[i].length >= 21) ? lms3d[i] : lm2;
      const sx = mirror ? (1 - lm2[0].x) : lm2[0].x;
      const sy = lm2[0].y;
      let cat = null;
      if (hds && hds[i] && hds[i][0]) cat = hds[i][0].categoryName || hds[i][0].displayName || null;
      let side = null;
      if (cat === 'Left') side = mirror ? 'L' : 'R';
      else if (cat === 'Right') side = mirror ? 'R' : 'L';
      entries.push({ lm2, lmW, sx, sy, side });
    }
    if (entries.length === 1) {
      const e = entries[0];
      const s = e.side || (e.sx < 0.5 ? 'R' : 'L');
      if (S[s]) out[s] = e;
    } else if (entries.length >= 2) {
      if (entries[0].side && entries[1].side && entries[0].side !== entries[1].side) {
        if (S[entries[0].side]) out[entries[0].side] = entries[0];
        if (S[entries[1].side]) out[entries[1].side] = entries[1];
      } else {
        entries.sort((a, b) => a.sx - b.sx);
        if (S.R) out.R = entries[0];
        if (S.L) out.L = entries[entries.length - 1];
      }
    }

    for (const side of SIDES) {
      const e = out[side];
      if (!e) continue;
      const lmW = e.lmW;
      // 转换到标准右手 3D 世界坐标（+X 屏幕右, +Y 屏幕上, +Z 朝向观众）
      const P = (i) => [mirror ? -lmW[i].x : lmW[i].x, -lmW[i].y, -(lmW[i].z || 0)];

      // 1) 真 3D 手掌朝向基 [X, Y, Z]
      const p0 = P(0), p5 = P(5), p9 = P(9), p17 = P(17);
      const yAxis = vNorm(vSub(p9, p0));
      // 网格 R 手：pinky(17) -> index(5) 为 +X；L 手镜像后 pinky(17) -> index(5) 为 -X（index 在左、pinky 在右）
      const xRaw = side === 'R' ? vSub(p5, p17) : vSub(p17, p5);
      const [X, Y, Z] = orthoBasis(xRaw, yAxis);

      // 将任意 3D 向量投影到手掌局部坐标（其中 +y 沿中指向上，+z 朝向掌心，+x 为 R 手大拇指侧）
      const toLocal = (v) => {
        const lx = vDot(v, X) * (side === 'R' ? 1 : -1);
        const ly = vDot(v, Y);
        const lz = vDot(v, Z);
        return [lx, ly, lz];
      };

      // 2) 解析 5 根手指全部 15 个真实 3D 关节角度
      const f = {};
      const restFan = { index: 5, middle: 0, ring: -5, pinky: -11 };
      for (const fk of ['index', 'middle', 'ring', 'pinky']) {
        const [i0, i1, i2, i3] = MP_FINGERS[fk];
        const v1 = vNorm(vSub(P(i1), P(i0)));
        const v2 = vNorm(vSub(P(i2), P(i1)));
        const v3v = vNorm(vSub(P(i3), P(i2)));
        const l1 = toLocal(v1);
        // MCP 屈曲（+z 朝掌心为正）与张合（±x）
        const mcpFlex = clamp(Math.atan2(l1[2], l1[1]) / DEG, -15, 96);
        const mcpSplay = clamp(Math.atan2(l1[0], Math.hypot(l1[1], l1[2])) / DEG - restFan[fk], -18, 18);
        // PIP / DIP 真实 3D 夹角（向量夹角总是非负屈曲）
        const pipFlex = clamp(Math.acos(clamp(vDot(v1, v2), -1, 1)) / DEG * 1.06, 0, 108);
        const dipFlex = clamp(Math.acos(clamp(vDot(v2, v3v), -1, 1)) / DEG * 1.04, 0, 86);
        f[fk] = [mcpFlex, pipFlex, dipFlex, mcpSplay * (1 - clamp(mcpFlex / 85, 0, 0.85))];
      }
      // 拇指（1->2->3->4）：CMC 对掌屈曲 + MCP + IP
      const tv1 = vNorm(vSub(P(2), P(1)));
      const tv2 = vNorm(vSub(P(3), P(2)));
      const tv3 = vNorm(vSub(P(4), P(3)));
      const tl2 = toLocal(tv2);
      // 拇指自然外展时 tl2 ≈ (+0.55, +0.78, +0.28)；内扣对掌时 tl2.x 变小、tl2.z 变大
      const thOpp = clamp((0.52 - tl2[0]) * 95 + (tl2[2] - 0.18) * 35, -14, 60);
      const thSplay = clamp((tl2[0] - 0.50) * 55, -34, 24);
      const thMcp = clamp(Math.acos(clamp(vDot(tv1, tv2), -1, 1)) / DEG * 1.15, 0, 68);
      const thIp = clamp(Math.acos(clamp(vDot(tv2, tv3), -1, 1)) / DEG * 1.12, 0, 78);
      f.thumb = [thOpp, thMcp, thIp, thSplay];

      // 3) 摄像头腕部位置 -> 模型空间 3D 坐标
      const st = S[side];
      const reach = st.L1 + st.L2;
      const camCX = side === 'R' ? 0.30 : 0.70;
      const camCY = 0.60;
      const rawX = st.sh[0] + st.sgn * reach * 0.14 + (e.sx - camCX) * reach * 1.40;
      const rawY = st.sh[1] + reach * 0.08 + (e.sy - camCY) * reach * 1.48;
      // 距离胸前越近 / 越靠镜头，Z 越靠前（+280..+480），自然形成 3D 前伸弧度
      const rawZ = clamp(340 - (e.lm2[0].z || 0) * 650, 160, 560);

      out[side] = { wx: rawX, wy: rawY, wz: rawZ, basis: [X, Y, Z], f };
    }
    return out;
  }

  // ---- 3D 2-Bone 解析手臂 IK + 18 骨骼前向运动学（严格右手 3D 坐标系！） ----
  const G_MATS = Array.from({ length: NBONES }, () => new Float32Array(16));
  const TMP_A = new Float32Array(16), TMP_B = new Float32Array(16), TMP_R = new Float32Array(16), TMP_R2 = new Float32Array(16);

  function solve3DSkeleton(st) {
    bodyT(st.sh[0], st.sh[1], st.shNow);
    const act = st.active;
    if (act <= 0.002) return;

    const sc = st.unitScale;
    const L1 = MESH_L1 * sc; // 精确对应上臂长度
    const L2 = MESH_L2 * sc; // 精确对应前臂长度
    // 转换肩与腕到标准右手 3D 坐标（x=modelX, y=-modelY, z=modelZ）
    const sh3 = [st.shNow[0], -st.shNow[1], -55]; // 肩关节藏在短袖内部略靠后 -55
    const restWr3 = [st.wr[0] + (st.shNow[0] - st.sh[0]), -(st.wr[1] + (st.shNow[1] - st.sh[1])), -15];
    const tgtWr3 = [st.wx + (st.shNow[0] - st.sh[0]), -(st.wy + (st.shNow[1] - st.sh[1])), st.wz];
    const wrGoal = vLerp(restWr3, tgtWr3, act);

    // 1) 真实 3D 2-Bone Law-of-Cosines IK
    const toW = vSub(wrGoal, sh3);
    const dRaw = vLen(toW);
    const minD = Math.abs(L1 - L2) + 45;
    const maxD = (L1 + L2) * 0.992;
    const d = clamp(dRaw, minD, maxD);
    const dir = dRaw > 1e-4 ? vScale(toW, 1 / dRaw) : [0, -1, 0];
    const wr3 = vAdd(sh3, vScale(dir, d));

    const cosA = clamp((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1, 1);
    const sinA = Math.sqrt(Math.max(0, 1 - cosA * cosA));
    // 真实人手肘极向量：向身体外侧（sgn * X）+ 向下（-Y）+ 略向后（-Z），彻底告别 2D 纸片平折！
    const poleRaw = [st.sgn * 0.62, -1.0, -0.58];
    let pole = vSub(poleRaw, vScale(dir, vDot(poleRaw, dir)));
    if (vLen(pole) < 1e-4) pole = [st.sgn, 0, -1];
    pole = vNorm(pole);

    const el3 = vAdd(sh3, vAdd(vScale(dir, L1 * cosA), vScale(pole, L1 * sinA)));

    // 2) 构建上臂 (bone 0)、无扭转平行输运前臂 (bone 1) 与前臂中段旋前/旋后扭转骨 (bone 18)
    // 核心物理原理：肘关节只能做纯折弯铰链运动（0° 扭转！），180° 翻掌旋前/旋后由前臂骨(0%) -> 前臂中段(50%) -> 手腕(100%)
    // 分段均匀分担，彻底杜绝任何屈肘/点赞角度下的肘部或手腕“糖果纸拧麻花”反转现象！
    const upperY = vNorm(vSub(el3, sh3));
    const foreY = vNorm(vSub(wr3, el3));
    const palmX = st.basis[0], palmY = st.basis[1], palmZ = st.basis[2];

    // 上臂基：Y 沿肩->肘，Z 朝向前方/外侧
    const [uX, uY, uZ] = basisAlongY(upperY, [0, 0, 1]);

    // 精确平行输运（Parallel Transport）：沿垂直于 upperY 与 foreY 的真实肘铰链轴旋转上臂基 -> 零扭转前臂基 [fX0, fY, fZ0]！
    const bendCos = clamp(vDot(uY, foreY), -1, 1);
    const bendAng = Math.acos(bendCos);
    let fX0 = uX, fZ0 = uZ;
    if (bendAng > 1e-4) {
      let hinge = vCross(uY, foreY);
      const hl = vLen(hinge);
      if (hl > 1e-4) {
        hinge = vScale(hinge, 1 / hl);
        fX0 = rotVecAxis(uX, hinge, bendAng);
        fZ0 = rotVecAxis(uZ, hinge, bendAng);
      } else {
        // 180° 极端折回时沿真实外展肘轴翻转
        const hFallback = uX;
        fX0 = rotVecAxis(uX, hFallback, Math.PI);
        fZ0 = rotVecAxis(uZ, hFallback, Math.PI);
      }
    }
    const [fX, fY, fZ] = orthoBasis(fX0, foreY);

    // 计算手掌朝向相对无扭转前臂基沿前臂轴 fY 的旋前/旋后有符号扭转角 twistRad（-PI..+PI）
    // 将 palmZ 投影到垂直于 fY 的平面，测它与 fZ 的夹角！
    let pZproj = vSub(palmZ, vScale(fY, vDot(palmZ, fY)));
    let twistRad = 0;
    if (vLen(pZproj) > 1e-3) {
      pZproj = vNorm(pZproj);
      const cosT = clamp(vDot(fZ, pZproj), -1, 1);
      const sinT = vDot(fY, vCross(fZ, pZproj));
      twistRad = Math.atan2(sinT, cosT);
    }
    // 将总扭转角柔和拆分：肘部 18% -> 前臂中段(bone 18) 58% -> 手腕(palm) 100%（任意相邻骨扭转差 < 75°，零麻花！）
    const [elX, elY, elZ] = orthoBasis(rotVecAxis(fX, fY, twistRad * 0.18), fY);
    const [twX, twY, twZ] = orthoBasis(rotVecAxis(fX, fY, twistRad * 0.58), fY);
    const midFore3 = vLerp(el3, wr3, 0.50);

    // 3) 写入主干 4 骨世界矩阵 G_MATS[0, 1, 18, 2]
    m4Basis(uX, uY, uZ, sh3, sc, G_MATS[0]);
    m4Basis(elX, elY, elZ, el3, sc, G_MATS[1]);
    m4Basis(twX, twY, twZ, midFore3, sc, G_MATS[18]);
    m4Basis(palmX, palmY, palmZ, wr3, sc, G_MATS[2]);

    // 4) 15 根指骨前向运动学（每根手指 3 节真实旋转：MCP -> PIP -> DIP！）
    const bp = BIND_POS[st.side];
    const sSide = st.side === 'R' ? 1 : -1;
    for (const fk of FINGERS) {
      const [b0, b1, b2] = F_BONES[fk];
      const angs = st.fCur[fk]; // [mcpFlex, pipFlex, dipFlex, splay]
      const isTh = fk === 'thumb';

      // 本地旋转：
      //   4 根手指：绕本地 +X 轴旋转 (+flex 朝 +Z 掌心弯曲！)，绕本地 +Z 轴旋转 (-splay 向外展！)
      //   大拇指：拇指从 +X 侧（L手为 -X）斜向上伸出，屈曲轴向垂直于大拇指与掌心法线！
      const flexAxis = isTh
        ? vNorm([0.38, -0.82 * sSide, 0.42 * sSide])  // 让大拇指自然朝掌心小指根方向对掌内扣！
        : [1, 0, 0];
      const splayAxis = isTh ? [0, 0, sSide] : [0, 0, -sSide];

      const chain = [
        [b0, 2,  angs[0] * DEG, angs[3] * DEG],
        [b1, b0, angs[1] * DEG, 0],
        [b2, b1, angs[2] * DEG, 0],
      ];
      for (const [bi, par, flexRad, splayRad] of chain) {
        // 相对父骨的偏移（单位网格坐标）
        const dx = bp[bi][0] - bp[par][0];
        const dy = bp[bi][1] - bp[par][1];
        const dz = bp[bi][2] - bp[par][2];
        m4Id(TMP_A);
        TMP_A[12] = dx; TMP_A[13] = dy; TMP_A[14] = dz;
        m4RotAxis(flexAxis[0], flexAxis[1], flexAxis[2], flexRad, TMP_R);
        if (Math.abs(splayRad) > 1e-4) {
          m4RotAxis(splayAxis[0], splayAxis[1], splayAxis[2], splayRad, TMP_R2);
          m4Mul(TMP_R2, TMP_R, TMP_B);
          m4Mul(TMP_A, TMP_B, TMP_R);
        } else {
          m4Mul(TMP_A, TMP_R, TMP_B);
          TMP_R.set(TMP_B);
        }
        m4Mul(G_MATS[par], TMP_R, G_MATS[bi]);
      }
    }

    // 5) 乘以逆绑定矩阵 InvBind = Translate(-bindPos[i])，写入 GPU uniform 数组
    //    注意：最终把骨骼矩阵的第 1 行 (Y3d) 翻回模型空间 Y（y_model = -y3d）之前，我们在顶点着色器里直接处理 Y！
    //    wait：顶点着色器里我们用的是 `-(wp.y - uView.y)`，所以如果输出 `wp.y = -y3d`（模型空间 +Y向下），
    //    只需要保持所有计算在右手 3D 完成，然后顶点着色器里统一用 `rel.y = (-wp.y) - uView.y`！
    //    下面把 `uBones[i] = G_MATS[i] * Translate(-bp[i])` 直接打包！
    for (let i = 0; i < NBONES; i++) {
      const G = G_MATS[i];
      const bx = bp[i][0], by = bp[i][1], bz = bp[i][2];
      const off = i * 16;
      for (let k = 0; k < 12; k++) st.boneMats[off + k] = G[k];
      st.boneMats[off + 12] = G[12] - (G[0] * bx + G[4] * by + G[8]  * bz);
      st.boneMats[off + 13] = G[13] - (G[1] * bx + G[5] * by + G[9]  * bz);
      st.boneMats[off + 14] = G[14] - (G[2] * bx + G[6] * by + G[10] * bz);
      st.boneMats[off + 15] = 1;
    }

    // 判定当前朝向标签（用于动作 Tab 徽章显示：掌心 / 侧掌 / 掌背）
    const pz = st.basis[2][2];
    st.face = pz > 0.35 ? 'palm' : pz < -0.35 ? 'back' : 'side';
  }

  // ---- 主步进（每帧更新追踪 / 预设 / 3D IK / 18 骨骼蒙皮） ----
  let lastStatusSig = '';
  function stepHands(dt, timeMs) {
    const camData = parseMediaPipe3D();
    const anyCam = !!(camData.R || camData.L);
    const camTrackOn = !!(ST.handsSim || (ST.mode === 'camera' && ST.track && ST.track.hand));

    if (UI_ST.preset && !UI_ST.hold && (timeMs - UI_ST.presetT0) > 3400) UI_ST.preset = null;
    const pr = UI_ST.preset ? PRESET_MAP[UI_ST.preset] : null;
    const elapsed = (timeMs - UI_ST.presetT0) / 1000;

    let anyHoldLost = false;
    for (const side of SIDES) {
      const st = S[side];
      const cd = camData[side];
      if (cd) {
        st.hasCam = true;
        st.lastSeenMs = timeMs;
        st.targetActive = 1.0;
        st.twx = cd.wx; st.twy = cd.wy; st.twz = cd.wz;
        st.tBasis = cd.basis;
        for (const fk of FINGERS) {
          for (let j = 0; j < 4; j++) st.fTgt[fk][j] = cd.f[fk][j];
        }
      } else if (camTrackOn && (timeMs - st.lastSeenMs) < 350) {
        st.hasCam = false;
        anyHoldLost = true;
      } else if (pr && (UI_ST.presetSide === 'both' || UI_ST.presetSide === side)) {
        st.hasCam = false;
        st.targetActive = 1.0;
        const reach = st.L1 + st.L2;
        const sideMul = side === 'R' ? 1 : -1;
        const wave = pr.waveAmp ? Math.sin(elapsed * TAU * (pr.waveHz || 2.0) + (side === 'L' ? 0.55 : 0)) : 0;
        const waveX = pr.waveAmp ? wave * reach * 0.045 * sideMul : 0;
        const waveRoll = pr.waveAmp ? wave * pr.waveAmp : 0;

        st.twx = st.sh[0] + pr.pos[0] * reach * sideMul + waveX;
        st.twy = st.sh[1] + pr.pos[1] * reach;
        st.twz = (pr.pos[2] || 0.42) * reach;
        const baseYaw = UI_ST.faceOverride ? UI_ST.yawOffset : (pr.rot[0] + UI_ST.yawOffset);
        st.tBasis = eulerToBasis3D(baseYaw, pr.rot[1], pr.rot[2] + waveRoll, side);
        for (const fk of FINGERS) {
          const src = pr.f[fk] || [0, 0, 0, 0];
          for (let j = 0; j < 4; j++) st.fTgt[fk][j] = src[j];
        }
      } else {
        st.hasCam = false;
        st.targetActive = 0.0;
        st.twx = st.wr[0]; st.twy = st.wr[1]; st.twz = 40;
        st.tBasis = eulerToBasis3D(0, 0, 0, side);
        for (const fk of FINGERS) for (let j = 0; j < 4; j++) st.fTgt[fk][j] = 0;
      }

      const snap = dt <= 1e-5;
      const kPos = snap ? 1 : 1 - Math.exp(-dt * (st.hasCam ? 18 : 9.5));
      const kAct = snap ? 1 : 1 - Math.exp(-dt * (st.targetActive > st.active ? 10 : 6.0));
      const kFin = snap ? 1 : 1 - Math.exp(-dt * (st.hasCam ? 20 : 12));

      st.active = lerp(st.active, st.targetActive, kAct);
      if (st.active < 0.002 && st.targetActive === 0) st.active = 0;
      st.wx = lerp(st.wx, st.twx, kPos);
      st.wy = lerp(st.wy, st.twy, kPos);
      st.wz = lerp(st.wz, st.twz, kPos);
      st.basis = snap ? st.tBasis.map((v) => v.slice()) : lerpBasis(st.basis, st.tBasis, kPos);
      for (const fk of FINGERS) {
        for (let j = 0; j < 4; j++) st.fCur[fk][j] = lerp(st.fCur[fk][j], st.fTgt[fk][j], kFin);
      }
      solve3DSkeleton(st);
    }

    UI_ST.status = anyCam ? 'camera' : anyHoldLost ? 'hold_lost' : pr ? 'preset' : 'idle';
    const sig = UI_ST.status + ':' + (UI_ST.preset || '') + ':' + Math.round(UI_ST.yawOffset) + ':' + SIDES.map((s) => S[s].face + (S[s].active > 0.12 ? 1 : 0)).join(',');
    if (sig !== lastStatusSig) { lastStatusSig = sig; notify(); }
  }

  // 2D 原画手臂控制（静息显示原画 2D 垂手，抬起 3D 手臂时平滑淡出对应侧 2D 原画手臂）
  const ARM2D_BY_LAYER = {};
  for (const side of SIDES) {
    const sc = CFG.sides[side];
    if (sc.rest2DLayer) ARM2D_BY_LAYER[sc.rest2DLayer] = side;
  }
  function get2DArmAlpha(layerName) {
    const side = ARM2D_BY_LAYER[layerName];
    if (!side) return 1;
    return 1 - sstep(0.06, 0.28, S[side].active);
  }
  function is2DArmHidden(layerName) {
    const side = ARM2D_BY_LAYER[layerName];
    if (!side) return false;
    return S[side].active > 0.30;
  }

  // ---- 渲染 3D 三渲二手臂与五指并合成到 2D 主画布 ----
  // 调色板：严格取自 Noy 原画 4K 肤色与 #5B3530 暖棕轮廓线
  const PAL = CFG.palette || {};
  const COL_LIT = PAL.lit || [1.000, 0.962, 0.938];
  const COL_SHD = PAL.shd || [0.972, 0.840, 0.788];
  const COL_BLUSH = PAL.blush || [0.992, 0.768, 0.715];
  const COL_NAIL = PAL.nail || [0.976, 0.836, 0.798];
  const COL_OUTLINE = PAL.outline || [0.415, 0.245, 0.218];

  // 注意：顶点着色器中 rel.y = (-wp.y) - uView.y（因为骨骼输出标准右手 y3d = -modelY）
  // 让我们立刻检查上面顶点着色器第 94 行：刚才写的是 `wp.y - uView.y`，
  // 让我们在这里把着色器公式改成精确的 `rel = vec2(wp.x - uView.x, (-wp.y) - uView.y)`！
  // layerPass: 'back' = 短袖内部大臂 (-9.0..-3.55), 'front' = 短袖口下方完整肘+前臂+五指 (-3.92..+9.0), 'all' = 全手臂
  function drawHands3D(layerPass = 'all') {
    let anyDraw = false;
    for (const side of SIDES) if (S[side].active > 0.01) anyDraw = true;
    if (!anyDraw) return;

    const w = view.width, h = view.height;
    if (w < 2 || h < 2) return;
    ensureFbo(w, h);

    // 1. 绑定 4x MSAA 3D 离屏 FBO，清颜色与深度
    gl.bindFramebuffer(gl.FRAMEBUFFER, fboMsaa);
    gl.viewport(0, 0, w, h);
    gl.clearColor(0, 0, 0, 0);
    gl.clearDepth(1.0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

    gl.useProgram(prog3d);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.depthMask(true);
    gl.enable(gl.CULL_FACE);
    gl.disable(gl.BLEND); // 3D 内部按不透明实心深度排序，避免自重叠发虚！整体淡入由合成阶段控制

    const aspect = w / h;
    gl.uniform4f(U3.uView, VIEW.cx, VIEW.cy, 1 / (VIEW.half * aspect), 1 / VIEW.half);
    gl.uniform1f(U3.uPerspK, 1 / 5200);
    gl.uniform1f(U3.uCutMinY, layerPass === 'front' ? -3.52 : -9.0);
    gl.uniform1f(U3.uCutMaxY, layerPass === 'back' ? -3.22 : 9.0);
    gl.uniform3fv(U3.uColLit, COL_LIT);
    gl.uniform3fv(U3.uColShd, COL_SHD);
    gl.uniform3fv(U3.uColBlush, COL_BLUSH);
    gl.uniform3fv(U3.uColNail, COL_NAIL);
    gl.uniform3fv(U3.uColOutline, COL_OUTLINE);

    // 屏幕等宽描边：保持约 1.68px 柔和暖棕动漫细描边（与 Noy 原画线条粗细 1:1 融合）
    const pxToModel = (2 * VIEW.half) / h;
    const outlineModelW = clamp(pxToModel * 1.68, 1.8, 8.8);

    for (const side of SIDES) {
      const st = S[side];
      if (st.active <= 0.01) continue;
      const alpha = sstep(0.06, 0.30, st.active);
      if (alpha <= 0.01) continue;

      gl.bindVertexArray(VAO[side]);
      gl.uniformMatrix4fv(U3.uBones, false, st.boneMats);
      gl.uniform1f(U3.uAlpha, alpha);

      // Pass 1: 暖棕 #5B3530 反面挤出描边（自动在所有重叠手指、手掌、手肘周围生成锐利分离轮廓线！）
      gl.cullFace(gl.FRONT);
      gl.uniform1i(U3.uPass, 0);
      gl.uniform1f(U3.uOutlineW, outlineModelW);
      gl.drawElements(gl.TRIANGLES, ICOUNT, gl.UNSIGNED_SHORT, 0);

      // Pass 2: 柔和双阶赛璐璐动漫肤色 + 指尖粉晕 + 淡指甲
      gl.cullFace(gl.BACK);
      gl.uniform1i(U3.uPass, 1);
      gl.uniform1f(U3.uOutlineW, 0.0);
      gl.drawElements(gl.TRIANGLES, ICOUNT, gl.UNSIGNED_SHORT, 0);
    }

    // 2. MSAA Resolve -> texRes
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, fboMsaa);
    gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, fboRes);
    gl.blitFramebuffer(0, 0, w, h, 0, 0, w, h, gl.COLOR_BUFFER_BIT, gl.NEAREST);

    // 3. 预乘 Alpha 叠加到主画布并严格还原 2D WebGL 状态
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.disable(gl.DEPTH_TEST);
    gl.disable(gl.CULL_FACE);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.useProgram(progComp);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, texRes);
    gl.uniform1i(uCompTex, 0);
    gl.bindVertexArray(compVao);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

    // 还原 2D 主着色器状态（不影响后续水印或下一帧渲染）
    gl.bindVertexArray(null);
    gl.useProgram(prog);
  }

  // 支持 URL 快捷测试参数：?handPose=peace&handSide=both&handYaw=45&still=1
  if (q && q.has('handPose')) {
    const hp = q.get('handPose');
    const hs = q.get('handSide') || 'R';
    const hf = q.get('handFace') || null;
    const hy = q.has('handYaw') ? +q.get('handYaw') : 0;
    setPreset(hp, { side: hs, face: hf, yaw: hy, hold: true });
    if (q.get('still') === '1') stepHands(0, 0);
  }

  const handAPI = {
    PRESETS, SIDES,
    setPreset, setPresetSide, setFaceOverride, setYawOffset, setHold, getStatus,
    onChange: (fn) => listeners.push(fn),
    injectSim: (hands2d, handednesses, handsWorld) => {
      ST.handsSim = hands2d || null;
      ST.handednessesSim = handednesses || null;
      ST.handWorldSim = handsWorld || null;
    },
    snapNow: (tMs = 0) => stepHands(0, tMs),
  };

  return {
    HAS_HAND_RIG: true,
    is2DArmHidden,
    get2DArmAlpha,
    stepHands,
    drawHands3D,
    handAPI,
  };
}
