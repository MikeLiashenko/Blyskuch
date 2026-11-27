"""Mixed-use block: shops on the ground floor (storefronts, neon signs, awnings), apartments above
(double-loaded corridor, units with living/kitchen/bed/bath), switchback stair core, flat roof with parapet.

Local frame like the houses: street facade at y=0 facing -Y, x 0..W, ground z=0.
Styles: mission (warm stucco, tile pents, iron balconies) and modern (white plaster, black frames, glass balconies).
"""
import math

import bpy
from mathutils import Matrix, Vector

import furnish
import roofs
from house import Plan, build_partitions, side_frame, baseboards
from house_spanish import T, TI, Op, fbox, pent, wall, window
from kit import MB, opening_contour, rng

FZ0 = 0.15
H0 = 4.3
H = 3.15
SHOPS = {"cafe": ["CAFE SOL", "DONUTS", "TACOS", "COFFEE"], "market": ["MARKET", "LIQUOR", "DELI", "PHARMACY"],
         "laundry": ["LAUNDRY", "WASH & FOLD", "COIN LAUNDRY"]}
NEON = ["NeonRed", "NeonPink", "NeonBlue", "NeonGreen", "NeonYellow"]


def zf_of(l):
    return FZ0 if l == 0 else FZ0 + H0 + (l - 1) * H


def ceil_of(l):
    return zf_of(l) + (3.85 if l == 0 else 2.8)


def rsub(rects, e):
    out = []
    for r in rects:
        if e[2] <= r[0] or e[0] >= r[2] or e[3] <= r[1] or e[1] >= r[3]:
            out.append(r)
            continue
        if e[0] > r[0]:
            out.append((r[0], r[1], e[0], r[3]))
        if e[2] < r[2]:
            out.append((e[2], r[1], r[2], r[3]))
        xa, xb = max(r[0], e[0]), min(r[2], e[2])
        if e[1] > r[1]:
            out.append((xa, r[1], xb, e[1]))
        if e[3] < r[3]:
            out.append((xa, e[3], xb, r[3]))
    return [r for r in out if r[2] - r[0] > 0.01 and r[3] - r[1] > 0.01]


# ----------------------------------------------------------------------------------- plan
def plan_block(W, D, floors, R, shops=None):
    P = Plan(W, D, floors)
    core_w = 2.9
    xs0 = round(W * R.uniform(0.42, 0.58) - core_w / 2, 2)
    xs1 = round(xs0 + core_w, 2)
    yc0 = round(D * 0.45, 2)
    yc1 = round(yc0 + 1.6, 2)
    ysk = round(D - R.uniform(3.0, 3.8), 2)
    kinds = list(SHOPS)
    R.shuffle(kinds)
    if shops:
        kinds = list(shops)
    # ground: two shops with stock rooms, lobby with the stair in the middle
    for k, (a, b) in enumerate(((0.0, xs0), (xs1, W))):
        sh = P.add(a, 0.0, b, ysk, "shop")
        st = P.add(a, ysk, b, D, "stock")
        sh.shop = kinds[k % len(kinds)]
        sh.name = sh.shop
        P.link(sh, st, "door")
    lob = P.add(xs0, 0.0, xs1, D, "hall")
    lob.name = "lobby"
    P.entry_room = lob
    # apartments
    for l in range(1, floors):
        cor = P.add(0.0, yc0, W, yc1, "hall", lvl=l)
        cor.name = "corridor"
        core = P.add(xs0, yc1, xs1, D, "hall", lvl=l)
        core.name = "stair"
        P.link(cor, core, "open")
        spans = [(0.0, W, 0.0, yc0, "S")] + [(a, b, yc1, D, "N") for a, b in ((0.0, xs0), (xs1, W))]
        for a, b, y0, y1, face in spans:
            n = max(1, int((b - a) / 6.4))
            for u in range(n):
                ux0, ux1 = a + (b - a) * u / n, a + (b - a) * (u + 1) / n
                uw = ux1 - ux0
                flip = (u % 2 == 1)
                bw = max(2.9, uw * 0.42)
                if flip:
                    xb0, xb1, xl0, xl1 = ux0, ux0 + bw, ux0 + bw, ux1
                else:
                    xl0, xl1, xb0, xb1 = ux0, ux1 - bw, ux1 - bw, ux1
                depth = y1 - y0
                zi = 2.7  # inner (corridor-side) zone depth
                if face == "S":
                    yo0, yo1, yi0, yi1 = 0.0, depth - zi, depth - zi, y1
                else:
                    yi0, yi1, yo0, yo1 = y0, y0 + zi, y0 + zi, D
                liv = P.add(xl0, yo0, xl1, yo1, "living", lvl=l)
                bed = P.add(xb0, yo0, xb1, yo1, "bed", lvl=l)
                kit = P.add(xl0, yi0, xl1, yi1, "kitchen", lvl=l)
                bat = P.add(xb0, yi0, xb1, yi1, "bath", lvl=l)
                P.link(liv, kit, "open")
                P.link(liv, bed, "door")
                P.link(kit, bat, "door")
                P.link(kit, cor, "door")
    P.core = (xs0, xs1, yc1)
    return P


