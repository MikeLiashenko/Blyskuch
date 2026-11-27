"""Stage 1 of the 64 km world: natural terrain (no roads/cities yet).

  python Tools/world/gen_terrain.py [--res 2048] [--iters 220]

Pipeline: coastline (noise-warped polygon) -> uplift field -> stream-power erosion (ranges + valleys)
-> 4096 grid: ridged detail, particle erosion, talus -> mesas, canyon, alpine valley, lake, rivers,
sea floor, atolls, lagoons.  Output RawAssets/World/terrain4k.npy (metres) + masks4k.npz + previews.
"""
import argparse
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import erosion as E  # noqa: E402
import layout as L  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "RawAssets", "World")
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


# ------------------------------------------------------------------------------------ helpers
def km2px(p, res):
    return ((p[0] + L.HALF) / L.WORLD_KM * res, (p[1] + L.HALF) / L.WORLD_KM * res)


def poly_mask(poly, res):
    img = Image.new("L", (res, res), 0)
    ImageDraw.Draw(img).polygon([km2px(p, res) for p in poly], fill=255)
    return np.asarray(img) > 127


def ellipse_mask(cx, cy, rx, ry, rot, res, grid=None):
    X, Y = grid if grid is not None else coords(res)
    a = math.radians(rot)
    dx, dy = X - cx, Y - cy
    u = dx * math.cos(a) + dy * math.sin(a)
    v = -dx * math.sin(a) + dy * math.cos(a)
    return (u / rx) ** 2 + (v / ry) ** 2


_coords = {}


def coords(res):
    if res not in _coords:
        c = (np.arange(res, dtype=np.float32) + 0.5) / res * L.WORLD_KM - L.HALF
        _coords[res] = np.meshgrid(c, c)
    return _coords[res]


def signed_dist_km(mask):
    """Positive inside mask, km."""
    res = mask.shape[0]
    px = L.WORLD_KM / res
    return (ndi.distance_transform_edt(mask) - ndi.distance_transform_edt(~mask)).astype(np.float32) * px


def polyline_dist_km(pts, res, grid=None):
    """Distance (km) to a polyline and normalised position along it, via an EDT of densely
    rasterised samples (fast for long, detailed polylines)."""
    if grid is not None or len(pts) <= 12:
        return _polyline_dist_exact(pts, res, grid)
    px = L.WORLD_KM / res
    P = np.array(pts, np.float64)
    seg = np.hypot(*np.diff(P, axis=0).T)
    cum = np.concatenate([[0], np.cumsum(seg)])
    n = int(cum[-1] / (px * 0.5)) + 2
    s = np.linspace(0, cum[-1], n)
    x = np.interp(s, cum, P[:, 0])
    y = np.interp(s, cum, P[:, 1])
    ix = np.clip(((x + L.HALF) / px).astype(int), 0, res - 1)
    iy = np.clip(((y + L.HALF) / px).astype(int), 0, res - 1)
    seed = np.ones((res, res), bool)
    seed[iy, ix] = False
    amap = np.zeros((res, res), np.float32)
    amap[iy, ix] = s / cum[-1]
    d, (ny, nx) = ndi.distance_transform_edt(seed, return_indices=True)
    return (d * px).astype(np.float32), amap[ny, nx]


def _polyline_dist_exact(pts, res, grid=None):
    X, Y = grid if grid is not None else coords(res)
    best = np.full(X.shape, 1e9, np.float32)
    along = np.zeros(X.shape, np.float32)
    total = sum(math.dist(a, b) for a, b in zip(pts[:-1], pts[1:]))
    acc = 0.0
    for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
        dx, dy = bx - ax, by - ay
        ln2 = dx * dx + dy * dy
        t = np.clip(((X - ax) * dx + (Y - ay) * dy) / ln2, 0, 1)
        d = np.hypot(X - (ax + t * dx), Y - (ay + t * dy))
        sel = d < best
        best = np.where(sel, d, best)
        along = np.where(sel, (acc + t * math.sqrt(ln2)) / total, along)
        acc += math.sqrt(ln2)
    return best, along


