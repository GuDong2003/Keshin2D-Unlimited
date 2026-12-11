#!/usr/bin/env python3
"""Zero-dependency secure showcase server for encrypted Keshin2D models.

Features:
  - Pure Python 3 stdlib (runs on any Linux VPS or macOS without pip dependencies)
  - NEVER exposes /models/, /keys/, /bundles/, /tools/, /partsgen/, or /.git/
  - Issues per-session single-use short-TTL tokens + masked AES-GCM keys via POST /api/session
  - Enforces same-origin / Sec-Fetch-Site checks + per-IP sliding-window rate limiting
  - Supports multiple encrypted models packed via tools/pack_encrypted.py
  - Configures WebGL fullscreen auto-scrolling watermark & showcase UI flags via CLI / env
"""
import argparse
import base64
import hashlib
import hmac
import html as html_lib
import json
import os
import re
import secrets
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOWED_PREFIXES = ("/js/", "/vendor/")
ALLOWED_EXACT = ("/", "/index.html")
MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".wasm": "application/wasm",
    ".task": "application/octet-stream",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


def _sha256_short(path, length=16):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()[:length]


class AssetVersioner:
    """Computes a stable content hash over index.html + js/*.js, auto-refreshing if any file mtime changes."""
    def __init__(self, web_root):
        self.web_root = os.path.abspath(web_root)
        self.lock = threading.Lock()
        self._stamp = None
        self._ver = "1"
        self._etag_cache = {}  # path -> (mtime_ns, size, etag)

    def js_version(self):
        js_dir = os.path.join(self.web_root, "js")
        files = []
        idx = os.path.join(self.web_root, "index.html")
        if os.path.isfile(idx):
            files.append(idx)
        if os.path.isdir(js_dir):
            for fn in sorted(os.listdir(js_dir)):
                if fn.endswith((".js", ".mjs")):
                    files.append(os.path.join(js_dir, fn))
        stamp = tuple((p, os.stat(p).st_mtime_ns, os.stat(p).st_size) for p in files)
        with self.lock:
            if stamp == self._stamp:
                return self._ver
            h = hashlib.sha256()
            for p, _, _ in stamp:
                h.update(os.path.relpath(p, self.web_root).encode("utf-8"))
                with open(p, "rb") as f:
                    h.update(f.read())
            self._stamp = stamp
            self._ver = h.hexdigest()[:12]
            return self._ver

    def file_etag(self, full_path):
        st = os.stat(full_path)
        key = (st.st_mtime_ns, st.st_size)
        with self.lock:
            cached = self._etag_cache.get(full_path)
            if cached and cached[0] == key:
                return cached[1]
        etag = f'"{_sha256_short(full_path, 16)}"'
        with self.lock:
            self._etag_cache[full_path] = (key, etag)
        return etag


