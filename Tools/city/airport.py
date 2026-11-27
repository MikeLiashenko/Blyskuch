"""Regional airport: wave-roof terminal (check-in hall, flight boards, gate lounge), jet bridges, airliners,
control tower, maintenance hangar, apron / taxiway / runway with markings, ground service vehicles.

Terminal local frame: airside glass facade at y=0 facing -y (apron, runway further at -y), landside curb at +y.
"""
import math

import bpy
from mathutils import Matrix, Vector

import mats
import palm
from block import sign_text
from kit import MB, place, rng

FZ = 0.15
TW, TD = 156.0, 40.0          # terminal footprint
ZE, ZC = 12.0, 18.5           # eave / crest of the wave roof
GATES = [26.0, 70.0, 114.0]
YP = -27.0                    # parked aircraft centre (nose toward the terminal)
LIVERIES = [("SKYFRONT", (0.05, 0.25, 0.6), (0.95, 0.55, 0.05)), ("PACIFICA", (0.0, 0.5, 0.5), (0.95, 0.85, 0.2)),
            ("MESA JET", (0.6, 0.08, 0.1), (0.9, 0.9, 0.9)), ("STORMCREST AIR", (0.15, 0.15, 0.2), (0.85, 0.2, 0.1))]


def beam(mb, a, b, w, h, mat):
    """Oriented box whose centre line runs from a to b (Vectors); w across, h vertical-ish."""
    d = b - a
    L = d.length
    x = d / L
    up = Vector((0, 0, 1))
    y = up.cross(x)
    if y.length < 1e-6:
        y = Vector((0, 1, 0))
    y.normalize()
    z = x.cross(y)
    c = (a + b) / 2
    M = Matrix(((x.x, y.x, z.x, c.x), (x.y, y.y, z.y, c.y), (x.z, y.z, z.z, c.z), (0, 0, 0, 1)))
    mb.obox(M, L / 2, w / 2, h / 2, mat)


def roof_z(y):
    """Wave roof height over the hall depth (eaves at both facades, crest near the middle)."""
    t = (y + 4.0) / (TD + 12.0)
    return ZE + (ZC - ZE) * math.sin(math.pi * min(1.0, max(0.0, t))) ** 0.8


# ---------------------------------------------------------------------------------------------- aircraft
def _wing(mb, root, tip, mat):
    """root/tip = (x_le, x_te, y, z, t). Diamond-ish aerofoil lofted root->tip, nose toward +x."""
    def sec(s):
        le, te, y, z, t = s
        c = le - te
        return [Vector((le, y, z)), Vector((le - 0.3 * c, y, z + t)), Vector((te, y, z + 0.02)), Vector((le - 0.35 * c, y, z - 0.35 * t))]
    a, b = sec(root), sec(tip)
    for k in range(4):
        kk = (k + 1) % 4
        mb.face([a[k], a[kk], b[kk], b[k]], mat)
    mb.face(a[::-1], mat)
    mb.face(b, mat)


def _fin(mb, root, tip, mat):
    """Vertical fin: root/tip = (x_le, x_te, z, t)."""
    def sec(s):
        le, te, z, t = s
        c = le - te
        return [Vector((le, 0, z)), Vector((le - 0.3 * c, t, z)), Vector((te, 0.02, z)), Vector((le - 0.3 * c, -t, z))]
    a, b = sec(root), sec(tip)
    for k in range(4):
        kk = (k + 1) % 4
        mb.face([a[k], a[kk], b[kk], b[k]], mat)
    mb.face(a, mat)
    mb.face(b[::-1], mat)


