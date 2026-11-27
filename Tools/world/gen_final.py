"""Stage 2: final landscape data for UE.

  python Tools/world/gen_final.py

Inputs : RawAssets/World/terrain4k.npy, masks4k.npz (from gen_terrain.py), optional grading.npz
         (roads/cities, from the city generator: target height + weight at 4 m).
Outputs: RawAssets/World/height.r16      16321 x 16321 uint16 (4 m spacing, Z scale ZSCALE_CM)
         RawAssets/World/T_WorldSplatA.png  4096 RGBA  R forest  G farmland  B urban  A dry grass
         RawAssets/World/T_WorldSplatB.png  4096 RGBA  R beach   G field id  B wet bank  A alpine meadow
         RawAssets/World/T_WorldMap.png     2048 minimap / map screen image
         RawAssets/World/world_info.json    sizes and transforms for the UE build
"""
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_terrain as G  # noqa: E402
import layout as L  # noqa: E402

OUT = G.OUT
N = 16321                     # landscape vertices per side (32 components x 2 sections x 255 quads)
SPACING_M = 4.0
EXTENT_M = (N - 1) * SPACING_M    # 65280 m
ORIGIN_M = -EXTENT_M / 2          # landscape actor location (m)
ZSCALE_CM = 1200.0                # +-3072 m range, 9.4 mm precision
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


def to4k_index(coord_m):
    """world metres -> fractional index into the 4096 grid that spans +-32 km (cell centres)."""
    return (coord_m + L.HALF * 1000) / (L.WORLD_KM * 1000 / 4096) - 0.5


def upsample(src, order=3, chunk=1024):
    out = np.empty((N, N), np.float32)
    cols = to4k_index(ORIGIN_M + np.arange(N) * SPACING_M)
    for y0 in range(0, N, chunk):
        y1 = min(N, y0 + chunk)
        rows = to4k_index(ORIGIN_M + np.arange(y0, y1) * SPACING_M)
        yy, xx = np.meshgrid(rows, cols, indexing="ij")
        out[y0:y1] = ndi.map_coordinates(src, [yy, xx], order=order, mode="nearest", prefilter=(order > 1))
    return out


def detail(h, mfac):
    """Fine detail at 4 m: rocky ridged noise on mountains, gentle micro relief elsewhere."""
    res = N
    log("detail noise")
    r1 = G.noise(res, 0.16, 3, 201, ridged=True)
    r2 = G.noise(res, 0.05, 2, 202)
    lo = G.noise(res, 0.09, 2, 203)
    gy, gx = np.gradient(h, SPACING_M)
    slope = np.hypot(gx, gy)
    steep = G.smoothstep(0.3, 1.0, slope)
    land = h > 1.5
    add = (r1 * 7.0 + r2 * 1.6) * mfac * (0.5 + 0.5 * steep) + lo * 0.35 * (1 - mfac) * land
    return h + add * G.smoothstep(1.0, 4.0, h)


