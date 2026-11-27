"""Furniture and fixtures, modelled from primitives with bevels (soft edges catch light).
Every piece is built around its own origin (floor centre), front facing -Y, and placed with kit.place.
"""
import math

import bpy
from mathutils import Matrix, Vector

from kit import MB, place, rng


def light(coll, parent, pos, watts, color=(1.0, 0.78, 0.55), radius=0.05, name="L"):
    ld = bpy.data.lights.new(name, "POINT")
    ld.energy = watts
    ld.color = color
    ld.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, ld)
    ob.visible_camera = False          # the fixture mesh is what you see, not the light sphere
    ob.visible_transmission = False
    coll.objects.link(ob)
    ob.parent = parent
    ob.location = pos
    return ob


def legs(mb, w, d, h, s, mat, inset=0.04, z0=0.0, round_=False):
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (w * 0.5 - inset - s * 0.5), sy * (d * 0.5 - inset - s * 0.5)
            if round_:
                mb.cyl(x, y, s * 0.5, z0, z0 + h, mat, 10)
            else:
                mb.box(x - s * 0.5, y - s * 0.5, z0, x + s * 0.5, y + s * 0.5, z0 + h, mat)


def tilted(mb, cx, cy, cz, hx, hy, hz, tilt_x, mat, yaw=0.0):
    M = Matrix.Translation((cx, cy, cz)) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(tilt_x, 4, "X")
    mb.obox(M, hx, hy, hz, mat)


# --------------------------------------------------------------------------------- living
def sofa(coll, name, w=2.3, d=0.95, mat="Fabric", tint=(1, 1, 1), pillows=("Linen", "Rug")):
    mb = MB(name)
    mb.tint(tint)
    legs(mb, w, d, 0.1, 0.05, "WoodDark")
    mb.box(-w / 2, -d / 2, 0.1, w / 2, d / 2, 0.4, mat)
    for s in (-1, 1):
        x0 = s * w / 2
        mb.box(min(x0, x0 - s * 0.2), -d / 2, 0.1, max(x0, x0 - s * 0.2), d / 2, 0.64, mat)
    mb.box(-w / 2 + 0.2, d / 2 - 0.2, 0.4, w / 2 - 0.2, d / 2, 0.82, mat)
    n = 3 if w > 1.6 else (2 if w > 1.1 else 1)
    cw = (w - 0.4) / n
    for i in range(n):
        x0 = -w / 2 + 0.2 + i * cw
        mb.box(x0 + 0.005, -d / 2 + 0.02, 0.4, x0 + cw - 0.005, d / 2 - 0.2, 0.55, mat)
        tilted(mb, x0 + cw / 2, d / 2 - 0.3, 0.7, cw / 2 - 0.01, 0.09, 0.2, math.radians(-12), mat)
    ob = mb.build(coll, bevel=0.035, segments=4)
    if pillows:
        pm = MB(name + "_Pillows")
        for k, (x, m) in enumerate(((-w / 2 + 0.38, pillows[0]), (w / 2 - 0.38, pillows[1]))):
            M = Matrix.Translation((x, d / 2 - 0.36, 0.72)) @ Matrix.Rotation(math.radians(-18), 4, "X") @ Matrix.Rotation(math.radians(8 * (1 - 2 * k)), 4, "Y")
            pm.obox(M, 0.2, 0.06, 0.2, m)
        po = pm.build(coll, bevel=0.05, segments=5)
        po.parent = ob
    return ob


def armchair(coll, name, mat="Leather"):
    mb = MB(name)
    legs(mb, 0.82, 0.85, 0.12, 0.045, "WoodDark", round_=True)
    mb.box(-0.41, -0.42, 0.12, 0.41, 0.42, 0.42, mat)
    for s in (-1, 1):
        mb.box(s * 0.41 - (0.15 if s > 0 else 0), -0.42, 0.12, s * 0.41 + (0 if s > 0 else 0.15), 0.42, 0.66, mat)
    tilted(mb, 0, 0.33, 0.68, 0.27, 0.09, 0.3, math.radians(-10), mat)
    mb.box(-0.26, -0.4, 0.42, 0.26, 0.24, 0.55, mat)
    return mb.build(coll, bevel=0.03, segments=4)


def coffee_table(coll, name, w=1.25, d=0.65):
    mb = MB(name)
    mb.box(-w / 2, -d / 2, 0.36, w / 2, d / 2, 0.42, "WoodMid")
    legs(mb, w, d, 0.36, 0.06, "WoodMid", inset=0.06)
    mb.box(-w / 2 + 0.08, -d / 2 + 0.08, 0.1, w / 2 - 0.08, d / 2 - 0.08, 0.125, "WoodMid")
    # a few books and a bowl
    mb.tint((0.6, 0.15, 0.1))
    mb.box(-0.4, -0.1, 0.42, -0.12, 0.12, 0.45, "Canvas")
    mb.tint((0.15, 0.25, 0.4))
    mb.box(-0.38, -0.08, 0.45, -0.14, 0.1, 0.475, "Canvas")
    mb.tint((1, 1, 1))
    mb.cyl(0.25, 0.0, 0.14, 0.42, 0.5, "Ceramic", 20)
    return mb.build(coll, bevel=0.006, segments=2)


