"""Secondary road network, generated around the authored main roads (layout.ROADS / HIGHWAYS) and the towns:

 * coast roads: a ring ~200 m inland along every coast (mainland and islands), cut where it would run through a
   town, the mountains, a cliff or along an existing road; each piece ends in a link to the nearest road;
 * island bridges: the islands are joined to each other and to the mainland by a minimum spanning tree of the
   shortest sea gaps (<= 3.2 km); build_road turns the sea stretch into a bridge;
 * country roads: while some open land is farther than ~2 km from any road, a lane is run through its farthest
   point between the nearest roads on both sides.

Used by gen_city.main(); returns (name, points km, type) tuples for build_road.
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

import layout as L

HALF_M = L.HALF * 1000


def _land_polys(T, step=2):
    """land as shapely polygons (from the 4k height grid, row runs unioned)"""
    import shapely
    from shapely.geometry import box
    land = T.h[::step, ::step] > 0.3
    land = ndi.binary_opening(land, iterations=1)
    px = T.px * step
    boxes = []
    for i in range(land.shape[0]):
        row = land[i]
        if not row.any():
            continue
        d = np.diff(np.concatenate([[0], row.astype(np.int8), [0]]))
        for a, b in zip(np.where(d == 1)[0], np.where(d == -1)[0]):
            boxes.append(box(a * px - HALF_M, i * px - HALF_M, b * px - HALF_M, (i + 1) * px - HALF_M))
    u = shapely.union_all(boxes).simplify(px * 0.7)
    return [g for g in getattr(u, "geoms", [u]) if g.area > 0.15e6]


def _resample_ring(coords, step):
    P = np.asarray(coords, np.float64)
    seg = np.hypot(*np.diff(P, axis=0).T)
    cum = np.concatenate([[0], np.cumsum(seg)])
    n = max(4, int(cum[-1] / step))
    s = np.linspace(0, cum[-1], n, endpoint=False)
    return np.stack([np.interp(s, cum, P[:, 0]), np.interp(s, cum, P[:, 1])], -1)


class _Grid:
    def __init__(self, T, urban):
        self.T = T
        h = T.h
        gy, gx = np.gradient(ndi.gaussian_filter(h, 2.0), T.px)
        self.slope = np.hypot(gx, gy).astype(np.float32)
        # towns plus a 250 m margin
        self.urban = ndi.maximum_filter((urban > 0.15).astype(np.uint8), size=int(500 / T.px) | 1).astype(np.float32)

    def sample(self, arr, x, y):
        iy, ix = self.T.idx(x, y)
        return ndi.map_coordinates(arr, [np.atleast_1d(iy), np.atleast_1d(ix)], order=1, mode="nearest")


def _runs(good):
    """index runs of True in a closed ring -> list of index arrays (wrapping)"""
    n = len(good)
    if good.all():
        return [np.arange(n + 1) % n]
    k = int(np.argmin(good))           # start at a bad sample
    order = (np.arange(n) + k) % n
    g = good[order]
    out, cur = [], []
    for idx, ok in zip(order, g):
        if ok:
            cur.append(idx)
        elif cur:
            out.append(np.array(cur))
            cur = []
    if cur:
        out.append(np.array(cur))
    return out


def extra_roads(T, roads, plan, urban):
    import shapely
    from shapely.geometry import LineString
    from shapely.ops import nearest_points
    G = _Grid(T, urban)
    rng = np.random.default_rng(4242)
    out = []
    # connection targets: regional road centre lines (not bridges) and every town street
    tp = []
    for r in roads:
        sel = ~np.asarray(r["bridge"], bool)
        tp.append(np.stack([np.asarray(r["x"])[sel], np.asarray(r["y"])[sel]], -1))
    for town in plan["towns"]:
        for e in town["edges"]:
            tp.append(np.asarray(e["pts"], np.float64)[:, :2])
    targets = np.concatenate(tp)
    reg = np.concatenate(tp[:len(roads)])
    reg_tree = cKDTree(reg)

    def add_targets(P):
        nonlocal targets
        targets = np.concatenate([targets, P])

    polys = _land_polys(T)
    # ------------------------------------------------------------------ coast roads
    ncoast = 0
    for poly in sorted(polys, key=lambda p: -p.area):
        ring = None
        for D in (200.0, 110.0):
            inner = poly.buffer(-D).buffer(-350.0).buffer(350.0)
            if not inner.is_empty and inner.area > 0.2e6:
                ring = inner
                break
        if ring is None:
            continue
        for g in getattr(ring, "geoms", [ring]):
            if g.length < 2500:
                continue
            P = _resample_ring(g.exterior.coords, 40.0)
            x, y = P[:, 0], P[:, 1]
            good = (G.sample(T.U, x, y) < 0.3) & (G.sample(G.urban, x, y) < 0.5)
            good &= (G.sample(G.slope, x, y) < 0.32) & (T.height(x, y) < 260.0) & (T.height(x, y) > 0.5)
            d, _ = reg_tree.query(P)
            good &= d > 160.0
            # bridge short interruptions (a creek mouth, a knoll), keep the towns and the mountains out
            good = ndi.binary_closing(np.concatenate([good, good, good]), iterations=4)[len(good):2 * len(good)]
            good = ndi.binary_opening(np.concatenate([good, good, good]), iterations=3)[len(good):2 * len(good)]
            tree = cKDTree(targets)
            for run in _runs(good):
                if len(run) * 40.0 < 1500.0:
                    continue
                Q = P[run]
                closed = len(run) == len(P) + 1
                pts = [Q]
                if not closed:
                    # link both ends to the nearest road (or town street) within 1 km
                    for end, nb in ((0, 1), (-1, -2)):
                        dd, k = tree.query(Q[end])
                        if 25.0 < dd < 1000.0:
                            tgt = targets[k]
                            n = max(2, int(dd / 40.0))
                            seg = np.linspace(Q[end], tgt, n + 1)[1:]
                            if end == 0:
                                pts.insert(0, seg[::-1])
                            else:
                                pts.append(seg)
                Pk = np.concatenate(pts)
                out.append((f"coast_{ncoast}", [tuple(p / 1000.0) for p in Pk[::2]] + [tuple(Pk[-1] / 1000.0)], "rural"))
                add_targets(Q)
                ncoast += 1
    # ------------------------------------------------------------------ island bridges (MST over sea gaps)
    comps = [p for p in polys if p.area > 0.35e6]
    edges = []
    for i in range(len(comps)):
        for j in range(i + 1, len(comps)):
            d = comps[i].distance(comps[j])
            if d < 3200.0:
                edges.append((d, i, j))
    edges.sort()
    parent = list(range(len(comps)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    nbr = 0
    for d, i, j in edges:
        a, b = find(i), find(j)
        if a == b:
            continue
        parent[a] = b
        p, q = nearest_points(comps[i].exterior, comps[j].exterior)
        p, q = np.array(p.coords[0]), np.array(q.coords[0])
        u = (q - p) / max(np.linalg.norm(q - p), 1.0)
        # run inland on both sides to the coast road / nearest road
        a0, b0 = p - u * 60.0, q + u * 60.0
        tree = cKDTree(targets)
        ends = []
        for e, sgn in ((a0, -1), (b0, 1)):
            dd, k = tree.query(e)
            ends.append(targets[k] if dd < 700.0 else e + sgn * u * 200.0)
        seq = np.array([ends[0], a0, b0, ends[1]])
        out.append((f"bridge_{nbr}", [tuple(v / 1000.0) for v in seq], "rural"))
        add_targets(np.linspace(a0, b0, 20))
        nbr += 1
    # ------------------------------------------------------------------ country roads into the empty land
    S = 64.0
    R = int(L.WORLD_KM * 1000 / S)
    k4 = T.res / R

    def grid_of(arr):
        return ndi.zoom(arr, 1.0 / k4, order=1)[:R, :R]

    land = grid_of(T.h) > 0.5
    open_ = land & (grid_of(T.U) < 0.3) & (grid_of(G.urban) < 0.5)
    roadimg = Image.new("L", (R, R), 0)
    dr = ImageDraw.Draw(roadimg)

    def draw(P, w=1):
        dr.line([((x + HALF_M) / S, (y + HALF_M) / S) for x, y in P], fill=255, width=w)

    for r in roads:
        draw(np.stack([r["x"], r["y"]], -1))
    for town in plan["towns"]:
        for e in town["edges"]:
            draw(np.asarray(e["pts"])[:, :2])
    for _n, pts, _t in out:
        draw(np.array(pts) * 1000.0)
    ncountry = 0
    for _it in range(40):
        rm = np.asarray(roadimg) > 0
        dist, (iy, ix) = ndi.distance_transform_edt(~rm, return_indices=True)
        dist = np.where(open_, dist * S, 0)
        flat = int(np.argmax(dist))
        if dist.flat[flat] < 2000.0:
            break
        cy, cx = divmod(flat, R)
        Pm = np.array([(cx + 0.5) * S - HALF_M, (cy + 0.5) * S - HALF_M])
        A = np.array([(ix[cy, cx] + 0.5) * S - HALF_M, (iy[cy, cx] + 0.5) * S - HALF_M])
        # second end: the nearest road on the far side
        ry, rx = np.nonzero(rm)
        RP = np.stack([(rx + 0.5) * S - HALF_M, (ry + 0.5) * S - HALF_M], -1)
        v = RP - Pm
        far = (v @ (A - Pm)) < 0
        B = None
        if far.any():
            dd = np.hypot(*v[far].T)
            kb = int(np.argmin(dd))
            if dd[kb] < 7000.0:
                B = RP[far][kb]

        def path(a, b):
            n = max(3, int(np.linalg.norm(b - a) / 60.0))
            t = np.linspace(0, 1, n)
            P = a + (b - a) * t[:, None]
            nrm = np.array([-(b - a)[1], (b - a)[0]]) / max(np.linalg.norm(b - a), 1.0)
            ph1, ph2 = rng.uniform(0, 6.28, 2)
            L_ = np.linalg.norm(b - a)
            off = (np.sin(t * L_ / 900.0 + ph1) * 90.0 + np.sin(t * L_ / 340.0 + ph2) * 30.0) * np.sin(np.pi * t)
            P = P + nrm * off[:, None]
            ok = (T.height(P[:, 0], P[:, 1]) > 0.3).mean() > 0.97 and (T.mountain(P[:, 0], P[:, 1]) < 0.45).all()
            return P, ok

        PA, okA = path(A, Pm)
        if not okA:
            dr.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=255)     # unreachable: stop looking here
            continue
        segs = [PA]
        if B is not None:
            PB, okB = path(Pm, B)
            if okB:
                segs.append(PB[1:])
        Pk = np.concatenate(segs)
        out.append((f"country_{ncountry}", [tuple(p / 1000.0) for p in Pk], "rural"))
        draw(Pk, 3)
        ncountry += 1
    print(f"road_net: coast {ncoast}, bridges {nbr}, country {ncountry}", flush=True)
    return out