def airliner(coll, name, livery=0, scale=1.0, gear=True):
    """Twin-engine narrow-body, ~40 m, nose toward +x, origin on the ground below the wing root."""
    title, c1, c2 = LIVERIES[livery % len(LIVERIES)]
    mb = MB(name)
    zc, r = 3.5, 2.0
    # fuselage path with an upswept tail cone and a rounded nose
    xs = [-20.5, -19.0, -16.5, -13.0, -9.0, -4.0, 4.0, 10.0, 14.0, 16.5, 18.3, 19.4, 20.0]
    rs = [0.25, 0.75, 1.45, 1.92, 2.0, 2.0, 2.0, 2.0, 1.98, 1.82, 1.45, 0.95, 0.35]
    zs = [zc + 1.45, zc + 1.2, zc + 0.75, zc + 0.25, zc, zc, zc, zc, zc, zc - 0.05, zc - 0.18, zc - 0.32, zc - 0.45]
    path = [Vector((x, 0.0, z)) for x, z in zip(xs, zs)]
    mb.tint((0.96, 0.96, 0.95))
    mb.tube(path, rs, "CarPaint", 28)
    # belly fairing + cheatline + windows + doors
    mb.tint((0.78, 0.79, 0.8))
    mb.tube([Vector((-6.0, 0, zc - 1.55)), Vector((-2.0, 0, zc - 1.75)), Vector((5.0, 0, zc - 1.75)), Vector((8.0, 0, zc - 1.55))],
            [0.6, 1.0, 1.0, 0.6], "CarPaint", 16)
    for s in (-1, 1):
        mb.tint(c1)
        for (x0, x1) in ((-16.0, 18.0),):
            mb.box(x0, s * 1.975 - 0.03, zc - 0.25, x1 - 2.0, s * 1.975 + 0.03, zc - 0.05, "CarPaint")
        mb.tint((1, 1, 1))
        x = -13.5
        while x < 14.0:
            if not (-1.0 < x < 0.2) and not (12.6 < x < 13.8):
                mb.box(x, s * 1.94 - 0.03, zc + 0.35, x + 0.26, s * 1.94 + 0.03, zc + 0.72, "BlackGloss")
            x += 0.53
        for xd in (13.0, -15.0):
            mb.tint((0.7, 0.7, 0.72))
            mb.box(xd - 0.5, s * 1.955 - 0.02, zc - 0.95, xd + 0.5, s * 1.955 + 0.02, zc - 0.92, "CarPaint")
            mb.box(xd - 0.5, s * 1.955 - 0.02, zc + 0.9, xd + 0.5, s * 1.955 + 0.02, zc + 0.93, "CarPaint")
            mb.box(xd - 0.5, s * 1.955 - 0.02, zc - 0.95, xd - 0.47, s * 1.955 + 0.02, zc + 0.93, "CarPaint")
            mb.box(xd + 0.47, s * 1.955 - 0.02, zc - 0.95, xd + 0.5, s * 1.955 + 0.02, zc + 0.93, "CarPaint")
            mb.tint((1, 1, 1))
        # cockpit glazing
        for k in range(3):
            xa = 17.6 + k * 0.45
            mb.box(xa, s * (1.32 - k * 0.22) - 0.04, zc + 0.5 - k * 0.06, xa + 0.38, s * (1.32 - k * 0.22) + 0.04, zc + 0.88 - k * 0.1,
                   "BlackGloss")
    # wings (low, swept, dihedral), winglets
    mb.tint((0.82, 0.83, 0.85))
    for s in (-1, 1):
        _wing(mb, (4.5, -2.5, s * 1.6, zc - 1.2, 0.55), (-4.6, -6.6, s * 17.0, zc - 0.05, 0.14), "CarPaint")
        # winglet
        p0, p1 = Vector((-4.8, s * 17.0, zc - 0.05)), Vector((-6.4, s * 17.4, zc + 2.1))
        beam(mb, p0, p1, 0.08, 1.2, "CarPaint")
        # flap track fairings
        for f in (0.3, 0.55, 0.8):
            y = s * (1.6 + f * 15.4)
            xt = -2.5 + f * (-6.6 + 2.5)
            mb.tube([Vector((xt + 1.5, y, zc - 1.25 + f * 1.1)), Vector((xt - 1.2, y, zc - 1.25 + f * 1.1))], [0.22, 0.08], "CarPaint", 8)
    # horizontal stabiliser and fin
    for s in (-1, 1):
        _wing(mb, (-14.6, -18.4, s * 0.8, zc + 0.9, 0.25), (-18.4, -19.9, s * 6.6, zc + 1.3, 0.08), "CarPaint")
    mb.tint(c1)
    _fin(mb, (-12.8, -19.2, zc + 1.6, 0.32), (-18.2, -20.6, zc + 8.6, 0.12), "CarPaint")
    mb.tint(c2)
    _fin(mb, (-15.2, -19.6, zc + 4.5, 0.25), (-16.4, -20.1, zc + 5.5, 0.22), "CarPaint")
    # engines on pylons
    for s in (-1, 1):
        y = s * 5.9
        ze = zc - 2.15
        mb.tint(c1)
        mb.tube([Vector((5.8, y, ze)), Vector((5.4, y, ze)), Vector((3.0, y, ze)), Vector((1.6, y, ze - 0.05)), Vector((1.0, y, ze - 0.05))],
                [1.0, 1.08, 1.05, 0.8, 0.55], "CarPaint", 24)
        mb.tint((1, 1, 1))
        mb.tube([Vector((5.79, y, ze)), Vector((5.6, y, ze))], [0.9, 0.9], "BlackGloss", 24)
        mb.tube([Vector((5.62, y, ze)), Vector((5.6, y, ze))], [0.28, 0.28], "Chrome", 12)
        mb.tube([Vector((1.05, y, ze - 0.05)), Vector((0.4, y, ze - 0.05))], [0.42, 0.18], "Iron", 14)
        mb.tint((0.82, 0.83, 0.85))
        beam(mb, Vector((4.2, y, ze + 0.85)), Vector((0.6, y * 0.98, zc - 1.0)), 0.25, 0.7, "CarPaint")
    mb.tint((1, 1, 1))
    # landing gear
    if gear:
        for (gx, gy, n) in ((15.6, 0.0, 1), (-1.4, 3.0, 2), (-1.4, -3.0, 2)):
            mb.cyl(gx, gy, 0.12 if n == 1 else 0.18, 0.5, zc - 1.6, "Chrome", 10)
            mb.cyl(gx, gy, 0.2 if n == 1 else 0.28, 1.3, zc - 1.8, "Paint", 10)
            off = (-0.25, 0.25) if n == 1 else (-0.45, 0.45)
            for dy in off:
                rr = 0.42 if n == 1 else 0.6
                for dx in ((0.0,) if n == 1 else (-0.65, 0.65)):
                    mb.tube([Vector((gx + dx, gy + dy - 0.17, rr)), Vector((gx + dx, gy + dy + 0.17, rr))], [rr, rr], "Rubber", 18)
                    mb.tube([Vector((gx + dx, gy + dy + (0.175 if dy > 0 else -0.175), rr)),
                             Vector((gx + dx, gy + dy + (0.19 if dy > 0 else -0.19), rr))], [rr * 0.6, rr * 0.6], "Aluminum", 14)
        # gear doors
        mb.tint((0.78, 0.79, 0.8))
        for s in (-1, 1):
            mb.box(-2.3, s * 2.2 - 0.02, 0.9, -0.5, s * 2.2 + 0.02, zc - 1.7, "CarPaint")
    mb.tint((1, 1, 1))
    # beacon + nav lights
    mb.cyl(2.0, 0.0, 0.12, zc + r - 0.02, zc + r + 0.12, "NeonRed", 10)
    mb.box(-4.8, 17.0, zc - 0.1, -4.6, 17.15, zc + 0.05, "NeonGreen")
    mb.box(-4.8, -17.15, zc - 0.1, -4.6, -17.0, zc + 0.05, "NeonRed")
    ob = mb.build(coll, bevel=0.0)
    obs = [ob]
    lm = bpy.data.materials.get(f"Livery{livery}") or mats.plain(f"Livery{livery}", c1, rough=0.25, use_col=False, coat=1.0)
    for s, rz in ((-1, 0.0), (1, math.pi)):
        t = sign_text(coll, title, (2.0, s * 1.75, zc + 1.0), 0.72, "SignWhite", f"{name}Title{s}", rot_z=rz, extrude=0.01)
        t.data.materials[0] = lm
        t.rotation_euler.x = math.radians(60.0)
        t.parent = ob
        obs.append(t)
    ob.scale = (scale, scale, scale)
    return obs