def rug(coll, name, w, d, tint=(1, 1, 1)):
    mb = MB(name)
    mb.tint((tint[0] * 0.5, tint[1] * 0.5, tint[2] * 0.6))
    mb.box(-w / 2, -d / 2, 0.0, w / 2, d / 2, 0.01, "Rug")
    mb.tint(tint)
    mb.box(-w / 2 + 0.15, -d / 2 + 0.15, 0.0, w / 2 - 0.15, d / 2 - 0.15, 0.013, "Rug")
    mb.tint((tint[0] * 1.4, tint[1] * 1.3, tint[2] * 1.1))
    mb.box(-w / 2 + 0.45, -d / 2 + 0.45, 0.0, w / 2 - 0.45, d / 2 - 0.45, 0.0145, "Rug")
    return mb.build(coll, bevel=0.004)


def floor_lamp(coll, name):
    mb = MB(name)
    mb.cyl(0, 0, 0.16, 0.0, 0.03, "Iron", 20)
    mb.cyl(0, 0, 0.012, 0.03, 1.45, "Iron", 8)
    mb.cyl(0, 0, 0.22, 1.3, 1.62, "Shade", 24, top=False, bottom=False)
    ob = mb.build(coll, bevel=0.003)
    light(coll, ob, (0, 0, 1.45), 30.0, name=name + "_L")
    return ob


def plant(coll, name, R, h=1.2, pot_r=0.22, leaves=16, wide=0.07):
    mb = MB(name)
    mb.cyl(0, 0, pot_r, 0.0, pot_r * 1.6, "Clay", 24)
    mb.cyl(0, 0, pot_r * 1.08, pot_r * 1.6, pot_r * 1.8, "Clay", 24)
    mb.cyl(0, 0, pot_r * 0.95, pot_r * 1.8 - 0.03, pot_r * 1.8 - 0.01, "Soil", 20)
    z0 = pot_r * 1.75
    for k in range(leaves):
        az = k * 2.39996 + R.uniform(-0.2, 0.2)
        el = math.radians(R.uniform(45, 82))
        L = h * R.uniform(0.6, 1.0)
        d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
        side = Vector((-math.sin(az), math.cos(az), 0.0))
        base = Vector((R.uniform(-0.04, 0.04), R.uniform(-0.04, 0.04), z0))
        g = R.uniform(0.75, 1.2)
        mb.tint((g, g, g * 0.9))
        pts = []
        n = 8
        for i in range(n + 1):
            s = i / n
            p = base + d * (L * s) + Vector((0, 0, -0.9 * (L * s) ** 2 / max(L, 0.3) * (1.0 - math.sin(el) * 0.6)))
            w = wide * math.sin(math.pi * min(1.0, 0.08 + s * 0.95)) ** 0.7
            pts.append((p - side * w, p + Vector((0, 0, w * 0.25)), p + side * w))
        for a, b in zip(pts[:-1], pts[1:]):
            mb.face([a[0], b[0], b[1], a[1]], "PlantLeaf")
            mb.face([a[1], b[1], b[2], a[2]], "PlantLeaf")
    mb.tint((1, 1, 1))
    return mb.build(coll, recalc=False)


def bookcase(coll, name, R, w=1.0, h=2.0, d=0.35):
    mb = MB(name)
    t = 0.025
    mb.box(-w / 2, -d / 2, 0, -w / 2 + t, d / 2, h, "WoodDark")
    mb.box(w / 2 - t, -d / 2, 0, w / 2, d / 2, h, "WoodDark")
    mb.box(-w / 2, d / 2 - 0.01, 0, w / 2, d / 2, h, "WoodDark")
    for k in range(6):
        z = 0.06 + k * (h - 0.08) / 5
        mb.box(-w / 2, -d / 2, z - t, w / 2, d / 2, z, "WoodDark")
        if k < 5:
            x = -w / 2 + t + 0.02
            while x < w / 2 - t - 0.05:
                bw = R.uniform(0.022, 0.045)
                bh = R.uniform(0.18, 0.3)
                if R.random() < 0.08:
                    x += 0.08
                    continue
                c = R.choice([(0.5, 0.1, 0.08), (0.1, 0.2, 0.35), (0.75, 0.68, 0.55), (0.1, 0.3, 0.15), (0.2, 0.2, 0.2), (0.6, 0.45, 0.2)])
                mb.tint(c)
                mb.box(x, -d / 2 + 0.04, z, x + bw, d / 2 - 0.03, z + bh, "Canvas")
                x += bw + 0.002
            mb.tint((1, 1, 1))
    return mb.build(coll, bevel=0.003)


def art(coll, name, w, h, R):
    mb = MB(name)
    mb.box(-w / 2, -0.03, -h / 2, w / 2, 0.0, h / 2, "WoodDark")
    # abstract canvas: a few colour blocks
    cols = [(0.85, 0.75, 0.6), (0.7, 0.35, 0.2), (0.25, 0.35, 0.45), (0.9, 0.85, 0.75), (0.5, 0.55, 0.4)]
    mb.tint(cols[3])
    mb.box(-w / 2 + 0.04, -0.035, -h / 2 + 0.04, w / 2 - 0.04, -0.028, h / 2 - 0.04, "Canvas")
    for k in range(4):
        mb.tint(R.choice(cols))
        x0 = R.uniform(-w / 2 + 0.08, w / 2 - 0.25)
        z0 = R.uniform(-h / 2 + 0.08, h / 2 - 0.25)
        mb.box(x0, -0.037, z0, x0 + R.uniform(0.12, 0.3), -0.034, z0 + R.uniform(0.1, 0.3), "Canvas")
    return mb.build(coll, bevel=0.003)


