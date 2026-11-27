"""Forests and countryside trees for the whole island -> Content/WorldData/Forest.bin (streamed by ABlyskuchForest).

  python Tools/world/gen_forest.py          (after gen_final.py: needs height.r16, the splats and T_WorldFlood.png)

Trees use the hand-made catalog trees (Tools/city/trees.py, palm.py -> /Game/City/Meshes/SM_Tree_*).
Where they grow:
 * forest   - the forest splat (forests painted on map.png + mountain forest up to the tree line): closed canopy,
              spruce in the mountains, mixed forest on the hills, broadleaf woods in the lowlands;
 * open land - scattered trees, copses and hedgerows along the field parcels (poplars, lindens, maples);
 * the warm south coast - palms;
 * never on roads, the airport, the stadium, the storm center yard, beaches (except palms), water or in towns (the
   towns have their own street / yard trees).

File (little endian):
  char[4] 'BFOR', int32 version 1, float cell_m, int32 grid n, float origin_m (world x / y of cell 0 corner)
  int32 meshes, per mesh: uint16 length + utf-8 asset path
  n*n x (uint32 first, uint32 count)  cell table (row = y, column = x)
  records, 10 bytes: uint16 x, y (cell-local, cell_m / 65535), uint16 z ((z_m + 100) * 10), uint8 mesh, uint8 yaw,
                     uint8 scale ((s - 0.5) * 255 / 1.0), uint8 rank (0..255, uniform: thinning for distant rings)
"""
import json
import math
import os
import struct
import sys
import time

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_terrain as G  # noqa: E402
import layout as L  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
WD = os.path.join(ROOT, "RawAssets", "World")
OUTF = os.path.join(ROOT, "Content", "WorldData", "Forest.bin")
T0 = time.time()

CELL = 1024.0
NC = 64
ORIGIN = -NC * CELL / 2
SPACING = 9.0          # candidate grid (m): the densest forest has one tree per ~81 m2 (closed canopy)

SPECIES_MESHES = {
    "birch": 3, "linden": 3, "poplar": 3, "maple": 3, "spruce": 3, "palmfan": 2, "palmqueen": 2,
}
MESHES = [f"/Game/City/Meshes/SM_Tree_{s}_{i}.SM_Tree_{s}_{i}" for s, n in SPECIES_MESHES.items() for i in range(1, n + 1)]
FIRST = {}
_k = 0
for _s, _n in SPECIES_MESHES.items():
    FIRST[_s] = (_k, _n)
    _k += _n
SPECIES = list(SPECIES_MESHES)


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


def sampler(img, extent_m=L.WORLD_KM * 1000):
    res = img.shape[0]
    px = extent_m / res

    def f(x, y):
        return ndi.map_coordinates(img, [(y + L.HALF * 1000) / px - 0.5, (x + L.HALF * 1000) / px - 0.5], order=1, mode="nearest")
    return f


