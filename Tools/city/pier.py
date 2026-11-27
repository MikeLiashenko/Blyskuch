"""Fishing pier: timber deck on braced piles running out to sea (-y), rails, globe lamps, benches, fish-cleaning
sinks, an entrance arch with a sign, and a wide end platform with a cafe and a bait shop.

Local frame: the pier starts at (0, 0) on the promenade and runs toward -y; deck top at ZD, sea level at ZW.
"""
import math

from mathutils import Vector

from block import sign_text
from kit import MB, rng

ZD = 5.2


def _bench(mb, x, y, rot, z0=ZD):
    c, s = math.cos(rot), math.sin(rot)

    def P(u, v, z):
        return (x + u * c - v * s, y + u * s + v * c, z)

    zb_ = z0
    for (u0, u1, v0, v1, z0, z1, m) in ((-0.9, 0.9, -0.22, 0.22, 0.42, 0.46, "WoodMid"), (-0.9, 0.9, 0.18, 0.22, 0.46, 0.85, "WoodMid"),
                                        (-0.85, -0.8, -0.2, 0.2, 0.0, 0.42, "Iron"), (0.8, 0.85, -0.2, 0.2, 0.0, 0.42, "Iron")):
        pts = [P(u0, v0, 0), P(u1, v0, 0), P(u1, v1, 0), P(u0, v1, 0)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        mb.box(min(xs), min(ys), zb_ + z0, max(xs), max(ys), zb_ + z1, m)


def _lamp(mb, x, y, lights, ZD=ZD):
    mb.cyl(x, y, 0.09, ZD, ZD + 0.25, "Iron", 12)
    mb.cyl(x, y, 0.045, ZD + 0.25, ZD + 3.6, "Iron", 10)
    mb.cyl(x, y, 0.08, ZD + 3.6, ZD + 3.7, "Iron", 12)
    for k in range(8):
        a0, a1 = 2 * math.pi * k / 8, 2 * math.pi * (k + 1) / 8
        for j in range(4):
            t0, t1 = math.pi * j / 4, math.pi * (j + 1) / 4
            r = 0.22
            p = [(x + r * math.sin(t) * math.cos(a), y + r * math.sin(t) * math.sin(a), ZD + 3.92 - r * math.cos(t))
                 for (t, a) in ((t0, a0), (t0, a1), (t1, a1), (t1, a0))]
            mb.face(p, "LampWarm")
    lights.append(((x, y, ZD + 3.92), 90.0, None))


def shack(coll, name, W, D, H, col, text, neon, R):
    """Small timber-and-stucco shack with a shed roof, service window, awning and a sign. Front faces -y."""
    mb = MB(name)
    mb.tint(col)
    T = 0.15
    mb.box(0, D - T, 0, W, D, H, "Siding")
    mb.box(0, 0, 0, T, D, H, "Siding")
    mb.box(W - T, 0, 0, W, D, H, "Siding")
    # front: door, service window
    dx0, dx1 = 0.6, 1.5
    wx0, wx1 = W * 0.45, W - 0.6
    mb.box(T, 0, 0, dx0, T, H, "Siding")
    mb.box(dx1, 0, 0, wx0, T, H, "Siding")
    mb.box(wx1, 0, 0, W - T, T, H, "Siding")
    mb.box(dx0, 0, 2.2, dx1, T, H, "Siding")
    mb.box(wx0, 0, 0, wx1, T, 1.05, "Siding")
    mb.box(wx0, 0, 2.3, wx1, T, H, "Siding")
    mb.tint((1, 1, 1))
    mb.box(dx0, 0.05, 0, dx1, 0.09, 2.2, "WoodDark")
    mb.box(wx0 - 0.05, -0.25, 1.0, wx1 + 0.05, 0.15, 1.08, "WoodMid")
    mb.box(0, 0, 0, W, D, 0.06, "WoodFloor")
    # counter + shelves inside
    mb.box(wx0, 0.3, 0, wx1, 0.9, 0.95, "Cabinet")
    mb.box(wx0 - 0.02, 0.28, 0.95, wx1 + 0.02, 0.92, 1.0, "Granite")
    for z in (1.2, 1.6, 2.0):
        mb.box(T, D - T - 0.35, z, W - T, D - T, z + 0.03, "WoodMid")
        x = T + 0.15
        while x < W - T - 0.2:
            mb.tint(R.choice([(0.85, 0.2, 0.15), (0.95, 0.8, 0.2), (0.2, 0.4, 0.8), (0.9, 0.9, 0.85), (0.2, 0.6, 0.3)]))
            mb.box(x, D - T - 0.3, z + 0.03, x + 0.18, D - T - 0.08, z + 0.03 + R.uniform(0.12, 0.3), "Paint")
            mb.tint((1, 1, 1))
            x += 0.22
    # shed roof with overhang, awning stripes over the window
    zr0, zr1 = H, H + 0.6
    mb.face([(-0.4, -0.6, zr0), (W + 0.4, -0.6, zr0), (W + 0.4, D + 0.4, zr1), (-0.4, D + 0.4, zr1)], "Galv")
    mb.face([(-0.4, -0.6, zr0 - 0.05), (-0.4, D + 0.4, zr1 - 0.05), (W + 0.4, D + 0.4, zr1 - 0.05), (W + 0.4, -0.6, zr0 - 0.05)], "Paint")
    n = int((wx1 - wx0) / 0.35)
    for k in range(n):
        x0 = wx0 + k * (wx1 - wx0) / n
        mb.tint(col if k % 2 else (0.97, 0.96, 0.92))
        mb.face([(x0, 0.0, 2.6), (x0 + (wx1 - wx0) / n, 0.0, 2.6), (x0 + (wx1 - wx0) / n, -1.0, 2.25), (x0, -1.0, 2.25)], "Canvas")
    mb.tint((1, 1, 1))
    mb.box(W * 0.1, -0.12, H + 0.05, W * 0.9, -0.04, H + 0.75, "TrimWhite")
    ob = mb.build(coll, bevel=0.006)
    sg = sign_text(coll, text, (W / 2, -0.13, H + 0.4), 0.42, neon, name + "Sign", extrude=0.02)
    return [ob, sg]


def build(coll, L=260.0, seed=1, z_beach=None):
    """L: length from the promenade end to the end platform. z_beach(y) -> ground height under the pier."""
    R = rng(seed * 313 + 9)
    obs, lights = [], []
    W = 8.0
    hw = W / 2
    zb = z_beach or (lambda y: -0.6)
    deck = MB("PierDeck")
    piles = MB("PierPiles")
    # deck: planks across, stringers
    RAMP, Z0 = 32.0, 0.75

    def zd(y):
        return ZD if y < -RAMP else Z0 + (ZD - Z0) * (-y / RAMP)

    y = 0.0
    while y > -L:
        deck.tint((R.uniform(0.85, 1.05),) * 3)
        z = zd(y - 0.075)
        deck.box(-hw, y - 0.14, z - 0.06, hw, y - 0.01, z, "WoodMid")
        y -= 0.15
    deck.tint((1, 1, 1))
    for x in (-hw + 0.2, -1.4, 1.4, hw - 0.2):
        deck.box(x - 0.1, -L, ZD - 0.45, x + 0.1, -RAMP, ZD - 0.06, "WoodDark")
        deck.tube([Vector((x, 0.0, Z0 - 0.25)), Vector((x, -RAMP, ZD - 0.25))], [0.12, 0.12], "WoodDark", 4, cap=False)
    # end platform
    EW, ED = 30.0, 26.0
    ye = -L
    y = ye
    while y > ye - ED:
        deck.tint((R.uniform(0.85, 1.05),) * 3)
        deck.box(-EW / 2, y - 0.14, ZD - 0.06, EW / 2, y - 0.01, ZD, "WoodMid")
        y -= 0.15
    deck.tint((1, 1, 1))
    # piles every 6 m with cross bracing
    def bent(yb, xs):
        g = zb(yb)
        zt = zd(yb)
        if zt - g < 1.2:
            return
        for x in xs:
            piles.cyl(x, yb, 0.22, g - 1.5, zt - 0.45, "WoodDark", 10)
            piles.box(x - 0.24, yb - 0.24, zt - 0.7, x + 0.24, yb + 0.24, zt - 0.45, "WoodDark")
        piles.box(xs[0] - 0.3, yb - 0.12, zt - 0.75, xs[-1] + 0.3, yb + 0.12, zt - 0.45, "WoodDark")
        if zt - g < 2.5:
            return
        for xa, xb in zip(xs, xs[1:]):
            for (p, q) in (((xa, g + 0.4), (xb, zt - 1.0)), ((xb, g + 0.4), (xa, zt - 1.0))):
                a, b = Vector((p[0], yb + 0.25, p[1])), Vector((q[0], yb + 0.25, q[1]))
                piles.tube([a, b], [0.07, 0.07], "WoodDark", 6, cap=False)
    y = -3.0
    while y > -L:
        bent(y, [-hw + 0.3, 0.0, hw - 0.3])
        y -= 6.0
    for yy in range(int(ye - 2), int(ye - ED), -6):
        bent(float(yy), [-EW / 2 + 0.5 + k * (EW - 1.0) / 4 for k in range(5)])
    # rails: posts + two rails, lamps, benches
    rail = MB("PierRail")
    lmp = MB("PierLamps")

    def rail_run(a, b):
        L_ = (b - a).length
        n = max(1, int(L_ / 2.4))
        for k in range(n + 1):
            p = a + (b - a) * (k / n)
            z = zd(p.y)
            rail.box(p.x - 0.07, p.y - 0.07, z, p.x + 0.07, p.y + 0.07, z + 1.1, "TrimWhite")
        for k in range(int(L_ / 0.4)):
            p = a + (b - a) * (k * 0.4 / L_)
            z = zd(p.y)
            rail.box(p.x - 0.015, p.y - 0.015, z + 0.08, p.x + 0.015, p.y + 0.015, z + 0.55, "TrimWhite")
        # rails follow the slope: split at the ramp top
        cuts = [a, b]
        if (a.y + RAMP) * (b.y + RAMP) < 0:
            t = (-RAMP - a.y) / (b.y - a.y)
            cuts = [a, a + (b - a) * t, b]
        for p0, p1 in zip(cuts, cuts[1:]):
            for dz, r in ((0.585, 0.035), (1.085, 0.045), (0.075, 0.025)):
                rail.tube([Vector((p0.x, p0.y, zd(p0.y) + dz)), Vector((p1.x, p1.y, zd(p1.y) + dz))], [r, r], "TrimWhite", 6)

    for s in (-1, 1):
        rail_run(Vector((s * (hw - 0.1), -0.5, 0)), Vector((s * (hw - 0.1), ye, 0)))
        rail_run(Vector((s * (hw - 0.1), ye, 0)), Vector((s * (EW / 2 - 0.1), ye, 0)))
        rail_run(Vector((s * (EW / 2 - 0.1), ye, 0)), Vector((s * (EW / 2 - 0.1), ye - ED + 0.1, 0)))
    rail_run(Vector((-EW / 2 + 0.1, ye - ED + 0.1, 0)), Vector((EW / 2 - 0.1, ye - ED + 0.1, 0)))
    y = -9.0
    k = 0
    while y > ye + 3:
        for s in (-1, 1):
            if k % 2 == 0:
                _lamp(lmp, s * (hw - 0.1), y, lights, zd(y))
            elif y < -RAMP:
                _bench(lmp, s * (hw - 0.75), y, 0.0 if s > 0 else math.pi)
                # fish-cleaning sink on a post
            if k % 2 and y < -RAMP:
                lmp.box(s * (hw - 0.6) - 0.35, y + 2.0, ZD + 0.85, s * (hw - 0.6) + 0.35, y + 2.6, ZD + 0.95, "Steel")
                lmp.box(s * (hw - 0.6) - 0.05, y + 2.25, ZD, s * (hw - 0.6) + 0.05, y + 2.35, ZD + 0.85, "Steel")
        k += 1
        y -= 9.0
    for (x, yy) in ((-EW / 2 + 0.2, ye - 2), (EW / 2 - 0.2, ye - 2), (-EW / 2 + 0.2, ye - ED + 0.5), (EW / 2 - 0.2, ye - ED + 0.5)):
        _lamp(lmp, x, yy, lights)
    # entrance arch with the sign
    arch = MB("PierArch")
    for s in (-1, 1):
        arch.tint((0.95, 0.93, 0.88))
        arch.box(s * hw - 0.35, -0.6, Z0, s * hw + 0.35, 0.1, Z0 + 5.2, "DecoStucco")
        arch.tint((0.1, 0.48, 0.75))
        for kk in range(3):
            arch.box(s * hw - 0.37, -0.62, Z0 + 3.6 + kk * 0.3, s * hw + 0.37, 0.12, Z0 + 3.72 + kk * 0.3, "Paint")
    arch.tint((0.95, 0.93, 0.88))
    arch.box(-hw - 0.4, -0.55, Z0 + 5.2, hw + 0.4, 0.05, Z0 + 6.4, "DecoStucco")
    arch.tint((0.1, 0.48, 0.75))
    arch.box(-hw - 0.45, -0.6, Z0 + 6.4, hw + 0.45, 0.1, Z0 + 6.6, "Paint")
    arch.tint((1, 1, 1))
    obs.append(arch.build(coll, bevel=0.01))
    obs.append(sign_text(coll, "SUNSET PIER", (0.0, -0.57, Z0 + 5.8), 0.75, "NeonBlue", "PierSign", extrude=0.03))
    obs.append(sign_text(coll, "SUNSET PIER", (0.0, 0.07, Z0 + 5.8), 0.75, "NeonBlue", "PierSignB", rot_z=math.pi, extrude=0.03))
    lights.append(((0.0, -1.3, Z0 + 5.8), 60.0, "NeonBlue"))
    # end platform buildings
    for o in shack(coll, "PierCafe", 9.0, 6.0, 3.2, (0.95, 0.55, 0.45), "CAFE", "NeonPink", R):
        o.location = (-EW / 2 + 2.0, ye - ED + 8.0, ZD)
        obs.append(o)
    for o in shack(coll, "BaitShop", 6.0, 5.0, 3.0, (0.35, 0.65, 0.75), "BAIT & TACKLE", "NeonYellow", R):
        o.location = (EW / 2 - 8.0, ye - ED + 7.0, ZD)
        obs.append(o)
    lights.append(((-EW / 2 + 6.5, ye - ED + 6.5, ZD + 3.0), 50.0, "NeonPink"))
    lights.append(((EW / 2 - 5.0, ye - ED + 5.5, ZD + 3.0), 40.0, "NeonYellow"))
    # benches facing the sea on the end platform
    for x in (-8.0, -3.0, 3.0, 8.0):
        _bench(lmp, x, ye - ED + 1.5, math.pi)
    obs += [deck.build(coll, recalc=False), piles.build(coll), rail.build(coll), lmp.build(coll, bevel=0.003)]
    return obs, lights, dict(W=W, L=L, end=(EW, ED), ZD=ZD)
