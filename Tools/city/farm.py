"""Farm pieces: gambrel barn with interior, stave silo, grain bins + leg, pole machine shed, tractor, windmill + stock tank,
fences, hay bales, crop field tiles (corn / wheat / plowed soil).

Every builder works in a local frame (front toward -y at y=0 unless noted) and returns built objects; place them with
kit.place.  Field tiles are meant to be duplicated as linked copies (field()).
"""
import math

import bpy
from mathutils import Vector

import furniture as FU
from kit import MB, place, rng


def _ring(mb, cx, cy, r, z, n, mat, w=0.04, d=0.03):
    """Thin hoop around a cylinder at height z."""
    mb.cyl(cx, cy, r + d, z - w / 2, z + w / 2, mat, n, top=True, bottom=True)


def cone(mb, cx, cy, r, z0, h, mat, n=32, tip_r=0.0):
    ring0 = [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n), z0) for k in range(n)]
    if tip_r > 0:
        ring1 = [(cx + tip_r * math.cos(2 * math.pi * k / n), cy + tip_r * math.sin(2 * math.pi * k / n), z0 + h) for k in range(n)]
        for k in range(n):
            j = (k + 1) % n
            mb.face([ring0[k], ring0[j], ring1[j], ring1[k]], mat)
        mb.face(ring1, mat)
    else:
        for k in range(n):
            j = (k + 1) % n
            mb.face([ring0[k], ring0[j], (cx, cy, z0 + h)], mat)


# ------------------------------------------------------------------------------------------------- barn
def gambrel_profile(Wb, ze, lower=1.0):
    """Half-width Wb/2 gambrel cross-section: eave -> knee -> ridge (x across, z up). Returns list of (x, z) left to right."""
    a = Wb / 2
    kx = a * 0.62
    kz = ze + (a - kx) * math.tan(math.radians(58)) * lower
    rz = kz + kx * math.tan(math.radians(24))
    return [(-a, ze), (-kx, kz), (0.0, rz), (kx, kz), (a, ze)]