def main():
    info = json.load(open(os.path.join(WD, "world_info.json")))
    N, SP, OR, ZS = info["size"], info["spacing_m"], info["origin_m"], info["zscale_cm"]
    H = np.memmap(os.path.join(WD, "height.r16"), "<u2", "r", shape=(N, N))
    A = np.asarray(Image.open(os.path.join(WD, "T_WorldSplatA.png")), np.float32) / 255
    B = np.asarray(Image.open(os.path.join(WD, "T_WorldSplatB.png")), np.float32) / 255
    F = np.asarray(Image.open(os.path.join(WD, "T_WorldFlood.png")), np.float32) / 255
    forest_s, farm_s, urban_s = sampler(A[..., 0]), sampler(A[..., 1]), sampler(ndi.maximum_filter(A[..., 2], 3))
    beach_s, alpine_s = sampler(B[..., 0]), sampler(B[..., 3])
    road_s = sampler(F[..., 2])
    masks = np.load(os.path.join(WD, "masks4k.npz"))
    mount_s = sampler(ndi.gaussian_filter(masks["mountain"].astype(np.float32), 3))
    noise_a = sampler(G.noise(2048, 0.6, 4, 811))            # copses / clearings
    noise_b = sampler(G.noise(2048, 2.5, 3, 812))            # species mix regions
    del A, B, F
    city = json.load(open(os.path.join(WD, "city.json"), encoding="utf-8"))
    excl = []                                                 # (x, y, r) discs without trees
    sx, sy, sr = city["stadium"]
    excl.append((sx, sy, sr + 60.0))
    ws = city.get("weather")
    if ws:
        c = ws["x"] + (-5.5) * math.cos(math.radians(ws["yaw"])) - (-26.0) * math.sin(math.radians(ws["yaw"]))
        d = ws["y"] + (-5.5) * math.sin(math.radians(ws["yaw"])) + (-26.0) * math.cos(math.radians(ws["yaw"]))
        excl.append((c, d, 85.0))
    rivers = []
    for name, _p, w, _d in L.RIVERS:
        rivers.append((np.array(G.river_path(name)) * 1000.0, w))
    from scipy.spatial import cKDTree
    rv_pts = np.concatenate([r[0] for r in rivers])
    rv_w = np.concatenate([np.full(len(r[0]), r[1]) for r in rivers])
    # densify the river polylines so the nearest-point distance is accurate
    dens_pts, dens_w = [], []
    for pts, w in rivers:
        for a, b in zip(pts[:-1], pts[1:]):
            n = max(2, int(math.hypot(*(b - a)) / 10.0))
            t = np.linspace(0, 1, n)[:, None]
            dens_pts.append(a + (b - a) * t)
            dens_w.append(np.full(n, w))
    rv_tree = cKDTree(np.concatenate(dens_pts))
    rv_w = np.concatenate(dens_w)

    # building lots (towns, villages, the hero's home): no forest tree inside a lot rectangle
    lots = city["lots"]
    lot_xy = np.array([(l["x"], l["y"]) for l in lots]) if lots else np.zeros((0, 2))
    lot_wdy = np.array([(l["w"], l["d"], math.radians(l["yaw"])) for l in lots]) if lots else np.zeros((0, 3))
    lot_tree = cKDTree(lot_xy) if len(lot_xy) else None

    def in_lot(x, y):
        if lot_tree is None:
            return np.zeros(len(x), bool)
        out = np.zeros(len(x), bool)
        for kk in range(3):
            d, k = lot_tree.query(np.stack([x, y], -1), k=[kk + 1], distance_upper_bound=90.0)
            d, k = d[:, 0], k[:, 0]
            ok = np.isfinite(d)
            if not ok.any():
                continue
            kk_ = np.minimum(k, len(lot_xy) - 1)
            dx, dy = x - lot_xy[kk_, 0], y - lot_xy[kk_, 1]
            c, s_ = np.cos(lot_wdy[kk_, 2]), np.sin(lot_wdy[kk_, 2])
            u = dx * c + dy * s_
            v = -dx * s_ + dy * c
            out |= ok & (np.abs(u) < lot_wdy[kk_, 1] * 0.5 + 2.0) & (np.abs(v) < lot_wdy[kk_, 0] * 0.5 + 2.0)
        return out

    rng = np.random.default_rng(2024)
    n_side = int(L.WORLD_KM * 1000 / SPACING)
    cs = -L.HALF * 1000 + (np.arange(n_side) + 0.5) * SPACING
    out = []        # per chunk arrays
    total = 0
    rows_per = 160
    for r0 in range(0, n_side, rows_per):
        yy, xx = np.meshgrid(cs[r0:r0 + rows_per], cs, indexing="ij")
        x = (xx + rng.uniform(-0.42, 0.42, xx.shape) * SPACING).ravel()
        y = (yy + rng.uniform(-0.42, 0.42, yy.shape) * SPACING).ravel()
        del xx, yy
        # cheap rejections first: sea and towns
        ii = (y - OR) / SP
        jj = (x - OR) / SP
        i0 = max(0, int(ii.min()) - 1)
        i1 = min(N, int(ii.max()) + 3)
        Hc = (np.asarray(H[i0:i1], np.float32) - 32768.0) * (ZS / 128.0 / 100.0)
        z = ndi.map_coordinates(Hc, [ii - i0, jj], order=1, mode="nearest")
        keep = z > 1.2
        if not keep.any():
            continue
        x, y, z, ii, jj = x[keep], y[keep], z[keep], ii[keep], jj[keep]
        urban = urban_s(x, y)
        keep = urban < 0.12
        x, y, z, ii, jj, urban = x[keep], y[keep], z[keep], ii[keep], jj[keep], urban[keep]
        if not len(x):
            continue
        # slope from the 4 m heights
        gx = (ndi.map_coordinates(Hc, [ii - i0, jj + 1], order=1, mode="nearest") -
              ndi.map_coordinates(Hc, [ii - i0, jj - 1], order=1, mode="nearest")) / (2 * SP)
        gy = (ndi.map_coordinates(Hc, [ii - i0 + 1, jj], order=1, mode="nearest") -
              ndi.map_coordinates(Hc, [ii - i0 - 1, jj], order=1, mode="nearest")) / (2 * SP)
        slope = np.hypot(gx, gy)
        del Hc
        forest = forest_s(x, y)
        farm = farm_s(x, y)
        beach = beach_s(x, y)
        alpine = alpine_s(x, y)
        mount = mount_s(x, y)
        na = noise_a(x, y)
        nb = noise_b(x, y)
        road_d = road_s(x, y) * 80.0 - 10.0
        # --- density (probability that this candidate holds a tree)
        tree_line = 1650.0 + 120.0 * nb
        above = G.smoothstep(tree_line - 120.0, tree_line + 60.0, z)
        p_forest = np.clip(forest * 1.15, 0, 1) ** 0.8 * (0.86 + 0.14 * G.smoothstep(-0.3, 0.2, na))
        # open countryside: copses where the noise peaks, lone trees elsewhere
        p_open = 0.05 + 0.55 * G.smoothstep(0.2, 0.65, na)
        p_open *= (1 - farm)
        # mountain forest everywhere on the range below the tree line, thinning only on real cliffs
        p_mount = G.smoothstep(0.08, 0.3, mount) * (0.82 + 0.18 * G.smoothstep(-0.4, 0.2, na))
        p_open = np.maximum(p_open, p_mount)
        # hedgerows: along the field parcels of the farmland grid (gen_final field ids), not around every parcel
        ang = math.radians(8)
        u = (x * math.cos(ang) + y * math.sin(ang)) / 420.0
        v = (-x * math.sin(ang) + y * math.cos(ang)) / 260.0
        du = np.minimum(u - np.floor(u), np.ceil(u) - u) * 420.0
        dv = np.minimum(v - np.floor(v), np.ceil(v) - v) * 260.0
        cell_h = ((np.floor(u).astype(np.int64) * 7919 + np.floor(v).astype(np.int64) * 104729) % 97) / 97.0
        hedge = ((du < 4.5) | (dv < 4.5)) & (cell_h < 0.55)
        p_hedge = np.where(hedge, 0.75, 0.006) * G.smoothstep(0.2, 0.6, farm)
        p = np.maximum(p_forest, np.maximum(p_open, p_hedge))
        p *= 1 - above
        p *= 1 - 0.85 * alpine
        p *= G.smoothstep(2.4, 1.5, slope)                     # only real cliffs stay bare
        p *= G.smoothstep(4.0, 9.0, road_d)                    # off the road and its shoulder
        p *= 1 - G.smoothstep(0.25, 0.6, beach)
        p *= G.smoothstep(0.12, 0.02, urban)
        # warm south coast: palms instead (on the beaches too, sparse)
        south = G.smoothstep(4000.0, 12000.0, y) * G.smoothstep(60.0, 15.0, z)
        # palms only near the shore (beach sand or the low coastal strip), never in the fields
        palm = (south * G.smoothstep(0.1, 0.35, np.maximum(beach, G.smoothstep(9.0, 3.0, z))) > 0.45) & (farm < 0.15)
        p = np.where(palm, np.maximum(p, 0.05 + 0.1 * G.smoothstep(0.3, 0.7, na)) * G.smoothstep(4.0, 9.0, road_d), p)
        keep = rng.random(len(p)) < p
        if not keep.any():
            continue
        x, y, z, slope, mount, nb, palm, hedge, forest = (a[keep] for a in (x, y, z, slope, mount, nb, palm, hedge, forest))
        # rivers and lakes: nothing in the channel
        d, k = rv_tree.query(np.stack([x, y], -1), distance_upper_bound=200.0)
        wet = np.isfinite(d) & (d < rv_w[np.minimum(k, len(rv_w) - 1)] * 0.5 + 6.0)
        ok = ~wet & ~in_lot(x, y)
        for ex, ey, er in excl:
            ok &= np.hypot(x - ex, y - ey) > er
        x, y, z, slope, mount, nb, palm, hedge, forest = (a[ok] for a in (x, y, z, slope, mount, nb, palm, hedge, forest))
        n = len(x)
        if not n:
            continue
        # --- species
        r = rng.random(n)
        sp = np.empty(n, np.int8)
        hi = G.smoothstep(450.0, 1000.0, z) * np.maximum(mount, G.smoothstep(700.0, 1100.0, z))
        # lowland broadleaf mix, varied by region noise
        low_cut = np.cumsum([0.27, 0.27, 0.2, 0.1, 0.16])       # maple, linden, birch, poplar, spruce
        mix = np.clip(r + 0.12 * nb, 0, 0.999)
        lowland = np.searchsorted(low_cut, mix)
        low_names = np.array([SPECIES.index(s) for s in ("maple", "linden", "birch", "poplar", "spruce")])
        sp[:] = low_names[np.minimum(lowland, 4)]
        # hills and mountains: spruce takes over with height, birches at the edges
        r2 = rng.random(n)
        conifer = r2 < 0.25 + 0.7 * hi
        sp = np.where(conifer, SPECIES.index("spruce"), sp)
        sp = np.where(~conifer & (hi > 0.5) & (r2 < 0.92), SPECIES.index("birch"), sp)
        # hedgerows: tall poplars and lindens
        sp = np.where(hedge & (forest < 0.3), np.where(r < 0.55, SPECIES.index("poplar"), SPECIES.index("linden")), sp)
        sp = np.where(palm, np.where(r < 0.6, SPECIES.index("palmfan"), SPECIES.index("palmqueen")), sp)
        first = np.array([FIRST[s][0] for s in SPECIES])
        count = np.array([FIRST[s][1] for s in SPECIES])
        mesh = first[sp] + (rng.random(n) * count[sp]).astype(np.int64)
        # --- size: smaller near the tree line and on poor steep ground, bigger in the valleys
        scale = rng.uniform(0.78, 1.22, n)
        scale *= 1 - 0.35 * G.smoothstep(1250.0, 1750.0, z)
        scale *= 1 - 0.15 * G.smoothstep(0.4, 1.0, slope)
        scale = np.clip(scale, 0.5, 1.5)
        # trunk base sinks into the slope so the downhill side does not float
        z = z - (0.25 + np.clip(slope, 0, 1.2) * 1.2 * scale)
        yaw = rng.integers(0, 256, n)
        rank = rng.integers(0, 256, n)
        out.append(np.stack([x, y, z, mesh, yaw, (scale - 0.5) * 255.0, rank], -1).astype(np.float64))
        total += n
        if (r0 // rows_per) % 8 == 0:
            log(f"rows {r0}/{n_side}: {total} trees")
    T = np.concatenate(out)
    log("trees", len(T))
    cx = np.clip(((T[:, 0] - ORIGIN) // CELL).astype(np.int64), 0, NC - 1)
    cy = np.clip(((T[:, 1] - ORIGIN) // CELL).astype(np.int64), 0, NC - 1)
    cid = cy * NC + cx
    order = np.argsort(cid, kind="stable")
    T, cid, cx, cy = T[order], cid[order], cx[order], cy[order]
    counts = np.bincount(cid, minlength=NC * NC)
    firsts = np.concatenate([[0], np.cumsum(counts)[:-1]])
    rec = np.zeros(len(T), dtype=[("x", "<u2"), ("y", "<u2"), ("z", "<u2"), ("m", "u1"), ("yaw", "u1"), ("s", "u1"), ("r", "u1")])
    rec["x"] = np.clip(np.round((T[:, 0] - (ORIGIN + cx * CELL)) / CELL * 65535.0), 0, 65535)
    rec["y"] = np.clip(np.round((T[:, 1] - (ORIGIN + cy * CELL)) / CELL * 65535.0), 0, 65535)
    rec["z"] = np.clip(np.round((T[:, 2] + 100.0) * 10.0), 0, 65535)
    rec["m"] = T[:, 3]
    rec["yaw"] = T[:, 4]
    rec["s"] = np.clip(np.round(T[:, 5]), 0, 255)
    rec["r"] = T[:, 6]
    os.makedirs(os.path.dirname(OUTF), exist_ok=True)
    with open(OUTF, "wb") as f:
        f.write(b"BFOR")
        f.write(struct.pack("<ifif", 1, CELL, NC, ORIGIN))
        f.write(struct.pack("<i", len(MESHES)))
        for m in MESHES:
            b = m.encode("utf-8")
            f.write(struct.pack("<H", len(b)))
            f.write(b)
        f.write(np.stack([firsts, counts], -1).astype("<u4").tobytes())
        f.write(rec.tobytes())
    per = {s: int(np.sum((T[:, 3] >= FIRST[s][0]) & (T[:, 3] < FIRST[s][0] + FIRST[s][1]))) for s in SPECIES}
    log("species", per)
    log(f"-> {OUTF} ({os.path.getsize(OUTF) / 1e6:.1f} MB), densest cell {counts.max()} trees")
    # preview: tree density map
    img = np.zeros((1024, 1024), np.float32)
    np.add.at(img, (np.clip(((T[:, 1] + L.HALF * 1000) / 62.5).astype(int), 0, 1023),
                    np.clip(((T[:, 0] + L.HALF * 1000) / 62.5).astype(int), 0, 1023)), 1.0)
    Image.fromarray((np.clip(img / 40.0, 0, 1) * 255).astype(np.uint8)).save(os.path.join(WD, "preview_forest.png"))


if __name__ == "__main__":
    main()
