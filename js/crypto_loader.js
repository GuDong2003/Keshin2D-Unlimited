// 前端加密模型解包器：同源请求一次性短时效密钥 → Web Crypto AES-256-GCM 内存解密 → ImageBitmap 直传 WebGL 并清空缓冲
const b64ToBytes = (s) => {
  const bin = atob(s);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
};

const bytesToB64 = (arr) => {
  let s = '';
  for (let i = 0; i < arr.length; i++) s += String.fromCharCode(arr[i]);
  return btoa(s);
};

async function sha256(bytes) {
  return new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
}

function concatBytes(...parts) {
  let total = 0;
  for (const p of parts) total += p.length;
  const out = new Uint8Array(total);
  let off = 0;
  for (const p of parts) { out.set(p, off); off += p.length; }
  return out;
}

export async function fetchSecureConfig() {
  try {
    const r = await fetch('/api/config', { cache: 'no-store' });
    if (!r.ok) return null;
    const j = await r.json();
    return j && j.secure ? j : null;
  } catch (e) {
    return null;
  }
}

const CIPHER_CACHE = 'k2d-cipher-v1';

function cipherKeyPrefix(modelName) {
  return location.origin + '/__k2d_cipher__/' + encodeURIComponent(modelName) + '?v=';
}

async function readCachedCipher(modelName) {
  if (typeof caches === 'undefined') return null;
  try {
    const cache = await caches.open(CIPHER_CACHE);
    const prefix = cipherKeyPrefix(modelName);
    const keys = await cache.keys();
    for (const req of keys) {
      if (req.url.startsWith(prefix)) {
        const ver = decodeURIComponent(req.url.slice(prefix.length));
        const res = await cache.match(req);
        if (res && ver) {
          return { ver, buf: await res.arrayBuffer() };
        }
      }
    }
  } catch (e) { /* 隐私模式或禁用 Cache Storage 时静默回退 */ }
  return null;
}

async function writeCachedCipher(modelName, ver, buf) {
  if (typeof caches === 'undefined' || !ver) return;
  try {
    const cache = await caches.open(CIPHER_CACHE);
    const prefix = cipherKeyPrefix(modelName);
    const targetUrl = prefix + encodeURIComponent(ver);
    const keys = await cache.keys();
    await Promise.all(keys.filter((r) => r.url.startsWith(prefix) && r.url !== targetUrl).map((r) => cache.delete(r)));
    await cache.put(
      new Request(targetUrl),
      new Response(buf.slice(0), { headers: { 'Content-Type': 'application/octet-stream' } }),
    );
  } catch (e) { /* 忽略配额或隐私模式异常 */ }
}

async function clearCachedCipher(modelName) {
  if (typeof caches === 'undefined') return;
  try {
    const cache = await caches.open(CIPHER_CACHE);
    const prefix = cipherKeyPrefix(modelName);
    const keys = await cache.keys();
    await Promise.all(keys.filter((r) => r.url.startsWith(prefix)).map((r) => cache.delete(r)));
  } catch (e) {}
}