# ----------------------------------------------------------------------------------- pieces
def storefront(mb, F, o, ng, frame, door_at_left):
    """Aluminium storefront: base kick panel, glass bays, transom, glass door with push bar."""
    a, b, z0, z1 = o.a, o.b, o.z0, o.z1
    fw = 0.06
    outer = opening_contour(a, b, z0, z1, 0.0)
    inner = opening_contour(a, b, z0, z1, 0.0, inset=fw)
    mb.ring(outer, inner, F, ng - 0.05, ng + 0.05, frame)
    zt = z0 + 2.55
    dw = 1.05
    da, db = (a + fw, a + fw + dw) if door_at_left else (b - fw - dw, b - fw)
    fbox(mb, F, a + fw, b - fw, ng - 0.04, ng + 0.04, zt - 0.04, zt + 0.04, frame)      # transom bar
    fbox(mb, F, a + fw, b - fw, ng - 0.003, ng + 0.003, zt + 0.04, z1 - fw, "Glass")
    # fixed bays
    ga, gb = (db + 0.04, b - fw) if door_at_left else (a + fw, da - 0.04)
    n = max(1, round((gb - ga) / 1.6))
    for k in range(n + 1):
        t = ga + (gb - ga) * k / n
        fbox(mb, F, t - 0.03, t + 0.03, ng - 0.04, ng + 0.04, z0, zt, frame)
    fbox(mb, F, ga, gb, ng - 0.04, ng + 0.06, z0, z0 + 0.35, frame)                    # kick panel
    fbox(mb, F, ga, gb, ng - 0.003, ng + 0.003, z0 + 0.35, zt - 0.04, "Glass")
    # door
    fbox(mb, F, da - 0.03, db + 0.03, ng - 0.04, ng + 0.04, z0, zt, frame, mat_side=frame)
    fbox(mb, F, da + 0.06, db - 0.06, ng - 0.006, ng + 0.006, z0 + 0.25, zt - 0.1, "Glass")
    fbox(mb, F, da + 0.02, db - 0.02, ng - 0.02, ng + 0.02, z0 + 0.02, z0 + 0.25, frame)
    fbox(mb, F, da + 0.02, db - 0.02, ng - 0.02, ng + 0.02, zt - 0.1, zt - 0.04, frame)
    fbox(mb, F, da + 0.1, db - 0.1, ng - 0.09, ng - 0.06, z0 + 1.0, z0 + 1.05, "Steel")
    for t in (da + 0.12, db - 0.12):
        fbox(mb, F, t - 0.01, t + 0.01, ng - 0.06, ng - 0.02, z0 + 1.0, z0 + 1.05, "Steel")


def sign_text(coll, text, loc, size, mat, name, rot_z=0.0, extrude=0.025):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = text
    cu.size = size
    cu.extrude = extrude
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    cu.materials.append(bpy.data.materials[mat])
    ob = bpy.data.objects.new(name, cu)
    coll.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (math.pi / 2, 0.0, rot_z)
    return ob


def awning(mb, x0, x1, z, depth, cols, R):
    """Striped canvas awning sloping out from the wall at height z."""
    drop = 0.55
    n = max(2, int((x1 - x0) / 0.32))
    a = math.atan2(drop, depth)
    L = math.hypot(drop, depth)
    for k in range(n):
        xa, xb = x0 + (x1 - x0) * k / n, x0 + (x1 - x0) * (k + 1) / n
        mb.tint(cols[k % 2])
        C = Vector(((xa + xb) / 2, -depth / 2, z - drop / 2))
        M = Matrix.Translation(C) @ Matrix.Rotation(-a, 4, "X")
        mb.obox(M, (xb - xa) / 2 + 0.001, L / 2, 0.008, "Canvas")
        mb.box(xa, -depth - 0.01, z - drop - 0.25, xb, -depth + 0.005, z - drop, "Canvas")
    mb.tint((1, 1, 1))
    for x in (x0 + 0.05, x1 - 0.05):
        mb.tube([Vector((x, -0.02, z - drop - 0.1)), Vector((x, -depth + 0.02, z - drop + 0.02))], [0.012, 0.012], "Iron", 6)


