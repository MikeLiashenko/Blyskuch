"""Road network, city blocks and building lots for the 64 km world + terrain grading.

  python Tools/world/gen_city.py

Reads  RawAssets/World/terrain4k.npy, masks4k.npz, rivers (via gen_terrain paths)
Writes RawAssets/World/city.json    roads (type, xyz polyline, width, bridge flags), intersections,
                                     blocks (pads), lots (building specs)
       RawAssets/World/grading.npz  height + weight at 8 m (applied by gen_final.py)
       RawAssets/World/preview_city.png
All coordinates in metres, x east, y south, origin map centre.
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
T0 = time.time()
RNG = np.random.default_rng(1234)

# road types: total width (m), lanes, sidewalk (m) per side, max grade, smoothing window (m)
ROAD_TYPES = {
    "highway": dict(width=30.0, lanes=6, sidewalk=0.0, grade=0.05, smooth=260.0, shoulder=4.0),
    "arterial": dict(width=20.0, lanes=4, sidewalk=4.0, grade=0.07, smooth=120.0, shoulder=1.0),
    "street": dict(width=13.0, lanes=2, sidewalk=3.5, grade=0.08, smooth=60.0, shoulder=0.5),
    "rural": dict(width=8.5, lanes=2, sidewalk=0.0, grade=0.11, smooth=90.0, shoulder=1.5),
}
# (legacy) block layout per zone kind: block size along u, v (m), street type inside, sidewalk ring (m)
ZONE_GRID = {
    "core": dict(bu=105, bv=105, street="street", ring=5.0),
    "deco": dict(bu=95, bv=150, street="street", ring=4.0),
    "resi": dict(bu=90, bv=185, street="street", ring=3.0),
    "beach": dict(bu=85, bv=150, street="street", ring=4.0),
    "port": dict(bu=170, bv=240, street="street", ring=2.0),
    "suburb": dict(bu=85, bv=230, street="street", ring=2.5),
}

RES8 = 8000           # 8 m analysis / grading grid over the 64 km map
PX8 = L.WORLD_KM * 1000 / RES8


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


# ------------------------------------------------------------------------------------ terrain access
class Terrain:
    def __init__(self):
        self.h = np.load(os.path.join(OUT, "terrain4k.npy"))
        self.res = self.h.shape[0]
        self.px = L.WORLD_KM * 1000 / self.res
        m = np.load(os.path.join(OUT, "masks4k.npz"))
        self.land = m["land"]
        self.U = m["mountain"].astype(np.float32)

    def idx(self, x, y):
        return ((np.asarray(y) + L.HALF * 1000) / self.px - 0.5, (np.asarray(x) + L.HALF * 1000) / self.px - 0.5)

    def height(self, x, y):
        iy, ix = self.idx(x, y)
        return ndi.map_coordinates(self.h, [np.atleast_1d(iy), np.atleast_1d(ix)], order=1, mode="nearest")

    def mountain(self, x, y):
        iy, ix = self.idx(x, y)
        return ndi.map_coordinates(self.U, [np.atleast_1d(iy), np.atleast_1d(ix)], order=1, mode="nearest")


def km_to_m(pts):
    return np.array(pts, np.float64) * 1000.0


def chaikin(P, it=3):
    for _ in range(it):
        Q = [P[0]]
        for a, b in zip(P[:-1], P[1:]):
            Q.append(0.75 * a + 0.25 * b)
            Q.append(0.25 * a + 0.75 * b)
        Q.append(P[-1])
        P = np.array(Q)
    return P


def resample(P, step):
    seg = np.hypot(*np.diff(P, axis=0).T)
    cum = np.concatenate([[0], np.cumsum(seg)])
    n = max(2, int(cum[-1] / step) + 1)
    s = np.linspace(0, cum[-1], n)
    return np.stack([np.interp(s, cum, P[:, 0]), np.interp(s, cum, P[:, 1])], -1), s


def smooth1d(z, win):
    if win < 3:
        return z
    k = np.ones(win) / win
    return np.convolve(np.pad(z, win // 2, mode="edge"), k, "valid")[:len(z)]


def grade_limit(z, s, g, fixed=None):
    z = z.copy()
    for _ in range(4):
        for i in range(1, len(z)):
            d = s[i] - s[i - 1]
            z[i] = np.clip(z[i], z[i - 1] - g * d, z[i - 1] + g * d)
        for i in range(len(z) - 2, -1, -1):
            d = s[i + 1] - s[i]
            z[i] = np.clip(z[i], z[i + 1] - g * d, z[i + 1] + g * d)
        if fixed is not None:
            z[fixed] = np.maximum(z[fixed], 0)
    return z


# ------------------------------------------------------------------------------------ roads
def water_mask8(T):
    """True where there is sea, a lake or a river channel (8 m grid)."""
    h8 = ndi.zoom(T.h, RES8 / T.res, order=1)
    water = h8 < 0.3
    for name, _p, w, _d in L.RIVERS:
        d, _ = G.polyline_dist_km(G.river_path(name), RES8)
        water |= d * 1000 < w / 2 + 4
    return water, h8


def build_road(T, name, pts_km, rtype, water8, mountain=False):
    """mountain=True: a terrain-routed mountain road (rural cross-section) that hugs the ground - short smoothing,
    12 % grade, ribs are cut and gullies filled by the grading; only big gaps get bridges, only real ridges tunnels."""
    spec = dict(ROAD_TYPES[rtype])
    if mountain:
        spec.update(smooth=40.0, grade=0.12)
    P = chaikin(km_to_m(pts_km), 4 if rtype == "highway" else 3)
    P, s = resample(P, 8.0)
    ground = T.height(P[:, 0], P[:, 1])
    iy = np.clip(((P[:, 1] + L.HALF * 1000) / PX8).astype(int), 0, RES8 - 1)
    ix = np.clip(((P[:, 0] + L.HALF * 1000) / PX8).astype(int), 0, RES8 - 1)
    wet = water8[iy, ix]
    wet = ndi.binary_dilation(wet, iterations=3)  # abutments
    win = int(spec["smooth"] / 8.0) | 1
    z = smooth1d(np.maximum(ground, 0.8), win)
    # bridges: keep a clearance over water, ramp up at the ends
    clear = 7.0 if rtype != "highway" else 9.0
    z = np.where(wet, np.maximum(z, clear), z)
    z = grade_limit(z, s, spec["grade"])
    z = smooth1d(z, max(3, win // 3) | 1)
    bridge = wet | (z - ground > (16.0 if mountain else 6.0))
    if mountain:
        bridge = ndi.binary_opening(bridge, iterations=2) | wet
    # tunnels: where the grade-limited road runs deep under a ridge, bore through instead of cutting a slot
    deep = (ground - z) > (40.0 if mountain else 18.0)
    deep = ndi.binary_opening(deep, iterations=2)          # ignore single-sample spikes
    tunnel = ndi.binary_closing(deep, iterations=6) & ~bridge
    return {"name": name, "type": rtype, "width": spec["width"], "lanes": spec["lanes"],
            "sidewalk": spec["sidewalk"], "x": P[:, 0], "y": P[:, 1], "z": z + 0.05, "bridge": bridge,
            "tunnel": tunnel, "ground": ground}


# ------------------------------------------------------------------------------------ city grid
# Zones are grouped into towns; every town has ONE street grid (single orientation, aligned
# blocks), arterials every 5th line. Block size is uniform; districts with longer blocks merge
# neighbouring cells, so streets always continue straight through the whole town.
TOWNS = [
    # name, zone indices, grid angle (deg, None = from the zone shape)
    ("Блискуч", [0, 1, 2, 3, 4, 5], 0.0),
    ("Нортфилд", [6], 0.0),
    ("Норт-Шор", [7, 8], None),
    ("Саут-Бич", [9, 10], None),
    ("Ривертон", [11], 0.0),
    ("Саутпорт", [12, 13], 0.0),
    ("Бэйвью", [14], None),
]
BLOCK = 100.0          # base block (m) between curbs incl. sidewalks
W_STREET = 13.0
W_ART = 20.0
ART_EVERY = 5
MERGE = {"core": (1, 1), "deco": (1, 2), "beach": (1, 2), "resi": (1, 2), "suburb": (1, 3), "port": (2, 2)}
RING = {"core": 5.0, "deco": 4.0, "beach": 4.0, "resi": 3.0, "suburb": 2.5, "port": 2.0}


def principal_angle(poly_m):
    P = np.array(poly_m)
    c = P - P.mean(0)
    w, v = np.linalg.eigh(c.T @ c)
    a = math.degrees(math.atan2(v[1, 1], v[0, 1])) % 90
    return a - 90 if a > 45 else a


def point_in_poly(x, y, poly):
    P = np.array(poly)
    x, y = np.asarray(x, float), np.asarray(y, float)
    inside = np.zeros(np.shape(x), bool)
    j = len(P) - 1
    for i in range(len(P)):
        xi, yi = P[i]
        xj, yj = P[j]
        inside ^= ((yi > y) != (yj > y)) & (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi)
        j = i
    return inside


def floors_at(x, y):
    best = 0.0
    for _name, (cx, cy), r, peak in L.CITY_CENTRES:
        d = math.hypot(x - cx * 1000, y - cy * 1000) / (r * 1000)
        best = max(best, peak * math.exp(-(d / 0.55) ** 2))
    return best


def smooth_var(x, y):
    """low-frequency 0..1 variation so neighbouring buildings have similar heights."""
    return 0.5 + 0.22 * math.sin(x / 310 + 1.3) * math.sin(y / 270 + 0.7) + 0.14 * math.sin((x + 0.6 * y) / 190 + 2.1)


def lines(lo, hi):
    """street centre-line positions and widths covering [lo, hi]."""
    pos, wid = [lo], [W_ART]
    i = 0
    while pos[-1] < hi:
        i += 1
        w = W_ART if i % ART_EVERY == 0 else W_STREET
        pos.append(pos[-1] + wid[-1] / 2 + BLOCK + w / 2)
        wid.append(w)
    return np.array(pos), np.array(wid)


def build_town(T, name, zone_ids, ang_deg, occ8, h8):
    polys = [(L.ZONES[i][0], km_to_m(L.PL(L.ZONES[i][1]))) for i in zone_ids]
    allp = np.concatenate([p for _k, p in polys])
    if ang_deg is None:
        ang_deg = principal_angle(allp)
    ang = math.radians(ang_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    c0 = allp.mean(0)
    R = np.array([[ca, -sa], [sa, ca]])
    loc = (allp - c0) @ R
    pu, wu = lines(loc[:, 0].min() - 60, loc[:, 0].max() + 60)
    pv, wv = lines(loc[:, 1].min() - 60, loc[:, 1].max() + 60)

    def tw(u, v):
        return (c0[0] + u * ca - v * sa, c0[1] + u * sa + v * ca)

    nu, nv = len(pu) - 1, len(pv) - 1
    kind = np.full((nu, nv), "", object)
    zc = np.zeros((nu, nv))
    for i in range(nu):
        for j in range(nv):
            u0, u1 = pu[i] + wu[i] / 2, pu[i + 1] - wu[i + 1] / 2
            v0, v1 = pv[j] + wv[j] / 2, pv[j + 1] - wv[j + 1] / 2
            pts = [tw(u, v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1), ((u0 + u1) / 2, (v0 + v1) / 2))]
            xs, ys = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
            k = ""
            for zk, poly in polys:
                if point_in_poly(xs[4], ys[4], poly):
                    k = zk
                    break
            if not k:
                continue
            iy = np.clip(((ys + L.HALF * 1000) / PX8).astype(int), 0, RES8 - 1)
            ix = np.clip(((xs + L.HALF * 1000) / PX8).astype(int), 0, RES8 - 1)
            if occ8[iy, ix].any():
                continue
            hz = h8[iy, ix]
            if hz.min() < 1.0 or hz.max() - hz.min() > 16:
                continue
            if k == "resi" and floors_at(xs[4], ys[4]) < 3.5:
                k = "suburb"
            kind[i, j] = k
            zc[i, j] = float(np.median(hz))
    keep = kind != ""
    # merge cells into blocks
    group = -np.ones((nu, nv), int)
    groups = []
    for i in range(nu):
        for j in range(nv):
            if not keep[i, j] or group[i, j] >= 0:
                continue
            mu, mv = MERGE[kind[i, j]]
            gi, gj = i - i % mu, j - j % mv
            cells = [(a, b) for a in range(gi, gi + mu) for b in range(gj, gj + mv)]
            ok = all(0 <= a < nu and 0 <= b < nv and keep[a, b] and kind[a, b] == kind[i, j] and group[a, b] < 0
                     for a, b in cells)
            ok = ok and all((a % ART_EVERY) != 0 for a in range(gi + 1, gi + mu)) and \
                all((b % ART_EVERY) != 0 for b in range(gj + 1, gj + mv))
            if not ok:
                cells, gi, gj, mu, mv = [(i, j)], i, j, 1, 1
            gid = len(groups)
            for a, b in cells:
                group[a, b] = gid
            groups.append(dict(i0=gi, i1=gi + mu, j0=gj, j1=gj + mv, kind=kind[i, j],
                               z=float(np.mean([zc[a, b] for a, b in cells]))))
    # streets: a segment on every grid edge between two different groups (at least one kept)
    node_used = set()

    def nz(i, j):
        zs = [zc[a, b] for a, b in ((i - 1, j - 1), (i, j - 1), (i - 1, j), (i, j))
              if 0 <= a < nu and 0 <= b < nv and keep[a, b]]
        return float(np.mean(zs)) if zs else None

    def gid_at(a, b):
        return group[a, b] if 0 <= a < nu and 0 <= b < nv else -1

    segs = []
    for i in range(nu + 1):              # lines of constant u
        for j in range(nv):
            gl, gr = gid_at(i - 1, j), gid_at(i, j)
            if (gl < 0 and gr < 0) or gl == gr:
                continue
            segs.append(("u", i, j))
    for j in range(nv + 1):              # lines of constant v
        for i in range(nu):
            ga, gb = gid_at(i, j - 1), gid_at(i, j)
            if (ga < 0 and gb < 0) or ga == gb:
                continue
            segs.append(("v", i, j))
    roads = []
    for d, i, j in segs:
        if d == "u":
            a, b = (i, j), (i, j + 1)
            p0, p1 = tw(pu[i], pv[j] + wv[j] / 2), tw(pu[i], pv[j + 1] - wv[j + 1] / 2)
            w = wu[i]
        else:
            a, b = (i, j), (i + 1, j)
            p0, p1 = tw(pu[i] + wu[i] / 2, pv[j]), tw(pu[i + 1] - wu[i + 1] / 2, pv[j])
            w = wv[j]
        za, zb = nz(*a), nz(*b)
        za = zb if za is None else za
        zb = za if zb is None else zb
        node_used.update([a, b])
        art = w > W_STREET + 1
        roads.append({"name": "", "type": "arterial" if art else "street", "width": float(w), "lanes": 4 if art else 2,
                      "sidewalk": 0.0, "x": [p0[0], p1[0]], "y": [p0[1], p1[1]], "z": [za + 0.05, zb + 0.05],
                      "bridge": [False, False]})
    inter = []
    for (i, j) in node_used:
        z = nz(i, j)
        if z is None:
            continue
        x, y = tw(pu[i], pv[j])
        inter.append({"x": x, "y": y, "z": z + 0.05, "su": float(wu[i]), "sv": float(wv[j]), "yaw": ang_deg})
    blocks = []
    for g in groups:
        u0, u1 = pu[g["i0"]] + wu[g["i0"]] / 2, pu[g["i1"]] - wu[g["i1"]] / 2
        v0, v1 = pv[g["j0"]] + wv[g["j0"]] / 2, pv[g["j1"]] - wv[g["j1"]] / 2
        g.update(u0=u0, u1=u1, v0=v0, v1=v1)
        blocks.append({"poly": [tw(u, v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))], "z": g["z"] + 0.15,
                       "kind": g["kind"], "ring": RING[g["kind"]], "yaw": ang_deg, "park": False, "town": name,
                       "_g": g})
    return dict(name=name, ang=ang_deg, tw=tw, roads=roads, inter=inter, blocks=blocks)


# ------------------------------------------------------------------------------------ lots / buildings
def lots_for_block(town, b, rng):
    g = b["_g"]
    kind, tw, a = g["kind"], town["tw"], town["ang"]
    ring = RING[kind]
    U0, V0, U1, V1 = g["u0"] + ring, g["v0"] + ring, g["u1"] - ring, g["v1"] - ring
    W, D = U1 - U0, V1 - V0
    z = g["z"] + 0.15
    out = []

    def add(lu0, lv0, lu1, lv1, face, k, floors, along_v=True):
        x, y = tw((lu0 + lu1) / 2, (lv0 + lv1) / 2)
        # w = facade length, d = depth; face = direction the front looks at (deg, UE yaw)
        w, d = (lv1 - lv0, lu1 - lu0) if along_v else (lu1 - lu0, lv1 - lv0)
        out.append({"x": round(x, 2), "y": round(y, 2), "z": round(z, 2), "w": round(w, 2), "d": round(d, 2),
                    "yaw": round((a + face) % 360, 2), "kind": k, "floors": int(max(1, round(floors))),
                    "seed": int(rng.integers(0, 1 << 30))})

    def fl_at(lu0, lv0, lu1, lv1, spread=0.12):
        x, y = tw((lu0 + lu1) / 2, (lv0 + lv1) / 2)
        return floors_at(x, y) * (0.72 + 0.56 * smooth_var(x, y)) * (1 + rng.uniform(-spread, spread))

    if kind == "core":
        f = fl_at(U0, V0, U1, V1, 0.05)
        if f > 28 and rng.random() < 0.55:
            add(U0, V0, U1, V1, 180 if rng.random() < 0.5 else 0, "tower", f, along_v=False)
            return out
        hu, hv = (U0 + U1) / 2, (V0 + V1) / 2
        for (a0, a1, fu) in ((U0, hu, 180), (hu, U1, 0)):
            for (b0, b1) in ((V0, hv), (hv, V1)):
                f = fl_at(a0, b0, a1, b1)
                k = "tower" if f > 16 else ("office" if f > 7 else "midrise")
                add(a0 + 1, b0 + 1, a1 - 1, b1 - 1, fu, k, f)
        return out
    if kind == "port":
        n = 2 if D > 150 else 1
        for k in range(n):
            b0 = V0 + k * D / n
            add(U0 + 6, b0 + 6, U1 - 6, b0 + D / n - 6, 180, "warehouse", 1 + rng.integers(1, 3))
        return out
    if kind == "beach":
        n = max(1, int(D / 60))
        for k in range(n):
            b0 = V0 + k * D / n
            f = max(5, fl_at(U0, b0, U1, b0 + D / n, 0.2))
            add(U0 + 2, b0 + 3, U1 - 2, b0 + D / n - 3, 0, "condo" if f > 10 else "hotel", f, along_v=False)
        return out
    front = {"suburb": (17, 23), "resi": (24, 40), "deco": (15, 24)}[kind]
    n = max(1, int(D / rng.uniform(*front)))
    for lu0, lu1, face in ((U0, U0 + W / 2, 180), (U0 + W / 2, U1, 0)):
        for k in range(n):
            b0 = V0 + k * D / n
            b1 = b0 + D / n
            if kind == "suburb":
                add(lu0, b0, lu1, b1, face, "house", 1 + (rng.random() < 0.4))
            elif kind == "deco":
                add(lu0 + 0.5, b0 + 0.3, lu1 - 0.5, b1 - 0.3, face, "deco", int(np.clip(fl_at(lu0, b0, lu1, b1, 0.3), 2, 5)))
            else:
                f = max(2, fl_at(lu0, b0, lu1, b1, 0.2))
                add(lu0 + 0.5, b0 + 0.5, lu1 - 0.5, b1 - 0.5, face, "apartment" if f < 9 else "midrise", f)
    return out


# ------------------------------------------------------------------------------------ grading
# ------------------------------------------------------------------------------------ weather station
# Storm center compound (Tools/city/weather.py site()): builder frame x along the office front, y back from it
# (front looks -y), placed with UE local = (-by, -bx). Its paved yard and buildings need this builder rectangle flat.
WX_PAD = (-24.0, -30.0, 76.0, 41.0)
WX_CENTRE = (26.0, 5.5)
WX_ENTRY = (26.0, -34.0)      # where the access road meets the yard (in front of the parking lot)


def wx_to_world(site, bx, by):
    ox, oy, yaw = site["x"], site["y"], math.radians(site["yaw"])
    lx, ly = -by, -bx
    return ox + lx * math.cos(yaw) - ly * math.sin(yaw), oy + lx * math.sin(yaw) + ly * math.cos(yaw)


def weather_site(T, roads):
    """A natural shoulder for the storm center near layout.WEATHER_STATION: the gentlest, smoothest spot of the
    mountainside (a plane fitted over the compound), away from the roads, front looking down the valley."""
    cx, cy = L.WEATHER_STATION[0] * 1000.0, L.WEATHER_STATION[1] * 1000.0
    rx = np.concatenate([np.asarray(r["x"]) for r in roads])
    ry = np.concatenate([np.asarray(r["y"]) for r in roads])
    from scipy.spatial import cKDTree
    rtree = cKDTree(np.stack([rx, ry], -1))
    off = np.linspace(-56.0, 56.0, 9)
    ox, oy = np.meshgrid(off, off)
    ox, oy = ox.ravel(), oy.ravel()
    best = None
    A = np.stack([ox, oy, np.ones_like(ox)], -1)
    for step, R, (bx0, by0) in ((40.0, 1500.0, (cx, cy)), (8.0, 60.0, (None, None))):
        if by0 is None:
            bx0, by0 = best[1], best[2]
        for gx in np.arange(bx0 - R, bx0 + R + 1.0, step):
            for gy in np.arange(by0 - R, by0 + R + 1.0, step):
                dist = math.hypot(gx - cx, gy - cy)
                if dist > 1600.0 or rtree.query([gx, gy])[0] < 95.0:
                    continue
                z = T.height(gx + ox, gy + oy)
                if z.min() < 600.0:
                    continue
                # cut / fill a horizontal yard would need here, plus a little pull toward the map point
                score = float(np.std(z)) + dist / 1500.0
                if best is None or score < best[0]:
                    coef, *_ = np.linalg.lstsq(A, z, rcond=None)
                    best = (score, gx, gy, coef, math.hypot(coef[0], coef[1]), float(np.std(z)))
    _s, gx, gy, coef, slope, rough = best
    yaw = math.degrees(math.atan2(-coef[1], -coef[0])) if slope > 1e-3 else 0.0   # front looks downhill
    site = {"x": 0.0, "y": 0.0, "yaw": yaw}
    # origin so that the compound centre lands on the chosen spot
    c = wx_to_world(site, *WX_CENTRE)
    site["x"], site["y"] = gx - c[0], gy - c[1]
    # pad height: median of the ground under the yard (cut and fill balance)
    bx = np.linspace(WX_PAD[0], WX_PAD[2], 12)
    by = np.linspace(WX_PAD[1], WX_PAD[3], 9)
    pts = np.array([wx_to_world(site, a, b) for a in bx for b in by])
    site["z"] = float(np.median(T.height(pts[:, 0], pts[:, 1]))) + 0.15
    log(f"weather station: slope {slope:.3f} cut/fill rms {rough:.1f} m at {gx:.0f},{gy:.0f} z {site['z']:.0f} yaw {yaw:.0f}"
        f" ({math.hypot(gx - cx, gy - cy):.0f} m from the map point)")
    return site


def weather_access(T, roads, site, water8):
    """Access road from the nearest regional road to the station's yard, routed over the terrain."""
    import mountain_roads as MR
    ex, ey = wx_to_world(site, *WX_ENTRY)
    best = None
    for r in roads:
        if r.get("town") or r["type"] == "highway":
            continue
        x, y = np.asarray(r["x"]), np.asarray(r["y"])
        br = np.asarray(r["bridge"], bool) | np.asarray(r.get("tunnel", np.zeros(len(x), bool)), bool)
        d = np.hypot(x - ex, y - ey) + br * 1e6
        i = int(np.argmin(d))
        if best is None or d[i] < best[0]:
            best = (d[i], x[i], y[i])
    _d, sx, sy = best
    # last 30 m straight into the yard, perpendicular to the front
    fx, fy = wx_to_world(site, WX_ENTRY[0], WX_ENTRY[1] - 30.0)
    P = MR.route(T, [(sx, sy), (fx, fy)], max_grade=0.10)
    P = np.vstack([P, [(ex, ey)]])
    r = build_road(T, "weather_access", P / 1000.0, "rural", water8, mountain=True)
    # ease the road onto the pad height over its last 150 m
    s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(r["x"]), np.diff(r["y"])))])
    t = np.clip((s - (s[-1] - 150.0)) / 150.0, 0, 1)
    t = t * t * (3 - 2 * t)
    r["z"] = r["z"] * (1 - t) + (site["z"] + 0.05) * t
    r["bridge"] = np.asarray(r["bridge"], bool) & (t < 0.5)
    r["tunnel"] = np.asarray(r["tunnel"], bool) & (t < 0.5)
    log(f"weather access road {s[-1]:.0f} m")
    return r