class SecureStore:
    def __init__(self, data_dir, args):
        self.data_dir = os.path.abspath(data_dir)
        self.bundles_dir = os.path.join(self.data_dir, "bundles")
        self.keys_dir = os.path.join(self.data_dir, "keys")
        self.args = args
        self.lock = threading.Lock()
        self.tokens = {}      # token -> (model_name, expires_at, client_ip)
        self.ip_hits = {}     # ip -> deque[timestamps]
        self.keys = {}
        self.models_list = []
        self.default_model = args.default_model or ""
        self.reload()

    def reload(self):
        self.keys.clear()
        self.models_list.clear()
        man_path = os.path.join(self.data_dir, "manifest.json")
        if os.path.isfile(man_path):
            man = json.load(open(man_path, encoding="utf-8"))
            if not self.default_model:
                self.default_model = man.get("defaultModel", "")
            for entry in man.get("models", []):
                nm = entry.get("name", "")
                kp = os.path.join(self.keys_dir, f"{nm}.key.json")
                bp = os.path.join(self.bundles_dir, f"{nm}.k2d")
                if nm and os.path.isfile(kp) and os.path.isfile(bp):
                    km = json.load(open(kp, encoding="utf-8"))
                    self.keys[nm] = {
                        "key": base64.b64decode(km["key_b64"]),
                        "nonce": base64.b64decode(km["nonce_b64"]),
                        "aad": km["aad"],
                        "bundle": bp,
                        "ver": _sha256_short(bp, 16),
                        "label": entry.get("label") or km.get("label") or nm,
                    }
                    self.models_list.append({"name": nm, "label": self.keys[nm]["label"]})
        # Also auto-discover any additional *.key.json dropped into keys/
        if os.path.isdir(self.keys_dir):
            for fn in sorted(os.listdir(self.keys_dir)):
                if not fn.endswith(".key.json"):
                    continue
                nm = fn[:-len(".key.json")]
                if nm in self.keys:
                    continue
                bp = os.path.join(self.bundles_dir, f"{nm}.k2d")
                if not os.path.isfile(bp):
                    continue
                km = json.load(open(os.path.join(self.keys_dir, fn), encoding="utf-8"))
                self.keys[nm] = {
                    "key": base64.b64decode(km["key_b64"]),
                    "nonce": base64.b64decode(km["nonce_b64"]),
                    "aad": km["aad"],
                    "bundle": bp,
                    "ver": _sha256_short(bp, 16),
                    "label": km.get("label") or nm,
                }
                self.models_list.append({"name": nm, "label": self.keys[nm]["label"]})
        if not self.default_model and self.models_list:
            self.default_model = self.models_list[0]["name"]

    def check_rate_limit(self, ip, limit=30, window=60.0):
        now = time.monotonic()
        with self.lock:
            dq = self.ip_hits.setdefault(ip, deque())
            while dq and now - dq[0] > window:
                dq.popleft()
            if len(dq) >= limit:
                return False
            dq.append(now)
            return True

    def issue_session(self, model_name, client_nonce_b64, ip, have_ver=""):
        if model_name not in self.keys:
            return None
        try:
            c_nonce = base64.b64decode(client_nonce_b64, validate=True)
            if len(c_nonce) < 12 or len(c_nonce) > 64:
                return None
        except Exception:
            return None

        entry = self.keys[model_name]
        salt = secrets.token_bytes(16)
        # Derive 44-byte one-time pad for XOR-masking key(32) + nonce(12)
        h1 = hashlib.sha256(c_nonce + salt + b"k2d-pad-1").digest()
        h2 = hashlib.sha256(c_nonce + salt + b"k2d-pad-2").digest()
        pad = h1 + h2[:12]
        raw = entry["key"] + entry["nonce"]
        masked = bytes(a ^ b for a, b in zip(raw, pad))

        cached_hit = bool(have_ver and have_ver == entry["ver"])
        token = ""
        if not cached_hit:
            token = secrets.token_hex(20)
            now = time.monotonic()
            with self.lock:
                # Prune expired tokens
                dead = [k for k, v in self.tokens.items() if v[1] < now]
                for k in dead:
                    del self.tokens[k]
                self.tokens[token] = (model_name, now + 20.0, ip)

        return {
            "token": token,
            "cached": cached_hit,
            "ver": entry["ver"],
            "salt": base64.b64encode(salt).decode("ascii"),
            "payload": base64.b64encode(masked).decode("ascii"),
            "aad": entry["aad"],
        }

    def consume_bundle_token(self, model_name, token, ip):
        now = time.monotonic()
        with self.lock:
            rec = self.tokens.pop(token, None)
        if not rec:
            return None
        rec_model, exp, rec_ip = rec
        if exp < now or rec_model != model_name:
            return None
        # Allow local/proxy IP match check cleanly
        if rec_ip != ip:
            return None
        return self.keys[model_name]["bundle"]