def chandelier(coll, name, drop=0.9):
    mb = MB(name)
    mb.cyl(0, 0, 0.008, -drop + 0.2, 0.0, "Iron", 6)
    ring = [Vector((0.45 * math.cos(2 * math.pi * i / 24), 0.45 * math.sin(2 * math.pi * i / 24), -drop)) for i in range(25)]
    mb.tube(ring, [0.015] * 25, "Iron", 6, cap=False)
    for i in range(6):
        a = 2 * math.pi * i / 6
        p = Vector((0.45 * math.cos(a), 0.45 * math.sin(a), -drop))
        mb.tube([Vector((0, 0, -drop + 0.2)), p], [0.008, 0.008], "Iron", 5)
        mb.cyl(p.x, p.y, 0.03, -drop, -drop + 0.03, "Iron", 10)
        mb.cyl(p.x, p.y, 0.012, -drop + 0.03, -drop + 0.15, "Ceramic", 8)
        mb.cyl(p.x, p.y, 0.008, -drop + 0.15, -drop + 0.18, "LampWarm", 6)
    ob = mb.build(coll)
    light(coll, ob, (0, 0, -drop + 0.12), 90.0, radius=0.3, name=name + "_L")
    return ob


def pendant(coll, name, drop=1.0, r=0.2, watts=45.0):
    mb = MB(name)
    mb.cyl(0, 0, 0.004, -drop + 0.1, 0.0, "Iron", 6)
    prof = [Vector((0, 0, -drop + 0.12)), Vector((0, 0, -drop + 0.08)), Vector((0, 0, -drop))]
    mb.tube(prof, [0.04, r * 0.55, r], "Iron", 24, cap=False)
    mb.cyl(0, 0, 0.04, -drop + 0.02, -drop + 0.06, "LampWarm", 12)
    ob = mb.build(coll)
    light(coll, ob, (0, 0, -drop - 0.03), watts, name=name + "_L")
    return ob


def flush_light(coll, name, watts=60.0):
    mb = MB(name)
    mb.cyl(0, 0, 0.2, -0.08, 0.0, "Shade", 24)
    mb.cyl(0, 0, 0.21, -0.02, 0.0, "Steel", 24)
    ob = mb.build(coll)
    light(coll, ob, (0, 0, -0.2), watts, radius=0.2, name=name + "_L")
    return ob


def tv(coll, name, w=1.4):
    mb = MB(name)
    h = w * 9 / 16
    mb.box(-w / 2, -0.03, 0.0, w / 2, 0.0, h, "BlackGloss")
    mb.box(-w / 2 + 0.01, -0.032, 0.01, w / 2 - 0.01, -0.03, h - 0.01, "Screen")
    return mb.build(coll, bevel=0.003)


# --------------------------------------------------------------------------------- dining / kitchen
def dining_table(coll, name, w=2.0, d=0.95):
    mb = MB(name)
    mb.box(-w / 2, -d / 2, 0.72, w / 2, d / 2, 0.77, "WoodMid")
    legs(mb, w, d, 0.72, 0.08, "WoodMid", inset=0.08)
    mb.box(-w / 2 + 0.12, -d / 2 + 0.1, 0.64, w / 2 - 0.12, -d / 2 + 0.14, 0.72, "WoodMid")
    mb.box(-w / 2 + 0.12, d / 2 - 0.14, 0.64, w / 2 - 0.12, d / 2 - 0.1, 0.72, "WoodMid")
    return mb.build(coll, bevel=0.006)


def chair(coll, name):
    mb = MB(name)
    legs(mb, 0.46, 0.46, 0.45, 0.04, "WoodDark", inset=0.02)
    mb.box(-0.23, -0.23, 0.42, 0.23, 0.23, 0.46, "WoodDark")
    mb.box(-0.21, -0.21, 0.46, 0.21, 0.19, 0.51, "Fabric")
    for x in (-0.21, 0.17):
        mb.box(x, 0.19, 0.46, x + 0.04, 0.23, 0.98, "WoodDark")
    for z in (0.62, 0.78, 0.92):
        mb.box(-0.19, 0.2, z, 0.19, 0.225, z + 0.05, "WoodDark")
    return mb.build(coll, bevel=0.006)


def stool(coll, name):
    mb = MB(name)
    mb.cyl(0, 0, 0.19, 0.72, 0.77, "Leather", 20)
    for a in range(4):
        ang = math.pi / 4 + a * math.pi / 2
        mb.tube([Vector((0.17 * math.cos(ang), 0.17 * math.sin(ang), 0.0)), Vector((0.11 * math.cos(ang), 0.11 * math.sin(ang), 0.72))],
                [0.015, 0.015], "Iron", 6)
    mb.tube([Vector((0.14 * math.cos(a / 12 * 2 * math.pi), 0.14 * math.sin(a / 12 * 2 * math.pi), 0.28)) for a in range(13)], [0.01] * 13, "Iron", 5, cap=False)
    return mb.build(coll, bevel=0.004)


