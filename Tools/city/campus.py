"""Hospital (tower + ER wing with ambulance canopy, roof helipad, lobby, treatment bays) and
high school (brick classroom wing, gym with court, sports field with track and bleachers, school buses).

Local frames: building fronts face -y at y=0, x along the street.
"""
import math

from mathutils import Vector

import mats
from block import sign_text
from kit import MB, rng

FZ = 0.15


def make_mats():
    mats.plain("Track", (0.55, 0.16, 0.1), rough=0.9, bump=0.3, bump_scale=250.0, use_col=False)
    mats.plain("Turf", (0.16, 0.36, 0.09), rough=0.85, bump=0.25, bump_scale=300.0)
    mats.plain("BusYellow", (0.95, 0.62, 0.02), rough=0.3, coat=0.6)


# ---------------------------------------------------------------------------------------------- walls
def wall_x(mb, y, x0, x1, z0, z1, T, mat, openings=(), glass=True, frame="Aluminum"):
    """Wall in the plane y..y+T spanning x0..x1, z0..z1 with rectangular openings (u0, u1, v0, v1)."""
    ops = sorted(o for o in openings if o[1] > x0 and o[0] < x1)
    cur = x0
    for (u0, u1, v0, v1) in ops:
        if u0 > cur:
            mb.box(cur, y, z0, u0, y + T, z1, mat)
        if v0 > z0:
            mb.box(u0, y, z0, u1, y + T, v0, mat)
        if v1 < z1:
            mb.box(u0, y, v1, u1, y + T, z1, mat)
        if glass:
            mb.box(u0, y + T / 2 - 0.01, v0, u1, y + T / 2 + 0.01, v1, "Glass")
            f = 0.05
            for (a, b, c, d) in ((u0, u0 + f, v0, v1), (u1 - f, u1, v0, v1), (u0, u1, v0, v0 + f), (u0, u1, v1 - f, v1)):
                mb.box(a, y + T / 2 - 0.04, c, b, y + T / 2 + 0.04, d, frame)
        cur = u1
    if cur < x1:
        mb.box(cur, y, z0, x1, y + T, z1, mat)


def wall_y(mb, x, y0, y1, z0, z1, T, mat, openings=(), glass=True, frame="Aluminum"):
    ops = sorted(o for o in openings if o[1] > y0 and o[0] < y1)
    cur = y0
    for (u0, u1, v0, v1) in ops:
        if u0 > cur:
            mb.box(x, cur, z0, x + T, u0, z1, mat)
        if v0 > z0:
            mb.box(x, u0, z0, x + T, u1, v0, mat)
        if v1 < z1:
            mb.box(x, u0, v1, x + T, u1, z1, mat)
        if glass:
            mb.box(x + T / 2 - 0.01, u0, v0, x + T / 2 + 0.01, u1, v1, "Glass")
            f = 0.05
            for (a, b, c, d) in ((u0, u0 + f, v0, v1), (u1 - f, u1, v0, v1), (u0, u1, v0, v0 + f), (u0, u1, v1 - f, v1)):
                mb.box(x + T / 2 - 0.04, a, c, x + T / 2 + 0.04, b, d, frame)
        cur = u1
    if cur < y1:
        mb.box(x, cur, z0, x + T, y1, z1, mat)


def win_row(a0, a1, z, w, pitch, sill, head, skip=()):
    out = []
    n = int((a1 - a0 - 1.0) / pitch)
    off = a0 + (a1 - a0 - (n - 1) * pitch) / 2
    for i in range(n):
        c = off + i * pitch
        if any(s0 < c < s1 for s0, s1 in skip):
            continue
        out.append((c - w / 2, c + w / 2, z + sill, z + head))
    return out


# ---------------------------------------------------------------------------------------------- vehicles
def ambulance(coll, name):
    """Box ambulance, front toward -y."""
    mb = MB(name)
    mb.tint((0.96, 0.96, 0.95))
    mb.box(-1.0, -3.4, 0.55, 1.0, -1.4, 1.95, "CarPaint")
    mb.box(-1.0, -3.6, 0.55, 1.0, -3.4, 1.15, "CarPaint")
    mb.box(-1.15, -1.4, 0.5, 1.15, 3.2, 3.0, "CarPaint")
    mb.tint((0.85, 0.05, 0.05))
    for s in (-1, 1):
        mb.box(s * 1.15 - 0.01, -1.4, 1.35, s * 1.15 + 0.01, 3.2, 1.6, "CarPaint")
        mb.box(s * 1.0 - 0.01, -3.4, 1.35, s * 1.0 + 0.01, -1.4, 1.6, "CarPaint")
    mb.box(-1.15, 3.2, 1.35, 1.15, 3.22, 1.6, "CarPaint")
    mb.tint((1, 1, 1))
    mb.box(-0.95, -2.85, 1.2, 0.95, -2.2, 1.9, "Glass")
    for s in (-1, 1):
        mb.box(s * 1.0 - 0.01, -2.3, 1.25, s * 1.0 + 0.01, -1.5, 1.85, "Glass")
        mb.box(s * 0.7 - 0.2, -3.62, 0.95, s * 0.7 + 0.2, -3.58, 1.1, "LampWarm")
        for x in (-2.6, 2.2):
            mb.tube([Vector((s * 0.95, x, 0.4)), Vector((s * 1.18, x, 0.4))], [0.4, 0.4], "Rubber", 16)
            mb.tube([Vector((s * 1.17, x, 0.4)), Vector((s * 1.19, x, 0.4))], [0.25, 0.25], "Aluminum", 12)
    mb.box(-1.1, -3.65, 0.45, 1.1, -3.4, 0.7, "BlackGloss")
    mb.box(-0.02, 3.2, 0.6, 0.02, 3.22, 2.9, "BlackGloss")
    # light bars
    mb.box(-0.9, -1.45, 3.0, -0.05, -1.25, 3.15, "NeonRed")
    mb.box(0.05, -1.45, 3.0, 0.9, -1.25, 3.15, "NeonBlue")
    mb.box(-1.1, 3.15, 2.85, -0.9, 3.25, 2.98, "NeonRed")
    mb.box(0.9, 3.15, 2.85, 1.1, 3.25, 2.98, "NeonRed")
    # star of life panels
    mb.tint((0.1, 0.3, 0.8))
    for s in (-1, 1):
        mb.box(s * 1.15 - 0.012, 0.4, 1.9, s * 1.15 + 0.012, 1.4, 2.8, "CarPaint")
    mb.tint((1, 1, 1))
    return mb.build(coll, bevel=0.02)