def meander(pts, amp_km, wave_km, seed, fade_end=0.0):
    """Resample a polyline every 50 m and offset it sideways with sines + noise (natural meanders)."""
    rng = np.random.default_rng(seed)
    P = np.array(pts, np.float64)
    seg = np.hypot(*np.diff(P, axis=0).T)
    cum = np.concatenate([[0], np.cumsum(seg)])
    n = max(8, int(cum[-1] / 0.05))
    s = np.linspace(0, cum[-1], n)
    x = np.interp(s, cum, P[:, 0])
    y = np.interp(s, cum, P[:, 1])
    k = max(3, int(n / 60))
    x = np.convolve(np.pad(x, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), "valid")
    y = np.convolve(np.pad(y, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), "valid")
    tx, ty = np.gradient(x), np.gradient(y)
    ln = np.hypot(tx, ty) + 1e-9
    nx, ny = -ty / ln, tx / ln
    ph = rng.random(3) * 6.28
    off = (np.sin(s / wave_km * 6.28 + ph[0]) * 0.65 + np.sin(s / (wave_km * 0.47) * 6.28 + ph[1]) * 0.25
           + np.sin(s / (wave_km * 2.3) * 6.28 + ph[2]) * 0.35)
    t = s / cum[-1]
    env = np.clip(t / 0.04, 0, 1) * np.clip((1 - t) / max(fade_end, 1e-3), 0, 1) if fade_end > 0 else np.clip(t / 0.04, 0, 1)
    off *= amp_km * env
    return list(zip((x + nx * off).tolist(), (y + ny * off).tolist()))


RIVER_PATHS = {}
MEANDER = {"Синяя река": (0.28, 1.6, 0.2), "Эш-Крик": (0.12, 1.0, 0.25), "Северный канал": (0.0, 1.0, 0.0)}


def river_path(name):
    if name not in RIVER_PATHS:
        for i, (n, pts, w, d) in enumerate(L.RIVERS):
            if n == name:
                amp, wave, fade = MEANDER.get(n, (0.1, 1.0, 0.0))
                RIVER_PATHS[n] = meander(pts, amp, wave, 100 + i, fade_end=fade) if amp > 0 else meander(pts, 0.0, 1.0, 1)
    return RIVER_PATHS[name]


def noise(res, scale_km, octaves, seed, persistence=0.5, ridged=False):
    """Gradient-free fractal noise via filtered white noise (fast at any res). Roughly [-1,1]."""
    rng = np.random.default_rng(seed)
    total = np.zeros((res, res), np.float32)
    amp, norm, s = 1.0, 0.0, scale_km
    for _ in range(octaves):
        cells = min(res, max(4, int(L.WORLD_KM / s * 4)))
        g = rng.standard_normal((cells, cells)).astype(np.float32)
        up = ndi.zoom(g, res / cells, order=3, mode="grid-wrap", grid_mode=True)[:res, :res]
        up /= up.std() + 1e-6
        if ridged:
            up = 1 - np.abs(up) * 0.8
            up = up * up - 0.5
        total += up * amp
        norm += amp
        amp *= persistence
        s *= 0.5
    return total / norm


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def preview(h, name, sea=0.0):
    res = h.shape[0]
    step = max(1, res // 2048)
    hh = h[::step, ::step]
    gy, gx = np.gradient(hh, L.WORLD_KM * 1000 / hh.shape[0])
    shade = np.clip(0.55 + (-gx * 0.6 - gy * 0.8) / np.sqrt(1 + gx * gx + gy * gy), 0, 1)
    t = np.clip(hh / 3400, 0, 1)
    land = np.stack([0.35 + 0.45 * t, 0.45 + 0.25 * t, 0.25 + 0.55 * t], -1)
    land[t > 0.75] = [0.95, 0.95, 0.97]
    d = np.clip(-hh / 120, 0, 1)
    water = np.stack([0.15 + 0.2 * (1 - d), 0.45 + 0.35 * (1 - d), 0.6 + 0.2 * (1 - d)], -1)
    col = np.where((hh > sea)[..., None], land * shade[..., None], water)
    Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8)).save(os.path.join(OUT, name))


# ------------------------------------------------------------------------------------ stage A
_MAPMASK = {}


