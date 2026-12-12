#!/usr/bin/env python3
"""Reusable AES-256-GCM + Tile-Scramble showcase packer for ANY Keshin2D-Unlimited model.

Usage:
  python tools/pack_encrypted.py --model noy --out .agent-cache/deploy-noy \
      --scale 0.65 --tile 8 --embed-wm "GuDong226"

Outputs inside <out>/:
  bundles/<model>.k2d      Single AES-256-GCM encrypted binary bundle (no PNG/JSON exposed!)
  keys/<model>.key.json    Server-side private key metadata (NEVER put in public static webroot!)
  manifest.json            Multi-model index for tools/serve_secure.py
"""
import argparse
import base64
import io
import json
import math
import os
import secrets
import struct
import sys

import numpy as np
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAGIC = b"K2DE"
VERSION = 1


def load_font(size):
    cands = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for p in cands:
        if os.path.isfile(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def embed_subtle_watermark(im, text, strength=1.0):
    """Bake a luminance-adaptive micro-forensic watermark strictly inside opaque interior pixels.

    Uses tiny luminance-proportional RGB perturbation (~2-3.5 / 255, damped on dark cloth) so the
    baked mark stays virtually invisible to the naked eye (especially on dark fabrics where white
    overlays stand out), while remaining recoverable under forensic contrast amplification.
    """
    arr = np.array(im.convert("RGBA"), dtype=np.float32)
    h, w = arr.shape[:2]
    opaque = arr[..., 3] > 210
    if opaque.sum() < 12000 or strength <= 0:
        return im

    # Draw rotated stamp mask on slightly larger grayscale canvas then crop center
    diag = int(math.hypot(w, h)) + 64
    big = Image.new("L", (diag, diag), 0)
    dr = ImageDraw.Draw(big)
    font = load_font(max(18, min(32, w // 18)))
    step_x = max(210, w // 3)
    step_y = max(150, h // 4)
    for row, y in enumerate(range(30, diag, step_y)):
        x_off = (step_x // 2) if (row % 2 == 1) else 0
        for x in range(-step_x + x_off, diag, step_x):
            dr.text((x, y), text, fill=255, font=font)
    big = big.rotate(24, resample=Image.Resampling.BICUBIC, expand=False)
    ox = (diag - w) // 2
    oy = (diag - h) // 2
    mask = (np.array(big.crop((ox, oy, ox + w, oy + h)), dtype=np.float32) / 255.0) * opaque.astype(np.float32)

    # Luminance-adaptive micro-perturbation:
    # - Dark regions (lum < 110): gentle +1.6..+3.2 lift (damped so dark navy cloth never shows glowing text!)
    # - Light regions (lum >= 110): gentle -2.2..-3.6 dip (subtle on white hair/shirt/skin)
    lum = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
    dark_delta = (1.5 + 0.016 * np.clip(lum, 0.0, 110.0)) * strength
    light_delta = -(2.2 + 0.010 * np.clip(lum - 110.0, 0.0, 145.0)) * strength
    # Smooth transition across mid-tones (lum 95..125)
    t_mid = np.clip((lum - 95.0) / 30.0, 0.0, 1.0)
    delta = dark_delta * (1.0 - t_mid) + light_delta * t_mid
    arr[..., :3] = np.clip(arr[..., :3] + (delta * mask)[..., None], 0.0, 255.0)
    return Image.fromarray(np.round(arr).astype(np.uint8), "RGBA")


def tile_scramble(im, grid=8, pad=2, rng=None):
    """Scramble an RGBA image into gx x gy tiles with 2px edge-extruded gutters (zero WebGL seams)."""
    if rng is None:
        rng = secrets.SystemRandom()
    arr = np.array(im.convert("RGBA"), dtype=np.uint8)
    oh, ow = arr.shape[:2]
    gx = min(max(2, int(grid)), 8)
    gy = min(max(2, int(grid)), 8)
    tw = int(math.ceil(ow / float(gx)))
    th = int(math.ceil(oh / float(gy)))
    pw, ph = gx * tw, gy * th

    padded = np.zeros((ph, pw, 4), dtype=np.uint8)
    padded[:oh, :ow] = arr

    n_tiles = gx * gy
    perm = list(range(n_tiles))
    rng.shuffle(perm)

    cw, ch = tw + 2 * pad, th + 2 * pad
    packed = np.zeros((gy * ch, gx * cw, 4), dtype=np.uint8)

    for orig_idx in range(n_tiles):
        oy, ox = divmod(orig_idx, gx)
        tile = padded[oy * th:(oy + 1) * th, ox * tw:(ox + 1) * tw]
        # Edge-extrude 2px gutter so bilinear filtering inside a tile NEVER reads neighboring tiles
        tile_pad = np.pad(tile, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
        slot = perm[orig_idx]
        sy, sx = divmod(slot, gx)
        packed[sy * ch:(sy + 1) * ch, sx * cw:(sx + 1) * cw] = tile_pad

    meta = {
        "gx": gx, "gy": gy,
        "tw": tw, "th": th,
        "pad": pad, "cw": cw, "ch": ch,
        "ow": ow, "oh": oh,
        "map": perm,
    }
    return Image.fromarray(packed, "RGBA"), meta


def encode_image(im, fmt="webp", quality=94, lossless=False):
    buf = io.BytesIO()
    if fmt == "webp":
        if lossless:
            im.save(buf, format="WEBP", lossless=True, quality=100, method=5, exact=True)
        else:
            im.save(buf, format="WEBP", quality=quality, method=5, exact=True)
        return 1, buf.getvalue()
    im.save(buf, format="PNG", optimize=True)
    return 2, buf.getvalue()


def pack_model(model_name, out_dir, scale=0.65, tile=8, min_scramble=256,
               embed_wm="", embed_wm_strength=1.0, label="", webp_quality=94, fmt="webp"):
    model_dir = os.path.join(ROOT, "models", model_name)
    model_json_path = os.path.join(model_dir, "model.json")
    if not os.path.isfile(model_json_path):
        sys.exit(f"Model not found: {model_json_path}")

    model = json.load(open(model_json_path, encoding="utf-8"))
    parts_dir = os.path.join(model_dir, "parts")
    rng = secrets.SystemRandom()

    embed_skip_paths = ("頭/顔", "表情差分")
    assets = []
    scrambled_count = 0
    raw_bytes_in = 0
    packed_img_bytes = 0

    crisp_detail_paths = ("頭/顔/口", "頭/顔/鼻", "頭/顔/眉毛")
    for L in model.get("layers", []):
        src = L["src"]
        fp = os.path.join(parts_dir, src)
        raw_bytes_in += os.path.getsize(fp)
        im = Image.open(fp).convert("RGBA")
        path = L.get("path", "")
        is_crisp_detail = path.startswith(crisp_detail_paths) or (max(im.width, im.height) < 256 and path.startswith("頭/顔"))
        # Preserve 1.0x crisp resolution + lossless encoding on small facial lineart (mouths/nose/brows)
        # while downscaling large body/hair layers cleanly (model-space L.x/y/w/h remain intact!).
        if 0.1 < scale < 0.999 and not is_crisp_detail:
            nw = max(4, int(round(im.width * scale)))
            nh = max(4, int(round(im.height * scale)))
            im = im.resize((nw, nh), Image.Resampling.LANCZOS)

        # Optional ultra-subtle baked watermark on large non-face layers (body/clothes/hair/tail)
        if embed_wm and embed_wm_strength > 0 and im.width >= 420 and im.height >= 420 and not path.startswith(embed_skip_paths):
            im = embed_subtle_watermark(im, embed_wm, strength=embed_wm_strength)

        # Tile-scramble large body/head/hair/clothes/ear layers; keep tiny eyes/mouths unscrambled
        if tile >= 2 and im.width >= min_scramble and im.height >= min_scramble and not is_crisp_detail:
            im, sc_meta = tile_scramble(im, grid=tile, pad=2, rng=rng)
            L["_sc"] = sc_meta
            scrambled_count += 1
        else:
            L.pop("_sc", None)

        mime_code, blob = encode_image(im, fmt=fmt, quality=webp_quality, lossless=is_crisp_detail)
        packed_img_bytes += len(blob)
        assets.append((src, mime_code, blob))

    # Build plaintext K2DE binary container
    json_bytes = json.dumps(model, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    out_buf = bytearray()
    out_buf += MAGIC
    out_buf += struct.pack("<III", VERSION, len(json_bytes), len(assets))
    out_buf += json_bytes
    for src, mime_code, blob in assets:
        nb = src.encode("utf-8")
        out_buf += struct.pack("<HBI", len(nb), mime_code, len(blob))
        out_buf += nb
        out_buf += blob

    # Encrypt with fresh random 256-bit AES-GCM key + 96-bit nonce
    key = secrets.token_bytes(32)
    nonce = secrets.token_bytes(12)
    aad = f"K2DE-v{VERSION}:{model_name}".encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, bytes(out_buf), aad)

    bundles_dir = os.path.join(out_dir, "bundles")
    keys_dir = os.path.join(out_dir, "keys")
    os.makedirs(bundles_dir, exist_ok=True)
    os.makedirs(keys_dir, exist_ok=True)

    bundle_path = os.path.join(bundles_dir, f"{model_name}.k2d")
    key_path = os.path.join(keys_dir, f"{model_name}.key.json")
    with open(bundle_path, "wb") as f:
        f.write(ct)

    key_meta = {
        "model": model_name,
        "label": label or model_name,
        "key_b64": base64.b64encode(key).decode("ascii"),
        "nonce_b64": base64.b64encode(nonce).decode("ascii"),
        "aad": aad.decode("utf-8"),
        "scale": scale,
        "tile": tile,
        "layers": len(assets),
        "scrambled_layers": scrambled_count,
        "bundle_bytes": len(ct),
    }
    with open(key_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(key_meta, f, ensure_ascii=False, indent=2)

    # Update manifest.json (supports packing multiple models into the same deployment dir!)
    man_path = os.path.join(out_dir, "manifest.json")
    man = json.load(open(man_path, encoding="utf-8")) if os.path.isfile(man_path) else {"defaultModel": model_name, "models": []}
    man["models"] = [m for m in man.get("models", []) if m.get("name") != model_name]
    man["models"].append({"name": model_name, "label": label or model_name})
    if not man.get("defaultModel"):
        man["defaultModel"] = model_name
    with open(man_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(man, f, ensure_ascii=False, indent=2)

    print(
        f"PACKED [{model_name}] -> {bundle_path}\n"
        f"  raw PNGs: {raw_bytes_in / 1048576:.2f} MB -> encrypted .k2d: {len(ct) / 1048576:.2f} MB\n"
        f"  layers: {len(assets)} (tile-scrambled: {scrambled_count} at {tile}x{tile}+2px gutter, scale={scale})\n"
        f"  private key saved to: {key_path} (keep strictly server-side!)"
    )


def main():
    ap = argparse.ArgumentParser(description="Encrypt and tile-scramble any Keshin2D model for secure web showcase.")
    ap.add_argument("--model", required=True, help="Model directory name under models/ (e.g. noy)")
    ap.add_argument("--out", required=True, help="Output directory for bundles/ and keys/")
    ap.add_argument("--scale", type=float, default=0.65, help="Showcase downscale ratio (default 0.65)")
    ap.add_argument("--tile", type=int, default=8, help="Tile scramble grid NxN for large layers (0=off, default 8)")
    ap.add_argument("--min-scramble", type=int, default=256, help="Min scaled width & height to tile-scramble (default 256)")
    ap.add_argument("--embed-wm", default="", help="Optional ultra-subtle baked texture watermark text")
    ap.add_argument("--embed-wm-strength", type=float, default=1.0, help="Baked forensic watermark strength multiplier (default 1.0 = ultra-subtle ~2-3/255)")
    ap.add_argument("--label", default="", help="Display name for model")
    ap.add_argument("--quality", type=int, default=94, help="WebP quality (default 94)")
    ap.add_argument("--format", choices=["webp", "png"], default="webp")
    args = ap.parse_args()
    pack_model(
        model_name=args.model,
        out_dir=os.path.abspath(args.out),
        scale=args.scale,
        tile=args.tile,
        min_scramble=args.min_scramble,
        embed_wm=args.embed_wm,
        embed_wm_strength=args.embed_wm_strength,
        label=args.label,
        webp_quality=args.quality,
        fmt=args.format,
    )


if __name__ == "__main__":
    main()
