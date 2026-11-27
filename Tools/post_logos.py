"""Adds bloom / colour grading to the Blender logo renders.

    python Tools/post_logos.py
Reads RawAssets/Render/*_raw.png, writes RawAssets/Textures/T_XColliderLogo.png and T_BlyskuchLogo.png
"""
import os
import numpy as np
from PIL import Image

from imgutil import gaussian_blur

ROOT = os.path.join(os.path.dirname(__file__), "..", "RawAssets")


def load(name):
    im = np.asarray(Image.open(os.path.join(ROOT, "Render", name)).convert("RGBA")).astype(np.float32) / 255
    return im[..., :3] * im[..., 3:4], im[..., 3]  # premultiplied


def blur(arr, r):
    return gaussian_blur(arr, r)


def saturate(rgb, amount):
    lum = rgb.mean(axis=-1, keepdims=True)
    return np.clip(lum + (rgb - lum) * amount, 0, None)


def bloom(rgb, alpha, mask, tint, strength):
    src = rgb * mask[..., None]
    g = blur(src, 6) * 0.9 + blur(src, 18) * 0.7 + blur(src, 48) * 0.6 + blur(src, 110) * 0.35
    g = g * np.array(tint)[None, None, :] * strength
    out = rgb + g
    a = np.clip(np.maximum(alpha, g.max(axis=-1)), 0, 1)
    return out, a


def save(rgb, a, name):
    rgb = np.clip(rgb, 0, None)
    # soft clip highlights instead of hard clipping
    rgb = 1 - np.exp(-rgb * 1.25)
    a = np.clip(a, 0, 1)
    straight = np.where(a[..., None] > 1e-4, rgb / np.maximum(a[..., None], 1e-4), 0)
    out = np.dstack([np.clip(straight, 0, 1), a])
    os.makedirs(os.path.join(ROOT, "Textures"), exist_ok=True)
    Image.fromarray((out * 255).astype(np.uint8)).save(os.path.join(ROOT, "Textures", name))
    print("wrote", name)


def chrome_sheen(rgb, alpha, top, bottom, protect=None):
    """Vertical chrome gradient over a text band (rows top..bottom)."""
    h = rgb.shape[0]
    y = np.arange(h, dtype=np.float32)
    t = np.clip((y - top) / max(bottom - top, 1), 0, 1)
    f = np.interp(t, [0, 0.42, 0.5, 0.53, 0.75, 1.0], [1.45, 1.05, 1.15, 0.55, 0.8, 1.05])
    inside = ((y >= top) & (y <= bottom)).astype(np.float32)
    f = 1 + (f - 1) * inside
    f = f[:, None, None]
    if protect is not None:
        f = 1 + (f - 1) * (1 - protect[..., None])
    return rgb * f


def xcollider():
    rgb, a = load("xcollider_raw.png")
    lum = rgb.max(axis=-1)
    sat = rgb.max(axis=-1) - rgb.min(axis=-1)
    # emissive bits: very bright or noticeably blue
    mask = np.clip((lum - 0.72) * 4, 0, 1) + np.clip((rgb[..., 2] - rgb[..., 0] - 0.12) * 3, 0, 1)
    mask = np.clip(mask, 0, 1)
    rgb = saturate(rgb, 1.35)
    # push the glowing X letter and inner ring to an electric cyan
    cyan = np.array([0.25, 0.75, 1.0])
    rgb = rgb * (1 - 0.45 * mask[..., None]) + cyan * lum[..., None] * 0.45 * mask[..., None]
    h = rgb.shape[0]
    rgb = chrome_sheen(rgb, a, int(h * 0.60), int(h * 0.73), protect=mask)
    rgb, a = bloom(rgb, a, mask, (0.35, 0.75, 1.0), 0.9)
    save(rgb, a, "T_XColliderLogo.png")


def blyskuch():
    rgb, a = load("blyskuch_raw.png")
    yellowness = np.clip((rgb[..., 0] + rgb[..., 1]) * 0.5 - rgb[..., 2] - 0.05, 0, 1) * 5
    yellowness = np.clip(yellowness, 0, 1)
    blue_line = np.clip((rgb[..., 2] - rgb[..., 0] - 0.05) * 6, 0, 1) * (rgb.max(axis=-1) > 0.6)
    volt = np.array([1.0, 0.78, 0.15])
    lum = rgb.max(axis=-1)
    rgb = rgb * (1 - yellowness[..., None]) + volt * (0.4 + lum[..., None] * 0.8) * yellowness[..., None]
    h = rgb.shape[0]
    rgb = chrome_sheen(rgb, a, int(h * 0.375), int(h * 0.61), protect=np.clip(yellowness + blue_line, 0, 1))
    rgb, a = bloom(rgb, a, yellowness, (1.0, 0.75, 0.25), 1.0)
    rgb, a = bloom(rgb, a, blue_line, (0.3, 0.7, 1.0), 0.8)
    save(rgb, a, "T_BlyskuchLogo.png")


if __name__ == "__main__":
    xcollider()
    blyskuch()