def school_bus(coll, name):
    """Conventional school bus, front toward -y."""
    mb = MB(name)
    L = 11.0
    mb.box(-1.2, -L / 2 + 1.6, 0.6, 1.2, L / 2, 2.9, "BusYellow")
    mb.box(-1.0, -L / 2, 0.6, 1.0, -L / 2 + 1.6, 1.5, "BusYellow")
    mb.box(-1.05, -L / 2 - 0.15, 0.45, 1.05, -L / 2 + 0.05, 0.7, "BlackGloss")
    mb.box(-0.5, -L / 2 - 0.02, 0.8, 0.5, -L / 2 + 0.02, 1.4, "BlackGloss")
    mb.box(-1.1, -L / 2 + 1.58, 1.75, 1.1, -L / 2 + 1.62, 2.6, "Glass")
    for s in (-1, 1):
        for k in range(9):
            y = -L / 2 + 2.2 + k * 0.95
            mb.box(s * 1.2 - 0.01, y, 1.75, s * 1.2 + 0.01, y + 0.8, 2.45, "Glass")
        for z in (1.0, 1.55, 2.6):
            mb.box(s * 1.2 - 0.015, -L / 2 + 1.6, z, s * 1.2 + 0.015, L / 2, z + 0.06, "BlackGloss")
        for y in (-L / 2 + 0.8, L / 2 - 2.6):
            mb.tube([Vector((s * 0.95, y, 0.48)), Vector((s * 1.22, y, 0.48))], [0.48, 0.48], "Rubber", 16)
            mb.tube([Vector((s * 1.21, y, 0.48)), Vector((s * 1.23, y, 0.48))], [0.28, 0.28], "Aluminum", 12)
        mb.box(s * 0.75 - 0.15, -L / 2 - 0.02, 1.0, s * 0.75 + 0.15, -L / 2 + 0.02, 1.2, "LampWarm")
        mb.box(s * 0.9 - 0.15, -L / 2 + 1.58, 2.75, s * 0.9 + 0.15, -L / 2 + 1.62, 2.88, "NeonRed")
    mb.box(-1.25, -L / 2 + 2.0, 1.4, -1.22, -L / 2 + 2.5, 1.9, "NeonRed")
    mb.box(-1.2, L / 2 - 0.02, 1.2, 1.2, L / 2 + 0.02, 1.26, "BlackGloss")
    t = sign_text(coll, "SCHOOL BUS", (0.0, -L / 2 + 1.56, 2.78), 0.22, "SignWhite", name + "Lbl", extrude=0.005)
    ob = mb.build(coll, bevel=0.02)
    t.data.materials[0] = __import__("bpy").data.materials["BlackGloss"]
    t.parent = ob
    return ob, t


def hospital_bed(mb, x, y, rot90=False):
    """Bed along y (head at +y) at (x, y)."""
    mb.box(x - 0.48, y - 1.0, 0.55, x + 0.48, y + 1.0, 0.7, "Steel")
    mb.box(x - 0.45, y - 0.98, 0.7, x + 0.45, y + 0.98, 0.85, "Linen")
    mb.box(x - 0.35, y + 0.6, 0.85, x + 0.35, y + 0.95, 0.95, "Linen")
    mb.tint((0.55, 0.7, 0.85))
    mb.box(x - 0.46, y - 0.9, 0.84, x + 0.46, y + 0.2, 0.9, "Fabric")
    mb.tint((1, 1, 1))
    mb.box(x - 0.5, y + 1.0, 0.4, x + 0.5, y + 1.05, 1.1, "PanelWhite")
    mb.box(x - 0.5, y - 1.05, 0.4, x + 0.5, y - 1.0, 0.95, "PanelWhite")
    for (dx, dy) in ((-0.42, -0.9), (0.42, -0.9), (-0.42, 0.9), (0.42, 0.9)):
        mb.box(x + dx - 0.03, y + dy - 0.03, 0.08, x + dx + 0.03, y + dy + 0.03, 0.55, "Chrome")
        mb.tube([Vector((x + dx - 0.03, y + dy, 0.07)), Vector((x + dx + 0.03, y + dy, 0.07))], [0.07, 0.07], "Rubber", 8)
    for s in (-1, 1):
        mb.box(x + s * 0.5 - 0.02, y - 0.5, 0.85, x + s * 0.5 + 0.02, y + 0.6, 1.05, "Chrome")
    # IV pole + monitor arm
    mb.cyl(x + 0.75, y + 0.9, 0.02, 0.0, 2.0, "Chrome", 8)
    mb.box(x + 0.65, y + 0.85, 1.65, x + 0.85, y + 0.95, 1.95, "Plastic")
    mb.box(x - 0.95, y + 1.25, 1.2, x - 0.45, y + 1.3, 1.6, "Screen")