def barn(coll, name="Barn", R=None, Wb=None, Lb=None):
    """Red gambrel barn, ridge along y; gable end with doors faces -y. Interior: stalls, hay loft, bales, ladder."""
    R = R or rng(3)
    Wb = Wb or round(R.uniform(11.0, 14.0), 1)
    Lb = Lb or round(R.uniform(16.0, 24.0), 1)
    ze = 4.2
    prof = gambrel_profile(Wb, ze)
    rz = prof[2][1]
    a = Wb / 2
    sh = MB(name)
    tr = MB(name + "Trim")
    rf = MB(name + "Roof")
    red = R.choice([(1, 1, 1), (0.85, 0.9, 1.0), (1.1, 0.95, 0.9)])
    sh.tint(red)
    T = 0.15
    # long walls with a row of small windows
    for xs, s in ((-a, -1), (a, 1)):
        x0, x1 = (xs, xs + T) if s < 0 else (xs - T, xs)
        y = 0.0
        sh.box(x0, 0.0, 0.0, x1, Lb, 0.6, "Concrete")
        nwin = int(Lb / 3.2)
        for k in range(nwin):
            yc = (k + 0.5) * Lb / nwin
            # wall pieces around a 0.9 x 0.7 window at z 1.7..2.4
            sh.box(x0, y, 0.6, x1, yc - 0.45, ze, "BarnRed")
            sh.box(x0, yc - 0.45, 0.6, x1, yc + 0.45, 1.7, "BarnRed")
            sh.box(x0, yc - 0.45, 2.4, x1, yc + 0.45, ze, "BarnRed")
            ox0, ox1 = (x0 - 0.04, x0) if s < 0 else (x1, x1 + 0.04)
            tr.box(ox0, yc - 0.55, 1.6, ox1, yc + 0.55, 1.7, "TrimWhite")
            tr.box(ox0, yc - 0.55, 2.4, ox1, yc + 0.55, 2.5, "TrimWhite")
            tr.box(ox0, yc - 0.55, 1.6, ox1, yc - 0.45, 2.5, "TrimWhite")
            tr.box(ox0, yc + 0.45, 1.6, ox1, yc + 0.55, 2.5, "TrimWhite")
            gx0, gx1 = (x0 + 0.04, x0 + 0.07) if s < 0 else (x1 - 0.07, x1 - 0.04)
            tr.box(gx0, yc - 0.45, 1.7, gx1, yc + 0.45, 2.4, "Glass")
            tr.box(gx0 - 0.01, yc - 0.02, 1.7, gx1 + 0.01, yc + 0.02, 2.4, "TrimWhite")
            y = yc + 0.45
        sh.box(x0, y, 0.6, x1, Lb, ze, "BarnRed")
        # board-and-batten
        for k in range(int(Lb / 0.3)):
            yy = k * 0.3
            bx0, bx1 = (x0 - 0.025, x0) if s < 0 else (x1, x1 + 0.025)
            sh.box(bx0, yy, 0.6, bx1, yy + 0.05, ze, "BarnRed")
    # gable ends: polygon slabs with door openings cut as separate pieces
    for y0, s in ((0.0, -1), (Lb, 1)):
        # upper gable (above the doors)
        ya, yb = (y0, y0 + T) if s < 0 else (y0 - T, y0)
        # build the gable as horizontal slices (keeps it simple and watertight)
        nsl = 24
        for i in range(nsl):
            z0 = ze + (rz - ze) * i / nsl
            z1 = ze + (rz - ze) * (i + 1) / nsl
            zm = (z0 + z1) / 2
            half = _half_width(prof, zm)
            sh.box(-half, ya, z0, half, yb, z1, "BarnRed")
        # lower wall with big door opening (3.6 wide, 3.8 tall) centred
        dw, dh = 3.6 if s < 0 else 3.0, 3.8
        sh.box(-a, ya, 0.0, -dw / 2 - 0.2, yb, ze, "BarnRed")
        sh.box(dw / 2 + 0.2, ya, 0.0, a, yb, ze, "BarnRed")
        sh.box(-dw / 2 - 0.2, ya, dh, dw / 2 + 0.2, yb, ze, "BarnRed")
        oy = ya - 0.08 if s < 0 else yb + 0.0
        oy2 = ya if s < 0 else yb + 0.08
        # sliding doors (one open) with white X bracing
        for k, (u0, u1) in enumerate(((-dw / 2 - 0.2, 0.0), (0.0, dw / 2 + 0.2))):
            if k == 1 and s < 0:
                u0, u1 = u0 + dw / 2 + 0.6, u1 + dw / 2 + 0.6   # slid open
            sh.box(u0, oy, 0.05, u1, oy2, dh + 0.05, "BarnRed")
            for (p0, p1) in (((u0, 0.05), (u1, dh + 0.05)), ((u0, dh + 0.05), (u1, 0.05))):
                _diag(tr, p0, p1, oy - 0.03 if s < 0 else oy2, 0.12, s)
            for z in (0.05, dh / 2 - 0.06, dh - 0.07):
                tr.box(u0, (oy - 0.03) if s < 0 else oy2, z, u1, oy if s < 0 else oy2 + 0.03, z + 0.12, "TrimWhite")
            tr.box(u0, (oy - 0.03) if s < 0 else oy2, 0.05, u0 + 0.12, oy if s < 0 else oy2 + 0.03, dh + 0.05, "TrimWhite")
            tr.box(u1 - 0.12, (oy - 0.03) if s < 0 else oy2, 0.05, u1, oy if s < 0 else oy2 + 0.03, dh + 0.05, "TrimWhite")
        tr.box(-dw - 0.6, (oy - 0.12) if s < 0 else oy2 + 0.04, dh + 0.1, dw + 0.8, (oy - 0.04) if s < 0 else oy2 + 0.12, dh + 0.2, "Iron")
        # hay loft door + hood
        lz = ze + 0.3
        ly0, ly1 = (ya - 0.04, ya) if s < 0 else (yb, yb + 0.04)
        sh.box(-0.9, ly0 - (0.02 if s < 0 else 0), lz, 0.9, ly1 + (0.02 if s > 0 else 0), lz + 1.8, "BarnRed")
        for (p0, p1) in (((-0.9, lz), (0.9, lz + 1.8)), ((-0.9, lz + 1.8), (0.9, lz))):
            _diag(tr, p0, p1, ly0 - 0.03 if s < 0 else ly1, 0.1, s)
        tr.box(-1.0, ly0 - 0.03 if s < 0 else ly1, lz - 0.1, 1.0, ly1 if s < 0 else ly1 + 0.03, lz, "TrimWhite")
        tr.box(-1.0, ly0 - 0.03 if s < 0 else ly1, lz + 1.8, 1.0, ly1 if s < 0 else ly1 + 0.03, lz + 1.9, "TrimWhite")
        hy0, hy1 = (y0 - 1.2, y0) if s < 0 else (y0, y0 + 1.2)
        if s < 0:
            tr.box(-0.12, hy0, rz - 0.6, 0.12, hy1, rz - 0.3, "WoodDark")
            tr.box(-0.03, hy0 + 0.05, rz - 1.4, 0.03, hy0 + 0.11, rz - 0.6, "Iron")
            tr.cyl(0.0, hy0 + 0.08, 0.12, rz - 1.55, rz - 1.4, "Iron", 10)
        # gable trim outline
        for i in range(4):
            (xa, za), (xb, zb) = prof[i], prof[i + 1]
            _edge(tr, xa, za, xb, zb, (y0 - 0.06) if s < 0 else y0, (y0) if s < 0 else y0 + 0.06)
        # yard light
        tr.cyl(0.0, (y0 - 0.5) if s < 0 else y0 + 0.5, 0.2, dh + 0.6, dh + 0.75, "Iron", 16)
    # roof: gambrel panels (metal or shingle)
    metal = R.random() < 0.55
    ov = 0.45
    for i in range(4):
        (xa, za), (xb, zb) = prof[i], prof[i + 1]
        if i == 0:
            dx, dz = xb - xa, zb - za
            l = math.hypot(dx, dz)
            xa, za = xa - dx / l * ov, za - dz / l * ov
        if i == 3:
            dx, dz = xb - xa, zb - za
            l = math.hypot(dx, dz)
            xb, zb = xb + dx / l * ov, zb + dz / l * ov
        _roof_strip(rf, xa, za, xb, zb, -0.4, Lb + 0.4, metal, R)
    # cupola on the ridge
    for yc in ((Lb * 0.5,) if Lb < 20 else (Lb * 0.3, Lb * 0.7)):
        tr.box(-0.8, yc - 0.8, rz - 0.6, 0.8, yc + 0.8, rz + 1.1, "TrimWhite")
        for k in range(10):
            tr.box(-0.82, yc - 0.7 + k * 0.15, rz + 0.1, 0.82, yc - 0.66 + k * 0.15, rz + 0.95, "WoodDark")
        cone(tr, 0.0, yc, 1.15, rz + 1.1, 0.8, "Galv" if metal else "Shingle", 4)
        tr.cyl(0.0, yc, 0.02, rz + 1.9, rz + 2.6, "Iron", 6)
        tr.box(-0.35, yc - 0.01, rz + 2.45, 0.35, yc + 0.01, rz + 2.5, "Iron")
        tr.box(-0.12, yc - 0.01, rz + 2.3, 0.3, yc + 0.01, rz + 2.42, "Iron")
    # interior: concrete floor, stalls along the west wall, loft floor, ladder, bales
    sh.tint((1, 1, 1))
    sh.box(-a + T, T, 0.0, a - T, Lb - T, 0.08, "Concrete")
    loft_z = 3.6
    sh.box(-a + T, Lb * 0.45, loft_z, a - T, Lb - T, loft_z + 0.12, "WoodMid")
    for k in range(4):
        x = -a + T + 0.5 + k * (Wb - 2 * T - 1.0) / 3
        sh.box(x - 0.12, Lb * 0.45, 0.0, x + 0.12, Lb * 0.45 + 0.24, loft_z, "WoodDark")
    # stalls
    ns = int((Lb * 0.45 - 1.0) / 2.6)
    for k in range(ns + 1):
        y = T + 0.5 + k * 2.6
        tr.box(-a + T, y - 0.05, 0.08, -a + T + 3.0, y + 0.05, 1.5, "WoodMid")
        tr.box(-a + T + 2.95, y - 0.06, 0.08, -a + T + 3.05, y + 0.06, 1.9, "WoodDark")
    for k in range(ns):
        y0 = T + 0.5 + k * 2.6
        for z in (0.5, 1.0, 1.45):
            tr.box(-a + T + 2.95, y0, z, -a + T + 3.05, y0 + 1.4, z + 0.12, "WoodMid")
        tr.box(-a + T + 0.05, y0 + 0.3, 0.08, -a + T + 0.6, y0 + 2.3, 0.7, "Straw")
    # ladder to the loft
    lx = a - T - 0.6
    for k in range(int(loft_z / 0.3)):
        tr.box(lx - 0.25, Lb * 0.45 - 0.08, 0.3 + k * 0.3, lx + 0.25, Lb * 0.45 - 0.03, 0.34 + k * 0.3, "WoodMid")
    for xx in (lx - 0.27, lx + 0.23):
        tr.box(xx, Lb * 0.45 - 0.1, 0.08, xx + 0.04, Lb * 0.45 - 0.02, loft_z + 0.9, "WoodMid")
    # square bales: on the loft and stacked on the floor
    bal = MB(name + "Bales")
    bal.tint((1, 1, 1))
    for k in range(int(Wb * (Lb * 0.5) / 2.0)):
        x = R.uniform(-a + 0.8, a - 0.8)
        y = R.uniform(Lb * 0.47, Lb - 1.0)
        lvl = R.randint(0, 3)
        g = R.uniform(0.85, 1.1)
        bal.tint((g, g, g * 0.95))
        bal.box(x - 0.45, y - 0.23, loft_z + 0.12 + lvl * 0.4, x + 0.45, y + 0.23, loft_z + 0.5 + lvl * 0.4, "Hay")
    for i in range(3):
        for j in range(3 - i):
            x = a - T - 2.8 + j * 0.92 + i * 0.46
            for yy in (T + 1.0, T + 1.5):
                bal.box(x - 0.45, yy - 0.23, 0.08 + i * 0.4, x + 0.45, yy + 0.23, 0.46 + i * 0.4, "Hay")
    bal.tint((1, 1, 1))
    lights = [((0.0, -0.6, 4.6), 60.0)]
    # hanging bulbs in cages: along the aisle under the loft and along the ridge above it
    bulbs = [(x, Lb * f, loft_z - 0.45) for f in (0.1, 0.25, 0.4) for x in (-a * 0.35, a * 0.35)]
    bulbs += [(0.0, Lb * f, rz - 1.4) for f in (0.6, 0.85)]
    for (x, y, z) in bulbs:
        tr.box(x - 0.006, y - 0.006, z + 0.12, x + 0.006, y + 0.006, (loft_z if z < loft_z else rz - 0.2), "Iron")
        tr.cyl(x, y, 0.09, z + 0.08, z + 0.12, "Iron", 12)
        tr.cyl(x, y, 0.045, z - 0.02, z + 0.08, "LampWarm", 10)
        lights.append(((x, y, z - 0.08), 160.0))
    obs = [sh.build(coll, bevel=0.01), tr.build(coll, bevel=0.004), rf.build(coll), bal.build(coll, bevel=0.02)]
    return obs, lights, dict(W=Wb, L=Lb, ridge=rz)


