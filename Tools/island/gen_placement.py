"""Bliskuch Island: street grids, buildings, vegetation, roads and final terrain.

Reads RawAssets/Island (from gen_island.py) and RawAssets/Meshes/bounds.json, writes:
  RawAssets/Island/height_final.r16    terrain with carved roads + building pads (landscape import)
  RawAssets/Island/T_IslandColor_Final.png  macro colour with roads / plazas painted
  RawAssets/Island/placements.csv      mesh,x,y,z,yaw,scale  (UE cm / degrees)
  RawAssets/Island/roads.json          road / block / river geometry for blender_roads.py (metres)
  RawAssets/Island/preview_placement.png
  Source/Blyskuch/Private/Island/IslandPlaces.inl   named places for the viewer HUD

World frame (metres): X = east (map x), Y = south (map y), origin at map centre. UE uses the same
axes (X forward, Y right) in centimetres, so the conversion is just *100.
"""
import os, sys, json, math, random
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import layout as L
from imgutil import gaussian_blur, smoothstep

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
IN = os.path.join(ROOT, "RawAssets", "Island")
N = 4081
SP = 2.0
WORLD = (N - 1) * SP
HALF = WORLD / 2
PX = WORLD / L.MAP_PX
Z_SCALE_CM = 500.0
rng = random.Random(1234)
nrng = np.random.default_rng(1234)

# ------------------------------------------------------------------------------------------ data
M = np.load(os.path.join(IN, "masks.npz"))
LAND = M["land"]
R = LAND.shape[0]
RPX = WORLD / R
D_IN = M["d_in"]
ZONE = M["zone"]
FOREST = M["forest"]
MEADOW = M["meadow"]
RIVER = M["river"]
AIRPORT = M["airport"]
H = np.load(os.path.join(IN, "height_m.npy")).astype(np.float64)
BOUNDS = json.load(open(os.path.join(ROOT, "RawAssets", "Meshes", "bounds.json")))


def ue_bounds(name):
    """Blender bounds -> UE local bounds (FBX import flips Y)."""
    x0, y0, z0, x1, y1, z1 = BOUNDS[name]
    return x0, -y1, z0, x1, -y0, z1


def px2w(p):
    return (p[0] * PX - HALF, p[1] * PX - HALF)


def r_idx(x, y):
    i = np.clip(((np.asarray(x) + HALF) / RPX).astype(int), 0, R - 1)
    j = np.clip(((np.asarray(y) + HALF) / RPX).astype(int), 0, R - 1)
    return j, i


def at(arr, x, y):
    j, i = r_idx(x, y)
    return arr[j, i]


def hz(x, y, Hm=None):
    Hm = H if Hm is None else Hm
    u = np.clip((np.asarray(x, float) + HALF) / SP, 0, N - 1.001)
    v = np.clip((np.asarray(y, float) + HALF) / SP, 0, N - 1.001)
    i, j = u.astype(int), v.astype(int)
    fu, fv = u - i, v - j
    return (Hm[j, i] * (1 - fu) * (1 - fv) + Hm[j, i + 1] * fu * (1 - fv)
            + Hm[j + 1, i] * (1 - fu) * fv + Hm[j + 1, i + 1] * fu * fv)


def point_in_poly(x, y, poly):
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    inside = np.zeros(x.shape, bool)
    n = len(poly)
    for k in range(n):
        x1, y1 = poly[k]
        x2, y2 = poly[(k + 1) % n]
        cond = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1)
        inside ^= cond
    return inside


# slope (rise/run) at working res
gy, gx = np.gradient(gaussian_blur(M["height"].astype(np.float32), 1.0), RPX)
SLOPE = np.sqrt(gx * gx + gy * gy)
# coast direction: towards the sea = -grad(d_in)
cgy, cgx = np.gradient(gaussian_blur(D_IN.astype(np.float32), 4.0))

# ------------------------------------------------------------------------------------------ occupancy (2 m grid)
OCC = Image.new("L", (N, N), 0)
OCC_D = ImageDraw.Draw(OCC)
occ_arr = None


def occ_poly(pts, val=255):
    global occ_arr
    OCC_D.polygon([((x + HALF) / SP, (y + HALF) / SP) for x, y in pts], fill=val)
    occ_arr = None


def occ_line(pts, width, val=255):
    global occ_arr
    OCC_D.line([((x + HALF) / SP, (y + HALF) / SP) for x, y in pts], fill=val, width=max(1, int(width / SP)))
    occ_arr = None


def occupied(x, y):
    global occ_arr
    if occ_arr is None:
        occ_arr = np.asarray(OCC)
    i = np.clip(((np.asarray(x) + HALF) / SP).astype(int), 0, N - 1)
    j = np.clip(((np.asarray(y) + HALF) / SP).astype(int), 0, N - 1)
    return occ_arr[j, i] > 0


def rect_pts(cx, cy, hx, hy, yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    out = []
    for lx, ly in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)):
        out.append((cx + lx * c - ly * s, cy + lx * s + ly * c))
    return out


# ------------------------------------------------------------------------------------------ instances
INST = {}       # mesh -> list of (x, y, z|None, yaw_deg, scale)
PADS = []       # (poly, z or None) building pads to flatten
BUILDINGS = []  # (mesh, x, y, yaw, poly) -> z resolved after terrain finalisation


def footprint(mesh, x, y, yaw, margin=0.0):
    x0, y0, _, x1, y1, _ = ue_bounds(mesh)
    cxl, cyl = (x0 + x1) / 2, (y0 + y1) / 2
    c, s = math.cos(yaw), math.sin(yaw)
    wx, wy = x + cxl * c - cyl * s, y + cxl * s + cyl * c
    return rect_pts(wx, wy, (x1 - x0) / 2 + margin, (y1 - y0) / 2 + margin, yaw)


