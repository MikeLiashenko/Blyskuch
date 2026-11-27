"""Container port: quay wall with fenders and bollards, ship-to-shore gantry cranes, a berthed container ship,
container yard stacks, a warehouse with loading docks (racking, pallets, forklift inside), high-mast lights,
yard trucks and a tug.

Local frame: quay edge along x at y=0, water (z=0) at y<0, quay top at ZQ, land toward +y.
"""
import math

import bpy
from mathutils import Vector

import mats
import roofs
from block import sign_text
from kit import MB, place, rng

ZQ = 2.5
CL, CW, CH = 12.19, 2.44, 2.59
CCOLS = [(0.65, 0.12, 0.08), (0.1, 0.3, 0.6), (0.85, 0.85, 0.82), (0.15, 0.45, 0.25), (0.85, 0.55, 0.1), (0.45, 0.45, 0.48),
         (0.55, 0.3, 0.15), (0.1, 0.55, 0.6), (0.75, 0.75, 0.2), (0.35, 0.15, 0.4)]


def make_mats():
    m, nt, bsdf = mats._new("Container")
    c = mats._col_attr(nt)
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    bsdf.inputs["Metallic"].default_value = 0.3
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "ADD"
    nt.links.new(sep.outputs[0], add.inputs[0])
    nt.links.new(sep.outputs[1], add.inputs[1])
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "X"
    wv.inputs["Scale"].default_value = 1.0
    cx = nt.nodes.new("ShaderNodeCombineXYZ")
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = 3.6
    nt.links.new(add.outputs[0], mul.inputs[0])
    nt.links.new(mul.outputs[0], cx.inputs[0])
    nt.links.new(cx.outputs[0], wv.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.6
    bp.inputs["Distance"].default_value = 0.02
    nt.links.new(wv.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs[0], bsdf.inputs["Normal"])


def container(mb, x, y, z, col, along_y=False, L=CL):
    """One container; x, y = centre, z = bottom. Door end at +x (or +y)."""
    hl, hw = L / 2, CW / 2
    if along_y:
        x0, x1, y0, y1 = x - hw, x + hw, y - hl, y + hl
    else:
        x0, x1, y0, y1 = x - hl, x + hl, y - hw, y + hw
    mb.tint(col)
    mb.box(x0, y0, z, x1, y1, z + CH, "Container")
    d = 0.6
    dc = (col[0] * d, col[1] * d, col[2] * d)
    mb.tint(dc)
    # top/bottom rails and corner posts
    mb.box(x0 - 0.01, y0 - 0.01, z, x1 + 0.01, y1 + 0.01, z + 0.12, "Paint")
    mb.box(x0 - 0.01, y0 - 0.01, z + CH - 0.1, x1 + 0.01, y1 + 0.01, z + CH, "Paint")
    # door end: 4 lock bars
    if along_y:
        for k in range(4):
            xx = x0 + 0.35 + k * (CW - 0.7) / 3
            mb.box(xx - 0.02, y1, z + 0.15, xx + 0.02, y1 + 0.04, z + CH - 0.15, "Steel")
    else:
        for k in range(4):
            yy = y0 + 0.35 + k * (CW - 0.7) / 3
            mb.box(x1, yy - 0.02, z + 0.15, x1 + 0.04, yy + 0.02, z + CH - 0.15, "Steel")
    mb.tint((1, 1, 1))


def stack_block(mb, x0, y0, nx, ny, R, hmax=5, fill=0.92):
    """Yard block: nx containers along x, ny rows along y, random tier heights."""
    for i in range(nx):
        for j in range(ny):
            if R.random() > fill:
                continue
            h = R.randint(1, hmax)
            for t in range(h):
                container(mb, x0 + i * (CL + 0.3) + CL / 2, y0 + j * (CW + 0.25) + CW / 2, ZQ + t * CH, R.choice(CCOLS))


def sts_crane(coll, name, x, R, col=(0.75, 0.1, 0.06)):
    """Ship-to-shore gantry crane straddling rails at y=3 and y=33, boom out over the water."""
    mb = MB(name)
    y0, y1 = 3.0, 33.0
    sx = 9.0
    zp, zb, za = ZQ + 38.0, ZQ + 46.0, ZQ + 74.0
    mb.tint(col)
    for yy in (y0, y1):
        for s in (-1, 1):
            xx = x + s * sx
            mb.box(xx - 1.8, yy - 0.9, ZQ + 0.75, xx + 1.8, yy + 0.9, ZQ + 1.6, "Paint")      # sill / bogie housing
            for k in range(4):
                wx = xx + (k - 1.5) * 0.95
                mb.tube([Vector((wx, yy - 0.35, ZQ + 0.42)), Vector((wx, yy + 0.35, ZQ + 0.42))], [0.4, 0.4], "Iron", 14)
            mb.box(xx - 0.8, yy - 0.8, ZQ + 1.6, xx + 0.8, yy + 0.8, zp, "Paint")       # leg
        mb.box(x - sx - 0.8, yy - 0.9, zp - 2.0, x + sx + 0.8, yy + 0.9, zp, "Paint")    # portal beam across legs
        mb.box(x - sx - 0.6, yy - 0.6, ZQ + 12.0, x + sx + 0.6, yy + 0.6, ZQ + 13.4, "Paint")
    for s in (-1, 1):
        xx = x + s * sx
        mb.box(xx - 0.9, y0 - 0.9, zp - 2.0, xx + 0.9, y1 + 0.9, zp, "Paint")
        # diagonal bracing between legs
        mb.tube([Vector((xx, y0, ZQ + 13.4)), Vector((xx, y1, zp - 2.0))], [0.35, 0.35], "Paint", 8)
    # boom (outreach over water) + backreach girder at zb
    bx0, bx1 = -55.0, y1 + 18.0
    for s in (-1, 1):
        mb.box(x + s * 2.4 - 0.7, bx0, zb - 2.6, x + s * 2.4 + 0.7, bx1, zb, "Paint")
    for k in range(int((bx1 - bx0) / 4.0)):
        yy = bx0 + k * 4.0
        mb.box(x - 3.1, yy - 0.2, zb - 2.6, x + 3.1, yy + 0.2, zb - 2.2, "Paint")
    # A-frame and stays
    for s in (-1, 1):
        mb.tube([Vector((x + s * sx, y0, zp)), Vector((x + s * 2.0, y0 + 12.0, za))], [0.55, 0.45], "Paint", 8)
        mb.tube([Vector((x + s * sx, y1, zp)), Vector((x + s * 2.0, y0 + 12.0, za))], [0.55, 0.45], "Paint", 8)
    mb.box(x - 2.6, y0 + 11.0, za - 0.6, x + 2.6, y0 + 13.0, za + 0.8, "Paint")
    mb.tint((1, 1, 1))
    for s in (-1, 1):
        for (ya, za_) in ((bx0 + 2.0, zb), (-22.0, zb), (bx1 - 2.0, zb)):
            mb.tube([Vector((x + s * 2.0, y0 + 12.0, za)), Vector((x + s * 2.4, ya, za_))], [0.09, 0.09], "Steel", 6, cap=False)
    # machinery house on the backreach, operator cab + trolley at the waterside
    mb.tint((0.92, 0.92, 0.9))
    mb.box(x - 4.0, y1 + 4.0, zb, x + 4.0, y1 + 16.0, zb + 5.0, "PanelWhite")
    mb.tint((1, 1, 1))
    ty = -14.0
    mb.box(x - 2.8, ty - 3.0, zb - 3.4, x + 2.8, ty + 3.0, zb - 2.6, "Steel")
    mb.box(x - 1.2, ty - 1.2, zb - 6.4, x + 1.2, ty + 1.4, zb - 3.4, "PanelWhite")
    mb.box(x - 1.15, ty - 1.25, zb - 6.0, x + 1.15, ty - 1.2, zb - 3.8, "Glass")
    # hoist ropes + spreader + hanging container
    zs = ZQ + 34.0
    for (dx, dy) in ((-1.0, -2.5), (1.0, -2.5), (-1.0, 2.5), (1.0, 2.5)):
        mb.tube([Vector((x + dx, ty + dy, zb - 3.4)), Vector((x + dx * 0.9, ty + dy * 0.9, zs + 0.6))], [0.03, 0.03], "Iron", 4, cap=False)
    mb.tint((0.95, 0.75, 0.1))
    mb.box(x - 1.3, ty - 6.2, zs, x + 1.3, ty + 6.2, zs + 0.6, "Paint")
    mb.tint((1, 1, 1))
    container(mb, x, ty, zs - CH, R.choice(CCOLS), along_y=True)
    # stairs/lift tower on one leg, aviation lights, name
    mb.box(x + sx + 0.8, y1 - 2.0, ZQ + 1.6, x + sx + 3.0, y1 + 0.8, zp - 2.0, "Galv")
    mb.cyl(x, y0 + 12.0, 0.25, za + 0.8, za + 1.3, "WarnRed", 10)
    mb.cyl(x, bx0 + 0.5, 0.2, zb, zb + 0.4, "WarnRed", 10)
    return mb.build(coll, bevel=0.02), [((x, y0 + 12.0, za + 1.6), 25.0, "WarnRed")], dict(zb=zb, za=za, ty=ty)


def ship(coll, name, x0, L, R, berth_y=-2.0):
    """Container ship moored alongside: hull, bulbous bow, aft superstructure, deck stacks."""
    B = 32.0
    yq, ys = berth_y, berth_y - B
    yc = (yq + ys) / 2
    zd = 12.0
    zk = -9.0
    mb = MB(name)
    bow = 22.0
    def hull_outline(z):
        f = 1.0 if z > 2 else 0.92
        hb = B / 2 * f
        pts = [(x0, yc - hb), (x0 + L - bow, yc - hb), (x0 + L, yc), (x0 + L - bow, yc + hb), (x0, yc + hb)]
        return [Vector((px, py, z)) for px, py in pts]
    levels = [zk, 0.8, zd]
    rings = [hull_outline(z) for z in levels]
    for li, (r0, r1) in enumerate(zip(rings, rings[1:])):
        mb.tint((0.55, 0.08, 0.06) if li == 0 else (0.06, 0.12, 0.25))
        n = len(r0)
        for k in range(n):
            mb.face([r0[k], r0[(k + 1) % n], r1[(k + 1) % n], r1[k]], "Paint")
    mb.tint((0.45, 0.45, 0.42))
    mb.face(rings[-1][::-1], "Paint")
    mb.tint((1, 1, 1))
    mb.box(x0 + 1.0, yq - 0.05, 0.75, x0 + L - bow, yq + 0.0, 0.85, "TrimWhite")
    # superstructure aft
    sx0, sx1 = x0 + 8.0, x0 + 26.0
    mb.tint((0.95, 0.95, 0.93))
    for k in range(7):
        z = zd + k * 2.9
        mb.box(sx0, yc - 11.0 + (0 if k < 6 else -4.0), z, sx1, yc + 11.0 + (0 if k < 6 else 4.0), z + 2.9, "PanelWhite")
        for j in range(8):
            xx = sx0 + 1.0 + j * 2.1
            mb.box(xx, yc - 11.0 - 0.02 - (4.0 if k == 6 else 0.0), z + 1.0, xx + 1.2, yc - 11.0 + 0.02 - (4.0 if k == 6 else 0.0), z + 2.1, "Glass")
            mb.box(xx, yc + 11.0 - 0.02 + (4.0 if k == 6 else 0.0), z + 1.0, xx + 1.2, yc + 11.0 + 0.02 + (4.0 if k == 6 else 0.0), z + 2.1, "Glass")
    mb.box(sx1 - 0.02, yc - 15.0, zd + 6 * 2.9 + 0.8, sx1 + 0.02, yc + 15.0, zd + 7 * 2.9 - 0.4, "Glass")
    mb.tint((1, 1, 1))
    mb.box(sx0 + 4.0, yc - 3.0, zd + 7 * 2.9, sx0 + 10.0, yc + 3.0, zd + 7 * 2.9 + 8.0, "TractorRed")
    mb.box(sx0 + 3.8, yc - 3.2, zd + 7 * 2.9 + 8.0, sx0 + 10.2, yc + 3.2, zd + 7 * 2.9 + 8.6, "BlackGloss")
    mb.cyl(sx0 + 14.0, yc, 0.12, zd + 7 * 2.9, zd + 7 * 2.9 + 9.0, "Steel", 8)
    # deck stacks: bays ahead of the superstructure
    bx = sx1 + 4.0
    k = 0
    while bx + CL < x0 + L - bow - 4.0:
        tiers = R.randint(3, 6) if k % 6 else 0
        if tiers:
            mb.box(bx - 0.3, ys + 1.0, zd, bx - 0.1, yq - 1.0, zd + tiers * CH + 1.0, "Steel")
        for j in range(12):
            for t in range(tiers):
                if R.random() < 0.06:
                    continue
                container(mb, bx + CL / 2, ys + 1.5 + j * (CW + 0.05) + CW / 2, zd + t * CH, R.choice(CCOLS))
        bx += CL + 1.2
        k += 1
    # name at the bow + mooring lines
    mb.tint((0.95, 0.95, 0.95))
    mb.tint((1, 1, 1))
    for (xa, xb) in ((x0 + 4.0, x0 - 6.0), (x0 + L - 30.0, x0 + L - 18.0)):
        mb.tube([Vector((xa, yq, zd - 1.0)), Vector((xb, 4.0, ZQ + 0.6))], [0.08, 0.08], "Iron", 6, cap=False)
    ob = mb.build(coll, bevel=0.0)
    txt = sign_text(coll, "STORMCREST", (x0 + L - bow - 6.0, yq + 0.02, zd - 3.0), 2.2, "SignWhite", name + "Name", rot_z=math.pi,
                    extrude=0.05)
    return [ob, txt]


def warehouse(coll, name, W, D, H, R):
    """Steel warehouse: insulated panel walls, low gable roof, dock doors on the -y side, racking inside."""
    mb = MB(name)
    mb.tint((0.82, 0.83, 0.85))
    T = 0.25
    ndock = int(W / 6.0)
    for (x0, y0, x1, y1) in ((0, D - T, W, D), (0, 0, T, D), (W - T, 0, W, D)):
        mb.box(x0, y0, ZQ, x1, y1, ZQ + H, "Galv")
    for k in range(ndock):
        a = 1.5 + k * 6.0
        if k == 0:
            mb.box(0, 0, ZQ, a, T, ZQ + H, "Galv")
        mb.box(a + 3.4, 0, ZQ, min(W, a + 6.0), T, ZQ + H, "Galv")
        mb.box(a, 0, ZQ + 3.6, a + 3.4, T, ZQ + H, "Galv")
        mb.tint((1, 1, 1))
        opened = (k % 3 == 1)
        if opened:
            mb.box(a, 0.1, ZQ + 3.2, a + 3.4, 0.18, ZQ + 3.6, "Steel")
        else:
            for j in range(12):
                mb.box(a, 0.08, ZQ + 1.2 + j * 0.2, a + 3.4, 0.14, ZQ + 1.38 + j * 0.2, "Steel")
        mb.tint((0.1, 0.1, 0.1))
        mb.box(a - 0.15, -0.35, ZQ + 1.2, a + 3.55, 0.0, ZQ + 1.35, "Paint")
        mb.box(a - 0.25, -0.3, ZQ + 1.2, a - 0.1, 0.0, ZQ + 3.8, "Rubber")
        mb.box(a + 3.5, -0.3, ZQ + 1.2, a + 3.65, 0.0, ZQ + 3.8, "Rubber")
        mb.tint((0.82, 0.83, 0.85))
    mb.tint((1, 1, 1))
    # raised dock floor
    mb.box(0, -0.5, ZQ, W, D, ZQ + 1.2, "Concrete")
    rf = MB(name + "Roof")
    roofs.gable(rf, 0.0, 0.0, W, D, ZQ + H, math.radians(6), ov_e=0.5, ov_g=0.4, R=R, cover="metal", col=(0.75, 0.76, 0.78), axis="x")
    # racking rows + pallets
    rk = MB(name + "Racks")
    for row in range(int((D - 10.0) / 4.0)):
        y = 6.0 + row * 4.0
        for side in (0, 1):
            yy = y + side * 1.15
            for k in range(int((W - 6.0) / 2.8) + 1):
                xx = 3.0 + k * 2.8
                rk.tint((0.2, 0.42, 0.85))
                rk.box(xx - 0.05, yy, ZQ + 1.2, xx + 0.05, yy + 1.1, ZQ + 9.0, "Paint")
            for lvl in range(4):
                z = ZQ + 1.2 + lvl * 2.0
                rk.tint((0.9, 0.45, 0.05))
                rk.box(3.0, yy, z + 1.4, W - 3.0, yy + 0.06, z + 1.52, "Paint")
                rk.box(3.0, yy + 1.04, z + 1.4, W - 3.0, yy + 1.1, z + 1.52, "Paint")
                rk.tint((1, 1, 1))
                for k in range(int((W - 6.0) / 1.4)):
                    if R.random() < 0.18:
                        continue
                    xx = 3.1 + k * 1.4
                    zz = z + (0.0 if lvl == 0 else 1.52)
                    rk.box(xx, yy + 0.05, zz, xx + 1.2, yy + 1.05, zz + 0.14, "WoodMid")
                    rk.tint(R.choice([(0.75, 0.6, 0.4), (0.85, 0.85, 0.82), (0.6, 0.45, 0.3), (0.3, 0.45, 0.7)]))
                    rk.box(xx + 0.05, yy + 0.1, zz + 0.14, xx + 1.15, yy + 1.0, zz + R.uniform(0.6, 1.3), "Cardboard")
                    rk.tint((1, 1, 1))
    # forklift
    fx, fy = W * 0.4, 3.5
    rk.tint((0.95, 0.7, 0.05))
    rk.box(fx - 0.6, fy - 1.1, ZQ + 1.35, fx + 0.6, fy + 0.9, ZQ + 2.3, "Paint")
    rk.tint((1, 1, 1))
    rk.box(fx - 0.55, fy + 0.2, ZQ + 2.3, fx + 0.55, fy + 0.9, ZQ + 2.6, "BlackGloss")
    for (dx, dy) in ((-0.55, -0.8), (0.55, -0.8), (-0.55, 0.6), (0.55, 0.6)):
        rk.box(fx + dx - 0.04, fy + dy - 0.04, ZQ + 2.3, fx + dx + 0.04, fy + dy + 0.04, ZQ + 3.4, "Iron")
    rk.box(fx - 0.6, fy - 0.9, ZQ + 3.4, fx + 0.6, fy + 0.7, ZQ + 3.45, "Iron")
    rk.box(fx - 0.4, fy - 1.25, ZQ + 1.2, fx - 0.3, fy - 1.15, ZQ + 4.0, "Iron")
    rk.box(fx + 0.3, fy - 1.25, ZQ + 1.2, fx + 0.4, fy - 1.15, ZQ + 4.0, "Iron")
    for s in (-1, 1):
        rk.box(fx + s * 0.25 - 0.05, fy - 2.3, ZQ + 1.4, fx + s * 0.25 + 0.05, fy - 1.15, ZQ + 1.45, "Iron")
    for (dx, dy) in ((-0.55, -0.7), (0.55, -0.7), (-0.55, 0.6), (0.55, 0.6)):
        rk.tube([Vector((fx + dx - 0.1, fy + dy, ZQ + 1.55)), Vector((fx + dx + 0.1, fy + dy, ZQ + 1.55))], [0.25, 0.25], "Rubber", 12)
    obs = [mb.build(coll, bevel=0.01), rf.build(coll), None]
    lights = []
    nrow = int((D - 10.0) / 4.0)
    for ay in [3.0] + [6.0 + r * 4.0 + 3.1 for r in range(nrow)]:
        for k in range(int((W - 4.0) / 9.0)):
            x = 4.0 + k * 9.0
            lights.append(((x + 1.0, ay, ZQ + H - 1.6), 1, None))
            rk.box(x, ay - 0.08, ZQ + H - 1.3, x + 2.0, ay + 0.08, ZQ + H - 1.2, "LightPanel")
    obs[-1] = rk.build(coll, bevel=0.004)
    obs.append(sign_text(coll, "PORT WAREHOUSE 3", (W / 2, -0.05, ZQ + H - 1.6), 1.0, "SignWhite", name + "Sign", extrude=0.03))
    return obs, lights


def high_mast(mb, x, y, h=32.0):
    mb.tube([Vector((x, y, ZQ)), Vector((x, y, ZQ + h))], [0.4, 0.2], "Galv", 12)
    mb.cyl(x, y, 1.5, ZQ + h, ZQ + h + 0.4, "Galv", 16)
    for k in range(6):
        a = 2 * math.pi * k / 6
        mb.box(x + 1.2 * math.cos(a) - 0.3, y + 1.2 * math.sin(a) - 0.3, ZQ + h - 0.2, x + 1.2 * math.cos(a) + 0.3,
               y + 1.2 * math.sin(a) + 0.3, ZQ + h, "LampCool")


def yard_truck(coll, name, R, col):
    """Terminal tractor with a skeletal chassis carrying a container. Front toward -x."""
    mb = MB(name)
    mb.tint(col)
    mb.box(-8.0, -1.2, 1.0, -5.6, 1.2, 3.3, "Paint")
    mb.tint((1, 1, 1))
    mb.box(-7.98, -1.0, 2.1, -7.95, 1.0, 3.1, "Glass")
    mb.box(-8.1, -1.25, 0.4, -5.4, 1.25, 1.0, "BlackGloss")
    mb.box(-5.6, -0.6, 0.9, 6.5, 0.6, 1.2, "Iron")
    for x in (-7.2, -5.0, 4.4, 5.7):
        for s in (-1, 1):
            mb.tube([Vector((x, s * 1.05, 0.5)), Vector((x, s * 1.35, 0.5))], [0.5, 0.5], "Rubber", 14)
    container(mb, 0.4, 0.0, 1.2, R.choice(CCOLS))
    return mb.build(coll, bevel=0.01)


def tug(coll, name):
    mb = MB(name)
    L, B = 28.0, 10.0
    pts = [(-L / 2, -B / 2), (L / 2 - 6, -B / 2), (L / 2, 0), (L / 2 - 6, B / 2), (-L / 2, B / 2)]
    for li, (za, zb) in enumerate(((-3.0, 0.5), (0.5, 3.0))):
        mb.tint((0.6, 0.08, 0.06) if li == 0 else (0.1, 0.1, 0.12))
        r0 = [Vector((x, y, za)) for x, y in pts]
        r1 = [Vector((x * 1.02, y * 1.04, zb)) for x, y in pts]
        for k in range(len(pts)):
            mb.face([r0[k], r0[(k + 1) % len(pts)], r1[(k + 1) % len(pts)], r1[k]], "Paint")
    mb.tint((0.4, 0.4, 0.38))
    mb.face([Vector((x * 1.02, y * 1.04, 3.0)) for x, y in pts][::-1], "Paint")
    mb.tint((0.95, 0.95, 0.93))
    mb.box(-6.0, -3.5, 3.0, 4.0, 3.5, 6.0, "PanelWhite")
    mb.box(-3.0, -3.0, 6.0, 3.0, 3.0, 8.4, "PanelWhite")
    mb.tint((1, 1, 1))
    mb.box(2.98, -2.8, 6.6, 3.02, 2.8, 8.0, "Glass")
    mb.box(-4.0, -2.0, 8.4, -2.4, 2.0, 11.0, "TractorRed")
    mb.tube([Vector((-L / 2 - 0.3, -B / 2, 2.2)), Vector((L / 2, -B / 2, 2.2)), Vector((L / 2 + 0.5, 0, 2.2)), Vector((L / 2, B / 2, 2.2)),
             Vector((-L / 2 - 0.3, B / 2, 2.2))], [0.45] * 5, "Rubber", 8, cap=False)
    return mb.build(coll, bevel=0.01)


def build(coll, seed=1, length=420.0):
    make_mats()
    R = rng(seed * 811 + 4)
    obs, lights = [], []
    q = MB("Quay")
    q.box(-20.0, 0.0, -4.0, length + 20.0, 220.0, ZQ, "Concrete")
    q.box(-20.0, -0.4, -4.0, length + 20.0, 0.0, ZQ + 0.25, "Concrete")
    for x in range(0, int(length), 16):
        q.tint((0.08, 0.08, 0.08))
        q.box(x - 1.0, -1.0, -1.5, x + 1.0, -0.4, ZQ - 0.2, "Rubber")
        q.tint((1, 1, 1))
        q.cyl(x + 8.0, 1.2, 0.35, ZQ, ZQ + 0.55, "Iron", 14)
        q.cyl(x + 8.0, 1.2, 0.45, ZQ + 0.55, ZQ + 0.7, "Iron", 14)
    for y in (3.0, 33.0):
        q.box(-20.0, y - 0.1, ZQ, length + 20.0, y + 0.1, ZQ + 0.08, "Steel")
    q.tint((0.95, 0.85, 0.15))
    for y in (-0.0 + 1.9, 38.0):
        q.box(-20.0, y, ZQ, length + 20.0, y + 0.2, ZQ + 0.005, "Paint")
    q.tint((1, 1, 1))
    obs.append(q.build(coll))
    water = MB("PortWater")
    water.box(-3000.0, -3000.0, -6.0, 3000.0, -0.3, 0.0, "Ocean")
    obs.append(water.build(coll))
    # cranes
    crane_x = [70.0, 140.0, 210.0, 280.0]
    cols = [(0.75, 0.1, 0.06), (0.75, 0.1, 0.06), (0.1, 0.3, 0.6), (0.1, 0.3, 0.6)]
    cinfo = None
    for k, x in enumerate(crane_x):
        ob, lt, ci = sts_crane(coll, f"Crane{k}", x, R, cols[k])
        obs.append(ob)
        lights += lt
        cinfo = cinfo or ci
    # ship
    obs += ship(coll, "Ship", 40.0, 260.0, R)
    tg = tug(coll, "Tug")
    place(tg, 330.0, -60.0, 0.0, 160)
    obs.append(tg)
    # yard
    ym = MB("Yard")
    for bi in range(4):
        for bj in range(3):
            stack_block(ym, 10.0 + bi * 90.0, 50.0 + bj * 32.0, 6, 9, R)
    obs.append(ym.build(coll, recalc=False))
    hm = MB("Masts")
    for x in range(0, int(length), 60):
        high_mast(hm, x + 5.0, 44.0)
        lights.append(((x + 5.0, 44.0, ZQ + 31.0), 4000.0, "Cool"))
    obs.append(hm.build(coll))
    for k, x in enumerate((95.0, 165.0, 235.0)):
        t = yard_truck(coll, f"YTruck{k}", R, R.choice([(0.95, 0.75, 0.1), (0.9, 0.9, 0.88), (0.2, 0.4, 0.7)]))
        place(t, x, 18.0 + (k % 2) * 6.0, ZQ, 0)
        obs.append(t)
    wobs, wl = warehouse(coll, "Warehouse", 84.0, 42.0, 12.0, R)
    for o in wobs:
        if o.parent is None:
            o.location.x += 30.0
            o.location.y += 160.0
    lights += [((p[0][0] + 30.0, p[0][1] + 160.0, p[0][2]),) + tuple(p[1:]) for p in wl]
    obs += wobs
    info = dict(cranes=crane_x, crane=cinfo, warehouse=(30.0, 160.0, 84.0, 42.0), length=length, ship=(40.0, 260.0))
    return obs, lights, info