def balcony(mb, x0, x1, z, depth, kind):
    """Projecting balcony slab with railing in front of a facade (y < 0)."""
    if kind == "modern":
        mb.box(x0, -depth, z - 0.22, x1, 0.0, z - 0.02, "Plaster", mats={"z-": "WoodClad"})
        n = max(1, round((x1 - x0) / 1.2))
        for k in range(n):
            a, b = x0 + 0.05 + (x1 - x0 - 0.1) * k / n, x0 + 0.05 + (x1 - x0 - 0.1) * (k + 1) / n
            mb.box(a + 0.01, -depth + 0.04, z, b - 0.01, -depth + 0.055, z + 1.05, "Glass")
        mb.box(x0 + 0.03, -depth + 0.02, z + 1.05, x1 - 0.03, -depth + 0.075, z + 1.09, "FrameBlack")
        for x in (x0 + 0.05, x1 - 0.05):
            mb.box(x - 0.02, -depth + 0.075, z + 1.05, x + 0.02, -0.02, z + 1.09, "FrameBlack")
            mb.box(x - 0.005, -depth + 0.075, z, x + 0.005, -0.02, z + 1.05, "Glass")
        return
    mb.box(x0, -depth, z - 0.16, x1, 0.0, z - 0.02, "Stucco")
    for x in (x0 + 0.12, x1 - 0.12):
        for k in range(3):
            d = depth - 0.1 - k * 0.22
            mb.box(x - 0.09, -d, z - 0.3 - k * 0.12, x + 0.09, 0.0, z - 0.16 - k * 0.12, "Stucco")
    zr = z + 0.98
    mb.box(x0 + 0.02, -depth + 0.02, zr - 0.04, x1 - 0.02, -depth + 0.07, zr, "Iron")
    mb.box(x0 + 0.02, -depth + 0.03, z + 0.06, x1 - 0.02, -depth + 0.06, z + 0.09, "Iron")
    n = int((x1 - x0) / 0.11)
    for k in range(n + 1):
        x = x0 + 0.05 + (x1 - x0 - 0.1) * k / n
        mb.box(x - 0.008, -depth + 0.037, z, x + 0.008, -depth + 0.053, zr - 0.04, "Iron")
    for x in (x0 + 0.04, x1 - 0.04):
        mb.box(x - 0.02, -depth + 0.02, zr - 0.04, x + 0.02, -0.02, zr, "Iron")
        for k in range(int(depth / 0.11)):
            y = -depth + 0.1 + k * 0.11
            mb.box(x - 0.008, y - 0.008, z, x + 0.008, y + 0.008, zr - 0.04, "Iron")


def stair_core(mb, cx0, cx1, y0, yend, floors):
    """Switchback stair: lane A climbs +y to a landing, lane B returns to y0 one floor up."""
    xm = (cx0 + cx1) * 0.5
    ax0, ax1 = cx0, xm - TI * 0.5
    bx0, bx1 = xm + TI * 0.5, cx1
    run = 0.28
    for l in range(floors - 1):
        zf = zf_of(l)
        h = zf_of(l + 1) - zf
        n = max(8, round(h * 0.5 / 0.178))
        rise = h * 0.5 / n
        yL = y0 + (n - 1) * run
        zm = zf + h * 0.5
        for i in range(n - 1):
            ya = y0 + i * run
            zt = zf + (i + 1) * rise
            mb.box(ax0, ya, zt - 0.22, ax1, ya + run, zt - 0.02, "Concrete", mats={"y-": "Paint"})
            mb.box(ax0, ya - 0.02, zt - 0.02, ax1, ya + run, zt, "Granite")
        for i in range(n - 1):
            yb = yL - (i + 1) * run
            zt = zm + (i + 1) * rise
            mb.box(bx0, yb, zt - 0.22, bx1, yb + run, zt - 0.02, "Concrete", mats={"y+": "Paint"})
            mb.box(bx0, yb, zt - 0.02, bx1, yb + run + 0.02, zt, "Granite")
        mb.box(cx0, yL, zm - 0.22, cx1, yend, zm - 0.02, "Concrete", mats={"z-": "Plaster"})
        mb.box(cx0, yL, zm - 0.02, cx1, yend, zm, "Granite")
        mb.box(ax1, y0 - 0.05, zf, bx0, yL, zf + h + 0.01, "Paint")
        # handrails on the outer walls
        for xr, ya, yb, za, zb in ((ax0 + 0.05, y0 - 0.2, yL + 0.15, zf + 0.9, zm + 0.9),
                                   (bx1 - 0.05, yL + 0.15, y0 - 0.2, zm + 0.9, zf + h + 0.9)):
            mb.tube([Vector((xr, ya, za)), Vector((xr, yb, zb))], [0.022, 0.022], "Steel", 10)
    # guard rail at the top floor across lane A
    zt = zf_of(floors - 1)
    mb.box(ax0, y0 - 0.03, zt + 0.98, ax1, y0 + 0.03, zt + 1.03, "Steel")
    for k in range(9):
        x = ax0 + 0.05 + (ax1 - ax0 - 0.1) * k / 8
        mb.box(x - 0.01, y0 - 0.01, zt, x + 0.01, y0 + 0.01, zt + 0.98, "Steel")