def _half_width(prof, z):
    """Half width of the gambrel at height z."""
    for i in range(2):
        (xa, za), (xb, zb) = prof[i], prof[i + 1]
        if za <= z <= zb:
            t = (z - za) / max(1e-6, zb - za)
            return -(xa + (xb - xa) * t)
    return 0.0


def _diag(mb, p0, p1, y, w, s):
    """Diagonal white brace board on a door face at plane y (thickness toward -y when s<0)."""
    (u0, z0), (u1, z1) = p0, p1
    L = math.hypot(u1 - u0, z1 - z0)
    n = max(2, int(L / 0.12))
    for k in range(n):
        t0, t1 = k / n, (k + 1) / n
        ua, za = u0 + (u1 - u0) * t0, z0 + (z1 - z0) * t0
        ub, zb = u0 + (u1 - u0) * t1, z0 + (z1 - z0) * t1
        mb.box(min(ua, ub) - w / 2, y - (0.03 if s < 0 else 0.0), min(za, zb) - w / 4, max(ua, ub) + w / 2,
               y + (0.0 if s < 0 else 0.03), max(za, zb) + w / 4, "TrimWhite")


def _edge(mb, xa, za, xb, zb, y0, y1, w=0.16):
    L = math.hypot(xb - xa, zb - za)
    n = max(2, int(L / 0.2))
    for k in range(n):
        t0, t1 = k / n, (k + 1) / n
        x0, z0 = xa + (xb - xa) * t0, za + (zb - za) * t0
        x1, z1 = xa + (xb - xa) * t1, za + (zb - za) * t1
        mb.box(min(x0, x1) - 0.02, y0, min(z0, z1) - w / 2, max(x0, x1) + 0.02, y1, max(z0, z1) + w / 2, "TrimWhite")