# ---------------------------------------------------------------------------------------------- hospital
def hospital(coll, seed=1):
    R = rng(seed * 13 + 1)
    obs, lights, texts = [], [], []
    W, D, F, FH = 60.0, 22.0, 6, 3.8
    ZT = FZ + F * FH
    mb = MB("HospTower")
    mb.box(-0.5, -0.5, 0.0, W + 0.5, D + 0.5, FZ, "Concrete")
    # ground floor: tall lobby glazing between columns
    lob = [(x0, x0 + 5.6, FZ, FZ + FH - 0.2) for x0 in [0.6 + 6.0 * k for k in range(10)]]
    wall_x(mb, 0.0, 0.0, W, FZ, FZ + FH, 0.3, "PanelWhite", lob, frame="FrameBlack")
    for f in range(1, F):
        z = FZ + f * FH
        mb.tint((0.95, 0.95, 0.96))
        wall_x(mb, 0.0, 0.0, W, z, z + FH, 0.3, "PanelWhite", [(0.4, W - 0.4, z + 0.9, z + FH - 0.6)], frame="Aluminum")
        mb.tint((1, 1, 1))
        for k in range(1, 20):
            mb.box(k * W / 20 - 0.06, -0.12, z + 0.9, k * W / 20 + 0.06, 0.15, z + FH - 0.6, "Aluminum")
        wall_x(mb, D - 0.3, 0.0, W, z, z + FH, 0.3, "PanelWhite", win_row(0.0, W, z, 1.6, 3.0, 0.9, 3.0))
        mb.box(0.0, 0.0, z - 0.1, W, D, z + 0.1, "Concrete")
        # sunshade fins
        mb.box(0.0, -0.9, z + FH - 0.6, W, 0.0, z + FH - 0.5, "PanelWhite")
    wall_x(mb, D - 0.3, 0.0, W, FZ, FZ + FH, 0.3, "PanelWhite", win_row(0.0, W, FZ, 1.6, 3.0, 0.9, 3.0))
    for x in (0.0, W - 0.3):
        for f in range(F):
            z = FZ + f * FH
            wall_y(mb, x, 0.0, D, z, z + FH, 0.3, "PanelWhite", win_row(0.0, D, z, 1.6, 3.2, 0.9, 3.0))
    # parapet + roof + helipad on a steel deck
    mb.box(0.0, 0.0, ZT, W, D, ZT + 0.3, "Bitumen")
    for (a, b, c, d) in ((0, 0, W, 0.3), (0, D - 0.3, W, D), (0, 0, 0.3, D), (W - 0.3, 0, W, D)):
        mb.box(a, b, ZT, c, d, ZT + 1.2, "PanelWhite")
    hx, hy, hz = W - 16.0, D / 2, ZT + 2.4
    for (dx, dy) in ((-7, -7), (7, -7), (-7, 7), (7, 7), (0, -9), (0, 9), (-9, 0), (9, 0)):
        mb.cyl(hx + dx, hy + dy, 0.25, ZT + 0.3, hz, "Steel", 10)
    mb.cyl(hx, hy, 10.5, hz, hz + 0.3, "HeliDeck", 40)
    mb.cyl(hx, hy, 11.2, hz + 0.25, hz + 0.3, "Steel", 40, top=False)
    mb.tint((0.95, 0.95, 0.93))
    mb.box(hx - 3.0, hy - 2.6, hz + 0.3, hx - 2.2, hy + 2.6, hz + 0.31, "Paint")
    mb.box(hx + 2.2, hy - 2.6, hz + 0.3, hx + 3.0, hy + 2.6, hz + 0.31, "Paint")
    mb.box(hx - 2.2, hy - 0.4, hz + 0.3, hx + 2.2, hy + 0.4, hz + 0.31, "Paint")
    mb.tint((1, 1, 1))
    for k in range(16):
        a = 2 * math.pi * k / 16
        mb.cyl(hx + 10.0 * math.cos(a), hy + 10.0 * math.sin(a), 0.12, hz + 0.3, hz + 0.42, "LampWarm", 8)
    # mechanical penthouse + rooftop units
    mb.box(4.0, 4.0, ZT + 0.3, 20.0, D - 4.0, ZT + 4.5, "PanelWhite")
    for k in range(4):
        mb.box(23.0 + k * 4.5, 6.0, ZT + 0.3, 26.5 + k * 4.5, 10.0, ZT + 2.1, "Galv")
    # lobby interior: reception, seating, terrazzo, planters
    mb.box(0.3, 0.3, FZ, W - 0.3, D - 0.3, FZ + 0.01, "Terrazzo")
    cx = W * 0.4
    mb.tint((0.95, 0.95, 0.96))
    mb.box(cx - 5.0, 9.0, FZ, cx + 5.0, 10.0, FZ + 1.1, "PanelWhite")
    mb.tint((1, 1, 1))
    mb.box(cx - 5.1, 8.9, FZ + 1.1, cx + 5.1, 10.1, FZ + 1.16, "Marble")
    mb.box(cx - 6.0, D - 0.6, FZ + 1.0, cx + 6.0, D - 0.3, FZ + 3.4, "WoodMid")
    texts.append(sign_text(coll, "STORMCREST MEDICAL CENTER", (cx, D - 0.62, FZ + 2.4), 0.45, "SignWhite", "HospLobbySign", rot_z=math.pi,
                           extrude=0.01))
    for row in range(3):
        for k in range(8):
            x = 8.0 + k * 0.62
            y = 4.0 + row * 1.8
            mb.tint((0.1, 0.45, 0.5))
            mb.box(x, y, FZ + 0.42, x + 0.55, y + 0.5, FZ + 0.5, "Vinyl")
            mb.box(x, y + 0.45, FZ + 0.5, x + 0.55, y + 0.53, FZ + 0.95, "Vinyl")
            mb.tint((1, 1, 1))
        mb.box(7.9, 4.1 + row * 1.8, FZ, 13.0, 4.3 + row * 1.8, FZ + 0.42, "Chrome")
    for k in range(5):
        mb.cyl(6.0 + k * 11.0, D - 4.0, 0.35, FZ, FZ + FH, "PanelWhite", 16)
    lights += [((x, D / 2, FZ + FH - 0.4), 600.0) for x in (8.0, 20.0, 32.0, 44.0, 54.0)]
    # canopy over the main entrance + signs
    mb.box(cx - 8.0, -6.0, FZ + 3.6, cx + 8.0, 0.0, FZ + 4.0, "PanelWhite")
    for x in (cx - 7.5, cx + 7.5):
        mb.cyl(x, -5.5, 0.2, FZ, FZ + 3.6, "Steel", 12)
    obs.append(mb.build(coll, bevel=0.0))
    texts.append(sign_text(coll, "STORMCREST MEDICAL CENTER", (W / 2, -0.95, ZT - 0.9), 1.3, "SignWhite", "HospName", extrude=0.06))
    texts.append(sign_text(coll, "MAIN ENTRANCE", (cx, -6.05, FZ + 3.8), 0.35, "SignWhite", "HospEntry", extrude=0.01))
    # ER wing (east), drive-through ambulance canopy, treatment bays inside
    er = MB("ERWing")
    ex0, ex1, ey0, ey1, EH = W, W + 32.0, 4.0, D + 6.0, 5.0
    er.box(ex0, ey0 - 0.5, 0.0, ex1 + 0.5, ey1, FZ, "Concrete")
    wall_x(er, ey0, ex0, ex1, FZ, FZ + EH, 0.3, "PanelWhite",
           [(ex0 + 3.0, ex0 + 7.0, FZ, FZ + 3.0), (ex0 + 9.0, ex0 + 15.0, FZ + 1.0, FZ + 3.4), (ex0 + 17.0, ex0 + 23.0, FZ + 1.0, FZ + 3.4),
            (ex0 + 25.0, ex0 + 31.0, FZ + 1.0, FZ + 3.4)], frame="FrameBlack")
    wall_x(er, ey1 - 0.3, ex0, ex1, FZ, FZ + EH, 0.3, "PanelWhite", win_row(ex0, ex1, FZ, 1.6, 3.5, 1.0, 3.0))
    wall_y(er, ex1, ey0, ey1, FZ, FZ + EH, 0.3, "PanelWhite", [(ey0 + 4.0, ey0 + 7.0, FZ, FZ + 3.0)], frame="FrameBlack")
    er.box(ex0, ey0, FZ + EH, ex1 + 0.3, ey1, FZ + EH + 0.4, "PanelWhite")
    er.box(ex0, ey0, FZ, ex1, ey1, FZ + 0.01, "Terrazzo")
    # treatment bays: curtain tracks + beds + nurse station
    for k in range(4):
        bx = ex0 + 4.0 + k * 6.5
        by = ey1 - 4.5
        hospital_bed(er, bx, by)
        er.box(bx - 3.0, by - 2.6, FZ + 2.6, bx + 3.0, by - 2.55, FZ + 2.65, "Chrome")
        er.tint((0.35, 0.6, 0.75))
        er.box(bx - 3.0, by - 2.58, FZ + 0.4, bx - 1.8, by - 2.55, FZ + 2.55, "Fabric")
        er.box(bx + 2.95, by - 2.6, FZ + 0.4, bx + 3.0, by + 2.4, FZ + 2.55, "Fabric")
        er.tint((1, 1, 1))
        lights.append(((bx, by, FZ + EH - 0.4), 250.0))
    er.tint((0.2, 0.45, 0.55))
    er.box(ex0 + 10.0, ey0 + 6.0, FZ, ex0 + 20.0, ey0 + 7.0, FZ + 1.1, "PanelWhite")
    er.tint((1, 1, 1))
    er.box(ex0 + 9.9, ey0 + 5.9, FZ + 1.1, ex0 + 20.1, ey0 + 7.1, FZ + 1.15, "Marble")
    for k in range(4):
        er.box(ex0 + 11.0 + k * 2.4, ey0 + 6.6, FZ + 1.15, ex0 + 11.6 + k * 2.4, ey0 + 6.65, FZ + 1.55, "Screen")
    lights += [((ex0 + 15.0, ey0 + 5.0, FZ + EH - 0.4), 500.0)]
    # canopy
    cy0, cy1 = ey0 - 12.0, ey0
    er.box(ex0 - 2.0, cy0, FZ + 4.6, ex1 + 2.0, cy1, FZ + 5.1, "PanelWhite")
    er.box(ex0 - 2.0, cy0, FZ + 4.5, ex1 + 2.0, cy0 + 0.2, FZ + 4.6, "NeonRed")
    for x in (ex0 + 2.0, ex0 + 16.0, ex1 - 2.0):
        er.cyl(x, cy0 + 0.8, 0.3, 0.0, FZ + 4.6, "Steel", 14)
    for k in range(6):
        lights.append(((ex0 + 3.0 + k * 5.5, (cy0 + cy1) / 2, FZ + 4.3), 180.0))
    obs.append(er.build(coll, bevel=0.0))
    texts.append(sign_text(coll, "EMERGENCY", ((ex0 + ex1) / 2, cy0 - 0.02, FZ + 4.85), 0.9, "NeonRed", "ERSign", extrude=0.04))
    texts.append(sign_text(coll, "H", (W - 1.2, -0.95, ZT - 2.2), 2.4, "NeonBlue", "HospH", extrude=0.06))
    amb = []
    for k in range(2):
        a = ambulance(coll, f"Ambulance{k}")
        a.location = (ex0 + 8.0 + k * 8.0, ey0 - 6.0, 0.0)
        a.rotation_euler.z = math.pi if k == 0 else math.pi * 0.96
        amb.append(a)
    obs += amb + texts
    info = dict(W=W, D=D, ZT=ZT, er=(ex0, ex1, ey0, ey1), canopy=(cy0, cy1), heli=(hx, hy, hz), lobby_desk=(cx, 9.5))
    return obs, lights, info