def fits(mesh, x, y, yaw, margin=2.0, need_land=True):
    poly = footprint(mesh, x, y, yaw, margin)
    xs = np.array([p[0] for p in poly] + [x])
    ys = np.array([p[1] for p in poly] + [y])
    # sample interior grid too
    a, b, c, d = poly[0], poly[1], poly[2], poly[3]
    for u in (0.25, 0.5, 0.75):
        for v in (0.25, 0.5, 0.75):
            px_ = a[0] + (b[0] - a[0]) * u + (d[0] - a[0]) * v
            py_ = a[1] + (b[1] - a[1]) * u + (d[1] - a[1]) * v
            xs = np.append(xs, px_)
            ys = np.append(ys, py_)
    if occupied(xs, ys).any():
        return False
    if need_land and ((~at(LAND, xs, ys)).any() or (at(RIVER, xs, ys) > 0).any() or (at(D_IN, xs, ys) < 6).any()):
        return False
    return True


def place_building(mesh, x, y, yaw, base=None, pad=True):
    """Place a building with its bounds centre at the given pivot-relative position (pivot = x,y)."""
    poly = footprint(mesh, x, y, yaw, 0.0)
    occ_poly(footprint(mesh, x, y, yaw, 1.5))
    BUILDINGS.append([mesh, x, y, yaw, poly, base])
    if pad:
        PADS.append((footprint(mesh, x, y, yaw, 2.5), base))


def place_centered(mesh, cx, cy, yaw, base=None, pad=True):
    """Place so that the mesh's bounds centre lands at (cx, cy)."""
    x0, y0, _, x1, y1, _ = ue_bounds(mesh)
    lx, ly = (x0 + x1) / 2, (y0 + y1) / 2
    c, s = math.cos(yaw), math.sin(yaw)
    px_, py_ = cx - (lx * c - ly * s), cy - (lx * s + ly * c)
    place_building(mesh, px_, py_, yaw, base, pad)
    return px_, py_


def add(mesh, x, y, yaw_deg, scale=1.0, z=None):
    INST.setdefault(mesh, []).append([x, y, z, yaw_deg, scale])


def yaw_facing(fx, fy):
    """Yaw (rad) that turns local +Y towards world direction (fx, fy)."""
    return math.atan2(-fx, fy)


# ------------------------------------------------------------------------------------------ roads
ROADS = []      # dict(kind, width, pts=[[x,y]], z=[...] later, bridge=[...])
BLOCKS = []     # dict(poly=[(x,y)*4], kind, full)


def densify(pts, step):
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        d = math.dist(a, b)
        n = max(1, int(d / step))
        for k in range(1, n + 1):
            t = k / n
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def chaikin(pts, it=3):
    for _ in range(it):
        out = [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            out.append((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]))
            out.append((0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))
        out.append(pts[-1])
        pts = out
    return pts


def add_road(pts, width, kind):
    pts = densify(pts, 4.0)
    ROADS.append({"kind": kind, "width": width, "pts": pts})
    occ_line(pts, width + 3)


# ------------------------------------------------------------------------------------------ city
TOWERS_CORE = ["SM_Office_A", "SM_Office_B", "SM_Office_C", "SM_Office_D", "SM_Condo_C", "SM_Condo_B", "SM_Hotel_C"]
TOWERS_BEACH = ["SM_Condo_A", "SM_Condo_B", "SM_Condo_C", "SM_Condo_D", "SM_Condo_E", "SM_Hotel_A", "SM_Hotel_B", "SM_Hotel_C"]
DECO = ["SM_Deco_Pink", "SM_Deco_Mint", "SM_Deco_Yellow", "SM_Deco_Blue", "SM_Deco_Peach"]
HOUSES = ["SM_House_A", "SM_House_B", "SM_House_C", "SM_House_D"]
PALMS = ["SM_Palm_A", "SM_Palm_B", "SM_Palm_C"]
BROAD = ["SM_Tree_Broad_A", "SM_Tree_Broad_B", "SM_Tree_Broad_C"]
CONIFER = ["SM_Conifer_A", "SM_Conifer_B", "SM_Conifer_C"]

ZONE_GRID = {  # block along u, block along v, street width, sidewalk ring
    "core": (125.0, 95.0, 15.0, 5.0),
    "deco": (115.0, 62.0, 12.0, 4.0),
    "resi": (110.0, 62.0, 10.0, 2.5),
    "port": (170.0, 110.0, 14.0, 0.0),
}


def zone_angle(poly):
    xs = np.array([p[0] for p in poly])
    ys = np.array([p[1] for p in poly])
    # rasterised PCA (vertices alone are biased)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    gxs, gys = np.meshgrid(np.linspace(x0, x1, 60), np.linspace(y0, y1, 60))
    m = point_in_poly(gxs, gys, poly)
    px_, py_ = gxs[m], gys[m]
    cov = np.cov(np.vstack([px_ - px_.mean(), py_ - py_.mean()]))
    w, v = np.linalg.eigh(cov)
    major = v[:, np.argmax(w)]
    ang = math.atan2(major[1], major[0])
    # snap near-cardinal angles so downtown reads as a clean grid
    q = round(ang / (math.pi / 2)) * (math.pi / 2)
    if abs(ang - q) < math.radians(12):
        ang = q
    return ang, px_.mean(), py_.mean()