def roof_kit(mb, W, D, z, core, R, S, tint):
    """Rooftop clutter: stair bulkhead, package AC units, vents, dishes, solar (modern) or water heater tanks."""
    cx0, cx1, y0 = core
    occ = []

    def free(r):
        if r[0] < T + 0.3 or r[1] < T + 0.3 or r[2] > W - T - 0.3 or r[3] > D - T - 0.3:
            return False
        return all(not (r[0] < o[2] and r[2] > o[0] and r[1] < o[3] and r[3] > o[1]) for o in occ)

    # stair bulkhead with a door facing the corridor side
    bx0, bx1, by0, by1 = cx0 - 0.1, cx1 + 0.1, y0 - 1.2, D - T
    mb.tint(tint)
    mb.box(bx0, by0, z, bx1, by1, z + 2.6, "Stucco" if S == "mission" else "Plaster")
    mb.tint((1, 1, 1))
    mb.box(bx0 - 0.08, by0 - 0.08, z + 2.6, bx1 + 0.08, by1 + 0.08, z + 2.7, "Clay" if S == "mission" else "FrameBlack")
    dc = (bx0 + bx1) / 2
    mb.box(dc - 0.47, by0 - 0.05, z, dc + 0.47, by0 + 0.02, z + 2.1, "Steel")
    mb.box(dc + 0.28, by0 - 0.09, z + 1.0, dc + 0.38, by0 - 0.05, z + 1.04, "Chrome")
    mb.box(dc - 0.6, by0 - 0.6, z, dc + 0.6, by0, z + 0.04, "Concrete")
    occ.append((bx0 - 0.6, by0 - 1.4, bx1 + 0.6, by1))
    # package AC units on curbs, with ducts
    n_ac = max(2, int(W / 7))
    tries = 0
    while n_ac and tries < 60:
        tries += 1
        w, d = R.choice(((1.8, 1.1), (1.4, 0.9), (2.2, 1.2)))
        x, y = R.uniform(T + 1, W - T - 1 - w), R.uniform(T + 1, D - T - 1 - d)
        if not free((x - 0.6, y - 0.6, x + w + 0.6, y + d + 0.6)):
            continue
        occ.append((x - 0.6, y - 0.6, x + w + 0.6, y + d + 0.6))
        n_ac -= 1
        mb.box(x - 0.1, y - 0.1, z, x + w + 0.1, y + d + 0.1, z + 0.2, "Concrete")
        mb.tint((0.85, 0.85, 0.82))
        mb.box(x, y, z + 0.2, x + w, y + d, z + 1.15, "Steel")
        mb.tint((1, 1, 1))
        for k in range(int(w / 0.06)):
            xx = x + 0.08 + k * 0.06
            if xx > x + w * 0.55:
                break
            mb.box(xx, y - 0.012, z + 0.3, xx + 0.025, y, z + 1.0, "Iron")
        r = min(0.3, d * 0.3)
        mb.cyl(x + w * 0.78, y + d / 2, r, z + 1.15, z + 1.2, "Iron", 20)
        mb.box(x + w * 0.78 - 0.3, y + d * 0.2, z + 1.2, x + w * 0.78 + 0.3, y + d * 0.21, z + 1.21, "Steel")
        # duct to the roof deck
        mb.box(x + w + 0.1, y + d * 0.3, z, x + w + 0.45, y + d * 0.7, z + 0.55, "Steel")
    # vent stacks and roof hatches
    for k in range(int(W * D / 40)):
        x, y = R.uniform(T + 0.6, W - T - 0.6), R.uniform(T + 0.6, D - T - 0.6)
        if not free((x - 0.2, y - 0.2, x + 0.2, y + 0.2)):
            continue
        occ.append((x - 0.2, y - 0.2, x + 0.2, y + 0.2))
        if R.random() < 0.7:
            rr = R.uniform(0.04, 0.08)
            mb.cyl(x, y, rr + 0.04, z, z + 0.06, "Bitumen", 12)
            mb.cyl(x, y, rr, z, z + R.uniform(0.35, 0.8), "Iron", 12)
        else:
            mb.box(x - 0.25, y - 0.25, z, x + 0.25, y + 0.25, z + 0.35, "Steel")
            mb.box(x - 0.3, y - 0.3, z + 0.35, x + 0.3, y + 0.3, z + 0.42, "Steel")
    # satellite dishes on the back parapet
    for k in range(R.randint(1, 4)):
        x = R.uniform(T + 1, W - T - 1)
        yb = D - T - 0.25
        if not free((x - 0.4, yb - 0.4, x + 0.4, yb + 0.2)):
            continue
        occ.append((x - 0.4, yb - 0.4, x + 0.4, yb + 0.2))
        mb.cyl(x, yb, 0.03, z, z + 1.1, "Iron", 8)
        pts = [(x + 0.32 * math.cos(2 * math.pi * i / 18), z + 1.25 + 0.3 * math.sin(2 * math.pi * i / 18)) for i in range(18)]
        F = lambda t, n, zz, yb=yb: (t, yb - 0.1 - n, zz)
        mb.slab(pts, F, -0.04, 0.0, "TrimWhite")
        mb.box(x - 0.015, yb - 0.5, z + 1.2, x + 0.015, yb - 0.1, z + 1.23, "Iron")
    if S == "modern":
        # solar array on racks
        x = T + 1.0
        ya = T + 1.0
        while x < W - T - 2.2:
            r = (x, ya, x + 1.05, ya + 3.4)
            if free(r):
                occ.append(r)
                mb.box(x + 0.05, ya, z, x + 0.1, ya + 0.05, z + 0.5, "Steel")
                mb.box(x + 0.95, ya, z, x + 1.0, ya + 0.05, z + 0.5, "Steel")
                for j in range(2):
                    yy = ya + j * 1.72
                    pts = [(yy, z + 0.25), (yy + 1.65, z + 0.25 + 0.45), (yy + 1.65, z + 0.29 + 0.45), (yy, z + 0.29)]
                    F = lambda t, n, zz, xx=x: (xx + 0.5 - n, t, zz)
                    mb.box(x, yy, z + 0.25, x + 1.0, yy + 1.65, z + 0.3, "Screen")
            x += 1.15
    else:
        # water heater tanks + clay-capped chimney flue
        for k in range(R.randint(1, 2)):
            x, y = R.uniform(T + 1.5, W - T - 1.5), R.uniform(T + 1.5, D - T - 1.5)
            if not free((x - 0.8, y - 0.8, x + 0.8, y + 0.8)):
                continue
            occ.append((x - 0.8, y - 0.8, x + 0.8, y + 0.8))
            mb.box(x - 0.7, y - 0.45, z, x + 0.7, y + 0.45, z + 0.15, "Concrete")
            for s in (-1, 1):
                mb.cyl(x + s * 0.33, y, 0.28, z + 0.15, z + 1.6, "TrimWhite", 18)
                mb.cyl(x + s * 0.33, y, 0.08, z + 1.6, z + 1.95, "Iron", 10)