# ---------------------------------------------------------------------------------------------- ground vehicles
def tug(mb, x, y, rot, col=(0.95, 0.75, 0.05)):
    """Baggage tractor at (x, y), heading 'rot' radians, plus 3 carts behind."""
    c, s = math.cos(rot), math.sin(rot)

    def P(u, v, z):
        return Vector((x + u * c - v * s, y + u * s + v * c, z))
    mb.tint(col)
    beam(mb, P(1.4, 0, 0.75), P(-0.4, 0, 0.75), 1.4, 0.8, "Paint")
    beam(mb, P(0.1, 0, 1.45), P(-0.4, 0, 1.45), 1.2, 0.6, "Paint")
    mb.tint((1, 1, 1))
    for (u, v) in ((1.0, 0.65), (1.0, -0.65), (-0.2, 0.65), (-0.2, -0.65)):
        a, b = P(u, v - 0.12, 0.3), P(u, v + 0.12, 0.3)
        mb.tube([a, b], [0.3, 0.3], "Rubber", 12)
    for k in range(3):
        u0 = -1.6 - k * 3.1
        mb.tint((0.55, 0.56, 0.58))
        beam(mb, P(u0, 0, 0.55), P(u0 - 2.6, 0, 0.55), 1.5, 0.12, "Galv")
        mb.tint((0.2, 0.35, 0.6))
        beam(mb, P(u0 - 0.1, 0, 1.6), P(u0 - 2.5, 0, 1.6), 1.5, 0.08, "Paint")
        mb.tint((1, 1, 1))
        for (u, v) in ((u0 - 0.2, 0.7), (u0 - 0.2, -0.7), (u0 - 2.4, 0.7), (u0 - 2.4, -0.7)):
            beam(mb, P(u, v, 0.6), P(u, v, 1.6), 0.05, 0.05, "Steel")
            mb.tube([P(u, v - 0.06, 0.2), P(u, v + 0.06, 0.2)], [0.2, 0.2], "Rubber", 10)
        for b in range(3):
            mb.tint(rng(k * 7 + b).choice([(0.05, 0.05, 0.06), (0.4, 0.1, 0.1), (0.15, 0.25, 0.45), (0.5, 0.5, 0.52)]))
            u = u0 - 0.5 - b * 0.75
            beam(mb, P(u, -0.2, 0.9), P(u - 0.5, -0.2, 0.9), 0.35, 0.6, "Vinyl")
            mb.tint((1, 1, 1))


def fuel_truck(coll, name, col=(0.92, 0.92, 0.9)):
    mb = MB(name)
    mb.tint(col)
    mb.box(3.2, -1.2, 0.9, 5.4, 1.2, 3.1, "Paint")
    mb.tint((1, 1, 1))
    mb.box(5.38, -1.0, 2.0, 5.42, 1.0, 2.9, "Glass")
    mb.box(-4.5, -1.1, 0.8, 3.2, 1.1, 1.05, "Iron")
    mb.tube([Vector((-4.4, 0, 2.05)), Vector((3.0, 0, 2.05))], [1.15, 1.15], "Aluminum", 24)
    mb.tint((0.9, 0.1, 0.05))
    mb.box(-4.4, -1.18, 1.5, 3.0, 1.18, 1.62, "Paint")
    mb.tint((1, 1, 1))
    for x in (4.5, -1.0, -3.0):
        for s in (-1, 1):
            mb.tube([Vector((x, s * 1.0, 0.5)), Vector((x, s * 1.3, 0.5))], [0.5, 0.5], "Rubber", 14)
    return mb.build(coll, bevel=0.01)