def map_mask(name, res):
    """Mask from map.png extraction, resampled smoothly to res (km grid == map px grid scaled)."""
    key = (name, res)
    if key not in _MAPMASK:
        m = np.asarray(Image.open(os.path.join(OUT, f"map_{name}.png")), np.float32) / 255
        m = ndi.gaussian_filter(m, 1.2)
        _MAPMASK[key] = ndi.zoom(m, res / m.shape[0], order=1)
    return _MAPMASK[key]


def build_masks(res):
    sdm = map_mask("land", res) - 0.5          # ~signed field in map px units across the edge
    land0 = sdm > 0
    sd = signed_dist_km(land0)
    # extra natural detail along the coast (small: the shape must stay the user's map)
    sd = sd + noise(res, 1.2, 3, 12) * 0.10 + noise(res, 0.3, 2, 13) * 0.03
    land = sd > 0
    lab, n = ndi.label(land)
    sizes = ndi.sum(land, lab, range(1, n + 1))
    keep = np.zeros(n + 1, bool)
    keep[1:] = sizes > (0.08 / (L.WORLD_KM / res)) ** 2
    land = keep[lab]
    return land, np.zeros_like(land)


def uplift_field(res, land):
    u = np.zeros((res, res), np.float32)
    for i, (px_pts, hws, rels) in enumerate(L.RANGES):
        line = L.PL(px_pts)
        d, along = polyline_dist_km(line, res)
        seg = np.array([math.dist(p, q) for p, q in zip(line[:-1], line[1:])])
        cum = np.concatenate([[0], np.cumsum(seg)]) / seg.sum()
        hw = np.interp(along, cum, hws) * (1 + 0.15 * noise(res, 8, 2, 21 + i))
        rel = np.interp(along, cum, rels)
        core = np.clip(1 - (d / hw) ** 2, 0, 1) ** 1.1
        foot = np.clip(1 - (d / (hw * 1.8)) ** 2, 0, 1) ** 2 * 0.22
        u = np.maximum(u, np.maximum(core * (0.9 + 0.1 * noise(res, 12, 2, 22 + i)), foot) * rel)
    # rolling hills over the rest of the interior
    sd = signed_dist_km(land)
    u = np.maximum(u, 0.05 * smoothstep(1.5, 6, sd) * (0.5 + 0.5 * noise(res, 6, 2, 23)))
    u *= land
    return u.astype(np.float32), None


def base_surface(res, land, _unused):
    sd = signed_dist_km(land)
    h = 2.5 + 60 * smoothstep(0.3, 9, sd) * (0.6 + 0.4 * noise(res, 9, 2, 33))
    h += (noise(res, 5.0, 3, 31) * 14 + noise(res, 1.0, 3, 32) * 2.5) * smoothstep(0.6, 3.5, sd)
    h = np.maximum(h, 2.0 + 3.0 * smoothstep(0.1, 1.5, sd))
    h = np.where(land, h, -2.0)
    return h.astype(np.float32), sd


def stage_a(res, iters):
    log("stage A at", res)
    land, barrier = build_masks(res)
    U, _ = uplift_field(res, land)
    base, sd = base_surface(res, land, None)
    h0 = base + U * 900 * (0.75 + 0.25 * noise(res, 2.0, 5, 41, ridged=True))
    sea = ~land
    dx = L.WORLD_KM * 1000 / res
    h, A = E.stream_power(h0, U * 1.2e-3 + land * 2e-6, sea, iters, K=7e-6, m=0.5, dt=6000.0, dx=dx,
                          kappa=0.02, log=log)
    core = U > 0.5
    rel = h - base
    s = (L.RANGE_PEAK_M - np.median(base[core])) / np.percentile(rel[core], 99.0)
    mfac = smoothstep(0.02, 0.3, U)
    m = np.maximum(rel, 0) * s * mfac + np.minimum(rel, 0) * 0.3 * mfac
    top = L.RANGE_PEAK_M * 0.92
    hm = base + m
    h = np.where(hm > top, top + (hm - top) * 0.35, hm)
    log(f"  relief scale {s:.3f}, max {h.max():.0f} m")
    return h.astype(np.float32), land, barrier, U, A


