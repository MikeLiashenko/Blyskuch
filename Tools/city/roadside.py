"""Roadside buildings along rural highways: gas station with convenience store, two-storey motel, streamline diner,
billboard.  Local frame: the road side faces -y at y=0, x along the road, z up.

Each builder returns (obs, lights, info); lights are (pos, watts[, neon_material]).
"""
import math

import bpy
from mathutils import Vector

import furnish
import furniture as FU
from block import sign_text, storefront
from house import Plan, build_partitions, panel_door, side_frame
from house_spanish import T, TI, Op, fbox, wall, window
from kit import MB, place, rng

BRAND = "BOLT"


def _text(coll, txt, loc, size, mat, rot_z=0.0, name="Sign", extrude=0.03):
    return sign_text(coll, txt, loc, size, mat, name, rot_z=rot_z, extrude=extrude)


def _shell(shell, trim, W, D, z1, ops, mo, R, ng=0.1, frame="FrameBlack", sfr="FrameBlack"):
    """Four exterior walls 0..W x 0..D with openings ops[side] (list of Op in world-along-side coords)."""
    for side in ("S", "N", "W", "E"):
        F, L, conv = side_frame(side, W, D)
        os_ = []
        for o in ops.get(side, []):
            a, b = conv(o.a, o.b)
            os_.append(Op(a, b, o.z0, o.z1, o.arch, o.kind, **o.kw))
        wall(shell, F, L, 0.0, z1, 0.0, T, os_, mo, "Paint")
        for o in os_:
            if o.kind == "store":
                storefront(trim, F, o, 0.12, sfr, o.kw.get("door_left", True))
            elif o.kind == "door":
                panel_door(trim, F, o, 0.12, (0.3, 0.3, 0.32))
            elif o.kind == "window":
                window(trim, F, o, ng, frame, (9, 9))


# --------------------------------------------------------------------------------------------- gas station
def _pump(mb, x, y, col):
    """Fuel dispenser centred at (x, y) on an island, faces +-y."""
    mb.box(x - 0.6, y - 0.28, 0.25, x + 0.6, y + 0.28, 1.95, "PanelWhite")
    mb.tint(col)
    mb.box(x - 0.62, y - 0.3, 1.95, x + 0.62, y + 0.3, 2.3, "Paint")
    mb.tint((1, 1, 1))
    for s in (-1, 1):
        yy = y + s * 0.285
        y0, y1 = (yy, yy + 0.02) if s > 0 else (yy - 0.02, yy)
        mb.box(x - 0.45, y0, 1.35, x - 0.05, y1, 1.65, "Screen")
        mb.box(x + 0.05, y0, 1.35, x + 0.45, y1, 1.65, "BlackGloss")
        for k in range(3):
            mb.box(x - 0.5 + k * 0.35, y0 - 0.02 * (s < 0) + 0.0, 0.95, x - 0.25 + k * 0.35, y1 + 0.02 * (s > 0), 1.2, "BlackGloss")
            mb.tube([Vector((x - 0.38 + k * 0.35, y + s * 0.3, 1.1)), Vector((x - 0.38 + k * 0.35, y + s * 0.55, 0.6)),
                     Vector((x - 0.38 + k * 0.35, y + s * 0.34, 0.35))], [0.02, 0.02, 0.02], "Rubber", 6, cap=False)
        mb.box(x - 0.55, y0, 0.3, x + 0.55, y1, 0.9, "Steel")