# ---------------------------------------------------------------------------------------------- terminal
def terminal(coll, seed=1):
    R = rng(seed * 97 + 5)
    obs, lights = [], []
    st = MB("TermShell")
    # floor slab, plinth, terrazzo
    st.box(-2.0, -1.0, 0.0, TW + 2.0, TD + 1.0, FZ, "Terrazzo")
    # glazed facades: mullion grid, the airside fully glazed up to the eave curve
    for (y, sgn) in ((0.0, -1), (TD, 1)):
        ze = roof_z(y)
        st.box(0.0, y - 0.02, FZ, TW, y + 0.02, ze - 0.3, "Glass")
        x = 0.0
        while x <= TW + 0.01:
            st.box(x - 0.08, y - 0.18 * (1 if sgn < 0 else 0) - 0.02, FZ, x + 0.08, y + 0.18 * (1 if sgn > 0 else 0) + 0.02, ze - 0.3, "Aluminum")
            x += 3.0
        for z in (FZ + 3.2, FZ + 6.4, FZ + 9.4):
            st.box(0.0, y - 0.1, z, TW, y + 0.1, z + 0.12, "Aluminum")
    # end walls follow the roof curve
    ys = [-4.0 + (TD + 12.0) * i / 16 for i in range(17)]
    for x0, x1 in ((-0.4, 0.0), (TW, TW + 0.4)):
        poly = [(0.0, FZ)] + [(y, roof_z(y) - 0.2) for y in ys if 0.0 <= y <= TD] + [(TD, roof_z(TD) - 0.2), (TD, FZ)]
        pts_a = [Vector((x0, y, z)) for y, z in poly]
        pts_b = [Vector((x1, y, z)) for y, z in poly]
        st.face(pts_a[::-1], "PanelWhite")
        st.face(pts_b, "PanelWhite")
        for k in range(len(poly)):
            kk = (k + 1) % len(poly)
            st.face([pts_a[k], pts_a[kk], pts_b[kk], pts_b[k]], "PanelWhite")
    # landside entrances: revolving drums + door frames
    for xe in (30.0, 78.0, 126.0):
        st.cyl(xe, TD, 1.7, FZ, FZ + 3.0, "Glass", 24, top=False, bottom=False)
        st.cyl(xe, TD, 1.75, FZ + 3.0, FZ + 3.3, "Aluminum", 24)
        for k in range(4):
            a = k * math.pi / 2 + 0.4
            beam(st, Vector((xe, TD, FZ + 1.6)), Vector((xe + 1.6 * math.cos(a), TD + 1.6 * math.sin(a), FZ + 1.6)), 0.05, 2.9, "Glass")
    obs.append(st.build(coll, bevel=0.0))
    # wave roof: tilted panels; galvanised top, timber underside, white steel ribs
    rf = MB("TermRoof")
    xa, xb = -6.0, TW + 6.0
    for y0, y1 in zip(ys, ys[1:]):
        z0, z1 = roof_z(y0), roof_z(y1)
        top = [Vector((xa, y0, z0 + 0.45)), Vector((xb, y0, z0 + 0.45)), Vector((xb, y1, z1 + 0.45)), Vector((xa, y1, z1 + 0.45))]
        bot = [Vector((p.x, p.y, p.z - 0.45)) for p in top]
        rf.face(top, "Galv")
        rf.face(bot[::-1], "WoodMid")
        rf.face([bot[0], bot[1], top[1], top[0]], "Galv")
        rf.face([bot[2], bot[3], top[3], top[2]], "Galv")
        rf.face([bot[3], bot[0], top[0], top[3]], "Galv")
        rf.face([bot[1], bot[2], top[2], top[1]], "Galv")
    x = 0.0
    while x <= TW + 0.01:
        path = [Vector((x, y, roof_z(y) - 0.7)) for y in ys]
        rf.tube(path, [0.22] * len(path), "PanelWhite", 8)
        x += 12.0
    # timber battens under the roof for a slatted ceiling
    for y0 in ys[1:-1]:
        rf.box(xa + 2.0, y0 - 0.05, roof_z(y0) - 0.62, xb - 2.0, y0 + 0.05, roof_z(y0) - 0.45, "WoodMid")
    # tree columns
    for x in [12.0 + 24.0 * k for k in range(7)]:
        for y in (10.0, 30.0):
            zt = roof_z(y) - 0.7
            rf.cyl(x, y, 0.45, FZ, zt - 4.0, "PanelWhite", 16)
            for k in range(4):
                a = math.pi / 4 + k * math.pi / 2
                rf.tube([Vector((x, y, zt - 4.2)), Vector((x + 4.5 * math.cos(a), y + 4.5 * math.sin(a), roof_z(y + 4.5 * math.sin(a)) - 0.7))],
                        [0.3, 0.18], "PanelWhite", 10)
    # landside canopy columns at the curb
    for x in [6.0 + 12.0 * k for k in range(13)]:
        rf.cyl(x, TD + 6.5, 0.3, FZ, roof_z(TD + 6.5) - 0.45, "PanelWhite", 14)
    obs.append(rf.build(coll, bevel=0.0))
    # interior: check-in islands, boards, lounge seats, cafe, planters, stanchions
    it = MB("TermInterior")
    names = ["SKYFRONT", "PACIFICA", "MESA JET", "STORMCREST AIR", "SKYFRONT"]
    texts = []
    for i, xi in enumerate((24.0, 48.0, 72.0, 96.0, 120.0)):
        y0, y1 = 18.0, 33.0
        it.tint((0.15, 0.17, 0.2))
        it.box(xi - 1.0, y0, FZ, xi + 1.0, y1, FZ + 2.6, "PanelWhite")
        it.tint((1, 1, 1))
        it.box(xi - 0.9, y0 - 0.02, FZ + 2.6, xi + 0.9, y1 + 0.02, FZ + 3.6, "PanelWhite")
        for s in (-1, 1):
            texts.append(sign_text(coll, names[i], (xi + s * 0.93, (y0 + y1) / 2, FZ + 3.1), 0.55, "LightPanel", f"IslandSign{i}{s}",
                                   rot_z=s * math.pi / 2, extrude=0.01))
            for k in range(6):
                yy = y0 + 0.8 + k * 2.4
                xd = xi + s * 1.0
                it.tint((0.9, 0.9, 0.88))
                it.box(min(xd, xd + s * 1.6), yy, FZ, max(xd, xd + s * 1.6), yy + 1.6, FZ + 1.05, "Marble")
                it.box(min(xd + s * 1.3, xd + s * 1.7), yy - 0.02, FZ + 1.05, max(xd + s * 1.3, xd + s * 1.7), yy + 1.62, FZ + 1.12, "Marble")
                it.tint((1, 1, 1))
                it.box(min(xd + s * 0.4, xd + s * 0.45), yy + 0.5, FZ + 1.05, max(xd + s * 0.4, xd + s * 0.45), yy + 1.0, FZ + 1.45, "Screen")
                # scale + belt slot between desks
                it.box(min(xd, xd + s * 1.4), yy + 1.6, FZ, max(xd, xd + s * 1.4), yy + 2.4, FZ + 0.35, "Steel")
                it.box(min(xd, xd + s * 1.4), yy + 1.65, FZ + 0.35, max(xd, xd + s * 1.4), yy + 2.35, FZ + 0.38, "Rubber")
                # monitor above the desk
                it.box(min(xd + s * 0.02, xd + s * 0.07), yy + 0.3, FZ + 2.0, max(xd + s * 0.02, xd + s * 0.07), yy + 1.3, FZ + 2.55, "Screen")
            # queue stanchions in front of the desks
            for k in range(8):
                for row in (4.2, 5.6):
                    xs_ = xi + s * row
                    yy = y0 + 1.0 + k * 1.8
                    it.cyl(xs_, yy, 0.18, FZ, FZ + 0.03, "Chrome", 12)
                    it.cyl(xs_, yy, 0.03, FZ, FZ + 0.95, "Chrome", 8)
                    if k < 7:
                        it.tint((0.05, 0.15, 0.45))
                        it.box(xs_ - 0.01, yy, FZ + 0.85, xs_ + 0.01, yy + 1.8, FZ + 0.92, "Fabric")
                        it.tint((1, 1, 1))
        lights.append(((xi, (y0 + y1) / 2, FZ + 7.0), 900.0))
    # flight information boards hanging mid-hall, facing landside
    flights = [("SF 214", "DENVER", "16:40", "ON TIME"), ("PC 88", "PHOENIX", "16:55", "BOARDING"), ("MJ 301", "TULSA", "17:05", "ON TIME"),
               ("SA 12", "WICHITA", "17:20", "DELAYED"), ("SF 450", "DALLAS", "17:35", "ON TIME"), ("PC 140", "LOS ANGELES", "17:50", "ON TIME"),
               ("MJ 77", "OMAHA", "18:05", "CANCELLED"), ("SA 9", "AMARILLO", "18:15", "ON TIME"), ("SF 902", "MIAMI", "18:30", "ON TIME"),
               ("PC 61", "SEATTLE", "18:45", "GATE OPEN")]
    for bi, bx in enumerate((50.0, 106.0)):
        zb = FZ + 6.5
        it.box(bx - 7.5, 15.0, zb - 0.2, bx + 7.5, 15.4, zb + 5.0, "BlackGloss")
        for k in (-5.0, 5.0):
            it.box(bx + k - 0.02, 15.15, zb + 4.8, bx + k + 0.02, 15.25, roof_z(15.2) - 0.6, "Steel")
        texts.append(sign_text(coll, "DEPARTURES", (bx + 4.4, 15.42, zb + 4.4), 0.55, "LampWarm", f"BoardHead{bi}", rot_z=math.pi,
                               extrude=0.005))
        for r, f in enumerate(flights):
            zz = zb + 3.7 - r * 0.38
            mat = "NeonRed" if f[3] in ("DELAYED", "CANCELLED") else ("NeonGreen" if f[3] in ("BOARDING", "GATE OPEN") else "LampWarm")
            for col, xo, sz in ((0, 6.0, 0.26), (1, 2.6, 0.26), (2, -1.6, 0.26), (3, -4.8, 0.26)):
                texts.append(sign_text(coll, f[col], (bx + xo, 15.42, zz), sz, mat if col == 3 else "LampWarm", f"Board{bi}_{r}_{col}",
                                       rot_z=math.pi, extrude=0.004))
    # gate lounge seating rows along the airside glass
    for gi, gx in enumerate(GATES):
        for row in range(4):
            y = 3.0 + row * 2.0
            for k in range(3):
                x0 = gx - 10.0 + k * 7.0
                it.box(x0, y - 0.05, FZ + 0.38, x0 + 6.0, y + 0.05, FZ + 0.42, "Chrome")
                for j in range(9):
                    xs_ = x0 + 0.1 + j * 0.65
                    it.tint((0.08, 0.1, 0.14) if (j + row) % 5 else (0.6, 0.15, 0.1))
                    it.box(xs_, y - 0.25, FZ + 0.42, xs_ + 0.55, y + 0.25, FZ + 0.48, "Leather")
                    it.box(xs_, y + 0.22, FZ + 0.48, xs_ + 0.55, y + 0.3, FZ + 0.95, "Leather")
                    it.tint((1, 1, 1))
                for xl in (x0 + 0.3, x0 + 5.7):
                    it.box(xl - 0.04, y - 0.2, FZ, xl + 0.04, y + 0.2, FZ + 0.4, "Chrome")
        # gate podium + number
        it.tint((0.15, 0.17, 0.2))
        it.box(gx - 1.0, 0.6, FZ, gx + 1.0, 1.4, FZ + 1.05, "PanelWhite")
        it.tint((1, 1, 1))
        it.box(gx - 1.6, 0.9, FZ + 2.4, gx + 1.6, 1.0, FZ + 3.6, "BlackGloss")
        texts.append(sign_text(coll, f"GATE {gi + 1}", (gx, 1.02, FZ + 3.0), 0.5, "LampWarm", f"GateNo{gi}", rot_z=math.pi, extrude=0.005))
        lights.append(((gx, 6.0, FZ + 6.0), 700.0))
    # cafe kiosk + planters with palms
    cx, cy = 140.0, 12.0
    it.tint((0.12, 0.1, 0.08))
    it.cyl(cx, cy, 3.0, FZ, FZ + 1.1, "WoodDark", 24)
    it.tint((1, 1, 1))
    it.cyl(cx, cy, 3.15, FZ + 1.1, FZ + 1.17, "Marble", 24)
    it.cyl(cx, cy, 1.0, FZ, FZ + 3.2, "WoodDark", 16)
    it.cyl(cx, cy, 3.4, FZ + 3.2, FZ + 3.5, "BlackGloss", 24)
    texts.append(sign_text(coll, "COFFEE", (cx, cy - 3.42, FZ + 3.35), 0.3, "NeonYellow", "CafeSign", extrude=0.005))
    for k in range(5):
        a = k * 2 * math.pi / 5
        it.cyl(cx + 5.0 * math.cos(a), cy + 5.0 * math.sin(a), 0.4, FZ, FZ + 0.74, "Marble", 16)
        it.cyl(cx + 5.0 * math.cos(a), cy + 5.0 * math.sin(a), 0.05, FZ, FZ + 0.72, "Chrome", 8)
    lights.append(((cx, cy, FZ + 3.0), 250.0))
    planters = []
    for (px, py) in ((12.0, 22.0), (36.0, 22.0), (60.0, 22.0), (84.0, 22.0), (108.0, 22.0), (132.0, 22.0), (150.0, 30.0)):
        it.cyl(px, py, 1.2, FZ, FZ + 0.6, "Terrazzo", 24)
        it.cyl(px, py, 1.1, FZ + 0.55, FZ + 0.6, "Mulch", 24)
        planters.append((px, py))
    # luggage trolleys
    for k in range(10):
        x, y = 8.0 + R.uniform(0, 140), R.uniform(15.0, 37.0)
        if any(abs(x - xi) < 7.0 for xi in (24.0, 48.0, 72.0, 96.0, 120.0)) and y > 17.0:
            continue
        a = R.uniform(0, math.pi)
        beam(it, Vector((x, y, FZ + 0.25)), Vector((x + 1.0 * math.cos(a), y + 1.0 * math.sin(a), FZ + 0.25)), 0.6, 0.05, "Chrome")
        beam(it, Vector((x, y, FZ + 0.25)), Vector((x - 0.1 * math.cos(a), y - 0.1 * math.sin(a), FZ + 1.1)), 0.6, 0.04, "Chrome")
        it.tint(R.choice([(0.05, 0.05, 0.06), (0.45, 0.1, 0.1), (0.2, 0.3, 0.5)]))
        beam(it, Vector((x + 0.2 * math.cos(a), y + 0.2 * math.sin(a), FZ + 0.55)),
             Vector((x + 0.8 * math.cos(a), y + 0.8 * math.sin(a), FZ + 0.55)), 0.45, 0.55, "Vinyl")
        it.tint((1, 1, 1))
    # hall downlights
    for x in [12.0 + 24.0 * k for k in range(7)]:
        lights.append(((x, 20.0, FZ + 9.0), 800.0))
    obs.append(it.build(coll, bevel=0.0))
    for (px, py) in planters:
        p = palm.fan(f"TermPalm{px:.0f}", coll, seed=int(px) + 3, h=7.5)
        p.location = (px, py, FZ + 0.58)
        obs.append(p)
    obs += texts
    # facade lettering
    obs.append(sign_text(coll, "STORMCREST REGIONAL", (TW / 2, TD + 0.25, ZE + 1.0), 1.6, "SignWhite", "TermName", rot_z=math.pi, extrude=0.08))
    obs.append(sign_text(coll, "STORMCREST", (TW / 2, -0.25, ZE + 0.6), 2.2, "PanelWhite", "TermNameAir", extrude=0.08))
    obs.append(sign_text(coll, "DEPARTURES", (30.0, TD + 6.0, roof_z(TD + 6.5) - 0.8), 0.8, "LampWarm", "CurbSign", rot_z=math.pi, extrude=0.03))
    return obs, lights