def build_zone(kind, poly_px, idx):
    poly = [px2w(p) for p in poly_px]
    th, cx, cy = zone_angle(poly)
    eu = (math.cos(th), math.sin(th))
    ev = (-math.sin(th), math.cos(th))
    to_w = lambda u, v: (cx + u * eu[0] + v * ev[0], cy + u * eu[1] + v * ev[1])
    us = [(p[0] - cx) * eu[0] + (p[1] - cy) * eu[1] for p in poly]
    vs = [(p[0] - cx) * ev[0] + (p[1] - cy) * ev[1] for p in poly]
    BU, BV, SW, RING = ZONE_GRID[kind]
    ou, ov = rng.uniform(0, BU), rng.uniform(0, BV)
    ku0, ku1 = int(math.floor((min(us) - ou) / BU)) - 1, int(math.ceil((max(us) - ou) / BU)) + 1
    kv0, kv1 = int(math.floor((min(vs) - ov) / BV)) - 1, int(math.ceil((max(vs) - ov) / BV)) + 1

    def ok(x, y):
        x, y = np.asarray(x), np.asarray(y)
        return point_in_poly(x, y, poly) & at(LAND, x, y) & (at(RIVER, x, y) < 0.5) & (at(D_IN, x, y) > 10)

    # streets: lines of constant u and constant v, cut into runs that stay inside the zone
    def street_runs(fixed, along0, along1, is_u):
        ts = np.arange(along0, along1, 4.0)
        pts = [to_w(fixed, t) if is_u else to_w(t, fixed) for t in ts]
        good = ok([p[0] for p in pts], [p[1] for p in pts])
        run = []
        for p, g in zip(pts, good):
            if g:
                run.append(p)
            else:
                if len(run) * 4 >= 50:
                    add_road(run, SW, "street")
                run = []
        if len(run) * 4 >= 50:
            add_road(run, SW, "street")

    for k in range(ku0, ku1 + 1):
        street_runs(ou + k * BU, min(vs) - BV, max(vs) + BV, True)
    for k in range(kv0, kv1 + 1):
        street_runs(ov + k * BV, min(us) - BU, max(us) + BU, False)

    # blocks
    for a in range(ku0, ku1):
        for b in range(kv0, kv1):
            u0, u1 = ou + a * BU + SW / 2, ou + (a + 1) * BU - SW / 2
            v0, v1 = ov + b * BV + SW / 2, ov + (b + 1) * BV - SW / 2
            cs = [to_w(u0, v0), to_w(u1, v0), to_w(u1, v1), to_w(u0, v1)]
            mids = [to_w((u0 + u1) / 2, (v0 + v1) / 2), to_w((u0 + u1) / 2, v0), to_w((u0 + u1) / 2, v1), to_w(u0, (v0 + v1) / 2), to_w(u1, (v0 + v1) / 2)]
            test = cs + mids
            if not ok([p[0] for p in test], [p[1] for p in test]).all():
                continue
            fill_block(kind, th, to_w, u0, u1, v0, v1, RING, eu, ev)


def fill_block(kind, th, to_w, u0, u1, v0, v1, ring, eu, ev):
    corners = [to_w(u0, v0), to_w(u1, v0), to_w(u1, v1), to_w(u0, v1)]
    if ring > 0:
        BLOCKS.append({"poly": corners, "kind": kind, "ring": ring, "full": kind == "core"})
        PADS.append((corners, "slab"))
    iu0, iu1, iv0, iv1 = u0 + ring, u1 - ring, v0 + ring, v1 - ring
    W, D = iu1 - iu0, iv1 - iv0
    deg = math.degrees

    if kind == "core":
        nu, nv = max(1, round(W / 52)), max(1, round(D / 40))
        lw, ld = W / nu, D / nv
        for a in range(nu):
            for b in range(nv):
                cu, cv = iu0 + (a + 0.5) * lw, iv0 + (b + 0.5) * ld
                cx_, cy_ = to_w(cu, cv)
                if rng.random() < 0.1:
                    for _ in range(4):
                        px_, py_ = to_w(cu + rng.uniform(-lw / 3, lw / 3), cv + rng.uniform(-ld / 3, ld / 3))
                        add("SM_Palm_Royal", px_, py_, rng.uniform(0, 360), rng.uniform(0.85, 1.1))
                    continue
                cands = []
                for m in TOWERS_CORE:
                    x0, y0, _, x1, y1, _ = ue_bounds(m)
                    for rot in (0, 1):
                        sx, sy = (x1 - x0, y1 - y0) if rot == 0 else (y1 - y0, x1 - x0)
                        if sx <= lw - 2 and sy <= ld - 2:
                            cands.append((m, rot))
                if not cands:
                    continue
                m, rot = rng.choice(cands)
                yaw = th + rot * math.pi / 2 + rng.choice((0, math.pi))
                place_centered(m, cx_, cy_, yaw, base="slab")
        # street trees on the sidewalk ring
        street_trees(corners, ring, "SM_Palm_Royal", 16)
    elif kind == "deco":
        long_u = W >= D
        rows = ((iv0, (0, -1)), (iv1, (0, 1))) if long_u else ((iu0, (-1, 0)), (iu1, (1, 0)))
        for edge, (du, dv) in rows:
            t = (iu0 if long_u else iv0) + 1.0
            end = iu1 if long_u else iv1
            while True:
                m = rng.choice(DECO)
                x0, y0, _, x1, y1, _ = ue_bounds(m)
                w, d = x1 - x0, y1 - y0
                if t + w > end - 1:
                    break
                fdir = (du * eu[0] + dv * ev[0], du * eu[1] + dv * ev[1])
                yaw = yaw_facing(*fdir)
                if long_u:
                    cu, cv = t + w / 2, edge - dv * (d / 2 + 0.3)
                else:
                    cu, cv = edge - du * (d / 2 + 0.3), t + w / 2
                cx_, cy_ = to_w(cu, cv)
                place_centered(m, cx_, cy_, yaw, base="slab")
                t += w + rng.uniform(0.3, 2.0)
        # courtyard palms
        for _ in range(3):
            px_, py_ = to_w(rng.uniform(iu0 + 8, iu1 - 8), (iv0 + iv1) / 2 + rng.uniform(-3, 3))
            if not occupied(px_, py_):
                add(rng.choice(PALMS), px_, py_, rng.uniform(0, 360), rng.uniform(0.8, 1.1))
        street_trees(corners, ring, "SM_Palm_A", 13, palms=True)
    elif kind == "resi":
        long_u = W >= D
        L_ = W if long_u else D
        nlots = max(1, int(L_ / 24))
        lw = L_ / nlots
        for side in (-1, 1):
            for k in range(nlots):
                if rng.random() < 0.07:
                    continue
                m = rng.choice(HOUSES)
                x0, y0, _, x1, y1, _ = ue_bounds(m)
                d = y1 - y0
                if long_u:
                    fdir = (side * ev[0], side * ev[1])
                    cu = iu0 + (k + 0.5) * lw
                    cv = (iv1 if side > 0 else iv0) - side * (d / 2 + 4.5)
                else:
                    fdir = (side * eu[0], side * eu[1])
                    cv = iv0 + (k + 0.5) * lw
                    cu = (iu1 if side > 0 else iu0) - side * (d / 2 + 4.5)
                cx_, cy_ = to_w(cu, cv)
                yaw = yaw_facing(*fdir)
                if fits(m, *place_offset(m, cx_, cy_, yaw), yaw, 0.5):
                    place_centered(m, cx_, cy_, yaw)
        # back-yard trees
        for _ in range(int(W * D / 450)):
            px_, py_ = to_w(rng.uniform(iu0, iu1), rng.uniform(iv0, iv1))
            if not occupied(px_, py_):
                r_ = rng.random()
                mesh = rng.choice(PALMS) if r_ < 0.45 else (rng.choice(BROAD) if r_ < 0.8 else "SM_Bush_A")
                add(mesh, px_, py_, rng.uniform(0, 360), rng.uniform(0.7, 1.05))
    elif kind == "port":
        for _ in range(6):
            m = rng.choice(["SM_Warehouse_A", "SM_Warehouse_B", "SM_Containers", "SM_Containers"])
            cu, cv = rng.uniform(iu0 + 25, iu1 - 25), rng.uniform(iv0 + 15, iv1 - 15)
            cx_, cy_ = to_w(cu, cv)
            yaw = th + rng.choice((0, math.pi))
            if fits(m, *place_offset(m, cx_, cy_, yaw), yaw, 2.0):
                place_centered(m, cx_, cy_, yaw)


