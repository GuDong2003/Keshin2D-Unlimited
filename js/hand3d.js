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
      hasRest2DLayer: () => false,
      is2DArmHidden: () => false,
      get2DArmAlpha: () => 1,
      getSleevePose: () => null,
      stepHands: () => {},
      drawHands3D: () => {},
      handAPI: null,
    };
  }

  // 加载轻量细分 3D 骨骼手网格（独立通用资产 js/hand3d_mesh.json）
  const meshUrl = new URL('./hand3d_mesh.json?v=' + (JS_V || '1'), import.meta.url).href;
  const MESH = await (await fetch(meshUrl)).json();

  // 可选：加载真 3D 三渲二宽松短袖 + 立体臂袋网格（仅当 model.handRig3d.sleeve 启用时按需加载）
  const SL_CFG = CFG.sleeve && typeof CFG.sleeve === 'object' ? CFG.sleeve : null;
  const SL_MESH = SL_CFG
    ? await (await fetch(new URL('./' + (SL_CFG.mesh || 'sleeve3d_mesh.json') + '?v=' + (JS_V || '1'), import.meta.url).href)).json()
    : null;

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
      uniform float uPerspK;   // 真 3D 纵深透视系数（约 1/2550，近大远小清晰可读）
      uniform float uRefZ;     // 透视零平面深度（锚定在肩缝 -55，保证肩口与 2D 马甲 1.000x 严丝合缝）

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

        // 右手 3D 坐标 (+X右, +Y上, +Z朝向观众) 映射到 2D 模型坐标 (+X右, +Y下) 的真 3D 透视投影
        float pScale = 1.0 / max(0.38, 1.0 - (wp.z - uRefZ) * uPerspK);

        if (uOutlineW > 0.0) {
          float os = aAttr.z * 2.0; // 编码时 128/255 ≈ 0.5 表示 1.0x
          // 保留 65% 自然透视墨线粗细变化（近手清脆有力、远臂纤细退后），同时避免特写描边过粗
          wp.xyz += wn * (uOutlineW * os / mix(1.0, pScale, 0.35));
        }

        vec2 rel = vec2(wp.x - uView.x, (-wp.y) - uView.y) * pScale;
        vec2 ndc = vec2(rel.x * uView.z, -rel.y * uView.w);
        // 越靠近观众 (+Z 越大) -> ndcZ 越小（通过 LEQUAL 深度测试遮挡后方部位）
        float ndcZ = clamp(-(wp.z - uRefZ) / 2600.0, -0.94, 0.94);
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

        // 真实前后纵深空气感层次：手伸向镜头时柔和提亮清透，退回肩后方时略微压暗增强空间层次
        float depthCue = clamp((vWPos.z - 160.0) / 860.0, -0.25, 1.0);
        col *= (1.0 + depthCue * 0.040);
        col = mix(col, uColShd * 0.975, clamp(-depthCue, 0.0, 1.0) * 0.22);

        o = vec4(col * a, a);
      }
    `));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error('hand3d link: ' + gl.getProgramInfoLog(p));
    return p;
  })();

  const U3 = {};
  for (const k of ['uBones', 'uView', 'uOutlineW', 'uPerspK', 'uRefZ', 'uPass', 'uAlpha', 'uCutMinY', 'uCutMaxY', 'uColLit', 'uColShd', 'uColBlush', 'uColNail', 'uColOutline']) {
    U3[k] = gl.getUniformLocation(prog3d, k);
  }

  // ---- 可选：WebGL2 三渲二 3D 短袖 + 立体蓝色臂袋着色器（布料重力垂坠 + 弹簧甩动 + 双胶囊硬防穿模 + fwidth 无限清晰袖口条纹） ----
  const progSleeve = SL_MESH ? (() => {
    const p = gl.createProgram();
    gl.attachShader(p, compileShader(gl.VERTEX_SHADER, `#version 300 es
      layout(location = 0) in vec3 aPos;
      layout(location = 1) in vec3 aNrm;
      layout(location = 2) in vec4 aAttr; // x=u(0..1), y=v(0..1), z=matId(0..4)/255, w=wUpper(0..1)

      uniform mat4 uAnchorMat;
      uniform mat4 uUpperMat;
      uniform vec4 uView;
      uniform float uOutlineW;
      uniform float uPerspK;
      uniform float uRefZ;
      uniform vec3 uClothSway;     // 二阶弹簧布料惯性甩动位移（世界模型像素）
      uniform float uGravityDrape; // 世界重力垂坠幅值（世界模型像素）
      uniform float uLiftSlide;    // 抬臂/屈肘时袖口向肩根的自然回缩量（世界模型像素）
      uniform vec3 uSh3;           // 实时肩关节 3D 坐标
      uniform vec3 uEl3;           // 实时肘关节 3D 坐标
      uniform vec3 uWr3;           // 实时腕关节 3D 坐标
      uniform vec2 uArmRadii;      // (上臂胶囊外扩基准半径, 前臂胶囊外扩基准半径)

      out vec3 vNrm;
      out vec2 vUV;
      out float vMatId;
      out float vRestY;

      vec3 pushOutCapsule(vec3 p, vec3 a, vec3 b, float minR) {
        vec3 ab = b - a;
        float ab2 = max(1e-4, dot(ab, ab));
        float t = clamp(dot(p - a, ab) / ab2, 0.0, 1.0);
        vec3 q = a + ab * t;
        vec3 d = p - q;
        float len = length(d);
        if (len < minR && len > 1e-4) {
          return q + (d / len) * minR;
        }
        return p;
      }

      // 仅对前臂做“向后柔顺压平”约束（绝不把短袖向前拉到前臂前面吞没前臂！）
      vec3 yieldBehindForearm(vec3 p, vec3 el, vec3 wr, float foreR) {
        vec3 ab = wr - el;
        float ab2 = max(1e-4, dot(ab, ab));
        float t = clamp(dot(p - el, ab) / ab2, 0.0, 1.0);
        // 仅在真正进入前臂段 (t > 0.14) 时生效，避免干扰肘部本身
        if (t <= 0.14) return p;
        vec3 q = el + ab * t;
        float dXY = length(p.xy - q.xy);
        float margin = foreR * 1.18;
        if (dXY < margin) {
          float zLim = q.z - foreR * 0.92;
          if (p.z > zLim) {
            float w = smoothstep(margin, margin * 0.25, dXY) * smoothstep(0.14, 0.30, t);
            p.z = mix(p.z, zLim, w);
          }
        }
        return p;
      }

      void main() {
        float wUp = aAttr.w;
        mat4 M = uAnchorMat * (1.0 - wUp) + uUpperMat * wUp;
        vec4 wp = M * vec4(aPos, 1.0);
        vec3 wn = normalize(mat3(M) * aNrm);

        float matId = floor(aAttr.z * 255.0 + 0.5);
        // 统一按骨骼本地 Y (-6.75 肩弧下方 -> -4.22 袖口) 计算布料柔顺权重，保持肩顶顺滑圆润无硬折角
        float clothW = smoothstep(-6.75, -4.22, aPos.y);
        float cPow = clothW * clothW;

        if (clothW > 0.005) {
          vec3 uDir = normalize(uEl3 - uSh3);
          // 1) 抬臂/屈肘自然袖口回缩（布料向肩根轻滑）
          wp.xyz -= uDir * (uLiftSlide * clothW);

          // 2) 真实世界重力垂坠：平举或斜抬时袖底顺重力自然下垂、袖顶轻贴上臂
          float horiz = clamp(1.0 - abs(uDir.y), 0.0, 1.0);
          float sideFactor = matId >= 1.5 ? 0.68 : mix(1.28, 0.24, smoothstep(-0.55, 0.55, wn.y));
          wp.y -= uGravityDrape * cPow * (0.15 + 0.85 * horiz) * sideFactor;

          // 3) 二阶阻尼弹簧惯性甩动与柔和回弹（挥手/抬落臂时袖口与蓝袋轻盈跟甩）
          wp.xyz += uClothSway * cPow * (matId >= 1.5 ? 0.84 : 1.0);

          // 4) 物理防穿模约束：
          //    a) 对上臂胶囊做外扩约束 -> 上臂皮肤 100% 留在短袖内部绝不露肉；
          //    b) 对前臂做向后让位压平 -> 前臂弯到胸前/肩前时，短袖自然压在前臂后方，绝不反包到前臂前面吞掉前臂！
          if (clothW > 0.08 && (matId < 0.5 || matId >= 1.5 || aAttr.y > 0.22)) {
            float layerMul = matId < 0.5 ? 1.00 : (matId < 1.5 ? 0.89 : 1.12);
            wp.xyz = pushOutCapsule(wp.xyz, uSh3, uEl3, uArmRadii.x * layerMul);
            wp.xyz = yieldBehindForearm(wp.xyz, uEl3, uWr3, uArmRadii.y);
          }
        }

        float pScale = 1.0 / max(0.38, 1.0 - (wp.z - uRefZ) * uPerspK);

        if (uOutlineW > 0.0) {
          // 袖口内衬腔 (matId=1) 不挤出描边；金色扣与右侧织标略细，主体袖筒与蓝袋保持标准动漫服线粗
          float os = matId < 0.5 ? 1.08 : (matId < 1.5 ? 0.0 : (matId < 2.5 ? 1.02 : (matId < 3.5 ? 0.72 : 0.45)));
          wp.xyz += wn * (uOutlineW * os / mix(1.0, pScale, 0.35));
        }

        vec2 rel = vec2(wp.x - uView.x, (-wp.y) - uView.y) * pScale;
        vec2 ndc = vec2(rel.x * uView.z, -rel.y * uView.w);
        float ndcZ = clamp(-(wp.z - uRefZ) / 2600.0, -0.94, 0.94);
        if (uOutlineW > 0.0) ndcZ += 0.0010;

        vNrm = wn;
        vUV = aAttr.xy;
        vMatId = matId;
        vRestY = aPos.y;
        gl_Position = vec4(ndc, ndcZ, 1.0);
      }
    `));
    gl.attachShader(p, compileShader(gl.FRAGMENT_SHADER, `#version 300 es
      precision highp float;
      in vec3 vNrm;
      in vec2 vUV;
      in float vMatId;
      in float vRestY;
      out vec4 o;

      uniform int uPass;         // 0 = 深藏青描边, 1 = 三渲二布料/臂袋/金扣/织标
      uniform float uAlpha;
      uniform vec3 uWhiteLit;
      uniform vec3 uWhiteShd;
      uniform vec3 uCuffLit;
      uniform vec3 uCuffShd;
      uniform vec3 uPkLit;
      uniform vec3 uPkShd;
      uniform vec3 uGoldLit;
      uniform vec3 uGoldShd;
      uniform vec3 uOutline;

      void main() {
        float a = uAlpha;
        if (a <= 0.01) discard;
        int mid = int(vMatId + 0.5);

        if (uPass == 0) {
          if (mid == 1) discard; // 内衬不画反面描边
          o = vec4(uOutline * a, a);
          return;
        }

        vec3 N = normalize(vNrm);
        vec3 L = normalize(vec3(-0.20, 0.54, 0.82));
        vec3 H = normalize(L + vec3(0.0, 0.0, 1.0));
        float ndotl = dot(N, L);
        float ndoth = clamp(dot(N, H), 0.0, 1.0);
        float nz = clamp(N.z, 0.0, 1.0);
        vec3 col;

        if (mid == 0) {
          // 1) 白色机能短袖主体 + 原画风格冷冰蓝肩部阴影与自然衣褶 + 细腻 fwidth 天蓝袖口条纹！
          float v = vUV.y;
          float foldWave = 0.08 * sin(vUV.x * 18.85 + 0.9) + 0.05 * cos(vUV.x * 12.56 - 0.6);
          float ramp = smoothstep(-0.10, 0.34, ndotl + foldWave);
          // 靠近马甲肩口处柔和的冰蓝冷影（与 Noy 原画 W_O0_05/06 上端冰蓝过渡一致！）
          float shoulderShd = (1.0 - smoothstep(0.06, 0.42, v)) * 0.46;
          // 侧面与袖底柔和冷影
          float rim = pow(1.0 - nz, 2.0);
          col = mix(uWhiteShd, uWhiteLit, ramp);
          col = mix(col, mix(uWhiteShd, uCuffLit, 0.28), shoulderShd);
          col = mix(col, uWhiteShd * 0.93, rim * 0.34);

          // 袖口天蓝宽边 (v >= 0.858) + 上方浅冰白窄带 + 纤细原画同色天蓝缝线 (v ≈ 0.806)
          float dv = max(fwidth(v), 0.003);
          float cuffMask = smoothstep(0.858 - dv, 0.858 + dv, v);
          float stripeBand = smoothstep(0.808 - dv, 0.808 + dv, v) * (1.0 - cuffMask);
          float seamLine = 1.0 - smoothstep(0.0, dv * 0.95 + 0.0022, abs(v - 0.806));
          float cuffRamp = smoothstep(-0.20, 0.28, ndotl);
          vec3 cuffCol = mix(uCuffShd, uCuffLit, cuffRamp);
          // 蓝边清透水蓝高光
          cuffCol += vec3(0.08, 0.10, 0.13) * smoothstep(0.62, 0.90, ndoth) * cuffMask;
          col = mix(col, mix(uWhiteShd * 1.04, uWhiteLit, 0.55), stripeBand * 0.52);
          col = mix(col, cuffCol, cuffMask);
          col = mix(col, uCuffShd * 0.86, seamLine * 0.58);
        } else if (mid == 1) {
          // 2) 袖口内部阴影腔（前伸手臂直视袖口时呈现自然立体的中空袖筒深影！）
          float v = vUV.y;
          float rimBlue = smoothstep(0.87, 0.96, v);
          vec3 deepCol = mix(uWhiteShd * 0.62, uWhiteShd * 0.88, clamp(v, 0.0, 1.0));
          vec3 inCuff = uCuffShd * 0.82;
          col = mix(deepCol, inCuff, rimBlue);
        } else if (mid == 2) {
          // 3) 3D 蓝色机能臂袋主体 + 立体翻盖 + 暗扣
          float ramp = smoothstep(-0.18, 0.20, ndotl);
          col = mix(uPkShd, uPkLit, ramp);
          // 原画机能风清透高光条
          float spec = smoothstep(0.76, 0.89, ndoth);
          col = mix(col, vec3(0.82, 0.92, 1.00), spec * 0.48);
          // 翻盖/袋身立体棱边微描深线，让翻盖和主袋边界在正面也层次分明
          float edgeInk = smoothstep(0.28, 0.06, nz);
          col = mix(col, uOutline, edgeInk * 0.58);
        } else if (mid == 3) {
          // 4) 3D 暖金色方形搭扣
          float ramp = smoothstep(-0.15, 0.22, ndotl);
          col = mix(uGoldShd, uGoldLit, ramp);
          col += vec3(0.12, 0.10, 0.06) * smoothstep(0.75, 0.90, ndoth);
          float edgeInk = smoothstep(0.24, 0.05, nz);
          col = mix(col, uOutline, edgeInk * 0.45);
        } else {
          // 5) 右袖外侧白色机能织带与金棕条码标牌（匹配 W_O0_05 原画标牌）
          float ramp = smoothstep(-0.20, 0.25, ndotl);
          vec3 baseW = mix(uWhiteShd * 0.97, uWhiteLit, ramp);
          float u = vUV.x, v = vUV.y;
          // 内部暖金框条 + 中段细密条码横纹
          float inBox = step(0.24, u) * step(u, 0.78) * step(0.10, v) * step(v, 0.90);
          float barZone = step(0.28, u) * step(u, 0.72) * step(0.32, v) * step(v, 0.68);
          float bars = smoothstep(0.35, 0.65, sin(v * 145.0) * 0.5 + 0.5);
          col = mix(baseW, uGoldLit * 0.94, inBox * 0.62);
          col = mix(col, vec3(0.28, 0.22, 0.18), barZone * bars * 0.72);
          // 标牌四周边框极细灰蓝缝线
          float bdr = max(smoothstep(0.08, 0.02, min(u, 1.0 - u)), smoothstep(0.05, 0.01, min(v, 1.0 - v)));
          col = mix(col, uWhiteShd * 0.78, bdr * 0.65);
        }

        o = vec4(col * a, a);
      }
    `));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error('sleeve3d link: ' + gl.getProgramInfoLog(p));
    return p;
  })() : null;

  const US = {};
  if (progSleeve) {
    for (const k of ['uAnchorMat', 'uUpperMat', 'uView', 'uOutlineW', 'uPerspK', 'uRefZ', 'uClothSway', 'uGravityDrape', 'uLiftSlide', 'uSh3', 'uEl3', 'uWr3', 'uArmRadii', 'uPass', 'uAlpha', 'uWhiteLit', 'uWhiteShd', 'uCuffLit', 'uCuffShd', 'uPkLit', 'uPkShd', 'uGoldLit', 'uGoldShd', 'uOutline']) {
      US[k] = gl.getUniformLocation(progSleeve, k);
    }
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

  // 为 3D 短袖建立每侧独立 VAO（R 含织带标牌，L 含立体蓝色机能臂袋与金扣）
  const SL_VAO = {};
  const SL_ICOUNT = {};
  if (SL_MESH) {
    const slScale = SL_MESH.posScale || 3000;
    for (const side of ['R', 'L']) {
      const sd = SL_MESH[side];
      if (!sd) continue;
      const pRaw = new Int16Array(b64ToBytes(sd.posB64).buffer);
      const nRaw = new Int8Array(b64ToBytes(sd.nrmB64).buffer);
      const aRaw = b64ToBytes(sd.attrB64);
      const iRaw = new Uint16Array(b64ToBytes(sd.idxB64).buffer);
      const posF = new Float32Array(sd.vCount * 3);
      const nrmF = new Float32Array(sd.vCount * 3);
      for (let i = 0; i < sd.vCount * 3; i++) {
        posF[i] = pRaw[i] / slScale;
        nrmF[i] = nRaw[i] / 127;
      }
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      const bBuf = (loc, data, size, type, norm) => {
        const b = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, b);
        gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
        gl.enableVertexAttribArray(loc);
        gl.vertexAttribPointer(loc, size, type, norm, 0, 0);
      };
      bBuf(0, posF, 3, gl.FLOAT, false);
      bBuf(1, nrmF, 3, gl.FLOAT, false);
      bBuf(2, aRaw, 4, gl.UNSIGNED_BYTE, true);
      const eb = gl.createBuffer();
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, eb);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, iRaw, gl.STATIC_DRAW);
      gl.bindVertexArray(null);
      SL_VAO[side] = vao;
      SL_ICOUNT[side] = sd.iCount;
    }
  }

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
  // Gram-Schmidt 正交化 + 单位四元数最短弧 Slerp（彻底消除 180° 翻掌向量坍缩与奇点鬼畜）
  function orthoBasis(X, Y) {
    const y = vNorm(Y);
    let z = vCross(X, y);
    if (vLen(z) < 1e-4) z = [0, 0, 1];
    z = vNorm(z);
    const x = vNorm(vCross(y, z));
    return [x, y, z];
  }
  function basisToQuat(B) {
    const X = B[0], Y = B[1], Z = B[2];
    const m00 = X[0], m10 = X[1], m20 = X[2];
    const m01 = Y[0], m11 = Y[1], m21 = Y[2];
    const m02 = Z[0], m12 = Z[1], m22 = Z[2];
    const tr = m00 + m11 + m22;
    let qx, qy, qz, qw;
    if (tr > 0) {
      const s = Math.sqrt(tr + 1.0) * 2;
      qw = 0.25 * s; qx = (m21 - m12) / s; qy = (m02 - m20) / s; qz = (m10 - m01) / s;
    } else if (m00 > m11 && m00 > m22) {
      const s = Math.sqrt(Math.max(1e-8, 1.0 + m00 - m11 - m22)) * 2;
      qw = (m21 - m12) / s; qx = 0.25 * s; qy = (m01 + m10) / s; qz = (m02 + m20) / s;
    } else if (m11 > m22) {
      const s = Math.sqrt(Math.max(1e-8, 1.0 + m11 - m00 - m22)) * 2;
      qw = (m02 - m20) / s; qx = (m01 + m10) / s; qy = 0.25 * s; qz = (m12 + m21) / s;
    } else {
      const s = Math.sqrt(Math.max(1e-8, 1.0 + m22 - m00 - m11)) * 2;
      qw = (m10 - m01) / s; qx = (m02 + m20) / s; qy = (m12 + m21) / s; qz = 0.25 * s;
    }
    const l = Math.hypot(qx, qy, qz, qw) || 1;
    return [qx / l, qy / l, qz / l, qw / l];
  }
  function quatToBasis(q) {
    const x = q[0], y = q[1], z = q[2], w = q[3];
    const xx = x * x, yy = y * y, zz = z * z;
    const xy = x * y, xz = x * z, yz = y * z;
    const wx = w * x, wy = w * y, wz = w * z;
    return [
      [1 - 2 * (yy + zz), 2 * (xy + wz),     2 * (xz - wy)],
      [2 * (xy - wz),     1 - 2 * (xx + zz), 2 * (yz + wx)],
      [2 * (xz + wy),     2 * (yz - wx),     1 - 2 * (xx + yy)],
    ];
  }
  function quatSlerp(qa, qb, t) {
    let bx = qb[0], by = qb[1], bz = qb[2], bw = qb[3];
    let dot = qa[0] * bx + qa[1] * by + qa[2] * bz + qa[3] * bw;
    if (dot < 0) { dot = -dot; bx = -bx; by = -by; bz = -bz; bw = -bw; }
    let s0, s1;
    if (dot > 0.9995) {
      s0 = 1 - t; s1 = t;
    } else {
      const th = Math.acos(clamp(dot, -1, 1));
      const invS = 1 / Math.sin(th);
      s0 = Math.sin((1 - t) * th) * invS;
      s1 = Math.sin(t * th) * invS;
    }
    const rx = qa[0] * s0 + bx * s1;
    const ry = qa[1] * s0 + by * s1;
    const rz = qa[2] * s0 + bz * s1;
    const rw = qa[3] * s0 + bw * s1;
    const l = Math.hypot(rx, ry, rz, rw) || 1;
    return [rx / l, ry / l, rz / l, rw / l];
  }
  function slerpBasis(A, B, t) {
    return quatToBasis(quatSlerp(basisToQuat(A), basisToQuat(B), t));
  }
  // 无奇点四元数 Swing-Twist 分解：精确提取手掌相对前臂基 F 绕前臂纵轴 fY 的纯旋前/旋后扭转角（任意 90° 弯腕零奇点！）
  function twistAroundLocalY(F, P) {
    const fX = F[0], fY = F[1], fZ = F[2];
    const pX = P[0], pY = P[1], pZ = P[2];
    const rel = [
      [vDot(fX, pX), vDot(fY, pX), vDot(fZ, pX)],
      [vDot(fX, pY), vDot(fY, pY), vDot(fZ, pY)],
      [vDot(fX, pZ), vDot(fY, pZ), vDot(fZ, pZ)],
    ];
    const q = basisToQuat(rel);
    return Math.hypot(q[1], q[3]) > 1e-4 ? (2 * Math.atan2(q[1], q[3])) : 0;
  }

  // One-Euro 速度自适应滤波器：静止时强滤噪零抖动，快速挥手/拍手时自动抬高截止频率零拖影
  function oneEuroAlpha(cutoff, dt) {
    const tau = 1 / (TAU * Math.max(1e-3, cutoff));
    return 1 / (1 + tau / Math.max(1e-4, dt));
  }
  function mkEuro(minCutoff, beta, dCutoff = 1.0) {
    return { x: 0, dx: 0, init: false, minCutoff, beta, dCutoff };
  }
  function resetEuro(f) { f.init = false; f.dx = 0; }
  function stepEuro(f, val, dt, snap) {
    if (snap || !f.init || dt <= 1e-5) {
      f.x = val; f.dx = 0; f.init = true; return val;
    }
    const dRaw = (val - f.x) / Math.max(1e-4, dt);
    f.dx = lerp(f.dx, dRaw, oneEuroAlpha(f.dCutoff, dt));
    const cutoff = f.minCutoff + f.beta * Math.abs(f.dx);
    f.x = lerp(f.x, val, oneEuroAlpha(cutoff, dt));
    return f.x;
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

  function softClamp(v, lo, hi, kLo, kHi) {
    if (v > kHi) {
      const span = Math.max(1e-4, hi - kHi);
      return kHi + span * Math.tanh((v - kHi) / span);
    }
    if (v < kLo) {
      const span = Math.max(1e-4, kLo - lo);
      return kLo - span * Math.tanh((kLo - v) / span);
    }
    return v;
  }

  // ---- 预计算每侧骨骼绑定位置（单位：网格本地单位） ----
  const SIDES = ['R', 'L'].filter((s) => CFG.sides[s]);
  const BIND_POS = { R: [], L: [] };
  for (let i = 0; i < NBONES; i++) {
    const p = BONES[i].pos;
    BIND_POS.R.push([p[0], p[1], p[2]]);
    BIND_POS.L.push([-p[0], p[1], p[2]]);
  }
  const MESH_TIPS = MESH.tips || {
    thumb: [1.03, 1.04, 0.21], index: [0.468, 1.98, 0.005],
    middle: [0.138, 2.13, -0.01], ring: [-0.192, 2.00, -0.005], pinky: [-0.502, 1.72, 0.015],
  };
  // 网格本地上臂长与前臂长（Y: shoulder=-7.08 -> elbow=-3.28 -> wrist=0.00）
  const MESH_L1 = Math.abs(BONES[1].pos[1] - BONES[0].pos[1]); // 3.80
  const MESH_L2 = Math.abs(BONES[2].pos[1] - BONES[1].pos[1]); // 3.28

  const FINGERS = ['thumb', 'index', 'middle', 'ring', 'pinky'];
  const F_BONES = { thumb: [3, 4, 5], index: [6, 7, 8], middle: [9, 10, 11], ring: [12, 13, 14], pinky: [15, 16, 17] };

  // 解剖级大拇指旋转轴（R 手基准；L 手自动镜像 ay/az 保持 100% 镜像对称）
  // - CMC 对掌轴：把大拇指沿 +Z 与 -X 自然旋到四指正前方，能覆盖食指到小指全行程捏合
  // - MCP/IP 屈曲轴：指腹正向内合拢对准四指指腹
  const TH_CMC_BASE = vNorm([0.24, -0.92, 0.31]);
  const TH_FLX_BASE = vNorm([0.46, -0.78, 0.42]);

  // 局部手掌空间前向运动学（R 手基准，用于 3D 指尖捏合闭环 Pinch Contact IK）
  const PK_M1 = new Float32Array(16), PK_M2 = new Float32Array(16), PK_M3 = new Float32Array(16), PK_CUR = new Float32Array(16), PK_PAR = new Float32Array(16);
  const PK_BOUNDS = {
    thumb:  [[-18, 96], [2, 82], [0, 92], [-46, 36]],
    index:  [[-18, 105], [0, 118], [0, 96], [-26, 26]],
    middle: [[-18, 105], [0, 118], [0, 96], [-22, 22]],
    ring:   [[-18, 105], [0, 118], [0, 96], [-22, 22]],
    pinky:  [[-18, 105], [0, 118], [0, 96], [-26, 26]],
  };
  // 实测圆润少年手 hand3d_mesh.json 指腹半厚之和（thumb 0.083 + finger 0.073~0.078，取 0.92x 柔贴）：贴合不留缝且零互穿！
  const PK_TARGET_D = { index: 0.146, middle: 0.147, ring: 0.145, pinky: 0.143 };

  function fkFingerPadR(fk, angs, padT, out) {
    const bp = BIND_POS.R;
    const [b0, b1, b2] = F_BONES[fk];
    const isTh = fk === 'thumb';
    m4Id(PK_PAR);
    const chain = [
      [b0, 2,  isTh ? TH_CMC_BASE : [1, 0, 0], angs[0] * DEG, isTh ? [0, 0, 1] : [0, 0, -1], angs[3] * DEG],
      [b1, b0, isTh ? TH_FLX_BASE : [1, 0, 0], angs[1] * DEG, null, 0],
      [b2, b1, isTh ? TH_FLX_BASE : [1, 0, 0], angs[2] * DEG, null, 0],
    ];
    for (let k = 0; k < 3; k++) {
      const [bi, par, fax, fl, sax, sp] = chain[k];
      m4Id(PK_M1);
      PK_M1[12] = bp[bi][0] - bp[par][0];
      PK_M1[13] = bp[bi][1] - bp[par][1];
      PK_M1[14] = bp[bi][2] - bp[par][2];
      m4RotAxis(fax[0], fax[1], fax[2], fl, PK_M2);
      if (sax && Math.abs(sp) > 1e-4) {
        m4RotAxis(sax[0], sax[1], sax[2], sp, PK_M3);
        // 四指用 R_flex * R_splay 保证任意屈曲角下横向 X 收拢 100% 有效；拇指用 R_splay * R_opp 保持掌面抬升
        if (isTh) m4Mul(PK_M3, PK_M2, PK_CUR);
        else m4Mul(PK_M2, PK_M3, PK_CUR);
        m4Mul(PK_M1, PK_CUR, PK_M2);
      } else {
        m4Mul(PK_M1, PK_M2, PK_CUR);
        PK_M2.set(PK_CUR);
      }
      m4Mul(PK_PAR, PK_M2, PK_CUR);
      PK_PAR.set(PK_CUR);
    }
    const tip = MESH_TIPS[fk];
    const lx = (tip[0] - bp[b2][0]) * padT;
    const ly = (tip[1] - bp[b2][1]) * padT;
    const lz = (tip[2] - bp[b2][2]) * padT;
    out[0] = PK_PAR[0] * lx + PK_PAR[4] * ly + PK_PAR[8]  * lz + PK_PAR[12];
    out[1] = PK_PAR[1] * lx + PK_PAR[5] * ly + PK_PAR[9]  * lz + PK_PAR[13];
    out[2] = PK_PAR[2] * lx + PK_PAR[6] * ly + PK_PAR[10] * lz + PK_PAR[14];
    return out;
  }

  // 轻量 3D 指尖捏合闭环解算（单指/多指/比心均支持，仅在 MediaPipe 检测到手指靠近捏合时激活，耗时 < 0.05ms）
  const PK_PT = [0, 0, 0], PK_PF = [0, 0, 0];
  function solvePinchIK(f, pinchW, padTs) {
    const active = [];
    for (const fk of ['index', 'middle', 'ring', 'pinky']) {
      if ((pinchW[fk] || 0) > 0.015) active.push(fk);
    }
    if (!active.length) return;
    const init = {};
    const fks = ['thumb', ...active];
    for (const fk of fks) init[fk] = f[fk].slice();

    const evalCost = () => {
      fkFingerPadR('thumb', f.thumb, 0.84, PK_PT);
      let c = 0;
      for (let i = 0; i < active.length; i++) {
        const fk = active[i];
        fkFingerPadR(fk, f[fk], padTs[fk] || 0.84, PK_PF);
        const dx = PK_PT[0] - PK_PF[0], dy = PK_PT[1] - PK_PF[1], dz = PK_PT[2] - PK_PF[2];
        const d = Math.hypot(dx, dy, dz);
        const err = d - PK_TARGET_D[fk];
        c += pinchW[fk] * err * err;
      }
      const reg = 0.000006;
      for (let i = 0; i < fks.length; i++) {
        const fk = fks[i], cur = f[fk], org = init[fk];
        for (let j = 0; j < 4; j++) { const da = cur[j] - org[j]; c += reg * da * da; }
      }
      return c;
    };

    const hStep = 1.5;
    for (let it = 0; it < 8; it++) {
      for (let i = 0; i < fks.length; i++) {
        const fk = fks[i], arr = f[fk], bnds = PK_BOUNDS[fk];
        for (let j = 0; j < 4; j++) {
          const base = arr[j], lo = bnds[j][0], hi = bnds[j][1];
          const c0 = evalCost();
          arr[j] = Math.min(hi, base + hStep);
          const cp = evalCost();
          arr[j] = Math.max(lo, base - hStep);
          const cm = evalCost();
          arr[j] = base;
          const g = (cp - cm) / (2 * hStep);
          const h = (cp - 2 * c0 + cm) / (hStep * hStep);
          const delta = clamp(h > 1e-7 ? (-g / (h + 0.00028)) : (-g * 135), -20, 20);
          arr[j] = clamp(base + delta, lo, hi);
          if (evalCost() > c0) {
            arr[j] = clamp(base + delta * 0.4, lo, hi);
            if (evalCost() > c0) arr[j] = base;
          }
        }
      }
    }
  }

  // ---- 快捷手势预设（全部是真 3D 关节角度：支持任意 360° 翻掌与侧掌审视！） ----
  // pos: [dx, dy, dz] 以臂长 L1+L2 为单位，相对肩部；R 基准（L 自动镜像 X 与 yaw/roll！）
  // rot: [yawDeg, pitchDeg, rollDeg] 相对「掌心朝向观众、手指竖直向上」的 3D 旋转（yaw=绕手轴翻掌，0=掌心, 90=侧掌, 180=掌背！）
  // f: { finger: [mcpFlexDeg, pipFlexDeg, dipFlexDeg, splayDeg] }
  const PRESETS = [
    {
      id: 'wave', label: '挥手', labelJa: '手を振る', icon: '👋',
      pos: [-0.24, -0.02, 0.36], rot: [8, 8, 18], waveAmp: 14, waveHz: 2.2,
      // 四指自然柔并并带细微错落弧度，大拇指放松微向外展（负角外展！）
      f: { thumb: [10, 6, 4, -14], index: [6, 10, 6, 1], middle: [8, 12, 7, -1], ring: [11, 15, 8, -3], pinky: [15, 19, 10, -5] },
    },
    {
      id: 'open', label: '张开五指', labelJa: 'パー', icon: '🖐️',
      pos: [-0.16, 0.04, 0.42], rot: [6, 8, 6],
      // 大拇指充分向外展开 ~55°，四指呈清透对称扇形舒展
      f: { thumb: [2, 2, 0, -26], index: [2, 4, 2, 14], middle: [2, 4, 2, 3], ring: [3, 4, 2, -8], pinky: [4, 6, 3, -18] },
    },
    {
      id: 'peace', label: '比耶', labelJa: 'ピース', icon: '✌️',
      pos: [-0.14, 0.02, 0.44], rot: [10, 8, 8],
      // 利落 V 字：食指中指挺直分叉，无名指小指紧收，大拇指清晰跨压在无名指正前方（3D 贴合零埋指）
      f: { thumb: [74, 40, 12, -14], index: [2, 2, 2, 14], middle: [2, 2, 2, -11], ring: [92, 102, 68, -2], pinky: [94, 104, 68, 5] },
    },
    {
      id: 'fox', label: '狐狸手', labelJa: 'コンコン', icon: '🦊',
      pos: [-0.14, 0.04, 0.46], rot: [-60, 12, 8],
      // 标准日系 Kon-Kon 狐狸手：3/4 侧颜露出尖嘴吻与立耳，中指无名指前探并紧贴大拇指下颌（精准柔贴零互穿）！
      f: { thumb: [60, 26, 6, 8], index: [2, 4, 2, 14], middle: [70, 50, 14, -6], ring: [70, 47, 12, 7], pinky: [2, 4, 2, -16] },
    },
    {
      id: 'thumbsup', label: '点赞', labelJa: 'いいね', icon: '👍',
      pos: [-0.12, 0.08, 0.52], rot: [19, 36, 60],
      // 精准求解：大拇指笔直竖直朝上并带俏皮指尖微翘，四指紧实并拢成 3/4 侧拳无指缝
      f: { thumb: [-4, 0, -8, -24], index: [94, 104, 68, -4], middle: [96, 106, 70, -1], ring: [96, 106, 70, 2], pinky: [94, 104, 68, 6] },
    },
    {
      id: 'point', label: '指点', labelJa: '指さし', icon: '☝️',
      pos: [-0.15, 0.03, 0.44], rot: [12, 8, 6],
      // 食指利落竖直，中指无名指小指紧收进掌心，大拇指清晰跨压在中指正前方锁定
      f: { thumb: [60, 34, 32, -18], index: [2, 2, 2, 3], middle: [96, 106, 70, -1], ring: [96, 106, 70, 2], pinky: [94, 104, 68, 6] },
    },
    {
      id: 'fist', label: '握拳加油', labelJa: 'グー', icon: '✊',
      pos: [-0.14, 0.11, 0.46], rot: [16, 14, 8], waveAmp: 5, waveHz: 1.8,
      // 标准饱满少年拳：四指紧实并拢入掌，大拇指平滑包扣在食指与中指中节正前方（零折痕埋指）
      f: { thumb: [70, 26, 26, -14], index: [94, 104, 68, -4], middle: [96, 106, 70, -1], ring: [96, 106, 70, 2], pinky: [94, 104, 68, 6] },
    },
    {
      id: 'ok', label: 'OK', labelJa: 'OK', icon: '👌',
      pos: [-0.14, 0.03, 0.45], rot: [30, 8, 8],
      // 3D 精准闭环 OK 圆环：掌心微外展让 O 型圆孔完整透出，大拇指与食指指腹严丝合缝，余三指清透扇形舒展
      f: { thumb: [49, 29, 24, -18], index: [42, 72, 36, -4], middle: [4, 8, 4, 2], ring: [8, 12, 6, -10], pinky: [12, 16, 8, -22] },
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
    const uxRest = (el[0] - sh[0]) / (L1 || 1);
    const uyRest = (el[1] - sh[1]) / (L1 || 1);
    const restAng = Math.atan2(-uxRest, uyRest); // 与 physics.js arm 约定一致：+角把袖口向左旋（R外展），-角向右旋（L外展）
    const slPiv = sc.sleevePivot || [sh[0], sh[1]];
    const mkF = () => ({
      thumb: [0, 0, 0, 0], index: [0, 0, 0, 0], middle: [0, 0, 0, 0], ring: [0, 0, 0, 0], pinky: [0, 0, 0, 0],
    });
    const restBasis = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]; // 标准右手 3D (+X右, +Y上, +Z掌心朝观众, det=+1)
    const mkEuroBank = () => {
      const f = {};
      for (const fk of FINGERS) f[fk] = [mkEuro(2.2, 0.014), mkEuro(2.2, 0.014), mkEuro(2.2, 0.014), mkEuro(1.8, 0.010)];
      return { wx: mkEuro(1.8, 0.008), wy: mkEuro(1.8, 0.008), wz: mkEuro(1.2, 0.005), f };
    };

    S[side] = {
      side, sgn, sc, sh, el, wr, L1, L2, unitScale,
      uxRest, uyRest, restAng,
      active: 0, targetActive: 0,
      wx: wr[0], wy: wr[1], wz: 120,
      twx: wr[0], twy: wr[1], twz: 120,
      // 3D 手掌朝向基 [X_right, Y_fingerUp, Z_palmFront]（标准右手 3D 坐标）
      basis: restBasis.map((v) => v.slice()),
      tBasis: restBasis.map((v) => v.slice()),
      fCur: mkF(),
      fTgt: mkF(),
      face: 'palm',
      hasCam: false,
      inCamTrack: false,
      lastSeenMs: -1e9,
      lastCamXY: null,
      prevCamZ: null,
      flipStreak: 0,
      lastTwist: 0,
      hasTwist: false,
      zRatioSmooth: 1.0,
      euro: mkEuroBank(),
      // 3D 短袖二阶弹簧布料物理状态（惯性甩动 + 抬臂回缩 + 胶囊端点）
      clothPos: [0, 0, 0],
      clothVel: [0, 0, 0],
      prevEl3: null,
      liftSlide: 0,
      sh3Cur: [sh[0], -sh[1], -55],
      el3Cur: [el[0], -el[1], -35],
      wr3Cur: [wr[0], -wr[1], -15],
      // GPU 蒙皮矩阵缓冲（19 * 16 floats）+ 3D 短袖肩锚点矩阵 & 不随皮肤自转的短袖上臂矩阵
      boneMats: new Float32Array(NBONES * 16),
      anchorMat: new Float32Array(16),
      sleeveUpperMat: new Float32Array(16),
      shNow: [sh[0], sh[1]],
      // 联动 2D 短袖/马甲肩部微联动的实时跟随姿态（由 3D 上臂 shoulder->elbow 向量驱动，待机时平滑归零）
      sleeve: { active: 0, px: slPiv[0], py: slPiv[1], ux: uxRest, uy: uyRest, angle: 0, liftOut: 0, foreScale: 1, wideScale: 1, tuckX: 0, tuckY: 0 },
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

  let lastMirrorState = !!ST.mirror;
  let lastParsedSeq = -1;
  let cachedCamOut = { R: null, L: null };
  function resetSideTrack(st) {
    if (!st) return;
    st.lastSeenMs = -1e9;
    st.lastMoveMs = -1e9;
    st.lastCamXY = null;
    st.lastCamVel = [0, 0];
    st.prevCamZ = null;
    st.flipStreak = 0;
    st.hasTwist = false;
    st.lastTwist = 0;
    st.rawTwist = 0;
    st.zRatioSmooth = 1.0;
    st.inCamTrack = false;
    if (st.euro) {
      resetEuro(st.euro.wx); resetEuro(st.euro.wy); resetEuro(st.euro.wz);
      for (const fk of FINGERS) for (let j = 0; j < 4; j++) resetEuro(st.euro.f[fk][j]);
    }
  }

  function parseMediaPipe3D(timeMs) {
    const isSim = !!ST.handsSim;
    const camTrackOn = !!(isSim || (ST.mode === 'camera' && ST.track && ST.track.hand));
    const mirror = !!ST.mirror;
    if (mirror !== lastMirrorState) {
      lastMirrorState = mirror;
      lastParsedSeq = -1;
      for (const s of SIDES) resetSideTrack(S[s]);
    }
    if (!camTrackOn) {
      lastParsedSeq = -1;
      cachedCamOut = { R: null, L: null };
      return cachedCamOut;
    }
    const seq = typeof ST.handFrameSeq === 'number' ? ST.handFrameSeq : -1;
    // 真实摄像头通常 30fps 而渲染 60fps：同一帧只解析一次，避免重复滤波与无意义算力消耗（模拟测试 handsSim 始终实时解析）
    if (!isSim && seq >= 0 && seq === lastParsedSeq) {
      return cachedCamOut;
    }
    lastParsedSeq = seq;

    const lms2d = ST.handsSim || ST.hands;
    const lms3d = ST.handWorldSim || ST.handWorld;
    const hds = ST.handednessesSim || ST.handednesses;
    const out = { R: null, L: null };
    if (!lms2d || !lms2d.length) {
      cachedCamOut = out;
      return out;
    }

    const rawFaceX = typeof ST.faceCenterX === 'number' ? ST.faceCenterX : 0.5;
    const fcx = mirror ? (1 - rawFaceX) : rawFaceX;
    const fcyBase = clamp((typeof ST.faceCenterY === 'number' ? ST.faceCenterY : 0.40) + 0.22, 0.46, 0.70);
    const camAsp = typeof ST.camAspect === 'number' && ST.camAspect > 0.3 ? ST.camAspect : (4 / 3);
    const entries = [];
    for (let i = 0; i < lms2d.length; i++) {
      const lm2 = lms2d[i];
      if (!lm2 || lm2.length < 21) continue;
      const lmW = (lms3d && lms3d[i] && lms3d[i].length >= 21) ? lms3d[i] : lm2;
      const sx = mirror ? (1 - lm2[0].x) : lm2[0].x;
      const sy = lm2[0].y;
      let cat = null, score = 0;
      if (hds && hds[i] && hds[i][0]) {
        cat = hds[i][0].categoryName || hds[i][0].displayName || null;
        score = typeof hds[i][0].score === 'number' ? hds[i][0].score : 0.92;
      }
      // MediaPipe HandLandmarker 0.10.14 在未翻转原始摄像头帧上输出的 Left/Right 为真人自己的左手/右手（与 FaceLandmarker 一致！）
      // 镜像模式(默认，像照镜子)：你的左手 Left -> 画面左(模型右手 R)；你的右手 Right -> 画面右(模型左手 L)
      // 非镜像模式(按角色自身)：你的左手 Left -> 模型左手 L；你的右手 Right -> 模型右手 R
      let side = null;
      if (cat === 'Left') side = mirror ? 'R' : 'L';
      else if (cat === 'Right') side = mirror ? 'L' : 'R';
      entries.push({ lm2, lmW, sx, sy, side, score });
    }
    const nowMs = typeof timeMs === 'number' ? timeMs : (ST.frameT || performance.now());
    const rRecent = !!(S.R && (nowMs - S.R.lastSeenMs) < 420 && S.R.lastCamXY);
    const lRecent = !!(S.L && (nowMs - S.L.lastSeenMs) < 420 && S.L.lastCamXY);
    const predXY = (st) => {
      if (!st || !st.lastCamXY) return null;
      const dtS = clamp((nowMs - st.lastSeenMs) / 1000, 0.016, 0.12);
      const v = st.lastCamVel || [0, 0]; // 单位：screen-units / sec
      return [st.lastCamXY[0] + clamp(v[0] * dtS, -0.10, 0.10), st.lastCamXY[1] + clamp(v[1] * dtS, -0.10, 0.10)];
    };
    const pR = rRecent ? predXY(S.R) : null;
    const pL = lRecent ? predXY(S.L) : null;

    if (entries.length === 1) {
      const e = entries[0];
      const posSide = e.sx < fcx ? 'R' : 'L';
      const dR = pR ? Math.hypot(e.sx - pR[0], e.sy - pR[1]) : 99;
      const dL = pL ? Math.hypot(e.sx - pL[0], e.sy - pL[1]) : 99;
      let s = e.side || posSide;
      // 连续帧近邻防抖：双手贴近时短暂掉成 1 只手，严格归属给最近轨迹的那只手，绝不瞬跳互换！
      if (rRecent && lRecent) {
        const tiePen = 0.016 * sstep(0.65, 0.94, e.score);
        const cR = dR + (e.side === 'L' ? tiePen : 0);
        const cL = dL + (e.side === 'R' ? tiePen : 0);
        s = cR <= cL ? 'R' : 'L';
      } else if (rRecent && dR < 0.26) {
        s = 'R';
      } else if (lRecent && dL < 0.26) {
        s = 'L';
      } else if (!e.side || (e.score < 0.88 && Math.abs(e.sx - fcx) > 0.08)) {
        s = posSide;
      }
      if (S[s]) out[s] = e;
    } else if (entries.length >= 2) {
      // 双手全局最优 2x2 轨迹匹配（时序连续性 + 速度预测 + 左右手置信度 + 首次出现空间先验）：
      // 双手合十、拍手、比心甚至交错擦肩而过都不会触发左右臂互换鬼畜！
      const e0 = entries[0], e1 = entries[1];
      const pairCost = (candR, candL) => {
        let c = 0;
        if (pR) c += 6.5 * Math.hypot(candR.sx - pR[0], candR.sy - pR[1]);
        if (pL) c += 6.5 * Math.hypot(candL.sx - pL[0], candL.sy - pL[1]);
        // 双手靠拢交叉时 MediaPipe 容易给出 0.6~0.85 低置信度误判标签：仅在较高置信度时施加明显权重，不覆盖连续轨迹
        const wR = 0.55 * sstep(0.65, 0.94, candR.score);
        const wL = 0.55 * sstep(0.65, 0.94, candL.score);
        if (candR.side && candR.side !== 'R') c += wR;
        if (candL.side && candL.side !== 'L') c += wL;
        if (!pR && !pL && candR.sx > candL.sx) c += 0.25;
        return c;
      };
      if (pairCost(e0, e1) <= pairCost(e1, e0)) {
        if (S.R) out.R = e0;
        if (S.L) out.L = e1;
      } else {
        if (S.R) out.R = e1;
        if (S.L) out.L = e0;
      }
    }

    const midX = (S.R && S.L) ? 0.5 * (S.R.sh[0] + S.L.sh[0]) : (S.R ? S.R.sh[0] : (S.L ? S.L.sh[0] : 1500));

    for (const side of SIDES) {
      const e = out[side];
      if (!e) continue;
      const st = S[side];
      const lmW = e.lmW;
      // 转换到标准右手 3D 世界坐标（+X 屏幕右, +Y 屏幕上, +Z 朝向观众）
      const P = (i) => [mirror ? -lmW[i].x : lmW[i].x, -lmW[i].y, -(lmW[i].z || 0)];

      // 1) 真 3D 手掌朝向基 [X, Y, Z] + 侧掌单帧 180° 误翻面保护
      const p0 = P(0), p5 = P(5), p9 = P(9), p17 = P(17);
      const yAxis = vNorm(vSub(p9, p0));
      // 网格 R 手：pinky(17) -> index(5) 为 +X；L 手镜像后 pinky(17) -> index(5) 为 -X（index 在左、pinky 在右）
      const xRaw = side === 'R' ? vSub(p5, p17) : vSub(p17, p5);
      let [X, Y, Z] = orthoBasis(xRaw, yAxis);

      if (!isSim && st.prevCamZ && (nowMs - st.lastSeenMs) < 300) {
        const dotZ = vDot(st.prevCamZ, Z);
        const w2D = Math.hypot((e.lm2[5].x - e.lm2[17].x) * camAsp, e.lm2[5].y - e.lm2[17].y);
        const len2D = Math.max(1e-4, Math.hypot((e.lm2[9].x - e.lm2[0].x) * camAsp, e.lm2[9].y - e.lm2[0].y));
        if (dotZ < -0.50 && w2D < len2D * 0.44) {
          st.flipStreak = (st.flipStreak || 0) + 1;
          if (st.flipStreak < 2) {
            // 侧掌边缘单帧深度符号抖动：暂保持上一帧法线朝向，防瞬间 180° 甩腕鬼畜
            const zKeep = vNorm(vSub(st.prevCamZ, vScale(Y, vDot(st.prevCamZ, Y))));
            const xKeep = vNorm(vCross(Y, zKeep));
            X = xKeep; Z = vNorm(vCross(X, Y));
          } else {
            st.flipStreak = 0;
          }
        } else {
          st.flipStreak = 0;
        }
      } else {
        st.flipStreak = 0;
      }
      st.prevCamZ = Z.slice();

      // 将任意 3D 向量投影到手掌局部坐标（其中 +y 沿中指向上，+z 朝向掌心，+x 为 R 手大拇指侧）
      const toLocal = (v) => {
        const lx = vDot(v, X) * (side === 'R' ? 1 : -1);
        const ly = vDot(v, Y);
        const lz = vDot(v, Z);
        return [lx, ly, lz];
      };

      // 2) 解析 5 根手指全部 15 个真实 3D 关节角度（补足正面视角弯指深度 + 解除弯指横向并拢压制）
      const f = {};
      const restFan = { index: 5, middle: 0, ring: -5, pinky: -11 };
      let deepCurled = 0;
      for (const fk of ['index', 'middle', 'ring', 'pinky']) {
        const [i0, i1, i2, i3] = MP_FINGERS[fk];
        const v1 = vNorm(vSub(P(i1), P(i0)));
        const v2 = vNorm(vSub(P(i2), P(i1)));
        const v3v = vNorm(vSub(P(i3), P(i2)));
        const l1 = toLocal(v1);
        // MCP 屈曲（+z 朝掌心为正）与张合（±x，对应 R_flex * R_splay 的精确解析逆）
        const mcpFlex = clamp(Math.atan2(l1[2], l1[1]) / DEG * 1.06, -18, 105);
        const mcpSplay = clamp(Math.atan2(l1[0], Math.hypot(l1[1], l1[2])) / DEG - restFan[fk], -24, 24);
        // PIP / DIP 真实 3D 夹角（适度补偿 MediaPipe 单目深度低估）
        const pipFlex = clamp(Math.acos(clamp(vDot(v1, v2), -1, 1)) / DEG * 1.16, 0, 118);
        const dipFlex = clamp(Math.acos(clamp(vDot(v2, v3v), -1, 1)) / DEG * 1.14, 0, 96);
        if (pipFlex > 82 && dipFlex > 50) deepCurled++;
        f[fk] = [mcpFlex, pipFlex, dipFlex, mcpSplay * (1 - clamp(mcpFlex / 120, 0, 0.35))];
      }
      // 拇指（1->2->3->4）：CMC 真实对掌 + 掌面抬升角（修正外展符号）+ MCP/IP 屈曲
      const tv1 = vNorm(vSub(P(2), P(1)));
      const tv2 = vNorm(vSub(P(3), P(2)));
      const tv3 = vNorm(vSub(P(4), P(3)));
      const tl1 = toLocal(tv1);
      const tipDir = toLocal(vNorm(vSub(P(4), P(1))));
      // 对掌角：拇指朝掌心(+Z)及对侧(-X)推进越多，thOpp 越大（覆盖张开到小指捏合全行程）
      const thOpp = clamp((0.60 - tipDir[0]) * 88 + (tipDir[2] - 0.16) * 44 + (0.56 - tl1[0]) * 24, -18, 92);
      // 掌面抬升角（R手绕 +Z 旋：正角抬向食指 +Y，负角向下外展 +X）
      const thElevDeg = Math.atan2(tl1[1], Math.max(0.08, Math.hypot(Math.max(0, tl1[0]), Math.max(0, tl1[2]) * 0.45))) / DEG;
      const thSplay = clamp((thElevDeg - 50) * 0.95, -42, 32);
      const thMcp = clamp(Math.acos(clamp(vDot(tv1, tv2), -1, 1)) / DEG * 1.18, 0, 80);
      const thIp = clamp(Math.acos(clamp(vDot(tv2, tv3), -1, 1)) / DEG * 1.20, 0, 90);
      f.thumb = [thOpp, thMcp, thIp, thSplay];

      // 2.5) 真 3D 指尖捏合距离闭环（Pinch Contact IK）：
      // 加入握拳/深蜷指自动门控 + 食指末节连续投影（消除握拳时被误拽成怪异手型以及临界点阶跃抽搐！）
      const palmLen = Math.max(1e-4, vLen(vSub(p9, p0)));
      const p4 = P(4);
      const pinchW = {};
      const padTs = {};
      const tipIds = { index: 8, middle: 12, ring: 16, pinky: 20 };
      const fistSuppress = deepCurled >= 3 ? 0.12 : 1.0;
      for (const fk of ['index', 'middle', 'ring', 'pinky']) {
        const ti = tipIds[fk];
        const dTip = vLen(vSub(p4, P(ti))) / palmLen;
        let dMin = dTip;
        let padT = 0.84;
        if (fk === 'index') {
          // 连续投影到食指末节 P(7)->P(8)，兼容单手比心/侧捏且零跳变！
          const p7 = P(7), p8 = P(8);
          const seg = vSub(p8, p7);
          const segL2 = Math.max(1e-6, vDot(seg, seg));
          const proj = clamp(vDot(vSub(p4, p7), seg) / segL2, 0, 1);
          const closest = vAdd(p7, vScale(seg, proj));
          const dSeg = vLen(vSub(p4, closest)) / palmLen;
          if (dSeg < dTip) {
            dMin = dSeg;
            padT = lerp(0.38, 0.84, sstep(0.12, 0.88, proj));
          }
        }
        // 深蜷握拳的指头自动退出捏合 IK，防止拇指贴在拳头外面时把整根手指拽歪
        const fingerCurlGate = 1 - sstep(80, 98, f[fk][1]) * sstep(52, 72, f[fk][2]);
        const w = (1 - sstep(0.18, 0.44, dMin)) * fingerCurlGate * fistSuppress;
        if (w > 0.015) {
          pinchW[fk] = w;
          padTs[fk] = padT;
        }
      }
      solvePinchIK(f, pinchW, padTs);

      // 2.6) 圆润手指相邻指防交叉侧摆保护（仅对非捏合的伸直手指生效，不干扰狐狸手/多指捏合的合理并拢！）
      const adjPairs = [['index', 'middle', 4], ['middle', 'ring', 4], ['ring', 'pinky', 5]];
      for (const [fa, fb, tol] of adjPairs) {
        if (!pinchW[fa] && !pinchW[fb] && f[fa][0] < 36 && f[fb][0] < 36 && f[fa][1] < 60 && f[fb][1] < 60) {
          if (f[fa][3] < f[fb][3] - tol) {
            const avg = 0.5 * (f[fa][3] + f[fb][3]);
            f[fa][3] = avg + tol * 0.4;
            f[fb][3] = avg - tol * 0.4;
          }
        }
      }

      // 3) 双手共享世界坐标系映射（以人脸中线 fcx -> 模型胸口中线 midX 为统一锚点，双手可在胸前真正合十/鼓掌/比心！）
      const reach = st.L1 + st.L2;
      const rawX0 = midX + (e.sx - fcx) * reach * 1.68;
      const rawY0 = st.sh[1] + reach * 0.08 + (e.sy - fcyBase) * reach * 1.48;
      // dxOut: + 为远离躯干外展，- 为向胸前/中线及对侧内收（放宽内收至 -0.46*reach，中线内 1:1 零推开！）
      const dxOut0 = (rawX0 - st.sh[0]) * st.sgn;
      const dxOut = softClamp(dxOut0, -reach * 0.46, reach * 0.72, -reach * 0.32, reach * 0.52);
      const dy = softClamp(rawY0 - st.sh[1], -reach * 0.48, reach * 0.88, -reach * 0.30, reach * 0.70);
      const rawX = st.sh[0] + st.sgn * dxOut;
      const rawY = st.sh[1] + dy;

      // 真实单目深度测距（彻底替代永远≈0 的 lm2[0].z！）：
      // 用手掌 4 个刚性骨点 (0, 5, 9, 17) 的「2D 屏幕投影 RMS ÷ 3D 米制投影 RMS」求视尺度 appScale = f_y / Z_hand，
      // 再与人脸参考尺度 faceRef = f_y * 0.165m / Z_face 作比 -> zRatio = Z_face / Z_hand（完全消去镜头焦距与翻掌倾斜影响！）
      const palmIds = [0, 5, 9, 17];
      let cx2 = 0, cy2 = 0, cx3 = 0, cy3 = 0;
      for (let k = 0; k < 4; k++) {
        const id = palmIds[k];
        cx2 += e.lm2[id].x * camAsp; cy2 += e.lm2[id].y;
        cx3 += lmW[id].x; cy3 += lmW[id].y;
      }
      cx2 *= 0.25; cy2 *= 0.25; cx3 *= 0.25; cy3 *= 0.25;
      let s2 = 0, s3 = 0;
      for (let k = 0; k < 4; k++) {
        const id = palmIds[k];
        const dx2 = e.lm2[id].x * camAsp - cx2, dy2 = e.lm2[id].y - cy2;
        const dx3 = lmW[id].x - cx3, dy3 = lmW[id].y - cy3;
        s2 += dx2 * dx2 + dy2 * dy2;
        s3 += dx3 * dx3 + dy3 * dy3;
      }
      const rms2D = Math.sqrt(s2 * 0.25);
      const rms3D = Math.sqrt(s3 * 0.25);
      const hasMetricW = lmW !== e.lm2 && rms3D > 0.014 && rms3D < 0.18;
      const appScale = hasMetricW ? (rms2D / rms3D) : (rms2D / 0.048);
      const faceRef = typeof ST.faceScale === 'number' && ST.faceScale > 0.06 ? ST.faceScale : 0.27;
      // 物理比例：人脸高度/宽度加权均值约 0.165m；手与脸同平面时 zRatio ≈ 1.0，伸向镜头时升至 1.5~2.3，退回身侧降至 0.7~0.85
      const zRatioRaw = clamp((appScale * 0.165) / faceRef, 0.55, 2.60);
      st.zRatioSmooth = lerp(st.zRatioSmooth, zRatioRaw, isSim ? 0.32 : 0.26);
      const zFromScale = softClamp(230 + (st.zRatioSmooth - 1.0) * 760, 75, 1020, 115, 840);
      // 跨胸靠近中线或抬手在肩前时保障最小前伸深度，杜绝前臂插进短袖或马甲里（胸口合十区保持舒适 ~245px，极限深跨胸推至 360px）
      const inChest = sstep(-reach * 0.14, -reach * 0.36, dxOut);
      const nearSh = (1 - sstep(0.05 * reach, 0.38 * reach, Math.abs(dxOut))) * (1 - sstep(0.0, 0.45 * reach, dy));
      const minZ = Math.max(lerp(65, 360, inChest), 145 * nearSh);
      const rawZ = Math.max(minZ, zFromScale);

      out[side] = { wx: rawX, wy: rawY, wz: rawZ, sx: e.sx, sy: e.sy, zRatio: st.zRatioSmooth, basis: [X, Y, Z], f };
    }

    // 4) 双手近距离 3D 互动协调：
    //    双手在画面中靠拢且单目深度相近时，柔和拉齐 Z 平面（消除单目测距误差导致的“手在眼前却隔空错层”）
    //    并施加极轻掌心核心防重叠垫距，让拍手、合十、双手比心真实贴合不穿模发虚！
    if (out.R && out.L) {
      const dCam = Math.hypot(out.R.sx - out.L.sx, out.R.sy - out.L.sy);
      const dzRatio = Math.abs(out.R.zRatio - out.L.zRatio);
      if (dCam < 0.24 && dzRatio < 0.38) {
        const kSync = (1 - sstep(0.05, 0.24, dCam)) * (1 - sstep(0.16, 0.38, dzRatio)) * 0.65;
        const zAvg = 0.5 * (out.R.wz + out.L.wz);
        out.R.wz = lerp(out.R.wz, zAvg, kSync);
        out.L.wz = lerp(out.L.wz, zAvg, kSync);
      }
      const dx3 = out.L.wx - out.R.wx, dy3 = out.L.wy - out.R.wy, dz3 = out.L.wz - out.R.wz;
      const d3 = Math.hypot(dx3, dy3, dz3);
      const minWristSep = 0.42 * (S.R ? S.R.unitScale : 178);
      if (d3 < minWristSep) {
        const push = 0.5 * (minWristSep - d3);
        const nx = d3 > 1e-3 ? dx3 / d3 : 1;
        const ny = d3 > 1e-3 ? dy3 / d3 : 0;
        const nz = d3 > 1e-3 ? dz3 / d3 : 0;
        out.R.wx -= nx * push; out.R.wy -= ny * push; out.R.wz -= nz * push;
        out.L.wx += nx * push; out.L.wy += ny * push; out.L.wz += nz * push;
      }
    }

    cachedCamOut = out;
    return out;
  }

  // ---- 3D 2-Bone 解析手臂 IK + 18 骨骼前向运动学（严格右手 3D 坐标系！） ----
  const G_MATS = Array.from({ length: NBONES }, () => new Float32Array(16));
  const TMP_A = new Float32Array(16), TMP_B = new Float32Array(16), TMP_R = new Float32Array(16), TMP_R2 = new Float32Array(16);

  function solve3DSkeleton(st) {
    bodyT(st.sh[0], st.sh[1], st.shNow);
    const act = st.active;
    if (act <= 0.002) {
      const sl = st.sleeve;
      sl.active = 0; sl.angle = 0; sl.liftOut = 0; sl.foreScale = 1; sl.wideScale = 1; sl.tuckX = 0; sl.tuckY = 0;
      st.hasTwist = false;
      st.lastTwist = 0;
      return;
    }

    const sc = st.unitScale;
    const L1 = MESH_L1 * sc; // 精确对应上臂长度
    const L2 = MESH_L2 * sc; // 精确对应前臂长度
    // 转换肩与腕到标准右手 3D 坐标（x=modelX, y=-modelY, z=modelZ）
    const sh3 = [st.shNow[0], -st.shNow[1], -55]; // 肩关节藏在短袖内部略靠后 -55
    const restWr3 = [st.wr[0] + (st.shNow[0] - st.sh[0]), -(st.wr[1] + (st.shNow[1] - st.sh[1])), -15];
    const tgtWr3 = [st.wx + (st.shNow[0] - st.sh[0]), -(st.wy + (st.shNow[1] - st.sh[1])), st.wz];
    const wrGoal = vLerp(restWr3, tgtWr3, act);

    // 1) 真实 3D 2-Bone Law-of-Cosines IK + 柔顺臂展限位（保留自然微屈肘，不拉僵硬直棍、不缩进腋下）
    const toW = vSub(wrGoal, sh3);
    const dRaw = vLen(toW);
    const minD = Math.abs(L1 - L2) + 120;
    const maxD = (L1 + L2) * 0.965;
    const d = softClamp(dRaw, minD, maxD, minD + 55, (L1 + L2) * 0.90);
    const dir = dRaw > 1e-4 ? vScale(toW, 1 / dRaw) : [0, -1, 0];
    let wr3 = vAdd(sh3, vScale(dir, d));

    const cosA = clamp((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1, 1);
    const sinA = Math.sqrt(Math.max(0, 1 - cosA * cosA));
    // 真实人手肘极向量：向身体外侧（sgn * X）+ 向下（-Y）+ 略向后（-Z）；胸前合拢/跨胸时加大外展极向，既让双手在中线自然相碰，又让手肘与短袖口稳稳避开马甲星袋！
    const wrInChest = sstep(- (L1 + L2) * 0.02, - (L1 + L2) * 0.32, (wr3[0] - sh3[0]) * st.sgn);
    const poleRaw = [st.sgn * lerp(0.62, 1.38, wrInChest), -0.94, lerp(-0.56, -0.22, wrInChest)];
    let pole = vSub(poleRaw, vScale(dir, vDot(poleRaw, dir)));
    if (vLen(pole) < 1e-4) pole = [st.sgn, 0, -1];
    pole = vNorm(pole);

    let el3 = vAdd(sh3, vAdd(vScale(dir, L1 * cosA), vScale(pole, L1 * sinA)));

    // 1.5) 上臂肩关节软限位：防止极高举手扯离马甲肩缝，贴身时防止肘内收撞马甲星袋；
    //      当双手明显前伸到胸前互动（wr3.z > 150）时柔和放宽内收下限，绝不把正在合十/比心的双手反向推开！
    let upperY = vNorm(vSub(el3, sh3));
    const uOut0 = upperY[0] * st.sgn;
    const uUp0 = upperY[1];
    const uOutMin = lerp(0.25, 0.06, wrInChest * sstep(140, 300, wr3[2]));
    const uOut = softClamp(uOut0, uOutMin, 1.0, uOutMin + 0.09, 1.0);
    const uUp = softClamp(uUp0, -1.0, 0.34, -1.0, 0.18);
    if (Math.abs(uOut - uOut0) > 1e-4 || Math.abs(uUp - uUp0) > 1e-4) {
      const rem2 = Math.max(0.02, 1 - uOut * uOut - uUp * uUp);
      const uzSign = upperY[2] >= -0.05 ? 1 : -1;
      upperY = vNorm([uOut * st.sgn, uUp, uzSign * Math.sqrt(rem2)]);
      el3 = vAdd(sh3, vScale(upperY, L1));
      const fVec = vSub(wr3, el3);
      const fLen = vLen(fVec);
      wr3 = vAdd(el3, vScale(fLen > 1e-4 ? vScale(fVec, 1 / fLen) : [0, 1, 0], L2));
    }

    // 2) 构建上臂 (bone 0)、无扭转平行输运前臂 (bone 1) 与前臂中段旋前/旋后扭转骨 (bone 18)
    // 核心物理原理：肘关节只能做纯折弯铰链运动（0° 扭转！），180° 翻掌旋前/旋后由前臂骨(0%) -> 前臂中段(50%) -> 手腕(100%)
    // 分段均匀分担，彻底杜绝任何屈肘/点赞角度下的肘部或手腕“糖果纸拧麻花”反转现象！
    const foreY = vNorm(vSub(wr3, el3));
    let palmX = st.basis[0], palmY = st.basis[1], palmZ = st.basis[2];

    // 同步计算 2D 短袖联动姿态（绕马甲袖窿肩缝支点旋转 + 前伸 3D 透视缩短 + 高抬肩根微收防止顶出马甲肩线）
    {
      const sl = st.sleeve;
      const sx2 = upperY[0], sy2 = -upperY[1]; // 转为模型 2D 方向（+X右, +Y下）
      const proj = Math.hypot(sx2, sy2);
      const liveAng = proj > 0.04 ? Math.atan2(-sx2, sy2) : st.restAng;
      let dAng = liveAng - st.restAng;
      while (dAng > Math.PI) dAng -= TAU;
      while (dAng < -Math.PI) dAng += TAU;
      dAng *= sstep(0.06, 0.30, proj);
      // outAng > 0 表示向外/向上抬臂，outAng < 0 表示向胸前微收
      // 注意：2D 宽松短袖中轴自然比上臂骨线略外倾约 4.5°（0.078 rad），对齐真实袖中轴后再 1:1 跟随，
      // 这样从 0° 垂手到 80° 高举欢呼，袖口始终 100% 居中包裹 3D 上臂，上下两侧均不露缝！
      const outAng = -st.sgn * dAng;
      const bias = 0.078 * sstep(0.06, 0.28, Math.abs(outAng));
      const adjOut = outAng - bias;
      // 分段弹性曲线：0°~58° 几乎 1:1 紧跟上臂，>58° 柔顺软限至 78°（1.36 rad）防止极端举臂扯脱肩缝
      let slOut;
      if (adjOut >= 0) {
        const knee = 1.00; // ~57° 内精确 1:1 紧跟
        const extra = 0.38; // 额外软限区间，总上限 ~79°
        slOut = adjOut <= knee ? adjOut : knee + extra * Math.tanh((adjOut - knee) / extra);
      } else {
        const maxIn = 0.28; // 内收柔限至 ~16°
        slOut = -maxIn * Math.tanh((-adjOut * 0.80) / maxIn);
      }
      // 仅在 >36° 高抬时对袖子肩根做轻微回缩，防止肩顶外角顶出马甲肩线（袖口保持 0 偏移居中套住上臂！）
      const hiLift = sstep(0.62, 1.32, Math.max(0, slOut)) * act;
      const zFwd = clamp(upperY[2], 0, 1);
      const foreAmt = sstep(0.16, 0.92, zFwd) * act;
      sl.active = act;
      sl.angle = (-st.sgn) * slOut * act;
      sl.liftOut = Math.max(0, slOut) * act;
      sl.foreScale = lerp(1.0, 0.82, foreAmt);
      sl.wideScale = lerp(1.0, 1.06, foreAmt);
      sl.tuckX = -st.sgn * hiLift * 36;
      sl.tuckY = hiLift * 52;
    }

    // 3D 短袖肩锚点矩阵 + 不随上臂皮肤自转的短袖上臂矩阵（确保左侧蓝袋与右侧织标始终朝外不乱转！）
    if (progSleeve) {
      const bp0 = BIND_POS[st.side][0];
      const restY3 = vNorm([st.uxRest, -st.uyRest, -0.05]);
      const ancY = vNorm(vLerp(restY3, upperY, 0.24));
      const [aX, aY, aZ] = basisAlongY(ancY, [0, 0, 1]);
      m4Basis(aX, aY, aZ, sh3, sc, TMP_A);
      const G = TMP_A;
      for (let k = 0; k < 12; k++) st.anchorMat[k] = G[k];
      st.anchorMat[12] = G[12] - (G[0] * bp0[0] + G[4] * bp0[1] + G[8]  * bp0[2]);
      st.anchorMat[13] = G[13] - (G[1] * bp0[0] + G[5] * bp0[1] + G[9]  * bp0[2]);
      st.anchorMat[14] = G[14] - (G[2] * bp0[0] + G[6] * bp0[1] + G[10] * bp0[2]);
      st.anchorMat[15] = 1;

      const [suX, suY, suZ] = basisAlongY(upperY, [0, 0, 1]);
      m4Basis(suX, suY, suZ, sh3, sc, TMP_A);
      for (let k = 0; k < 12; k++) st.sleeveUpperMat[k] = G[k];
      st.sleeveUpperMat[12] = G[12] - (G[0] * bp0[0] + G[4] * bp0[1] + G[8]  * bp0[2]);
      st.sleeveUpperMat[13] = G[13] - (G[1] * bp0[0] + G[5] * bp0[1] + G[9]  * bp0[2]);
      st.sleeveUpperMat[14] = G[14] - (G[2] * bp0[0] + G[6] * bp0[1] + G[10] * bp0[2]);
      st.sleeveUpperMat[15] = 1;
    }

    // 无奇点前臂基准坐标系：直接以前向 +Z（前臂直指镜头时平滑过渡到 -pole）构造 [fX, fY, fZ]，
    // 彻底绕开近 180° 折肘时 cross(upperY, foreY) 的反向共线奇点，掌心朝前/交叉双臂时基准扭转 ≈ 0°！
    const fwdAmt = sstep(0.76, 0.98, Math.abs(foreY[2]));
    const fRefZ = vNorm(vLerp([0, 0, 1], vScale(pole, -1), fwdAmt));
    const [fX, fY, fZ] = basisAlongY(foreY, fRefZ);

    // 抬手淡入期（act 0→0.65）让手掌从「自然顺着前臂下垂」平滑过渡到目标掌向，
    // 杜绝刚抬手时前臂朝下、手掌却已 180° 反折朝上引发的 Swing-Twist ±180° 奇点锁死！
    if (act < 0.70) {
      const kPose = sstep(0.08, 0.65, act);
      const bBlend = slerpBasis([fX, fY, fZ], [palmX, palmY, palmZ], kPose);
      palmX = bBlend[0]; palmY = bBlend[1]; palmZ = bBlend[2];
    }

    // 无奇点四元数 Swing-Twist 分解提取前臂旋前/旋后扭转角 twistRad：
    // 仅在手臂已抬起且未反折（dot(fY, palmY) > -0.15）时更新连续展开，彻底杜绝 ±180° 奇点误锁！
    let twistRad = st.hasTwist ? st.lastTwist : 0;
    const alignDot = vDot(fY, palmY);
    if (act >= 0.25 && alignDot > -0.15) {
      let rawTw = twistAroundLocalY([fX, fY, fZ], [palmX, palmY, palmZ]);
      if (st.hasTwist) {
        while (rawTw - st.rawTwist > Math.PI) rawTw -= TAU;
        while (rawTw - st.rawTwist < -Math.PI) rawTw += TAU;
      }
      st.rawTwist = rawTw;
      const twistTgt = softClamp(rawTw, -176 * DEG, 176 * DEG, -155 * DEG, 155 * DEG) * sstep(-0.15, 0.25, alignDot);
      twistRad = (st.hasTwist && !st._snapFrame)
        ? st.lastTwist + clamp(twistTgt - st.lastTwist, -18 * DEG, 18 * DEG)
        : twistTgt;
      st.lastTwist = twistRad;
      st.hasTwist = true;
    } else {
      twistRad = 0;
      st.lastTwist = 0;
      st.rawTwist = 0;
      st.hasTwist = false;
    }

    // 手腕生理折弯锥软限位（贴合真人解剖）：
    // 前后屈伸 [-56°, +64°]，向拇指侧偏（桡偏）软限 18°（舒适区 10°），向小指侧偏（尺偏）软限 24°（舒适区 14°），
    // 双臂斜跨胸前时手掌自然顺着前臂微倾，彻底消除硬拗 40° 侧折断腕感！
    if (st.inCamTrack) {
      const [wX, wY, wZ] = orthoBasis(rotVecAxis(fX, fY, twistRad), fY);
      const ly = vDot(palmY, wY);
      const lz = vDot(palmY, wZ);
      const lx = vDot(palmY, wX);
      const pitch0 = Math.atan2(lz, ly);
      const side0 = Math.atan2(lx, Math.hypot(Math.max(0.05, ly), lz));
      let pitch1 = softClamp(pitch0, -56 * DEG, 64 * DEG, -42 * DEG, 48 * DEG);
      const sideLo = (st.side === 'R' ? -24 : -18) * DEG;
      const sideHi = (st.side === 'R' ?  18 :  24) * DEG;
      const sideKLo = (st.side === 'R' ? -14 : -10) * DEG;
      const sideKHi = (st.side === 'R' ?  10 :  14) * DEG;
      let side1 = softClamp(side0, sideLo, sideHi, sideKLo, sideKHi);
      const comb = Math.hypot(pitch1, side1);
      if (comb > 66 * DEG) { const k = (66 * DEG) / comb; pitch1 *= k; side1 *= k; }
      if (Math.abs(pitch1 - pitch0) > 1e-3 || Math.abs(side1 - side0) > 1e-3) {
        const cS = Math.cos(side1), sS = Math.sin(side1);
        const cP = Math.cos(pitch1), sP = Math.sin(pitch1);
        const ny = vNorm(vAdd(vAdd(vScale(wY, cS * cP), vScale(wZ, cS * sP)), vScale(wX, sS)));
        let nz = vSub(palmZ, vScale(ny, vDot(palmZ, ny)));
        if (vLen(nz) < 1e-3) nz = vSub(wZ, vScale(ny, vDot(wZ, ny)));
        nz = vNorm(nz);
        const nx = vNorm(vCross(ny, nz));
        nz = vNorm(vCross(nx, ny));
        palmX = nx; palmY = ny; palmZ = nz;
      }
    }

    // 符合真实解剖的扭转分配：肘端 32% -> 前臂中段(bone 18) 82% -> 腕部(palm) 100%（扁椭圆形腕关节残余扭转仅 18% <= 32°，永不拧瘪！）
    const [elX, elY, elZ] = orthoBasis(rotVecAxis(fX, fY, twistRad * 0.32), fY);
    const [twX, twY, twZ] = orthoBasis(rotVecAxis(fX, fY, twistRad * 0.82), fY);
    const midFore3 = vLerp(el3, wr3, 0.50);

    // 上臂皮肤骨(bone 0)：沿无奇点肘铰链轴从前臂反向无扭转输运（肘关节 0° 扭转、纯铰链折弯，175° 深折肘亦零麻花！）
    const bendCos = clamp(vDot(upperY, foreY), -1, 1);
    const bendAng = Math.acos(bendCos);
    let hinge = vCross(foreY, upperY);
    const hl = vLen(hinge);
    if (hl > 0.08) {
      hinge = vScale(hinge, 1 / hl);
    } else {
      const hIk = vCross(dir, pole);
      hinge = vLen(hIk) > 1e-4 ? vNorm(hIk) : [1, 0, 0];
    }
    const [uX, uY, uZ] = bendAng > 1e-4
      ? orthoBasis(rotVecAxis(elX, hinge, bendAng), upperY)
      : [elX, upperY, elZ];

    // 3) 写入主干 4 骨世界矩阵 G_MATS[0, 1, 18, 2]
    m4Basis(uX, uY, uZ, sh3, sc, G_MATS[0]);
    m4Basis(elX, elY, elZ, el3, sc, G_MATS[1]);
    m4Basis(twX, twY, twZ, midFore3, sc, G_MATS[18]);
    m4Basis(palmX, palmY, palmZ, wr3, sc, G_MATS[2]);

    // 4) 15 根指骨前向运动学（每根手指 3 节真实旋转：MCP -> PIP -> DIP！）
    const bp = BIND_POS[st.side];
    const sSide = st.side === 'R' ? 1 : -1;
    const thCmcAxis = [TH_CMC_BASE[0], TH_CMC_BASE[1] * sSide, TH_CMC_BASE[2] * sSide];
    const thFlxAxis = [TH_FLX_BASE[0], TH_FLX_BASE[1] * sSide, TH_FLX_BASE[2] * sSide];
    for (const fk of FINGERS) {
      const [b0, b1, b2] = F_BONES[fk];
      const angs = st.fCur[fk]; // [mcpFlex/thOpp, pipFlex/thMcp, dipFlex/thIp, splay]
      const isTh = fk === 'thumb';

      // 本地旋转：
      //   4 根手指：绕本地 +X 轴屈曲，绕 [0, 0, -sSide] 侧摆，采用 R_flex * R_splay 保证屈指时横向收拢 100% 有效！
      //   大拇指：CMC 对掌轴与 MCP/IP 屈曲轴独立解耦，R_splay * R_opp 保持自然掌面抬升
      const splayAxis = isTh ? [0, 0, sSide] : [0, 0, -sSide];

      const chain = [
        [b0, 2,  isTh ? thCmcAxis : [1, 0, 0], angs[0] * DEG, angs[3] * DEG],
        [b1, b0, isTh ? thFlxAxis : [1, 0, 0], angs[1] * DEG, 0],
        [b2, b1, isTh ? thFlxAxis : [1, 0, 0], angs[2] * DEG, 0],
      ];
      for (const [bi, par, fax, flexRad, splayRad] of chain) {
        // 相对父骨的偏移（单位网格坐标）
        const dx = bp[bi][0] - bp[par][0];
        const dy = bp[bi][1] - bp[par][1];
        const dz = bp[bi][2] - bp[par][2];
        m4Id(TMP_A);
        TMP_A[12] = dx; TMP_A[13] = dy; TMP_A[14] = dz;
        m4RotAxis(fax[0], fax[1], fax[2], flexRad, TMP_R);
        if (Math.abs(splayRad) > 1e-4) {
          m4RotAxis(splayAxis[0], splayAxis[1], splayAxis[2], splayRad, TMP_R2);
          if (isTh) m4Mul(TMP_R2, TMP_R, TMP_B);
          else m4Mul(TMP_R, TMP_R2, TMP_B);
          m4Mul(TMP_A, TMP_B, TMP_R);
        } else {
          m4Mul(TMP_A, TMP_R, TMP_B);
          TMP_R.set(TMP_B);
        }
        m4Mul(G_MATS[par], TMP_R, G_MATS[bi]);
      }
    }
    st.sh3Cur[0] = sh3[0]; st.sh3Cur[1] = sh3[1]; st.sh3Cur[2] = sh3[2];
    st.el3Cur[0] = el3[0]; st.el3Cur[1] = el3[1]; st.el3Cur[2] = el3[2];
    st.wr3Cur[0] = wr3[0]; st.wr3Cur[1] = wr3[1]; st.wr3Cur[2] = wr3[2];
    // 抬臂/深屈肘时计算短袖自然回缩量（让布料顺重力略滑向肩根，配合新 75% 短袖比例更清爽）
    const slideTgt = (sstep(-0.52, 0.26, upperY[1]) * 0.24 + sstep(1.15, 2.25, bendAng) * 0.12) * sc * act;
    st.liftSlide = slideTgt;
    st._dbg = { wr3: wr3.slice(), el3: el3.slice(), upperY: upperY.slice(), foreY: foreY.slice(), palmY: palmY.slice(), twistDeg: twistRad / DEG, bendDeg: bendAng / DEG };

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
    const pz = palmZ[2];
    st.face = pz > 0.35 ? 'palm' : pz < -0.35 ? 'back' : 'side';
  }

  // ---- 主步进（每帧更新追踪 / 预设 / 3D IK / 18 骨骼蒙皮） ----
  let lastStatusSig = '';
  function stepHands(dt, timeMs) {
    const camData = parseMediaPipe3D(timeMs);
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
        if (st.lastCamXY) {
          const dsx = cd.sx - st.lastCamXY[0], dsy = cd.sy - st.lastCamXY[1];
          const dtMove = (timeMs - st.lastMoveMs) / 1000;
          if (Math.hypot(dsx, dsy) > 1e-4 && dtMove > 0.008 && dtMove < 0.25) {
            st.lastCamVel = [
              lerp(st.lastCamVel ? st.lastCamVel[0] : 0, clamp(dsx / dtMove, -2.5, 2.5), 0.55),
              lerp(st.lastCamVel ? st.lastCamVel[1] : 0, clamp(dsy / dtMove, -2.5, 2.5), 0.55),
            ];
            st.lastMoveMs = timeMs;
          } else if (dtMove >= 0.25) {
            st.lastCamVel = [0, 0];
            st.lastMoveMs = timeMs;
          }
        } else {
          st.lastCamVel = [0, 0];
          st.lastMoveMs = timeMs;
        }
        st.hasCam = true;
        st.inCamTrack = true;
        st.lastSeenMs = timeMs;
        st.lastCamXY = [cd.sx, cd.sy];
        st.targetActive = 1.0;
        st.twx = cd.wx; st.twy = cd.wy; st.twz = cd.wz;
        st.tBasis = cd.basis;
        for (const fk of FINGERS) {
          for (let j = 0; j < 4; j++) st.fTgt[fk][j] = cd.f[fk][j];
        }
      } else if (camTrackOn && (timeMs - st.lastSeenMs) < 380) {
        st.hasCam = false;
        st.inCamTrack = true;
        anyHoldLost = true;
      } else if (pr && (UI_ST.presetSide === 'both' || UI_ST.presetSide === side)) {
        if (st.inCamTrack) resetSideTrack(st);
        st.hasCam = false;
        st.inCamTrack = false;
        st.targetActive = 1.0;
        const reach = st.L1 + st.L2;
        const sideMul = side === 'R' ? 1 : -1;
        const wave = pr.waveAmp ? Math.sin(elapsed * TAU * (pr.waveHz || 2.0) + (side === 'L' ? 0.55 : 0)) : 0;
        const waveX = pr.waveAmp ? wave * reach * 0.045 * sideMul : 0;
        const waveRoll = pr.waveAmp ? wave * pr.waveAmp : 0;

        st.twx = st.sh[0] + pr.pos[0] * reach * sideMul + waveX;
        st.twy = st.sh[1] + pr.pos[1] * reach;
        st.twz = (pr.pos[2] || 0.42) * reach * 0.58;
        const baseYaw = UI_ST.faceOverride ? UI_ST.yawOffset : (pr.rot[0] + UI_ST.yawOffset);
        st.tBasis = eulerToBasis3D(baseYaw, pr.rot[1], pr.rot[2] + waveRoll, side);
        for (const fk of FINGERS) {
          const src = pr.f[fk] || [0, 0, 0, 0];
          for (let j = 0; j < 4; j++) st.fTgt[fk][j] = src[j];
        }
      } else {
        if (st.inCamTrack) resetSideTrack(st);
        st.hasCam = false;
        st.inCamTrack = false;
        st.lastCamXY = null;
        st.targetActive = 0.0;
        st.twx = st.wr[0]; st.twy = st.wr[1]; st.twz = 40;
        st.tBasis = eulerToBasis3D(0, 0, 0, side);
        for (const fk of FINGERS) for (let j = 0; j < 4; j++) st.fTgt[fk][j] = 0;
      }

      const snap = dt <= 1e-5;
      const dtSafe = Math.min(0.05, Math.max(1e-4, dt));
      const kAct = snap ? 1 : 1 - Math.exp(-dtSafe * (st.targetActive > st.active ? 10 : 6.0));
      st.active = lerp(st.active, st.targetActive, kAct);
      if (st.active < 0.002 && st.targetActive === 0) st.active = 0;

      if (st.inCamTrack) {
        // 摄像头追踪：One-Euro 速度自适应滤波（手停稳零颤抖，快速挥手零拖影）+ 四元数自适应最短弧 Slerp
        st.wx = stepEuro(st.euro.wx, st.twx, dtSafe, snap);
        st.wy = stepEuro(st.euro.wy, st.twy, dtSafe, snap);
        st.wz = stepEuro(st.euro.wz, st.twz, dtSafe, snap);
        if (snap) {
          st.basis = st.tBasis.map((v) => v.slice());
        } else {
          const qCur = basisToQuat(st.basis);
          const qTgt = basisToQuat(st.tBasis);
          const dotQ = clamp(Math.abs(qCur[0] * qTgt[0] + qCur[1] * qTgt[1] + qCur[2] * qTgt[2] + qCur[3] * qTgt[3]), 0, 1);
          const ang = 2 * Math.acos(dotQ);
          const rotRate = lerp(7.5, 22.0, sstep(0.05, 0.55, ang));
          const kRot = 1 - Math.exp(-dtSafe * rotRate);
          st.basis = quatToBasis(quatSlerp(qCur, qTgt, kRot));
        }
        for (const fk of FINGERS) {
          for (let j = 0; j < 4; j++) {
            st.fCur[fk][j] = stepEuro(st.euro.f[fk][j], st.fTgt[fk][j], dtSafe, snap);
          }
        }
      } else {
        const kPos = snap ? 1 : 1 - Math.exp(-dtSafe * 9.5);
        const kFin = snap ? 1 : 1 - Math.exp(-dtSafe * 12);
        st.wx = lerp(st.wx, st.twx, kPos);
        st.wy = lerp(st.wy, st.twy, kPos);
        st.wz = lerp(st.wz, st.twz, kPos);
        st.basis = snap ? st.tBasis.map((v) => v.slice()) : slerpBasis(st.basis, st.tBasis, kPos);
        for (const fk of FINGERS) {
          for (let j = 0; j < 4; j++) st.fCur[fk][j] = lerp(st.fCur[fk][j], st.fTgt[fk][j], kFin);
        }
      }
      st._snapFrame = snap;
      solve3DSkeleton(st);

      // 3D 短袖二阶阻尼弹簧布料物理（与头发/围巾一致的柔和惯性甩动 + 轻微呼吸律动）
      if (st.active <= 0.002 || snap || !st.prevEl3) {
        st.clothPos[0] = st.clothPos[1] = st.clothPos[2] = 0;
        st.clothVel[0] = st.clothVel[1] = st.clothVel[2] = 0;
        st.prevEl3 = st.active > 0.002 ? st.el3Cur.slice() : null;
      } else {
        const dtC = Math.min(0.05, Math.max(1e-4, dt));
        const vx = clamp((st.el3Cur[0] - st.prevEl3[0]) / dtC, -1800, 1800);
        const vy = clamp((st.el3Cur[1] - st.prevEl3[1]) / dtC, -1800, 1800);
        const vz = clamp((st.el3Cur[2] - st.prevEl3[2]) / dtC, -1800, 1800);
        st.prevEl3[0] = st.el3Cur[0]; st.prevEl3[1] = st.el3Cur[1]; st.prevEl3[2] = st.el3Cur[2];
        const maxSway = st.unitScale * 0.24;
        // 惯性目标：与手臂运动反向滞后，叠加极细微呼吸微摆
        const br = Math.sin(timeMs * 0.0021 + (side === 'L' ? 0.9 : 0)) * st.unitScale * 0.014;
        const tx = clamp(-vx * 0.026, -maxSway, maxSway);
        const ty = clamp(-vy * 0.030 + br, -maxSway, maxSway);
        const tz = clamp(-vz * 0.020, -maxSway * 0.55, maxSway * 0.55);
        const om = TAU * 3.8; // 3.8Hz 柔和棉布自振频率
        const zeta = 0.42;    // 轻微欠阻尼 -> 挥手后自然柔弹停稳
        const subN = Math.max(1, Math.ceil(dtC / (1 / 120)));
        const h = dtC / subN;
        const tgt = [tx, ty, tz];
        for (let s = 0; s < subN; s++) {
          for (let k = 0; k < 3; k++) {
            const acc = om * om * (tgt[k] - st.clothPos[k]) - 2 * zeta * om * st.clothVel[k];
            st.clothVel[k] += acc * h;
            st.clothPos[k] = clamp(st.clothPos[k] + st.clothVel[k] * h, -maxSway * 1.25, maxSway * 1.25);
          }
        }
      }
    }

    UI_ST.status = anyCam ? 'camera' : anyHoldLost ? 'hold_lost' : pr ? 'preset' : 'idle';
    const sig = UI_ST.status + ':' + (UI_ST.preset || '') + ':' + Math.round(UI_ST.yawOffset) + ':' + SIDES.map((s) => S[s].face + (S[s].active > 0.12 ? 1 : 0)).join(',');
    if (sig !== lastStatusSig) { lastStatusSig = sig; notify(); }
  }

  // 2D 原画手臂与短袖控制（静息显示 100% 原画 2D 垂手与短袖；抬起 3D 手臂时平滑淡出对应侧 2D 垂手及 2D 短袖/臂袋）
  const ARM2D_BY_LAYER = {};
  for (const side of SIDES) {
    const sc = CFG.sides[side];
    if (sc.rest2DLayer) ARM2D_BY_LAYER[sc.rest2DLayer] = side;
    if (Array.isArray(sc.rest2DLayers)) {
      for (const ln of sc.rest2DLayers) if (ln) ARM2D_BY_LAYER[ln] = side;
    }
  }
  function hasRest2DLayer(layerName) {
    return !!ARM2D_BY_LAYER[layerName];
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

  // ---- 渲染 3D 三渲二手臂、短袖与五指并合成到 2D 主画布 ----
  // 调色板：严格取自 Noy 原画 4K 肤色与 #5B3530 暖棕轮廓线
  const PAL = CFG.palette || {};
  const COL_LIT = PAL.lit || [1.000, 0.962, 0.938];
  const COL_SHD = PAL.shd || [0.972, 0.840, 0.788];
  const COL_BLUSH = PAL.blush || [0.992, 0.768, 0.715];
  const COL_NAIL = PAL.nail || [0.976, 0.836, 0.798];
  const COL_OUTLINE = PAL.outline || [0.415, 0.245, 0.218];

  const SPAL = (SL_CFG && SL_CFG.palette) || {};
  const SL_WHITE_LIT = SPAL.whiteLit || [0.992, 0.992, 0.996];
  const SL_WHITE_SHD = SPAL.whiteShd || [0.863, 0.894, 0.961];
  const SL_CUFF_LIT = SPAL.cuffLit || [0.604, 0.733, 0.929];
  const SL_CUFF_SHD = SPAL.cuffShd || [0.424, 0.565, 0.780];
  const SL_PK_LIT = SPAL.pkLit || [0.335, 0.565, 0.845];
  const SL_PK_SHD = SPAL.pkShd || [0.145, 0.310, 0.565];
  const SL_GOLD_LIT = SPAL.goldLit || [0.988, 0.816, 0.471];
  const SL_GOLD_SHD = SPAL.goldShd || [0.840, 0.595, 0.240];
  const SL_OUTLINE = SPAL.outline || [0.145, 0.215, 0.375];

  // layerPass:
  //   'back'  = 马甲后方：同深度缓冲绘制 3D 短袖（含内衬腔与立体蓝袋）+ 3D 上臂（-9.0..-3.22），马甲袖窿天然遮罩肩根
  //   'front' = 马甲前方：从短袖口外缘无缝接出 3D 手肘 + 前臂 + 五指（-3.50..+9.0）
  //   'all'   = 全手臂（含短袖）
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

    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.depthMask(true);
    gl.enable(gl.CULL_FACE);
    gl.disable(gl.BLEND); // 3D 内部按不透明实心深度排序，避免自重叠发虚！整体淡入由合成阶段控制

    const aspect = w / h;
    const vx = VIEW.cx, vy = VIEW.cy, vz = 1 / (VIEW.half * aspect), vw = 1 / VIEW.half;
    const perspK = 1 / 2550;
    const refZ = -55.0; // 与肩关节深度对齐，保证肩缝与 2D 马甲 1.000x 严丝合缝零漂移
    // 屏幕等宽描边：皮肤保持 ~1.68px 柔和暖棕，服装短袖保持 ~1.44px 细腻冷蓝灰衣线（与 Noy 2D 袖子线条 1:1 融合！）
    const pxToModel = (2 * VIEW.half) / h;
    const outlineModelW = clamp(pxToModel * 1.68, 1.8, 8.8);
    const sleeveOutlineW = clamp(pxToModel * 1.44, 1.5, 7.6);

    // 1.0) 前景 Pass 专用「3D 短袖只写深度预遮罩（Depth-Only Pre-Pass）」：
    //      将当前带重力垂坠/弹簧甩动/抬臂回缩变形后的 3D 短袖精确写入前景硬件 Z-Buffer（不写颜色），
    //      使完整未切开的 3D 手臂从空心袖口顺滑穿出时获得像素级真 3D 遮挡，彻底消除任何角度的袖口切痕或空心管伪影！
    const bindSleeveCommon = () => {
      gl.useProgram(progSleeve);
      gl.uniform4f(US.uView, vx, vy, vz, vw);
      gl.uniform1f(US.uPerspK, perspK);
      gl.uniform1f(US.uRefZ, refZ);
      gl.uniform3fv(US.uWhiteLit, SL_WHITE_LIT);
      gl.uniform3fv(US.uWhiteShd, SL_WHITE_SHD);
      gl.uniform3fv(US.uCuffLit, SL_CUFF_LIT);
      gl.uniform3fv(US.uCuffShd, SL_CUFF_SHD);
      gl.uniform3fv(US.uPkLit, SL_PK_LIT);
      gl.uniform3fv(US.uPkShd, SL_PK_SHD);
      gl.uniform3fv(US.uGoldLit, SL_GOLD_LIT);
      gl.uniform3fv(US.uGoldShd, SL_GOLD_SHD);
      gl.uniform3fv(US.uOutline, SL_OUTLINE);
    };
    const bindSleeveSide = (side, st, alpha) => {
      gl.bindVertexArray(SL_VAO[side]);
      gl.uniformMatrix4fv(US.uAnchorMat, false, st.anchorMat);
      gl.uniformMatrix4fv(US.uUpperMat, false, st.sleeveUpperMat);
      gl.uniform3fv(US.uClothSway, st.clothPos);
      gl.uniform1f(US.uGravityDrape, st.unitScale * 0.24 * st.active);
      gl.uniform1f(US.uLiftSlide, st.liftSlide);
      gl.uniform3fv(US.uSh3, st.sh3Cur);
      gl.uniform3fv(US.uEl3, st.el3Cur);
      gl.uniform3fv(US.uWr3, st.wr3Cur);
      gl.uniform2f(US.uArmRadii, st.unitScale * 0.69, st.unitScale * 0.62);
      gl.uniform1f(US.uAlpha, alpha);
    };

    if (progSleeve && layerPass === 'front') {
      bindSleeveCommon();
      gl.colorMask(false, false, false, false);
      gl.cullFace(gl.BACK);
      gl.uniform1i(US.uPass, 1);
      gl.uniform1f(US.uOutlineW, 0.0);
      for (const side of SIDES) {
        const st = S[side];
        if (st.active <= 0.01 || !SL_VAO[side]) continue;
        const alpha = sstep(0.06, 0.30, st.active);
        if (alpha <= 0.01) continue;
        bindSleeveSide(side, st, alpha);
        gl.drawElements(gl.TRIANGLES, SL_ICOUNT[side], gl.UNSIGNED_SHORT, 0);
      }
      gl.colorMask(true, true, true, true);
    }

    // 1a) 绘制 3D 手臂与五指（前景 Pass 依托上方 3D 短袖深度预遮罩，把切面深藏至袖筒内 -5.95，袖口处 100% 完整无缝！）
    gl.useProgram(prog3d);
    gl.uniform4f(U3.uView, vx, vy, vz, vw);
    gl.uniform1f(U3.uPerspK, perspK);
    gl.uniform1f(U3.uRefZ, refZ);
    gl.uniform1f(U3.uCutMinY, layerPass === 'front' ? (progSleeve ? -5.95 : -3.52) : -9.0);
    gl.uniform1f(U3.uCutMaxY, layerPass === 'back' ? (progSleeve ? -4.15 : -3.22) : 9.0);
    gl.uniform3fv(U3.uColLit, COL_LIT);
    gl.uniform3fv(U3.uColShd, COL_SHD);
    gl.uniform3fv(U3.uColBlush, COL_BLUSH);
    gl.uniform3fv(U3.uColNail, COL_NAIL);
    gl.uniform3fv(U3.uColOutline, COL_OUTLINE);

    for (const side of SIDES) {
      const st = S[side];
      if (st.active <= 0.01) continue;
      const alpha = sstep(0.06, 0.30, st.active);
      if (alpha <= 0.01) continue;

      gl.bindVertexArray(VAO[side]);
      gl.uniformMatrix4fv(U3.uBones, false, st.boneMats);
      gl.uniform1f(U3.uAlpha, alpha);

      // Pass 1: 暖棕 #5B3530 反面挤出描边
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

    // 1b) 在同一个 MSAA 深度缓冲中绘制真 3D 宽松短袖 + 中空内衬 + 立体蓝袋/织标（仅 back / all Pass！）
    //     与 3D 上臂共享硬件 Z-Buffer -> 任意 360° 角度严密包裹上臂，绝不露臂、绝不穿帮！
    if (progSleeve && layerPass !== 'front') {
      bindSleeveCommon();
      for (const side of SIDES) {
        const st = S[side];
        if (st.active <= 0.01 || !SL_VAO[side]) continue;
        const alpha = sstep(0.06, 0.30, st.active);
        if (alpha <= 0.01) continue;

        bindSleeveSide(side, st, alpha);

        // Pass 1: 深藏青 #1A2645 服装轮廓线
        gl.cullFace(gl.FRONT);
        gl.uniform1i(US.uPass, 0);
        gl.uniform1f(US.uOutlineW, sleeveOutlineW);
        gl.drawElements(gl.TRIANGLES, SL_ICOUNT[side], gl.UNSIGNED_SHORT, 0);

        // Pass 2: 白色短袖 + 天蓝袖口条纹 + 阴影内衬 + 3D 蓝袋/金扣/织标
        gl.cullFace(gl.BACK);
        gl.uniform1i(US.uPass, 1);
        gl.uniform1f(US.uOutlineW, 0.0);
        gl.drawElements(gl.TRIANGLES, SL_ICOUNT[side], gl.UNSIGNED_SHORT, 0);
      }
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
      if (!hands2d) {
        lastParsedSeq = -1;
        cachedCamOut = { R: null, L: null };
        for (const s of SIDES) {
          resetSideTrack(S[s]);
          S[s].prevEl3 = null;
          S[s].clothPos[0] = S[s].clothPos[1] = S[s].clothPos[2] = 0;
          S[s].clothVel[0] = S[s].clothVel[1] = S[s].clothVel[2] = 0;
        }
      }
    },
    snapNow: (tMs = 0) => stepHands(0, tMs),
    stepDt: (dtSec = 0.016, tMs = 0) => stepHands(dtSec, tMs),
    getDebugMetrics: (side = 'R') => {
      const st = S[side];
      if (!st) return null;
      const pt = [0, 0, 0], pf = [0, 0, 0];
      fkFingerPadR('thumb', st.fCur.thumb, 0.84, pt);
      const padDist = {};
      for (const fk of ['index', 'middle', 'ring', 'pinky']) {
        fkFingerPadR(fk, st.fCur[fk], 0.84, pf);
        padDist[fk] = Number(Math.hypot(pt[0] - pf[0], pt[1] - pf[1], pt[2] - pf[2]).toFixed(4));
      }
      const d = st._dbg || {};
      const wristBendDeg = (d.foreY && d.palmY) ? Number((Math.acos(clamp(vDot(d.foreY, d.palmY), -1, 1)) / DEG).toFixed(2)) : 0;
      const upperLiftDeg = d.upperY ? Number((Math.asin(clamp(d.upperY[1], -1, 1)) / DEG).toFixed(2)) : 0;
      const pScaleWrist = Number((1 / Math.max(0.38, 1 - (st.wr3Cur[2] - (-55)) / 2550)).toFixed(3));
      return {
        side, active: Number(st.active.toFixed(3)),
        wx: Number(st.wx.toFixed(1)), wy: Number(st.wy.toFixed(1)), wz: Number(st.wz.toFixed(1)),
        zRatio: Number(st.zRatioSmooth.toFixed(3)), pScaleWrist,
        upperLiftDeg, wristBendDeg, twistDeg: Number((d.twistDeg || 0).toFixed(1)),
        clothSway: st.clothPos.map((v) => Number(v.toFixed(1))),
        liftSlide: Number(st.liftSlide.toFixed(1)),
        padDist, fCur: JSON.parse(JSON.stringify(st.fCur)),
      };
    },
  };

  function getSleevePose(side) {
    const st = S[side];
    return st ? st.sleeve : null;
  }

  return {
    HAS_HAND_RIG: true,
    hasRest2DLayer,
    is2DArmHidden,
    get2DArmAlpha,
    getSleevePose,
    stepHands,
    drawHands3D,
    handAPI,
  };
}