def base_cabinets(mb, x0, x1, y_wall, depth=0.62, sink=None, cooktop=None, door_mat="Cabinet", splash_gap=None):
    """Base run along a wall at y=y_wall (cabinets in front of it, toward -y). sink / cooktop: x centres."""
    yf = y_wall - depth
    mb.box(x0, yf + 0.07, 0.0, x1, y_wall, 0.1, "Iron")          # toe kick (dark)
    mb.box(x0, yf + 0.02, 0.1, x1, y_wall, 0.86, door_mat)
    n = max(1, round((x1 - x0) / 0.6))
    dw = (x1 - x0) / n
    for i in range(n):
        a = x0 + i * dw
        mb.box(a + 0.004, yf, 0.12, a + dw - 0.004, yf + 0.02, 0.68, door_mat)
        mb.box(a + 0.004, yf, 0.69, a + dw - 0.004, yf + 0.02, 0.85, door_mat)
        mb.box(a + dw / 2 - 0.08, yf - 0.025, 0.76, a + dw / 2 + 0.08, yf, 0.775, "Steel")
        mb.box(a + dw - 0.06, yf - 0.025, 0.45, a + dw - 0.045, yf, 0.62, "Steel")
    mb.box(x0 - 0.01, yf - 0.03, 0.86, x1 + 0.01, y_wall, 0.9, "Granite")
    if splash_gap:
        mb.box(x0, y_wall - 0.012, 0.9, splash_gap[0], y_wall, 1.45, "BathTile")
        mb.box(splash_gap[0], y_wall - 0.012, 0.9, splash_gap[1], y_wall, 0.99, "BathTile")
        mb.box(splash_gap[1], y_wall - 0.012, 0.9, x1, y_wall, 1.45, "BathTile")
    else:
        mb.box(x0, y_wall - 0.012, 0.9, x1, y_wall, 1.45, "BathTile")
    if sink is not None:
        mb.box(sink - 0.38, yf + 0.06, 0.9, sink + 0.38, yf + 0.52, 0.905, "Steel")
        mb.box(sink - 0.34, yf + 0.1, 0.902, sink + 0.34, yf + 0.48, 0.906, "Iron")
        p = [Vector((sink, y_wall - 0.08, 0.9)), Vector((sink, y_wall - 0.08, 1.2)), Vector((sink, y_wall - 0.2, 1.28)),
             Vector((sink, y_wall - 0.3, 1.22)), Vector((sink, y_wall - 0.32, 1.12))]
        mb.tube(p, [0.018] * 5, "Chrome", 10)
    if cooktop is not None:
        mb.box(cooktop - 0.38, yf, 0.1, cooktop + 0.38, yf + 0.03, 0.86, "Steel")
        mb.box(cooktop - 0.3, yf - 0.005, 0.2, cooktop + 0.3, yf + 0.0, 0.6, "BlackGloss")
        mb.box(cooktop - 0.38, yf + 0.02, 0.9, cooktop + 0.38, yf + 0.6, 0.915, "BlackGloss")
        for dx, dy in ((-0.18, 0.18), (0.18, 0.18), (-0.18, 0.42), (0.18, 0.42)):
            mb.cyl(cooktop + dx, yf + dy, 0.09, 0.915, 0.94, "Iron", 16)
        mb.box(cooktop - 0.42, y_wall - 0.5, 1.75, cooktop + 0.42, y_wall, 1.85, "Steel")
        mb.box(cooktop - 0.16, y_wall - 0.3, 1.85, cooktop + 0.16, y_wall, 2.55, "Steel")


def upper_cabinets(mb, x0, x1, y_wall, door_mat="Cabinet"):
    yf = y_wall - 0.35
    mb.box(x0, yf + 0.02, 1.48, x1, y_wall, 2.25, door_mat)
    n = max(1, round((x1 - x0) / 0.5))
    dw = (x1 - x0) / n
    for i in range(n):
        a = x0 + i * dw
        mb.box(a + 0.004, yf, 1.49, a + dw - 0.004, yf + 0.02, 2.24, door_mat)
        mb.box(a + (dw - 0.06 if i % 2 == 0 else 0.045), yf - 0.025, 1.52, a + (dw - 0.045 if i % 2 == 0 else 0.06), yf, 1.7, "Steel")
    mb.box(x0 - 0.02, yf - 0.03, 2.25, x1 + 0.02, y_wall, 2.32, door_mat)


def fridge(mb, x0, x1, y_wall):
    yf = y_wall - 0.72
    mb.box(x0, yf, 0.0, x1, y_wall, 1.85, "Steel")
    xm = (x0 + x1) / 2
    mb.box(xm - 0.004, yf - 0.002, 0.65, xm + 0.004, yf + 0.01, 1.85, "Iron")
    mb.box(x0, yf - 0.002, 0.62, x1, yf + 0.01, 0.65, "Iron")
    for x in (xm - 0.05, xm + 0.035):
        mb.box(x, yf - 0.06, 0.9, x + 0.015, yf - 0.01, 1.6, "Chrome")
    mb.box(x0 + 0.1, yf - 0.06, 0.52, x1 - 0.1, yf - 0.01, 0.535, "Chrome")


