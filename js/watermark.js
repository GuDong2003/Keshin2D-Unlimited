// WebGL2 全屏自动滚动水印（直接合成到角色渲染帧，DOM 中无节点，F12 无法删除）
export function setupWatermark(env) {
  const { gl, mainProg, cfg } = env;
  if (!cfg || !cfg.enabled) return null;

  const text = String(cfg.text || 'GuDong226').trim() || 'GuDong226';
  const opacity = typeof cfg.opacity === 'number' ? Math.max(0.02, Math.min(0.6, cfg.opacity)) : 0.16;
  const speed = typeof cfg.speed === 'number' ? cfg.speed : 1.0;

  // 在离屏 Canvas 生成无缝斜向错位排布的高清水印贴图（双色描边+柔白填充，深浅背景与白发深衣皆清晰）
  const TILE = 512;
  const cv = document.createElement('canvas');
  cv.width = TILE;
  cv.height = TILE;
  const ctx = cv.getContext('2d');
  ctx.clearRect(0, 0, TILE, TILE);
  ctx.font = '600 28px -apple-system, "PingFang SC", "Segoe UI", "Inter", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';

  const drawStamp = (cx, cy) => {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(-24 * Math.PI / 180);
    // 柔暗描边保证在纯白头发/浅背景清晰可辨
    ctx.lineJoin = 'round';
    ctx.lineWidth = 3.2;
    ctx.strokeStyle = 'rgba(20, 28, 46, 0.44)';
    ctx.strokeText(text, 0, 0);
    // 干净柔白填充保证在深蓝衣服/暗背景同样自然
    ctx.fillStyle = 'rgba(255, 255, 255, 0.92)';
    ctx.fillText(text, 0, 0);
    ctx.restore();
  };

  // 错位砖格平铺（2x2 交错 + 跨边界补全保证 gl.REPEAT 100% 无缝）
  const pts = [
    [TILE * 0.25, TILE * 0.25],
    [TILE * 0.75, TILE * 0.25],
    [TILE * 0.0, TILE * 0.75],
    [TILE * 0.5, TILE * 0.75],
    [TILE * 1.0, TILE * 0.75],
  ];
  for (const [x, y] of pts) drawStamp(x, y);

  const tex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, cv);
  gl.generateMipmap(gl.TEXTURE_2D);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
  // 立刻清空离屏画布
  ctx.clearRect(0, 0, TILE, TILE);
  cv.width = cv.height = 1;

  const sh = (type, src) => {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    return s;
  };

  const prog = gl.createProgram();
  gl.attachShader(prog, sh(gl.VERTEX_SHADER, `#version 300 es
    in vec2 aPos;
    out vec2 vScr;
    void main() {
      vScr = aPos * 0.5 + 0.5;
      gl_Position = vec4(aPos, 0.0, 1.0);
    }`));
  gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, `#version 300 es
    precision highp float;
    in vec2 vScr;
    out vec4 o;
    uniform sampler2D uTex;
    uniform vec2 uScale;
    uniform vec2 uScroll;
    uniform float uAlpha;
    void main() {
      vec2 uv = vec2(vScr.x, 1.0 - vScr.y) * uScale + uScroll;
      vec4 c = texture(uTex, uv);
      o = c * uAlpha;
    }`));
  gl.bindAttribLocation(prog, 0, 'aPos');
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));

  const uTex = gl.getUniformLocation(prog, 'uTex');
  const uScale = gl.getUniformLocation(prog, 'uScale');
  const uScroll = gl.getUniformLocation(prog, 'uScroll');
  const uAlpha = gl.getUniformLocation(prog, 'uAlpha');

  const vao = gl.createVertexArray();
  gl.bindVertexArray(vao);
  const vb = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, vb);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  gl.bindVertexArray(null);

  return {
    draw(timeMs, width, height) {
      const t = (timeMs || 0) * 0.001;
      const dpr = Math.min(devicePixelRatio || 1, 2);
      const tileCss = 440.0 * dpr;
      const sx = width / tileCss;
      const sy = height / tileCss;
      // 平滑斜向自动滚动 + 极轻非周期相位偏移与微呼吸（防固定蒙版批量去水印，观感优雅不眩晕）
      const scrollX = -0.075 * t * speed + 0.006 * Math.sin(t * 0.41);
      const scrollY = -0.036 * t * speed + 0.004 * Math.cos(t * 0.29);
      const alpha = opacity * (0.91 + 0.09 * Math.sin(t * 0.63));

      gl.useProgram(prog);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.uniform1i(uTex, 0);
      gl.uniform2f(uScale, sx, sy);
      gl.uniform2f(uScroll, scrollX, scrollY);
      gl.uniform1f(uAlpha, alpha);
      gl.bindVertexArray(vao);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.bindVertexArray(null);
      gl.useProgram(mainProg);
    },
  };
}