def pad_grading(tgt, wgt, h8, site):
    """Flatten the station yard (rotated rectangle) with natural cut / fill slopes around it."""
    yaw = math.radians(site["yaw"])
    cx, cy = wx_to_world(site, *WX_CENTRE)
    R = 140.0
    i0 = int((cy - R + L.HALF * 1000) / PX8)
    j0 = int((cx - R + L.HALF * 1000) / PX8)
    n = int(2 * R / PX8)
    ii, jj = np.mgrid[i0:i0 + n, j0:j0 + n]
    X = (jj + 0.5) * PX8 - L.HALF * 1000
    Y = (ii + 0.5) * PX8 - L.HALF * 1000
    dx, dy = X - site["x"], Y - site["y"]
    lx = dx * math.cos(yaw) + dy * math.sin(yaw)
    ly = -dx * math.sin(yaw) + dy * math.cos(yaw)
    bx, by = -ly, -lx
    ex = np.maximum(np.maximum(WX_PAD[0] - bx, bx - WX_PAD[2]), 0)
    ey = np.maximum(np.maximum(WX_PAD[1] - by, by - WX_PAD[3]), 0)
    d = np.hypot(ex, ey)
    hh = h8[i0:i0 + n, j0:j0 + n]
    emb = np.clip(np.abs(hh - site["z"]) * 1.7, 8.0, 60.0)
    w = G.smoothstep(emb, 0.0, d).astype(np.float32)
    sel = w > wgt[i0:i0 + n, j0:j0 + n]
    tgt[i0:i0 + n, j0:j0 + n] = np.where(sel, site["z"] - 0.1, tgt[i0:i0 + n, j0:j0 + n])
    wgt[i0:i0 + n, j0:j0 + n] = np.maximum(wgt[i0:i0 + n, j0:j0 + n], w)