def gas_station(coll, R=None, name="Gas", brand_col=(0.05, 0.25, 0.85)):
    R = R or rng(21)
    obs, lights = [], []
    SW_, SD = 16.0, 12.0
    sx0, sy0 = 4.0, 6.0          # store placement behind the canopy
    # ---- apron
    ap = MB(name + "Apron")
    ap.box(-6.0, -26.0, -0.05, 30.0, sy0 + SD + 6.0, 0.02, "Concrete")
    for k in range(9):
        ap.box(sx0 + 1.0 + k * 3.0, sy0 - 6.0, 0.02, sx0 + 1.1 + k * 3.0, sy0 - 1.5, 0.025, "TrimWhite")
    obs.append(ap.build(coll))
    # ---- canopy over 3 islands
    cx0, cx1, cy0, cy1, cz = -2.0, 26.0, -21.0, -8.0, 5.2
    cm = MB(name + "Canopy")
    for x in (cx0 + 3.0, (cx0 + cx1) / 2, cx1 - 3.0):
        for y in (cy0 + 3.5, cy1 - 3.5):
            cm.box(x - 0.3, y - 0.3, 0.0, x + 0.3, y + 0.3, cz, "PanelWhite")
            cm.tint(brand_col)
            cm.box(x - 0.32, y - 0.32, 0.0, x + 0.32, y + 0.32, 1.1, "Paint")
            cm.tint((1, 1, 1))
    cm.box(cx0, cy0, cz, cx1, cy1, cz + 1.2, "PanelWhite", mats={"z-": "CeilTile"})
    cm.tint(brand_col)
    for (a, b, c, d) in ((cx0 - 0.05, cy0 - 0.05, cx1 + 0.05, cy0 + 0.02), (cx0 - 0.05, cy1 - 0.02, cx1 + 0.05, cy1 + 0.05),
                         (cx0 - 0.05, cy0, cx0 + 0.02, cy1), (cx1 - 0.02, cy0, cx1 + 0.05, cy1)):
        cm.box(a, b, cz + 0.35, c, d, cz + 0.85, "Paint")
    cm.tint((1, 1, 1))
    cm.box(cx0 - 0.06, cy0 - 0.06, cz - 0.02, cx1 + 0.06, cy0 - 0.02, cz + 0.06, "LampCool")
    for i in range(6):
        for j in range(3):
            x = cx0 + 2.0 + i * (cx1 - cx0 - 4.0) / 5
            y = cy0 + 2.0 + j * (cy1 - cy0 - 4.0) / 2
            cm.box(x - 0.5, y - 0.5, cz - 0.03, x + 0.5, y + 0.5, cz, "LightPanel")
            if (i + j) % 2 == 0:
                lights.append(((x, y, cz - 0.4), 150.0, None))
    for k, x in enumerate((cx0 + 5.0, (cx0 + cx1) / 2, cx1 - 5.0)):
        yc = (cy0 + cy1) / 2
        cm.box(x - 2.4, yc - 0.6, 0.0, x + 2.4, yc + 0.6, 0.22, "Concrete")
        cm.tint((0.95, 0.75, 0.1))
        for xx in (x - 2.6, x + 2.6):
            cm.cyl(xx, yc, 0.12, 0.0, 1.0, "Paint", 12)
        cm.tint((1, 1, 1))
        _pump(cm, x - 1.1, yc, brand_col)
        _pump(cm, x + 1.1, yc, brand_col)
        cm.cyl(x, yc, 0.22, 0.22, 0.95, "Steel", 14)
    obs.append(cm.build(coll, bevel=0.006))
    obs.append(_text(coll, BRAND, ((cx0 + cx1) / 2, cy0 - 0.08, cz + 0.6), 0.85, "NeonBlue" if brand_col[2] > 0.5 else "NeonRed",
                     name=name + "CanText"))
    # ---- store
    P = Plan(SW_, SD, 1)
    ysk = 8.5
    shop = P.add(0.0, 0.0, SW_, ysk, "shop")
    shop.shop, shop.name = "market", "market"
    stk = P.add(0.0, ysk, SW_ * 0.6, SD, "stock")
    bat = P.add(SW_ * 0.6, ysk, SW_, SD, "bath")
    P.link(shop, stk, "door")
    P.link(shop, bat, "door")
    zf_of = lambda l: 0.15
    ceil_of = lambda l: 3.3
    store_o = Op(2.0, SW_ - 2.0, 0.15, 3.1, 0.0, "store", door_left=False)
    shop.ops.append(("S", 2.0, SW_ - 2.0, 0.15, 3.1, "store"))
    back_o = Op(1.2, 2.2, 0.15, 2.3, 0.0, "door")
    stk.ops.append(("N", 1.2, 2.2, 0.15, 2.3, "door"))
    sh, tr = MB(name + "Store"), MB(name + "StoreTrim")
    tint = R.choice([(1.0, 0.97, 0.92), (0.92, 0.9, 0.86)])
    sh.tint(tint)
    _shell(sh, tr, SW_, SD, 4.6, {"S": [store_o], "N": [back_o]}, "Stucco", R)
    sh.tint((1, 1, 1))
    build_partitions(sh, tr, P, zf_of, ceil_of, R, "modern")
    sh.box(-0.05, -0.05, 0.0, SW_ + 0.05, SD + 0.05, 0.12, "Concrete")
    for r in P.rooms:
        x0, y0, x1, y1 = r.inner(SW_, SD)
        sh.box(x0, y0, 0.12, x1, y1, 0.15, {"shop": "Checker", "stock": "Concrete", "bath": "BathTile"}[r.kind])
    sh.box(T - 0.02, T - 0.02, 3.3, SW_ - T + 0.02, SD - T + 0.02, 3.4, "CeilTile")
    sh.tint(brand_col)
    sh.box(-0.08, -0.12, 3.6, SW_ + 0.08, 0.0, 4.4, "Paint")
    sh.tint((1, 1, 1))
    sh.box(-0.1, -0.14, 4.4, SW_ + 0.1, SD + 0.1, 4.75, "PanelWhite", mats={"z+": "Bitumen"})
    # ice chest + propane cage by the door, air pump
    sh.box(0.4, -1.0, 0.0, 1.9, -0.2, 1.05, "PanelWhite")
    sh.box(0.42, -1.02, 0.3, 1.88, -1.0, 0.8, "NeonBlue")
    for k in range(4):
        sh.cyl(SW_ - 1.6 + (k % 2) * 0.4, -0.7 + (k // 2) * 0.35, 0.15, 0.0, 0.48, "PanelWhite", 12)
    sh.box(SW_ - 2.1, -1.1, 0.0, SW_ - 0.3, -0.2, 1.4, "Iron")
    sh.box(SW_ + 0.6, -2.0, 0.0, SW_ + 1.0, -1.6, 1.3, "TractorRed")
    sto = sh.build(coll, bevel=0.008)
    tro = tr.build(coll, bevel=0.004)
    sto.location = tro.location = (sx0, sy0, 0.0)
    obs += [sto, tro]
    t = _text(coll, BRAND + " MART", (sx0 + SW_ / 2, sy0 - 0.16, 4.0), 0.6, "TrimWhite", name=name + "MartText")
    obs.append(t)
    fo = furnish.furnish(coll, P, "modern", R, zf_of, ceil_of, SW_, SD)
    for o in fo:
        if o.parent is None:
            o.location.x += sx0
            o.location.y += sy0
    obs += fo
    # ---- price pylon at the road
    pm = MB(name + "Pylon")
    px, py = cx1 + 2.5, -24.0
    for x in (px - 1.0, px + 1.0):
        pm.box(x - 0.15, py - 0.15, 0.0, x + 0.15, py + 0.15, 4.0, "PanelWhite")
    pm.tint(brand_col)
    pm.box(px - 1.3, py - 0.3, 4.0, px + 1.3, py + 0.3, 5.6, "Paint")
    pm.tint((1, 1, 1))
    pm.box(px - 1.3, py - 0.3, 5.6, px + 1.3, py + 0.3, 8.2, "BlackGloss")
    pm.box(px - 1.32, py - 0.32, 8.2, px + 1.32, py + 0.32, 8.35, "PanelWhite")
    obs.append(pm.build(coll, bevel=0.01))
    obs.append(_text(coll, BRAND, (px, py - 0.32, 4.8), 0.75, "TrimWhite", name=name + "PylonText"))
    for k, (lab, price) in enumerate((("REG", "3.49"), ("PLUS", "3.79"), ("DSL", "3.99"))):
        z = 7.6 - k * 0.8
        obs.append(_text(coll, lab, (px - 0.75, py - 0.32, z), 0.32, "TrimWhite", name=name + f"Lab{k}"))
        obs.append(_text(coll, price, (px + 0.45, py - 0.32, z), 0.55, "NeonRed", name=name + f"Pr{k}"))
    lights.append(((px, py - 1.0, 7.0), 30.0, "NeonRed"))
    lights.append(((sx0 + SW_ / 2, sy0 - 1.5, 3.0), 80.0, None))
    info = dict(W=cx1 - cx0 + 10.0, store=(sx0, sy0, SW_, SD), canopy=(cx0, cy0, cx1, cy1, cz), pylon=(px, py),
                rooms=[dict(kind=r.kind, name=r.name, lvl=0, inner=tuple(v + (sx0 if i % 2 == 0 else sy0) for i, v in enumerate(r.inner(SW_, SD))),
                            zf=0.15, ceil=3.3) for r in P.rooms])
    return obs, lights, info


# --------------------------------------------------------------------------------------------- motel
def motel_room(coll, name, x0, y0, rw, rd, zf, R, flip=False):
    """Interior of one motel room (door on the -y wall): two beds or a king, TV dresser, table, bath at the back."""
    obs = []
    ix0, ix1 = x0 + TI / 2, x0 + rw - TI / 2
    iy0, iy1 = y0 + T, y0 + rd - T
    bath_y = iy1 - 2.3
    mb = MB(name + "Room")
    mb.box(ix0, iy0, zf - 0.02, ix1, iy1, zf, "Carpet")
    mb.box(ix0, bath_y, zf, ix1, iy1, zf + 0.01, "BathTile")
    mb.box(ix0, bath_y - 0.05, zf, ix1 - 1.0, bath_y + 0.05, zf + 2.6, "Paint")
    mb.box(ix1 - 0.1, bath_y - 0.05, zf + 2.1, ix1, bath_y + 0.05, zf + 2.6, "Paint")
    # bath fixtures
    mb.box(ix0 + 0.05, iy1 - 0.8, zf, ix0 + 1.75, iy1 - 0.05, zf + 0.55, "Ceramic")
    mb.box(ix0 + 0.1, iy1 - 0.75, zf + 0.15, ix0 + 1.7, iy1 - 0.1, zf + 0.56, "Mirror")
    mb.box(ix1 - 1.0, iy1 - 0.6, zf, ix1 - 0.05, iy1 - 0.05, zf + 0.85, "Granite")
    mb.box(ix1 - 0.95, iy1 - 0.06, zf + 1.05, ix1 - 0.1, iy1 - 0.04, zf + 1.85, "Mirror")
    mb.box(ix1 - 0.05, bath_y - 0.04, zf + 1.0, ix1, bath_y + 0.0, zf + 1.0, "Paint")
    # AC unit under the window, luggage rack, table and chairs
    mb.box(ix1 - 1.4, iy0, zf, ix1 - 0.4, iy0 + 0.35, zf + 0.45, "PanelWhite")
    mb.box(ix0 + 0.15, iy0 + 0.25, zf + 0.0, ix0 + 0.85, iy0 + 0.85, zf + 0.72, "WoodMid")
    mb.cyl(ix1 - 0.8, iy0 + 1.2, 0.4, zf + 0.72, zf + 0.75, "WoodMid", 20)
    mb.cyl(ix1 - 0.8, iy0 + 1.2, 0.04, zf, zf + 0.72, "Iron", 8)
    obs.append(mb.build(coll, bevel=0.004))
    for (x, y, rot) in ((ix1 - 1.35, iy0 + 1.25, -90), (ix1 - 0.8, iy0 + 1.85, 180)):
        c = FU.chair(coll, name + "Chair")
        place(c, x, y, zf, rot)
        obs.append(c)
    # beds against the west wall, dresser + TV against the east wall
    twin = R.random() < 0.6
    beds = ((iy0 + 2.0, 1.4), (bath_y - 1.25, 1.4)) if twin else (((iy0 + bath_y) / 2, 1.9),)
    for (yc, bw) in beds:
        b = FU.bed(coll, name + "Bed", bw, 2.0)
        place(b, ix0 + 1.02, yc, zf, 90)
        obs.append(b)
    ns = FU.nightstand(coll, name + "NS")
    place(ns, ix0 + 0.24, (beds[0][0] + beds[-1][0]) / 2 if twin else beds[0][0] + 1.25, zf, 90)
    obs.append(ns)
    dr = FU.dresser(coll, name + "Dresser", 1.5)
    place(dr, ix1 - 0.27, (iy0 + bath_y) / 2 + 0.3, zf, -90)
    obs.append(dr)
    tv = FU.tv(coll, name + "TV", 1.0)
    place(tv, ix1 - 0.3, (iy0 + bath_y) / 2 + 0.3, zf + 0.9, -90)
    obs.append(tv)
    a = FU.art(coll, name + "Art", 1.0, 0.7, R)
    place(a, ix0 + 0.02, (iy0 + bath_y) / 2, zf + 1.6, 90)
    obs.append(a)
    obs.append(FU.light(coll, None, ((ix0 + ix1) / 2, (iy0 + bath_y) / 2, zf + 2.4), 50.0, name=name + "L"))
    return obs


def motel(coll, R=None, name="Motel", n=10, floors=2):
    R = R or rng(31)
    rw, rd, H = 4.0, 8.5, 3.0
    W = n * rw
    D = rd
    obs, lights = [], []
    sh, tr, rf = MB(name + "Shell"), MB(name + "Trim"), MB(name + "Roof")
    tint = R.choice([(1.0, 0.93, 0.82), (0.95, 0.97, 0.98), (0.98, 0.88, 0.78), (0.85, 0.92, 0.9)])
    accent = R.choice([(0.1, 0.45, 0.5), (0.65, 0.15, 0.1), (0.15, 0.25, 0.45), (0.85, 0.55, 0.15)])
    for l in range(floors):
        zf = 0.3 + l * H
        ops = {"S": []}
        for i in range(n):
            x = i * rw
            ops["S"].append(Op(x + 0.45, x + 1.4, zf, zf + 2.15, 0.0, "door"))
            ops["S"].append(Op(x + 2.0, x + 3.6, zf + 0.9, zf + 2.15, 0.0, "window"))
        ops["N"] = [Op(i * rw + 1.2, i * rw + 1.9, zf + 1.6, zf + 2.2, 0.0, "window") for i in range(n)]
        F_, L_, conv = side_frame("S", W, D)
        sh.tint(tint)
        for side in ("S", "N", "W", "E"):
            F, L, conv = side_frame(side, W, D)
            os_ = []
            for o in ops.get(side, []):
                a, b = conv(o.a, o.b)
                os_.append(Op(a, b, o.z0, o.z1, o.arch, o.kind))
            wall(sh, F, L, l * H + (0.3 if l else 0.0), (l + 1) * H + 0.3, 0.0, T, os_, "Stucco", "Paint")
            for o in os_:
                if o.kind == "door":
                    sh.tint((1, 1, 1))
                    panel_door(tr, F, o, 0.1, accent)
                    sh.tint(tint)
                elif o.kind == "window":
                    window(tr, F, o, 0.08, "Aluminum", (9, 9))
        # party walls, slabs, rooms
        sh.tint((1, 1, 1))
        for i in range(1, n):
            sh.box(i * rw - TI / 2, T, zf, i * rw + TI / 2, D - T, zf + H - 0.3, "Paint")
        sh.box(0.0, 0.0, zf - 0.3, W, D, zf, "Concrete")
        sh.box(T, T, zf + 2.65, W - T, D - T, zf + 2.7, "CeilTile")
        for i in range(n):
            obs += motel_room(coll, f"{name}R{l}_{i}", i * rw, 0.0, rw, rd, zf, R)
            # room number, sconce, AC grille outside
            num = f"{l + 1}{i + 1:02d}"
            obs.append(_text(coll, num, (i * rw + 0.92, -0.04, zf + 2.3), 0.13, "Chrome", name=f"{name}N{num}", extrude=0.005))
            tr.box(i * rw + 1.55, -0.12, zf + 2.0, i * rw + 1.75, -0.0, zf + 2.25, "Shade")
            lights.append(((i * rw + 1.65, -0.35, zf + 2.1), 12.0, None))
            tr.box(i * rw + 2.3, -0.3, zf + 0.25, i * rw + 3.3, 0.0, zf + 0.8, "PanelWhite")
            for k in range(8):
                tr.box(i * rw + 2.35, -0.31, zf + 0.3 + k * 0.06, i * rw + 3.25, -0.3, zf + 0.33 + k * 0.06, "Iron")
        sh.tint(tint)
    # upper walkway + railing + posts + stairs at both ends
    wd = 1.8
    zw = 0.3 + H
    tr.box(-0.1, -wd, zw - 0.3, W + 0.1, 0.0, zw, "Concrete")
    for k in range(n + 1):
        x = min(W - 0.12, max(0.12, k * rw))
        tr.box(x - 0.1, -wd + 0.05, 0.0, x + 0.1, -wd + 0.25, zw + 2.9, "Iron")
    for k in range(int(W / 0.13)):
        x = 0.05 + k * 0.13
        tr.box(x - 0.012, -wd + 0.12, zw, x + 0.012, -wd + 0.15, zw + 1.0, "Iron")
    tr.box(-0.1, -wd + 0.08, zw + 1.0, W + 0.1, -wd + 0.2, zw + 1.05, "Iron")
    for xs, s in ((-0.1, -1), (W + 0.1, 1)):
        nst = int(zw / 0.18)
        for k in range(nst):
            x0 = xs + s * 0.1
            x1 = xs + s * 1.3
            yy = -wd - 0.2 - (nst - k) * 0.27
            tr.box(min(x0, x1), yy, k * 0.18, max(x0, x1), yy + 0.3, k * 0.18 + 0.05, "Concrete")
            tr.box(min(x0, x1), yy, k * 0.18 - 0.25, max(x0, x1), yy + 0.3, k * 0.18, "Iron") if k else None
        tr.box(min(xs + s * 0.1, xs + s * 1.3), -wd - 0.2, zw - 0.3, max(xs + s * 0.1, xs + s * 1.3), 0.0, zw, "Concrete")
    # mansard-style shingle fascia on the walkway roof and the main flat roof
    rf.box(-0.2, -wd - 0.3, 2 * H + 0.3, W + 0.2, D + 0.2, 2 * H + 0.45, "Bitumen", mats={"z-": "CeilTile"})
    from roofs import shed
    a = math.radians(55)
    shed(rf, Vector((-0.3, -wd - 0.55, 2 * H + 0.3)), Vector((1, 0, 0)), Vector((0, math.cos(a), math.sin(a))), W + 0.6, 1.2, R,
         "shingle", R.choice([(1, 1, 1), (0.7, 0.5, 0.4), (0.5, 0.55, 0.6)]), deck_mat="TrimWhite", fascia="TrimWhite")
    obs += [sh.build(coll, bevel=0.008), tr.build(coll, bevel=0.003), rf.build(coll)]
    # office at the west end
    om = MB(name + "Office")
    ox0, ox1, oy0, oy1 = -8.0, -0.4, 0.0, 7.0
    om.tint(tint)
    om.box(ox0, oy0 + 0.0, 0.0, ox0 + T, oy1, 3.6, "Stucco")
    om.box(ox0, oy1 - T, 0.0, ox1, oy1, 3.6, "Stucco")
    om.box(ox1 - T, oy0, 0.0, ox1, oy1, 3.6, "Stucco")
    om.box(ox0, oy0, 2.7, ox1, oy0 + T, 3.6, "Stucco")
    om.tint((1, 1, 1))
    om.box(ox0, oy0, 0.0, ox1, oy1, 0.3, "Concrete")
    om.box(ox0 + T, oy0 + T, 0.3, ox1 - T, oy1 - T, 0.32, "Checker")
    om.box(ox0 + T, oy0, 0.3, ox1 - T, oy0 + 0.06, 2.7, "Glass")
    for k in range(5):
        x = ox0 + T + k * (ox1 - ox0 - 2 * T) / 4
        om.box(x - 0.04, oy0 - 0.02, 0.3, x + 0.04, oy0 + 0.08, 2.7, "Aluminum")
    om.box(ox0 - 0.5, oy0 - 1.6, 3.4, ox1 + 0.3, oy1 + 0.3, 3.7, "PanelWhite", mats={"z-": "CeilTile"})
    om.box(ox0 + 1.5, oy0 + 3.2, 0.32, ox1 - 1.5, oy0 + 3.8, 1.1, "WoodMid")
    om.box(ox0 + 1.4, oy0 + 3.1, 1.1, ox1 - 1.4, oy0 + 3.9, 1.15, "Granite")
    om.box(ox0 + 0.6, oy0 + 0.8, 0.32, ox0 + 2.2, oy0 + 1.5, 0.75, "Vinyl")
    om.box(ox0 + 0.6, oy0 + 1.35, 0.75, ox0 + 2.2, oy0 + 1.5, 1.2, "Vinyl")
    obs.append(om.build(coll, bevel=0.006))
    obs.append(_text(coll, "OFFICE", ((ox0 + ox1) / 2, oy0 - 1.62, 3.55), 0.35, "NeonYellow", name=name + "Off"))
    obs.append(_text(coll, "VACANCY", ((ox0 + ox1) / 2 + 1.5, oy0 - 0.04, 2.2), 0.28, "NeonRed", name=name + "Vac"))
    lights.append((((ox0 + ox1) / 2, oy0 + 3.5, 3.0), 120.0, None))
    lights.append((((ox0 + ox1) / 2 + 1.5, oy0 - 0.5, 2.2), 15.0, "NeonRed"))
    # pole sign with arrow
    pm = MB(name + "Pole")
    px, py = ox0 - 3.0, -14.0
    pm.cyl(px, py, 0.22, 0.0, 9.0, "Iron", 16)
    pm.tint(accent)
    pm.box(px - 2.6, py - 0.3, 6.5, px + 2.6, py + 0.3, 9.5, "Paint")
    pm.tint((1, 1, 1))
    pm.box(px - 2.7, py - 0.32, 6.4, px + 2.7, py + 0.32, 6.5, "Chrome")
    pm.box(px - 2.7, py - 0.32, 9.5, px + 2.7, py + 0.32, 9.6, "Chrome")
    arrow = [(px - 3.2, 5.3), (px + 1.8, 5.3), (px + 1.8, 4.9), (px + 3.0, 5.7), (px + 1.8, 6.5), (px + 1.8, 6.1), (px - 3.2, 6.1)]
    pm.slab(arrow, lambda t, n, z: (t, py + n, z), -0.15, 0.15, "PanelWhite")
    pm.box(px - 2.0, py - 0.3, 4.2, px + 2.0, py + 0.3, 5.1, "PanelWhite")
    obs.append(pm.build(coll, bevel=0.01))
    obs.append(_text(coll, "MOTEL", (px, py - 0.32, 8.4), 1.0, "NeonRed", name=name + "MotelTxt"))
    obs.append(_text(coll, "STORM INN", (px, py - 0.32, 7.1), 0.55, "NeonYellow", name=name + "InnTxt"))
    obs.append(_text(coll, "VACANCY", (px, py - 0.32, 4.65), 0.5, "NeonGreen", name=name + "VacTxt"))
    obs.append(_text(coll, ">>>", (px - 0.5, py - 0.17, 5.7), 0.5, "NeonYellow", name=name + "Arr"))
    lights += [((px, py - 1.2, 8.0), 60.0, "NeonRed"), ((px, py - 1.2, 4.7), 25.0, "NeonGreen")]
    # pool
    pl = MB(name + "Pool")
    qx0, qy0, qx1, qy1 = W + 4.0, -14.0, W + 14.0, -4.0
    pl.box(qx0 - 1.5, qy0 - 1.5, 0.0, qx1 + 1.5, qy1 + 1.5, 0.12, "Pavers")
    pl.box(qx0, qy0, -1.2, qx1, qy0 + 0.2, 0.12, "BathTile")
    pl.box(qx0, qy1 - 0.2, -1.2, qx1, qy1, 0.12, "BathTile")
    pl.box(qx0, qy0, -1.2, qx0 + 0.2, qy1, 0.12, "BathTile")
    pl.box(qx1 - 0.2, qy0, -1.2, qx1, qy1, 0.12, "BathTile")
    pl.box(qx0, qy0, -1.25, qx1, qy1, -1.2, "BathTile")
    pl.box(qx0 + 0.2, qy0 + 0.2, -1.2, qx1 - 0.2, qy1 - 0.2, -0.05, "WaterPool")
    for k in range(4):
        x = qx0 + 1.0 + k * 2.2
        pl.box(x - 0.3, qy1 + 0.5, 0.12, x + 0.3, qy1 + 2.3, 0.4, "PanelWhite")
        pl.box(x - 0.3, qy1 + 1.9, 0.4, x + 0.3, qy1 + 2.3, 0.85, "PanelWhite")
    pts = [(qx0 - 1.5, qy0 - 1.5), (qx1 + 1.5, qy0 - 1.5), (qx1 + 1.5, qy1 + 2.6), (qx0 - 1.5, qy1 + 2.6), (qx0 - 1.5, qy0 - 1.5)]
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        L = math.hypot(bx - ax, by - ay)
        for k in range(int(L / 0.12)):
            t = k * 0.12 / L
            x, y = ax + (bx - ax) * t, ay + (by - ay) * t
            pl.box(x - 0.01, y - 0.01, 0.12, x + 0.01, y + 0.01, 1.3, "Iron")
        pl.box(min(ax, bx) - 0.02, min(ay, by) - 0.02, 1.25, max(ax, bx) + 0.02, max(ay, by) + 0.02, 1.3, "Iron")
    obs.append(pl.build(coll))
    # parking lot
    pk = MB(name + "Lot")
    pk.box(ox0 - 6.0, -22.0, -0.04, W + 18.0, -wd - 1.0, 0.01, "Asphalt")
    for i in range(n + 2):
        x = i * rw - 1.0
        pk.box(x, -wd - 6.5, 0.01, x + 0.1, -wd - 1.5, 0.015, "TrimWhite")
    obs.append(pk.build(coll))
    info = dict(W=W, D=D, rw=rw, rd=rd, H=H, floors=floors, office=(ox0, oy0, ox1, oy1), pole=(px, py), pool=(qx0, qy0, qx1, qy1))
    return obs, lights, info


# --------------------------------------------------------------------------------------------- diner
def diner(coll, R=None, name="Diner"):
    """Streamline stainless diner, long axis along x (17 m), entrance vestibule on the -y side."""
    R = R or rng(41)
    L, Wd = 17.0, 6.6
    z0 = 0.7
    zb, zw0, zw1, zt = z0 + 0.95, z0 + 1.0, z0 + 2.15, z0 + 2.7
    obs, lights = [], []
    mb = MB(name)
    stripe = R.choice([(0.7, 0.05, 0.06), (0.05, 0.3, 0.55), (0.1, 0.45, 0.4)])
    # plinth
    mb.box(-0.3, -0.3, 0.0, L + 0.3, Wd + 0.3, z0, "Brick")
    # walls: steel skirt with flutes, colour stripe, ribbon windows, upper band
    for (y0, y1, s) in ((0.0, 0.12, -1), (Wd - 0.12, Wd, 1)):
        mb.box(0.0, y0, z0, L, y1, zb, "Chrome")
        yy0, yy1 = (y0 - 0.03, y0) if s < 0 else (y1, y1 + 0.03)
        for k in range(int(L / 0.08)):
            x = k * 0.08
            mb.box(x, yy0, z0 + 0.05, x + 0.035, yy1, zb - 0.25, "Chrome")
        mb.tint(stripe)
        mb.box(0.0, yy0 - 0.005 * (s < 0), zb - 0.22, L, yy1 + 0.005 * (s > 0), zb - 0.02, "Paint")
        mb.tint((1, 1, 1))
        mb.box(0.0, y0, zb, L, y1, zw0, "Chrome")
        nw = int(L / 1.3)
        for k in range(nw + 1):
            x = k * L / nw
            mb.box(x - 0.05, y0, zw0, x + 0.05, y1, zw1, "Chrome")
        mb.box(0.0, y0 + 0.05, zw0, L, y1 - 0.05, zw1, "Glass")
        mb.box(0.0, y0, zw1, L, y1, zt, "Chrome")
        mb.tint(stripe)
        mb.box(0.0, yy0 - 0.005 * (s < 0), zw1 + 0.12, L, yy1 + 0.005 * (s > 0), zw1 + 0.32, "Paint")
        mb.tint((1, 1, 1))
    for x0, x1 in ((0.0, 0.12), (L - 0.12, L)):
        mb.box(x0, 0.0, z0, x1, Wd, zt, "Chrome")
        mb.box(x0 - 0.01, 1.2, zw0, x1 + 0.01, Wd - 1.2, zw1, "Glass")
    # barrel roof
    n = 16
    rise = 0.9
    prof = [(Wd * k / n, zt + rise * math.sin(math.pi * k / n)) for k in range(n + 1)]
    for (ya, za), (yb, zb_) in zip(prof, prof[1:]):
        mb.face([(-0.15, ya, za), (L + 0.15, ya, za), (L + 0.15, yb, zb_), (-0.15, yb, zb_)], "Galv")
        mb.face([(-0.15, ya, za - 0.1), (-0.15, yb, zb_ - 0.1), (L + 0.15, yb, zb_ - 0.1), (L + 0.15, ya, za - 0.1)], "CeilTile")
    for x in (-0.15, L + 0.15):
        mb.slab([(y, z) for y, z in prof], lambda t, n_, z, x=x: (x + n_, t, z), -0.05, 0.05, "Chrome")
    mb.box(-0.2, -0.2, zt - 0.05, L + 0.2, 0.0, zt + 0.05, "Chrome")
    mb.box(-0.2, Wd, zt - 0.05, L + 0.2, Wd + 0.2, zt + 0.05, "Chrome")
    # vestibule
    vx = L * 0.5
    mb.box(vx - 1.3, -1.8, 0.0, vx + 1.3, 0.0, z0, "Brick")
    for k in range(3):
        mb.box(vx - 1.3, -2.1 - k * 0.3 + 0.0, 0.0, vx + 1.3, -1.8 - k * 0.3, z0 * (3 - k) / 4, "Concrete")
    mb.box(vx - 1.3, -1.8, z0, vx - 1.2, 0.0, zt + 0.3, "Chrome")
    mb.box(vx + 1.2, -1.8, z0, vx + 1.3, 0.0, zt + 0.3, "Chrome")
    mb.box(vx - 1.3, -1.8, zt + 0.3, vx + 1.3, 0.0, zt + 0.45, "Chrome")
    mb.box(vx - 1.2, -1.75, z0, vx - 0.55, -1.7, zt + 0.3, "Glass")
    mb.box(vx + 0.55, -1.75, z0, vx + 1.2, -1.7, zt + 0.3, "Glass")
    mb.box(vx - 0.55, -1.76, z0, vx + 0.55, -1.7, z0 + 2.2, "Glass")
    mb.box(vx - 0.5, -1.8, z0 + 1.0, vx + 0.5, -1.76, z0 + 1.05, "Chrome")
    # interior: checker floor, counter + stools along the back, booths along the front
    mb.box(0.12, 0.12, z0, L - 0.12, Wd - 0.12, z0 + 0.03, "Checker")
    cy = Wd - 2.3
    mb.tint(stripe)
    mb.box(1.0, cy - 0.35, z0, L - 1.0, cy + 0.25, z0 + 1.0, "Paint")
    mb.tint((1, 1, 1))
    mb.box(0.95, cy - 0.45, z0 + 1.0, L - 0.95, cy + 0.3, z0 + 1.06, "Granite")
    mb.box(1.0, cy - 0.37, z0 + 0.95, L - 1.0, cy + 0.27, z0 + 1.0, "Chrome")
    # back bar: pie case, coffee, milkshake mixer, pass-through window
    mb.box(0.3, Wd - 0.75, z0, L - 0.3, Wd - 0.12, z0 + 0.9, "Steel")
    mb.box(0.3, Wd - 0.75, z0 + 0.9, L - 0.3, Wd - 0.12, z0 + 0.94, "Granite")
    mb.box(2.0, Wd - 0.7, z0 + 0.94, 3.6, Wd - 0.2, z0 + 1.6, "Glass")
    for k in range(6):
        mb.tint(R.choice([(0.9, 0.6, 0.3), (0.6, 0.15, 0.2), (0.95, 0.9, 0.8)]))
        mb.cyl(2.25 + (k % 3) * 0.55, Wd - 0.45, 0.17, z0 + 0.96 + (k // 3) * 0.32, z0 + 1.04 + (k // 3) * 0.32, "Canvas", 16)
    mb.tint((1, 1, 1))
    for k in range(3):
        mb.box(5.0 + k * 0.6, Wd - 0.6, z0 + 0.94, 5.4 + k * 0.6, Wd - 0.25, z0 + 1.45, "Steel")
        mb.cyl(5.2 + k * 0.6, Wd - 0.55, 0.08, z0 + 0.94, z0 + 1.15, "Glass", 12)
    mb.box(7.5, Wd - 0.13, z0 + 1.1, 12.5, Wd - 0.1, z0 + 1.9, "Steel")
    mb.box(7.3, Wd - 0.6, z0 + 1.9, 12.7, Wd - 0.12, z0 + 1.95, "Steel")
    for k in range(4):
        mb.box(7.7 + k * 1.2, Wd - 0.55, z0 + 1.95, 8.2 + k * 1.2, Wd - 0.2, z0 + 1.98, "TrimWhite")
    mb.box(13.5, Wd - 0.12, z0 + 1.3, 16.0, Wd - 0.1, z0 + 2.0, "BlackGloss")
    for k in range(6):
        mb.box(13.6, Wd - 0.13, z0 + 1.88 - k * 0.1, 15.9 - (k % 3) * 0.5, Wd - 0.12, z0 + 1.9 - k * 0.1, "TrimWhite")
    # booths
    nb = 5
    for k in range(nb):
        x = 1.6 + k * (L - 3.2) / (nb - 1)
        if abs(x - vx) < 1.4:
            continue
        for s in (-1, 1):
            bx = x + s * 0.75
            mb.tint((1, 1, 1))
            mb.box(bx - 0.25, 0.25, z0, bx + 0.25, 1.65, z0 + 0.45, "Vinyl")
            back_x = bx + s * 0.2
            mb.box(min(back_x, back_x + s * 0.12), 0.25, z0 + 0.45, max(back_x, back_x + s * 0.12), 1.65, z0 + 1.15, "Vinyl")
            mb.box(min(back_x, back_x + s * 0.12) - 0.01, 0.25, z0 + 1.15, max(back_x, back_x + s * 0.12) + 0.01, 1.65, z0 + 1.2, "Chrome")
        mb.box(x - 0.4, 0.3, z0 + 0.72, x + 0.4, 1.4, z0 + 0.76, "Granite")
        mb.box(x - 0.42, 0.28, z0 + 0.7, x + 0.42, 1.42, z0 + 0.72, "Chrome")
        mb.cyl(x, 0.85, 0.05, z0, z0 + 0.7, "Chrome", 10)
        mb.box(x - 0.1, 0.22, z0 + 0.76, x + 0.1, 0.32, z0 + 0.95, "Chrome")
        mb.cyl(x + 0.2, 0.9, 0.11, z0 + 0.76, z0 + 0.78, "Ceramic", 16)
        mb.cyl(x - 0.15, 0.6, 0.04, z0 + 0.76, z0 + 0.86, "Ceramic", 10)
    obs.append(mb.build(coll, bevel=0.006))
    for k in range(int((L - 2.4) / 0.75)):
        st = FU.stool(coll, name + "Stool")
        place(st, 1.4 + k * 0.75, cy - 0.85, z0 + 0.03)
        obs.append(st)
    for k in range(5):
        p = FU.pendant(coll, name + "Pend", 0.6, 0.18, 45.0)
        place(p, 1.8 + k * (L - 3.6) / 4, cy - 0.1, zt + rise * 0.6)
        obs.append(p)
    for k in range(4):
        lights.append(((2.0 + k * (L - 4.0) / 3, 1.0, zt + 0.3), 60.0, None))
    # roof sign
    sm = MB(name + "SignFrame")
    sm.box(L * 0.5 - 3.2, Wd * 0.5 - 0.1, zt + rise, L * 0.5 + 3.2, Wd * 0.5 + 0.1, zt + rise + 0.25, "Iron")
    for x in (L * 0.5 - 2.8, L * 0.5 + 2.8):
        sm.box(x - 0.04, Wd * 0.5 - 0.04, zt + rise + 0.25, x + 0.04, Wd * 0.5 + 0.04, zt + rise + 1.9, "Iron")
    sm.tint(stripe)
    sm.box(L * 0.5 - 3.0, Wd * 0.5 - 0.06, zt + rise + 0.45, L * 0.5 + 3.0, Wd * 0.5 + 0.06, zt + rise + 1.85, "Paint")
    sm.tint((1, 1, 1))
    obs.append(sm.build(coll))
    obs.append(_text(coll, "DINER", (L * 0.5, Wd * 0.5 - 0.08, zt + rise + 1.15), 1.1, "NeonRed", name=name + "Txt"))
    obs.append(_text(coll, "OPEN 24 HRS", (vx, -1.82, zt + 0.15), 0.22, "NeonBlue", name=name + "Open"))
    lights += [((L * 0.5, Wd * 0.5 - 1.2, zt + rise + 1.2), 60.0, "NeonRed"), ((vx, -2.3, zt), 10.0, "NeonBlue")]
    # parking
    pk = MB(name + "Lot")
    pk.box(-8.0, -16.0, -0.04, L + 8.0, -2.5, 0.01, "Asphalt")
    for k in range(9):
        x = -6.0 + k * 3.0
        pk.box(x, -9.0, 0.01, x + 0.1, -3.5, 0.015, "TrimWhite")
    obs.append(pk.build(coll))
    info = dict(W=L, D=Wd, z0=z0, zt=zt, counter_y=cy, entry=(vx, -1.8))
    return obs, lights, info


# --------------------------------------------------------------------------------------------- billboard
def billboard(coll, R=None, name="Billboard", text="STORM CHASERS WELCOME", sub="BOLT GAS - 2 MI", col=(0.1, 0.2, 0.5)):
    R = R or rng(51)
    mb = MB(name)
    w, h, zb = 12.0, 4.0, 6.0
    for x in (-w * 0.3, w * 0.3):
        mb.box(x - 0.2, 0.2, 0.0, x + 0.2, 0.6, zb + h, "Galv")
    mb.box(-w / 2, 0.0, zb, w / 2, 0.15, zb + h, "Galv")
    mb.tint(col)
    mb.box(-w / 2 + 0.1, -0.02, zb + 0.1, w / 2 - 0.1, 0.0, zb + h - 0.1, "Billboard")
    mb.tint((1, 1, 1))
    mb.box(-w / 2, -0.9, zb - 0.1, w / 2, 0.0, zb - 0.05, "Galv")
    for k in range(int(w / 0.5)):
        mb.box(-w / 2 + k * 0.5, -0.9, zb - 0.05, -w / 2 + k * 0.5 + 0.02, -0.88, zb + 1.0, "Galv")
    mb.box(-w / 2, -0.9, zb + 0.98, w / 2, -0.86, zb + 1.02, "Galv")
    for k in range(4):
        x = -w / 2 + 1.5 + k * (w - 3.0) / 3
        mb.tube([Vector((x, -0.5, zb + 0.9)), Vector((x, -1.4, zb + 1.5))], [0.03, 0.03], "Galv", 6, cap=False)
        mb.box(x - 0.2, -1.55, zb + 1.45, x + 0.2, -1.3, zb + 1.6, "Galv")
    ob = mb.build(coll, bevel=0.005)
    t1 = _text(coll, text, (0.0, -0.04, zb + h * 0.62), 0.62, "TrimWhite", name=name + "T1")
    t2 = _text(coll, sub, (0.0, -0.04, zb + h * 0.25), 0.5, "PaintYellow", name=name + "T2")
    lights = [((-w / 2 + 1.5 + k * (w - 3.0) / 3, -1.5, zb + 1.4), 40.0, None) for k in range(4)]
    return [ob, t1, t2], lights, dict(W=w)
