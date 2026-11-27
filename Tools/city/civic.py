"""Civic buildings: fire station (brick, three apparatus bays with glazed sectional doors, hose tower, engine inside)
and police station (two storeys of concrete and glass, lobby with a front desk, cruisers in the lot).

Local frame like the blocks: street facade at y=0 facing -Y, x 0..W, ground z=0.
"""
import math

from mathutils import Vector

import furniture as FU
from block import sign_text
from house_spanish import T, Op, fbox, wall, window
from house import side_frame
from kit import MB, place, rng


# ----------------------------------------------------------------------------------- vehicles
def _wheel(mb, x, y, r=0.5, w=0.3):
    mb.tube([Vector((x - w / 2, y, r)), Vector((x + w / 2, y, r))], [r, r], "Rubber", 18)
    s = 1 if x > 0 else -1
    mb.tube([Vector((x + s * w / 2, y, r)), Vector((x + s * (w / 2 + 0.01), y, r))], [r * 0.6, r * 0.6], "Chrome", 14)


def fire_engine(coll, name, R):
    """Pumper engine, ~10 m, front toward -y. Red body, white cab roof, roll-up compartments, ladder rack, light bar."""
    mb = MB(name)
    L, Wd = 10.0, 2.5
    hw = Wd / 2
    mb.tint((1, 1, 1))
    # chassis + wheels
    mb.box(-hw + 0.2, -L / 2 + 0.4, 0.45, hw - 0.2, L / 2 - 0.3, 0.75, "BlackGloss")
    for y in (-L / 2 + 1.5, L / 2 - 2.6, L / 2 - 1.4):
        for s in (-1, 1):
            _wheel(mb, s * (hw - 0.2), y, 0.52, 0.32 if y < 0 else 0.6)
    # cab
    cy0, cy1 = -L / 2, -L / 2 + 2.6
    mb.box(-hw, cy0, 0.75, hw, cy1, 2.9, "TractorRed")
    mb.box(-hw, cy0, 2.9, hw, cy1, 3.05, "TrimWhite")
    mb.box(-hw + 0.1, cy0 - 0.02, 1.8, hw - 0.1, cy0 + 0.05, 2.75, "Glass")
    for s in (-1, 1):
        mb.box(s * hw - 0.02 * s - (0.03 if s > 0 else 0), cy0 + 0.25, 1.8, s * hw + (0.0 if s > 0 else 0.03), cy0 + 1.2, 2.7, "Glass")
        mb.box(s * hw - (0.03 if s > 0 else 0), cy0 + 1.4, 1.8, s * hw + (0.0 if s > 0 else 0.03), cy0 + 2.4, 2.7, "Glass")
    mb.box(-hw - 0.05, cy0 - 0.25, 0.55, hw + 0.05, cy0, 0.95, "Chrome")
    mb.box(-hw + 0.2, cy0 - 0.03, 1.0, hw - 0.2, cy0, 1.6, "Chrome")
    for x in (-hw + 0.35, hw - 0.35):
        mb.box(x - 0.18, cy0 - 0.03, 1.1, x + 0.18, cy0, 1.35, "LampWarm")
    # light bar + beacons
    mb.box(-hw + 0.15, cy0 + 0.3, 3.05, hw - 0.15, cy0 + 0.65, 3.22, "BlackGloss")
    for k in range(6):
        x = -hw + 0.3 + k * (Wd - 0.6) / 5
        mb.box(x - 0.15, cy0 + 0.32, 3.08, x + 0.15, cy0 + 0.63, 3.2, "NeonRed" if k % 2 == 0 else "TrimWhite")
    # body with roll-up compartments (aluminium shutter bands)
    by0 = cy1 + 0.05
    mb.box(-hw, by0, 0.75, hw, L / 2, 2.6, "TractorRed")
    nc = 4
    for s in (-1, 1):
        for k in range(nc):
            y0 = by0 + 0.2 + k * (L / 2 - by0 - 0.4) / nc
            y1 = y0 + (L / 2 - by0 - 0.4) / nc - 0.12
            xo = s * hw + 0.01 * s
            for j in range(16):
                z = 0.95 + j * 0.095
                mb.box(min(xo, xo + s * 0.02), y0, z, max(xo, xo + s * 0.02), y1, z + 0.08, "Aluminum")
    mb.tint((1, 1, 1))
    mb.box(-hw - 0.01, by0, 2.0, hw + 0.01, L / 2, 2.12, "TrimWhite")
    mb.box(-hw - 0.012, cy0, 1.5, hw + 0.012, cy1, 1.62, "TrimWhite")
    # hose bed + ladder rack on top
    mb.box(-hw + 0.1, by0 + 2.0, 2.6, hw - 0.1, L / 2 - 0.1, 2.75, "Aluminum")
    for k in range(5):
        mb.tint(R.choice([(0.9, 0.85, 0.2), (0.9, 0.9, 0.85), (0.2, 0.35, 0.8)]))
        mb.box(-hw + 0.2 + k * 0.42, by0 + 2.1, 2.75, -hw + 0.58 + k * 0.42, L / 2 - 0.2, 2.95, "Canvas")
    mb.tint((1, 1, 1))
    for s in (-1, 1):
        x = s * (hw - 0.15)
        mb.box(x - 0.04, by0 - 0.2, 3.05, x + 0.04, L / 2 + 0.3, 3.12, "Aluminum")
    for k in range(int((L / 2 - by0 + 0.5) / 0.35)):
        y = by0 - 0.15 + k * 0.35
        mb.box(-hw + 0.15, y, 3.06, hw - 0.15, y + 0.04, 3.1, "Aluminum")
    for y in (by0 + 0.5, L / 2 - 0.4):
        for s in (-1, 1):
            mb.box(s * (hw - 0.15) - 0.05, y - 0.05, 2.6, s * (hw - 0.15) + 0.05, y + 0.05, 3.05, "Aluminum")
    # rear: step, tail lights
    mb.box(-hw, L / 2 - 0.05, 0.5, hw, L / 2 + 0.35, 0.6, "Aluminum")
    for x in (-hw + 0.25, hw - 0.25):
        mb.box(x - 0.15, L / 2, 1.0, x + 0.15, L / 2 + 0.02, 1.4, "NeonRed")
    ob = mb.build(coll, bevel=0.01)
    return ob