def _roof_strip(mb, xa, za, xb, zb, y0, y1, metal, R):
    """One plane of the gambrel roof between profile points (xa,za)-(xb,zb), extruded along y."""
    th = 0.08
    dx, dz = xb - xa, zb - za
    L = math.hypot(dx, dz)
    nx, nz = -dz / L, dx / L
    if nz < 0:
        nx, nz = -nx, -nz
    pts = [(xa, za), (xb, zb), (xb + nx * th, zb + nz * th), (xa + nx * th, za + nz * th)]
    mb.slab([(p[0], p[1]) for p in pts], lambda t, n, z: (t, n, z), y0, y1, "WoodDark")
    if metal:
        mb.tint((0.95, 0.95, 0.95))
        k = 0
        y = y0
        while y < y1:
            ox, oz = nx * (th + 0.02), nz * (th + 0.02)
            mb.slab([(xa + ox, za + oz), (xb + ox, zb + oz), (xb + ox * 1.6, zb + oz * 1.6), (xa + ox * 1.6, za + oz * 1.6)],
                    lambda t, n, z: (t, n, z), y, min(y1, y + 0.03), "Galv")
            y += 0.25
        mb.slab([(xa + nx * th, za + nz * th), (xb + nx * th, zb + nz * th), (xb + nx * (th + 0.012), zb + nz * (th + 0.012)),
                 (xa + nx * (th + 0.012), za + nz * (th + 0.012))], lambda t, n, z: (t, n, z), y0, y1, "Galv")
        mb.tint((1, 1, 1))
    else:
        rows = int(L / 0.143)
        for r in range(rows):
            t0 = r / rows
            t1 = min(1.0, (r + 1.3) / rows)
            g = R.uniform(0.85, 1.05)
            mb.tint((g, g, g))
            p0 = (xa + dx * t0 + nx * th, za + dz * t0 + nz * th)
            p1 = (xa + dx * t1 + nx * th, za + dz * t1 + nz * th)
            mb.slab([p0, p1, (p1[0] + nx * 0.012, p1[1] + nz * 0.012), (p0[0] + nx * 0.012, p0[1] + nz * 0.012)],
                    lambda t, n, z: (t, n, z), y0, y1, "Shingle")
        mb.tint((1, 1, 1))


# ------------------------------------------------------------------------------------------------- silos, bins
def silo(coll, name="Silo", R=None, r=3.0, h=None):
    R = R or rng(5)
    h = h or R.uniform(16.0, 22.0)
    mb = MB(name)
    g = R.uniform(0.85, 1.0)
    mb.tint((g, g * 0.97, g * 0.93))
    mb.cyl(0, 0, r, 0.0, h, "Concrete", 40)
    mb.tint((1, 1, 1))
    for k in range(int(h / 0.9)):
        _ring(mb, 0, 0, r, 0.6 + k * 0.9, 40, "Iron", 0.03, 0.015)
    # dome
    n = 8
    for i in range(n):
        a0, a1 = math.pi / 2 * i / n, math.pi / 2 * (i + 1) / n
        r0, r1 = r * math.cos(a0) + 0.05, r * math.cos(a1) + 0.05
        z0, z1 = h + r * 0.55 * math.sin(a0), h + r * 0.55 * math.sin(a1)
        for k in range(40):
            b0, b1 = 2 * math.pi * k / 40, 2 * math.pi * (k + 1) / 40
            mb.face([(r0 * math.cos(b0), r0 * math.sin(b0), z0), (r0 * math.cos(b1), r0 * math.sin(b1), z0),
                     (r1 * math.cos(b1), r1 * math.sin(b1), z1), (r1 * math.cos(b0), r1 * math.sin(b0), z1)], "Galv")
    # chute + caged ladder on the -y side
    mb.box(-0.45, -r - 0.6, 0.0, 0.45, -r + 0.2, h + 0.4, "Galv")
    for k in range(int(h / 0.3)):
        mb.box(-0.3, -r - 0.75, 0.3 + k * 0.3, 0.3, -r - 0.72, 0.33 + k * 0.3, "Iron")
    for x in (-0.32, 0.29):
        mb.box(x, -r - 0.78, 0.0, x + 0.03, -r - 0.7, h + 0.4, "Iron")
    for k in range(int((h - 2.5) / 1.2)):
        z = 2.5 + k * 1.2
        for j in range(9):
            a = math.pi * (0.1 + 0.8 * j / 8) + math.pi
            mb.box(0.55 * math.cos(a) - 0.015, -r - 0.75 + 0.55 * math.sin(a) - 0.015, z, 0.55 * math.cos(a) + 0.015,
                   -r - 0.75 + 0.55 * math.sin(a) + 0.015, z + 1.2, "Iron") if j in (0, 4, 8) else None
        pts = [(0.55 * math.cos(math.pi + math.pi * j / 12), -r - 0.75 + 0.55 * math.sin(math.pi + math.pi * j / 12)) for j in range(13)]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            mb.box(min(x0, x1) - 0.012, min(y0, y1) - 0.012, z, max(x0, x1) + 0.012, max(y0, y1) + 0.012, z + 0.03, "Iron")
    return mb.build(coll, bevel=0.0)


def grain_bin(coll, name="Bin", R=None, r=None, h=None):
    R = R or rng(6)
    r = r or R.uniform(3.5, 5.5)
    h = h or R.uniform(6.0, 9.0)
    mb = MB(name)
    mb.cyl(0, 0, r + 0.2, 0.0, 0.3, "Concrete", 48)
    mb.cyl(0, 0, r, 0.3, h, "Galv", 64)
    for k in range(int(h / 0.82)):
        _ring(mb, 0, 0, r, 0.3 + k * 0.82, 64, "Galv", 0.05, 0.02)
    # vertical stiffeners
    for k in range(24):
        a = 2 * math.pi * k / 24
        mb.box(r * math.cos(a) - 0.04, r * math.sin(a) - 0.04, 0.3, r * math.cos(a) + 0.04, r * math.sin(a) + 0.04, h, "Galv")
    cone(mb, 0, 0, r + 0.25, h, r * math.tan(math.radians(28)), "Galv", 64, tip_r=0.55)
    mb.cyl(0, 0, 0.6, h + r * math.tan(math.radians(28)), h + r * math.tan(math.radians(28)) + 0.4, "Galv", 16)
    # ladder up the side, roof ladder, fan
    for k in range(int(h / 0.3)):
        mb.box(r + 0.05, -0.25, 0.4 + k * 0.3, r + 0.1, 0.25, 0.43 + k * 0.3, "Iron")
    mb.box(r + 0.05, -0.28, 0.3, r + 0.12, -0.24, h + 0.4, "Iron")
    mb.box(r + 0.05, 0.24, 0.3, r + 0.12, 0.28, h + 0.4, "Iron")
    mb.box(-r - 0.9, -0.5, 0.3, -r + 0.05, 0.5, 1.3, "Galv")
    mb.cyl(-r - 0.9, 0.0, 0.48, 0.3, 1.3, "Galv", 20)
    return mb.build(coll, bevel=0.0)