def make_handler(store, web_root):
    versioner = AssetVersioner(web_root)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            sys.stdout.write("[%s] %s - %s\n" % (time.strftime("%H:%M:%S"), self.client_ip(), fmt % args))
            sys.stdout.flush()

        def client_ip(self):
            cf = (self.headers.get("CF-Connecting-IP") or "").strip()
            if cf:
                return cf
            xff = (self.headers.get("X-Real-IP") or "").strip() or self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
            return xff or self.client_address[0]

        def send_json(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def send_err(self, code, msg="Forbidden"):
            body = msg.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def is_same_origin(self):
            # Reject obvious cross-site / script hotlinking
            sfs = (self.headers.get("Sec-Fetch-Site") or "").lower()
            if sfs and sfs not in ("same-origin", "none"):
                return False
            def norm_host(h):
                h = (h or "").lower().strip()
                if h.endswith(":443"):
                    h = h[:-4]
                elif h.endswith(":80"):
                    h = h[:-3]
                return h
            host = norm_host(self.headers.get("Host"))
            origin = self.headers.get("Origin") or ""
            referer = self.headers.get("Referer") or ""
            if origin:
                op = urlparse(origin)
                if norm_host(op.netloc) != host:
                    return False
            elif referer:
                rp = urlparse(referer)
                if norm_host(rp.netloc) != host:
                    return False
            else:
                # Require Origin or Referer on POST /api/session to block raw curl scrapers
                return False
            return True

        def do_HEAD(self):
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return
            self.send_response(405)
            self.end_headers()

        def do_POST(self):
            parsed = urlparse(self.path)
            if parsed.path != "/api/session":
                return self.send_err(404, "Not Found")
            if not self.is_same_origin() or self.headers.get("X-K2D-Client") != "1":
                return self.send_err(403, "Forbidden")
            ip = self.client_ip()
            if not store.check_rate_limit(ip, limit=30, window=60.0):
                return self.send_err(429, "Too Many Requests")
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 4096:
                    return self.send_err(400, "Bad Request")
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except Exception:
                return self.send_err(400, "Bad Request")

            model_name = str(data.get("model") or store.default_model)
            c_nonce = str(data.get("clientNonce") or "")
            have_ver = str(data.get("haveVer") or "").strip()
            sess = store.issue_session(model_name, c_nonce, ip, have_ver=have_ver)
            if not sess:
                return self.send_err(404, "Model unavailable")
            return self.send_json(200, sess)

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/config":
                a = store.args
                return self.send_json(200, {
                    "secure": True,
                    "defaultModel": store.default_model,
                    "models": store.models_list,
                    "showcase": bool(a.showcase),
                    "brand": a.brand or "",
                    "title": a.title or "",
                    "siteTitle": a.site_title or "",
                    "allowCamera": not a.no_camera,
                    "allowMic": not a.no_mic,
                    "watermark": {
                        "enabled": bool(a.watermark),
                        "text": a.watermark,
                        "opacity": a.wm_opacity,
                        "speed": a.wm_speed,
                    },
                })

            if path.startswith("/api/bundle/"):
                model_name = path[len("/api/bundle/"):].strip("/")
                qs = parse_qs(parsed.query)
                token = (qs.get("t") or [""])[0]
                if not token:
                    return self.send_err(403, "Missing token")
                bp = store.consume_bundle_token(model_name, token, self.client_ip())
                if not bp:
                    return self.send_err(403, "Invalid or expired token")
                with open(bp, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(data)
                return

            # Optional custom favicon / apple-touch-icon served outside web_root (keeps public repo generic)
            fav_arg = store.args.favicon or ""
            if fav_arg and path in ("/favicon.png", "/favicon.ico", "/apple-touch-icon.png"):
                fav_dir = os.path.dirname(os.path.abspath(fav_arg))
                cand = os.path.join(fav_dir, path.lstrip("/"))
                fp = cand if os.path.isfile(cand) else (os.path.abspath(fav_arg) if os.path.isfile(fav_arg) else "")
                if not fp:
                    return self.send_err(404, "Not Found")
                fext = os.path.splitext(fp)[1].lower()
                fctype = MIME_TYPES.get(fext, "image/png")
                fetag = versioner.file_etag(fp)
                fqs = parse_qs(parsed.query)
                fcc = "public, max-age=31536000, immutable" if fqs.get("v") else "public, max-age=604800"
                inm = (self.headers.get("If-None-Match") or "").strip()
                if inm and (inm == fetag or inm == "W/" + fetag):
                    self.send_response(304)
                    self.send_header("ETag", fetag)
                    self.send_header("Cache-Control", fcc)
                    self.end_headers()
                    return
                with open(fp, "rb") as f:
                    fbody = f.read()
                self.send_response(200)
                self.send_header("Content-Type", fctype)
                self.send_header("Content-Length", str(len(fbody)))
                self.send_header("ETag", fetag)
                self.send_header("Cache-Control", fcc)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(fbody)
                return

            # Static allowlist ONLY (strictly blocks /models/, /keys/, /bundles/, /tools/, /.git/, etc.)
            if path == "/":
                rel = "index.html"
            elif path in ALLOWED_EXACT or any(path.startswith(pref) for pref in ALLOWED_PREFIXES):
                rel = path.lstrip("/")
            else:
                return self.send_err(404, "Not Found")

            full = os.path.realpath(os.path.join(web_root, rel))
            if not full.startswith(os.path.realpath(web_root) + os.sep) or not os.path.isfile(full):
                return self.send_err(404, "Not Found")

            ext = os.path.splitext(full)[1].lower()
            ctype = MIME_TYPES.get(ext, "application/octet-stream")
            qs = parse_qs(parsed.query)

            if rel == "index.html":
                asset_v = versioner.js_version()
                with open(full, "rb") as f:
                    html = f.read().decode("utf-8")
                a = store.args
                boot_js = f'window.__K2D_V={json.dumps(asset_v)};'
                if a.site_title:
                    esc_t = html_lib.escape(a.site_title, quote=True)
                    html = re.sub(r'<title>.*?</title>', f'<title>{esc_t}</title>', html, count=1, flags=re.S)
                    html = re.sub(r'(<meta\s+property="og:title"\s+content=")[^"]*(")', rf'\g<1>{esc_t}\g<2>', html, count=1)
                    boot_js += f'window.__K2D_TITLE={json.dumps(a.site_title, ensure_ascii=False)};'
                if a.brand:
                    esc_b = html_lib.escape(a.brand, quote=False)
                    sub_html = f'<small id="modelname">{html_lib.escape(a.title, quote=False)}</small>' if a.title else ''
                    html = html.replace(
                        '<span class="brand">Keshin2D<small id="modelname"></small></span>',
                        f'<span class="brand">{esc_b}{sub_html}</span>',
                        1,
                    )
                if a.favicon and os.path.isfile(a.favicon):
                    fav_v = _sha256_short(a.favicon, 10)
                    icon_tags = (
                        f'<link rel="icon" type="image/png" href="/favicon.png?v={fav_v}">\n'
                        f'<link rel="apple-touch-icon" href="/apple-touch-icon.png?v={fav_v}">'
                    )
                    html = re.sub(r'<link\s+rel="icon"[^>]*>', icon_tags, html, count=1)
                inject = f'<script>{boot_js}</script>\n<script type="module">'
                html = html.replace('<script type="module">', inject, 1)
                body = html.encode("utf-8")
                etag = f'"{hashlib.sha256(body).hexdigest()[:16]}"'
                cache_ctrl = "no-cache"
            else:
                etag = versioner.file_etag(full)
                if ext in (".js", ".mjs") and qs.get("v"):
                    cache_ctrl = "public, max-age=31536000, immutable"
                elif ext in (".js", ".mjs", ".html"):
                    cache_ctrl = "no-cache"
                else:
                    cache_ctrl = "public, max-age=604800"
                body = None

            inm = (self.headers.get("If-None-Match") or "").strip()
            if inm and (inm == etag or inm == "W/" + etag):
                self.send_response(304)
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", cache_ctrl)
                self.end_headers()
                return

            if body is None:
                with open(full, "rb") as f:
                    body = f.read()

            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", cache_ctrl)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main():
    ap = argparse.ArgumentParser(description="Run secure showcase server for encrypted Keshin2D models.")
    ap.add_argument("--data", required=True, help="Directory created by tools/pack_encrypted.py (contains bundles/ and keys/)")
    ap.add_argument("--web-root", default=ROOT, help="Frontend root containing index.html, js/, vendor/")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8772)
    ap.add_argument("--default-model", default="", help="Default encrypted model name")
    ap.add_argument("--site-title", default="", help="Custom HTML <title> and og:title for the showcase site")
    ap.add_argument("--brand", default="", help="Custom top-left brand text in the control panel (replaces Keshin2D)")
    ap.add_argument("--title", default="", help="Optional small subtitle next to brand")
    ap.add_argument("--favicon", default="", help="Path to custom favicon.png (also serves sibling favicon.ico & apple-touch-icon.png)")
    ap.add_argument("--watermark", default="GuDong226", help="WebGL fullscreen scrolling watermark text (empty to disable)")
    ap.add_argument("--wm-opacity", type=float, default=0.17, help="Watermark opacity 0.05..0.5 (default 0.17)")
    ap.add_argument("--wm-speed", type=float, default=1.0, help="Watermark scroll speed multiplier (default 1.0)")
    ap.add_argument("--showcase", action="store_true", default=True, help="Hide author tuning & OBS export panels")
    ap.add_argument("--full-ui", dest="showcase", action="store_false", help="Show full UI including author panel")
    ap.add_argument("--no-camera", action="store_true", help="Hide camera mode in showcase")
    ap.add_argument("--no-mic", action="store_true", help="Hide microphone lip-sync in showcase")
    args = ap.parse_args()

    store = SecureStore(args.data, args)
    if not store.keys:
        sys.exit(f"No encrypted models found in {args.data} (run tools/pack_encrypted.py first)")

    srv = ThreadingHTTPServer((args.host, args.port), make_handler(store, os.path.abspath(args.web_root)))
    print(f"Keshin2D Secure Showcase running at http://{args.host}:{args.port}/")
    print(f"  encrypted models: {[m['name'] for m in store.models_list]} (default={store.default_model})")
    print(f"  showcase={args.showcase}, watermark={args.watermark!r} (opacity={args.wm_opacity}), /models/ BLOCKED")
    sys.stdout.flush()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