def cruiser(coll, name, R):
    """Police sedan, ~5 m, front toward -y. Black body, white doors, light bar."""
    mb = MB(name)
    L, Wd = 5.0, 1.9
    hw = Wd / 2
    for y in (-L / 2 + 0.85, L / 2 - 0.95):
        for s in (-1, 1):
            _wheel(mb, s * (hw - 0.12), y, 0.34, 0.24)
    mb.tint((0.03, 0.03, 0.035))
    mb.box(-hw, -L / 2, 0.3, hw, L / 2, 0.85, "TractorRed")
    mb.tint((0.95, 0.95, 0.95))
    for s in (-1, 1):
        mb.box(s * hw - (0.01 if s > 0 else -0.0) - (0 if s > 0 else 0.01), -0.9, 0.35, s * hw + (0.01 if s > 0 else 0.0), 1.0, 0.86, "TractorRed")
    mb.tint((0.03, 0.03, 0.035))
    # greenhouse: tapered cabin
    pts_b = [(-hw + 0.05, -0.75), (hw - 0.05, -0.75), (hw - 0.05, 1.35), (-hw + 0.05, 1.35)]
    pts_t = [(-hw + 0.2, -0.25), (hw - 0.2, -0.25), (hw - 0.2, 0.95), (-hw + 0.2, 0.95)]
    zb, zt = 0.85, 1.42
    for i in range(4):
        a, b = pts_b[i], pts_b[(i + 1) % 4]
        c, d = pts_t[(i + 1) % 4], pts_t[i]
        mb.face([(a[0], a[1], zb), (b[0], b[1], zb), (c[0], c[1], zt), (d[0], d[1], zt)], "Glass")
    mb.face([(p[0], p[1], zt) for p in pts_t], "TractorRed")
    mb.tint((1, 1, 1))
    mb.box(-hw + 0.25, 0.0, zt, hw - 0.25, 0.35, zt + 0.12, "BlackGloss")
    mb.box(-hw + 0.3, 0.02, zt + 0.02, -0.02, 0.33, zt + 0.11, "NeonRed")
    mb.box(0.02, 0.02, zt + 0.02, hw - 0.3, 0.33, zt + 0.11, "NeonBlue")
    mb.box(-hw - 0.02, -L / 2 - 0.05, 0.35, hw + 0.02, -L / 2 + 0.1, 0.55, "BlackGloss")
    mb.box(-hw - 0.02, L / 2 - 0.1, 0.35, hw + 0.02, L / 2 + 0.05, 0.55, "BlackGloss")
    for x in (-hw + 0.25, hw - 0.25):
        mb.box(x - 0.18, -L / 2 - 0.01, 0.62, x + 0.18, -L / 2, 0.72, "LampWarm")
        mb.box(x - 0.2, L / 2, 0.62, x + 0.2, L / 2 + 0.01, 0.75, "NeonRed")
    mb.box(-0.6, -L / 2 - 0.4, 0.3, 0.6, -L / 2 - 0.05, 0.7, "BlackGloss")   # push bar
    ob = mb.build(coll, bevel=0.01)
    return ob