def grain_leg(coll, name, base, tops, h=24.0):
    """Bucket elevator tower at base (x, y) with spouts to each bin top in tops [(x, y, z)]."""
    mb = MB(name)
    x, y = base
    w = 1.2
    for dx in (-w / 2, w / 2):
        for dy in (-w / 2, w / 2):
            mb.box(x + dx - 0.05, y + dy - 0.05, 0.0, x + dx + 0.05, y + dy + 0.05, h, "Galv")
    for k in range(int(h / 1.5)):
        z = k * 1.5
        mb.box(x - w / 2, y - w / 2 - 0.03, z, x + w / 2, y - w / 2 + 0.03, z + 0.06, "Galv")
        mb.box(x - w / 2, y + w / 2 - 0.03, z, x + w / 2, y + w / 2 + 0.03, z + 0.06, "Galv")
        mb.box(x - w / 2 - 0.03, y - w / 2, z, x - w / 2 + 0.03, y + w / 2, z + 0.06, "Galv")
        mb.box(x + w / 2 - 0.03, y - w / 2, z, x + w / 2 + 0.03, y + w / 2, z + 0.06, "Galv")
    mb.box(x - 0.3, y - 0.2, 0.0, x + 0.3, y + 0.2, h + 1.5, "Galv")
    mb.box(x - 0.6, y - 0.5, h + 1.5, x + 0.6, y + 0.5, h + 2.4, "Galv")
    for (tx, ty, tz) in tops:
        mb.tube([Vector((x, y, h + 1.6)), Vector((tx, ty, tz + 0.4))], [0.13, 0.13], "Galv", 8)
    mb.tube([Vector((x, y, 0.6)), Vector((x + 3.5, y, 0.6)), Vector((x + 4.5, y, 0.0))], [0.25, 0.25, 0.25], "Galv", 10)
    return mb.build(coll)


# ------------------------------------------------------------------------------------------------- machine shed + tractor
def machine_shed(coll, name="Shed", R=None, W=18.0, D=12.0):
    """Steel pole building, ridge along x; open front bays on the -y side."""
    R = R or rng(8)
    mb = MB(name)
    rf = MB(name + "Roof")
    ze = 5.0
    col = R.choice([(0.85, 0.85, 0.85), (0.55, 0.12, 0.08), (0.25, 0.32, 0.4), (0.75, 0.68, 0.55)])
    mb.box(0.0, 0.0, -0.05, W, D, 0.08, "Concrete")
    mb.tint(col)
    # ribbed steel walls: back and sides
    for (x0, y0, x1, y1, axis) in ((0.0, D - 0.06, W, D, "x"), (0.0, 0.0, 0.06, D, "y"), (W - 0.06, 0.0, W, D, "y")):
        mb.box(x0, y0, 0.0, x1, y1, ze, "Galv")
        L = (x1 - x0) if axis == "x" else (y1 - y0)
        for k in range(int(L / 0.23)):
            t = k * 0.23
            if axis == "x":
                mb.box(x0 + t, y0 - 0.03 if y0 > 1 else y1, 0.0, x0 + t + 0.04, y0 if y0 > 1 else y1 + 0.03, ze, "Galv")
            else:
                xa = x0 - 0.03 if x0 < 1 else x1
                mb.box(xa, y0 + t, 0.0, xa + 0.03, y0 + t + 0.04, ze, "Galv")
    # gable triangles
    tp = math.tan(math.radians(18))
    zr = ze + D * 0.5 * tp
    for x in (0.0, W - 0.06):
        nsl = 10
        for i in range(nsl):
            z0 = ze + (zr - ze) * i / nsl
            z1 = ze + (zr - ze) * (i + 1) / nsl
            hw = (zr - (z0 + z1) / 2) / tp
            mb.box(x, D / 2 - hw, z0, x + 0.06, D / 2 + hw, z1, "Galv")
    mb.tint((1, 1, 1))
    # front posts and header (open bays)
    nb = 3
    for k in range(nb + 1):
        x = k * W / nb
        mb.box(x - 0.15, -0.15, 0.0, x + 0.15, 0.15, ze, "WoodMid")
    mb.tint(col)
    mb.box(0.0, -0.1, ze - 0.6, W, 0.06, ze, "Galv")
    mb.tint((1, 1, 1))
    for k in range(4):
        x = (k + 0.5) * W / 4
        mb.box(x - 0.1, 0.0, ze - 0.1, x + 0.1, D, ze, "WoodMid")
    from roofs import gable
    gable(rf, 0.0, 0.0, W, D, ze, math.radians(18), ov_e=0.4, ov_g=0.3, R=R, cover="metal", col=(1, 1, 1), axis="x",
          fascia="Galv", deck_mat="Galv")
    # workbench + barrels at the back
    mb.box(1.0, D - 0.9, 0.0, 4.0, D - 0.1, 0.9, "WoodMid")
    for k in range(3):
        mb.cyl(W - 1.0 - k * 0.7, D - 0.6, 0.3, 0.08, 0.98, R.choice(("TractorRed", "TractorGreen", "Iron")), 16)
    return [mb.build(coll, bevel=0.004), rf.build(coll)]