def jet_bridge(mb, gx, door, z_t=4.6):
    """Rotunda off the facade + sloped telescopic tunnel to the door point (Vector at sill height)."""
    rx, ry = gx - 13.0, -4.5
    mb.tint((0.75, 0.76, 0.78))
    mb.box(rx - 1.4, ry, z_t - 0.2, rx + 1.4, 0.0, z_t + 2.7, "Galv")
    mb.box(rx - 1.42, ry + 0.4, z_t + 0.8, rx + 1.42, -0.2, z_t + 2.2, "Glass")
    mb.cyl(rx, ry, 2.1, z_t - 0.25, z_t + 2.75, "Galv", 20)
    mb.cyl(rx, ry, 0.6, 0.0, z_t - 0.25, "Galv", 16)
    a = Vector((rx, ry, z_t + 1.2))
    cab = door + Vector((-1.6, 0.0, 1.3))
    d = cab - a
    mid = a + d * 0.55
    beam(mb, a, a + d * 0.6, 2.9, 2.9, "Galv")
    beam(mb, a + d * 0.55, cab, 2.6, 2.6, "Galv")
    # glass strip along the tunnel
    side = Vector((-d.y, d.x, 0)).normalized()
    beam(mb, a + side * 1.46 + Vector((0, 0, 0.3)), a + d * 0.6 + side * 1.46 + Vector((0, 0, 0.3)), 0.02, 0.9, "Glass")
    # cab head + canopy
    mb.box(cab.x - 1.8, cab.y - 1.6, cab.z - 1.4, cab.x + 1.4, cab.y + 1.6, cab.z + 1.4, "Galv")
    mb.tint((0.1, 0.1, 0.1))
    mb.box(cab.x + 1.4, cab.y - 1.3, cab.z - 1.3, cab.x + 1.7, cab.y + 1.3, cab.z + 1.3, "Rubber")
    mb.tint((1, 1, 1))
    # drive column with wheels
    for s in (-1, 1):
        p = mid + side * s * 0.9
        mb.cyl(p.x, p.y, 0.2, 0.6, p.z - 1.3, "Steel", 10)
        mb.tube([Vector((p.x - 0.35, p.y, 0.45)), Vector((p.x + 0.35, p.y, 0.45))], [0.45, 0.45], "Rubber", 14)
    beam(mb, mid - side * 1.1 + Vector((0, 0, -1.4)), mid + side * 1.1 + Vector((0, 0, -1.4)), 0.4, 0.4, "Steel")
    # gate number on the bridge
    return cab