# ----------------------------------------------------------------------------------- fire station
def fire_station(coll, seed=1, number=7):
    R = rng(seed * 4241 + 1)
    W, D = 26.0, 20.0
    Z1, ZE = 5.2, 8.8
    BAYS = 3
    bw, bh = 4.3, 4.4
    bayx = [1.0 + k * 5.0 for k in range(BAYS)]
    shell, trim, deco = MB("FShell"), MB("FTrim"), MB("FDeco")
    lights = []
    obs = []
    tint = R.choice([(1, 1, 1), (0.9, 0.85, 0.8)])
    open_bay = 1
    for side in ("S", "N", "W", "E"):
        F, L, conv = side_frame(side, W, D)
        ops0, ops1 = [], []
        if side == "S":
            for k, x in enumerate(bayx):
                ops0.append(Op(x, x + bw, 0.0, bh, 0.0, "bay"))
            ops0.append(Op(17.5, 19.0, 0.15, 2.5, 0.0, "door"))
            ops0.append(Op(20.2, 24.8, 1.0, 3.6, 0.0, "window"))
            for k in range(6):
                x = 1.2 + k * 4.1
                ops1.append(Op(x, x + 1.6, Z1 + 0.9, Z1 + 2.7, 0.0, "window"))
        elif side == "N":
            a, b = conv(bayx[0], bayx[0] + bw)
            ops0.append(Op(a, b, 0.0, bh, 0.0, "bay"))
            for k in range(5):
                x = 1.5 + k * 4.8
                ops1.append(Op(x, x + 1.4, Z1 + 0.9, Z1 + 2.7, 0.0, "window"))
        elif side == "E":
            for k in range(3):
                y = 2.0 + k * 5.5
                ops0.append(Op(y, y + 1.6, 1.0, 3.4, 0.0, "window"))
                ops1.append(Op(y, y + 1.6, Z1 + 0.9, Z1 + 2.7, 0.0, "window"))
        else:
            for k in range(3):
                y = 2.5 + k * 5.5
                ops0.append(Op(y, y + 1.2, 2.6, 4.0, 0.0, "window"))
                ops1.append(Op(y, y + 1.4, Z1 + 0.9, Z1 + 2.7, 0.0, "window"))
        shell.tint(tint)
        wall(shell, F, L, 0.0, Z1, 0.0, T, ops0, "Brick", "Paint")
        wall(shell, F, L, Z1, ZE + 0.8, 0.0, T, ops1, "Brick", "Paint")
        shell.tint((1, 1, 1))
        ext = (-0.05, L + 0.05) if side in "SN" else (-T - 0.05, L + T + 0.05)
        fbox(deco, F, ext[0], ext[1], -0.08, 0.0, Z1 - 0.3, Z1 + 0.05, "Limestone")
        fbox(deco, F, ext[0] - 0.05, ext[1] + 0.05, -0.15, 0.0, ZE + 0.6, ZE + 0.9, "Limestone")
        fbox(deco, F, ext[0], ext[1], -0.05, 0.0, 0.0, 0.45, "Limestone")
        for o in ops0 + ops1:
            if o.kind == "bay":
                # glazed sectional door: open one rolls up under the ceiling
                fbox(trim, F, o.a - 0.15, o.a, -0.05, 0.05, 0.0, o.z1 + 0.15, "TractorRed")
                fbox(trim, F, o.b, o.b + 0.15, -0.05, 0.05, 0.0, o.z1 + 0.15, "TractorRed")
                fbox(trim, F, o.a - 0.15, o.b + 0.15, -0.05, 0.05, o.z1, o.z1 + 0.15, "TractorRed")
                is_open = side == "S" and abs(o.a - bayx[open_bay]) < 0.01
                if is_open:
                    fbox(trim, F, o.a, o.b, 0.1, 0.18, o.z1 - 0.5, o.z1, "PanelWhite")
                    continue
                npan = 5
                for j in range(npan):
                    z0 = j * o.z1 / npan
                    z1 = z0 + o.z1 / npan - 0.02
                    fbox(trim, F, o.a, o.b, 0.08, 0.14, z0, z1, "PanelWhite")
                    if j == 3:
                        nw = 6
                        for i in range(nw):
                            t0 = o.a + 0.1 + i * (o.b - o.a - 0.2) / nw
                            fbox(trim, F, t0 + 0.04, t0 + (o.b - o.a - 0.2) / nw - 0.04, 0.06, 0.08, z0 + 0.15, z1 - 0.15, "Glass")
            elif o.kind == "door":
                fbox(trim, F, o.a, o.b, 0.1, 0.15, o.z0, o.z1, "TractorRed")
                fbox(trim, F, o.a + 0.3, o.b - 0.3, 0.09, 0.1, o.z0 + 1.2, o.z1 - 0.2, "Glass")
            else:
                window(trim, F, o, 0.1, "TrimWhite", (0.6, 0.5))
                fbox(deco, F, o.a - 0.1, o.b + 0.1, -0.08, 0.0, o.z0 - 0.12, o.z0, "Limestone")
                fbox(deco, F, o.a - 0.05, o.b + 0.05, -0.04, 0.0, o.z1, o.z1 + 0.25, "Limestone")
    # floors
    shell.box(-0.05, -0.05, -0.02, W + 0.05, D + 0.05, 0.02, "Concrete")
    shell.box(T, T, Z1 - 0.3, W - T, D - T, Z1, "Concrete", mats={"z-": "CeilTile", "z+": "Carpet"})
    shell.box(T, T, ZE - 0.3, W - T, D - T, ZE, "Concrete", mats={"z-": "CeilTile"})
    shell.box(T, T, ZE, W - T, D - T, ZE + 0.08, "Bitumen")
    # partition: apparatus bay | offices (x 16)
    shell.box(16.0, T, 0.02, 16.15, 6.0, Z1 - 0.3, "Paint")
    shell.box(16.0, 7.0, 0.02, 16.15, D - T, Z1 - 0.3, "Paint")
    shell.box(16.0, 6.0, 2.2, 16.15, 7.0, Z1 - 0.3, "Paint")
    trim.box(15.98, 5.95, 0.02, 16.17, 6.0, 2.25, "TrimWhite")
    trim.box(15.98, 7.0, 0.02, 16.17, 7.05, 2.25, "TrimWhite")
    # hose tower at the back-east corner
    hx0, hy0, hx1, hy1 = W - 6.0, D - 6.0, W, D
    HT = 17.0
    shell.tint(tint)
    for (x0, y0, x1, y1) in ((hx0, hy1 - T, hx1, hy1), (hx1 - T, hy0, hx1, hy1), (hx0, hy0, hx0 + T, hy1), (hx0, hy0, hx1, hy0 + T)):
        shell.box(x0, y0, ZE + 0.8, x1, y1, HT, "Brick")
    shell.tint((1, 1, 1))
    for z in (ZE + 3.0, ZE + 6.0):
        deco.box(hx0 + 2.4, hy0 - 0.02, z, hx0 + 3.6, hy0 + T + 0.02, z + 1.4, "Glass")
        deco.box(hx0 - 0.02, hy0 + 2.4, z, hx0 + T + 0.02, hy0 + 3.6, z + 1.4, "Glass")
    deco.box(hx0 - 0.15, hy0 - 0.15, HT, hx1 + 0.15, hy1 + 0.15, HT + 0.35, "Limestone")
    deco.box(hx0 + 0.3, hy0 + 0.3, HT + 0.35, hx1 - 0.3, hy1 - 0.3, HT + 1.6, "Limestone")
    deco.box(hx0 + 0.6, hy0 + 0.6, HT + 1.6, hx1 - 0.6, hy1 - 0.6, HT + 1.75, "Limestone")
    deco.cyl((hx0 + hx1) / 2, (hy0 + hy1) / 2, 0.06, HT + 1.75, HT + 4.5, "Steel", 8)
    deco.cyl((hx0 + hx1) / 2, (hy0 + hy1) / 2, 0.25, HT + 4.5, HT + 4.8, "WarnRed", 12)
    lights.append((((hx0 + hx1) / 2, (hy0 + hy1) / 2, HT + 5.0), 20.0, "WarnRed"))
    # parapet details, emblem, name
    deco.tint((0.75, 0.08, 0.06))
    deco.box(-0.06, -0.12, Z1 + 3.3, W + 0.06, -0.05, Z1 + 3.42, "Paint")
    deco.tint((1, 1, 1))
    deco.box(2.0, -0.4, bh + 0.25, 15.5, 0.0, bh + 0.32, "Steel")
    # apron + bollards + flag
    ap = MB("FApron")
    ap.box(-1.0, -14.0, -0.03, W + 1.0, 0.0, 0.01, "Concrete")
    for k in range(BAYS + 1):
        x = bayx[0] - 0.4 + k * 5.0
        if k == BAYS:
            x = bayx[-1] + bw + 0.4
        ap.tint((0.95, 0.75, 0.1))
        ap.cyl(x, -0.5, 0.12, 0.0, 1.1, "Paint", 12)
        ap.tint((1, 1, 1))
    for k in range(BAYS):
        x = bayx[k] + bw / 2
        ap.box(x - 0.06, -13.5, 0.01, x + 0.06, -0.8, 0.015, "PaintYellow")
    ap.cyl(W - 1.0, -12.0, 0.05, 0.0, 9.0, "Chrome", 10)
    ap.tint((0.2, 0.3, 0.7))
    ap.face([(W - 0.95, -12.0, 8.9), (W + 0.8, -12.0, 8.7), (W + 0.8, -12.0, 7.8), (W - 0.95, -12.0, 7.95)], "Canvas")
    ap.tint((1, 1, 1))
    obs.append(ap.build(coll))
    # interior: engines, turnout lockers, hose rack, office furniture, lights
    eng = []
    for k, x in enumerate(bayx):
        if k == 2:
            continue
        e = fire_engine(coll, f"Engine{number}_{k}", R)
        yb = 5.6 if k != open_bay else 4.2
        place(e, x + bw / 2, yb, 0.02, 0)
        eng.append(e)
    obs += eng
    lk = MB("Lockers")
    for k in range(10):
        x = bayx[2] + 0.2 + (k % 5) * 0.8
        y = D - T - 0.6 - (k // 5) * 3.4
        lk.box(x, y, 0.02, x + 0.75, y + 0.55, 2.0, "Steel")
        lk.tint((0.65, 0.55, 0.3))
        lk.box(x + 0.12, y + 0.05, 0.8, x + 0.63, y + 0.4, 1.7, "Canvas")
        lk.tint((0.95, 0.7, 0.1))
        lk.box(x + 0.12, y + 0.04, 1.1, x + 0.63, y + 0.05, 1.18, "Paint")
        lk.box(x + 0.12, y + 0.04, 1.4, x + 0.63, y + 0.05, 1.48, "Paint")
        lk.tint((0.1, 0.1, 0.1) if k % 3 else (0.85, 0.1, 0.05))
        lk.cyl(x + 0.375, y + 0.3, 0.17, 1.75, 1.95, "Paint", 14)
        lk.tint((0.15, 0.13, 0.1))
        lk.box(x + 0.15, y + 0.1, 0.02, x + 0.35, y + 0.4, 0.4, "Paint")
        lk.box(x + 0.4, y + 0.1, 0.02, x + 0.6, y + 0.4, 0.4, "Paint")
        lk.tint((1, 1, 1))
    for k in range(6):
        lk.tint((0.9, 0.85, 0.75) if k % 2 else (0.95, 0.75, 0.15))
        lk.tube([Vector((bayx[2] + 0.5, 1.2 + k * 0.3, 0.6)), Vector((bayx[2] + 3.8, 1.2 + k * 0.3, 0.6))], [0.13, 0.13], "Canvas", 12)
    lk.tint((1, 1, 1))
    obs.append(lk.build(coll, bevel=0.004))
    for gx in range(3):
        for gy in range(3):
            x = 2.5 + gx * 5.0
            y = 3.0 + gy * 6.0
            pm = MB(f"FL{gx}{gy}")
            pm.box(-0.8, -0.12, -0.05, 0.8, 0.12, 0.0, "LightPanel")
            ob = pm.build(coll)
            place(ob, x, y, Z1 - 0.3)
            obs.append(ob)
            obs.append(FU.light(coll, None, (x, y, Z1 - 0.6), 120.0, color=(0.9, 0.95, 1.0), name=f"FBL{gx}{gy}"))
    # day room / office to the east
    for k in range(2):
        obs.append(FU.light(coll, None, (20.5, 4.0 + k * 9.0, Z1 - 0.6), 70.0, name=f"FOL{k}"))
    sf = FU.sofa(coll, "FSofa", 2.4, 0.95, "Leather")
    place(sf, 21.0, 11.0, 0.02, 180)
    obs.append(sf)
    tv = FU.tv(coll, "FTV", 1.6)
    place(tv, 21.0, 7.0, 1.3, 0)
    obs.append(tv)
    tb = MB("FTable")
    tb.box(-1.4, -0.5, 0.72, 1.4, 0.5, 0.76, "WoodMid")
    for (sx, sy) in ((-1.3, -0.45), (1.25, -0.45), (-1.3, 0.4), (1.25, 0.4)):
        tb.box(sx, sy, 0.0, sx + 0.05, sy + 0.05, 0.72, "Steel")
    ob = tb.build(coll, bevel=0.003)
    place(ob, 21.0, 16.0, 0.02)
    obs.append(ob)
    for k in range(3):
        for s in (-1, 1):
            ch = FU.chair(coll, f"FCh{k}{s}")
            place(ch, 20.0 + k * 1.0, 16.0 + s * 0.75, 0.02, 0 if s < 0 else 180)
            obs.append(ch)
    obs += [shell.build(coll, bevel=0.01), trim.build(coll, bevel=0.004), deco.build(coll, bevel=0.006)]
    obs.append(sign_text(coll, f"FIRE STATION {number}", (8.0, -0.1, Z1 + 1.0), 0.6, "TrimWhite", f"FSign{number}", extrude=0.04))
    obs.append(sign_text(coll, f"{number}", (W - 3.0, hy0 - 0.03, HT - 1.6), 1.4, "TrimWhite", f"FNum{number}", extrude=0.05))
    lights.append(((bayx[open_bay] + bw / 2, -1.0, bh), 50.0, None))
    info = dict(W=W, D=D, Z1=Z1, ZE=ZE, bays=bayx, bw=bw, open_bay=open_bay, tower=(hx0, hy0, hx1, hy1, HT))
    return obs, lights, info


# ----------------------------------------------------------------------------------- police station
def police_station(coll, seed=1):
    R = rng(seed * 6007 + 5)
    W, D = 30.0, 18.0
    Z1, ZE = 4.4, 8.2
    shell, trim, deco = MB("PShell"), MB("PTrim"), MB("PDeco")
    lights, obs = [], []
    ex0, ex1 = W / 2 - 3.0, W / 2 + 3.0
    for side in ("S", "N", "W", "E"):
        F, L, conv = side_frame(side, W, D)
        ops0, ops1 = [], []
        if side == "S":
            ops0.append(Op(ex0, ex1, 0.15, 3.6, 0.0, "entry"))
            for x in (2.0, 6.5, 20.5, 25.0):
                ops0.append(Op(x, x + 3.2, 1.0, 3.4, 0.0, "window"))
            n = 9
            for k in range(n):
                x = 1.0 + k * (W - 2.0) / n
                ops1.append(Op(x + 0.15, x + (W - 2.0) / n - 0.15, Z1 + 0.6, Z1 + 3.0, 0.0, "band"))
        elif side == "N":
            ops0.append(Op(L / 2 - 0.6, L / 2 + 0.6, 0.15, 2.4, 0.0, "door"))
            for k in range(6):
                x = 1.5 + k * 4.6
                ops1.append(Op(x, x + 2.0, Z1 + 1.0, Z1 + 2.6, 0.0, "window"))
        else:
            for k in range(3):
                y = 2.0 + k * 5.0
                ops0.append(Op(y, y + 2.4, 1.0, 3.2, 0.0, "window"))
                ops1.append(Op(y, y + 2.4, Z1 + 0.8, Z1 + 3.0, 0.0, "window"))
        shell.tint((0.78, 0.77, 0.74))
        wall(shell, F, L, 0.0, Z1, 0.0, T, ops0, "Concrete", "Paint")
        wall(shell, F, L, Z1, ZE + 0.6, 0.0, T, ops1, "Concrete", "Paint")
        shell.tint((1, 1, 1))
        for o in ops0 + ops1:
            if o.kind == "entry":
                from block import storefront
                storefront(trim, F, o, 0.15, "FrameBlack", True)
                storefront(trim, F, o, 0.15, "FrameBlack", False)
            elif o.kind == "door":
                fbox(trim, F, o.a, o.b, 0.1, 0.15, o.z0, o.z1, "Steel")
            else:
                window(trim, F, o, 0.08, "FrameBlack", (9.0, 9.0) if o.kind == "band" else (1.2, 9.0))
                if o.kind == "band":
                    for t in (o.a - 0.15, o.b):
                        fbox(deco, F, t, t + 0.15, -0.5, 0.0, Z1 + 0.3, ZE + 0.3, "PanelWhite")
        ext = (-0.05, L + 0.05) if side in "SN" else (-T - 0.05, L + T + 0.05)
        fbox(deco, F, ext[0], ext[1], -0.1, 0.0, ZE + 0.2, ZE + 0.7, "PanelWhite")
        fbox(deco, F, ext[0], ext[1], -0.06, 0.0, Z1 - 0.15, Z1 + 0.3, "PanelWhite")
    shell.box(-0.05, -0.05, -0.02, W + 0.05, D + 0.05, 0.15, "Concrete")
    shell.box(T, T, 0.12, W - T, D - T, 0.15, "Terrazzo")
    shell.box(T, T, Z1 - 0.3, W - T, D - T, Z1, "Concrete", mats={"z-": "CeilTile", "z+": "Carpet"})
    shell.box(T, T, ZE - 0.3, W - T, D - T, ZE, "Concrete", mats={"z-": "CeilTile"})
    shell.box(T, T, ZE, W - T, D - T, ZE + 0.08, "Bitumen")
    # lobby: partition with a glazed front desk across the depth at y 8
    shell.box(T, 8.0, 0.15, W - T, 8.15, Z1 - 0.3, "Paint")
    deco.box(ex0 - 1.0, 7.2, 0.15, ex1 + 1.0, 8.0, 1.1, "WoodMid")
    deco.box(ex0 - 1.05, 7.15, 1.1, ex1 + 1.05, 8.0, 1.15, "Granite")
    deco.box(ex0 - 1.0, 7.25, 1.15, ex1 + 1.0, 7.3, 2.6, "Glass")
    for x in (ex0 - 1.0, W / 2, ex1 + 1.0):
        deco.box(x - 0.03, 7.22, 1.15, x + 0.03, 7.33, 2.6, "FrameBlack")
    deco.box(ex0 - 1.0, 7.2, 2.6, ex1 + 1.0, 8.0, 3.2, "Paint")
    for k in range(6):
        ch = FU.chair(coll, f"PWait{k}")
        place(ch, 2.5 + k * 0.7, 6.8, 0.15, 180)
        obs.append(ch)
        ch = FU.chair(coll, f"PWaitE{k}")
        place(ch, W - 2.5 - k * 0.7, 6.8, 0.15, 180)
        obs.append(ch)
    bb = MB("PBoard")
    bb.box(-1.2, -0.03, 0.0, 1.2, 0.0, 1.0, "WoodMid")
    bb.box(-1.15, -0.035, 0.05, 1.15, -0.03, 0.95, "Rug")
    for k in range(9):
        bb.tint((1, 1, 0.95) if k % 3 else (1, 0.95, 0.6))
        x, z = -1.0 + (k % 3) * 0.75, 0.15 + (k // 3) * 0.28
        bb.box(x, -0.04, z, x + 0.5, -0.035, z + 0.22, "Canvas")
    bb.tint((1, 1, 1))
    ob = bb.build(coll)
    place(ob, 5.0, 8.0 - 0.01, 1.4)
    obs.append(ob)
    for k in range(5):
        x = 3.0 + k * 6.0
        pm = MB(f"PL{k}")
        pm.box(-0.6, -0.3, -0.02, 0.6, 0.3, 0.0, "LightPanel")
        o2 = pm.build(coll)
        place(o2, x, 4.0, Z1 - 0.3)
        obs.append(o2)
        obs.append(FU.light(coll, None, (x, 4.0, Z1 - 0.6), 60.0, color=(0.9, 0.95, 1.0), name=f"PLL{k}"))
    # entrance canopy, flags, letters
    deco.box(ex0 - 1.5, -3.5, 3.9, ex1 + 1.5, 0.0, 4.2, "PanelWhite", mats={"z-": "Aluminum"})
    for x in (ex0 - 1.2, ex1 + 1.2):
        deco.box(x - 0.15, -3.3, 0.0, x + 0.15, -3.0, 3.9, "PanelWhite")
    for k in range(4):
        deco.cyl(ex0 + 0.5 + k * 1.65, -1.7, 0.14, 3.87, 3.9, "LampWarm", 12)
        lights.append(((ex0 + 0.5 + k * 1.65, -1.7, 3.7), 35.0, None))
    obs += [shell.build(coll, bevel=0.01), trim.build(coll, bevel=0.004), deco.build(coll, bevel=0.005)]
    obs.append(sign_text(coll, "POLICE", (W / 2, -3.52, 4.05), 0.32, "SignWhite", "PSign", extrude=0.03))
    obs.append(sign_text(coll, "POLICE DEPARTMENT", (W / 2, -0.12, ZE - 0.6), 0.75, "Steel", "PSign2", extrude=0.05))
    lot = MB("PLot")
    lot.box(-12.0, -18.0, -0.03, W + 12.0, 0.0, 0.01, "Asphalt")
    lot.box(ex0 - 1.6, -6.0, 0.0, ex1 + 1.6, 0.0, 0.15, "Concrete")
    for k in range(13):
        x = -10.0 + k * 3.0
        if ex0 - 2.0 < x < ex1 + 2.0:
            continue
        lot.box(x, -12.5, 0.01, x + 0.1, -7.0, 0.015, "TrimWhite")
    for k, x in enumerate((ex0 - 3.0, ex1 + 3.0)):
        lot.cyl(x, -5.0, 0.05, 0.0, 9.0, "Chrome", 10)
        lot.tint((0.2, 0.3, 0.7) if k == 0 else (0.85, 0.85, 0.8))
        lot.face([(x + 0.05, -5.0, 8.9), (x + 1.8, -5.0, 8.7), (x + 1.8, -5.0, 7.8), (x + 0.05, -5.0, 7.95)], "Canvas")
        lot.tint((1, 1, 1))
    obs.append(lot.build(coll))
    for k, x in enumerate((-7.0, -4.0, 22.0 + 3.0, 28.0 + 3.0)):
        c = cruiser(coll, f"Cruiser{k}", R)
        place(c, x - 1.5, -10.0, 0.0, 0 if k % 2 else 180)
        obs.append(c)
    info = dict(W=W, D=D, Z1=Z1, ZE=ZE, entry=(ex0, ex1))
    return obs, lights, info