def _wheel(mb, cx, cy, cz, r, w, axis_y=False):
    """Tyre with lugs (axis along x)."""
    n = 28
    mb.tube([Vector((cx - w / 2, cy, cz)), Vector((cx + w / 2, cy, cz))], [r, r], "Rubber", n, cap=True, smooth=False)
    mb.tube([Vector((cx - w / 2 - 0.01, cy, cz)), Vector((cx + w / 2 + 0.01, cy, cz))], [r * 0.6, r * 0.6], "PaintYellow", 20, cap=True)
    for k in range(18):
        a = 2 * math.pi * k / 18
        y, z = cy + (r + 0.02) * math.cos(a), cz + (r + 0.02) * math.sin(a)
        mb.box(cx - w / 2, y - 0.05, z - 0.05, cx + w / 2, y + 0.05, z + 0.05, "Rubber")


def tractor(coll, name="Tractor", R=None, col="TractorGreen"):
    """Row-crop tractor facing +y (front), origin at the middle of the rear axle on the ground."""
    R = R or rng(9)
    mb = MB(name)
    for s in (-1, 1):
        _wheel(mb, s * 0.95, 0.0, 0.8, 0.8, 0.45)
        _wheel(mb, s * 0.8, 2.6, 0.5, 0.5, 0.28)
    mb.box(-0.4, -0.3, 0.55, 0.4, 3.1, 1.2, col)
    mb.box(-0.45, 1.0, 1.0, 0.45, 3.2, 1.75, col)
    mb.box(-0.42, 3.15, 1.05, 0.42, 3.25, 1.7, "Iron")
    for k in range(6):
        mb.box(-0.4, 3.24, 1.1 + k * 0.1, 0.4, 3.27, 1.15 + k * 0.1, "Chrome")
    mb.box(-0.47, 1.0, 1.75, 0.47, 3.0, 1.82, col)
    mb.cyl(0.25, 2.4, 0.06, 1.82, 3.0, "Iron", 10)
    # cab
    mb.box(-0.8, -0.6, 1.2, 0.8, 1.0, 1.35, col)
    for (x, y) in ((-0.78, -0.58), (0.72, -0.58), (-0.78, 0.92), (0.72, 0.92)):
        mb.box(x, y, 1.35, x + 0.06, y + 0.06, 2.9, "Iron")
    mb.box(-0.78, -0.58, 1.35, 0.78, 0.98, 2.88, "Glass")
    mb.box(-0.85, -0.65, 2.9, 0.85, 1.05, 3.05, col)
    mb.box(-0.85, -0.65, 3.05, 0.85, 1.05, 3.1, "TrimWhite")
    mb.box(-0.3, -0.2, 1.35, 0.3, 0.2, 1.8, "Leather")
    mb.cyl(0.0, 0.6, 0.18, 1.9, 1.95, "BlackGloss", 16)
    for x in (-0.9, 0.9):
        mb.box(x - 0.18, -0.4, 1.55, x + 0.18, 0.4, 1.65, col)
    mb.box(-0.3, 3.0, 1.82, 0.3, 3.1, 1.95, "LampWarm")
    return mb.build(coll, bevel=0.01)


def pickup(coll, name="Pickup", R=None, col=None):
    """Simple farm pickup truck facing +y, origin at the ground centre."""
    R = R or rng(12)
    col = col or R.choice([(0.6, 0.05, 0.04), (0.9, 0.9, 0.88), (0.1, 0.18, 0.3), (0.2, 0.2, 0.22), (0.5, 0.45, 0.35)])
    mb = MB(name)
    mb.tint(col)
    mb.box(-0.95, -2.7, 0.45, 0.95, 2.7, 1.0, "BlackGloss")
    mb.box(-0.95, 0.9, 1.0, 0.95, 2.7, 1.15, "BlackGloss")
    mb.box(-0.9, -0.5, 1.0, 0.9, 0.9, 1.8, "BlackGloss")
    mb.tint((1, 1, 1))
    mb.box(-0.86, 0.85, 1.05, 0.86, 0.95, 1.72, "Glass")
    mb.box(-0.86, -0.55, 1.05, 0.86, -0.45, 1.72, "Glass")
    mb.box(-0.96, -0.4, 1.1, 0.96, 0.75, 1.65, "Glass")
    mb.box(-0.85, -2.6, 1.0, 0.85, -0.6, 1.0, "BlackGloss")
    mb.box(-0.9, 2.65, 0.55, 0.9, 2.75, 0.85, "Chrome")
    for x in (-0.6, 0.6):
        mb.box(x - 0.15, 2.7, 0.85, x + 0.15, 2.72, 0.95, "LampWarm")
        mb.box(x - 0.12, -2.72, 0.75, x + 0.12, -2.7, 0.95, "NeonRed")
    for y in (-1.8, 1.7):
        for x in (-0.85, 0.85):
            mb.tube([Vector((x - 0.15, y, 0.4)), Vector((x + 0.15, y, 0.4))], [0.4, 0.4], "Rubber", 20, cap=True, smooth=False)
            mb.tube([Vector((x - 0.16, y, 0.4)), Vector((x + 0.16, y, 0.4))], [0.22, 0.22], "Chrome", 14, cap=True)
    return mb.build(coll, bevel=0.03)