def tower(coll, x, y, H=46.0):
    mb = MB("Tower")
    mb.tint((0.92, 0.92, 0.9))
    mb.cyl(x, y, 3.0, 0.0, H, "Concrete", 24)
    for k in range(int(H / 4.0)):
        mb.box(x - 0.4, y - 3.05, 3.0 + k * 4.0, x + 0.4, y - 2.98, 4.2 + k * 4.0, "Glass")
    mb.cyl(x, y, 4.8, H - 1.0, H, "PanelWhite", 24)
    # flared cab: inclined glass ring
    n = 10
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        p = [Vector((x + 4.6 * math.cos(a0), y + 4.6 * math.sin(a0), H)), Vector((x + 4.6 * math.cos(a1), y + 4.6 * math.sin(a1), H)),
             Vector((x + 5.6 * math.cos(a1), y + 5.6 * math.sin(a1), H + 4.2)), Vector((x + 5.6 * math.cos(a0), y + 5.6 * math.sin(a0), H + 4.2))]
        mb.face(p, "Glass")
        beam(mb, p[0], p[3], 0.18, 0.18, "FrameBlack")
    poly = [(x + 5.9 * math.cos(2 * math.pi * k / n), y + 5.9 * math.sin(2 * math.pi * k / n)) for k in range(n)]
    mb.prism(poly, H + 4.2, H + 5.0, "PanelWhite")
    mb.cyl(x, y, 3.0, H + 5.0, H + 6.0, "PanelWhite", 16)
    # interior consoles visible through the glass
    mb.cyl(x, y, 3.8, H, H + 1.0, "FrameBlack", 20, top=True)
    for k in range(n):
        a = 2 * math.pi * (k + 0.5) / n
        mb.box(x + 3.6 * math.cos(a) - 0.3, y + 3.6 * math.sin(a) - 0.3, H + 1.0, x + 3.6 * math.cos(a) + 0.3, y + 3.6 * math.sin(a) + 0.3,
               H + 1.5, "Screen")
    mb.cyl(x, y, 0.1, H + 6.0, H + 12.0, "Steel", 8)
    mb.box(x - 2.0, y - 0.3, H + 7.0, x + 2.0, y + 0.3, H + 7.6, "PanelWhite")
    mb.cyl(x, y, 0.2, H + 12.0, H + 12.4, "WarnRed", 10)
    # base building
    mb.box(x - 12.0, y - 6.0, 0.0, x + 8.0, y + 6.0, 6.0, "PanelWhite")
    mb.box(x - 11.9, y - 6.02, 1.0, x + 7.9, y - 5.98, 5.0, "Glass")
    ob = mb.build(coll, bevel=0.0)
    lights = [((x, y, H + 2.5), 300.0), ((x, y, H + 12.8), 25.0, "WarnRed")]
    return [ob], lights