def place_offset(m, cx, cy, yaw):
    x0, y0, _, x1, y1, _ = ue_bounds(m)
    lx, ly = (x0 + x1) / 2, (y0 + y1) / 2
    c, s = math.cos(yaw), math.sin(yaw)
    return cx - (lx * c - ly * s), cy - (lx * s + ly * c)


def street_trees(corners, ring, mesh, step, palms=False):
    if ring < 2.5:
        return
    for a, b in zip(corners, corners[1:] + corners[:1]):
        ln = math.dist(a, b)
        dx, dy = (b[0] - a[0]) / ln, (b[1] - a[1]) / ln
        nx, ny = dy, -dx  # outward for CCW? choose inside offset small
        for k in range(1, int(ln / step)):
            t = k * step
            x = a[0] + dx * t
            y = a[1] + dy * t
            # move a bit towards the block centre so trees stand on the sidewalk
            ccx = sum(c[0] for c in corners) / 4
            ccy = sum(c[1] for c in corners) / 4
            vx, vy = ccx - x, ccy - y
            vl = math.hypot(vx, vy)
            x += vx / vl * ring * 0.45
            y += vy / vl * ring * 0.45
            m = rng.choice(PALMS) if palms else mesh
            add(m, x, y, rng.uniform(0, 360), rng.uniform(0.8, 1.05), z="slab")


def build_beach_strip(poly_px):
    poly = [px2w(p) for p in poly_px]
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    gxs, gys = np.meshgrid(np.arange(min(xs), max(xs), 9.0), np.arange(min(ys), max(ys), 9.0))
    gxs, gys = gxs.ravel(), gys.ravel()
    din = at(D_IN, gxs, gys)
    m = point_in_poly(gxs, gys, poly) & at(LAND, gxs, gys) & (din > 75) & (din < 300) & (at(RIVER, gxs, gys) < 0.5)
    order = np.argsort(din[m] + nrng.uniform(0, 60, m.sum()))
    cx_, cy_ = gxs[m][order], gys[m][order]
    for x, y in zip(cx_, cy_):
        j, i = r_idx(x, y)
        sx, sy = -cgx[j, i], -cgy[j, i]
        n = math.hypot(sx, sy) + 1e-9
        sx, sy = sx / n, sy / n
        mesh = rng.choice(TOWERS_BEACH)
        yaw = yaw_facing(sx, sy)
        px_, py_ = place_offset(mesh, x, y, yaw)
        if fits(mesh, px_, py_, yaw, 9.0):
            place_centered(mesh, x, y, yaw)
            # pool deck and palms on the ocean side
            for k in range(4):
                tx = x + sx * rng.uniform(22, 40) + (-sy) * rng.uniform(-20, 20)
                ty = y + sy * rng.uniform(22, 40) + sx * rng.uniform(-20, 20)
                if not occupied(tx, ty):
                    add(rng.choice(PALMS), tx, ty, rng.uniform(0, 360), rng.uniform(0.85, 1.15))