# ------------------------------------------------------------------------------------------------- windmill, fences, bales
def windmill(coll, name="Windmill", R=None, h=10.0):
    R = R or rng(10)
    mb = MB(name)
    b, t = 1.6, 0.35
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for sx, sy in corners:
        mb.tube([Vector((sx * b, sy * b, 0.0)), Vector((sx * t, sy * t, h))], [0.05, 0.04], "Galv", 6)
    for k in range(6):
        z0, z1 = k * h / 6, (k + 1) * h / 6
        w0, w1 = b + (t - b) * z0 / h, b + (t - b) * z1 / h
        for i in range(4):
            (ax, ay), (bx, by) = corners[i], corners[(i + 1) % 4]
            mb.tube([Vector((ax * w0, ay * w0, z0)), Vector((bx * w1, by * w1, z1))], [0.02, 0.02], "Galv", 4)
            mb.tube([Vector((ax * w1, ay * w1, z1)), Vector((bx * w1, by * w1, z1))], [0.025, 0.025], "Galv", 4)
    mb.box(-0.6, -0.6, h - 0.05, 0.6, 0.6, h + 0.05, "WoodMid")
    # head, wheel (faces -y), tail vane
    mb.box(-0.15, -0.5, h + 0.05, 0.15, 0.6, h + 0.45, "Galv")
    hub = Vector((0.0, -0.7, h + 0.3))
    nb = 18
    rr = 1.8
    for k in range(nb):
        a = 2 * math.pi * k / nb
        d = Vector((math.cos(a), 0.0, math.sin(a)))
        p0 = hub + d * 0.45
        p1 = hub + d * rr
        side = Vector((-math.sin(a), 0.0, math.cos(a)))
        w0, w1 = 0.12, 0.3
        tw = Vector((0, 0.08, 0))
        mb.face([p0 - side * w0 - tw, p1 - side * w1 - tw, p1 + side * w1 + tw, p0 + side * w0 + tw], "Galv")
    for rad in (0.45, rr * 0.7, rr):
        n = 36
        pts = [hub + Vector((rad * math.cos(2 * math.pi * k / n), 0.0, rad * math.sin(2 * math.pi * k / n))) for k in range(n + 1)]
        mb.tube(pts, [0.015] * len(pts), "Galv", 4, cap=False)
    mb.cyl(0.0, -0.7, 0.12, h + 0.18, h + 0.42, "Galv", 10)
    mb.tube([Vector((0.0, 0.6, h + 0.3)), Vector((0.0, 2.6, h + 0.5))], [0.03, 0.03], "Galv", 6)
    mb.face([(0.0, 1.8, h - 0.1), (0.0, 3.4, h + 0.0), (0.0, 3.4, h + 1.2), (0.0, 1.8, h + 0.9)], "Galv")
    mb.cyl(0.0, 0.0, 0.03, 0.0, h, "Iron", 6)
    # stock tank
    mb.cyl(2.6, 0.0, 1.4, 0.0, 0.65, "Galv", 40)
    mb.cyl(2.6, 0.0, 1.35, 0.05, 0.55, "WaterPool", 40)
    return mb.build(coll)


def fence(coll, name, pts, kind="rail", R=None):
    """Fence along a polyline. kind: 'rail' (white post-and-rail) or 'wire' (wood posts + barbed strands)."""
    R = R or rng(11)
    mb = MB(name)
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        L = math.hypot(bx - ax, by - ay)
        sp = 2.4 if kind == "rail" else 3.5
        n = max(1, int(L / sp))
        for k in range(n + 1):
            t = k / n
            x, y = ax + (bx - ax) * t, ay + (by - ay) * t
            if kind == "rail":
                mb.box(x - 0.06, y - 0.06, 0.0, x + 0.06, y + 0.06, 1.3, "TrimWhite")
            else:
                lean = R.uniform(-0.04, 0.04)
                mb.tube([Vector((x, y, 0.0)), Vector((x + lean, y + lean, 1.25))], [0.06, 0.055], "WoodMid", 6)
        ux, uy = (bx - ax) / L, (by - ay) / L
        for z in ((0.45, 0.85, 1.2) if kind == "rail" else (0.4, 0.7, 0.95, 1.2)):
            if kind == "rail":
                mb.tube([Vector((ax, ay, z)), Vector((bx, by, z))], [0.035, 0.035], "TrimWhite", 4, cap=True, smooth=False)
            else:
                mb.tube([Vector((ax, ay, z)), Vector((bx, by, z - 0.03))], [0.004, 0.004], "Iron", 3, cap=False)
    return mb.build(coll)


def round_bale(coll, name="Bale", R=None):
    R = R or rng(13)
    mb = MB(name)
    r, w = 0.75, 1.2
    g = R.uniform(0.85, 1.05)
    mb.tint((g, g * 0.97, g * 0.9))
    mb.tube([Vector((-w / 2, 0, r)), Vector((w / 2, 0, r))], [r, r], "Hay", 28, cap=True, smooth=True)
    mb.tint((1, 1, 1))
    for k in range(5):
        x = -w / 2 + 0.15 + k * (w - 0.3) / 4
        mb.tube([Vector((x, 0, r)), Vector((x + 0.01, 0, r))], [r + 0.005, r + 0.005], "TrimWhite", 28, cap=False)
    return mb.build(coll, bevel=0.0)


# ------------------------------------------------------------------------------------------------- crops
TILE = 16.0


def _corn_leaf(mb, base, d, L, W, lift, droop):
    """Arching strap leaf with a raised midrib (V section), base at the stalk, heading along d."""
    up = Vector((0, 0, 1))
    sd = d.cross(up).normalized()
    ts = (0.0, 0.18, 0.4, 0.62, 0.82, 1.0)
    ws = (0.45, 1.0, 1.0, 0.85, 0.55, 0.05)
    rows = []
    for t, wf in zip(ts, ws):
        h = L * (lift * t - (lift + droop) * t * t)
        c = base + d * (L * t) + up * h
        w = W * wf
        rows.append((c - sd * w, c + up * (w * 0.35), c + sd * w))
    for (a0, m0, b0), (a1, m1, b1) in zip(rows, rows[1:]):
        mb.face([a0, m0, m1, a1], "CornLeaf")
        mb.face([m0, b0, b1, m1], "CornLeaf")