def grade(T, roads, blocks, h8):
    log("grading")
    tgt = np.zeros((RES8, RES8), np.float32)
    wgt = np.zeros((RES8, RES8), np.float32)
    # roads: seed centre samples, EDT with indices gives the nearest sample's height/width
    seed = np.ones((RES8, RES8), bool)
    zmap = np.zeros((RES8, RES8), np.float32)
    hwm = np.zeros((RES8, RES8), np.float32)
    for r in roads:
        x, y, z = np.asarray(r["x"]), np.asarray(r["y"]), np.asarray(r["z"])
        br = np.asarray(r["bridge"], bool) | np.asarray(r.get("tunnel", np.zeros(len(x), bool)), bool)
        if len(x) == 2:  # straight street segment: densify
            n = max(2, int(math.hypot(x[1] - x[0], y[1] - y[0]) / 4))
            t = np.linspace(0, 1, n)
            x, y, z = x[0] + (x[1] - x[0]) * t, y[0] + (y[1] - y[0]) * t, z[0] + (z[1] - z[0]) * t
            br = np.zeros(n, bool)
        sel = ~br
        ix = np.clip(((x[sel] + L.HALF * 1000) / PX8).astype(int), 0, RES8 - 1)
        iy = np.clip(((y[sel] + L.HALF * 1000) / PX8).astype(int), 0, RES8 - 1)
        seed[iy, ix] = False
        zmap[iy, ix] = z[sel] - 0.12
        hwm[iy, ix] = np.maximum(hwm[iy, ix], r["width"] / 2 + 2.0 + r.get("sidewalk", 0.0))
    d, (ny, nx) = ndi.distance_transform_edt(seed, return_indices=True)
    d = d.astype(np.float32) * PX8
    zz = zmap[ny, nx]
    hw = hwm[ny, nx]
    emb = np.clip(np.abs(h8 - zz) * 1.6, 6.0, 70.0)
    w = G.smoothstep(hw + emb, hw, d).astype(np.float32)
    w = np.where(h8 < -0.5, 0, w)
    tgt = zz
    wgt = w
    # city block pads
    img = Image.new("F", (RES8, RES8), 0)
    msk = Image.new("L", (RES8, RES8), 0)
    dr, dm = ImageDraw.Draw(img), ImageDraw.Draw(msk)
    for b in blocks:
        poly = [((x + L.HALF * 1000) / PX8, (y + L.HALF * 1000) / PX8) for x, y in b["poly"]]
        dr.polygon(poly, fill=float(b["z"]) - 0.1)
        dm.polygon(poly, fill=255)
    bz = np.asarray(img, np.float32)
    bm = np.asarray(msk, np.float32) / 255
    bm_s = ndi.gaussian_filter(bm, 2.5)
    bz_s = ndi.gaussian_filter(bz, 2.5) / np.maximum(bm_s, 1e-3)
    bw = np.clip(bm_s * 1.8, 0, 1)
    tgt = np.where(bw > wgt, bz_s, tgt)
    wgt = np.maximum(wgt, bw)
    # airport: flat apron and runways
    ap = Image.new("L", (RES8, RES8), 0)
    da = ImageDraw.Draw(ap)
    pts = [((x * 1000 + L.HALF * 1000) / PX8, (y * 1000 + L.HALF * 1000) / PX8) for x, y in L.AIRPORT["apron"]]
    da.polygon(pts, fill=255)
    for (a, b) in L.AIRPORT["runways"]:
        da.line([((a[0] * 1000 + L.HALF * 1000) / PX8, (a[1] * 1000 + L.HALF * 1000) / PX8),
                 ((b[0] * 1000 + L.HALF * 1000) / PX8, (b[1] * 1000 + L.HALF * 1000) / PX8)], fill=255, width=int(90 / PX8))
    am = ndi.gaussian_filter(np.asarray(ap, np.float32) / 255, 4)
    az = float(np.median(h8[np.asarray(ap) > 0])) if (np.asarray(ap) > 0).any() else 5.0
    tgt = np.where(am > wgt, az, tgt)
    wgt = np.maximum(wgt, np.clip(am * 1.5, 0, 1))
    return tgt.astype(np.float32), wgt.astype(np.float32), az