def island(coll, name, w=2.4, d=0.95):
    mb = MB(name)
    mb.box(-w / 2, -d / 2 + 0.25, 0.1, w / 2, d / 2, 0.88, "Cabinet")
    mb.box(-w / 2, -d / 2 + 0.3, 0.0, w / 2, d / 2 - 0.05, 0.1, "Iron")
    n = round(w / 0.6)
    for i in range(n):
        a = -w / 2 + i * w / n
        mb.box(a + 0.004, d / 2, 0.12, a + w / n - 0.004, d / 2 + 0.02, 0.85, "Cabinet")
    mb.box(-w / 2 - 0.03, -d / 2, 0.88, w / 2 + 0.03, d / 2 + 0.03, 0.92, "Granite")
    return mb.build(coll, bevel=0.004)


# --------------------------------------------------------------------------------- bedroom / bath
def bed(coll, name, w=1.6, l=2.1, R=None):
    mb = MB(name)
    mb.box(-w / 2 - 0.04, -l / 2, 0.08, w / 2 + 0.04, l / 2, 0.32, "WoodDark")
    legs(mb, w + 0.08, l, 0.08, 0.07, "WoodDark", inset=0.0)
    mb.box(-w / 2 - 0.06, l / 2, 0.0, w / 2 + 0.06, l / 2 + 0.08, 1.15, "WoodDark")
    mb.box(-w / 2 + 0.05, l / 2 - 0.02, 0.45, w / 2 - 0.05, l / 2 + 0.01, 1.05, "Fabric")
    ob = mb.build(coll, bevel=0.01)
    soft = MB(name + "_Soft")
    soft.box(-w / 2 + 0.02, -l / 2 + 0.02, 0.32, w / 2 - 0.02, l / 2 - 0.02, 0.55, "Linen")
    soft.tint((0.82, 0.8, 0.76))
    soft.box(-w / 2 - 0.03, -l / 2 - 0.03, 0.42, w / 2 + 0.03, l / 2 - 0.55, 0.6, "Linen")
    soft.tint((0.45, 0.38, 0.3))
    soft.box(-w / 2 - 0.035, -l / 2 - 0.035, 0.45, w / 2 + 0.035, -l / 2 + 0.45, 0.62, "Linen")
    soft.tint((1, 1, 1))
    for s in (-1, 1):
        M = Matrix.Translation((s * w * 0.24, l / 2 - 0.28, 0.66)) @ Matrix.Rotation(math.radians(-20), 4, "X")
        soft.obox(M, w * 0.22, 0.08, 0.17, "Linen")
    so = soft.build(coll, bevel=0.06, segments=5)
    so.parent = ob
    return ob


def nightstand(coll, name, lamp=True):
    mb = MB(name)
    mb.box(-0.25, -0.2, 0.0, 0.25, 0.2, 0.55, "WoodMid")
    mb.box(-0.23, -0.21, 0.32, 0.23, -0.2, 0.52, "WoodMid")
    mb.box(-0.06, -0.235, 0.41, 0.06, -0.21, 0.425, "Steel")
    if lamp:
        mb.cyl(0, 0.02, 0.07, 0.55, 0.85, "Ceramic", 20)
        mb.cyl(0, 0.02, 0.15, 0.85, 1.1, "Shade", 24, top=False, bottom=False)
    ob = mb.build(coll, bevel=0.005)
    if lamp:
        light(coll, ob, (0, 0.02, 0.95), 15.0, name=name + "_L")
    return ob


def dresser(coll, name, w=1.4):
    mb = MB(name)
    mb.box(-w / 2, -0.25, 0.08, w / 2, 0.25, 0.9, "WoodMid")
    legs(mb, w, 0.5, 0.08, 0.05, "WoodMid", inset=0.02)
    for r in range(3):
        z0 = 0.11 + r * 0.26
        for c in range(2):
            x0 = -w / 2 + 0.02 + c * (w - 0.04) / 2
            mb.box(x0 + 0.005, -0.265, z0, x0 + (w - 0.04) / 2 - 0.005, -0.25, z0 + 0.24, "WoodMid")
            mb.box(x0 + (w - 0.04) / 4 - 0.06, -0.285, z0 + 0.11, x0 + (w - 0.04) / 4 + 0.06, -0.265, z0 + 0.13, "Steel")
    return mb.build(coll, bevel=0.005)


def toilet(coll, name):
    mb = MB(name)
    mb.box(-0.16, -0.2, 0.0, 0.16, 0.2, 0.38, "Ceramic")
    mb.cyl(0, -0.08, 0.2, 0.3, 0.42, "Ceramic", 24)
    mb.cyl(0, -0.08, 0.205, 0.42, 0.44, "Ceramic", 24)
    mb.box(-0.21, 0.12, 0.38, 0.21, 0.32, 0.8, "Ceramic")
    mb.box(-0.22, 0.11, 0.8, 0.22, 0.33, 0.83, "Ceramic")
    return mb.build(coll, bevel=0.03, segments=4)