# ------------------------------------------------------------------------------------------ build
def main():
    # main roads first (they claim space)
    for name, pts in L.ROADS:
        add_road(chaikin([px2w(p) for p in pts], 3), 16.0, "main")
    rw = [px2w(p) for p in L.AIRPORT["runway"]]
    ROADS.append({"kind": "runway", "width": 45.0, "pts": densify(rw, 8.0)})
    occ_line(rw, 90)
    # pier at "The Pier": from the beach straight out to sea
    pier_px = next(p for n, p in L.PLACES if n == "The Pier")
    px0 = px2w(pier_px)
    jj, ii = r_idx(px0[0], px0[1])
    sx, sy = -cgx[jj, ii], -cgy[jj, ii]
    n = math.hypot(sx, sy) + 1e-9
    sx, sy = sx / n, sy / n
    # walk inland a bit so the pier starts on the sand
    start = (px0[0] - sx * 40, px0[1] - sy * 40)
    ROADS.append({"kind": "pier", "width": 9.0, "pts": densify([start, (start[0] + sx * 320, start[1] + sy * 320)], 4.0)})
    # stadium, airport buildings, weather station
    st = px2w(L.STADIUM[:2])
    place_centered("SM_Stadium", st[0], st[1], math.radians(20))
    ap = [px2w(p) for p in L.AIRPORT["apron"]]
    apc = (sum(p[0] for p in ap) / 4, sum(p[1] for p in ap) / 4)
    rdx, rdy = rw[1][0] - rw[0][0], rw[1][1] - rw[0][1]
    rl = math.hypot(rdx, rdy)
    rdx, rdy = rdx / rl, rdy / rl
    tyaw = math.atan2(rdy, rdx)
    nx_, ny_ = -rdy, rdx
    if (apc[0] - rw[0][0]) * nx_ + (apc[1] - rw[0][1]) * ny_ < 0:
        nx_, ny_ = -nx_, -ny_
    mid = ((rw[0][0] + rw[1][0]) / 2, (rw[0][1] + rw[1][1]) / 2)
    tp = (mid[0] + nx_ * 160, mid[1] + ny_ * 160)
    place_centered("SM_Terminal", tp[0], tp[1], yaw_facing(-nx_, -ny_))
    place_centered("SM_ControlTower", tp[0] + rdx * 130 + nx_ * 10, tp[1] + rdy * 130 + ny_ * 10, 0.0)
    for k in range(3):
        hp = (tp[0] - rdx * (130 + k * 55) + nx_ * 5, tp[1] - rdy * (130 + k * 55) + ny_ * 5)
        place_centered("SM_Warehouse_A", hp[0], hp[1], tyaw)
    ws = px2w(L.WEATHER_STATION)
    place_centered("SM_WeatherStation", ws[0], ws[1], math.radians(-30))

    for idx, (kind, poly) in enumerate(L.ZONES):
        if kind == "beach":
            continue
        build_zone(kind, poly, idx)
        print("zone", idx, kind, "buildings", len(BUILDINGS))
    for kind, poly in L.ZONES:
        if kind == "beach":
            build_beach_strip(poly)
    print("beach towers done, buildings", len(BUILDINGS))
    # port cranes along the water edge of port zones
    for kind, poly_px in L.ZONES:
        if kind != "port":
            continue
        poly = [px2w(p) for p in poly_px]
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        cand = [(x, y) for x in np.arange(min(xs) - 60, max(xs) + 60, 8) for y in np.arange(min(ys) - 60, max(ys) + 60, 8)]
        cand = [(x, y) for x, y in cand if 14 < at(D_IN, x, y) < 26 and at(LAND, x, y)]
        rng.shuffle(cand)
        placed = []
        for x, y in cand:
            if len(placed) >= 4 or any(math.dist((x, y), p) < 70 for p in placed):
                continue
            j, i = r_idx(x, y)
            sx, sy = -cgx[j, i], -cgy[j, i]
            n = math.hypot(sx, sy) + 1e-9
            add("SM_Crane", x, y, math.degrees(yaw_facing(sx / n, sy / n)), 1.0)
            placed.append((x, y))

    finalize_terrain()
    vegetation()
    beach_props()
    street_lamps()
    resolve_and_write()


# ------------------------------------------------------------------------------------------ terrain
def road_profiles(Hm):
    """Smoothed road heights + bridge flags."""
    for r in ROADS:
        pts = np.array(r["pts"])
        x, y = pts[:, 0], pts[:, 1]
        terr = hz(x, y, Hm)
        land = at(LAND, x, y) & (at(RIVER, x, y) < 0.5)
        if r["kind"] == "pier":
            z = np.where(land, np.maximum(terr, 1.5), 3.2)
            z = np.convolve(np.pad(z, 6, mode="edge"), np.ones(13) / 13, mode="valid")
            r["z"] = z.tolist()
            r["bridge"] = (~land).tolist()
            continue
        # water: bridge deck above water + clearance
        level = np.maximum(at(M["river_level"], x, y), 0.0)
        deck = level + 9.0
        bridge = ~land
        # dilate bridge flags so abutments sit on land
        b = bridge.copy()
        for s in range(1, 4):
            b[:-s] |= bridge[s:]
            b[s:] |= bridge[:-s]
        bridge = b
        z = terr.copy()
        k = 15 if r["kind"] != "runway" else 3
        zs = np.convolve(np.pad(z, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), mode="valid")
        z = np.where(bridge, -1e9, zs)
        # bridge decks: max of ramps from both banks and deck height
        if bridge.any():
            idx = np.arange(len(z))
            land_idx = idx[~bridge]
            if len(land_idx):
                zl = zs.copy()
                for i in idx[bridge]:
                    left = land_idx[land_idx < i]
                    right = land_idx[land_idx > i]
                    cands = [deck[i]]
                    if len(left):
                        cands.append(zs[left[-1]] + 0.0)
                    if len(right):
                        cands.append(zs[right[0]] + 0.0)
                    zl[i] = max(cands)
                z = np.where(bridge, zl, zs)
                # ramps: smooth the profile again (only raises near decks)
                z = np.maximum(z, np.convolve(np.pad(z, 12, mode="edge"), np.ones(25) / 25, mode="valid"))
            else:
                z = np.maximum(zs, deck)
        r["z"] = z.tolist()
        r["bridge"] = bridge.tolist()