# ------------------------------------------------------------------------------------ main
def main():
    T = Terrain()
    log("water / occupancy")
    water8, h8 = water_mask8(T)
    roads = []
    for name, pts in L.HIGHWAYS:
        roads.append(build_road(T, name, pts, "highway", water8))
    for name, pts in L.ROADS:
        roads.append(build_road(T, name, pts, "arterial" if name.startswith("city") or name == "east_link" else "rural", water8))
    # secondary network: coast roads, island bridges, country roads (Tools/world/road_net.py)
    import road_net
    plan0 = json.load(open(os.path.join(OUT, "town_plan.json"), encoding="utf-8"))
    for name, pts, rt in road_net.extra_roads(T, roads, plan0, np.load(os.path.join(OUT, "urban4k.npy")).astype(np.float32)):
        roads.append(build_road(T, name, pts, rt, water8))
    # mountain roads: terrain-routed serpentines (Tools/world/mountain_roads.py)
    import mountain_roads as MR
    for name, pts, rt in MR.routed_roads(T):
        r = build_road(T, name, pts, rt, water8, mountain=True)
        roads.append(r)
        log(f"mountain road {name}: {len(r['x']) * 8 / 1000:.1f} km, bridges {int(np.sum(r['bridge']))}, tunnels {int(np.sum(r['tunnel']))} samples")
    wx_site = weather_site(T, roads)
    roads.append(weather_access(T, roads, wx_site, water8))
    log("roads", len(roads))
    st =(L.STADIUM[0] * 1000, L.STADIUM[1] * 1000, L.STADIUM[2] * 1000)
    # regional roads + airport grading, then the organic towns (Tools/world/town_plan.py) on top
    reg_t, reg_w, az = grade(T, roads, [], h8)
    pad_grading(reg_t, reg_w, h8, wx_site)
    import town_mesh as TM
    plan = json.load(open(os.path.join(OUT, "town_plan.json"), encoding="utf-8"))
    S = TM.Surface(h8, PX8, reg_t, reg_w)
    troads, blocks, lots, (zt, wt), urban, ntri = TM.build(plan, S, OUT)
    roads.extend(troads)
    inter = []
    tgt = np.where(wt > reg_w, zt, reg_t)
    wgt = np.maximum(reg_w, wt)
    np.savez_compressed(os.path.join(OUT, "grading.npz"), height=tgt.astype(np.float32), weight=wgt.astype(np.float16), res=RES8)
    np.save(os.path.join(OUT, "urban4k.npy"), urban.astype(np.float16))
    log("towns: streets", len(troads), "blocks", len(blocks), "lots", len(lots), "kerb/sidewalk tris", ntri)

    def jl(a):
        return [round(float(v), 2) for v in a]

    data = {"roads": [{"name": r.get("name", ""), "type": r["type"], "width": r["width"], "lanes": r["lanes"],
                       "sidewalk": r.get("sidewalk", 0.0), "x": jl(r["x"]), "y": jl(r["y"]), "z": jl(r["z"]),
                       "bridge": [bool(b) for b in r["bridge"]],
                       "tunnel": [bool(b) for b in r.get("tunnel", [False] * len(r["x"]))],
                       "town": bool(r.get("town", False)), "jn": [bool(v) for v in r.get("jn", [False, False])]} for r in roads],
            "intersections": inter, "blocks": blocks, "lots": lots,
            "airport": {"z": az, "runways": [[list(a), list(b)] for a, b in L.AIRPORT["runways"]],
                        "apron": [list(p) for p in L.AIRPORT["apron"]]},
            "stadium": list(st),
            "weather": wx_site}
    json.dump(data, open(os.path.join(OUT, "city.json"), "w"))
    preview(roads, blocks, lots)
    log("done")


