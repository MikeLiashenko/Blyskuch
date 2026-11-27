"""Illustrated art for the menu cards and the loading screens, painted from in-engine stills.

Stills: render Tools/intro/art_cine.txt with -BlyskuchCine (see make_intro.py for the command, at 2560x1440)
into Saved/Cine/<clip>/f_####.png. This script turns them into poster-style illustrations - painterly flat
colour (Kuwahara filter + soft posterisation), ink outlines (XDoG), punchy grade and paper grain - and lays some
out as a comic-panel collage. Output: RawAssets/Textures/T_Art_{Lobby,Story,Multiplayer}.png (2560x1440) and
T_Load_01..05.png (1920x1080).

    python Tools/intro/make_art.py
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CINE = os.path.join(ROOT, 'Saved', 'Cine')
OUT = os.path.join(ROOT, 'RawAssets', 'Textures')
rng = np.random.default_rng(4)

STILLS = {
    'hero': 'art_hero/f_0010.png',
    'chase': 'art_chase/f_0003.png',
    'super': 'art_super/f_0005.png',
    'field': 'art_jackcar/f_0017.png',
    'sunset': 'art_jackcar2/f_0010.png',
}


def load(key):
    return np.asarray(Image.open(os.path.join(CINE, STILLS[key])).convert('RGB'), dtype=np.float32) / 255.0


def kuwahara(img, r):
    """painterly smoothing: each pixel takes the mean of the least varied of its four quadrants"""
    L = img.mean(axis=2)
    k = r + 1
    m = np.stack([ndimage.uniform_filter(img[..., c], k, mode='reflect') for c in range(3)], axis=2)
    ml = ndimage.uniform_filter(L, k, mode='reflect')
    v = ndimage.uniform_filter(L * L, k, mode='reflect') - ml * ml
    h = r // 2
    best_v = None
    out = None
    for sy in (-h, h):
        for sx in (-h, h):
            vq = np.roll(v, (sy, sx), axis=(0, 1))
            mq = np.roll(m, (sy, sx), axis=(0, 1))
            if best_v is None:
                best_v, out = vq, mq.copy()
            else:
                sel = vq < best_v
                best_v = np.where(sel, vq, best_v)
                out[sel] = mq[sel]
    return out


def rgb_to_hsv(x):
    mx, mn = x.max(2), x.min(2)
    d = mx - mn + 1e-6
    r, g, b = x[..., 0], x[..., 1], x[..., 2]
    h = np.where(mx == r, (g - b) / d % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) / 6
    s = np.where(mx > 1e-6, (mx - mn) / (mx + 1e-6), 0)
    return np.stack([h % 1, s, mx], 2)


def hsv_to_rgb(x):
    h, s, v = x[..., 0] * 6, x[..., 1], x[..., 2]
    i = np.floor(h).astype(int) % 6
    f = h - np.floor(h)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    sel = [np.stack(c, 2) for c in ((v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q))]
    out = np.zeros_like(x)
    for k in range(6):
        out += sel[k] * (i == k)[..., None]
    return out


def stylize(img, line=1.0, levels=7, sat=1.35):
    h, w, _ = img.shape
    s = w / 2560.0
    # expose: lift the shadows a little, the engine stills are dark
    img = np.clip(img, 0, 1) ** 0.85
    pad = 16
    paint = np.pad(img, ((pad, pad), (pad, pad), (0, 0)), mode='reflect')
    paint = kuwahara(paint, max(3, int(6 * s)))
    paint = kuwahara(paint, max(2, int(3 * s)))[pad:-pad, pad:-pad]
    hsv = rgb_to_hsv(paint)
    # soft posterisation of value (cel bands) and more saturated colour
    v = hsv[..., 2]
    q = np.floor(v * levels) / levels
    frac = v * levels - np.floor(v * levels)
    hsv[..., 2] = q + (np.clip((frac - 0.4) / 0.2, 0, 1)) / levels
    hsv[..., 1] = np.clip(hsv[..., 1] * sat + 0.04, 0, 1)
    out = hsv_to_rgb(hsv)
    # ink: XDoG on luminance of the original, thickened a touch
    L = img @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    sig = 1.3 * s + 0.5
    g1 = ndimage.gaussian_filter(L, sig)
    g2 = ndimage.gaussian_filter(L, sig * 1.6)
    dog = g1 - 0.985 * g2
    ink = 1 - np.clip(-dog * 90.0, 0, 1) * line   # 1 = paper, 0 = black line
    ink = ndimage.minimum_filter(ink, size=2 if s < 0.9 else 3)
    ink = ndimage.gaussian_filter(ink, 0.6)
    out = out * ink[..., None]
    # grade: warm highlights, teal shadows, S-curve
    lum = out.mean(2, keepdims=True)
    out = out + (np.array([0.05, 0.02, -0.04]) * lum + np.array([-0.03, 0.0, 0.035]) * (1 - lum))
    out = np.clip(out, 0, 1)
    out = 0.5 + (out - 0.5) * 1.12
    out = np.clip(out, 0, 1)
    # paper grain
    grain = ndimage.gaussian_filter(rng.standard_normal((h, w)).astype(np.float32), 0.8) * 0.025
    out = np.clip(out + grain[..., None], 0, 1)
    return out


def to_img(a):
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


def cover(im, w, h, focus=(0.5, 0.5)):
    sw, sh = im.size
    sc = max(w / sw, h / sh)
    im = im.resize((int(sw * sc + 0.5), int(sh * sc + 0.5)), Image.LANCZOS)
    x = int((im.width - w) * focus[0])
    y = int((im.height - h) * focus[1])
    return im.crop((x, y, x + w, y + h))


def collage(panels, size=(2560, 1440), gutter=18, border=6):
    """comic panels: list of (image, (x0, y0, x1, y1) in 0..1, focus); slanted edges like a poster"""
    W, H = size
    canvas = Image.new('RGB', size, (245, 242, 235))
    for im, (x0, y0, x1, y1), focus in panels:
        bx0, by0, bx1, by1 = int(x0 * W) + gutter, int(y0 * H) + gutter, int(x1 * W) - gutter, int(y1 * H) - gutter
        tile = cover(im, bx1 - bx0, by1 - by0, focus)
        canvas.paste(tile, (bx0, by0))
        d = ImageDraw.Draw(canvas)
        d.rectangle((bx0, by0, bx1 - 1, by1 - 1), outline=(10, 10, 12), width=border)
    return canvas


def save(img, name, size):
    img = img if img.size == size else cover(img, *size)
    img.save(os.path.join(OUT, name + '.png'))
    print('wrote', name, img.size)


def main():
    os.makedirs(OUT, exist_ok=True)
    art = {}
    for k in STILLS:
        art[k] = to_img(stylize(load(k)))
        art[k].save(os.path.join(ROOT, 'Saved', f'art_{k}.jpg'), quality=90)
        print('painted', k)

    # menu cards (shown cropped to ~2.1:1 and slowly panned)
    save(art['sunset'], 'T_Art_Lobby', (2560, 1440))
    save(collage([
        (art['hero'], (0.0, 0.0, 0.42, 1.0), (0.5, 0.25)),
        (art['chase'], (0.42, 0.0, 1.0, 0.52), (0.5, 0.55)),
        (art['super'], (0.42, 0.52, 0.72, 1.0), (0.55, 0.5)),
        (art['sunset'], (0.72, 0.52, 1.0, 1.0), (0.45, 0.6)),
    ]), 'T_Art_Story', (2560, 1440))
    save(art['chase'], 'T_Art_Multiplayer', (2560, 1440))

    # loading screens
    for i, k in enumerate(['hero', 'chase', 'super', 'field', 'sunset']):
        save(art[k], f'T_Load_{i + 1:02d}', (1920, 1080))


if __name__ == '__main__':
    main()
