"""Procedural key art for the Blyskuch menu cards and loading screens.

    python Tools/gen_art.py
Writes 2560x1440 PNGs into RawAssets/Textures.
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw

from imgutil import fbm, gaussian_blur, smoothstep, to_png

W, H = 2560, 1440
ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT = os.path.join(ROOT, "RawAssets", "Textures")
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)
U, V = XX / W, YY / H


# ------------------------------------------------------------------ building blocks
def sky(top, horizon, horizon_y=0.7, glow=None):
    t = np.clip(V / horizon_y, 0, 1)[..., None] ** 1.6
    img = np.array(top)[None, None] * (1 - t) + np.array(horizon)[None, None] * t
    if glow is not None:
        cx, cy, r, col = glow
        d = np.sqrt(((U - cx) * W / H) ** 2 + (V - cy) ** 2)
        img += np.array(col)[None, None] * np.exp(-(d / r) ** 2)[..., None]
    return img.astype(np.float32)


def lightning_path(rng, start, end, detail=9, jag=0.18):
    """Midpoint displacement bolt; returns list of (x, y) pixel points."""
    pts = [np.array(start, np.float32), np.array(end, np.float32)]
    disp = jag * np.linalg.norm(pts[1] - pts[0])
    for _ in range(detail):
        new = [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            mid = (a + b) / 2
            d = b - a
            n = np.array([-d[1], d[0]]) / (np.linalg.norm(d) + 1e-6)
            mid = mid + n * rng.normal(0, disp)
            new += [mid, b]
        pts = new
        disp *= 0.52
    return pts


def draw_bolt(layer_size, rng, start, end, width, branches=6, detail=9, jag=0.16):
    """Returns (core, glow_source) float masks for a branching bolt."""
    img = Image.new("F", layer_size, 0)
    dr = ImageDraw.Draw(img)

    def stroke(pts, wdt, val):
        p = [tuple(map(float, q)) for q in pts]
        dr.line(p, fill=val, width=max(1, int(wdt)), joint="curve")

    main = lightning_path(rng, start, end, detail, jag)
    stroke(main, width, 1.0)
    for _ in range(branches):
        i = rng.integers(len(main) // 8, int(len(main) * 0.8))
        p0 = main[i]
        ang = math.atan2(end[1] - start[1], end[0] - start[0]) + rng.choice([-1, 1]) * rng.uniform(0.35, 1.0)
        ln = np.linalg.norm(np.array(end) - np.array(start)) * rng.uniform(0.12, 0.35)
        p1 = p0 + np.array([math.cos(ang), math.sin(ang)]) * ln
        br = lightning_path(rng, p0, p1, detail - 2, jag * 1.2)
        stroke(br, max(1, width * 0.45), 0.7)
        if rng.random() < 0.6:
            j = rng.integers(len(br) // 3, len(br) - 1)
            ang2 = ang + rng.choice([-1, 1]) * rng.uniform(0.3, 0.9)
            p2 = br[j] + np.array([math.cos(ang2), math.sin(ang2)]) * ln * 0.4
            stroke(lightning_path(rng, br[j], p2, detail - 3, jag * 1.3), 1, 0.45)
    core = np.asarray(img)
    core = gaussian_blur(core, 0.8)
    return np.clip(core * 1.6, 0, 1)


def add_bolt(img, rng, start, end, width, color=(0.75, 0.82, 1.0), intensity=1.0, branches=6, cloud_light=None):
    core = draw_bolt((W, H), rng, start, end, width, branches)
    glow = gaussian_blur(core, 6) * 2.2 + gaussian_blur(core, 22) * 2.5 + gaussian_blur(core, 70) * 2.0
    col = np.array(color)[None, None]
    img = img + glow[..., None] * col * 0.55 * intensity
    img = img * (1 - core[..., None]) + core[..., None] * np.array([1.0, 1.0, 1.0]) * 1.4 * intensity
    return img


def storm_clouds(rng, base_y, top_density=1.0, lights=(), striation=None, tint=(0.07, 0.075, 0.1)):
    """Returns (rgb, alpha) of a dark, partially lit cloud deck covering the upper sky."""
    n1 = fbm(H, W, 3, 7, rng, 0.55)
    n2 = fbm(H, W, 9, 6, rng, 0.5)
    shape = smoothstep(base_y + 0.08, base_y - 0.12, V + (n1 - 0.5) * 0.35)
    dens = np.clip(shape * (0.55 + n2 * 0.9) * top_density, 0, 1)
    if striation is not None:
        cx, cy, sx, sy, freq = striation
        r = np.sqrt(((U - cx) / sx) ** 2 + ((V - cy) / sy) ** 2)
        bands = 0.5 + 0.5 * np.sin(r * freq + n1 * 6)
        dome = smoothstep(1.15, 0.6, r)
        dens = np.clip(dens * (0.75 + 0.45 * bands * dome) + dome * 0.25, 0, 1)
    # lighting: dark base + lightning illumination from inside the cloud
    light = np.zeros((H, W), np.float32)
    for (lx, ly, rad, strength) in lights:
        d = np.sqrt(((U - lx) * W / H) ** 2 + (V - ly) ** 2)
        light += strength * np.exp(-(d / rad) ** 1.5)
    detail = fbm(H, W, 22, 4, rng, 0.5)
    lit = light * (0.45 + 0.9 * detail) * (0.6 + 0.6 * n2)
    base = np.array(tint)[None, None] * (0.6 + 0.8 * n2[..., None])
    under = smoothstep(base_y - 0.05, base_y + 0.06, V)[..., None]  # underside darker
    rgb = base * (1 - 0.4 * under) + lit[..., None] * np.array([0.62, 0.62, 0.85])[None, None]
    return rgb, dens


def rain(img, rng, amount=0.12, angle=0.18, region=None):
    layer = Image.new("F", (W, H), 0)
    dr = ImageDraw.Draw(layer)
    count = int(W * H / 900)
    for _ in range(count):
        x, y = rng.uniform(-200, W), rng.uniform(-100, H)
        ln = rng.uniform(25, 90)
        dr.line([(x, y), (x + ln * angle, y + ln)], fill=float(rng.uniform(0.2, 1.0)), width=1)
    r = gaussian_blur(np.asarray(layer), 0.7)
    if region is not None:
        r = r * region
    return img + r[..., None] * amount * np.array([0.7, 0.75, 0.85])


def rain_shafts(rng, x_ranges, top_y, strength=0.35):
    m = np.zeros((H, W), np.float32)
    streak = fbm(H, W, 80, 2, rng, 0.5, aspect=0.04)
    for (x0, x1) in x_ranges:
        m += smoothstep(x0 - 0.03, x0 + 0.02, U + (V - top_y) * 0.08) * smoothstep(x1 + 0.03, x1 - 0.02, U + (V - top_y) * 0.08)
    m *= smoothstep(top_y - 0.02, top_y + 0.06, V) * (0.6 + 0.6 * streak)
    return np.clip(m * strength, 0, 1)


def ridge(rng, y_base, amp, cells, rough=0.55):
    xs = np.arange(W, dtype=np.float32) / W
    n = fbm(4, W, cells, 6, rng, rough)[1]
    return (y_base - (n - 0.5) * 2 * amp)


def silhouette_from_profile(profile_y):
    return soft((YY >= profile_y[None, :]).astype(np.float32), 1.0)


def soft(mask, s=1.2):
    return np.clip(gaussian_blur(mask, s), 0, 1)


def poly_mask(polys, blur=1.0):
    img = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(img)
    for p in polys:
        dr.polygon([(float(x), float(y)) for x, y in p], fill=255)
    m = np.asarray(img).astype(np.float32) / 255
    return soft(m, blur) if blur > 0 else m


def lights_layer(points, radius, color, core=1.0):
    img = np.zeros((H, W, 3), np.float32)
    for (x, y, s) in points:
        x0, x1 = int(max(0, x - radius * 4)), int(min(W, x + radius * 4))
        y0, y1 = int(max(0, y - radius * 4)), int(min(H, y + radius * 4))
        if x1 <= x0 or y1 <= y0:
            continue
        d2 = (XX[y0:y1, x0:x1] - x) ** 2 + (YY[y0:y1, x0:x1] - y) ** 2
        img[y0:y1, x0:x1] += np.exp(-d2 / (radius ** 2))[..., None] * np.array(color) * s * core
    return img


def truck_poly(x, y, s, facing=1):
    """Storm-chaser pickup with roof sensor rig, ground contact at (x, y)."""
    p = [(0, 0), (0, -26), (8, -30), (40, -32), (52, -54), (98, -56), (108, -34), (150, -32),
         (156, -22), (156, 0)]
    rig = [(58, -56), (58, -64), (66, -64), (66, -70), (74, -70), (74, -64), (98, -64), (98, -56)]
    mast = [(84, -64), (86, -96), (88, -64)]
    out = []
    for poly in (p, rig, mast):
        out.append([(x + facing * px * s, y + py * s) for px, py in poly])
    wheels = []
    for wx in (28, 128):
        cx, cy, r = x + facing * wx * s, y - 2 * s, 14 * s
        wheels.append([(cx + r * math.cos(a), cy + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 24)])
    return out + wheels


def grade(img, rng, tint_shadow=(0.05, 0.03, 0.12), tint_high=(1.0, 0.97, 1.02), vignette=0.55, grain=0.025,
          contrast=1.08):
    lum = img.mean(axis=-1, keepdims=True)
    img = img * np.array(tint_high) + np.array(tint_shadow) * (1 - np.clip(lum * 3, 0, 1))
    img = (img - 0.18) * contrast + 0.18
    d = np.sqrt(((U - 0.5) * 1.2) ** 2 + (V - 0.5) ** 2)
    img *= (1 - vignette * smoothstep(0.35, 0.95, d))[..., None]
    img = 1 - np.exp(-np.clip(img, 0, None) * 1.35)  # filmic shoulder
    img += rng.normal(0, grain, (H, W, 1)).astype(np.float32)
    return np.clip(img, 0, 1)


# ------------------------------------------------------------------ scenes
def art_story():
    """Supercell over the plains; a lone chase truck on the road."""
    rng = np.random.default_rng(7)
    img = sky((0.02, 0.025, 0.06), (0.32, 0.2, 0.32), 0.78, glow=(0.62, 0.74, 0.25, (0.5, 0.25, 0.35)))
    clouds, dens = storm_clouds(rng, 0.62, 1.0,
                                lights=[(0.63, 0.35, 0.22, 1.6), (0.3, 0.2, 0.15, 0.5), (0.85, 0.5, 0.1, 0.4)],
                                striation=(0.58, 0.42, 0.42, 0.2, 38), tint=(0.09, 0.085, 0.13))
    img = img * (1 - dens[..., None]) + clouds * dens[..., None]
    # wall cloud lowering + rain shafts
    shafts = rain_shafts(rng, [(0.2, 0.32), (0.78, 0.9)], 0.6, 0.55)
    img = img * (1 - shafts[..., None] * 0.6) + shafts[..., None] * np.array([0.22, 0.2, 0.3]) * 0.6
    img = add_bolt(img, rng, (W * 0.64, H * 0.43), (W * 0.67, H * 0.79), 4, branches=8,
                   color=(0.75, 0.7, 1.0), intensity=1.2)
    img = add_bolt(img, rng, (W * 0.25, H * 0.35), (W * 0.18, H * 0.62), 2, branches=4, intensity=0.5)
    # land: far hills, plains, road
    hills = silhouette_from_profile(ridge(rng, H * 0.79, H * 0.02, 10))
    img = img * (1 - hills[..., None]) + np.array([0.03, 0.025, 0.05]) * hills[..., None]
    ground = (V > 0.8).astype(np.float32)
    field = fbm(H, W, 30, 4, rng, 0.5, aspect=0.25)
    gcol = np.array([0.035, 0.04, 0.03])[None, None] * (0.6 + field[..., None]) + \
        np.array([0.15, 0.1, 0.2])[None, None] * smoothstep(0.95, 0.8, V)[..., None] * 0.3
    img = img * (1 - ground[..., None]) + gcol * ground[..., None]
    road = poly_mask([[(W * 0.5, H * 0.8), (W * 0.515, H * 0.8), (W * 0.82, H), (W * 0.58, H)]], 1.5)
    img = img * (1 - road[..., None]) + np.array([0.06, 0.055, 0.08]) * road[..., None]
    stripe = poly_mask([[(W * 0.507, H * 0.8), (W * 0.509, H * 0.8), (W * 0.705, H), (W * 0.695, H)]], 1)
    stripe *= (np.sin(V * 260) > 0.1)
    img += stripe[..., None] * np.array([0.25, 0.22, 0.12])
    # truck
    tm = poly_mask(truck_poly(W * 0.40, H * 0.905, 2.2), 1.0)
    img = img * (1 - tm[..., None]) + np.array([0.012, 0.012, 0.02]) * tm[..., None]
    img += lights_layer([(W * 0.40 + 150 * 2.2, H * 0.905 - 26 * 2.2, 1.0)], 14, (1.0, 0.95, 0.8), 2.5)
    beam = poly_mask([[(W * 0.40 + 155 * 2.2, H * 0.905 - 30 * 2.2), (W * 0.68, H * 0.86), (W * 0.7, H * 0.92),
                       (W * 0.40 + 155 * 2.2, H * 0.905 - 20 * 2.2)]], 12)
    img += beam[..., None] * np.array([0.35, 0.33, 0.25]) * 0.6
    img += lights_layer([(W * 0.40 + 4 * 2.2, H * 0.905 - 24 * 2.2, 1)], 8, (1, 0.1, 0.05), 1.6)
    img += lights_layer([(W * 0.40 + 86 * 2.2, H * 0.905 - 98 * 2.2, 1)], 5, (1.0, 0.6, 0.1), 2)
    img = rain(img, rng, 0.10, 0.12)
    return grade(img, rng, (0.04, 0.02, 0.1))


def art_lobby():
    """Mount Ash weather station HQ at night: radar dome, mast, approaching storm."""
    rng = np.random.default_rng(21)
    img = sky((0.015, 0.02, 0.05), (0.1, 0.18, 0.3), 0.75, glow=(0.3, 0.55, 0.3, (0.15, 0.25, 0.45)))
    clouds, dens = storm_clouds(rng, 0.52, 1.0,
                                lights=[(0.28, 0.3, 0.25, 1.4), (0.75, 0.2, 0.18, 0.6)],
                                tint=(0.06, 0.08, 0.11))
    img = img * (1 - dens[..., None]) + clouds * dens[..., None]
    img = add_bolt(img, rng, (W * 0.28, H * 0.3), (W * 0.2, H * 0.72), 4, branches=9,
                   color=(0.6, 0.8, 1.0), intensity=1.2)
    img = add_bolt(img, rng, (W * 0.3, H * 0.25), (W * 0.48, H * 0.4), 2, branches=3, intensity=0.6)
    # distant range then the summit the station sits on
    far = silhouette_from_profile(ridge(rng, H * 0.7, H * 0.05, 6))
    img = img * (1 - far[..., None] * 0.85) + np.array([0.03, 0.045, 0.07]) * far[..., None] * 0.85
    peak_x = np.arange(W) / W
    prof = H * (0.9 - 0.17 * np.exp(-((peak_x - 0.66) / 0.22) ** 2)) + (fbm(4, W, 40, 4, rng)[1] - 0.5) * 30
    hill = silhouette_from_profile(prof)
    img = img * (1 - hill[..., None]) + np.array([0.004, 0.005, 0.008]) * hill[..., None]
    # station buildings
    top = H * 0.73
    cx = W * 0.66
    polys = [
        [(cx - 260, top + 40), (cx - 260, top - 30), (cx + 40, top - 30), (cx + 40, top + 40)],
        [(cx + 40, top + 40), (cx + 40, top - 70), (cx + 210, top - 70), (cx + 210, top + 40)],
        [(cx - 120, top - 30), (cx - 118, top - 340), (cx - 110, top - 340), (cx - 108, top - 30)],  # mast
        [(cx - 160, top - 30), (cx - 114, top - 300), (cx - 114, top - 290), (cx - 150, top - 30)],
        [(cx - 70, top - 30), (cx - 114, top - 300), (cx - 114, top - 290), (cx - 80, top - 30)],
    ]
    dome = [(cx + 125 + 85 * math.cos(a), top - 70 - 85 * abs(math.sin(a))) for a in np.linspace(0, math.pi, 40)]
    polys.append(dome)
    st = poly_mask(polys, 0.8)
    img = img * (1 - st[..., None]) + np.array([0.01, 0.012, 0.018]) * st[..., None]
    # rim light on dome from the bolt
    rim = np.clip(st - np.roll(st, 3, axis=1), 0, 1) * smoothstep(top - 160, top - 70, YY) * 0
    windows = []
    for i in range(9):
        windows.append((cx - 240 + i * 30, top + 5, 1.0 if rng.random() > 0.3 else 0.3))
    for i in range(5):
        windows.append((cx + 60 + i * 30, top - 25, 1.0 if rng.random() > 0.3 else 0.3))
    img += lights_layer(windows, 6, (1.0, 0.75, 0.4), 1.4)
    img += lights_layer([(cx - 114, top - 345, 1)], 7, (1, 0.1, 0.05), 3)
    img += lights_layer([(cx - 114, top - 345, 1)], 60, (1, 0.1, 0.05), 0.25)
    img += lights_layer([(cx + 125, top - 160, 1)], 120, (0.3, 0.6, 1.0), 0.18)
    # trucks parked
    for k, x in enumerate((cx - 520, cx + 300)):
        tm = poly_mask(truck_poly(x, top + 70 + k * 30, 1.4, 1 if k else -1), 0.8)
        img = img * (1 - tm[..., None]) + np.array([0.008, 0.01, 0.015]) * tm[..., None]
    img = rain(img, rng, 0.08, 0.2)
    return grade(img, rng, (0.0, 0.008, 0.025), (0.95, 1.0, 1.06))


def art_multiplayer():
    """Bliskuch city skyline hammered by a multi-strike storm."""
    rng = np.random.default_rng(42)
    img = sky((0.03, 0.015, 0.06), (0.42, 0.2, 0.42), 0.8, glow=(0.5, 0.82, 0.45, (0.55, 0.25, 0.45)))
    clouds, dens = storm_clouds(rng, 0.58, 1.0,
                                lights=[(0.22, 0.3, 0.18, 1.0), (0.55, 0.25, 0.2, 1.3), (0.82, 0.32, 0.16, 0.9)],
                                tint=(0.1, 0.07, 0.13))
    img = img * (1 - dens[..., None]) + clouds * dens[..., None]
    for (x0, x1, w, it) in ((0.22, 0.27, 3, 0.9), (0.55, 0.53, 4, 1.2), (0.82, 0.86, 3, 0.9), (0.4, 0.36, 2, 0.5)):
        img = add_bolt(img, rng, (W * x0, H * 0.3), (W * x1, H * 0.72), w, branches=6,
                       color=(0.85, 0.65, 1.0), intensity=it)
    # skyline
    sky_mask = np.zeros((H, W), np.float32)
    win_pts = []
    polys = []
    x = 0
    base = H * 0.86
    while x < W:
        bw = rng.uniform(40, 140)
        center = math.exp(-((x / W - 0.5) / 0.22) ** 2)
        bh = rng.uniform(60, 180) + center * rng.uniform(80, 420)
        polys.append([(x, base), (x, base - bh), (x + bw, base - bh), (x + bw, base)])
        if rng.random() < 0.15:
            polys.append([(x + bw * 0.45, base - bh), (x + bw * 0.5, base - bh - rng.uniform(40, 120)),
                          (x + bw * 0.55, base - bh)])
        for wy in np.arange(base - bh + 14, base - 10, 16):
            for wx in np.arange(x + 8, x + bw - 6, 14):
                if rng.random() < 0.22:
                    win_pts.append((wx, wy, rng.uniform(0.3, 1.0)))
        x += bw + rng.uniform(-5, 12)
    sk = poly_mask(polys, 0.8)
    img = img * (1 - sk[..., None]) + np.array([0.02, 0.015, 0.03]) * sk[..., None]
    img += lights_layer(win_pts, 2.2, (1.0, 0.8, 0.5), 1.0)
    # bay water reflecting the glow
    water = (V > 0.86).astype(np.float32)
    hz = int(H * 0.86)
    wh = H - hz
    refl = np.flipud(img[hz - wh:hz])
    ripple = fbm(wh, W, 60, 3, rng, 0.5, aspect=0.1)
    img[hz:] = refl * (0.25 + 0.2 * ripple[..., None]) + np.array([0.01, 0.01, 0.025])
    # convoy of chase trucks on the waterfront road
    road_y = H * 0.885
    for i, x in enumerate((W * 0.18, W * 0.3, W * 0.62)):
        tm = poly_mask(truck_poly(x, road_y, 1.1), 0.6)
        img = img * (1 - tm[..., None]) + np.array([0.005, 0.005, 0.01]) * tm[..., None]
        img += lights_layer([(x + 155 * 1.1, road_y - 26 * 1.1, 1)], 9, (1, 0.95, 0.8), 2)
        img += lights_layer([(x + 86 * 1.1, road_y - 98 * 1.1, 1)], 4, (1.0, 0.55, 0.1), 2.5)
    img = rain(img, rng, 0.1, 0.25)
    return grade(img, rng, (0.06, 0.0, 0.1), (1.05, 0.96, 1.05))


def art_map():
    """The island map, storm-graded, with radar sweep and storm cells."""
    rng = np.random.default_rng(5)
    m = Image.open(os.path.join(ROOT, "map.png")).convert("RGB")
    side = W
    m = m.resize((side, side), Image.LANCZOS)
    off = int(side * 0.22)
    arr = np.asarray(m).astype(np.float32)[off:off + H] / 255
    lum = arr.mean(axis=-1, keepdims=True)
    # cool night grade
    img = lum * np.array([0.55, 0.75, 1.0]) * 0.75 + arr * 0.25
    img *= 0.8
    # radar storm cells
    cells = [(0.62, 0.42, 0.13), (0.42, 0.62, 0.08), (0.7, 0.68, 0.06)]
    radar = np.zeros((H, W), np.float32)
    noise = fbm(H, W, 18, 5, rng, 0.55)
    for (cx, cy, r) in cells:
        d = np.sqrt(((U - cx) * W / H) ** 2 + (V - cy) ** 2) / r
        radar += np.clip(1.2 - d - (noise - 0.5) * 0.8, 0, 1)
    radar = np.clip(radar, 0, 1.2)
    # reflectivity palette (green -> yellow -> red -> magenta)
    stops = np.array([0, 0.25, 0.5, 0.75, 1.0])
    cols = np.array([[0, 0, 0], [0.1, 0.8, 0.3], [1.0, 0.85, 0.1], [1.0, 0.25, 0.1], [0.9, 0.2, 0.9]])
    rc = np.stack([np.interp(radar, stops, cols[:, c]) for c in range(3)], axis=-1)
    a = smoothstep(0.05, 0.3, radar)[..., None] * 0.55
    img = img * (1 - a) + rc * a
    # radar rings and sweep from the weather station
    sx, sy = 0.68, 0.18
    d = np.sqrt(((U - sx) * W / H) ** 2 + (V - sy) ** 2)
    rings = (np.abs(((d * 7) % 1) - 0.5) > 0.494).astype(np.float32)
    ang = (np.arctan2(V - sy, (U - sx) * W / H) + math.pi) / (2 * math.pi)
    sweep = np.clip(1 - ((ang - 0.2) % 1) / 0.12, 0, 1) ** 2 * (d < 1.0)
    img += rings[..., None] * np.array([0.1, 0.5, 0.4]) * 0.25 * (d < 1.0)[..., None]
    img += sweep[..., None] * np.array([0.1, 0.9, 0.6]) * 0.18
    img = add_bolt(img, rng, (W * 0.6, H * 0.25), (W * 0.63, H * 0.48), 3, branches=5, intensity=0.8)
    return grade(img, rng, (0.0, 0.02, 0.06), (1.0, 1.0, 1.0), 0.6, 0.02, 1.05)


def intro_clouds():
    """Two versions of the intro sky: unlit and lightning-lit, same noise."""
    for name, lights, gain in (("T_IntroClouds_Dark", [(0.5, 0.25, 0.4, 0.15)], 0.5),
                               ("T_IntroClouds_Lit", [(0.5, 0.3, 0.35, 2.2), (0.2, 0.15, 0.25, 0.8),
                                                      (0.82, 0.22, 0.25, 0.9)], 1.0)):
        rng = np.random.default_rng(1234)  # same seed -> same clouds
        img = sky((0.0, 0.0, 0.01), (0.02, 0.02, 0.04), 1.0)
        clouds, dens = storm_clouds(rng, 0.95, 1.0, lights=lights, tint=(0.05, 0.05, 0.075))
        img = img * (1 - dens[..., None]) + clouds * dens[..., None] * gain
        img *= (1 - 0.7 * smoothstep(0.45, 1.0, V))[..., None]
        out = np.clip(1 - np.exp(-img * 1.4), 0, 1)
        to_png(out, os.path.join(OUT, name + ".png"))
        print("wrote", name)


def intro_city():
    """Night city under a storm, defocused like a camera rack-focus.

    Two versions with identical layout: Dark (between flashes) and Lit (lightning
    illuminating the cloud deck and silhouettes). The game crossfades them and
    paints sharp lightning bolts on top.
    """
    for name, lit in (("T_IntroCity_Dark", False), ("T_IntroCity_Lit", True)):
        rng = np.random.default_rng(2024)
        if lit:
            img = sky((0.10, 0.10, 0.2), (0.55, 0.45, 0.75), 0.85, glow=(0.5, 0.35, 0.4, (0.6, 0.6, 0.9)))
            lights = [(0.5, 0.3, 0.35, 2.6), (0.2, 0.2, 0.25, 1.2), (0.82, 0.25, 0.25, 1.2)]
        else:
            img = sky((0.008, 0.008, 0.02), (0.07, 0.04, 0.09), 0.85, glow=(0.5, 0.95, 0.35, (0.18, 0.08, 0.12)))
            lights = [(0.5, 0.3, 0.4, 0.12)]
        clouds, dens = storm_clouds(rng, 0.62, 1.0, lights=lights, tint=(0.05, 0.045, 0.07))
        img = img * (1 - dens[..., None]) + clouds * dens[..., None]
        # skyline (same rng sequence for both versions)
        polys, wins = [], []
        x, base = -20.0, H * 0.9
        while x < W:
            bw = rng.uniform(50, 160)
            center = math.exp(-((x / W - 0.5) / 0.28) ** 2)
            bh = rng.uniform(80, 220) + center * rng.uniform(120, 560)
            polys.append([(x, base), (x, base - bh), (x + bw, base - bh), (x + bw, base)])
            if rng.random() < 0.18:
                polys.append([(x + bw * 0.46, base - bh), (x + bw * 0.5, base - bh - rng.uniform(60, 160)),
                              (x + bw * 0.54, base - bh)])
            for wy in np.arange(base - bh + 16, base - 12, 18):
                for wx in np.arange(x + 10, x + bw - 8, 16):
                    if rng.random() < 0.25:
                        wins.append((wx, wy, rng.uniform(0.3, 1.0)))
            x += bw + rng.uniform(-6, 14)
        sk = poly_mask(polys, 0.8)
        bcol = np.array([0.06, 0.055, 0.09]) if lit else np.array([0.01, 0.008, 0.015])
        img = img * (1 - sk[..., None]) + bcol * sk[..., None]
        img[int(base):] = (np.array([0.05, 0.045, 0.07]) if lit else np.array([0.006, 0.005, 0.01]))
        warm = lights_layer(wins, 2.6, (1.0, 0.78, 0.45), 1.0)
        # street lights / traffic along the base
        street = [(rng.uniform(0, W), base + rng.uniform(5, 60), rng.uniform(0.5, 1.2)) for _ in range(140)]
        warm += lights_layer(street, 4, (1.0, 0.6, 0.25), 1.2)
        red = [(rng.uniform(0, W), base + rng.uniform(10, 70), 1) for _ in range(40)]
        warm += lights_layer(red, 4, (1.0, 0.1, 0.05), 1.0)
        img += warm * (0.6 if lit else 1.0)
        # defocus: heavy blur plus bokeh discs on the brightest lights
        img = gaussian_blur(img, 9)
        bok = Image.new("RGB", (W, H), (0, 0, 0))
        dr = ImageDraw.Draw(bok)
        for (bx, by, bs) in wins[::5] + street[::2]:
            r = rng.uniform(10, 26)
            c = int(70 * bs)
            dr.ellipse([bx - r, by - r, bx + r, by + r], fill=(c, int(c * 0.75), int(c * 0.45)))
        bok = gaussian_blur(np.asarray(bok).astype(np.float32) / 255, 2.0)
        img = img + bok * 0.55
        img = rain(img, rng, 0.07 if lit else 0.05, 0.15)
        img = grade(img, np.random.default_rng(1), (0.03, 0.01, 0.07), (1.0, 0.97, 1.04), 0.65, 0.02)
        to_png(img, os.path.join(OUT, name + ".png"))
        print("wrote", name)


def intro_sky():
    """Black storm sky, fully defocused. Dark + lightning-lit versions with the same layout,
    plus soft out-of-focus bolt sprites the game flashes in the background."""
    for name, lights, gain in (("T_IntroSky_Dark", [(0.5, 0.3, 0.45, 0.06)], 0.35),
                               ("T_IntroSky_Lit", [(0.5, 0.32, 0.38, 2.4), (0.18, 0.2, 0.25, 1.0),
                                                   (0.84, 0.24, 0.25, 1.0)], 1.0)):
        rng = np.random.default_rng(777)
        img = np.zeros((H, W, 3), np.float32)
        clouds, dens = storm_clouds(rng, 1.05, 1.0, lights=lights, tint=(0.02, 0.02, 0.03))
        img = clouds * dens[..., None] * gain
        img *= (1 - 0.85 * smoothstep(0.4, 1.0, V))[..., None]
        img = gaussian_blur(img, 14)
        img = 1 - np.exp(-np.clip(img, 0, None) * 1.3)
        img += np.random.default_rng(3).normal(0, 0.008, (H, W, 1)).astype(np.float32)
        to_png(img * np.array([0.92, 0.94, 1.05]), os.path.join(OUT, name + ".png"))
        print("wrote", name)
    bw, bh = 768, 1440
    for i in range(3):
        rng = np.random.default_rng(300 + i)
        img = Image.new("F", (bw, bh), 0)
        dr = ImageDraw.Draw(img)
        main = lightning_path(rng, (bw * rng.uniform(0.4, 0.6), 0), (bw * rng.uniform(0.3, 0.7), bh * 0.95), 9, 0.2)
        dr.line([tuple(map(float, q)) for q in main], fill=1.0, width=6, joint="curve")
        for _ in range(7):
            k = rng.integers(len(main) // 8, int(len(main) * 0.7))
            p0 = main[k]
            ang = math.pi / 2 + rng.choice([-1, 1]) * rng.uniform(0.4, 1.1)
            p1 = p0 + np.array([math.cos(ang), math.sin(ang)]) * bh * rng.uniform(0.1, 0.3)
            br = lightning_path(rng, p0, p1, 7, 0.25)
            dr.line([tuple(map(float, q)) for q in br], fill=0.6, width=3, joint="curve")
        core = np.asarray(img)
        a = gaussian_blur(core, 7) * 1.6 + gaussian_blur(core, 25) * 1.4 + gaussian_blur(core, 70) * 1.0
        a = 1 - np.exp(-a * 1.5)
        a *= smoothstep(0.0, 0.08, np.arange(bh, dtype=np.float32) / bh)[:, None]
        to_png(np.ones((bh, bw, 3)) * np.array([0.82, 0.86, 1.0]), os.path.join(OUT, f"T_BlurBolt_{i + 1}.png"), a)
        print("wrote", f"T_BlurBolt_{i + 1}")


def glow_sprite():
    s = 256
    y, x = np.mgrid[0:s, 0:s].astype(np.float32)
    d = np.sqrt((x - s / 2 + 0.5) ** 2 + (y - s / 2 + 0.5) ** 2) / (s / 2)
    a = np.clip(np.exp(-(d * 2.6) ** 2) + 0.35 * np.exp(-(d * 1.2) ** 2) * (1 - d), 0, 1)
    a *= smoothstep(1.0, 0.85, d)
    to_png(np.ones((s, s, 3)), os.path.join(OUT, "T_Glow.png"), a)
    # vertical gradient used to darken card bottoms
    g = np.linspace(0, 1, 256, dtype=np.float32)[:, None].repeat(4, axis=1) ** 1.6
    to_png(np.zeros((256, 4, 3)), os.path.join(OUT, "T_GradientDown.png"), g)
    print("wrote T_Glow, T_GradientDown")


if __name__ == "__main__":
    import sys
    os.makedirs(OUT, exist_ok=True)
    jobs = {
        "story": art_story, "lobby": art_lobby, "multiplayer": art_multiplayer, "map": art_map,
    }
    which = sys.argv[1:] or ["story", "lobby", "multiplayer", "map", "intro", "glow"]  # intro = city backdrop
    for j in which:
        if j == "intro":
            intro_sky()
        elif j == "glow":
            glow_sprite()
        else:
            name = "T_Art_" + j.capitalize()
            to_png(jobs[j](), os.path.join(OUT, name + ".png"))
            print("wrote", name)