def carve(Hm):
    """Flatten terrain under roads (except bridges) and building pads."""
    dist = np.full(Hm.shape, np.inf, np.float32)
    zt = np.zeros(Hm.shape, np.float32)
    for r in ROADS:
        if r["kind"] == "pier":
            continue
        hw = r["width"] / 2 + 2.0
        reach = hw + 14.0
        rad = int(reach / SP) + 1
        pts = r["pts"]
        zz = r["z"]
        br = r["bridge"]
        for k in range(0, len(pts), 1):
            if br[k]:
                continue
            x, y = pts[k]
            ci, cj = int((x + HALF) / SP), int((y + HALF) / SP)
            i0, i1 = max(0, ci - rad), min(N, ci + rad + 1)
            j0, j1 = max(0, cj - rad), min(N, cj + rad + 1)
            if i0 >= i1 or j0 >= j1:
                continue
            gx_ = (np.arange(i0, i1) * SP - HALF)[None, :]
            gy_ = (np.arange(j0, j1) * SP - HALF)[:, None]
            d = np.sqrt((gx_ - x) ** 2 + (gy_ - y) ** 2) - hw
            sub = dist[j0:j1, i0:i1]
            better = d < sub
            sub[better] = d[better]
            zt[j0:j1, i0:i1][better] = zz[k] - 0.05
    w = smoothstep(14.0, 0.0, np.clip(dist, 0, None))
    w[np.isinf(dist)] = 0
    return Hm * (1 - w) + zt * w


def poly_raster(poly, shape_n=N):
    """Indices (j0,j1,i0,i1) and boolean mask of a world polygon on the 2 m grid."""
    xs = [(p[0] + HALF) / SP for p in poly]
    ys = [(p[1] + HALF) / SP for p in poly]
    i0, i1 = max(0, int(min(xs)) - 1), min(shape_n, int(max(xs)) + 2)
    j0, j1 = max(0, int(min(ys)) - 1), min(shape_n, int(max(ys)) + 2)
    if i1 <= i0 or j1 <= j0:
        return None
    img = Image.new("L", (i1 - i0, j1 - j0), 0)
    ImageDraw.Draw(img).polygon([(x - i0, y - j0) for x, y in zip(xs, ys)], fill=255)
    return j0, j1, i0, i1, np.asarray(img) > 0


def finalize_terrain():
    global HF
    Hm = H.copy()
    road_profiles(Hm)
    Hm = carve(Hm)
    # pads: blocks (slab) and standalone buildings -> flat at median height
    target = np.zeros_like(Hm)
    wsum = np.zeros_like(Hm)
    for poly, base in PADS:
        rr = poly_raster(poly)
        if rr is None:
            continue
        j0, j1, i0, i1, m = rr
        sub = Hm[j0:j1, i0:i1]
        if not m.any():
            continue
        z = float(np.median(sub[m]))
        # soft pad: dilate via blur
        mm = gaussian_blur(np.pad(m.astype(np.float32), 6), 2.5)[6:-6, 6:-6] if min(m.shape) > 4 else m.astype(np.float32)
        mm = np.maximum(mm, m)
        target[j0:j1, i0:i1] += z * mm
        wsum[j0:j1, i0:i1] += mm
    has = wsum > 1e-3
    tz = np.where(has, target / np.maximum(wsum, 1e-6), 0)
    a = np.clip(wsum, 0, 1)
    Hm = Hm * (1 - a) + tz * a
    HF = Hm
    # recompute road heights on final terrain where not bridge (keeps ribbons glued)
    for r in ROADS:
        if r["kind"] in ("pier",):
            continue
        pts = np.array(r["pts"])
        terr = hz(pts[:, 0], pts[:, 1], HF)
        r["z"] = np.where(np.array(r["bridge"]), np.array(r["z"]), terr + 0.0).tolist()
    for b in BLOCKS:
        b["z"] = [float(hz(x, y, HF)) for x, y in b["poly"]]
    u16 = np.clip(np.round(HF * 100.0 / Z_SCALE_CM * 128.0 + 32768), 0, 65535).astype("<u2")
    u16.tofile(os.path.join(IN, "height_final.r16"))
    np.save(os.path.join(IN, "height_final_m.npy"), HF.astype(np.float32))
    print("terrain finalised", HF.min(), HF.max())