def bathtub(coll, name, w=0.75, l=1.7):
    mb = MB(name)
    t = 0.08
    mb.box(-w / 2, -l / 2, 0.0, w / 2, l / 2, 0.08, "Ceramic")
    mb.box(-w / 2, -l / 2, 0.0, -w / 2 + t, l / 2, 0.56, "Ceramic")
    mb.box(w / 2 - t, -l / 2, 0.0, w / 2, l / 2, 0.56, "Ceramic")
    mb.box(-w / 2, -l / 2, 0.0, w / 2, -l / 2 + t, 0.56, "Ceramic")
    mb.box(-w / 2, l / 2 - t, 0.0, w / 2, l / 2, 0.56, "Ceramic")
    mb.tube([Vector((0, l / 2 - 0.04, 0.5)), Vector((0, l / 2 - 0.04, 0.68)), Vector((0, l / 2 - 0.15, 0.7))], [0.015] * 3, "Chrome", 8)
    return mb.build(coll, bevel=0.02, segments=3)


def vanity(coll, name, w=0.9):
    mb = MB(name)
    mb.box(-w / 2, -0.25, 0.1, w / 2, 0.25, 0.82, "WoodMid")
    mb.box(-w / 2 + 0.02, -0.26, 0.12, w / 2 - 0.02, -0.25, 0.8, "WoodMid")
    mb.box(-w / 2 - 0.02, -0.28, 0.82, w / 2 + 0.02, 0.25, 0.86, "Granite")
    mb.cyl(0, -0.03, 0.2, 0.86, 0.97, "Ceramic", 28)
    mb.tube([Vector((0, 0.2, 0.86)), Vector((0, 0.2, 1.05)), Vector((0, 0.1, 1.08))], [0.012] * 3, "Chrome", 8)
    mb.box(-w / 2 + 0.05, 0.22, 1.1, w / 2 - 0.05, 0.25, 1.95, "Mirror")
    mb.box(-w / 2 + 0.03, 0.23, 1.08, w / 2 - 0.03, 0.255, 1.97, "WoodDark")
    return mb.build(coll, bevel=0.006)


# --------------------------------------------------------------------------------- office / storage
def desk(coll, name, w=1.4, d=0.7):
    mb = MB(name)
    mb.box(-w / 2, -d / 2, 0.72, w / 2, d / 2, 0.76, "WoodMid")
    for sx in (-1, 1):
        x = sx * (w / 2 - 0.04)
        mb.box(x - 0.025, -d / 2 + 0.03, 0.0, x + 0.025, d / 2 - 0.03, 0.72, "Iron")
    mb.box(-w / 2 + 0.06, d / 2 - 0.06, 0.4, w / 2 - 0.06, d / 2 - 0.04, 0.72, "WoodMid")
    # laptop, books, desk lamp
    mb.box(-0.17, -0.2, 0.76, 0.17, 0.03, 0.775, "Steel")
    a = math.radians(-14)
    M = Matrix.Translation((0, 0.03 + math.sin(-a) * 0.11, 0.775 + math.cos(a) * 0.11)) @ Matrix.Rotation(a, 4, "X")
    mb.obox(M, 0.17, 0.005, 0.11, "BlackGloss")
    mb.tint((0.5, 0.12, 0.1))
    mb.box(-w / 2 + 0.1, 0.05, 0.76, -w / 2 + 0.36, 0.25, 0.8, "Canvas")
    mb.tint((0.2, 0.3, 0.42))
    mb.box(-w / 2 + 0.12, 0.07, 0.8, -w / 2 + 0.34, 0.23, 0.83, "Canvas")
    mb.tint((1, 1, 1))
    lx = w / 2 - 0.2
    mb.cyl(lx, 0.18, 0.08, 0.76, 0.78, "Iron", 16)
    mb.tube([Vector((lx, 0.18, 0.78)), Vector((lx - 0.05, 0.1, 1.15)), Vector((lx - 0.16, 0.0, 1.2))], [0.008] * 3, "Iron", 6)
    mb.tube([Vector((lx - 0.16, 0.0, 1.23)), Vector((lx - 0.16, 0.0, 1.16)), Vector((lx - 0.16, 0.0, 1.12))], [0.02, 0.06, 0.075], "Iron", 16, cap=False)
    ob = mb.build(coll, bevel=0.004)
    light(coll, ob, (lx - 0.16, 0.0, 1.08), 10.0, name=name + "_L")
    return ob


def office_chair(coll, name):
    mb = MB(name)
    for k in range(5):
        a = 2 * math.pi * k / 5
        e = Vector((0.3 * math.cos(a), 0.3 * math.sin(a), 0.06))
        mb.tube([Vector((0, 0, 0.09)), e], [0.018, 0.014], "Iron", 6)
        mb.cyl(e.x, e.y, 0.025, 0.0, 0.05, "Iron", 10)
    mb.cyl(0, 0, 0.045, 0.06, 0.12, "Iron", 12)
    mb.cyl(0, 0, 0.025, 0.12, 0.45, "Chrome", 12)
    mb.box(-0.25, -0.26, 0.45, 0.25, 0.22, 0.53, "FabricDark")
    tilted(mb, 0, 0.25, 0.86, 0.22, 0.035, 0.27, math.radians(-8), "FabricDark")
    mb.box(-0.025, 0.2, 0.47, 0.025, 0.26, 0.62, "Iron")
    for sgn in (-1, 1):
        x = sgn * 0.27
        mb.box(x - 0.015, -0.02, 0.5, x + 0.015, 0.02, 0.66, "Iron")
        mb.box(x - 0.035, -0.15, 0.66, x + 0.035, 0.1, 0.69, "FabricDark")
    return mb.build(coll, bevel=0.01, segments=3)