def corn_plant(mb, x, y, hh, R):
    lean = Vector((R.uniform(-0.04, 0.04), R.uniform(-0.04, 0.04), 0.0))
    g = R.uniform(0.85, 1.15)
    mb.tint((g, g, g * 0.9))
    top = Vector((x, y, hh)) + lean
    mb.tube([Vector((x, y, 0.0)), Vector((x, y, 0.0)) + lean * 0.4 + Vector((0, 0, hh * 0.5)), top],
            [0.016, 0.013, 0.007], "CornLeaf", 5, cap=False)
    a0 = R.uniform(0, 2 * math.pi)
    nl = R.randint(8, 10)
    for k in range(nl):
        t = (k + 0.5) / nl
        z = 0.3 + t * (hh - 0.55)
        a = a0 + (math.pi if k % 2 else 0.0) + R.uniform(-0.5, 0.5)
        d = Vector((math.cos(a), math.sin(a), 0.0))
        base = Vector((x, y, z)) + lean * (z / hh)
        L = R.uniform(0.75, 1.0) * (1.0 - 0.45 * t * t)
        if k < 2 and R.random() < 0.55:
            mb.tint((1.5, 1.2, 0.55))          # dried lower leaves
        else:
            gg = g * R.uniform(0.9, 1.1)
            mb.tint((gg, gg * (1.0 + 0.1 * t), gg * 0.85))
        _corn_leaf(mb, base, d, L, R.uniform(0.035, 0.048), R.uniform(0.9, 1.4), R.uniform(0.6, 1.3))
    # ear in its husk with a tuft of silk
    if R.random() < 0.85:
        a = a0 + math.pi * 0.5 + R.uniform(-0.4, 0.4)
        d = Vector((math.cos(a), math.sin(a), 0.0))
        p0 = Vector((x, y, hh * 0.45)) + lean * 0.45 + d * 0.015
        dd = (d + Vector((0, 0, 1.6))).normalized()
        mb.tint((1.35, 1.25, 0.8))
        mb.tube([p0, p0 + dd * 0.07, p0 + dd * 0.16, p0 + dd * 0.24], [0.012, 0.032, 0.028, 0.008], "CornLeaf", 6, cap=False)
        mb.tint((0.7, 0.42, 0.22))
        tip = p0 + dd * 0.24
        mb.tube([tip, tip + (dd + d * 0.6).normalized() * 0.07], [0.007, 0.002], "Straw", 3, cap=False)
    # tassel: central spike and drooping side branches
    mb.tint((0.8, 0.66, 0.42))
    mb.tube([top, top + Vector((0, 0, 0.32))], [0.006, 0.002], "Straw", 3, cap=False)
    for k in range(R.randint(4, 6)):
        a = R.uniform(0, 2 * math.pi)
        d = Vector((math.cos(a), math.sin(a), 0.0))
        p = top + Vector((0, 0, 0.04 + k * 0.03))
        L = R.uniform(0.14, 0.24)
        mb.tube([p, p + d * L * 0.5 + Vector((0, 0, 0.06)), p + d * L - Vector((0, 0, 0.03))], [0.004, 0.003, 0.0015],
                "Straw", 3, cap=False)


def corn_tile(coll, name="CornTile", R=None, h=(2.1, 2.6)):
    """16 x 16 m tile of corn rows (rows along y, 0.76 m apart), origin at the tile corner."""
    R = R or rng(14)
    mb = MB(name)
    mb.box(0.0, 0.0, -0.05, TILE, TILE, 0.0, "FarmSoil")
    nr = int(TILE / 0.76)
    for i in range(nr):
        x0 = 0.38 + i * 0.76
        mb.box(x0 - 0.18, 0.0, 0.0, x0 + 0.18, TILE, 0.06, "FarmSoil")
        y = R.uniform(0.0, 0.2)
        while y < TILE - 0.05:
            corn_plant(mb, x0 + R.uniform(-0.04, 0.04), y, R.uniform(*h), R)
            y += R.uniform(0.2, 0.3)
    mb.tint((1, 1, 1))
    return mb.build(coll, recalc=False)


def wheat_tile(coll, name="WheatTile", R=None):
    """16 x 16 m tile of ripe wheat: dense rows of jagged-top sheets with seed heads, origin at the tile corner."""
    R = R or rng(15)
    mb = MB(name)
    mb.box(0.0, 0.0, -0.05, TILE, TILE, 0.0, "FarmSoil")
    nr = int(TILE / 0.17)
    for i in range(nr):
        x = 0.085 + i * 0.17
        y = 0.0
        prev = (y, R.uniform(0.75, 0.95))
        while y < TILE:
            y2 = min(TILE, y + R.uniform(0.04, 0.07))
            hz = R.uniform(0.72, 0.98)
            g = R.uniform(0.82, 1.12)
            mb.tint((g, g * 0.97, g * 0.9))
            dx = R.uniform(-0.03, 0.03)
            mb.face([(x, y, 0.0), (x, y2, 0.0), (x + dx, y2, hz), (x + dx, y, prev[1])], "Wheat")
            if R.random() < 0.55:
                mb.box(x + dx - 0.008, y2 - 0.008, hz, x + dx + 0.008, y2 + 0.008, hz + 0.09, "Straw")
            prev = (y2, hz)
            y = y2
    mb.tint((1, 1, 1))
    return mb.build(coll, recalc=False)


def soil_tile(coll, name="SoilTile", R=None):
    """Plowed furrows along y, 0.75 m pitch."""
    R = R or rng(16)
    mb = MB(name)
    n = int(TILE / 0.75)
    for i in range(n):
        x0 = i * 0.75
        prof = [(x0, 0.0), (x0 + 0.2, 0.1), (x0 + 0.375, 0.16), (x0 + 0.55, 0.1), (x0 + 0.75, 0.0)]
        for (xa, za), (xb, zb) in zip(prof, prof[1:]):
            mb.face([(xa, 0.0, za), (xb, 0.0, zb), (xb, TILE, zb), (xa, TILE, za)], "FarmSoil")
    return mb.build(coll, recalc=True)


def field(coll, src, x0, y0, nx, ny, name="Field"):
    """Lay linked copies of a crop tile on an nx x ny grid starting at (x0, y0)."""
    obs = []
    src.hide_render = True
    src.hide_viewport = True
    for i in range(nx):
        for j in range(ny):
            ob = src.copy()
            ob.hide_render = False
            ob.hide_viewport = False
            coll.objects.link(ob)
            ob.location = (x0 + i * TILE, y0 + j * TILE, 0.0)
            obs.append(ob)
    return obs
