"""Builds the Bliskuch Island terrain from map.png + layout.py.

Outputs (RawAssets/Island):
  height.r16          4081x4081 uint16 landscape heightmap (UE format)
  height_m.npy        same in metres (float32) for other tools
  T_IslandColor.png   4096 macro colour (map with labels removed, sea tinted)
  T_IslandSplatA.png  R sand, G grass, B forest, A rock
  T_IslandSplatB.png  R snow, G urban, B field, A seabed
  masks.npz           zone / forest / water masks at 2048 for placement
  preview_*.png       debug previews
Run: python Tools/island/gen_island.py
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from imgutil import gaussian_blur, resize_f, smoothstep  # noqa: E402
import layout as L  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "RawAssets", "Island")
N = 4081                       # landscape vertices per side
SPACING = 2.0                  # metres between vertices
WORLD = (N - 1) * SPACING      # 8160 m
R = 2048                       # working resolution
PX = WORLD / L.MAP_PX          # metres per map pixel
Z_SCALE_CM = 500.0             # landscape actor Z scale -> +-1280 m range


def im2r(p):
    """map pixel -> working-grid pixel"""
    return (p[0] * R / L.MAP_PX, p[1] * R / L.MAP_PX)


def poly_mask(polys, res=R, blur=0.0):
    img = Image.new("L", (res, res), 0)
    dr = ImageDraw.Draw(img)
    for poly in polys:
        dr.polygon([(x * res / L.MAP_PX, y * res / L.MAP_PX) for x, y in poly], fill=255)
    m = np.asarray(img, np.float32) / 255
    return gaussian_blur(m, blur) if blur else m


def value_noise(res, cells, rng, octaves=6, persistence=0.5, ridged=False):
    total = np.zeros((res, res), np.float32)
    amp, norm, c = 1.0, 0.0, cells
    for _ in range(octaves):
        g = rng.random((int(c) + 3, int(c) + 3)).astype(np.float32)
        up = resize_f(g, int(res * (c + 3) / c), int(res * (c + 3) / c))[:res, :res]
        if ridged:
            up = 1 - np.abs(up * 2 - 1)
            up = up * up
        total += up * amp
        norm += amp
        amp *= persistence
        c *= 2
    return total / norm


def jfa_distance(seed_mask):
    """Euclidean distance (in pixels) to nearest True pixel, jump flooding."""
    h, w = seed_mask.shape
    ys, xs = np.mgrid[0:h, 0:w].astype(np.int32)
    sy = np.where(seed_mask, ys, -10 ** 6).astype(np.int32)
    sx = np.where(seed_mask, xs, -10 ** 6).astype(np.int32)
    best = np.where(seed_mask, 0, 1e18).astype(np.float64)
    step = 1 << int(math.ceil(math.log2(max(h, w)))) - 1
    while step >= 1:
        for dy in (-step, 0, step):
            for dx in (-step, 0, step):
                if dx == 0 and dy == 0:
                    continue
                cy = np.roll(sy, (dy, dx), axis=(0, 1))
                cx = np.roll(sx, (dy, dx), axis=(0, 1))
                d = (ys - cy).astype(np.float64) ** 2 + (xs - cx).astype(np.float64) ** 2
                better = d < best
                best = np.where(better, d, best)
                sy = np.where(better, cy, sy)
                sx = np.where(better, cx, sx)
        step //= 2
    return np.sqrt(best).astype(np.float32)


def polyline_distance(points, res):
    """Distance in pixels (at res) from every pixel to a polyline given in map px."""
    pts = [(x * res / L.MAP_PX, y * res / L.MAP_PX) for x, y in points]
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32)
    best = np.full((res, res), 1e9, np.float32)
    along = np.zeros((res, res), np.float32)
    acc = 0.0
    total = sum(math.dist(a, b) for a, b in zip(pts[:-1], pts[1:]))
    for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
        dx, dy = bx - ax, by - ay
        ln2 = dx * dx + dy * dy
        t = np.clip(((xx - ax) * dx + (yy - ay) * dy) / ln2, 0, 1)
        d = np.hypot(xx - (ax + t * dx), yy - (ay + t * dy))
        sel = d < best
        best = np.where(sel, d, best)
        along = np.where(sel, (acc + t * math.sqrt(ln2)) / total, along)
        acc += math.sqrt(ln2)
    return best, along


# ------------------------------------------------------------------------------------- stages
def load_map_clean():
    """Removes the baked-in labels by copying a nearby patch of real texture over each one."""
    m = np.asarray(Image.open(os.path.join(ROOT, "map.png")).convert("RGB")).astype(np.float32) / 255
    hole = np.zeros(m.shape[:2], bool)
    rects = []
    for cx, cy, w, h in L.LABELS:
        x0, x1 = max(0, int(cx - w / 2) - 3), int(cx + w / 2) + 3
        y0, y1 = max(0, int(cy - h / 2) - 3), int(cy + h / 2) + 3
        hole[y0:y1, x0:x1] = True
        rects.append((x0, y0, x1, y1))
    out = m.copy()
    feather = np.zeros(m.shape[:2], np.float32)
    for x0, y0, x1, y1 in rects:
        hh = y1 - y0
        best = None
        for dy in (-(hh + 4), hh + 4, -2 * (hh + 4), 2 * (hh + 4)):
            sy0, sy1 = y0 + dy, y1 + dy
            if sy0 < 0 or sy1 > m.shape[0]:
                continue
            if hole[sy0:sy1, x0:x1].mean() < 0.05:
                best = (sy0, sy1)
                break
        if best is None:
            continue
        out[y0:y1, x0:x1] = m[best[0]:best[1], x0:x1]
        feather[y0:y1, x0:x1] = 1
    # soften the seams of the copied patches
    f = gaussian_blur(feather, 2.0)
    seam = np.clip(f * (1 - f) * 4, 0, 1)
    out = out * (1 - seam[..., None]) + gaussian_blur(out, 2.0) * seam[..., None]
    return out, hole


def classify(m):
    r, g, b = m[..., 0], m[..., 1], m[..., 2]
    water = (b - r) > 0.07
    shallow = water & (g > 0.78 * b) & (g > 0.33)
    x0, y0, x1, y1 = L.LAND_BOUNDS
    region = np.zeros_like(water)
    region[y0:y1, x0:x1] = True
    land = (~water) & region
    # remove specks and keep components of reasonable size (flood fill)
    land = gaussian_blur(land.astype(np.float32), 1.2) > 0.5
    land = keep_large_components(land, 60)
    # Water not connected to the open sea (bright snow/rock misread as water) becomes land.
    ocean = flood_from_border(~land)
    land = ~ocean
    shallow = shallow & ocean
    lum = (r + g + b) / 3
    forest = land * smoothstep(0.215, 0.16, lum) * (g > r * 1.02)
    meadow = land * smoothstep(0.27, 0.33, lum) * (r > 0.9 * g) * (b < 0.72 * r)
    rocky = land & (np.abs(r - b) < 0.08) & (lum > 0.45)
    return land, shallow, forest, meadow, rocky


def flood_from_border(mask):
    h, w = mask.shape
    seen = np.zeros_like(mask)
    stack = [(y, x) for y in (0, h - 1) for x in range(w) if mask[y, x]]
    stack += [(y, x) for x in (0, w - 1) for y in range(h) if mask[y, x]]
    for y, x in stack:
        seen[y, x] = True
    while stack:
        y, x = stack.pop()
        for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                seen[ny, nx] = True
                stack.append((ny, nx))
    return seen


def keep_large_components(mask, min_area):
    h, w = mask.shape
    lab = np.zeros((h, w), np.int32)
    out = np.zeros_like(mask)
    cur = 0
    ys, xs = np.nonzero(mask)
    for y0, x0 in zip(ys, xs):
        if lab[y0, x0]:
            continue
        cur += 1
        stack = [(y0, x0)]
        lab[y0, x0] = cur
        comp = []
        while stack:
            y, x = stack.pop()
            comp.append((y, x))
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not lab[ny, nx]:
                    lab[ny, nx] = cur
                    stack.append((ny, nx))
        if len(comp) >= min_area:
            cy, cx = zip(*comp)
            out[list(cy), list(cx)] = True
    return out


def up(a, res=R):
    return resize_f(a.astype(np.float32), res, res)


def build():
    os.makedirs(OUT, exist_ok=True)
    rng = np.random.default_rng(20261116)
    m, hole = load_map_clean()
    land_px, shallow_px, forest_px, meadow_px, rocky_px = classify(m)
    print("classified; land px", land_px.sum())

    # ---- coastline at working resolution with a little fractal wobble
    landf = gaussian_blur(up(land_px), 2.0)
    wob = value_noise(R, 24, rng, 5) - 0.5
    landf = smoothstep(0.42, 0.58, landf + wob * 0.18)
    land = landf > 0.5
    shallow = gaussian_blur(up(shallow_px), 3.0) > 0.45

    px_m = WORLD / R  # metres per working pixel
    d_in = jfa_distance(~land) * px_m       # distance from water, inside land
    d_out = jfa_distance(land) * px_m       # distance from land, in water
    print("distances done")

    # ---- base land profile
    h = 1.2 + 16.0 * (1 - np.exp(-d_in / 380.0))
    hills = value_noise(R, 7, rng, 6, 0.5)
    h += (hills - 0.45) * 60.0 * smoothstep(80, 700, d_in)

    # ---- mountains
    yy, xx = np.mgrid[0:R, 0:R].astype(np.float32)
    s = R / L.MAP_PX
    ridged = value_noise(R, 10, rng, 7, 0.52, ridged=True)
    detail = value_noise(R, 40, rng, 5, 0.5)
    mount = np.zeros((R, R), np.float32)
    for kind, p, *rest in L.MOUNTAINS:
        if kind == "peak":
            (cx, cy, sig), hgt = p, rest[0]
            d2 = ((xx - cx * s) ** 2 + (yy - cy * s) ** 2) / (sig * s) ** 2
            mount = np.maximum(mount, hgt * np.exp(-d2 * 0.9) ** 0.8 * (0.82 + 0.3 * ridged))
        elif kind == "ellipse":
            (cx, cy, rx, ry, ang), hgt = p, rest[0]
            a = math.radians(ang)
            dx, dy = xx - cx * s, yy - cy * s
            u = (dx * math.cos(a) + dy * math.sin(a)) / (rx * s)
            v = (-dx * math.sin(a) + dy * math.cos(a)) / (ry * s)
            e = np.clip(1 - (u * u + v * v), 0, 1)
            mount = np.maximum(mount, hgt * smoothstep(0, 1, e) * (0.35 + 0.95 * ridged))
        elif kind == "ridge":
            pts, width, hgt = p, rest[0], rest[1]
            d, _ = polyline_distance(pts, R)
            e = np.exp(-(d / (width * s)) ** 2)
            mount = np.maximum(mount, hgt * e * (0.55 + 0.7 * ridged))
    mount *= smoothstep(60, 650, d_in)
    mount += mount * (detail - 0.5) * 0.25
    h += mount

    # ---- urban flattening
    zone_mask = poly_mask([z for _, z in L.ZONES] + [z for _, z in L.PARKS], blur=6)
    smooth_h = gaussian_blur(h, 40)
    city_h = np.clip(smooth_h, 2.0, 30.0)
    h = h * (1 - zone_mask * 0.92) + city_h * zone_mask * 0.92
    # airport: flat at 6 m
    ap = poly_mask([L.AIRPORT["apron"]], blur=3)
    rw_d, _ = polyline_distance(list(L.AIRPORT["runway"]), R)
    runway = smoothstep(L.AIRPORT["width_px"] * s * 1.6, L.AIRPORT["width_px"] * s * 0.9, rw_d)
    airport = np.maximum(ap, runway)
    h = h * (1 - airport) + 6.0 * airport
    # stadium bowl ground
    st = np.exp(-(((xx - L.STADIUM[0] * s) ** 2 + (yy - L.STADIUM[1] * s) ** 2) / (L.STADIUM[2] * s * 1.6) ** 2))

    # ---- beaches: gentle sand ramp
    beach = smoothstep(70, 15, d_in) * land
    h = h * (1 - beach) + (0.4 + d_in * 0.03) * beach

    # ---- rivers
    river_mask = np.zeros((R, R), np.float32)
    river_level = np.zeros((R, R), np.float32)
    rivers_out = []
    for name, pts, wpx in L.RIVERS:
        d, along = polyline_distance(pts, R)
        w = wpx * s
        # sample terrain along the path for a monotonic water level
        samples = []
        for t in np.linspace(0, 1, 200):
            # position along polyline
            acc = 0
            seg = [(x * s, y * s) for x, y in pts]
            total = sum(math.dist(a, b) for a, b in zip(seg[:-1], seg[1:]))
            target = t * total
            for a, b in zip(seg[:-1], seg[1:]):
                ln = math.dist(a, b)
                if acc + ln >= target:
                    f = (target - acc) / ln
                    px, py = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
                    break
                acc += ln
            else:
                px, py = seg[-1]
            samples.append(float(gaussian_h_sample(h, px, py)))
        lvl = np.minimum.accumulate(np.array(samples)) - 1.2
        lvl = np.maximum(lvl, 0.0)
        level_field = np.interp(along, np.linspace(0, 1, 200), lvl)
        bed = level_field - 3.5 * np.clip(1 - (d / w) ** 2, 0, 1) - 0.6
        bank = smoothstep(w * 3.5, w, d)
        h = np.where(d < w * 3.5, h * (1 - bank) + np.minimum(h, level_field + 1.0) * bank, h)
        h = np.where(d < w, np.minimum(h, bed), h)
        river_mask = np.maximum(river_mask, (d < w * 1.05).astype(np.float32))
        river_level = np.where(d < w * 1.05, level_field, river_level)
        rivers_out.append({"name": name, "points": pts, "width_m": wpx * PX, "levels": lvl.tolist()})

    # ---- sea floor
    deep = -(2.0 + 45.0 * (1 - np.exp(-d_out / 700.0)))
    lagoon = -(0.8 + 4.5 * (1 - np.exp(-d_out / 160.0)))
    reef = value_noise(R, 30, rng, 4) - 0.5
    shallow = shallow & (d_out < 900)
    sea = np.where(shallow, lagoon + reef * 1.5, deep + reef * 4)
    coast_blend = smoothstep(0, 25, d_out)
    sea = sea * coast_blend + (-0.6) * (1 - coast_blend)
    h = np.where(land, h, sea)
    h = gaussian_blur(h, 1.0)

    # ---- upsample to landscape res + fine detail
    H = resize_f(h, N, N).copy()
    fine_rng = np.random.default_rng(7)
    fine = value_noise(N, 400, fine_rng, 3, 0.5) - 0.5
    slope_like = resize_f(smoothstep(30, 400, gaussian_blur(h, 2)), N, N)
    H += fine * (0.25 + 2.5 * slope_like)
    np.save(os.path.join(OUT, "height_m.npy"), H.astype(np.float32))
    u16 = np.clip(np.round(H * 100.0 / Z_SCALE_CM * 128.0 + 32768), 0, 65535).astype("<u2")
    u16.tofile(os.path.join(OUT, "height.r16"))
    print("height range", H.min(), H.max())

    # ---- material masks (at 4096 from working res)
    T = 4096
    hT = resize_f(h, T, T)
    gy, gx = np.gradient(hT, WORLD / T)
    slope = np.sqrt(gx * gx + gy * gy)
    landT = resize_f(land.astype(np.float32), T, T)
    dinT = resize_f(d_in, T, T)
    zoneT = resize_f(zone_mask, T, T)
    forestT = gaussian_blur(up(forest_px, T), 2.5)
    meadowT = gaussian_blur(up(meadow_px, T), 2.5)
    rockyT = gaussian_blur(up(rocky_px, T), 3)
    airT = resize_f(airport, T, T)
    nT = value_noise(T, 60, rng, 4)

    sand = landT * smoothstep(90, 30, dinT) * (1 - zoneT * 0.5)
    snow = smoothstep(760, 900, hT + (nT - 0.5) * 120) * smoothstep(1.1, 0.5, slope)
    rock = np.clip(smoothstep(0.55, 0.9, slope) + smoothstep(550, 800, hT) * 0.6 + rockyT * smoothstep(250, 450, hT), 0, 1)
    rock *= landT
    urban = np.clip(zoneT + airT, 0, 1) * landT
    forest = forestT * (1 - urban) * (1 - rock * 0.7)
    field = meadowT * (1 - forest) * (1 - urban) * smoothstep(250, 120, hT)
    grass = np.clip(landT - sand - forest - rock - snow - urban - field, 0, 1)
    seabed = 1 - landT
    splatA = np.dstack([sand, grass, forest, rock])
    splatB = np.dstack([snow, urban, field, seabed])
    save_rgba(splatA, "T_IslandSplatA.png")
    save_rgba(splatB, "T_IslandSplatB.png")

    # ---- macro colour: cleaned map, sea recoloured from depth, 4096
    col = np.stack([resize_f(m[..., c], T, T) for c in range(3)], axis=-1)
    col = gaussian_blur(col, 1.5)
    depthT = np.clip(-hT, 0, 60)
    shallow_col = np.array([0.20, 0.72, 0.70])
    deep_col = np.array([0.03, 0.17, 0.33])
    sea_col = shallow_col * np.exp(-depthT / 6)[..., None] + deep_col * (1 - np.exp(-depthT / 6))[..., None]
    col = col * landT[..., None] + sea_col * (1 - landT[..., None])
    Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8)).save(os.path.join(OUT, "T_IslandColor.png"))

    # ---- placement masks
    np.savez_compressed(os.path.join(OUT, "masks.npz"),
                        land=land, d_in=d_in, height=h, zone=zone_mask,
                        forest=gaussian_blur(up(forest_px), 2), meadow=gaussian_blur(up(meadow_px), 2),
                        river=river_mask, river_level=river_level, airport=airport, stadium=st)
    import json
    with open(os.path.join(OUT, "rivers.json"), "w", encoding="utf-8") as f:
        json.dump({"world": WORLD, "map_px": L.MAP_PX, "rivers": rivers_out}, f, ensure_ascii=False)

    # ---- previews
    preview(h, land, os.path.join(OUT, "preview_height.png"))
    print("done")


def gaussian_h_sample(h, x, y):
    xi, yi = int(np.clip(x, 0, R - 1)), int(np.clip(y, 0, R - 1))
    y0, y1, x0, x1 = max(0, yi - 3), yi + 4, max(0, xi - 3), xi + 4
    return h[y0:y1, x0:x1].mean()


def save_rgba(a, name):
    Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, name))
    print("wrote", name)


def preview(h, land, path):
    gy, gx = np.gradient(h, WORLD / R)
    nx, ny, nz = -gx, -gy, np.ones_like(h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    shade = np.clip((nx * -0.6 + ny * -0.6 + nz * 0.55) / ln, 0, 1)
    t = np.clip(h / 1100, 0, 1)
    base = np.stack([0.25 + 0.6 * t, 0.45 + 0.35 * t, 0.2 + 0.6 * t], -1)
    seac = np.stack([0.05 + 0 * h, 0.25 + np.clip(h, -40, 0) / 200, 0.45 + np.clip(h, -40, 0) / 160], -1)
    img = np.where(land[..., None], base * (0.35 + 0.8 * shade[..., None]), seac)
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((1024, 1024)).save(path)


if __name__ == "__main__":
    build()