export async function loadEncryptedModel(modelName, onStatus, _retried = false) {
  if (!crypto || !crypto.subtle) {
    throw new Error('当前页面非安全上下文（需要 HTTPS 或 localhost），无法启用加密解包');
  }
  if (onStatus) onStatus('正在验证访问会话…');
  const cached = _retried ? null : await readCachedCipher(modelName);
  const clientNonce = new Uint8Array(16);
  crypto.getRandomValues(clientNonce);

  const sessRes = await fetch('/api/session', {
    method: 'POST',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-K2D-Client': '1' },
    body: JSON.stringify({
      model: modelName,
      clientNonce: bytesToB64(clientNonce),
      haveVer: cached ? cached.ver : '',
    }),
  });
  if (!sessRes.ok) throw new Error('会话校验失败 (' + sessRes.status + ')');
  const sess = await sessRes.json();

  let ctBuf;
  const hitCache = !!(cached && sess.ver && cached.ver === sess.ver && sess.cached);
  if (hitCache) {
    ctBuf = cached.buf;
    if (onStatus) onStatus('正在从本地密文缓存解密…');
  } else {
    if (onStatus) onStatus('正在下载加密模型包…');
    const bunRes = await fetch('/api/bundle/' + encodeURIComponent(modelName) + '?t=' + encodeURIComponent(sess.token), {
      cache: 'no-store',
    });
    if (!bunRes.ok) throw new Error('模型包获取失败 (' + bunRes.status + ')');
    ctBuf = await bunRes.arrayBuffer();
    // 异步持久化加密密文（不含密钥与明文），下次打开免重下
    if (sess.ver) writeCachedCipher(modelName, sess.ver, ctBuf);
    if (onStatus) onStatus('正在内存解密并加载贴图…');
  }

  const salt = b64ToBytes(sess.salt);
  const masked = b64ToBytes(sess.payload);
  const enc = new TextEncoder();
  const h1 = await sha256(concatBytes(clientNonce, salt, enc.encode('k2d-pad-1')));
  const h2 = await sha256(concatBytes(clientNonce, salt, enc.encode('k2d-pad-2')));
  const pad = concatBytes(h1, h2.slice(0, 12));
  const raw = new Uint8Array(masked.length);
  for (let i = 0; i < masked.length; i++) raw[i] = masked[i] ^ pad[i];

  const keyBytes = raw.slice(0, 32);
  const nonceBytes = raw.slice(32, 44);
  const cryptoKey = await crypto.subtle.importKey('raw', keyBytes, { name: 'AES-GCM' }, false, ['decrypt']);
  // 立刻清零明文密钥缓冲
  raw.fill(0);
  keyBytes.fill(0);
  pad.fill(0);

  const aadBytes = enc.encode(sess.aad);
  let plainBuf;
  try {
    plainBuf = await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: nonceBytes, additionalData: aadBytes },
      cryptoKey,
      ctBuf,
    );
  } catch (err) {
    nonceBytes.fill(0);
    // 若本地缓存密文损坏，自动清理并重新拉取一次
    if (hitCache && !_retried) {
      await clearCachedCipher(modelName);
      return loadEncryptedModel(modelName, onStatus, true);
    }
    throw err;
  }
  nonceBytes.fill(0);

  // 解析 K2DE 二进制容器
  const bytes = new Uint8Array(plainBuf);
  const dv = new DataView(plainBuf);
  const magic = String.fromCharCode(bytes[0], bytes[1], bytes[2], bytes[3]);
  if (magic !== 'K2DE') throw new Error('无效的加密模型容器');
  const ver = dv.getUint32(4, true);
  if (ver !== 1) throw new Error('不支持的容器版本: ' + ver);
  const jsonLen = dv.getUint32(8, true);
  const numAssets = dv.getUint32(12, true);
  let off = 16;

  const model = JSON.parse(new TextDecoder('utf-8').decode(bytes.subarray(off, off + jsonLen)));
  off += jsonLen;

  const MIME = { 1: 'image/webp', 2: 'image/png' };
  const imgTasks = [];
  const nameToIndex = new Map();
  for (let i = 0; i < numAssets; i++) {
    const nameLen = dv.getUint16(off, true); off += 2;
    const mimeCode = bytes[off]; off += 1;
    const dataLen = dv.getUint32(off, true); off += 4;
    const name = new TextDecoder('utf-8').decode(bytes.subarray(off, off + nameLen));
    off += nameLen;
    const slice = bytes.slice(off, off + dataLen);
    off += dataLen;
    const blob = new Blob([slice], { type: MIME[mimeCode] || 'image/webp' });
    nameToIndex.set(name, imgTasks.length);
    imgTasks.push(createImageBitmap(blob));
  }

  // 解码完成后立刻清零整块明文内存
  const bitmaps = await Promise.all(imgTasks);
  bytes.fill(0);

  for (const L of model.layers) {
    const idx = nameToIndex.get(L.src);
    if (idx === undefined) throw new Error('模型包缺少图层贴图: ' + L.src);
    L.img = bitmaps[idx];
  }
  return model;
}