def sideboard(coll, name, R, w=1.8, d=0.45, h=0.78, mat="WoodMid", decor=True):
    mb = MB(name)
    legs(mb, w, d, 0.16, 0.04, "Iron", inset=0.06)
    mb.box(-w / 2, -d / 2, 0.16, w / 2, d / 2, h, mat)
    n = max(2, round(w / 0.45))
    dw = (w - 0.04) / n
    for i in range(n):
        a = -w / 2 + 0.02 + i * dw
        mb.box(a + 0.004, -d / 2 - 0.015, 0.19, a + dw - 0.004, -d / 2, h - 0.03, mat)
        hx = a + (dw - 0.05 if i % 2 == 0 else 0.05)
        mb.box(hx - 0.006, -d / 2 - 0.04, h * 0.45, hx + 0.006, -d / 2 - 0.015, h * 0.75, "Steel")
    if decor:
        mb.cyl(-w * 0.3, 0.02, 0.07, h, h + 0.3, "Ceramic", 16)
        mb.cyl(-w * 0.3, 0.02, 0.04, h + 0.3, h + 0.36, "Ceramic", 12)
        for k in range(3):
            mb.tint(R.choice([(0.5, 0.1, 0.08), (0.1, 0.2, 0.35), (0.75, 0.68, 0.55), (0.1, 0.3, 0.15)]))
            mb.box(w * 0.15, -0.12, h + k * 0.035, w * 0.15 + 0.3 - k * 0.03, 0.1, h + (k + 1) * 0.035, "Canvas")
        mb.tint((1, 1, 1))
        mb.cyl(w * 0.35, 0.0, 0.12, h, h + 0.06, "Ceramic", 20)
    return mb.build(coll, bevel=0.004)


# --------------------------------------------------------------------------------- fireplace (wall-mounted, world coords)
def fireplace(coll, name, x_wall, yc, FZ, CEIL, tint):
    mb = MB(name)
    mb.tint(tint)
    y0, y1 = yc - 0.85, yc + 0.85
    xo = x_wall + 0.42
    mb.box(x_wall, y0, FZ, xo, yc - 0.42, FZ + 1.12, "Stucco")
    mb.box(x_wall, yc + 0.42, FZ, xo, y1, FZ + 1.12, "Stucco")
    mb.box(x_wall, yc - 0.42, FZ + 0.82, xo, yc + 0.42, FZ + 1.12, "Stucco")
    mb.box(x_wall, y0 + 0.15, FZ + 1.2, x_wall + 0.3, y1 - 0.15, CEIL, "Stucco")
    mb.tint((1, 1, 1))
    mb.box(x_wall, yc - 0.42, FZ, x_wall + 0.1, yc + 0.42, FZ + 0.82, "Iron")
    mb.box(x_wall, yc - 0.42, FZ, xo, yc + 0.42, FZ + 0.06, "Iron")
    mb.box(x_wall, y0 - 0.1, FZ, xo + 0.35, y1 + 0.1, FZ + 0.05, "Saltillo")
    mb.box(x_wall, y0 - 0.1, FZ + 1.12, xo + 0.12, y1 + 0.1, FZ + 1.24, "WoodDark")
    for k in range(3):
        y = yc - 0.25 + k * 0.25
        mb.tube([Vector((x_wall + 0.22, y - 0.3, FZ + 0.12 + 0.04 * (k % 2))), Vector((x_wall + 0.28, y + 0.25, FZ + 0.1))],
                [0.055, 0.05], "WoodDark", 10)
    fm = MB(name + "_Fire")
    fm.box(x_wall + 0.14, yc - 0.32, FZ + 0.06, x_wall + 0.34, yc + 0.32, FZ + 0.1, "Fire")
    R = rng(3)
    for k in range(7):
        y = yc - 0.26 + 0.52 * k / 6
        h = R.uniform(0.12, 0.26)
        x = x_wall + 0.24 + R.uniform(-0.04, 0.04)
        pts = [Vector((x, y, FZ + 0.1)), Vector((x + 0.01, y + R.uniform(-0.02, 0.02), FZ + 0.1 + h * 0.5)), Vector((x, y + R.uniform(-0.03, 0.03), FZ + 0.1 + h))]
        fm.tube(pts, [0.035, 0.022, 0.002], "Fire", 6, cap=False)
    ob = mb.build(coll, bevel=0.01)
    fo = fm.build(coll, recalc=False)
    fo.parent = ob
    light(coll, ob, (x_wall + 0.6, yc, FZ + 0.4), 80.0, color=(1.0, 0.5, 0.2), radius=0.2, name=name + "_L")
    return ob