def hangar(coll, x0, y0, W=84.0, D=64.0, H=22.0, R=None):
    """Arched steel hangar spanning x, door on the -y side partly open."""
    mb = MB("Hangar")
    n = 18
    arc = [(x0 + W * i / n, 9.0 + (H - 9.0) * math.sin(math.pi * i / n)) for i in range(n + 1)]
    for (xa, za), (xb, zb) in zip(arc, arc[1:]):
        mb.face([Vector((xa, y0, za)), Vector((xb, y0, zb)), Vector((xb, y0 + D, zb)), Vector((xa, y0 + D, za))][::-1], "Galv")
        mb.face([Vector((xa, y0, za - 0.4)), Vector((xb, y0, zb - 0.4)), Vector((xb, y0 + D, zb - 0.4)), Vector((xa, y0 + D, za - 0.4))],
                "PanelWhite")
    poly = [(x0, 0.0)] + [(x, z) for x, z in arc] + [(x0 + W, 0.0)]
    pts = [Vector((x, y0 + D, z)) for x, z in poly]
    mb.face(pts[::-1], "Galv")
    mb.face([Vector((p.x, p.y - 0.3, p.z)) for p in pts], "PanelWhite")
    for (xa, za), (xb, zb) in zip(arc, arc[1:]):
        if za <= 15.0 and zb <= 15.0:
            continue
        mb.face([Vector((xa, y0, 15.0)), Vector((xb, y0, 15.0)), Vector((xb, y0, max(15.0, zb))), Vector((xa, y0, max(15.0, za)))], "Galv")
    mb.box(x0 - 0.3, y0, 0.0, x0, y0 + D, 9.0, "Galv")
    mb.box(x0 + W, y0, 0.0, x0 + W + 0.3, y0 + D, 9.0, "Galv")
    mb.box(x0, y0, 0.0, x0 + W, y0 + D, 0.12, "Concrete")
    # door leaves stacked at both sides (open middle)
    for k in range(4):
        mb.tint((0.85, 0.86, 0.88))
        mb.box(x0 + k * 0.6, y0 - 1.0 - k * 0.6, 0.0, x0 + 12.0 + k * 0.6, y0 - 0.7 - k * 0.6, 15.0, "Galv")
        mb.box(x0 + W - 12.0 - k * 0.6, y0 - 1.0 - k * 0.6, 0.0, x0 + W - k * 0.6, y0 - 0.7 - k * 0.6, 15.0, "Galv")
    mb.tint((1, 1, 1))
    mb.box(x0, y0 - 0.5, 14.6, x0 + W, y0 + 0.3, 15.4, "Steel")
    # arch ribs inside
    for k in range(9):
        y = y0 + 4.0 + k * (D - 8.0) / 8
        path = [Vector((x, y, z - 0.9)) for x, z in arc]
        mb.tube(path, [0.25] * len(path), "Paint", 6)
    # work stands
    for s in (-1, 1):
        cx = x0 + W / 2 + s * 9.0
        mb.tint((0.95, 0.75, 0.1))
        mb.box(cx - 1.5, y0 + 18.0, 2.8, cx + 1.5, y0 + 32.0, 3.0, "Paint")
        for (dx, dy) in ((-1.4, 18.2), (1.4, 18.2), (-1.4, 31.8), (1.4, 31.8)):
            mb.box(cx + dx - 0.05, y0 + dy - 0.05, 0.0, cx + dx + 0.05, y0 + dy + 0.05, 4.0, "Paint")
        mb.box(cx - 1.5, y0 + 18.0, 3.9, cx + 1.5, y0 + 18.05, 4.0, "Paint")
        mb.tint((1, 1, 1))
    # tool carts and drums
    R = R or rng(3)
    for k in range(10):
        x, y = x0 + 6.0 + R.uniform(0, W - 12.0), y0 + D - 6.0 + R.uniform(-2, 3)
        mb.tint(R.choice([(0.6, 0.08, 0.06), (0.1, 0.25, 0.55), (0.2, 0.2, 0.22)]))
        mb.box(x, y, 0.12, x + 1.2, y + 0.6, 1.1, "Paint")
        mb.tint((1, 1, 1))
    ob = mb.build(coll, bevel=0.0)
    lights = []
    for i in range(3):
        for j in range(3):
            lights.append(((x0 + W * (i + 1) / 4, y0 + D * (j + 1) / 4, H - 3.0), 1800.0))
    t = sign_text(coll, "STORMCREST AERO SERVICES", (x0 + W / 2, y0 - 0.55, 17.5), 2.0, "SignWhite", "HangarSign", extrude=0.06)
    return [ob, t], lights


