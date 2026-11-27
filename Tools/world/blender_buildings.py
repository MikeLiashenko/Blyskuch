"""Modular building library for the 64 km world (Nanite meshes, real geometric facade detail).

  blender -b --factory-startup -P Tools/world/blender_buildings.py -- <out_dir> [name_filter]

Every style is exported as stackable modules:
    <Style>_Base  ground floor(s)            z 0 .. base_h
    <Style>_Mid   one typical floor           z 0 .. floor_h   (instanced N times)
    <Style>_Top   roof / crown                z 0 .. ~
or a single <Style> mesh for low buildings (houses, warehouses, row houses with fixed height).
Pivot: centre of the lot FRONT edge at ground level; the street facade faces +X (UE +X too);
width runs along Y. Writes <out_dir>/catalog.json describing all styles for the UE placement.
Material slot names are UE material instance names (/Game/World/Materials).
"""
import json
import math
import os
import random
import sys

import bpy
import numpy as np

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(ARGS[0] if ARGS else "RawAssets/World/Buildings")
FILTER = ARGS[1] if len(ARGS) > 1 else ""
os.makedirs(OUT, exist_ok=True)


# =============================================================================== geometry
class G:
    def __init__(self):
        self.v, self.f, self.m, self.mats = [], [], [], []

    def mi(self, name):
        if name not in self.mats:
            self.mats.append(name)
        return self.mats.index(name)

    def poly(self, pts, mat):
        i = len(self.v)
        self.v += [tuple(p) for p in pts]
        self.f.append(tuple(range(i, i + len(pts))))
        self.m.append(self.mi(mat))

    def box_tn(self, c, t, n, ht, hn, z0, z1, mat, top=True, bottom=False):
        """box centred at c (xy) with axes t (along) and n (outward), half sizes ht, hn."""
        if ht <= 0 or hn <= 0 or z1 <= z0:
            return
        P = [(c[0] + t[0] * a * ht + n[0] * b * hn, c[1] + t[1] * a * ht + n[1] * b * hn)
             for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        # ensure CCW
        ar = sum(P[i][0] * P[(i + 1) % 4][1] - P[(i + 1) % 4][0] * P[i][1] for i in range(4))
        if ar < 0:
            P = P[::-1]
        for i in range(4):
            a, b = P[i], P[(i + 1) % 4]
            self.poly([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], mat)
        if top:
            self.poly([(p[0], p[1], z1) for p in P], mat)
        if bottom:
            self.poly([(p[0], p[1], z0) for p in P[::-1]], mat)

    def box(self, x0, y0, z0, x1, y1, z1, mat, top=True, bottom=False):
        self.box_tn(((x0 + x1) / 2, (y0 + y1) / 2), (1, 0), (0, 1), (x1 - x0) / 2, (y1 - y0) / 2, z0, z1, mat, top, bottom)

    def prism(self, pts, z0, z1, mat, top=True, mat_top=None, bottom=False):
        ar = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
        if ar < 0:
            pts = pts[::-1]
        n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            self.poly([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], mat)
        if top:
            self.poly([(p[0], p[1], z1) for p in pts], mat_top or mat)
        if bottom:
            self.poly([(p[0], p[1], z0) for p in pts[::-1]], mat)

    def cyl(self, cx, cy, r, z0, z1, mat, sides=16):
        self.prism([(cx + r * math.cos(2 * math.pi * i / sides), cy + r * math.sin(2 * math.pi * i / sides)) for i in range(sides)], z0, z1, mat)

    def quad_facing(self, a, b, z0, z1, n, mat):
        """vertical quad between xy points a..b facing the outward normal n."""
        t = (b[0] - a[0], b[1] - a[1])
        if t[0] * n[1] - t[1] * n[0] > 0:  # wrong winding -> swap
            a, b = b, a
        self.poly([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], mat)

    def gable(self, x0, y0, x1, y1, z, rh, ov, mat, gable_mat, along_y=True):
        """gable roof over rect; ridge along y if along_y."""
        if along_y:
            xm = (x0 + x1) / 2
            a, b, c, d = (x0 - ov, y0 - ov, z), (x0 - ov, y1 + ov, z), (x1 + ov, y1 + ov, z), (x1 + ov, y0 - ov, z)
            r0, r1 = (xm, y0 - ov, z + rh), (xm, y1 + ov, z + rh)
            self.poly([d, c, r1, r0], mat)
            self.poly([b, a, r0, r1], mat)
            self.poly([(x0, y0, z), (x1, y0, z), (xm, y0, z + rh - ov * rh / ((x1 - x0) / 2 + ov))], gable_mat)
            self.poly([(x1, y1, z), (x0, y1, z), (xm, y1, z + rh - ov * rh / ((x1 - x0) / 2 + ov))], gable_mat)
            self.poly([a, b, c, d], mat)  # soffit
        else:
            ym = (y0 + y1) / 2
            a, b, c, d = (x0 - ov, y0 - ov, z), (x1 + ov, y0 - ov, z), (x1 + ov, y1 + ov, z), (x0 - ov, y1 + ov, z)
            r0, r1 = (x0 - ov, ym, z + rh), (x1 + ov, ym, z + rh)
            self.poly([a, b, r1, r0], mat)
            self.poly([c, d, r0, r1], mat)
            self.poly([(x0, y1, z), (x0, y0, z), (x0, ym, z + rh - ov * rh / ((y1 - y0) / 2 + ov))], gable_mat)
            self.poly([(x1, y0, z), (x1, y1, z), (x1, ym, z + rh - ov * rh / ((y1 - y0) / 2 + ov))], gable_mat)
            self.poly([a, b, c, d][::-1], mat)

    def hip(self, x0, y0, x1, y1, z, rh, ov, mat):
        X0, Y0, X1, Y1 = x0 - ov, y0 - ov, x1 + ov, y1 + ov
        w, d = X1 - X0, Y1 - Y0
        cx, cy = (X0 + X1) / 2, (Y0 + Y1) / 2
        if w >= d:
            r0, r1 = (cx - (w - d) / 2, cy, z + rh), (cx + (w - d) / 2, cy, z + rh)
            self.poly([(X0, Y0, z), (X1, Y0, z), r1, r0], mat)
            self.poly([(X1, Y1, z), (X0, Y1, z), r0, r1], mat)
            self.poly([(X1, Y0, z), (X1, Y1, z), r1], mat)
            self.poly([(X0, Y1, z), (X0, Y0, z), r0], mat)
        else:
            r0, r1 = (cx, cy - (d - w) / 2, z + rh), (cx, cy + (d - w) / 2, z + rh)
            self.poly([(X1, Y0, z), (X1, Y1, z), r1, r0], mat)
            self.poly([(X0, Y1, z), (X0, Y0, z), r0, r1], mat)
            self.poly([(X0, Y0, z), (X1, Y0, z), r0], mat)
            self.poly([(X1, Y1, z), (X0, Y1, z), r1], mat)
        self.poly([(X0, Y0, z), (X0, Y1, z), (X1, Y1, z), (X1, Y0, z)], mat)  # soffit (faces down)


def rect_edges(x0, y0, x1, y1):
    """CCW edges (a, b, t, n, length)."""
    P = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    out = []
    for i in range(4):
        a, b = P[i], P[(i + 1) % 4]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        t = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        out.append((a, b, t, (t[1], -t[0]), L))
    return out


def poly_edges(P):
    out = []
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 1e-3:
            continue
        t = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        out.append((a, b, t, (t[1], -t[0]), L))
    return out


def along(a, t, n, s, o):
    return (a[0] + t[0] * s + n[0] * o, a[1] + t[1] * s + n[1] * o)


# =============================================================================== facade elements
def punched_storey(g, edge, z0, z1, S, rnd, plain=False):
    """wall storey with recessed windows. S = style dict."""
    a, b, t, n, L = edge
    th = S.get("wall_t", 0.3)
    wall = S["wall"]
    if plain or L < 2.0:
        g.box_tn(along(a, t, n, L / 2, -th / 2), t, n, L / 2, th / 2, z0, z1, wall, top=False)
        return
    bay = S["bay"]
    nb = max(1, int(round(L / bay)))
    bay = L / nb
    ww = min(S["win_w"], bay - 0.5)
    wh = min(S["win_h"], z1 - z0 - S["sill"] - 0.25)
    sill = S["sill"]
    rd = S.get("recess", 0.16)
    frame = S["frame"]
    glass = S["glass"]
    pw = (bay - ww) / 2
    for i in range(nb):
        s = (i + 0.5) * bay
        for side in (-1, 1):
            c = along(a, t, n, s + side * (ww / 2 + pw / 2), -th / 2)
            g.box_tn(c, t, n, pw / 2, th / 2, z0, z1, wall, top=False)
        c = along(a, t, n, s, -th / 2)
        g.box_tn(c, t, n, ww / 2, th / 2, z0, z0 + sill, wall)
        g.box_tn(c, t, n, ww / 2, th / 2, z0 + sill + wh, z1, wall, top=False, bottom=True)
        # glass and frame in the recess
        p0, p1 = along(a, t, n, s - ww / 2, -rd), along(a, t, n, s + ww / 2, -rd)
        g.quad_facing(p0, p1, z0 + sill, z0 + sill + wh, n, glass)
        fz0, fz1 = z0 + sill, z0 + sill + wh
        fc = along(a, t, n, s, -rd + 0.04)
        for sd in (-1, 1):
            g.box_tn(along(a, t, n, s + sd * (ww / 2 - 0.035), -rd + 0.04), t, n, 0.035, 0.05, fz0, fz1, frame)
        g.box_tn(fc, t, n, ww / 2, 0.05, fz1 - 0.07, fz1, frame, bottom=True)
        g.box_tn(fc, t, n, ww / 2, 0.05, fz0, fz0 + 0.07, frame)
        if S.get("mullion", True) and ww > 1.1:
            g.box_tn(fc, t, n, 0.03, 0.04, fz0, fz1, frame)
        if S.get("transom") and wh > 1.6:
            g.box_tn(fc, t, n, ww / 2, 0.04, fz1 - 0.55, fz1 - 0.5, frame)
        # sill ledge
        if S.get("ledge", True):
            g.box_tn(along(a, t, n, s, 0.03), t, n, ww / 2 + 0.1, 0.09, z0 + sill - 0.06, z0 + sill, S.get("trim", wall), bottom=True)
        if S.get("lintel_trim"):
            g.box_tn(along(a, t, n, s, 0.03), t, n, ww / 2 + 0.15, 0.06, fz1, fz1 + 0.18, S.get("trim", wall), bottom=True)
        if S.get("shutters") and rnd.random() < 0.9:
            for sd in (-1, 1):
                g.box_tn(along(a, t, n, s + sd * (ww / 2 + 0.3), 0.04), t, n, 0.28, 0.03, fz0, fz1, S["shutters"], bottom=True)
        if S.get("ac") and rnd.random() < S["ac"]:
            sd = rnd.choice((-1, 1))
            c = along(a, t, n, s + sd * (ww / 2 + pw / 2), 0.32)
            g.box_tn(c, t, n, 0.42, 0.3, z0 + sill - 0.2, z0 + sill + 0.4, "MI_AC_Unit", bottom=True)
    # floor band
    if S.get("band"):
        g.box_tn(along(a, t, n, L / 2, 0.02), t, n, L / 2 + 0.02, 0.06, z0, z0 + S["band"], S.get("trim", wall), bottom=True)


def curtain_storey(g, edge, z0, z1, S):
    """glass curtain wall: vision glass, spandrel band, mullions/transoms."""
    a, b, t, n, L = edge
    sp = min(S.get("spandrel", 0.9), z1 - z0)
    if z1 - z0 - sp > 0.05:
        g.quad_facing(a, b, z0 + sp, z1, n, S["glass"])
    g.quad_facing(a, b, z0, z0 + sp, n, S.get("spandrel_mat", S["glass_spandrel"]))
    k = max(1, int(round(L / S["bay"])))
    fr = S["frame"]
    for i in range(k + 1):
        c = along(a, t, n, L * i / k, 0.04)
        g.box_tn(c, t, n, 0.04 if 0 < i < k else 0.08, 0.08, z0, z1, fr, top=False)
    g.box_tn(along(a, t, n, L / 2, 0.04), t, n, L / 2, 0.08, z0 + sp - 0.05, z0 + sp + 0.05, fr, bottom=True)
    g.box_tn(along(a, t, n, L / 2, 0.04), t, n, L / 2, 0.08, z0, z0 + 0.06, fr, bottom=True)
    # back face so the building is closed from inside (cheap)
    if S.get("fins"):
        for i in range(0, k + 1, S["fins"]):
            c = along(a, t, n, L * i / k, 0.25)
            g.box_tn(c, t, n, 0.06, 0.25, z0, z1, S.get("fin_mat", fr), top=False)


def storefront(g, edge, z0, z1, S, rnd):
    """ground floor shops: big glazing, doors, sign band, awnings."""
    a, b, t, n, L = edge
    wall = S.get("base_wall", S["wall"])
    bay = S.get("shop_bay", 6.0)
    nb = max(1, int(round(L / bay)))
    bay = L / nb
    gh = (z1 - z0) - 1.1
    for i in range(nb):
        s = (i + 0.5) * bay
        for sd in (-1, 1):
            g.box_tn(along(a, t, n, s + sd * (bay / 2 - 0.3), -0.2), t, n, 0.3, 0.2, z0, z1, wall, top=False)
        g.box_tn(along(a, t, n, s, -0.2), t, n, bay / 2 - 0.6, 0.2, z0, z0 + 0.45, wall)
        g.box_tn(along(a, t, n, s, -0.2), t, n, bay / 2 - 0.6, 0.2, z0 + gh, z1, wall, top=False, bottom=True)
        p0, p1 = along(a, t, n, s - bay / 2 + 0.6, -0.3), along(a, t, n, s + bay / 2 - 0.6, -0.3)
        g.quad_facing(p0, p1, z0 + 0.45, z0 + gh, n, "MI_Glass_Shop")
        # frame grid
        fr = S.get("shop_frame", "MI_Frame_Dark")
        for k2 in range(4):
            c = along(a, t, n, s - bay / 2 + 0.6 + (bay - 1.2) * k2 / 3, -0.26)
            g.box_tn(c, t, n, 0.04, 0.05, z0 + 0.45, z0 + gh, fr)
        g.box_tn(along(a, t, n, s, -0.26), t, n, bay / 2 - 0.6, 0.05, z0 + gh - 0.08, z0 + gh, fr, bottom=True)
        g.box_tn(along(a, t, n, s, -0.26), t, n, bay / 2 - 0.6, 0.05, z0 + gh - 0.75, z0 + gh - 0.7, fr, bottom=True)
        # sign band
        sc = rnd.choice(S.get("signs", ["MI_Sign_Dark"]))
        g.box_tn(along(a, t, n, s, 0.05), t, n, bay / 2 - 0.9, 0.06, z0 + gh + 0.15, z0 + gh + 0.85, sc, bottom=True)
        # awning
        if S.get("awnings") and rnd.random() < S.get("awning_p", 0.7):
            am = rnd.choice(S["awnings"])
            ah, ad = z0 + gh - 0.05, 1.3
            p0, p1 = along(a, t, n, s - bay / 2 + 0.7, 0.0), along(a, t, n, s + bay / 2 - 0.7, 0.0)
            q0, q1 = along(a, t, n, s - bay / 2 + 0.7, ad), along(a, t, n, s + bay / 2 - 0.7, ad)
            g.poly([(p0[0], p0[1], ah), (p1[0], p1[1], ah), (q1[0], q1[1], ah - 0.7), (q0[0], q0[1], ah - 0.7)][::1], am)
            g.poly([(q0[0], q0[1], ah - 0.7), (q1[0], q1[1], ah - 0.7), (p1[0], p1[1], ah), (p0[0], p0[1], ah)], am)
            g.quad_facing(q0, q1, ah - 1.0, ah - 0.7, n, am)
    g.box_tn(along(a, t, n, L / 2, 0.04), t, n, L / 2 + 0.04, 0.1, z1 - 0.25, z1, S.get("trim", wall), bottom=True)


def lobby(g, edge, z0, z1, S):
    """tall glass lobby with stone columns."""
    a, b, t, n, L = edge
    col = S.get("col_mat", "MI_Wall_Granite")
    k = max(2, int(round(L / 8.0)))
    g.quad_facing(along(a, t, n, 0, -1.5), along(a, t, n, L, -1.5), z0, z1, n, "MI_Glass_Shop")
    for i in range(k + 1):
        c = along(a, t, n, L * i / k, -0.45)
        g.box_tn(c, t, n, 0.45, 0.45, z0, z1, col, top=False)
        if 0 < i < k:
            for j in range(1, 3):
                cc = along(a, t, n, L * (i - 1 + j / 3) / k, -1.45)
                g.box_tn(cc, t, n, 0.05, 0.06, z0, z1, "MI_Frame_Dark", top=False)
    g.box_tn(along(a, t, n, L / 2, -0.45), t, n, L / 2, 0.45, z1 - 0.8, z1, col, top=False, bottom=True)
    # soffit of the recessed lobby
    p0, p1 = along(a, t, n, 0, -1.5), along(a, t, n, L, -1.5)
    q0, q1 = along(a, t, n, 0, 0), along(a, t, n, L, 0)
    g.poly([(q1[0], q1[1], z1 - 0.8), (q0[0], q0[1], z1 - 0.8), (p0[0], p0[1], z1 - 0.8), (p1[0], p1[1], z1 - 0.8)], col)


def roof_clutter(g, x0, y0, x1, y1, z, rnd, big=False):
    w, d = x1 - x0, y1 - y0
    n = int(w * d / (120 if big else 60)) + 2
    for _ in range(min(n, 14)):
        bw, bd = rnd.uniform(1.2, 3.5), rnd.uniform(1.2, 3.0)
        cx, cy = rnd.uniform(x0 + bw + 1, x1 - bw - 1), rnd.uniform(y0 + bd + 1, y1 - bd - 1)
        h = rnd.uniform(0.9, 2.2)
        g.box(cx - bw / 2, cy - bd / 2, z, cx + bw / 2, cy + bd / 2, z + h, "MI_AC_Unit")
        if rnd.random() < 0.5:
            g.cyl(cx, cy, min(bw, bd) * 0.3, z + h, z + h + 0.15, "MI_Metal_Dark", 12)
    for _ in range(rnd.randint(1, 4)):
        g.cyl(rnd.uniform(x0 + 1, x1 - 1), rnd.uniform(y0 + 1, y1 - 1), 0.15, z, z + rnd.uniform(0.6, 1.4), "MI_Metal_Grey", 8)
    if big and rnd.random() < 0.6:
        # elevator / stair penthouse
        pw, pd = min(9, w * 0.3), min(7, d * 0.3)
        cx, cy = (x0 + x1) / 2 + rnd.uniform(-w * 0.15, w * 0.15), (y0 + y1) / 2
        g.box(cx - pw / 2, cy - pd / 2, z, cx + pw / 2, cy + pd / 2, z + 4.2, "MI_Wall_Concrete")


def parapet(g, x0, y0, x1, y1, z, h, mat, coping="MI_Wall_Concrete", t=0.3, roof="MI_Roof_Bitumen"):
    g.poly([(x0, y0, z + 0.05), (x1, y0, z + 0.05), (x1, y1, z + 0.05), (x0, y1, z + 0.05)], roof)
    for (a, b, tt, nn, L) in rect_edges(x0, y0, x1, y1):
        g.box_tn(along(a, tt, nn, L / 2, -t / 2), tt, nn, L / 2, t / 2, z, z + h, mat, top=False)
        g.box_tn(along(a, tt, nn, L / 2, -t / 2), tt, nn, L / 2 + 0.05, t / 2 + 0.06, z + h, z + h + 0.08, coping, bottom=True)


# =============================================================================== export
CATALOG = []
EXPORTED = 0


def export(g, name):
    global EXPORTED
    if FILTER and FILTER not in name:
        return
    V = np.array(g.v, np.float64)
    keep_f, keep_m = [], []
    for f, mm in zip(g.f, g.m):
        P = V[list(f)]
        nrm = np.zeros(3)
        for k in range(1, len(f) - 1):
            nrm += np.cross(P[k] - P[0], P[k + 1] - P[0])
        if np.linalg.norm(nrm) > 1e-6:
            keep_f.append(f)
            keep_m.append(mm)
    g.f, g.m = keep_f, keep_m
    me = bpy.data.meshes.new(name)
    me.from_pydata(g.v, [], g.f)
    me.update()
    for mname in g.mats:
        me.materials.append(bpy.data.materials.get(mname) or bpy.data.materials.new(mname))
    me.polygons.foreach_set("material_index", np.array(g.m[:len(me.polygons)], np.int32))
    nl = len(me.loops)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    lv = np.empty(nl, np.int32)
    me.loops.foreach_get("vertex_index", lv)
    pn = np.empty(len(me.polygons) * 3, np.float32)
    me.polygons.foreach_get("normal", pn)
    pn = pn.reshape(-1, 3)
    lt = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_total", lt)
    n = pn[np.repeat(np.arange(len(me.polygons)), lt)]
    p = co[lv]
    flat = np.abs(n[:, 2]) > 0.7
    # wall UV: horizontal coordinate along the wall (signed so textures are not mirrored), v = height
    hu = np.where(np.abs(n[:, 0]) > np.abs(n[:, 1]), p[:, 1] * np.sign(n[:, 0] + 1e-6), -p[:, 0] * np.sign(n[:, 1] + 1e-6))
    u = np.where(flat, p[:, 0], hu)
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
    EXPORTED += 1
    print("exported", name, len(g.f), flush=True)


def register(style, kinds, w, d, floor_h, base_h, base_floors, min_f, max_f, stacked=True, weight=1.0, **extra):
    e = dict(style=style, kinds=kinds, w=w, d=d, floor_h=floor_h, base_h=base_h, base_floors=base_floors,
             min_floors=min_f, max_floors=max_f, stacked=stacked, weight=weight)
    e.update(extra)
    CATALOG.append(e)


# =============================================================================== styles
def tower_glass(name, W, D, setback, glass, spandrel, frame, rnd, chamfer=0.0, crown="box"):
    """curtain-wall office tower (stackable). footprint W x D behind a setback from the lot front."""
    x1 = -setback
    x0 = x1 - D
    y0, y1 = -W / 2, W / 2
    fh, bh = 3.9, 8.4
    S = dict(glass=glass, glass_spandrel=spandrel, frame=frame, bay=1.5, spandrel=0.95, fins=4 if rnd.random() < 0.4 else 0)
    P = [(x0 + chamfer, y0), (x1 - chamfer, y0), (x1, y0 + chamfer), (x1, y1 - chamfer), (x1 - chamfer, y1), (x0 + chamfer, y1),
         (x0, y1 - chamfer), (x0, y0 + chamfer)] if chamfer > 0 else [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    # base: double-height lobby, plaza paving, canopy
    g = G()
    g.prism([(x0 - 0.5, y0 - 0.5), (x1 + 0.5, y0 - 0.5), (x1 + 0.5, y1 + 0.5), (x0 - 0.5, y1 + 0.5)], -1.5, 0.05, "MI_Floor_Terrazzo")
    for e in poly_edges(P):
        lobby(g, e, 0.05, bh, dict(col_mat="MI_Wall_Granite"))
    g.box(x1 - 0.2, -6, bh - 1.6, x1 + 3.5, 6, bh - 1.3, "MI_Metal_Dark", bottom=True)
    g.poly([(p[0], p[1], bh - 0.05) for p in P], "MI_Wall_Concrete")
    export(g, name + "_Base")
    g = G()
    for e in poly_edges(P):
        curtain_storey(g, e, 0, fh, S)
    export(g, name + "_Mid")
    g = G()
    if crown == "box":
        for e in poly_edges(P):
            curtain_storey(g, e, 0, 4.5, dict(S, spandrel=4.5, glass_spandrel=spandrel))
        g.poly([(p[0], p[1], 4.5) for p in P], "MI_Roof_Bitumen")
        roof_clutter(g, x0 + 3, y0 + 3, x1 - 3, y1 - 3, 4.5, rnd, big=True)
        g.box(x0 + D * 0.3, -W * 0.18, 4.5, x1 - D * 0.3, W * 0.18, 10.5, spandrel)
    elif crown == "spire":
        for e in poly_edges(P):
            curtain_storey(g, e, 0, 3.0, dict(S, spandrel=3.0))
        z = 3.0
        cx, cy = (x0 + x1) / 2, 0
        for k in range(3):
            s = 1 - 0.22 * (k + 1)
            Q = [(cx + (p[0] - cx) * s, cy + (p[1] - cy) * s) for p in P]
            for e in poly_edges(Q):
                curtain_storey(g, e, z, z + 6.0, dict(S, spandrel=0.5))
            g.poly([(p[0], p[1], z + 6.0) for p in Q], spandrel)
            z += 6.0
        g.cyl(cx, cy, 0.5, z, z + 28, "MI_Metal_Grey", 12)
        g.cyl(cx, cy, 0.2, z + 28, z + 42, "MI_Metal_Grey", 8)
    else:  # slanted crown
        zt = 3.0
        for e in poly_edges(P):
            curtain_storey(g, e, 0, zt, dict(S, spandrel=zt))
        cx = (x0 + x1) / 2
        hgt = W * 0.35
        g.poly([(x0, y0, zt), (x1, y0, zt), (x0, y0, zt + hgt)], glass)
        g.poly([(x1, y1, zt), (x0, y1, zt), (x0, y1, zt + hgt)], glass)
        g.poly([(x0, y0, zt), (x0, y0, zt + hgt), (x0, y1, zt + hgt), (x0, y1, zt)], glass)
        g.poly([(x1, y0, zt), (x1, y1, zt), (x0, y1, zt + hgt), (x0, y0, zt + hgt)], glass)
    export(g, name + "_Top")


def tower_stone(name, W, D, setback, wall, glass, frame, trim, rnd):
    x1 = -setback
    x0 = x1 - D
    y0, y1 = -W / 2, W / 2
    fh, bh = 3.8, 7.6
    S = dict(wall=wall, glass=glass, frame=frame, trim=trim, bay=rnd.choice((2.4, 3.0, 3.2)), win_w=1.5, win_h=2.3, sill=0.85,
             recess=0.25, wall_t=0.45, mullion=True, transom=True, band=0.0)
    S["win_w"] = S["bay"] * rnd.uniform(0.55, 0.7)
    g = G()
    g.prism([(x0 - 0.5, y0 - 0.5), (x1 + 0.5, y0 - 0.5), (x1 + 0.5, y1 + 0.5), (x0 - 0.5, y1 + 0.5)], -1.5, 0.05, "MI_Floor_Terrazzo")
    for e in rect_edges(x0, y0, x1, y1):
        lobby(g, e, 0.05, bh, dict(col_mat=trim))
    g.poly([(x0, y0, bh), (x1, y0, bh), (x1, y1, bh), (x0, y1, bh)], "MI_Wall_Concrete")
    export(g, name + "_Base")
    g = G()
    for e in rect_edges(x0, y0, x1, y1):
        punched_storey(g, e, 0, fh, S, rnd)
        # vertical piers proud of the wall every 2 bays
        a, b, t, n, L = e
        nb = max(1, int(round(L / S["bay"])))
        for i in range(0, nb + 1, 2):
            g.box_tn(along(a, t, n, L * i / nb, 0.12), t, n, 0.3, 0.12, 0, fh, trim, top=False)
    export(g, name + "_Mid")
    g = G()
    parapet(g, x0, y0, x1, y1, 0, 1.6, wall, coping=trim, t=0.45)
    for e in rect_edges(x0, y0, x1, y1):
        a, b, t, n, L = e
        g.box_tn(along(a, t, n, L / 2, 0.2), t, n, L / 2 + 0.2, 0.25, 0, 0.6, trim, bottom=True)
    roof_clutter(g, x0 + 2, y0 + 2, x1 - 2, y1 - 2, 0.05, rnd, big=True)
    export(g, name + "_Top")


def resi_tower(name, W, D, setback, wall, glass, rnd, fh=3.2):
    """residential tower with continuous balconies and glass railings (Miami condo)."""
    x1 = -setback
    x0 = x1 - D
    y0, y1 = -W / 2, W / 2
    bh = 6.0
    g = G()
    g.prism([(x0 - 0.5, y0 - 0.5), (x1 + 0.5, y0 - 0.5), (x1 + 0.5, y1 + 0.5), (x0 - 0.5, y1 + 0.5)], -1.5, 0.05, "MI_Floor_Terrazzo")
    for e in rect_edges(x0, y0, x1, y1):
        lobby(g, e, 0.05, bh, dict(col_mat=wall))
    g.box(x1 - 0.5, -7, bh - 1.0, x1 + 4.0, 7, bh - 0.7, wall, bottom=True)
    g.poly([(x0, y0, bh), (x1, y0, bh), (x1, y1, bh), (x0, y1, bh)], wall)
    export(g, name + "_Base")
    g = G()
    bd = 1.8
    S = dict(glass=glass, glass_spandrel=glass, frame="MI_Frame_White", bay=1.6, spandrel=0.12)
    # balcony slab with glass railing
    g.box(x0 - bd, y0 - bd, 0, x1 + bd, y1 + bd, 0.25, wall, bottom=True)
    for e in rect_edges(x0 - bd, y0 - bd, x1 + bd, y1 + bd):
        a, b, t, n, L = e
        g.quad_facing(along(a, t, n, 0, -0.05), along(a, t, n, L, -0.05), 0.25, 1.3, n, "MI_Glass_Railing")
        g.quad_facing(along(a, t, n, L, -0.07), along(a, t, n, 0, -0.07), 0.25, 1.3, (-n[0], -n[1]), "MI_Glass_Railing")
        g.box_tn(along(a, t, n, L / 2, -0.06), t, n, L / 2, 0.04, 1.28, 1.34, "MI_Frame_White")
    for e in rect_edges(x0, y0, x1, y1):
        curtain_storey(g, e, 0.25, fh, S)
        a, b, t, n, L = e
        k = max(1, int(L / 7.5))
        for i in range(1, k):
            g.box_tn(along(a, t, n, L * i / k, bd / 2), t, n, 0.1, bd / 2, 0.25, fh, wall, top=False)
    g.poly([(x0, y0, fh - 0.02), (x1, y0, fh - 0.02), (x1, y1, fh - 0.02), (x0, y1, fh - 0.02)][::-1], wall)  # balcony ceiling
    export(g, name + "_Mid")
    g = G()
    g.box(x0 - bd, y0 - bd, 0, x1 + bd, y1 + bd, 0.35, wall, bottom=True)
    parapet(g, x0, y0, x1, y1, 0.35, 1.2, wall, coping=wall)
    roof_clutter(g, x0 + 2, y0 + 2, x1 - 2, y1 - 2, 0.4, rnd, big=True)
    if rnd.random() < 0.5:
        g.box(x0 + D * 0.25, y0 + W * 0.2, 0.35, x1 - D * 0.25, y1 - W * 0.2, 5.5, wall)
    export(g, name + "_Top")


def midrise(name, W, D, setback, S, rnd, shops=True, fh=3.6, gh=4.6, cornice=True):
    """masonry / plaster mid-rise (stackable), shops on the ground floor."""
    x1 = -setback
    x0 = x1 - D
    y0, y1 = -W / 2, W / 2
    g = G()
    g.box(x0, y0, -1.5, x1, y1, 0.05, S["wall"])
    E = rect_edges(x0, y0, x1, y1)
    for i, e in enumerate(E):
        if i == 1 and shops:
            storefront(g, e, 0.05, gh, S, rnd)
        else:
            punched_storey(g, e, 0.05, gh, dict(S, sill=1.2), rnd, plain=(i == 3 and rnd.random() < 0.5))
    g.poly([(x0, y0, gh), (x1, y0, gh), (x1, y1, gh), (x0, y1, gh)], S["wall"])
    export(g, name + "_Base")
    g = G()
    for i, e in enumerate(E):
        punched_storey(g, e, 0, fh, S, rnd)
    export(g, name + "_Mid")
    g = G()
    parapet(g, x0, y0, x1, y1, 0, 1.1, S["wall"], coping=S.get("trim", S["wall"]))
    if cornice:
        for e in E:
            a, b, t, n, L = e
            g.box_tn(along(a, t, n, L / 2, 0.25), t, n, L / 2 + 0.25, 0.3, 0.7, 1.0, S.get("trim", S["wall"]), bottom=True)
            g.box_tn(along(a, t, n, L / 2, 0.12), t, n, L / 2 + 0.12, 0.15, 0.45, 0.7, S.get("trim", S["wall"]), bottom=True)
    roof_clutter(g, x0 + 1.5, y0 + 1.5, x1 - 1.5, y1 - 1.5, 0.05, rnd)
    if rnd.random() < 0.35:   # rooftop water tank
        cx, cy = x0 + D * 0.3, y0 + W * 0.3
        for k in range(4):
            g.box(cx - 1.6 + (k % 2) * 3.0, cy - 1.6 + (k // 2) * 3.0, 0, cx - 1.4 + (k % 2) * 3.0, cy - 1.4 + (k // 2) * 3.0, 3.0, "MI_Metal_Dark")
        g.cyl(cx, cy, 1.7, 3.0, 6.2, "MI_Wood_Dark", 18)
        g.cyl(cx, cy, 1.85, 6.2, 6.5, "MI_Metal_Dark", 18)
    export(g, name + "_Top")


def rowhouse(name, W, D, floors, S, rnd, fh=3.6, gh=4.5):
    """old-town commercial row building (single mesh), shop front facing +X."""
    x1, x0 = 0.0, -D
    y0, y1 = -W / 2, W / 2
    g = G()
    g.box(x0, y0, -1.5, x1, y1, 0.05, S["wall"])
    E = rect_edges(x0, y0, x1, y1)
    storefront(g, E[1], 0.05, gh, S, rnd)
    for i in (0, 2, 3):
        punched_storey(g, E[i], 0.05, gh, S, rnd, plain=True)
    z = gh
    for f in range(floors - 1):
        punched_storey(g, E[1], z, z + fh, S, rnd)
        punched_storey(g, E[3], z, z + fh, dict(S, bay=4.0), rnd)
        for i in (0, 2):
            punched_storey(g, E[i], z, z + fh, S, rnd, plain=True)
        z += fh
    ph = rnd.choice((1.0, 1.4, 2.2))
    parapet(g, x0, y0, x1, y1, z, ph, S["wall"], coping=S.get("trim", S["wall"]))
    a, b, t, n, L = E[1]
    tr = S.get("trim", S["wall"])
    g.box_tn(along(a, t, n, L / 2, 0.22), t, n, L / 2, 0.28, z - 0.1, z + 0.35, tr, bottom=True)
    if rnd.random() < 0.5:   # stepped / pediment parapet
        g.box_tn(along(a, t, n, L / 2, -0.15), t, n, L * 0.22, 0.15, z + ph, z + ph + 1.0, S["wall"])
        g.box_tn(along(a, t, n, L / 2, -0.15), t, n, L * 0.22 + 0.08, 0.2, z + ph + 1.0, z + ph + 1.1, tr, bottom=True)
    if S.get("fire_escape") and floors > 2:
        fe0, fe1 = -W * 0.3, W * 0.1
        for k in range(1, floors):
            zz = gh + (k - 1) * fh
            g.box(x1, fe0, zz - 0.05, x1 + 1.3, fe1, zz, "MI_Metal_Dark", bottom=True)
            for yy in (fe0, fe1):
                g.box(x1 + 1.25, yy - 0.02, zz, x1 + 1.3, yy + 0.02, zz + 1.0, "MI_Metal_Dark")
            g.box(x1 + 1.27, fe0, zz + 0.95, x1 + 1.3, fe1, zz + 1.0, "MI_Metal_Dark")
    roof_clutter(g, x0 + 1, y0 + 1, x1 - 1, y1 - 1, z + 0.05, rnd)
    export(g, name)


def apartment(name, W, D, setback, S, rnd, fh=3.1, balconies=True):
    """walk-up / garden apartments (stackable)."""
    x1 = -setback
    x0 = x1 - D
    y0, y1 = -W / 2, W / 2
    E = rect_edges(x0, y0, x1, y1)
    g = G()
    g.box(x0, y0, -1.5, x1, y1, 0.45, "MI_Wall_Concrete")
    for i, e in enumerate(E):
        punched_storey(g, e, 0.45, 0.45 + fh, S, rnd)
    a, b, t, n, L = E[1]
    # entrance canopy and door
    g.box_tn(along(a, t, n, L / 2, 1.0), t, n, 1.8, 1.0, 3.0, 3.2, S.get("trim", S["wall"]), bottom=True)
    g.box_tn(along(a, t, n, L / 2, 0.02), t, n, 0.9, 0.04, 0.45, 2.7, "MI_Door_Glass")
    g.box(x1, -1.8, 0.0, x1 + 2.2, 1.8, 0.45, "MI_Wall_Concrete")
    export(g, name + "_Base")
    g = G()
    for e in E:
        punched_storey(g, e, 0, fh, S, rnd)
    if balconies:
        a, b, t, n, L = E[1]
        nb = max(1, int(round(L / S["bay"])))
        bay = L / nb
        for i in range(0, nb, 2):
            s = (i + 0.5) * bay
            c = along(a, t, n, s, 0.7)
            g.box_tn(c, t, n, bay * 0.45, 0.7, 0, 0.18, S.get("trim", S["wall"]), bottom=True)
            for sd in (-1, 1):
                g.box_tn(along(a, t, n, s + sd * bay * 0.45, 0.7), t, n, 0.03, 0.7, 0.18, 1.1, "MI_Metal_Dark")
            g.box_tn(along(a, t, n, s, 1.38), t, n, bay * 0.45, 0.03, 0.18, 1.1, "MI_Metal_Dark")
            for k in range(int(bay * 0.9 / 0.12)):
                g.box_tn(along(a, t, n, s - bay * 0.45 + k * 0.12, 1.38), t, n, 0.012, 0.012, 0.18, 1.05, "MI_Metal_Dark", top=False)
    export(g, name + "_Mid")
    g = G()
    if S.get("roof") == "tile":
        g.hip(x0, y0, x1, y1, 0, min(W, D) * 0.28, 0.6, S.get("roof_mat", "MI_Roof_Clay"))
    else:
        parapet(g, x0, y0, x1, y1, 0, 0.9, S["wall"], coping=S.get("trim", S["wall"]))
        roof_clutter(g, x0 + 1, y0 + 1, x1 - 1, y1 - 1, 0.05, rnd)
    export(g, name + "_Top")


def house(name, rnd, wall, roof, lotw=21.0, two=False, garage=True, florida=False):
    g = G()
    hw = rnd.uniform(11.0, 14.0) if not two else rnd.uniform(9.5, 12.0)
    hd = rnd.uniform(10.0, 13.0)
    sb = rnd.uniform(6.5, 9.0)
    x1, x0 = -sb, -sb - hd
    y0 = -lotw / 2 + 1.5
    if garage:
        y0 = -lotw / 2 + 1.5 + 6.6
    y1 = min(lotw / 2 - 1.5, y0 + hw)
    S = dict(wall=wall, glass="MI_Glass_Window", frame="MI_Frame_White", trim="MI_Frame_White", bay=3.2, win_w=1.3,
             win_h=1.45, sill=0.9, recess=0.12, wall_t=0.25, shutters=rnd.choice((None, "MI_Shutter_Green", "MI_Shutter_Dark", None)),
             ac=0.0)
    fh = 2.9
    g.box(x0 - 0.3, y0 - 0.3, -1.0, x1 + 0.3, y1 + 0.3, 0.45, "MI_Wall_Concrete")
    E = rect_edges(x0, y0, x1, y1)
    floors = 2 if two else 1
    z = 0.45
    for f in range(floors):
        for e in E:
            punched_storey(g, e, z, z + fh, S, rnd)
        z += fh
    # front door + porch steps
    a, b, t, n, L = E[1]
    dpos = L * rnd.uniform(0.3, 0.7)
    g.box_tn(along(a, t, n, dpos, 0.05), t, n, 0.55, 0.06, 0.45, 2.6, rnd.choice(("MI_Door_Wood", "MI_Door_White", "MI_Door_Red")))
    g.box_tn(along(a, t, n, dpos, 0.8), t, n, 1.2, 0.8, 0.0, 0.3, "MI_Wall_Concrete")
    if rnd.random() < 0.5:   # porch roof on columns
        g.box_tn(along(a, t, n, dpos, 1.3), t, n, 1.8, 1.3, 2.75, 2.9, "MI_Frame_White", bottom=True)
        for sd in (-1, 1):
            g.box_tn(along(a, t, n, dpos + sd * 1.6, 2.4), t, n, 0.1, 0.1, 0.3, 2.75, "MI_Frame_White")
    rh = (min(hw, hd) * rnd.uniform(0.28, 0.38)) if not florida else min(hw, hd) * 0.22
    if rnd.random() < 0.6 or florida:
        g.hip(x0, y0, x1, y1, z, rh, 0.6, roof)
    else:
        g.gable(x0, y0, x1, y1, z, rh, 0.5, roof, wall, along_y=True)
    if rnd.random() < 0.5:
        cx, cy = x0 + hd * 0.3, y0 + 1.2
        g.box(cx - 0.5, cy - 0.5, z, cx + 0.5, cy + 0.5, z + rh + 1.0, wall)
    if garage:
        gy0, gy1 = -lotw / 2 + 1.5, -lotw / 2 + 1.5 + 6.6
        gx1 = -sb - rnd.uniform(0.0, 1.5)
        gx0 = gx1 - 7.0
        g.box(gx0, gy0, -1.0, gx1, gy1, 0.15, "MI_Wall_Concrete")
        for e in rect_edges(gx0, gy0, gx1, gy1):
            punched_storey(g, e, 0.15, 2.9, S, rnd, plain=True)
        ga, gb, gt, gn, gL = rect_edges(gx0, gy0, gx1, gy1)[1]
        g.box_tn(along(ga, gt, gn, gL / 2, 0.04), gt, gn, 2.5, 0.05, 0.15, 2.35, "MI_Garage_Door")
        for k in range(1, 5):
            g.box_tn(along(ga, gt, gn, gL / 2, 0.1), gt, gn, 2.5, 0.02, 0.15 + k * 0.44 - 0.02, 0.15 + k * 0.44, "MI_Garage_Door", bottom=True)
        if rnd.random() < 0.5:
            g.hip(gx0, gy0, gx1, gy1, 2.9, 1.6, 0.4, roof)
        else:
            parapet(g, gx0, gy0, gx1, gy1, 2.9, 0.3, wall, coping="MI_Frame_White", t=0.2)
        # driveway to the street
        g.box(gx1, gy0 + 0.4, -0.3, 0.0, gy1 - 0.4, 0.08, "MI_Driveway")
    # front walk
    g.box(x1, y0 + (dpos if True else 0) - 0.7, -0.3, 0.0, y0 + dpos + 0.7, 0.06, "MI_Driveway")
    # backyard fence (wood) and maybe a pool
    fx0 = x0 - rnd.uniform(8, 14)
    for (ya, yb) in ((-lotw / 2 + 0.1, -lotw / 2 + 0.2), (lotw / 2 - 0.2, lotw / 2 - 0.1)):
        g.box(fx0, ya, 0, x0 + 1.0, yb, 1.8, "MI_Fence_Wood")
    g.box(fx0, -lotw / 2 + 0.1, 0, fx0 + 0.1, lotw / 2 - 0.1, 1.8, "MI_Fence_Wood")
    if florida and rnd.random() < 0.6:
        px1 = x0 - 2.0
        g.box(px1 - 6.5, -2.2, -0.2, px1 - 0.0, 2.2, 0.1, "MI_Driveway")
        g.box(px1 - 6.0, -1.8, -0.2, px1 - 0.5, 1.8, 0.08, "MI_Pool_Water")
    export(g, name)
    return hd + sb


def warehouse(name, W, D, H, rnd):
    g = G()
    x1, x0 = -6.0, -6.0 - D
    y0, y1 = -W / 2, W / 2
    wall = rnd.choice(("MI_Wall_Corrugated", "MI_Wall_Factory", "MI_Wall_Concrete"))
    g.box(x0, y0, -1.0, x1, y1, 1.1, "MI_Wall_Concrete")   # dock-height slab
    for e in rect_edges(x0, y0, x1, y1):
        a, b, t, n, L = e
        g.box_tn(along(a, t, n, L / 2, -0.15), t, n, L / 2, 0.15, 1.1, H, wall, top=False)
        k = int(L / 6)
        for i in range(k + 1):
            g.box_tn(along(a, t, n, L * i / max(k, 1), 0.1), t, n, 0.15, 0.12, 1.1, H, "MI_Metal_Grey", top=False)
        if e is rect_edges(x0, y0, x1, y1)[1] or abs(n[0]) > 0.5 and n[0] > 0:
            for i in range(1, k, 2):
                c = along(a, t, n, L * i / k, 0.05)
                g.box_tn(c, t, n, 1.6, 0.06, 1.1, 4.6, "MI_Garage_Door")
                g.box_tn(along(a, t, n, L * i / k, 0.9), t, n, 1.9, 0.9, 4.9, 5.1, "MI_Metal_Grey", bottom=True)
    g.poly([(x0, y0, H), (x1, y0, H), (x1, y1, H), (x0, y1, H)], "MI_Metal_Grey")
    for k in range(4):
        g.box(x0 + D * (k + 1) / 5 - 1.2, -W * 0.3, H, x0 + D * (k + 1) / 5 + 1.2, W * 0.3, H + 0.5, "MI_Glass_Dark")
    roof_clutter(g, x0 + 3, y0 + 3, x1 - 3, y1 - 3, H, rnd)
    g.box(x1, y0, -0.3, 0.0, y1, 0.05, "MI_Driveway")
    export(g, name)


# =============================================================================== catalogue
WALLS_PLASTER = ["MI_Wall_Stucco", "MI_Wall_Plaster_Cream", "MI_Wall_Plaster_Pink", "MI_Wall_Plaster_Mint", "MI_Wall_Plaster_Blue",
                 "MI_Wall_Plaster_Yellow", "MI_Wall_Beige"]
WALLS_MASONRY = ["MI_Wall_BrickRed", "MI_Wall_Brick", "MI_Wall_PaintedBrick", "MI_Wall_Beige", "MI_Wall_Plaster_Yellow",
                 "MI_Wall_Plaster_Cream"]
SIGNS = ["MI_Sign_Dark", "MI_Sign_Red", "MI_Sign_Blue", "MI_Sign_Green", "MI_Sign_White"]
AWN = ["MI_Awning_Red", "MI_Awning_Green", "MI_Awning_Blue", "MI_Awning_Stripe", "MI_Awning_Dark"]


def build_all():
    rnd = random.Random(42)
    # --- glass towers (lot 43 x 43 and 90 x 90)
    glasses = [("MI_Glass_Blue", "MI_Spandrel_Blue"), ("MI_Glass_Dark", "MI_Spandrel_Dark"), ("MI_Glass_Green", "MI_Spandrel_Green"),
               ("MI_Glass_Silver", "MI_Spandrel_Silver")]
    i = 0
    for lot, W in ((43, 37.0), (90, 46.0)):
        for gl, spd in glasses:
            for crown in ("box", "spire", "slant"):
                if lot == 43 and crown == "slant":
                    continue
                i += 1
                nm = f"SM_Bld_TowerGlass_{i:02d}"
                ch = rnd.choice((0.0, 0.0, 4.0))
                tower_glass(nm, W, W, (lot - W) / 2, gl, spd, rnd.choice(("MI_Frame_Dark", "MI_Frame_Alu")), rnd, chamfer=ch, crown=crown)
                register(nm, ["tower"], lot, lot, 3.9, 8.4, 2, 14, 99, lot=lot, weight=1.0 if crown == "box" else 0.5)
    for k in range(6):
        nm = f"SM_Bld_TowerStone_{k + 1:02d}"
        wall = ["MI_Wall_ConcreteFacade", "MI_Wall_FacadeTiles", "MI_Wall_Beige", "MI_Wall_Granite", "MI_Wall_Concrete", "MI_Wall_BrickRed"][k]
        tower_stone(nm, 37.0, 37.0, 3.0, wall, rnd.choice(("MI_Glass_Dark", "MI_Glass_Blue", "MI_Glass_Window")),
                    rnd.choice(("MI_Frame_Dark", "MI_Frame_Alu")), rnd.choice(("MI_Wall_Granite", "MI_Wall_Concrete", wall)), rnd)
        register(nm, ["tower", "office"], 43, 43, 3.8, 7.6, 2, 8, 45, lot=43, weight=0.8)
    # --- residential towers / condos
    for k in range(6):
        nm = f"SM_Bld_ResiTower_{k + 1:02d}"
        W, D = ((28, 28), (30, 24), (26, 32))[k % 3]
        resi_tower(nm, W, D, 5.0, rnd.choice(("MI_Wall_Stucco", "MI_Wall_Plaster_Cream", "MI_Wall_Concrete")),
                   rnd.choice(("MI_Glass_Blue", "MI_Glass_Green", "MI_Glass_Dark")), rnd)
        register(nm, ["midrise", "tower", "condo"], 34, 46, 3.2, 6.0, 2, 9, 70, weight=1.0)
    for k in range(3):
        nm = f"SM_Bld_Condo_{k + 1:02d}"
        resi_tower(nm, 52.0, 22.0, 12.0, rnd.choice(("MI_Wall_Stucco", "MI_Wall_Plaster_Cream")),
                   rnd.choice(("MI_Glass_Blue", "MI_Glass_Green")), rnd)
        register(nm, ["condo", "hotel"], 88, 62, 3.2, 6.0, 2, 5, 50, weight=1.0)
    # --- masonry mid-rise offices / lofts
    for k in range(8):
        nm = f"SM_Bld_Midrise_{k + 1:02d}"
        wall = WALLS_MASONRY[k % len(WALLS_MASONRY)]
        S = dict(wall=wall, glass=rnd.choice(("MI_Glass_Window", "MI_Glass_Dark")), frame=rnd.choice(("MI_Frame_White", "MI_Frame_Dark")),
                 trim=rnd.choice(("MI_Wall_Concrete", "MI_Wall_Beige", "MI_Frame_White")), bay=rnd.choice((2.6, 3.0, 3.4)),
                 win_w=1.5, win_h=2.1, sill=0.9, recess=0.2, wall_t=0.4, transom=True, band=0.25, lintel_trim=rnd.random() < 0.5,
                 ac=0.15, signs=SIGNS, awnings=AWN, fire_escape=False)
        S["win_w"] = S["bay"] * 0.55
        midrise(nm, 38.0, 38.0, 2.5, S, rnd)
        register(nm, ["office", "midrise"], 43, 43, 3.6, 4.6, 1, 3, 18, weight=1.0)
    # --- apartments (lot w 25-46, d 46)
    for k, W in enumerate((22, 28, 34, 40, 22, 28, 34, 40)):
        nm = f"SM_Bld_Apartment_{k + 1:02d}"
        wall = WALLS_PLASTER[k % len(WALLS_PLASTER)]
        S = dict(wall=wall, glass="MI_Glass_Window", frame=rnd.choice(("MI_Frame_White", "MI_Frame_Dark")), trim="MI_Frame_White",
                 bay=3.0, win_w=1.4, win_h=1.5, sill=0.9, recess=0.15, wall_t=0.3, ac=0.35, band=0.0,
                 roof="tile" if k >= 4 else "flat", roof_mat=rnd.choice(("MI_Roof_Clay", "MI_Roof_Grey")))
        apartment(nm, W, 16.0, 5.0, S, rnd, balconies=(k % 2 == 0))
        register(nm, ["apartment", "midrise"], W + 4, 46, 3.1, 3.55, 1, 2, 9 if k < 4 else 4, weight=1.0)
    # --- old town row buildings (lot w 15-30, d 45)
    for k in range(16):
        W = (16, 20, 24, 28)[k % 4]
        floors = (2, 3, 4, 5)[(k // 4) % 4]
        nm = f"SM_Bld_Row_{k + 1:02d}"
        wall = (WALLS_MASONRY + ["MI_Wall_Plaster_Pink", "MI_Wall_Plaster_Mint", "MI_Wall_Plaster_Blue"])[k % 9]
        S = dict(wall=wall, glass="MI_Glass_Window", frame=rnd.choice(("MI_Frame_White", "MI_Frame_Dark", "MI_Frame_Green")),
                 trim=rnd.choice(("MI_Wall_Concrete", "MI_Frame_White", "MI_Wall_Beige")), bay=rnd.choice((2.6, 3.2, 4.0)),
                 win_w=1.3, win_h=2.0, sill=0.9, recess=0.18, wall_t=0.35, lintel_trim=rnd.random() < 0.6, ac=0.25,
                 signs=SIGNS, awnings=AWN, awning_p=0.75, shop_bay=rnd.choice((5.0, 6.5, 8.0)), fire_escape=rnd.random() < 0.4)
        S["win_w"] = min(S["bay"] * 0.5, 1.6)
        rowhouse(nm, W - 0.1, rnd.uniform(18, 26), floors, S, rnd)
        register(nm, ["deco"], W, 45, 3.6, 4.5, floors, floors, floors, stacked=False, weight=1.0)
    # --- hotel slabs
    for k in range(3):
        nm = f"SM_Bld_Hotel_{k + 1:02d}"
        S = dict(wall=rnd.choice(("MI_Wall_Stucco", "MI_Wall_Plaster_Pink", "MI_Wall_Plaster_Mint")), glass="MI_Glass_Blue",
                 frame="MI_Frame_White", trim="MI_Frame_White", bay=3.6, win_w=2.4, win_h=2.2, sill=0.4, recess=0.15, wall_t=0.3,
                 ac=0.0, band=0.3, signs=SIGNS, awnings=AWN)
        apartment(nm, 70.0, 20.0, 18.0, S, rnd, balconies=True)
        register(nm, ["hotel"], 88, 62, 3.1, 3.55, 1, 4, 12, weight=1.0)
    # --- houses (lot 18-25 x 48)
    for k in range(24):
        nm = f"SM_Bld_House_{k + 1:02d}"
        florida = k % 3 != 2
        wall = rnd.choice(WALLS_PLASTER if florida else ["MI_Wall_Siding_White", "MI_Wall_Siding_Blue", "MI_Wall_Siding_Grey", "MI_Wall_BrickRed"])
        roof = rnd.choice(("MI_Roof_Clay", "MI_Roof_Clay", "MI_Roof_Grey")) if florida else rnd.choice(("MI_Roof_Grey", "MI_Roof_Shingle"))
        house(nm, rnd, wall, roof, lotw=21.0, two=(k % 4 == 3), garage=(k % 5 != 4), florida=florida)
        register(nm, ["house"], 21, 48, 2.9, 0, 1, 1, 2, stacked=False, weight=1.0, two=(k % 4 == 3))
    # --- warehouses
    for k in range(4):
        nm = f"SM_Bld_Warehouse_{k + 1:02d}"
        warehouse(nm, rnd.uniform(56, 72), rnd.uniform(48, 64), rnd.uniform(8, 11), rnd)
        register(nm, ["warehouse"], 84, 84, 4, 0, 1, 1, 9, stacked=False, weight=1.0)


build_all()
if not FILTER:
    json.dump(CATALOG, open(os.path.join(OUT, "catalog.json"), "w"), indent=1)
print("styles", len(CATALOG), "meshes exported", EXPORTED, flush=True)