def river_valleys(h):
    """Rivers through hills get a real V valley (walls ~30-40 deg) instead of a one-river-wide slot, and the
    terrain under the water ribbon is always below the water surface (no buried stretches inside ridges)."""
    from scipy.spatial import cKDTree
    rivers = json.load(open(os.path.join(OUT, "rivers.json"), encoding="utf-8"))
    rng = np.random.default_rng(11)
    for r in rivers:
        x = np.array(r["x"]) * 1000
        y = np.array(r["y"]) * 1000
        z = np.array(r["z"])
        s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
        ss = np.arange(0, s[-1], 6.0)
        xs, ys, zs = np.interp(ss, s, x), np.interp(ss, s, y), np.minimum.accumulate(np.interp(ss, s, z))
        hw = r["width_m"] / 2
        reach = 1100.0
        tree = cKDTree(np.stack([xs, ys], -1))
        i0 = max(0, int((ys.min() - reach - ORIGIN_M) / SPACING_M))
        i1 = min(N, int((ys.max() + reach - ORIGIN_M) / SPACING_M) + 1)
        j0 = max(0, int((xs.min() - reach - ORIGIN_M) / SPACING_M))
        j1 = min(N, int((xs.max() + reach - ORIGIN_M) / SPACING_M) + 1)
        # irregular wall steepness so the valley does not look machined
        nz = ndi.gaussian_filter(rng.standard_normal(((i1 - i0) // 32 + 2, (j1 - j0) // 32 + 2)), 2.0)
        nz /= max(1e-6, np.abs(nz).max())
        cols = ORIGIN_M + np.arange(j0, j1) * SPACING_M
        lowered = 0
        for a in range(i0, i1, 512):
            b = min(i1, a + 512)
            rows = ORIGIN_M + np.arange(a, b) * SPACING_M
            yy, xx = np.meshgrid(rows, cols, indexing="ij")
            d, k = tree.query(np.stack([xx.ravel(), yy.ravel()], -1), distance_upper_bound=reach)
            ok = np.isfinite(d)
            if not ok.any():
                continue
            d = np.where(ok, d, reach)
            zw = zs[np.minimum(k, len(zs) - 1)]
            ny = ndi.map_coordinates(nz, [((yy - rows[0] + (a - i0) * SPACING_M) / (32 * SPACING_M)).ravel(),
                                          ((xx - cols[0]) / (32 * SPACING_M)).ravel()], order=1, mode="nearest")
            slope = 0.72 + 0.22 * ny                       # ~30..40 deg walls
            chan = zw - 0.6 - r.get("depth_m", 3.0) * np.clip(1 - (d / hw) ** 2, 0, 1)
            wall = zw + 0.8 + np.maximum(0.0, d - hw - 6.0) ** 1.08 * slope
            target = np.where(d < hw + 6.0, np.minimum(chan + 0.6 * (d >= hw), zw + 0.8), wall)
            target = np.where(ok, target, np.inf).reshape(yy.shape)
            blk = h[a:b, j0:j1]
            lowered += int((target < blk - 0.5).sum())
            h[a:b, j0:j1] = np.minimum(blk, target)
        log(f"river valley {r['name']}: lowered {lowered * SPACING_M * SPACING_M / 1e6:.2f} km2")
    return h


def splats(h4, masks):
    res = 4096
    X, Y = G.coords(res)
    land = masks["land"]
    U = masks["mountain"].astype(np.float32)
    sd = G.signed_dist_km(land)
    gy, gx = np.gradient(h4, L.WORLD_KM * 1000 / res)
    slope = np.hypot(gx, gy)

    def polys(px_polys):
        img = Image.new("L", (res, res), 0)
        dr = ImageDraw.Draw(img)
        for poly in px_polys:
            dr.polygon([G.km2px(L.P(x, y), res) for x, y in poly], fill=255)
        return np.asarray(img, np.float32) / 255

    farmland = ndi.gaussian_filter(polys(L.FARMLAND), 3) * land
    uf = os.path.join(OUT, "urban4k.npy")       # built-up area of the organic towns (gen_city / town_mesh)
    if os.path.exists(uf):
        urban = np.clip(np.load(uf).astype(np.float32) * 1.4, 0, 1) * land
    else:
        urban = ndi.gaussian_filter(polys([z[1] for z in L.ZONES]), 2) * land
    forest_map = G.map_mask("forest", res)
    forest_map = ndi.gaussian_filter(forest_map, 4)
    n1 = G.noise(res, 0.8, 4, 301)
    forest = np.clip(forest_map * 2.2 + 0.25 * n1, 0, 1)
    # mountains: forest below the tree line, thinning on steep slopes
    tree_line = 1650 + 120 * G.noise(res, 3, 2, 302)
    mforest = G.smoothstep(0.05, 0.25, U) * G.smoothstep(tree_line, tree_line - 250, h4) * G.smoothstep(0.9, 0.5, slope)
    forest = np.maximum(forest, mforest * G.smoothstep(-0.2, 0.3, n1))
    forest *= (1 - farmland) * (1 - urban) * G.smoothstep(0.08, 0.35, sd) * land
    alpine = G.smoothstep(tree_line - 150, tree_line + 100, h4) * G.smoothstep(2350, 2100, h4) * land
    dry = np.clip(0.5 + 0.6 * G.noise(res, 6, 3, 303), 0, 1) * G.smoothstep(-2, 6, Y) * land  # drier south
    # sand: wide beaches on the low, gentle coasts, narrow where the shore is steep
    bn = G.noise(res, 0.9, 3, 304)
    bw = 0.13 + 0.07 * bn
    beach = G.smoothstep(bw + 0.03, bw - 0.09, sd) * G.smoothstep(6.5 + 2.0 * bn, 3.0, h4) * G.smoothstep(0.35, 0.15, slope) * land
    # wet banks along rivers
    wet = np.zeros((res, res), np.float32)
    for name, *_ in L.RIVERS:
        d, _a = G.polyline_dist_km(G.river_path(name), res)
        wet = np.maximum(wet, G.smoothstep(0.15, 0.03, d))
    # field ids: rectangular parcels along a rotated grid inside farmland
    rng = np.random.default_rng(7)
    ang = math.radians(8)
    u = (X * math.cos(ang) + Y * math.sin(ang)) / 0.42
    v = (-X * math.sin(ang) + Y * math.cos(ang)) / 0.26
    cell = (np.floor(u).astype(np.int64) * 7919 + np.floor(v).astype(np.int64) * 104729) % 65521
    lut = rng.integers(1, 255, 65521).astype(np.uint8)
    fid = lut[cell]
    A = np.stack([forest, farmland, urban, dry], -1)
    B = np.stack([beach, fid.astype(np.float32) / 255, wet, alpine], -1)
    for arr, name in ((A, "T_WorldSplatA.png"), (B, "T_WorldSplatB.png")):
        Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, name))
    return forest, farmland, urban


def world_map(h4, masks, forest, farmland, urban):
    """2048 map image for the HUD (shaded relief, forest, fields, city, water)."""
    step = 2
    h = h4[::step, ::step]
    res = h.shape[0]
    gy, gx = np.gradient(h, L.WORLD_KM * 1000 / res)
    shade = np.clip(0.62 + (-gx * 0.9 - gy * 1.1) / np.sqrt(1 + gx * gx + gy * gy), 0.25, 1.15)
    f = forest[::step, ::step, None]
    fa = farmland[::step, ::step, None]
    ur = urban[::step, ::step, None]
    t = np.clip(h / 2800, 0, 1)[..., None]
    col = np.array([0.42, 0.55, 0.30]) * (1 - f) + np.array([0.20, 0.34, 0.18]) * f
    col = col * (1 - fa * 0.6) + np.array([0.62, 0.60, 0.38]) * fa * 0.6
    col = col * (1 - ur) + np.array([0.55, 0.55, 0.56]) * ur
    col = col * (1 - G.smoothstep(0.45, 0.8, t)) + np.array([0.55, 0.52, 0.48]) * G.smoothstep(0.45, 0.8, t)
    col = col * (1 - G.smoothstep(0.78, 0.9, t)) + np.array([0.95, 0.96, 0.98]) * G.smoothstep(0.78, 0.9, t)
    col = col * shade[..., None]
    d = np.clip(-h / 60, 0, 1)[..., None]
    water = np.array([0.36, 0.78, 0.82]) * (1 - d) + np.array([0.08, 0.25, 0.45]) * d
    img = np.where((h > 0.2)[..., None], col, water)
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(os.path.join(OUT, "T_WorldMap.png"))


def _road_samples(step=2.0):
    """ground-level road centre samples every ~2 m: x, y, z, half width (bridges and tunnels left out)"""
    city = json.load(open(os.path.join(OUT, "city.json"), encoding="utf-8"))
    xs, ys, zs, hs = [], [], [], []
    for r in city["roads"]:
        x, y, z = np.asarray(r["x"]), np.asarray(r["y"]), np.asarray(r["z"])
        off = np.asarray(r["bridge"], bool) | np.asarray(r.get("tunnel") or np.zeros(len(x), bool), bool)
        for i in range(len(x) - 1):
            if off[i] or off[i + 1]:
                continue
            n = max(1, int(math.hypot(x[i + 1] - x[i], y[i + 1] - y[i]) / step))
            t = np.arange(n) / n
            xs.append(x[i] + (x[i + 1] - x[i]) * t)
            ys.append(y[i] + (y[i + 1] - y[i]) * t)
            zs.append(z[i] + (z[i + 1] - z[i]) * t)
            hs.append(np.full(n, r["width"] / 2 + (1.6 if r["type"] == "rural" else 0.0)))
    return np.concatenate(xs), np.concatenate(ys), np.concatenate(zs), np.concatenate(hs)


def road_clearance(h, drop=0.35, margin=0.8):
    """The landscape is stored with 9.4 cm height steps and drawn with a coarser LOD at a distance: wherever it
    stays only a few cm under a road it pokes through (torn asphalt, most visible when wet). Keep the ground
    under every road surface at least `drop` below it."""
    from scipy.spatial import cKDTree
    log("road clearance")
    x, y, z, hw = _road_samples()
    tree = cKDTree(np.stack([x, y], -1))
    reach = float(hw.max() + margin)
    lowered = 0
    B = 1024
    for i0 in range(0, N, B):
        rows = ORIGIN_M + np.arange(i0, min(N, i0 + B)) * SPACING_M
        sel = (y > rows[0] - reach) & (y < rows[-1] + reach)
        if not sel.any():
            continue
        for j0 in range(0, N, B):
            cols = ORIGIN_M + np.arange(j0, min(N, j0 + B)) * SPACING_M
            s2 = sel & (x > cols[0] - reach) & (x < cols[-1] + reach)
            if not s2.any():
                continue
            yy, xx = np.meshgrid(rows, cols, indexing="ij")
            # cheap prefilter: only cells within reach of a sample, via a coarse occupancy grid
            occ = np.zeros((len(rows) // 4 + 2, len(cols) // 4 + 2), bool)
            oi = ((y[s2] - rows[0]) / (SPACING_M * 4)).astype(int)
            oj = ((x[s2] - cols[0]) / (SPACING_M * 4)).astype(int)
            ok = (oi >= 0) & (oi < occ.shape[0]) & (oj >= 0) & (oj < occ.shape[1])
            occ[oi[ok], oj[ok]] = True
            occ = ndi.binary_dilation(occ, iterations=int(reach / (SPACING_M * 4)) + 1)
            cand = occ[np.arange(len(rows))[:, None] // 4, np.arange(len(cols))[None, :] // 4]
            ci, cj = np.nonzero(cand)
            if len(ci) == 0:
                continue
            d, k = tree.query(np.stack([xx[ci, cj], yy[ci, cj]], -1), distance_upper_bound=reach)
            hit = np.isfinite(d)
            ci, cj, d, k = ci[hit], cj[hit], d[hit], k[hit]
            inside = d < hw[k] + margin
            ci, cj, k = ci[inside], cj[inside], k[inside]
            blk = h[i0:i0 + len(rows), j0:j0 + len(cols)]
            tgt = z[k] - drop
            low = tgt < blk[ci, cj]
            blk[ci[low], cj[low]] = tgt[low]
            lowered += int(low.sum())
    log(f"road clearance: lowered {lowered} vertices ({lowered * 16 / 1e6:.1f} km2)")
    return h


def flood_texture(h, res=4096):
    """T_WorldFlood.png (RGBA8, the 64 km map): R how readily a spot floods in a long downpour (flat low ground where
    the runoff collects: hollows, river plains, coastal flats), G flow speed there, B distance from the nearest road
    edge ((d + 10 m) / 80 m: grass stays off the roads), A unused."""
    from scipy.spatial import cKDTree
    log("flood / road distance texture")
    px = L.WORLD_KM * 1000 / res
    c = (-L.HALF * 1000 + (np.arange(res) + 0.5) * px - ORIGIN_M) / SPACING_M
    yy, xx = np.meshgrid(c, c, indexing="ij")
    hm = ndi.map_coordinates(h, [yy, xx], order=1, mode="nearest").astype(np.float32)
    del yy, xx
    land = hm > 0.4
    gy, gx = np.gradient(ndi.gaussian_filter(hm, 1.5), px)
    slope = np.hypot(gx, gy)
    flat = G.smoothstep(0.045, 0.008, slope)
    rel = hm - ndi.gaussian_filter(hm, 600.0 / px)          # hollows below their surroundings
    hollow = G.smoothstep(1.5, -2.5, rel)
    coast = G.smoothstep(4.0, 1.2, hm) * G.smoothstep(0.4, 0.9, hm)
    plain = np.zeros_like(hm)
    for name, _p, w, _d in L.RIVERS:
        d, _a = G.polyline_dist_km(G.river_path(name), res)
        plain = np.maximum(plain, G.smoothstep(0.7, 0.05, d))
    nz = G.noise(res, 0.25, 3, 401)
    R = np.clip(flat * np.maximum.reduce([hollow, coast * 0.9, plain * G.smoothstep(25.0, 3.0, hm)]) + 0.18 * nz, 0, 1) * land
    R = ndi.gaussian_filter(R, 1.0)
    Gc = np.clip(slope * 25.0 + plain * 0.4, 0, 1) * (R > 0.05)
    x, y, _z, hw = _road_samples(3.0)
    # the airport's runways and apron are pavement too
    ex, ey, eh = [x], [y], [hw]
    for (a0, b0) in L.AIRPORT["runways"]:
        n = int(math.hypot(b0[0] - a0[0], b0[1] - a0[1]) * 1000 / 5.0)
        t = np.linspace(0, 1, n)
        ex.append((a0[0] + (b0[0] - a0[0]) * t) * 1000)
        ey.append((a0[1] + (b0[1] - a0[1]) * t) * 1000)
        eh.append(np.full(n, 45.0))
    ap = np.array(L.AIRPORT["apron"]) * 1000
    gx, gy = np.meshgrid(np.arange(ap[:, 0].min(), ap[:, 0].max(), 10.0), np.arange(ap[:, 1].min(), ap[:, 1].max(), 10.0))
    from shapely import contains_xy
    from shapely.geometry import Polygon
    ins = contains_xy(Polygon(ap), gx.ravel(), gy.ravel())
    ex.append(gx.ravel()[ins])
    ey.append(gy.ravel()[ins])
    eh.append(np.full(int(ins.sum()), 8.0))
    x, y, hw = np.concatenate(ex), np.concatenate(ey), np.concatenate(eh)
    tree = cKDTree(np.stack([x, y], -1))
    cc = -L.HALF * 1000 + (np.arange(res) + 0.5) * px
    Bd = np.empty((res, res), np.float32)
    for i0 in range(0, res, 256):
        yy, xx = np.meshgrid(cc[i0:i0 + 256], cc, indexing="ij")
        d, k = tree.query(np.stack([xx.ravel(), yy.ravel()], -1), distance_upper_bound=90.0)
        e = np.where(np.isfinite(d), d - hw[np.minimum(k, len(hw) - 1)], 90.0)
        Bd[i0:i0 + 256] = e.reshape(yy.shape)
    Bv = np.clip((Bd + 10.0) / 80.0, 0, 1)
    img = np.stack([R, Gc, Bv, np.ones_like(R)], -1)
    Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA").save(os.path.join(OUT, "T_WorldFlood.png"))
    log("flood texture: flood-prone", f"{(R > 0.5).mean() * 100:.1f}% of the map")


def main():
    h4 = np.load(os.path.join(OUT, "terrain4k.npy"))
    masks = dict(np.load(os.path.join(OUT, "masks4k.npz")))
    log("splats")
    forest, farmland, urban = splats(h4, masks)
    world_map(h4, masks, forest, farmland, urban)
    log("upsample heights to", N)
    h = upsample(h4, 3)
    mfac = G.smoothstep(0.05, 0.4, upsample(masks["mountain"].astype(np.float32), 1))
    h = detail(h, mfac)
    del mfac
    h = river_valleys(h)
    grading = os.path.join(OUT, "grading.npz")
    if os.path.exists(grading):
        log("apply road / city grading")
        g = np.load(grading)
        gw, gh = g["weight"].astype(np.float32), g["height"].astype(np.float32)
        gres = gw.shape[0]
        px = L.WORLD_KM * 1000 / gres
        cols = (ORIGIN_M + np.arange(N) * SPACING_M + L.HALF * 1000) / px - 0.5
        for y0 in range(0, N, 1024):
            y1 = min(N, y0 + 1024)
            rows = (ORIGIN_M + np.arange(y0, y1) * SPACING_M + L.HALF * 1000) / px - 0.5
            yy, xx = np.meshgrid(rows, cols, indexing="ij")
            w = ndi.map_coordinates(gw, [yy, xx], order=1, mode="nearest")
            if w.max() <= 0:
                continue
            t = ndi.map_coordinates(gh, [yy, xx], order=1, mode="nearest")
            h[y0:y1] = h[y0:y1] * (1 - w) + t * w
        del gw, gh
    h = road_clearance(h)
    flood_texture(h)
    log("encode", float(h.min()), float(h.max()))
    u16 = np.clip(np.round(h * 100.0 / ZSCALE_CM * 128.0 + 32768.0), 0, 65535).astype("<u2")
    u16.tofile(os.path.join(OUT, "height.r16"))
    np.save(os.path.join(OUT, "height1k.npy"), h[::16, ::16].astype(np.float32))
    info = {"size": N, "spacing_m": SPACING_M, "origin_m": ORIGIN_M, "zscale_cm": ZSCALE_CM,
            "sections_per_component": 2, "quads_per_section": 255, "map_km": L.WORLD_KM}
    json.dump(info, open(os.path.join(OUT, "world_info.json"), "w"), indent=1)
    log("done")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "flood":
        # only the flood / road distance texture, from the height.r16 already written
        hh = np.fromfile(os.path.join(OUT, "height.r16"), "<u2").reshape(N, N)
        flood_texture((hh.astype(np.float32) - 32768.0) * (ZSCALE_CM / 128.0 / 100.0))
    else:
        main()