def airfield(coll, x0, x1):
    """Apron, taxiway and runway (with markings and edge lights) south of the terminal."""
    mb = MB("Airfield")
    mb.box(x0, -80.0, -0.1, x1, 0.0, 0.02, "Concrete")
    mb.box(x0, -110.0, -0.1, x1, -80.0, 0.0, "Asphalt")
    mb.box(x0, -400.0, -0.12, x1, -110.0, -0.02, "Lawn")
    RY0, RY1 = -240.0, -195.0
    mb.box(x0, RY0, -0.1, x1, RY1, 0.0, "Asphalt")
    # connectors runway <-> taxiway
    for xc in (-150.0, 220.0, 600.0):
        mb.box(xc - 12.0, RY1 - 0.05, -0.1, xc + 12.0, -110.0, 0.0, "Asphalt")
    # markings
    mb.tint((0.95, 0.95, 0.93))
    yc = (RY0 + RY1) / 2
    x = x0 + 80.0
    while x < x1 - 80.0:
        mb.box(x, yc - 0.45, 0.0, x + 30.0, yc + 0.45, 0.006, "Paint")
        x += 50.0
    for s in (RY0 + 1.0, RY1 - 1.9):
        mb.box(x0 + 20.0, s, 0.0, x1 - 20.0, s + 0.9, 0.006, "Paint")
    for xt in (x0 + 30.0, x1 - 60.0):
        for k in range(12):
            yy = RY0 + 3.5 + k * 3.25
            if abs(yy + 1.0 - yc) < 2.0:
                continue
            mb.box(xt, yy, 0.0, xt + 30.0, yy + 1.8, 0.006, "Paint")
    for xz in (x0 + 180.0, x0 + 330.0, x1 - 210.0, x1 - 360.0):
        for s in (-1, 1):
            mb.box(xz, yc + s * 9.0 - 1.0, 0.0, xz + 22.5, yc + s * 9.0 + 1.0, 0.006, "Paint")
    mb.tint((0.95, 0.75, 0.05))
    mb.box(x0, -95.4, 0.0, x1, -94.6, 0.006, "Paint")
    for gx in GATES:
        mb.box(gx - 0.2, -94.6, 0.02, gx + 0.2, -4.0, 0.026, "Paint")
        mb.box(gx - 3.0, -6.0, 0.02, gx + 3.0, -5.6, 0.026, "Paint")
    for xc in (-150.0, 220.0, 600.0):
        mb.box(xc - 0.2, RY1, 0.0, xc + 0.2, -95.0, 0.006, "Paint")
    # apron safety lines
    mb.tint((0.85, 0.1, 0.05))
    mb.box(x0, -62.0, 0.02, x1, -61.7, 0.026, "Paint")
    mb.tint((1, 1, 1))
    # edge lights
    for x in range(int(x0) + 10, int(x1) - 10, 60):
        for y in (RY0 - 1.5, RY1 + 1.5):
            mb.cyl(x, y, 0.12, 0.0, 0.35, "Steel", 8)
            mb.cyl(x, y, 0.1, 0.35, 0.45, "LampWarm", 8)
        for y in (-111.0, -79.0):
            mb.cyl(x + 30.0, y, 0.1, 0.0, 0.3, "Steel", 8)
            mb.cyl(x + 30.0, y, 0.08, 0.3, 0.38, "NeonBlue", 8)
    # taxi signs
    for xs_ in (-140.0, 230.0, 610.0):
        mb.box(xs_ + 15.0, -113.0, 0.0, xs_ + 19.0, -112.6, 1.2, "BlackGloss")
        mb.box(xs_ + 15.2, -113.02, 0.3, xs_ + 18.8, -112.99, 1.0, "NeonYellow")
    return mb.build(coll, bevel=0.0)


def build(coll, seed=1):
    obs, lights = [], []
    tobs, tl = terminal(coll, seed)
    obs += tobs
    lights += tl
    obs.append(airfield(coll, -700.0, 1100.0))
    # parked aircraft at the gates, nose toward the terminal, jet bridges + service vehicles
    br = MB("Bridges")
    gsv = MB("GroundSupport")
    planes = []
    for gi, gx in enumerate(GATES):
        pl = airliner(coll, f"Plane{gi}", livery=gi)
        place(pl[0], gx, YP, 0.0, 90)        # local +x (nose) -> world +y
        planes.append(pl[0])
        obs += pl
        door = Vector((gx - 1.95, YP + 13.0, 2.65))
        jet_bridge(br, gx, door)
        tug(gsv, gx + 9.0, YP + 4.0, math.pi / 2 + 0.3)
        # chocks, cones
        for (dx, dy) in ((0.0, 16.4), (3.0, -1.0), (-3.0, -1.0)):
            gsv.tint((0.95, 0.45, 0.05))
            gsv.cyl(gx + dx, YP + dy, 0.18, 0.0, 0.05, "Paint", 8)
            gsv.tube([Vector((gx + dx, YP + dy, 0.05)), Vector((gx + dx, YP + dy, 0.75))], [0.16, 0.03], "Paint", 10)
            gsv.tint((1, 1, 1))
    obs.append(br.build(coll, bevel=0.0))
    obs.append(gsv.build(coll, bevel=0.0))
    ft = fuel_truck(coll, "FuelTruck")
    place(ft, GATES[1] + 12.0, YP - 6.0, 0.0, 200)
    obs.append(ft)
    # taxiing aircraft on the taxiway and one lining up on the runway
    tx = airliner(coll, "PlaneTaxi", livery=3)
    place(tx[0], 360.0, -95.0, 0.0, 180)
    obs += tx
    ry = airliner(coll, "PlaneRunway", livery=1)
    place(ry[0], 760.0, -217.5, 0.0, 180)
    obs += ry
    tobs, tl = tower(coll, TW + 48.0, -18.0)
    obs += tobs
    lights += tl
    hobs, hl = hangar(coll, TW + 90.0, -70.0)
    obs += hobs
    lights += hl
    hp = airliner(coll, "PlaneHangar", livery=2, scale=0.82)
    place(hp[0], TW + 90.0 + 42.0, -70.0 + 30.0, 0.12, -90)
    obs += hp
    info = dict(TW=TW, TD=TD, gates=GATES, yp=YP, tower=(TW + 48.0, -18.0, 46.0), hangar=(TW + 90.0, -70.0, 84.0, 64.0),
                taxi=(360.0, -95.0), runway=(760.0, -217.5))
    return obs, lights, info