# ---------------------------------------------------------------------------------------------- school
def school(coll, seed=1):
    R = rng(seed * 29 + 3)
    obs, lights, texts = [], [], []
    W, D, F, FH = 72.0, 16.0, 2, 4.0
    ZT = FZ + F * FH
    mb = MB("School")
    mb.box(-0.5, -0.5, 0.0, W + 0.5, D + 0.5, FZ, "Concrete")
    ent = (W / 2 - 4.0, W / 2 + 4.0)
    for f in range(F):
        z = FZ + f * FH
        ops = win_row(0.0, W, z, 2.4, 3.6, 0.9, 3.1, skip=[ent])
        if f == 0:
            ops += [(ent[0] + 0.5, ent[1] - 0.5, FZ, FZ + 3.2)]
        else:
            ops += [(ent[0] + 0.5, ent[1] - 0.5, z + 0.6, z + 3.4)]
        wall_x(mb, 0.0, 0.0, W, z, z + FH, 0.35, "Brick", ops, frame="TrimWhite")
        wall_x(mb, D - 0.35, 0.0, W, z, z + FH, 0.35, "Brick", win_row(0.0, W, z, 2.4, 3.6, 0.9, 3.1), frame="TrimWhite")
        for x in (0.0, W - 0.35):
            wall_y(mb, x, 0.0, D, z, z + FH, 0.35, "Brick", [], frame="TrimWhite")
        mb.box(0.0, 0.0, z - 0.1, W, D, z + 0.08, "Concrete")
        mb.box(-0.05, -0.08, z + FH - 0.35, W + 0.05, 0.0, z + FH - 0.1, "Limestone")
    mb.box(-0.3, -0.3, ZT, W + 0.3, D + 0.3, ZT + 0.5, "Limestone")
    mb.box(0.0, 0.0, ZT + 0.5, W, D, ZT + 0.55, "Bitumen")
    # entrance portico with columns + pediment block
    mb.box(ent[0] - 1.0, -4.5, 0.0, ent[1] + 1.0, 0.0, FZ + 0.3, "Concrete")
    for k in range(4):
        x = ent[0] - 0.5 + k * (ent[1] - ent[0] + 1.0) / 3
        mb.cyl(x, -3.8, 0.38, FZ + 0.3, ZT - 0.6, "Limestone", 20)
    mb.box(ent[0] - 1.2, -4.6, ZT - 0.6, ent[1] + 1.2, 0.0, ZT + 1.6, "Limestone")
    # interior: corridor wall at y=10, classrooms off it (ground floor), whiteboards, desks
    mb.box(0.35, 0.35, FZ, W - 0.35, D - 0.35, FZ + 0.01, "WoodFloor")
    ci = 0
    for k in range(int((W - 0.7) / 12.0)):
        x0 = 0.35 + k * 12.0
        if x0 < ent[1] + 1.0 and x0 + 12.0 > ent[0] - 1.0:
            continue
        wall_y(mb, x0 + 12.0 - 0.15, 0.35, 10.0, FZ, FZ + FH - 0.1, 0.15, "Plaster", [], glass=False)
        mb.box(x0, 10.0, FZ, x0 + 12.0, 10.15, FZ + FH - 0.1, "Plaster")
        mb.box(x0 + 2.0, 9.95, FZ + 0.9, x0 + 9.0, 10.0, FZ + 2.2, "PanelWhite")
        mb.box(x0 + 1.95, 9.94, FZ + 0.85, x0 + 9.05, 9.96, FZ + 2.25, "Aluminum")
        mb.box(x0 + 9.8, 9.9, FZ + 1.4, x0 + 11.4, 10.0, FZ + 2.4, "Cardboard")
        mb.box(x0 + 1.0, 8.0, FZ, x0 + 2.6, 8.8, FZ + 0.76, "WoodMid")
        for i in range(5):
            for j in range(4):
                dx, dy = x0 + 1.8 + i * 2.0, 1.8 + j * 1.45
                mb.box(dx, dy, FZ + 0.7, dx + 0.75, dy + 0.55, FZ + 0.74, "WoodMid")
                mb.box(dx + 0.05, dy + 0.05, FZ, dx + 0.1, dy + 0.1, FZ + 0.7, "Iron")
                mb.box(dx + 0.65, dy + 0.05, FZ, dx + 0.7, dy + 0.1, FZ + 0.7, "Iron")
                mb.tint(R.choice([(0.1, 0.3, 0.7), (0.85, 0.35, 0.05), (0.1, 0.5, 0.3)]))
                mb.box(dx + 0.15, dy - 0.45, FZ + 0.42, dx + 0.6, dy - 0.05, FZ + 0.46, "Plastic")
                mb.box(dx + 0.15, dy - 0.5, FZ + 0.46, dx + 0.6, dy - 0.46, FZ + 0.85, "Plastic")
                mb.tint((1, 1, 1))
        lights.append(((x0 + 6.0, 5.0, FZ + FH - 0.5), 300.0))
        ci += 1
    # lockers along the corridor
    for x in range(1, int(W) - 1):
        if ent[0] - 1 < x < ent[1] + 1:
            continue
        mb.tint((0.1, 0.25, 0.6))
        mb.box(x, D - 0.75, FZ, x + 0.95, D - 0.35, FZ + 1.9, "Paint")
        mb.tint((1, 1, 1))
    obs.append(mb.build(coll, bevel=0.0))
    texts.append(sign_text(coll, "STORMCREST HIGH SCHOOL", ((ent[0] + ent[1]) / 2, -4.65, ZT + 0.5), 0.7, "SignWhite", "SchoolName",
                           extrude=0.04))
    # gym to the east
    gx0, gx1, gy0, gy1, GH = W + 4.0, W + 40.0, -2.0, 30.0, 11.0
    gm = MB("Gym")
    gm.box(gx0 - 0.4, gy0 - 0.4, 0.0, gx1 + 0.4, gy1 + 0.4, FZ, "Concrete")
    clere = [(x, x + 3.0, FZ + 8.0, FZ + 10.0) for x in [gx0 + 2.0 + 4.0 * k for k in range(8)]]
    wall_x(gm, gy0, gx0, gx1, FZ, FZ + GH, 0.4, "Brick", clere + [(gx0 + 15.0, gx0 + 21.0, FZ, FZ + 3.0)], frame="TrimWhite")
    wall_x(gm, gy1 - 0.4, gx0, gx1, FZ, FZ + GH, 0.4, "Brick", clere, frame="TrimWhite")
    for x in (gx0, gx1 - 0.4):
        wall_y(gm, x, gy0, gy1, FZ, FZ + GH, 0.4, "Brick", [(y, y + 3.0, FZ + 8.0, FZ + 10.0) for y in [gy0 + 2.0 + 4.0 * k for k in range(7)]],
               frame="TrimWhite")
    # bow-string trusses + metal roof
    for k in range(7):
        y = gy0 + 2.0 + k * 4.66
        gm.tube([Vector((gx0, y, FZ + GH)), Vector(((gx0 + gx1) / 2, y, FZ + GH + 2.0)), Vector((gx1, y, FZ + GH))], [0.15] * 3, "Paint", 6)
        gm.tube([Vector((gx0, y, FZ + GH - 0.6)), Vector((gx1, y, FZ + GH - 0.6))], [0.08, 0.08], "Paint", 6)
    n = 12
    arc = [(gx0 - 0.5 + (gx1 - gx0 + 1.0) * i / n, FZ + GH + 2.2 * math.sin(math.pi * i / n)) for i in range(n + 1)]
    for (xa, za), (xb, zb) in zip(arc, arc[1:]):
        gm.face([Vector((xa, gy0 - 0.5, za + 0.2)), Vector((xb, gy0 - 0.5, zb + 0.2)), Vector((xb, gy1 + 0.5, zb + 0.2)),
                 Vector((xa, gy1 + 0.5, za + 0.2))][::-1], "Galv")
        gm.face([Vector((xa, gy0 - 0.5, za + 0.1)), Vector((xb, gy0 - 0.5, zb + 0.1)), Vector((xb, gy1 + 0.5, zb + 0.1)),
                 Vector((xa, gy1 + 0.5, za + 0.1))], "WoodMid")
    for y in (gy0, gy1 - 0.4):
        pts = [Vector((x, y + 0.2, z)) for x, z in arc]
        gm.face(pts + [Vector((gx1, y + 0.2, FZ + GH))], "Brick")
    # court: maple floor, lines, keys, hoops, folded bleachers
    gm.box(gx0, gy0, FZ, gx1, gy1, FZ + 0.02, "WoodFloor")
    cx, cy = (gx0 + gx1) / 2, (gy0 + gy1) / 2
    gm.tint((0.95, 0.95, 0.93))
    hl, hw = 14.0, 7.5
    for (a, b, c, d) in ((cx - hw, cy - hl, cx + hw, cy - hl), (cx - hw, cy + hl, cx + hw, cy + hl), (cx - hw, cy - hl, cx - hw, cy + hl),
                         (cx + hw, cy - hl, cx + hw, cy + hl), (cx - hw, cy, cx + hw, cy)):
        gm.box(min(a, c) - 0.03, min(b, d) - 0.03, FZ + 0.02, max(a, c) + 0.03, max(b, d) + 0.03, FZ + 0.025, "Paint")
    gm.tint((0.6, 0.05, 0.06))
    for s in (-1, 1):
        gm.box(cx - 2.45, cy + s * hl - (5.8 if s > 0 else 0.0), FZ + 0.02, cx + 2.45, cy + s * hl + (0.0 if s > 0 else 5.8), FZ + 0.024, "Paint")
    gm.cyl(cx, cy, 1.8, FZ + 0.02, FZ + 0.024, "Paint", 32)
    gm.tint((1, 1, 1))
    for s in (-1, 1):
        yb = cy + s * (hl - 1.2)
        gm.box(cx - 0.9, yb - 0.02, FZ + 2.9, cx + 0.9, yb + 0.02, FZ + 3.95, "Glass")
        gm.box(cx - 0.9, yb - 0.03, FZ + 2.88, cx + 0.9, yb + 0.03, FZ + 2.92, "PanelWhite")
        gm.tube([Vector((cx, yb - s * 0.05, FZ + 3.05)), Vector((cx, yb - s * 0.5, FZ + 3.05))], [0.02, 0.02], "Iron", 6)
        ring = [Vector((cx + 0.23 * math.cos(2 * math.pi * k / 16), yb - s * 0.38 + 0.23 * math.sin(2 * math.pi * k / 16), FZ + 3.05))
                for k in range(17)]
        gm.tint((0.95, 0.4, 0.05))
        gm.tube(ring, [0.01] * 17, "Paint", 6, cap=False)
        gm.tint((1, 1, 1))
        gm.tube([Vector((cx, yb + s * 0.02, FZ + 3.4)), Vector((cx, yb + s * 0.02, FZ + 8.0)), Vector((cx, yb + s * 2.0, FZ + 9.5))],
                [0.06] * 3, "Steel", 8)
    for k in range(6):
        x = gx0 + 0.6 + k * 0.45
        gm.box(gx0 + 0.4, gy0 + 3.0, FZ + k * 0.45, x + 0.45, gy1 - 3.0, FZ + k * 0.45 + 0.45, "WoodMid")
    gm.tint((0.6, 0.05, 0.06))
    gm.box(gx1 - 0.45, cy - 5.0, FZ + 5.0, gx1 - 0.4, cy + 5.0, FZ + 7.0, "Paint")
    gm.tint((1, 1, 1))
    for i in range(3):
        for j in range(4):
            lights.append(((gx0 + 6.0 + i * 12.0, gy0 + 4.0 + j * 8.0, FZ + GH - 1.0), 700.0))
    obs.append(gm.build(coll, bevel=0.0))
    texts.append(sign_text(coll, "STORMS", (gx1 - 0.47, cy, FZ + 6.0), 1.1, "SignWhite", "GymBanner", rot_z=-math.pi / 2, extrude=0.01))
    texts.append(sign_text(coll, "HOME OF THE STORMS", ((gx0 + gx1) / 2, gy0 - 0.45, FZ + GH - 3.6), 1.0, "SignWhite", "GymName",
                           extrude=0.04))
    # sports field behind: track + football field + bleachers + press box + lights
    fl = MB("Field")
    fx, fy = W / 2 + 10.0, D + 62.0
    rr, st, tw = 36.5, 42.2, 9.8
    nn = 40

    def oval(r):
        pts = []
        for k in range(nn + 1):
            a = -math.pi / 2 + math.pi * k / nn
            pts.append((fx + st + r * math.cos(a), fy + r * math.sin(a)))
        for k in range(nn + 1):
            a = math.pi / 2 + math.pi * k / nn
            pts.append((fx - st + r * math.cos(a), fy + r * math.sin(a)))
        return pts
    inner, outer = oval(rr), oval(rr + tw)
    for k in range(len(inner)):
        kk = (k + 1) % len(inner)
        fl.face([Vector((inner[k][0], inner[k][1], 0.02)), Vector((outer[k][0], outer[k][1], 0.02)),
                 Vector((outer[kk][0], outer[kk][1], 0.02)), Vector((inner[kk][0], inner[kk][1], 0.02))][::-1], "Track")
    fl.tint((0.95, 0.95, 0.93))
    for lane in range(1, 8):
        r = rr + lane * tw / 8
        o = oval(r)
        for k in range(len(o)):
            kk = (k + 1) % len(o)
            a, b = Vector((o[k][0], o[k][1], 0.025)), Vector((o[kk][0], o[kk][1], 0.025))
            d = (b - a)
            if d.length < 1e-3:
                continue
            nrm = Vector((-d.y, d.x, 0)).normalized() * 0.025
            fl.face([a - nrm, b - nrm, b + nrm, a + nrm], "Paint")
    fl.tint((1, 1, 1))
    for k in range(10):
        x0 = fx - 50.0 + k * 10.0
        fl.tint((1.0, 1.0, 1.0) if k % 2 else (0.82, 0.88, 0.8))
        fl.box(x0, fy - 24.4, 0.0, x0 + 10.0, fy + 24.4, 0.02, "Turf")
    fl.tint((0.95, 0.95, 0.93))
    for k in range(11):
        x = fx - 50.0 + k * 10.0
        fl.box(x - 0.06, fy - 24.4, 0.02, x + 0.06, fy + 24.4, 0.025, "Paint")
    for s in (-1, 1):
        fl.box(fx - 50.0, fy + s * 24.4 - 0.06, 0.02, fx + 50.0, fy + s * 24.4 + 0.06, 0.025, "Paint")
    fl.tint((1, 1, 1))
    for s in (-1, 1):
        xg = fx + s * 55.0
        fl.cyl(xg, fy, 0.12, 0.0, 3.05, "PaintYellow", 10)
        fl.box(xg - 0.08, fy - 2.82, 3.0, xg + 0.08, fy + 2.82, 3.1, "PaintYellow")
        for y in (-2.82, 2.82):
            fl.cyl(xg, fy + y, 0.06, 3.05, 9.0, "PaintYellow", 8)
    # home bleachers (aluminium stepped) + press box
    by0 = fy + rr + tw + 2.0
    for k in range(12):
        fl.box(fx - 40.0, by0 + k * 0.8, 0.0, fx + 40.0, by0 + k * 0.8 + 0.8, 0.4 + k * 0.45, "Galv")
        fl.box(fx - 40.0, by0 + k * 0.8 + 0.1, 0.4 + k * 0.45, fx + 40.0, by0 + k * 0.8 + 0.45, 0.45 + k * 0.45 + 0.05, "Aluminum")
    fl.box(fx - 10.0, by0 + 9.6, 5.8, fx + 10.0, by0 + 13.0, 9.0, "PanelWhite")
    fl.box(fx - 9.8, by0 + 9.58, 6.6, fx + 9.8, by0 + 9.62, 8.4, "Glass")
    fl.tint((0.6, 0.05, 0.06))
    fl.box(fx - 10.2, by0 + 9.4, 9.0, fx + 10.2, by0 + 13.2, 9.4, "Paint")
    fl.tint((1, 1, 1))
    for s in (-1, 1):
        for xx in (fx - 35.0, fx + 35.0):
            yy = fy + s * (rr + tw + 6.0 if s > 0 else rr + tw + 1.5)
            fl.cyl(xx, yy, 0.35, 0.0, 24.0, "Galv", 12)
            fl.box(xx - 2.5, yy - 0.3, 24.0, xx + 2.5, yy + 0.3, 26.5, "Galv")
            for i in range(4):
                for j in range(2):
                    fl.box(xx - 2.2 + i * 1.15, yy - 0.35 - 0.02 * s, 24.3 + j * 1.1, xx - 1.3 + i * 1.15, yy - 0.3, 25.2 + j * 1.1, "LampCool")
    # scoreboard
    fl.box(fx + st + rr + tw + 4.0, fy - 6.0, 4.0, fx + st + rr + tw + 4.5, fy + 6.0, 9.0, "BlackGloss")
    for y in (fy - 4.0, fy + 4.0):
        fl.cyl(fx + st + rr + tw + 4.6, y, 0.2, 0.0, 4.0, "Steel", 10)
    obs.append(fl.build(coll, bevel=0.0))
    texts.append(sign_text(coll, "HOME 14  GUEST 7", (fx + st + rr + tw + 3.98, fy, 6.5), 1.1, "LampWarm", "FieldScore", rot_z=math.pi / 2,
                           extrude=0.01))
    texts.append(sign_text(coll, "STORMS", (fx, by0 + 9.38, 9.2), 0.8, "SignWhite", "PressBox", extrude=0.01))
    # buses at the loop
    buses = []
    for k in range(4):
        b, t = school_bus(coll, f"Bus{k}")
        b.location = (8.0 + k * 3.4, -14.0, 0.0)
        b.rotation_euler.z = 0.0
        buses += [b, t]
    # flagpole
    fp = MB("Flag")
    fp.cyl(ent[0] - 8.0, -8.0, 0.08, 0.0, 12.0, "Aluminum", 10)
    fp.tint((0.6, 0.05, 0.06))
    fp.box(ent[0] - 7.95, -8.01, 10.2, ent[0] - 5.6, -7.99, 11.8, "Canvas")
    fp.tint((1, 1, 1))
    obs.append(fp.build(coll))
    obs += buses + texts
    info = dict(W=W, D=D, ZT=ZT, ent=ent, gym=(gx0, gx1, gy0, gy1, GH), field=(fx, fy, rr, st, tw), bleach=by0)
    return obs, lights, info