# ------------------------------------------------------------------------------------ stage B
def carve_alpine_valley(res, h):
    d, along = polyline_dist_km(L.ALPINE_VALLEY, res)
    px = L.WORLD_KM / res
    mx, my = L.ALPINE_VALLEY[-1]
    mouth = float(h[int((my + L.HALF) / px), int((mx + L.HALF) / px)])
    xs, ys = L.ALPINE_VALLEY_PROFILE
    ys = [mouth + 4 if v is None else v for v in ys]
    floor = np.interp(along, xs, ys)
    half = 0.45 + 0.3 * along
    k = np.maximum(0, d - half)
    u = floor + 900 * (k / 1.6) ** 1.7     # U-shaped glacial trough
    u += (noise(res, 0.5, 4, 91, ridged=True) * 60) * smoothstep(0.0, 0.4, k)
    return np.minimum(h, np.where(d < 2.6, u, h))


def carve_lake(res, h):
    X, Y = coords(res)
    cx, cy, rx, ry, rot = L.ALPINE_LAKE
    e = ellipse_mask(cx, cy, rx, ry, rot, res)
    depth = 60 * np.clip(1 - e, 0, 1) ** 0.6
    shore = L.ALPINE_LAKE_LEVEL + 1.5 + 30 * np.clip(e - 1, 0, 3) ** 1.5
    h = np.where(e < 1, np.minimum(h, L.ALPINE_LAKE_LEVEL - 1.5 - depth), np.minimum(h, np.where(e < 2.5, shore, h)))
    return h


def carve_rivers(res, h, land, U=None):
    px = L.WORLD_KM / res
    rivers = []
    for name, _pts, width_m, depth_m in L.RIVERS:
        pts = river_path(name)
        d, along = polyline_dist_km(pts, res)
        # profile along the river: sample terrain, enforce downhill
        n = 1500
        s = np.linspace(0, 1, n)
        seg = np.array([math.dist(a, b) for a, b in zip(pts[:-1], pts[1:])])
        cum = np.concatenate([[0], np.cumsum(seg)]) / seg.sum()
        xs = np.interp(s, cum, [p[0] for p in pts])
        ys = np.interp(s, cum, [p[1] for p in pts])
        ix = np.clip(((xs + L.HALF) / px).astype(int), 0, res - 1)
        iy = np.clip(((ys + L.HALF) / px).astype(int), 0, res - 1)
        prof = ndi.minimum_filter1d(h[iy, ix], 9)
        prof = np.minimum.accumulate(prof)
        prof = np.maximum(prof, 0.4)
        bed = np.interp(along, s, prof) - depth_m
        wkm = width_m / 1000
        valley = bed + depth_m + 1.0 + 14 * np.clip((d - wkm / 2 - 0.12) / 0.45, 0, None) ** 1.5
        chan = bed + depth_m * np.clip((d / (wkm / 2)) ** 2, 0, 1)
        target = np.where(d < wkm / 2, chan, valley)
        fade = smoothstep(0.0, 0.08, along)
        target = target * fade + h * (1 - fade) if name != 'Северный канал' else target
        # wide floodplain only in the lowlands; in the hills just the channel
        lowland = (U < 0.12) if U is not None else True
        reach = np.where(lowland, 0.9, wkm / 2 + 0.03)
        h = np.where((d < reach) & land, np.minimum(h, target), h)
        rivers.append({"name": name, "x": xs.tolist(), "y": ys.tolist(), "z": (prof + 0.6).tolist(),
                       "width_m": width_m})
    return h, rivers


def sea_floor(res, h, land, barrier):
    sd = signed_dist_km(land)
    off = -sd  # km offshore
    deep = -2 - 22 * smoothstep(0, 2.0, off) - 120 * smoothstep(2.0, 8, off)
    deep += noise(res, 1.5, 3, 61) * 4 * smoothstep(0.2, 2, off)
    shallow = ndi.gaussian_filter(map_mask("shallow", res), 0.6 / (L.WORLD_KM / res))
    shallow = smoothstep(0.15, 0.6, shallow) * smoothstep(5.0, 2.0, off)
    lagoon = -1.0 - 6 * smoothstep(0.05, 2.5, off) + noise(res, 0.5, 3, 62) * 1.8
    # sand bars and coral heads in the lagoon
    lagoon += smoothstep(0.55, 0.9, noise(res, 0.25, 3, 64)) * 2.5
    sea = deep * (1 - shallow) + np.minimum(lagoon, -0.4) * shallow
    out = np.where(land, h, np.minimum(sea, -0.3))
    return out, np.zeros_like(land)