# ------------------------------------------------------------------------------------------ vegetation
def vegetation():
    step = 6.5
    g = np.arange(-HALF + 5, HALF - 5, step)
    gxs, gys = np.meshgrid(g, g)
    gxs = (gxs + nrng.uniform(-step * 0.45, step * 0.45, gxs.shape)).ravel()
    gys = (gys + nrng.uniform(-step * 0.45, step * 0.45, gys.shape)).ravel()
    land = at(LAND, gxs, gys)
    gxs, gys = gxs[land], gys[land]
    h = hz(gxs, gys, HF)
    fo = at(FOREST, gxs, gys)
    me = at(MEADOW, gxs, gys)
    zo = at(ZONE, gxs, gys)
    ri = at(RIVER, gxs, gys)
    sl = at(SLOPE, gxs, gys)
    din = at(D_IN, gxs, gys)
    air = at(AIRPORT, gxs, gys)
    occ = occupied(gxs, gys)
    treeline = 860 + nrng.uniform(-60, 60, h.shape)
    base_ok = (zo < 0.25) & (ri < 0.5) & (sl < 1.1) & (h < treeline) & (air < 0.2) & ~occ & (din > 25)
    rnd = nrng.random(h.shape)
    # forest density + sparse trees in meadows and grass
    dens = np.clip(fo * 1.15, 0, 0.92) + 0.035 + me * 0.02
    dens *= np.clip(1.2 - (h - 650) / 300, 0.15, 1)  # thinning towards the tree line
    tree = base_ok & (rnd < dens)
    tx, ty, th = gxs[tree], gys[tree], h[tree]
    pcon = smoothstep(90, 380, th)
    con = nrng.random(th.shape) < pcon
    near_coast = at(D_IN, tx, ty) < 180
    pick = nrng.integers(0, 3, th.shape)
    yaw = nrng.uniform(0, 360, th.shape)
    sc = nrng.uniform(0.75, 1.3, th.shape) * np.where(th > 600, 0.8, 1.0)
    for k in range(len(tx)):
        if con[k]:
            mesh = CONIFER[pick[k]]
        elif near_coast[k] and th[k] < 40 and pick[k] == 0:
            mesh = PALMS[int(yaw[k]) % 3]
        else:
            mesh = BROAD[pick[k]]
        add(mesh, float(tx[k]), float(ty[k]), float(yaw[k]), float(sc[k]))
    print("trees", len(tx))
    # understory bushes
    bush = base_ok & (rnd >= dens) & (rnd < dens + 0.05 + fo * 0.08) & (h < 700)
    for x, y in zip(gxs[bush], gys[bush]):
        add("SM_Bush_A" if rng.random() < 0.6 else "SM_Bush_B", float(x), float(y), rng.uniform(0, 360), rng.uniform(0.7, 1.4))
    print("bushes", bush.sum())
    # coastal palms everywhere on sandy, gentle coast (tropical island)
    coast = (din > 30) & (din < 95) & (zo < 0.25) & (ri < 0.5) & (sl < 0.35) & ~occ & (h < 25) & (rnd < 0.10)
    for x, y in zip(gxs[coast], gys[coast]):
        add(rng.choice(PALMS), float(x), float(y), rng.uniform(0, 360), rng.uniform(0.8, 1.2))
    print("coastal palms", coast.sum())
    # rocks on steep / high ground
    step = 18.0
    g = np.arange(-HALF + 5, HALF - 5, step)
    gxs, gys = np.meshgrid(g, g)
    gxs = (gxs + nrng.uniform(-8, 8, gxs.shape)).ravel()
    gys = (gys + nrng.uniform(-8, 8, gys.shape)).ravel()
    land = at(LAND, gxs, gys)
    gxs, gys = gxs[land], gys[land]
    h = hz(gxs, gys, HF)
    sl = at(SLOPE, gxs, gys)
    zo = at(ZONE, gxs, gys)
    occ = occupied(gxs, gys)
    p = np.clip(smoothstep(0.5, 1.3, sl) * 0.22 + smoothstep(550, 950, h) * 0.08, 0, 0.3)
    rk = (nrng.random(h.shape) < p) & (zo < 0.2) & ~occ
    for x, y, hh in zip(gxs[rk], gys[rk], h[rk]):
        r_ = rng.random()
        mesh = "SM_Rock_A" if r_ < 0.6 else ("SM_Rock_B" if r_ < 0.94 else "SM_Rock_C")
        add(mesh, float(x), float(y), rng.uniform(0, 360), rng.uniform(0.6, 1.6))
    print("rocks", rk.sum())


def beach_props():
    for kind, poly_px in L.ZONES:
        if kind != "beach":
            continue
        poly = [px2w(p) for p in poly_px]
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        gxs, gys = np.meshgrid(np.arange(min(xs) - 150, max(xs) + 150, 4.0), np.arange(min(ys) - 150, max(ys) + 150, 4.0))
        gxs, gys = gxs.ravel(), gys.ravel()
        din = at(D_IN, gxs, gys)
        land = at(LAND, gxs, gys)
        sand = land & (din > 12) & (din < 70) & ~occupied(gxs, gys)
        # palm line at the back of the beach
        pl = sand & (din > 55) & (din < 66) & (nrng.random(din.shape) < 0.16)
        for x, y in zip(gxs[pl], gys[pl]):
            add(rng.choice(PALMS + ["SM_Palm_Royal"]), float(x), float(y), rng.uniform(0, 360), rng.uniform(0.9, 1.25))
        um = sand & (din > 18) & (din < 40) & (nrng.random(din.shape) < 0.012)
        last = []
        for x, y in zip(gxs[um], gys[um]):
            if any(math.dist((x, y), q) < 25 for q in last[-40:]):
                continue
            j, i = r_idx(x, y)
            add(rng.choice(["SM_Umbrellas_Blue", "SM_Umbrellas_Yellow"]), float(x), float(y),
                math.degrees(math.atan2(-cgy[j, i], -cgx[j, i])), 1.0)
            last.append((x, y))
        lg = sand & (din > 22) & (din < 30)
        cand = list(zip(gxs[lg], gys[lg]))
        rng.shuffle(cand)
        placed = []
        for x, y in cand:
            if any(math.dist((x, y), q) < 260 for q in placed):
                continue
            j, i = r_idx(x, y)
            sx, sy = -cgx[j, i], -cgy[j, i]
            n = math.hypot(sx, sy) + 1e-9
            # lifeguard stair is at local +Y (UE) -> face the stair inland, cabin window to sea
            add("SM_Lifeguard", float(x), float(y), math.degrees(yaw_facing(-sx / n, -sy / n)), 1.0)
            placed.append((x, y))