def preview(roads, blocks, lots):
    # zoomed preview of the main city
    x0, y0, x1, y1 = -13000, -9000, 3000, 3000
    S = 2048 / (x1 - x0)
    img = Image.new("RGB", (2048, int((y1 - y0) * S)), (40, 70, 40))
    dr = ImageDraw.Draw(img)
    f = lambda x, y: ((x - x0) * S, (y - y0) * S)  # noqa: E731
    for b in blocks:
        dr.polygon([f(*p) for p in b["poly"]], fill=(70, 120, 60) if b["park"] else (150, 150, 150))
    for r in roads:
        pts = [f(x, y) for x, y in zip(r["x"], r["y"])]
        col = (230, 200, 60) if r["type"] == "highway" else (40, 40, 40)
        dr.line(pts, fill=col, width=max(1, int(r["width"] * S)))
    for lt in lots:
        c = int(np.clip(235 - lt["floors"] * 3, 20, 235))
        a = math.radians(lt["yaw"])
        fx, fy = math.cos(a), math.sin(a)
        hw, hd = lt["w"] * 0.42, lt["d"] * 0.42
        pts = [(lt["x"] + sx * hd * fx - sy * hw * fy, lt["y"] + sx * hd * fy + sy * hw * fx) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        dr.polygon([f(*p) for p in pts], fill=(c, c, 255))
    img.save(os.path.join(OUT, "preview_city.png"))


if __name__ == "__main__":
    main()
