"""Road, sidewalk, intersection and bridge meshes for the 64 km world from RawAssets/World/city.json.

  blender -b --factory-startup -P Tools/world/blender_roads.py -- <city.json> <out_dir> [tile_filter]

Meshes are authored in world space (metres, pivot at the world origin) and split into 1 km tiles,
so the level places every tile at the origin. Painted markings are real thin geometry (2 cm),
so they stay crisp at any distance. Material slot names = UE material instance names.
Input axes are UE (x east, y south); Blender Y = -UE Y.
"""
import json
import math
import os
import sys

import bpy
import numpy as np

args = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = args[0], args[1]
ONLY = args[2] if len(args) > 2 else ""
TILE = 1024.0
data = json.load(open(SRC, encoding="utf-8"))

# lateral marking layouts: (offset from centre m, width m, material, dash (period, on) or None)
LINES = {
    "highway": [(s * 1.45, 0.15, "MI_Line_Yellow", None) for s in (-1, 1)]
    + [(s * o, 0.15, "MI_Line_White", (12.0, 3.0)) for s in (-1, 1) for o in (5.15, 8.85)]
    + [(s * 12.55, 0.2, "MI_Line_White", None) for s in (-1, 1)],
    "arterial": [(s * 0.18, 0.12, "MI_Line_Yellow", None) for s in (-1, 1)]
    + [(s * 3.6, 0.13, "MI_Line_White", (12.0, 3.0)) for s in (-1, 1)]
    + [(s * 7.1, 0.15, "MI_Line_White", None) for s in (-1, 1)],
    "street": [(s * 0.15, 0.1, "MI_Line_Yellow", None) for s in (-1, 1)],
    "rural": [(0.0, 0.12, "MI_Line_Yellow", (12.0, 4.0))] + [(s * 3.95, 0.12, "MI_Line_White", None) for s in (-1, 1)],
}
SURF = {"highway": "MI_Road_Hwy", "arterial": "MI_Road_City", "street": "MI_Road_City", "rural": "MI_Road_Rural"}
LIFT = 0.0          # road z in city.json already sits 5 cm above the graded ground
PAINT = 0.018