def street_lamps():
    for r in ROADS:
        if r["kind"] not in ("main",):
            continue
        pts = r["pts"]
        acc = 0.0
        for k in range(1, len(pts)):
            acc += math.dist(pts[k - 1], pts[k])
            if acc < 38 or r["bridge"][k]:
                continue
            acc = 0.0
            x, y = pts[k]
            if at(ZONE, x, y) < 0.3 and rng.random() < 0.7:
                continue
            dx, dy = pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]
            ln = math.hypot(dx, dy) + 1e-9
            nx_, ny_ = -dy / ln, dx / ln
            off = r["width"] / 2 + 1.2
            # lamp arm points along local +X -> over the road
            add("SM_StreetLamp", x + nx_ * off, y + ny_ * off, math.degrees(math.atan2(-ny_, -nx_)), 1.0)
            add("SM_StreetLamp", x - nx_ * off, y - ny_ * off, math.degrees(math.atan2(ny_, nx_)), 1.0)


# ------------------------------------------------------------------------------------------ output
def resolve_and_write():
    for mesh, x, y, yaw, poly, base in BUILDINGS:
        xs = np.array([p[0] for p in poly])
        ys = np.array([p[1] for p in poly])
        z = float(np.min(hz(xs, ys, HF)))
        if base == "slab":
            z += 0.22
        add(mesh, x, y, math.degrees(yaw), 1.0, z - 0.15)
    rows = []
    counts = {}
    for mesh, lst in INST.items():
        for x, y, z, yaw, s in lst:
            if z is None or z == "slab":
                zz = float(hz(x, y, HF)) + (0.22 if z == "slab" else 0.0)
                if mesh.startswith(("SM_Tree", "SM_Conifer", "SM_Palm", "SM_Bush")):
                    zz -= 0.25
            else:
                zz = z
            rows.append("%s,%.1f,%.1f,%.1f,%.2f,%.3f" % (mesh, x * 100, y * 100, zz * 100, yaw, s))
            counts[mesh] = counts.get(mesh, 0) + 1
    with open(os.path.join(IN, "placements.csv"), "w") as f:
        f.write("\n".join(rows))
    print("instances", len(rows))
    for k in sorted(counts):
        print("  ", k, counts[k])

    # rivers
    rv = json.load(open(os.path.join(IN, "rivers.json"), encoding="utf-8"))
    rivers = []
    for r in rv["rivers"]:
        pts = chaikin([px2w(p) for p in r["points"]], 3)
        pts = densify(pts, 5.0)
        lv = np.array(r["levels"])
        t = np.linspace(0, 1, len(pts))
        lvl = np.interp(t, np.linspace(0, 1, len(lv)), lv)
        # keep only the part over land (rivers end at the coast)
        keep = [i for i, p in enumerate(pts) if at(LAND, p[0], p[1]) and at(D_IN, p[0], p[1]) > 4]
        if len(keep) < 2:
            continue
        pts = [pts[i] for i in range(keep[0], keep[-1] + 1)]
        lvl = lvl[keep[0]:keep[-1] + 1]
        rivers.append({"name": r["name"], "width": r["width_m"] * 1.5, "pts": pts, "z": (lvl + 0.15).tolist()})
    json.dump({"roads": ROADS, "blocks": BLOCKS, "rivers": rivers}, open(os.path.join(IN, "roads.json"), "w"), default=float)

    paint_color()
    write_places()
    preview()


def paint_color():
    img = Image.open(os.path.join(IN, "T_IslandColor.png")).convert("RGB")
    T = img.size[0]
    d = ImageDraw.Draw(img)
    s = T / WORLD
    tp = lambda p: ((p[0] + HALF) * s, (p[1] + HALF) * s)
    for b in BLOCKS:
        d.polygon([tp(p) for p in b["poly"]], fill=(150, 146, 138) if b["full"] else (128, 132, 112))
    for r in ROADS:
        if r["kind"] == "pier":
            continue
        col = (52, 53, 56) if r["kind"] != "runway" else (70, 70, 72)
        d.line([tp(p) for p in r["pts"]], fill=col, width=max(1, int(r["width"] * s)))
    img.save(os.path.join(IN, "T_IslandColor_Final.png"))
    print("colour painted")


def write_places():
    out = os.path.join(ROOT, "Source", "Blyskuch", "Private", "Island", "IslandPlaces.inl")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    lines = ["// Generated by Tools/island/gen_placement.py - do not edit.",
             "// { TEXT(name), X cm, Y cm, ground Z cm }"]
    for name, p in L.PLACES:
        x, y = px2w(p)
        z = float(hz(x, y, HF))
        lines.append('{ TEXT("%s"), %.0f.f, %.0f.f, %.0f.f },' % (name, x * 100, y * 100, max(z, 0) * 100))
    with open(out, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lines) + "\n")


def preview():
    S = 2048
    img = Image.open(os.path.join(IN, "T_IslandColor_Final.png")).convert("RGB").resize((S, S))
    d = ImageDraw.Draw(img)
    s = S / WORLD
    colors = {"SM_Conifer": (10, 70, 30), "SM_Tree": (40, 120, 30), "SM_Palm": (120, 200, 60), "SM_Bush": (60, 110, 40),
              "SM_Rock": (140, 140, 140)}
    for mesh, lst in INST.items():
        col = next((c for k, c in colors.items() if mesh.startswith(k)), None)
        if col is None:
            continue
        for x, y, *_ in lst[::2]:
            px_, py_ = (x + HALF) * s, (y + HALF) * s
            d.point((px_, py_), fill=col)
    for mesh, x, y, yaw, poly, base in BUILDINGS:
        d.polygon([((p[0] + HALF) * s, (p[1] + HALF) * s) for p in poly], fill=(240, 240, 235), outline=(30, 30, 30))
    img.save(os.path.join(IN, "preview_placement.png"))
    img.crop((int(S * 0.27), int(S * 0.3), int(S * 0.57), int(S * 0.55))).resize((1500, 1250)).save(os.path.join(IN, "preview_city.png"))


if __name__ == "__main__":
    main()