def beaches(res, h, land):
    sd = signed_dist_km(land)
    # gentle beach ramp 0.1-2.2 m in the first ~90 m, then blend into terrain
    beach = 0.15 + 2.0 * smoothstep(0, 0.09, sd)
    t = smoothstep(0.06, 0.35, sd)
    out = np.where(land & (sd < 0.35), beach * (1 - t) + np.maximum(h, beach) * t, h)
    return out


def stage_b(hA, land_lo, barrier_lo, U_lo, res):
    log("stage B at", res)
    z = res / hA.shape[0]
    h = ndi.zoom(hA, z, order=3).astype(np.float32)
    U = ndi.zoom(U_lo, z, order=1)
    land, barrier = build_masks(res)
    sd = signed_dist_km(land)
    mfac = smoothstep(0.05, 0.4, U)
    # medium ridged detail on mountains
    h += (noise(res, 0.9, 5, 71, ridged=True) * 70 + noise(res, 0.3, 4, 72) * 14) * mfac
    mesa_box = np.zeros_like(h)
    h = np.where(land, h, np.minimum(h, -1))
    if hasattr(L, 'ALPINE_VALLEY'):
        h = carve_alpine_valley(res, h)
    # particle erosion, seeded mostly on mountains and mesas
    dx = L.WORLD_KM * 1000 / res
    rng = np.random.default_rng(5)
    w = (mfac * 1.0 + mesa_box * 0.45 + 0.03) * land
    p = (w / w.sum()).ravel()
    n = int(3.5e6)
    idx = rng.choice(res * res, n, p=p)
    sy = (idx // res + rng.random(n)).astype(np.float64)
    sx = (idx % res + rng.random(n)).astype(np.float64)
    log("  droplets", n)
    h64 = h.astype(np.float64)
    E.droplets(h64, sx, sy, dx, inertia=0.1, capacity=6.0, deposit=0.25, erode=0.35, evaporate=0.02,
               max_steps=140, radius=2, sea_level=0.0)
    h = h64.astype(np.float32)
    log("  thermal")
    talus = np.where(mesa_box > 0.3, math.tan(math.radians(68)), math.tan(math.radians(40))) * dx
    talus = talus.astype(np.float32) * np.ones_like(h)
    fixed = ~land
    h = E.thermal(h.astype(np.float32), talus, 0.5, 6, fixed)
    h = np.where(land, np.maximum(h, 1.2 + 2.0 * smoothstep(0.05, 1.0, sd)), h)
    if hasattr(L, 'ALPINE_LAKE'):
        h = carve_lake(res, h)
    h, rivers = carve_rivers(res, h, land, U)
    h = beaches(res, h, land)
    h, motu = sea_floor(res, h, land, barrier)
    return h, land, barrier, motu, U, mesa_box, rivers


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--res", type=int, default=2048)
    ap.add_argument("--iters", type=int, default=220)
    ap.add_argument("--final", type=int, default=4096)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    cache = os.path.join(OUT, f"stageA_{a.res}_{a.iters}.npz")
    if os.path.exists(cache):
        z = np.load(cache)
        hA, land, barrier, U = z["h"], z["land"], z["barrier"], z["U"]
        log("stage A cached")
    else:
        hA, land, barrier, U, A = stage_a(a.res, a.iters)
        np.savez_compressed(cache, h=hA, land=land, barrier=barrier, U=U, A=A)
    preview(hA, f"preview_stageA_{a.res}.png")
    h, land, barrier, motu, U, mesa_box, rivers = stage_b(hA, land, barrier, U, a.final)
    np.save(os.path.join(OUT, "terrain4k.npy"), h.astype(np.float32))
    np.savez_compressed(os.path.join(OUT, "masks4k.npz"), land=land, barrier=barrier, motu=motu,
                        mountain=U.astype(np.float16), mesa=mesa_box.astype(np.float16))
    import json
    json.dump(rivers, open(os.path.join(OUT, "rivers.json"), "w"))
    preview(h, "preview_terrain4k.png")
    log("done; range", float(h.min()), float(h.max()))


if __name__ == "__main__":
    main()