def merge(dst, src, fy=None):
    """Append src's faces to dst, optionally mapping y (mirror through the building depth)."""
    base = len(dst.v)
    dst.v += [(x, fy(y), z) for (x, y, z) in src.v] if fy else list(src.v)
    for fi, f in enumerate(src.f):
        dst.f.append(tuple(i + base for i in (reversed(f) if fy else f)))
        dst.fm.append(dst.mi(src.mats[src.fm[fi]]))
        dst.fc.append(src.fc[fi])
        dst.fs.append(src.fs[fi])


# ----------------------------------------------------------------------------------- build
def build(coll, style="mission", seed=1, W=None, D=None, floors=None, shops=None):
    R = rng(seed * 104729 + sum(map(ord, style)))
    S = style
    W = W or round(R.uniform(20.0, 30.0), 1)
    D = D or round(R.uniform(15.0, 16.5), 1)
    floors = floors or R.choice([3, 4, 4, 5])
    P = plan_block(W, D, floors, R, shops)
    ZE = zf_of(floors)
    parapet = 1.0
    if S == "mission":
        tint = R.choice([(1.0, 0.9, 0.76), (1.0, 0.84, 0.72), (0.98, 0.95, 0.9), (0.95, 0.82, 0.7), (1.0, 0.93, 0.85)])
        mo, frame, lites, ng = "Stucco", "WoodDark", (0.4, 0.5), 0.13
        sfr = "FrameBlack"
    else:
        tint = R.choice([(1.0, 0.99, 0.97), (0.92, 0.93, 0.94), (0.85, 0.86, 0.87)])
        mo, frame, lites, ng = "Plaster", "FrameBlack", (2.0, 9.0), 0.08
        sfr = "FrameBlack"
    shell, trim, roof = MB("BShell"), MB("BTrim"), MB("BRoof")
    deco = MB("BDeco")
    shell.tint(tint)
    lights = []

    # ---- exterior openings
    ops = {}

    def add(r, side, a, b, z0, z1, kind, **kw):
        o = Op(a, b, z0, z1, 0.0, kind, **kw)
        ops.setdefault((r.lvl, side), []).append(o)
        r.ops.append((side, a, b, z0, z1, kind))
        return o

    for r in P.rooms:
        zf = zf_of(r.lvl)
        ix0, iy0, ix1, iy1 = r.inner(W, D)
        for side in r.ext_sides(W, D):
            a0, a1 = (ix0, ix1) if side in "SN" else (iy0, iy1)
            L = a1 - a0
            c = (a0 + a1) * 0.5
            k = r.kind
            if r.lvl == 0:
                if k == "shop" and side == "S":
                    add(r, side, a0 + 0.25, a1 - 0.25, zf, zf + 3.55, "store", door_left=(r.x0 > 1e-6))
                elif r.name == "lobby" and side == "S":
                    add(r, side, c - 0.85, c + 0.85, zf, zf + 2.6, "lobbydoor")
                elif k in ("stock", "hall") and side == "N":
                    add(r, side, c - 0.5, c + 0.5, zf, zf + 2.2, "backdoor")
                    if k == "stock" and L > 4:
                        add(r, side, a0 + 0.6, a0 + 1.6, zf + 1.4, zf + 2.4, "window")
                continue
            if k == "living" and side in "SN":
                w = min(L - 0.8, 2.4 if S == "modern" else 1.4)
                o = add(r, side, c - w / 2, c + w / 2, zf, zf + 2.35, "french")
                o.kw["balc"] = True
            elif k == "bed" and side in "SN":
                w = min(L - 0.8, 1.8 if S == "modern" else 1.3)
                add(r, side, c - w / 2, c + w / 2, zf + 0.8, zf + 2.35, "window")
            elif k in ("living", "bed") and L > 2.0:
                add(r, side, c - 0.55, c + 0.55, zf + 0.8, zf + 2.35, "window")
            elif k in ("kitchen", "bath") and L > 1.6:
                add(r, side, c - 0.4, c + 0.4, zf + 1.3, zf + 2.3, "window")
            elif r.name == "corridor":
                add(r, side, c - 0.5, c + 0.5, zf + 0.8, zf + 2.35, "window")

    # ---- exterior walls in level bands
    bands = []
    for side in ("S", "N", "W", "E"):
        F, L, conv = side_frame(side, W, D)
        for l in range(floors):
            z0 = 0.0 if l == 0 else zf_of(l)
            z1 = zf_of(l + 1) if l < floors - 1 else ZE + parapet
            os_ = []
            for o in ops.get((l, side), []):
                a, b = conv(o.a, o.b)
                os_.append(Op(a, b, o.z0, o.z1, 0.0, o.kind, **o.kw))
            m_out = mo
            if l == 0 and S == "modern" and side == "S":
                m_out = "Granite"
            if m_out == "Granite":
                shell.tint((0.35, 0.35, 0.37))
            wall(shell, F, L, z0, z1, 0.0, T, os_, m_out, "Paint")
            shell.tint(tint)
            baseboards(trim, F, L, os_, zf_of(l), ["in"], T)
            bands.append((side, l, F, L, os_))
        if S == "mission":
            shell.tint((tint[0] * 0.8, tint[1] * 0.78, tint[2] * 0.74))
            fbox(shell, F, -0.05 if side in "SN" else -T - 0.05, L + (0.05 if side in "SN" else T + 0.05), -0.05, 0.0, 0.0, 0.5, mo)
            shell.tint(tint)
            # cornice under the parapet + belt over the shops
            for z, h, d in ((ZE - 0.1, 0.3, 0.16), (zf_of(1) - 0.25, 0.25, 0.1)):
                fbox(shell, F, -d if side in "SN" else -T - d, L + (d if side in "SN" else T + d), -d, 0.0, z, z + h, mo)
        else:
            fbox(trim, F, -0.04 if side in "SN" else -T - 0.04, L + (0.04 if side in "SN" else T + 0.04), -0.04, 0.0,
                 zf_of(1) - 0.32, zf_of(1) - 0.02, "FrameBlack")

    # ---- joinery
    shop_signs = []
    for side, l, F, L, os_ in bands:
        for o in os_:
            if o.kind == "store":
                storefront(trim, F, o, 0.12, sfr, o.kw.get("door_left", True))
            elif o.kind == "lobbydoor":
                storefront(trim, F, Op(o.a, o.b, o.z0, o.z1 + 0.6, 0.0, "x"), 0.12, sfr, True)
                storefront(trim, F, Op(o.a, o.b, o.z0, o.z1 + 0.6, 0.0, "x"), 0.12, sfr, False)
            elif o.kind == "backdoor":
                fbox(trim, F, o.a, o.b, 0.12, 0.17, o.z0, o.z1, "Steel")
                fbox(trim, F, o.a - 0.06, o.b + 0.06, 0.08, 0.12, o.z1, o.z1 + 0.06, "Steel")
            elif o.kind == "french":
                fm = frame
                window(trim, F, Op(o.a, (o.a + o.b) * 0.5 + 0.02, o.z0 + 0.01, o.z1), ng + 0.03, fm, (0.3, 0.55) if S != "modern" else (9, 9), sill_out=False)
                window(trim, F, Op((o.a + o.b) * 0.5 - 0.02, o.b, o.z0 + 0.01, o.z1), ng + 0.03, fm, (0.3, 0.55) if S != "modern" else (9, 9), sill_out=False)
            else:
                window(trim, F, o, ng, frame, lites)
    # balconies on the street and back facades
    for r in P.rooms:
        for side, a, b, z0, z1, kind in r.ops:
            if kind == "french" and side in "SN":
                bw0, bw1 = (a - 0.35, b + 0.35) if S != "modern" else (r.x0 + 0.3, r.x1 - 0.3)
                tmp = MB("tmp")
                balcony(tmp, bw0, bw1, z0, 1.3 if S == "modern" else 0.75, S)
                merge(deco, tmp, (lambda y: D - y) if side == "N" else None)

    # ---- shops: signs, awnings / tile pents
    for r in P.rooms:
        if r.kind != "shop":
            continue
        x0, x1 = r.x0 + (0.5 if r.x0 < 1e-6 else 0.3), r.x1 - (0.5 if r.x1 > W - 1e-6 else 0.3)
        zs = zf_of(0) + 3.95
        cm = (x0 + x1) / 2
        names = SHOPS[r.shop]
        txt = R.choice(names)
        neon = R.choice(NEON)
        if S == "mission":
            deco.box(cm - min(3.2, (x1 - x0) / 2), -0.08, zs - 0.05, cm + min(3.2, (x1 - x0) / 2), 0.0, zs + 0.55, "WoodDark")
            a20 = math.radians(22)
            pent(roof, Vector((x0, -1.05, zf_of(0) + 3.55 - 0.02)), Vector((1, 0, 0)),
                 Vector((0, math.cos(a20), math.sin(a20))), x1 - x0, 1.12, R)
            for x in (x0 + 0.15, x1 - 0.15):
                deco.box(x - 0.05, -0.95, zf_of(0) + 3.0, x + 0.05, -0.0, zf_of(0) + 3.12, "WoodDark")
        else:
            deco.box(cm - min(3.4, (x1 - x0) / 2), -0.1, zs - 0.08, cm + min(3.4, (x1 - x0) / 2), 0.0, zs + 0.5, "FrameBlack")
            cols = R.choice([((0.7, 0.08, 0.06), (0.95, 0.93, 0.88)), ((0.1, 0.25, 0.15), (0.95, 0.93, 0.88)),
                             ((0.08, 0.12, 0.3), (0.9, 0.9, 0.9)), ((0.85, 0.5, 0.1), (0.95, 0.9, 0.8))])
            awning(deco, x0 + 0.1, x1 - 0.1, zf_of(0) + 3.6, 1.4, cols, R)
        shop_signs.append(sign_text(coll, txt, (cm, -0.12, zs + 0.24), 0.42, neon, f"Sign_{txt}_{seed}"))
        lights.append(((cm, -0.6, zs), 30.0, neon))
    # lobby canopy + house number
    lob = P.entry_room
    lc = (lob.x0 + lob.x1) / 2
    deco.box(lc - 1.4, -1.2, zf_of(0) + 3.3, lc + 1.4, 0.0, zf_of(0) + 3.45, "FrameBlack" if S == "modern" else "WoodDark")
    lights.append(((lc, -0.6, zf_of(0) + 3.1), 25.0, None))
    sign_text(coll, str(100 + seed * 7), (lc, -0.05, zf_of(0) + 3.75), 0.3, "Steel", f"Num_{seed}", extrude=0.01)

    # ---- partitions
    build_partitions(shell, trim, P, zf_of, ceil_of, R, S)
    shell.tint((1, 1, 1))

    # ---- floors, slabs, stair
    xs0, xs1, yc1 = P.core
    cx0, cx1 = xs0 + TI * 0.5, xs1 - TI * 0.5
    y0 = yc1 + TI * 0.5 + 1.3
    yend = D - T
    shell.box(-0.05, -0.05, 0.0, W + 0.05, D + 0.05, FZ0 - 0.03, "Concrete")
    floor_mat = {"shop": "Granite" if S == "modern" else "Saltillo", "stock": "Concrete", "hall": "Granite",
                 "living": "WoodFloor", "bed": "WoodFloor", "kitchen": "BathTile", "bath": "BathTile"}
    for r in P.rooms:
        zf = zf_of(r.lvl)
        x0 = T if r.x0 < 1e-6 else r.x0
        y0r = T if r.y0 < 1e-6 else r.y0
        x1 = W - T if r.x1 > W - 1e-6 else r.x1
        y1 = D - T if r.y1 > D - 1e-6 else r.y1
        if r.name == "stair":
            y1 = y0
        shell.box(x0, y0r, zf - 0.03, x1, y1, zf, floor_mat.get(r.kind, "WoodFloor"))
    for l in range(floors - 1):
        z0, z1 = ceil_of(l), zf_of(l + 1) - 0.03
        rects = rsub([(T - 0.02, T - 0.02, W - T + 0.02, D - T + 0.02)], (cx0, y0, cx1, D))
        for a in rects:
            shell.box(a[0], a[1], z0, a[2], a[3], z1, "Concrete", mats={"z-": "Plaster", "x-": "Paint", "x+": "Paint", "y+": "Paint"})
    ztop = ceil_of(floors - 1)
    shell.box(T - 0.02, T - 0.02, ztop, W - T + 0.02, D - T + 0.02, ZE - 0.08, "Concrete", mats={"z-": "Plaster"})
    stair_core(trim, cx0, cx1, y0, yend, floors)
    roofs.flat_roof(roof, 0.0, 0.0, W, D, ZE, T, parapet, R=R, coping="Clay" if S == "mission" else "FrameBlack", hvac=False)
    roof_kit(roof, W, D, ZE, (cx0, cx1, y0), R, S, tint)
    if S == "mission":
        # clay tile cap on the parapet
        for a in ((-0.06, -0.06, W + 0.06, T + 0.06), (-0.06, D - T - 0.06, W + 0.06, D + 0.06)):
            roof.box(a[0], a[1], ZE + parapet + 0.04, a[2], a[3], ZE + parapet + 0.1, "Clay")

    obs = [shell.build(coll, bevel=0.012), trim.build(coll, bevel=0.004), roof.build(coll), deco.build(coll, bevel=0.004)]
    obs += shop_signs
    obs += furnish.furnish(coll, P, S, R, zf_of, ceil_of, W, D)
    info = dict(W=W, D=D, floors=floors, ZE=ZE, style=S, width=W, lobby_x=lc,
                rooms=[dict(kind=r.kind, name=r.name, lvl=r.lvl, inner=r.inner(W, D), zf=zf_of(r.lvl), ceil=ceil_of(r.lvl), ops=list(r.ops))
                       for r in P.rooms])
    return obs, lights, info