# --------------------------------------------------------------------------------- whole house
def furnish_spanish(coll, R, W, D, FZ, CEIL, T, TI):
    obs = []
    P = lambda ob, x, y, rot=0.0, z=FZ: obs.append(place(ob, x, y, z, rot))
    # living room x 0.3..7.34, y 0.3..5.34
    obs.append(fireplace(coll, "Fireplace", T, 2.8, FZ, CEIL, (1.0, 0.95, 0.88)))
    P(tv(coll, "TV", 1.3), T + 0.31, 2.8, 90, FZ + 1.42)
    P(rug(coll, "Rug_Living", 3.4, 2.6, (0.75, 0.42, 0.28)), 2.95, 2.8)
    P(sofa(coll, "Sofa", 2.4, 0.98, "Fabric", (0.95, 0.93, 0.88)), 4.75, 2.8, -90)
    P(coffee_table(coll, "CoffeeTable"), 2.95, 2.8, 90)
    P(armchair(coll, "Armchair1"), 2.45, 0.95, 160)
    P(armchair(coll, "Armchair2"), 2.45, 4.62, 20)
    P(floor_lamp(coll, "FloorLamp"), 5.45, 4.55)
    P(plant(coll, "Plant1", R, 1.5, 0.24, 18, 0.06), 6.75, 0.85)
    P(plant(coll, "Plant2", R, 1.1, 0.2, 12, 0.12), 0.85, 4.85)
    P(bookcase(coll, "Bookcase", R), 7.34 - 0.18, 4.25, -90)
    P(art(coll, "Art1", 0.65, 0.85, R), 2.75, T + 0.0, 180, FZ + 1.6)
    P(chandelier(coll, "Chandelier", 0.95), 2.95, 2.8, 0, CEIL - 0.2)
    # dining + kitchen x 0.3..7.34, y 5.46..10.7
    P(dining_table(coll, "DiningTable"), 3.4, 6.75)
    for k, (dx, dy, rot) in enumerate(((-0.55, -0.72, 180), (0.55, -0.72, 180), (-0.55, 0.72, 0), (0.55, 0.72, 0),
                                       (-1.25, 0.0, 90), (1.25, 0.0, -90))):
        P(chair(coll, f"Chair{k}"), 3.4 + dx, 6.75 + dy, rot + R.uniform(-6, 6))
    for k, x in enumerate((2.9, 3.9)):
        P(pendant(coll, f"PendantD{k}", 1.05, 0.2), x, 6.75, 0, CEIL)
    km = MB("Kitchen")
    yw = D - T
    base_cabinets(km, T, 5.0, yw, sink=2.75, cooktop=4.15, splash_gap=(2.05, 3.45))
    upper_cabinets(km, T, 1.95, yw)
    upper_cabinets(km, 4.6, 5.0, yw)
    fridge(km, 5.04, 5.94, yw)
    ko = km.build(coll, bevel=0.004)
    ko.location = (0, 0, FZ)
    obs.append(ko)
    P(island(coll, "Island"), 3.0, 8.75)
    for k in range(3):
        P(stool(coll, f"Stool{k}"), 2.2 + k * 0.8, 8.05)
    for k, x in enumerate((2.4, 3.6)):
        P(pendant(coll, f"PendantK{k}", 0.95, 0.15, 35.0), x, 8.75, 0, CEIL)
    P(plant(coll, "Plant3", R, 0.9, 0.18, 10, 0.1), 6.9, 10.2)
    P(art(coll, "Art2", 0.8, 1.0, R), T, 8.6, 90, FZ + 1.6)
    # hall
    P(rug(coll, "Rug_Hall", 0.8, 3.0, (0.3, 0.32, 0.45)), 8.0, 2.4)
    P(flush_light(coll, "HallLight", 35.0), 8.0, 2.4, 0, CEIL)
    P(flush_light(coll, "HallLight2", 30.0), 8.0, 7.0, 0, CEIL)
    # bedroom 1 x 8.66..11.7, y 0.3..4.94
    P(bed(coll, "Bed1"), 10.2, 4.94 - 1.16)
    P(nightstand(coll, "NS1"), 10.2 - 1.15, 4.65)
    P(nightstand(coll, "NS2"), 10.2 + 1.15, 4.65)
    P(dresser(coll, "Dresser1"), W - T - 0.26, 1.6, -90)
    P(rug(coll, "Rug_Bed1", 2.0, 1.4, (0.7, 0.65, 0.55)), 10.2, 2.2)
    P(flush_light(coll, "Bed1Light", 50.0), 10.2, 2.6, 0, CEIL)
    # bath x 8.66..11.7, y 5.06..7.14
    P(bathtub(coll, "Tub"), W - T - 0.38, 5.06 + 0.86)
    P(toilet(coll, "Toilet"), 10.25, 7.14 - 0.33)
    P(vanity(coll, "Vanity"), 9.3, 7.14 - 0.26)
    P(flush_light(coll, "BathLight", 40.0), 10.2, 6.1, 0, CEIL)
    # bedroom 2 x 8.66..11.7, y 7.26..10.7
    P(bed(coll, "Bed2", 1.4, 2.0), 10.1, 7.26 + 1.1, 180)
    P(nightstand(coll, "NS3"), 10.1 - 1.05, 7.5, 180)
    P(nightstand(coll, "NS4", lamp=False), 10.1 + 1.05, 7.5, 180)
    P(plant(coll, "Plant4", R, 1.0, 0.18, 12, 0.08), 9.1, 10.3)
    P(flush_light(coll, "Bed2Light", 50.0), 10.1, 9.0, 0, CEIL)
    return obs