class Chunk:
    def __init__(self):
        self.v, self.f, self.m = [], [], []
        self.mats = []

    def mat(self, name):
        if name not in self.mats:
            self.mats.append(name)
        return self.mats.index(name)

    def quad(self, a, b, c, d, mat):
        i = len(self.v)
        self.v += [a, b, c, d]
        self.f.append((i, i + 1, i + 2, i + 3))
        self.m.append(self.mat(mat))

    def quad_up(self, a, b, c, d, mat):
        """horizontal-ish quad, flipped if needed so it faces +Z."""
        area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if area < 0:
            a, b, c, d = d, c, b, a
        self.quad(a, b, c, d, mat)

    def quad_down(self, a, b, c, d, mat):
        area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if area > 0:
            a, b, c, d = d, c, b, a
        self.quad(a, b, c, d, mat)

    def box(self, c, hx, hy, hz, ang, mat):
        ca, sa = math.cos(ang), math.sin(ang)

        def P(x, y, z):
            return (c[0] + x * ca - y * sa, c[1] + x * sa + y * ca, c[2] + z)
        p = [P(-hx, -hy, -hz), P(hx, -hy, -hz), P(hx, hy, -hz), P(-hx, hy, -hz),
             P(-hx, -hy, hz), P(hx, -hy, hz), P(hx, hy, hz), P(-hx, hy, hz)]
        for a, b, cc, d in ((4, 5, 6, 7), (0, 3, 2, 1), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            self.quad(p[a], p[b], p[cc], p[d], mat)


CHUNKS = {}


def chunk_for(bx, by):
    """chunk by Blender coords."""
    key = (int(math.floor(bx / TILE)), int(math.floor(-by / TILE)))
    if key not in CHUNKS:
        CHUNKS[key] = Chunk()
    return CHUNKS[key]


def to_b(x, y):
    return (x, -y)


# ------------------------------------------------------------------------------------- polyline frame
class Line:
    """Polyline in Blender coords with arc length, per-point left normals and z."""

    def __init__(self, xs, ys, zs):
        self.p = np.array([to_b(x, y) for x, y in zip(xs, ys)], np.float64)
        self.z = np.array(zs, np.float64) + LIFT
        d = np.diff(self.p, axis=0)
        seg = np.hypot(d[:, 0], d[:, 1])
        self.s = np.concatenate([[0], np.cumsum(seg)])
        self.L = float(self.s[-1])
        t = np.zeros_like(self.p)
        t[1:-1] = self.p[2:] - self.p[:-2]
        t[0] = self.p[1] - self.p[0]
        t[-1] = self.p[-1] - self.p[-2]
        t /= np.maximum(np.hypot(t[:, 0], t[:, 1]), 1e-9)[:, None]
        self.t = t
        self.n = np.stack([-t[:, 1], t[:, 0]], -1)

    def at(self, s):
        i = int(np.clip(np.searchsorted(self.s, s, side="right") - 1, 0, len(self.s) - 2))
        f = (s - self.s[i]) / max(self.s[i + 1] - self.s[i], 1e-9)
        p = self.p[i] * (1 - f) + self.p[i + 1] * f
        n = self.n[i] * (1 - f) + self.n[i + 1] * f
        n /= max(math.hypot(n[0], n[1]), 1e-9)
        return p, n, self.z[i] * (1 - f) + self.z[i + 1] * f

    def stations(self, s0, s1):
        """arc positions from s0 to s1 including the polyline vertices in between."""
        inner = [s for s in self.s if s0 < s < s1]
        return [s0] + inner + [s1]


def strip(ln, s0, s1, oa, ob, dz, mat, down=False):
    """flat strip between lateral offsets oa..ob (left positive) over arc range s0..s1."""
    if s1 - s0 < 0.05:
        return
    st = ln.stations(s0, s1)
    for a, b in zip(st[:-1], st[1:]):
        pa, na, za = ln.at(a)
        pb, nb, zb = ln.at(b)
        ch = chunk_for((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
        (ch.quad_down if down else ch.quad_up)((pa[0] + na[0] * oa, pa[1] + na[1] * oa, za + dz), (pb[0] + nb[0] * oa, pb[1] + nb[1] * oa, zb + dz),
                   (pb[0] + nb[0] * ob, pb[1] + nb[1] * ob, zb + dz), (pa[0] + na[0] * ob, pa[1] + na[1] * ob, za + dz), mat)


def wall(ln, s0, s1, off, ztop, drop, mat, outward):
    """vertical face at lateral offset off from ztop (relative) down by drop, facing outward (+1 left, -1 right)."""
    st = ln.stations(s0, s1)
    for a, b in zip(st[:-1], st[1:]):
        pa, na, za = ln.at(a)
        pb, nb, zb = ln.at(b)
        A = (pa[0] + na[0] * off, pa[1] + na[1] * off)
        Bp = (pb[0] + nb[0] * off, pb[1] + nb[1] * off)
        ch = chunk_for((A[0] + Bp[0]) / 2, (A[1] + Bp[1]) / 2)
        if outward > 0:
            ch.quad((Bp[0], Bp[1], zb + ztop), (A[0], A[1], za + ztop), (A[0], A[1], za + ztop - drop), (Bp[0], Bp[1], zb + ztop - drop), mat)
        else:
            ch.quad((A[0], A[1], za + ztop), (Bp[0], Bp[1], zb + ztop), (Bp[0], Bp[1], zb + ztop - drop), (A[0], A[1], za + ztop - drop), mat)


def ranges(flags, s):
    """contiguous arc ranges where flags is True / False -> list of (s0, s1, value)."""
    out = []
    start = 0
    for i in range(1, len(flags) + 1):
        if i == len(flags) or flags[i] != flags[start]:
            out.append((s[start], s[min(i, len(s) - 1)], bool(flags[start])))
            start = i
    return out


def portal(r, i, into):
    """concrete tunnel portal at sample i of road r; into = +1 / -1 direction of the bore along the polyline."""
    ln = Line(r["x"], r["y"], r["z"])
    k = min(max(i, 0), len(r["x"]) - 1)
    p, n, z = ln.at(ln.s[k])
    t = (n[1], -n[0]) if into > 0 else (-n[1], n[0])
    ang = math.atan2(t[1], t[0])
    hw = r["width"] / 2
    ch = chunk_for(p[0], p[1])
    # pillars, lintel and a tall headwall that retains the cut face
    for sgn in (1, -1):
        o = sgn * (hw + 1.4)
        ch.box((p[0] + n[0] * o, p[1] + n[1] * o, z + 3.6), 0.9, 1.4, 3.7, ang, "MI_Concrete_Bridge")
    ch.box((p[0], p[1], z + 13.0), 0.9, hw + 9.0, 5.8, ang, "MI_Concrete_Bridge")
    ch.box((p[0], p[1], z + 7.9), 0.9, hw + 2.8, 0.7, ang, "MI_Concrete_Bridge")
    # black bore: the inside of the tunnel reads as darkness from outside
    c = (p[0] + t[0] * 6.0, p[1] + t[1] * 6.0, z + 3.6)
    ch.box(c, 5.0, hw + 0.05, 3.6, ang, "MI_Tunnel_Dark")


def build_road(r):
    tn = np.array(r.get("tunnel", []), bool)
    if not tn.any():
        build_road_part(r)
        return
    n = len(tn)
    keys = ("x", "y", "z", "bridge")
    start = 0
    for i in range(1, n + 1):
        if i == n or tn[i] != tn[start]:
            a, b = start, i - 1
            if not tn[start]:
                a2, b2 = max(0, a), min(n - 1, b + 1)
                if b2 - a2 >= 1:
                    part = dict(r)
                    for k in keys:
                        part[k] = list(r[k][a2:b2 + 1])
                    part["tunnel"] = []
                    build_road_part(part)
            else:
                if a > 0:
                    portal(r, a, +1)
                if b < n - 1:
                    portal(r, b, -1)
            start = i


def build_road_part(r):
    typ = r["type"]
    ln = Line(r["x"], r["y"], r["z"])
    if ln.L < 0.5:
        return
    hw = r["width"] / 2
    town = bool(r.get("town")) or (len(r["x"]) == 2 and typ in ("street", "arterial"))
    jn = r.get("jn") if r.get("town") else [True, True]     # crosswalks only where a junction is
    surf = SURF[typ]
    br = np.array(r["bridge"], bool)
    # surface
    strip(ln, 0, ln.L, -hw, hw, 0, surf)
    for s0, s1, is_br in ranges(br, ln.s):
        if s1 <= s0:
            continue
        if is_br:
            strip(ln, s0, s1, -hw - 0.6, hw + 0.6, -1.4, "MI_Concrete_Bridge", down=True)
            for sgn in (1, -1):
                wall(ln, s0, s1, sgn * (hw + 0.6), 1.0, 2.4, "MI_Concrete_Bridge", sgn)
                wall(ln, s0, s1, sgn * hw, 1.0, 1.0, "MI_Barrier", -sgn)
                strip(ln, s0, s1, sgn * hw, sgn * (hw + 0.6), 1.0, "MI_Barrier")
            # piers
            k = s0 + 17.0
            while k < s1 - 5:
                p, n, z = ln.at(k)
                t = (n[1], -n[0])
                ang = math.atan2(t[1], t[0])
                ch = chunk_for(p[0], p[1])
                ch.box((p[0], p[1], z - 1.4 - 30), 1.1, hw * 0.45, 30, ang, "MI_Concrete_Bridge")
                ch.box((p[0], p[1], z - 2.0), 1.4, hw + 0.3, 0.6, ang, "MI_Concrete_Bridge")
                k += 36.0
        else:
            if typ == "rural":
                for sgn in (1, -1):
                    # gravel shoulder sloping into the verge
                    st = ln.stations(s0, s1)
                    for a, b in zip(st[:-1], st[1:]):
                        pa, na, za = ln.at(a)
                        pb, nb, zb = ln.at(b)
                        o0, o1 = sgn * hw, sgn * (hw + 1.6)
                        ch = chunk_for(pa[0], pa[1])
                        ch.quad_up((pa[0] + na[0] * o0, pa[1] + na[1] * o0, za), (pb[0] + nb[0] * o0, pb[1] + nb[1] * o0, zb),
                                   (pb[0] + nb[0] * o1, pb[1] + nb[1] * o1, zb - 0.22), (pa[0] + na[0] * o1, pa[1] + na[1] * o1, za - 0.22),
                                   "MI_Shoulder")
                    wall(ln, s0, s1, sgn * (hw + 1.6), -0.22, 1.0, "MI_Shoulder", sgn)
            else:
                for sgn in (1, -1):
                    wall(ln, s0, s1, sgn * hw, 0.0, 1.2, surf, sgn)
    if typ == "highway":
        # concrete median barrier (jersey profile approximated by two steps)
        strip(ln, 0, ln.L, -0.3, 0.3, 0.32, "MI_Barrier")
        strip(ln, 0, ln.L, -0.12, 0.12, 0.85, "MI_Barrier")
        for sgn in (1, -1):
            wall(ln, 0, ln.L, sgn * 0.3, 0.32, 0.32, "MI_Barrier", sgn)
            wall(ln, 0, ln.L, sgn * 0.12, 0.85, 0.53, "MI_Barrier", sgn)
    # markings
    trim = 4.8 if town else 0.0
    a0 = trim if (not town or jn[0]) else 0.0
    a1 = ln.L - (trim if (not town or jn[1]) else 0.0)
    if a1 - a0 > 0.5:
        for off, w, mat, dash in LINES[typ]:
            if dash is None:
                strip(ln, a0, a1, off - w / 2, off + w / 2, PAINT, mat)
            else:
                period, on = dash
                k = math.floor(a0 / period) * period
                while k < a1:
                    d0, d1 = max(k, a0), min(k + on, a1)
                    if d1 > d0:
                        strip(ln, d0, d1, off - w / 2, off + w / 2, PAINT, mat)
                    k += period
    if town and ln.L > 12:
        # continental crosswalk + stop line at both ends
        for end in (0, 1):
            if not jn[end]:
                continue
            c0, c1 = (0.7, 3.7) if end == 0 else (ln.L - 3.7, ln.L - 0.7)
            o = -hw + 0.9
            while o + 0.6 < hw - 0.6:
                strip(ln, c0, c1, o, o + 0.6, PAINT, "MI_Line_White")
                o += 1.25
            sl = (4.2, 4.6) if end == 0 else (ln.L - 4.6, ln.L - 4.2)
            if end == 0:
                strip(ln, sl[0], sl[1], 0.3, hw - 0.6, PAINT, "MI_Line_White")
            else:
                strip(ln, sl[0], sl[1], -hw + 0.6, -0.3, PAINT, "MI_Line_White")


def build_intersection(it):
    a = math.radians(it["yaw"])
    cx, cy = to_b(it["x"], it["y"])
    # world u axis (cos a, sin a) -> blender (cos a, -sin a); v axis (-sin a, cos a) -> (-sin a, -cos a)
    u = (math.cos(a), -math.sin(a))
    v = (-math.sin(a), -math.cos(a))
    hu, hv = it["su"] / 2 + 0.02, it["sv"] / 2 + 0.02
    z = it["z"] + LIFT
    P = [(cx + u[0] * su * hu + v[0] * sv * hv, cy + u[1] * su * hu + v[1] * sv * hv, z)
         for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    ch = chunk_for(cx, cy)
    ch.quad_up(*P, "MI_Road_Patch")
    for i in range(4):
        A, Bq = P[i], P[(i + 1) % 4]
        ch.quad(A, Bq, (Bq[0], Bq[1], z - 1.0), (A[0], A[1], z - 1.0), "MI_Road_Patch")


def build_block(b):
    if b.get("mesh") == "npz":       # organic town blocks: sidewalks / kerbs come from town_mesh.npz
        return
    poly = [to_b(x, y) for x, y in b["poly"]]
    area = sum(poly[i][0] * poly[(i + 1) % 4][1] - poly[(i + 1) % 4][0] * poly[i][1] for i in range(4))
    if area < 0:
        poly = poly[::-1]
    z = b["z"]
    ring = b["ring"]
    ch = chunk_for(sum(p[0] for p in poly) / 4, sum(p[1] for p in poly) / 4)

    def inset(d):
        out = []
        for i in range(4):
            p, q, r = poly[i], poly[(i + 1) % 4], poly[i - 1]
            e1 = (q[0] - p[0], q[1] - p[1])
            e2 = (r[0] - p[0], r[1] - p[1])
            l1, l2 = math.hypot(*e1), math.hypot(*e2)
            out.append((p[0] + d * (e1[0] / l1 + e2[0] / l2), p[1] + d * (e1[1] / l1 + e2[1] / l2)))
        return out
    curb = inset(0.3)
    inner = inset(ring)
    for i in range(4):
        j = (i + 1) % 4
        # curb top, sidewalk, outer curb face, inner edge
        ch.quad((poly[i][0], poly[i][1], z), (poly[j][0], poly[j][1], z), (curb[j][0], curb[j][1], z), (curb[i][0], curb[i][1], z), "MI_Curb")
        ch.quad((curb[i][0], curb[i][1], z), (curb[j][0], curb[j][1], z), (inner[j][0], inner[j][1], z), (inner[i][0], inner[i][1], z), "MI_Sidewalk")
        ch.quad((poly[j][0], poly[j][1], z), (poly[i][0], poly[i][1], z), (poly[i][0], poly[i][1], z - 0.7), (poly[j][0], poly[j][1], z - 0.7), "MI_Curb")
        ch.quad((inner[i][0], inner[i][1], z), (inner[j][0], inner[j][1], z), (inner[j][0], inner[j][1], z - 0.5), (inner[i][0], inner[i][1], z - 0.5), "MI_Curb")


for r in data["roads"]:
    build_road(r)
for it in data["intersections"]:
    build_intersection(it)
for b in data["blocks"]:
    build_block(b)
# organic towns: sidewalks, kerbs and junction patches (Tools/world/town_mesh.py)
TM = os.path.join(os.path.dirname(os.path.abspath(SRC)), "town_mesh.npz")
if os.path.exists(TM):
    tm = np.load(TM)
    tris, nrm, mid, mnames = tm["tris"].astype(np.float64), tm["nrm"].astype(np.float64), tm["mat"], [str(m) for m in tm["mats"]]
    tris[:, :, 1] *= -1.0                 # UE y -> Blender y
    nrm[:, 1] *= -1.0
    e1 = tris[:, 1] - tris[:, 0]
    e2 = tris[:, 2] - tris[:, 0]
    flip = (np.cross(e1, e2) * nrm).sum(1) < 0
    tris[flip] = tris[flip][:, ::-1]
    cx = tris[:, :, 0].mean(1)
    cy = tris[:, :, 1].mean(1)
    for k in range(len(tris)):
        ch = chunk_for(cx[k], cy[k])
        i = len(ch.v)
        ch.v += [tuple(tris[k, 0]), tuple(tris[k, 1]), tuple(tris[k, 2])]
        ch.f.append((i, i + 1, i + 2))
        ch.m.append(ch.mat(mnames[mid[k]]))
    print("town mesh tris", len(tris), flush=True)
print("geometry done, tiles", len(CHUNKS), flush=True)

os.makedirs(OUT, exist_ok=True)
rows = []
for (tx, ty), ch in sorted(CHUNKS.items()):
    name = "SM_Road_%d_%d" % (tx + 32, ty + 32)
    if ONLY and not (name in ONLY.split(",") if "," in ONLY else ONLY in name):
        continue
    me = bpy.data.meshes.new(name)
    me.from_pydata(ch.v, [], ch.f)
    me.update()
    for mname in ch.mats:
        me.materials.append(bpy.data.materials.get(mname) or bpy.data.materials.new(mname))
    me.polygons.foreach_set("material_index", np.array(ch.m, np.int32))
    # UVs in metres: planar XY on flat faces, wall projection on vertical faces
    nl = len(me.loops)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    lv = np.empty(nl, np.int32)
    me.loops.foreach_get("vertex_index", lv)
    pn = np.empty(len(me.polygons) * 3, np.float32)
    me.polygons.foreach_get("normal", pn)
    pn = pn.reshape(-1, 3)
    ls = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_start", ls)
    lt = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_total", lt)
    loop_poly = np.repeat(np.arange(len(me.polygons)), lt)
    n = pn[loop_poly]
    p = co[lv]
    flat = np.abs(n[:, 2]) > 0.5
    side_u = np.where(np.abs(n[:, 0]) > np.abs(n[:, 1]), p[:, 1], p[:, 0])
    u = np.where(flat, p[:, 0], side_u)
    v = np.where(flat, p[:, 1], p[:, 2])
    uv = me.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", np.stack([u, v], -1).astype(np.float32).ravel())
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    for o in bpy.context.scene.objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, name + ".fbx"), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             mesh_smooth_type="FACE", add_leaf_bones=False, bake_anim=False, axis_forward="-Z", axis_up="Y")
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(me)
    rows.append(name)
# filtered run: a requested tile that has no road left (e.g. a dropped bridge, Tools/world/fix_bridges.py) gets a
# placeholder (one tiny triangle deep underground) so the tile actor already in the level shows nothing
if ONLY and "," in ONLY:
    for name in ONLY.split(","):
        if not name or name in rows:
            continue
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0.0, 0.0, -5000.0), (0.01, 0.0, -5000.0), (0.0, 0.01, -5000.0)], [], [(0, 1, 2)])
        me.update()
        me.materials.append(bpy.data.materials.get("MI_Asphalt") or bpy.data.materials.new("MI_Asphalt"))
        obj = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(obj)
        for o in bpy.context.scene.objects:
            o.select_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, name + ".fbx"), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                                 mesh_smooth_type="FACE", add_leaf_bones=False, bake_anim=False, axis_forward="-Z", axis_up="Y")
        bpy.data.objects.remove(obj, do_unlink=True)
        print("placeholder", name, flush=True)
        rows.append(name)
# road_tiles.txt: every tile with roads (the level places these); a filtered run also lists its own tiles apart
with open(os.path.join(os.path.dirname(os.path.abspath(SRC)), "road_tiles.txt"), "w") as f:
    f.write(chr(10).join("SM_Road_%d_%d" % (tx + 32, ty + 32) for (tx, ty) in sorted(CHUNKS)))
if ONLY:
    with open(os.path.join(os.path.dirname(os.path.abspath(SRC)), "road_tiles_partial.txt"), "w") as f:
        f.write(chr(10).join(rows))
print("exported tiles", len(rows), flush=True)
