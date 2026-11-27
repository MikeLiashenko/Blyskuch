"""Interiors for the mixed-use blocks: shops (cafe, market, laundry), stock rooms, lobby, corridors, stair hall.
Uses furnish.Ctx for placement (occupancy, wall spans, doors)."""
import math

from mathutils import Vector

import furniture as FU
from kit import MB, place

VIVID = [(0.8, 0.1, 0.08), (0.95, 0.75, 0.1), (0.1, 0.35, 0.8), (0.1, 0.55, 0.2), (0.9, 0.9, 0.88), (0.95, 0.45, 0.1),
         (0.5, 0.1, 0.5), (0.05, 0.05, 0.06), (0.85, 0.3, 0.45), (0.2, 0.7, 0.75)]


PACK = [(0.85, 0.12, 0.1), (0.95, 0.78, 0.2), (0.15, 0.3, 0.65), (0.2, 0.5, 0.25), (0.92, 0.9, 0.85), (0.95, 0.5, 0.15),
        (0.45, 0.12, 0.35), (0.12, 0.12, 0.13), (0.75, 0.6, 0.45), (0.55, 0.75, 0.85), (0.6, 0.15, 0.12), (0.9, 0.85, 0.6)]


def _products(mb0, R, x0, x1, y0, y1, z, hmax, flip=False):
    """Shelf stock in facings: runs of identical items (box / can / bottle) with a label band, price strip at the edge.
    The shopper side is y0 (flip: y1)."""
    class _M:
        def tint(self, c):
            mb0.tint(c)

        def box(self, a, ya, za, b, yb, zb, m):
            if flip:
                ya, yb = y0 + y1 - yb, y0 + y1 - ya
            mb0.box(a, ya, za, b, yb, zb, m)

        def cyl(self, x, y, r, za, zb, m, n):
            mb0.cyl(x, y0 + y1 - y if flip else y, r, za, zb, m, n)
    mb = _M()
    mb.tint((0.95, 0.95, 0.95))
    mb.box(x0, y0 - 0.012, z - 0.03, x1, y0 - 0.002, z + 0.01, "TrimWhite")
    x = x0 + 0.01
    while x < x1 - 0.08:
        kind = R.choice(("box", "box", "can", "bottle", "jar"))
        col = R.choice(PACK)
        band = R.choice(PACK)
        if kind == "box":
            w, h, dd = R.uniform(0.06, 0.22), R.uniform(0.14, min(hmax, 0.32)), R.uniform(0.06, 0.22)
        elif kind == "can":
            w = R.uniform(0.07, 0.1)
            h, dd = R.uniform(0.1, 0.14), w
        elif kind == "bottle":
            w = R.uniform(0.07, 0.1)
            h, dd = R.uniform(0.22, min(hmax, 0.3)), w
        else:
            w = R.uniform(0.08, 0.11)
            h, dd = R.uniform(0.1, 0.16), w
        n = R.randint(2, 6)
        if R.random() < 0.05:          # gap: sold out
            x += w * n * 0.6
            continue
        for i in range(n):
            if x + w > x1 - 0.01:
                break
            depth_rows = max(1, int((y1 - y0 - 0.02) / (dd + 0.01)))
            for j in range(min(depth_rows, 3)):
                ya = y0 + 0.01 + j * (dd + 0.01)
                if ya + dd > y1:
                    break
                cx, cy = x + w / 2, ya + dd / 2
                mb.tint(col)
                if kind == "box":
                    mb.box(x + 0.003, ya, z, x + w - 0.003, ya + dd, z + h, "Plastic" if R.random() < 0.3 else "Cardboard")
                    if j == 0:
                        mb.tint(band)
                        mb.box(x + 0.006, ya - 0.002, z + h * 0.45, x + w - 0.006, ya, z + h * 0.75, "Plastic")
                elif kind == "can":
                    mb.cyl(cx, cy, w / 2 - 0.004, z, z + h, "Chrome" if col == PACK[4] else "Plastic", 12)
                elif kind == "bottle":
                    mb.cyl(cx, cy, w / 2 - 0.006, z, z + h * 0.68, "Glass" if R.random() < 0.3 else "Plastic", 12)
                    mb.cyl(cx, cy, w * 0.18, z + h * 0.68, z + h, "Plastic", 8)
                    mb.tint(band)
                    mb.cyl(cx, cy, w / 2 - 0.004, z + h * 0.25, z + h * 0.5, "Canvas", 12)
                else:
                    mb.cyl(cx, cy, w / 2 - 0.004, z, z + h, "Glass", 12)
                    mb.tint(band)
                    mb.cyl(cx, cy, w / 2 - 0.002, z + h, z + h + 0.02, "Plastic", 12)
            x += w
        x += 0.01
    mb.tint((1, 1, 1))


def gondola(c, L, R):
    mb = MB(c.nm("Gondola"))
    d, h = 0.9, 1.55
    mb.box(-L / 2, -0.04, 0.0, L / 2, 0.04, h, "TrimWhite")
    for s in (-1, 1):
        for k, z in enumerate((0.12, 0.48, 0.84, 1.2)):
            ya, yb = (-d / 2, -0.05) if s < 0 else (0.05, d / 2)
            mb.box(-L / 2, ya, z - 0.03, L / 2, yb, z, "TrimWhite")
            _products(mb, R, -L / 2 + 0.02, L / 2 - 0.02, ya + 0.03, yb - 0.03, z, 0.3, flip=s > 0)
        mb.box(-L / 2, -d / 2 if s < 0 else d / 2 - 0.02, 0.0, L / 2, -d / 2 + 0.02 if s < 0 else d / 2, 0.12, "TrimWhite")
    hdr = R.choice(VIVID[:4])
    for x in (-L / 2, L / 2):
        mb.tint((0.93, 0.93, 0.92))
        mb.box(x - 0.02, -d / 2, 0.0, x + 0.02, d / 2, h + 0.05, "Paint")
        mb.tint(hdr)
        mb.box(x - 0.025, -d / 2 + 0.05, h + 0.12, x + 0.025, d / 2 - 0.05, h + 0.42, "Paint")
    mb.tint((1, 1, 1))
    mb.box(-0.01, -0.01, h, 0.01, 0.01, h + 0.12, "Steel")
    return mb.build(c.coll, bevel=0.003)


def fridge_wall(c, L, R):
    """Glass-door coolers along a wall (back at local y=0, front toward -y)."""
    mb = MB(c.nm("Coolers"))
    d, h = 0.8, 2.2
    mb.box(-L / 2, -d, 0.0, L / 2, 0.0, 0.12, "FrameBlack")
    mb.box(-L / 2, -d, h, L / 2, 0.0, h + 0.35, "FrameBlack")
    mb.box(-L / 2, -0.05, 0.12, L / 2, 0.0, h, "FridgeGlow")
    n = max(1, round(L / 0.75))
    dw = L / n
    for i in range(n):
        a = -L / 2 + i * dw
        mb.box(a, -d, 0.12, a + 0.04, -0.05, h, "FrameBlack")
        for z in (0.45, 0.85, 1.25, 1.65):
            mb.box(a + 0.04, -d + 0.08, z - 0.02, a + dw, -0.06, z, "Steel")
            x = a + 0.07
            while x < a + dw - 0.08:
                r = R.uniform(0.03, 0.045)
                mb.tint(R.choice(VIVID))
                for yy in (-0.2, -0.45):
                    mb.cyl(x + r, yy, r, z, z + R.uniform(0.2, 0.3), "Plastic", 10)
                x += 2 * r + 0.012
            mb.tint((1, 1, 1))
        mb.box(a + 0.045, -d - 0.005, 0.14, a + dw - 0.005, -d + 0.005, h - 0.02, "Glass")
        mb.box(a + dw - 0.1, -d - 0.05, 0.9, a + dw - 0.08, -d - 0.005, 1.5, "Chrome")
    mb.box(L / 2 - 0.04, -d, 0.12, L / 2, -0.05, h, "FrameBlack")
    # brushed end panels so the run reads as a cooler from the aisle
    for x in (-L / 2 - 0.05, L / 2):
        mb.box(x, -d - 0.02, 0.0, x + 0.05, 0.0, h + 0.35, "Steel")
    mb.box(-L / 2 + 0.2, -d - 0.02, h + 0.05, L / 2 - 0.2, -d - 0.01, h + 0.3, "LampCool")
    return mb.build(c.coll, bevel=0.003)


def counter(c, L, R, kind):
    """Shop counter: back toward +y; customers stand at -y."""
    mb = MB(c.nm("Counter"))
    d = 0.7
    mb.tint(R.choice([(0.9, 0.9, 0.88), (0.3, 0.35, 0.3), (0.6, 0.35, 0.2)]))
    mb.box(-L / 2, -d / 2, 0.08, L / 2, d / 2, 1.0, "Cabinet")
    mb.tint((1, 1, 1))
    mb.box(-L / 2 + 0.04, -d / 2 + 0.04, 0.0, L / 2 - 0.04, d / 2 - 0.04, 0.08, "FrameBlack")
    mb.box(-L / 2 - 0.03, -d / 2 - 0.05, 1.0, L / 2 + 0.03, d / 2, 1.05, "Granite")
    # register
    mb.box(L / 2 - 0.6, 0.0, 1.05, L / 2 - 0.25, 0.3, 1.12, "BlackGloss")
    mb.box(L / 2 - 0.55, 0.08, 1.12, L / 2 - 0.3, 0.1, 1.35, "Screen")
    if kind == "cafe":
        # espresso machine and pastry case
        mb.box(-L / 2 + 0.2, 0.05, 1.05, -L / 2 + 0.95, 0.33, 1.5, "Steel")
        for k in range(2):
            x = -L / 2 + 0.38 + k * 0.38
            mb.cyl(x, 0.02, 0.03, 1.2, 1.3, "Chrome", 10)
            mb.cyl(x, -0.02, 0.045, 1.12, 1.17, "Ceramic", 12)
        mb.box(-0.6, -d / 2, 1.05, 0.6, d / 2 - 0.1, 1.45, "Glass")
        mb.box(-0.6, -d / 2, 1.2, 0.6, d / 2 - 0.1, 1.215, "Glass")
        for k in range(10):
            x = -0.52 + (k % 5) * 0.24
            z = 1.06 if k < 5 else 1.22
            mb.tint(R.choice([(0.85, 0.55, 0.25), (0.6, 0.3, 0.15), (0.95, 0.85, 0.65), (0.9, 0.4, 0.5)]))
            mb.cyl(x, -0.05, 0.07, z, z + 0.05, "Canvas", 12)
        mb.tint((1, 1, 1))
    elif kind == "market":
        # conveyor belt, card reader, candy rack facing the customer and a cigarette/lotto unit behind
        mb.box(-L / 2 + 0.05, -d / 2 + 0.05, 1.05, L / 2 - 0.7, -d / 2 + 0.45, 1.07, "BlackGloss")
        mb.box(-L / 2 + 0.05, -d / 2 + 0.03, 1.05, L / 2 - 0.7, -d / 2 + 0.05, 1.1, "Steel")
        mb.box(L / 2 - 0.65, -d / 2 + 0.05, 1.05, L / 2 - 0.5, -d / 2 + 0.15, 1.2, "BlackGloss")
        _products(mb, R, -L / 2 + 0.1, L / 2 - 0.1, -d / 2 - 0.3, -d / 2 - 0.02, 0.1, 0.2)
        mb.box(-L / 2 + 0.05, -d / 2 - 0.32, 0.08, L / 2 - 0.05, -d / 2 - 0.02, 0.1, "Steel")
        mb.box(-L / 2 + 0.05, -d / 2 - 0.32, 0.5, L / 2 - 0.05, -d / 2 - 0.02, 0.52, "Steel")
        _products(mb, R, -L / 2 + 0.1, L / 2 - 0.1, -d / 2 - 0.3, -d / 2 - 0.02, 0.52, 0.2)
    return mb.build(c.coll, bevel=0.004)


def menu_boards(c, side, along, n, z):
    mb = MB(c.nm("Menu"))
    w = 0.9
    for k in range(n):
        x = (k - (n - 1) / 2) * (w + 0.08)
        mb.box(x - w / 2, -0.03, -0.35, x + w / 2, 0.0, 0.35, "BlackGloss")
        for j in range(7):
            mb.tint((0.95, 0.92, 0.85))
            mb.box(x - w / 2 + 0.08, -0.034, 0.22 - j * 0.08, x + w / 2 - 0.08 - (j % 3) * 0.12, -0.03, 0.235 - j * 0.08, "Canvas")
        mb.tint((1, 1, 1))
    ob = mb.build(c.coll)
    x, y = c.pos(side, along, 0.0)
    from furnish import ROT_AG
    place(ob, x, y, c.zf + z, ROT_AG[side])
    c.obs.append(ob)


def cafe_table(c):
    mb = MB(c.nm("CTable"))
    mb.cyl(0, 0, 0.36, 0.73, 0.76, "Granite", 24)
    mb.cyl(0, 0, 0.03, 0.03, 0.73, "Iron", 10)
    mb.cyl(0, 0, 0.22, 0.0, 0.03, "Iron", 20)
    mb.cyl(0.12, 0.05, 0.045, 0.76, 0.85, "Ceramic", 12)
    return mb.build(c.coll, bevel=0.004)


def washer(mb, x, R, dryer=False, z0=0.0, h=0.92, yb=0.0, s=1):
    """One machine, back at y=yb, front toward s*-y."""
    w, d = 0.68, 0.72
    Y = lambda v: yb + s * v
    def bx(a, ya, za, b, yb2, zb, m):
        y1, y2 = sorted((Y(ya), Y(yb2)))
        mb.box(a, y1, za, b, y2, zb, m)
    bx(x - w / 2, -d, z0, x + w / 2, 0.0, z0 + h, "Ceramic" if not dryer else "Steel")
    zc = z0 + h * 0.45
    F = lambda t, n, z: (t, Y(-d - n), z)
    for r, n0, n1, m in ((0.2, -0.01, 0.03, "Chrome"), (0.16, 0.03, 0.035, "Glass")):
        pts = [(x + r * math.cos(2 * math.pi * k / 20), zc + r * math.sin(2 * math.pi * k / 20)) for k in range(20)]
        if s < 0:
            pts = pts[::-1]
        mb.slab(pts, F, n0, n1, m)
    bx(x - w / 2 + 0.03, -d - 0.02, z0 + h - 0.16, x + w / 2 - 0.03, -d, z0 + h - 0.04, "BlackGloss")
    bx(x + 0.15, -d - 0.025, z0 + h - 0.13, x + 0.28, -d - 0.02, z0 + h - 0.07, "Screen")


def machine_row(c, L, R, stacked):
    mb = MB(c.nm("Machines"))
    n = int(L / 0.72)
    for k in range(n):
        x = -L / 2 + 0.36 + k * 0.72
        if stacked:
            washer(mb, x, R, True, 0.0, 0.85)
            washer(mb, x, R, True, 0.87, 0.85)
        else:
            washer(mb, x, R, False)
    return mb.build(c.coll, bevel=0.01)


def shelving(c, L, R, h=2.1, d=0.5):
    mb = MB(c.nm("Shelving"))
    for x in (-L / 2, L / 2 - 0.04):
        mb.box(x, -d, 0.0, x + 0.04, 0.0, h, "Steel")
    for z in (0.1, 0.6, 1.1, 1.6, 2.05):
        mb.box(-L / 2, -d, z - 0.03, L / 2, 0.0, z, "Steel")
        if z < 2.0:
            x = -L / 2 + 0.06
            while x < L / 2 - 0.3:
                bw = R.uniform(0.25, 0.5)
                bh = R.uniform(0.2, 0.42)
                g = R.uniform(0.8, 1.15)
                mb.tint((g, g, g))
                mb.box(x, -d + 0.03, z, x + bw - 0.02, -0.03, z + bh, "Cardboard")
                x += bw
            mb.tint((1, 1, 1))
    return mb.build(c.coll, bevel=0.003)


def fluor(c, x, y, watts=60.0, cool=True):
    mb = MB(c.nm("Panel"))
    mb.box(-0.6, -0.15, -0.04, 0.6, 0.15, 0.0, "Steel")
    mb.box(-0.57, -0.12, -0.045, 0.57, 0.12, -0.04, "LampCool")
    ob = mb.build(c.coll)
    place(ob, x, y, c.ceil)
    c.obs.append(ob)
    FU.light(c.coll, ob, (0, 0, -0.25), watts, color=(0.9, 0.95, 1.0) if cool else (1.0, 0.85, 0.65), radius=0.3, name=c.nm("PL"))


# ------------------------------------------------------------------------------------- rooms
def shop(c):
    R = c.R
    kind = c.room.shop
    ix0, iy0, ix1, iy1 = c.ix0, c.iy0, c.ix1, c.iy1
    w, d = ix1 - ix0, iy1 - iy0
    cx = (ix0 + ix1) / 2
    door_left = c.room.x0 > 1e-6
    if kind == "bar":
        return hotel_bar(c)
    if kind == "cafe":
        L = min(w - 1.6, 5.2)
        al = ix1 - 0.4 - L / 2 if door_left else ix0 + 0.4 + L / 2
        x, y = c.pos("N", al, 1.4)
        c.put(counter(c, L, R, "cafe"), x, y, 0, L + 0.2, 1.0)
        c.occ.append((al - L / 2, y, al + L / 2, iy1))
        menu_boards(c, "N", al, 3, 2.3)
        for k in (-1, 0, 1):
            x, y = c.pos("N", al + k * L * 0.33, 1.4)
            p = FU.pendant(c.coll, c.nm("PendC"), 1.3, 0.16, 40.0)
            place(p, x, y, c.ceil)
            c.obs.append(p)
        # window bar with stools facing the street
        Lb = min(w * 0.55, 5.5)
        bx = ix1 - 0.3 - Lb / 2 if door_left else ix0 + 0.3 + Lb / 2
        bar = MB(c.nm("WinBar"))
        bar.box(-Lb / 2, -0.2, 1.02, Lb / 2, 0.2, 1.06, "WoodMid")
        for k in range(int(Lb / 1.4) + 1):
            xx = -Lb / 2 + 0.1 + k * (Lb - 0.2) / max(1, int(Lb / 1.4))
            bar.box(xx - 0.03, -0.03, 0.0, xx + 0.03, 0.03, 1.02, "Iron")
        if c.try_put(lambda: bar.build(c.coll, bevel=0.004), bx, iy0 + 0.3, 0, Lb, 0.42):
            for k in range(int(Lb / 0.65)):
                xx = bx - Lb / 2 + 0.33 + k * 0.65
                c.try_put(lambda: FU.stool(c.coll, c.nm("BStool")), xx, iy0 + 0.82, R.uniform(0, 90), 0.4, 0.4)
                if R.random() < 0.5:
                    cup = MB(c.nm("Cup"))
                    cup.cyl(0, 0, 0.045, 0.0, 0.1, "Ceramic", 12)
                    c.put(cup.build(c.coll), xx + R.uniform(-0.1, 0.1), iy0 + 0.35, 0, z=c.zf + 1.06)
        for gy in range(3):
            for gx in range(int(w / 1.9)):
                x = ix0 + 0.95 + gx * 1.9 + (0.4 if gy % 2 else 0.0)
                y = iy0 + 2.0 + gy * 1.7
                if c.fits((x - 0.85, y - 0.4, x + 0.85, y + 0.4)):
                    c.put(cafe_table(c), x, y, 0, 1.7, 0.8)
                    for s in (-1, 1):
                        c.put(FU.chair(c.coll, c.nm("CChair")), x + s * 0.6, y, (90 if s < 0 else -90) + R.uniform(-15, 15))
        for x, y in c.corners(0.5, 0.35)[:2]:
            c.put(FU.plant(c.coll, c.nm("Plant"), R, R.uniform(1.0, 1.6), 0.24, 14, 0.09), x, y, 0, 0.5, 0.5)
        for side in ("W", "E"):
            if c.wall_ok(side, iy0 + 1.0, iy0 + 2.2, 2.6):
                c.art(side, iy0 + 1.6, 1.0, 0.8, 1.7)
        for gx in range(max(1, int(w / 3.2))):
            c.obs.append(FU.light(c.coll, None, (ix0 + (gx + 0.5) * w / max(1, int(w / 3.2)), iy0 + d * 0.4, c.ceil - 0.3), 110.0,
                                  name=c.nm("CL")))
    elif kind == "market":
        side = "E" if door_left else "W"
        Lf = min(d - 2.2, 7.5)
        al = iy1 - 0.2 - Lf / 2
        c.against(lambda: fridge_wall(c, Lf, R), side, al, Lf, 0.82, origin=0.0)
        # checkout by the door
        dx = ix0 + 1.6 if door_left else ix1 - 1.6
        x, y = dx + (1.2 if door_left else -1.2), iy0 + 2.0
        c.try_put(lambda: counter(c, 1.8, R, "market"), x, y, 180, 1.8, 0.75)
        # gondolas running front-to-back
        x0 = ix0 + (2.4 if door_left else 0.6)
        x1 = ix1 - (1.6 if door_left else 2.6)
        if not door_left:
            x0, x1 = ix0 + 1.6, ix1 - 2.4
        n = max(1, int((x1 - x0) / 2.1))
        Lg = min(5.0, d - 4.2)
        for k in range(n):
            gx = x0 + 0.45 + k * (x1 - x0 - 0.9) / max(1, n - 1) if n > 1 else (x0 + x1) / 2
            gy = iy0 + 3.2 + Lg / 2
            if c.fits(c.rect(gx, gy, 90, Lg, 0.9)):
                c.put(gondola(c, Lg, R), gx, gy, 90, Lg, 0.9)
        for gx in range(max(1, int(w / 2.6))):
            for gy in range(max(1, int(d / 2.8))):
                fluor(c, ix0 + (gx + 0.5) * w / max(1, int(w / 2.6)), iy0 + (gy + 0.5) * d / max(1, int(d / 2.8)), 45.0)
    else:  # laundry
        laundry(c)


def cart(c, R):
    """Wire laundry cart with hanging rod on castors."""
    mb = MB(c.nm("Cart"))
    w, d, h = 0.75, 0.5, 0.72
    for x in (-w / 2, w / 2):
        for y in (-d / 2, d / 2):
            mb.box(x - 0.012, y - 0.012, 0.08, x + 0.012, y + 0.012, h, "Chrome")
            mb.cyl(x, y, 0.035, 0.0, 0.07, "BlackGloss", 10)
    for z in (0.35, h):
        mb.box(-w / 2, -d / 2 - 0.01, z - 0.012, w / 2, -d / 2 + 0.01, z, "Chrome")
        mb.box(-w / 2, d / 2 - 0.01, z - 0.012, w / 2, d / 2 + 0.01, z, "Chrome")
        mb.box(-w / 2 - 0.01, -d / 2, z - 0.012, -w / 2 + 0.01, d / 2, z, "Chrome")
        mb.box(w / 2 - 0.01, -d / 2, z - 0.012, w / 2 + 0.01, d / 2, z, "Chrome")
    for k in range(9):
        x = -w / 2 + k * w / 8
        mb.box(x - 0.004, -d / 2, 0.35, x + 0.004, d / 2, 0.355, "Chrome")
    for x in (-w / 2, w / 2):
        mb.box(x - 0.012, -0.012, h, x + 0.012, 0.012, 1.75, "Chrome")
    mb.box(-w / 2, -0.012, 1.74, w / 2, 0.012, 1.76, "Chrome")
    for k in range(R.randint(0, 3)):
        x = -0.25 + k * 0.2
        mb.tint(R.choice(VIVID))
        mb.box(x - 0.18, -0.01, 1.05, x + 0.18, 0.01, 1.72, "Canvas")
    if R.random() < 0.6:
        mb.tint(R.choice(VIVID))
        mb.box(-0.3, -0.18, 0.36, 0.25, 0.2, 0.62, "Canvas")
    mb.tint((1, 1, 1))
    return mb.build(c.coll, bevel=0.002)


def island(c, L, R):
    """Back-to-back washers with a utility chase and a folding top (long axis x, centred on the origin)."""
    mb = MB(c.nm("Island"))
    n = int(L / 0.72)
    L = n * 0.72
    mb.box(-L / 2, -0.06, 0.0, L / 2, 0.06, 1.25, "TrimWhite")
    for k in range(n):
        x = -L / 2 + 0.36 + k * 0.72
        washer(mb, x, R, False, 0.0, 0.92, yb=-0.06, s=1)
        washer(mb, x, R, False, 0.0, 0.92, yb=0.06, s=-1)
    mb.tint((0.92, 0.9, 0.86))
    mb.box(-L / 2 - 0.05, -0.8, 0.93, L / 2 + 0.05, 0.8, 0.97, "Granite")
    mb.tint((1, 1, 1))
    return mb.build(c.coll, bevel=0.006)


def laundry(c):
    R = c.R
    ix0, iy0, ix1, iy1 = c.ix0, c.iy0, c.ix1, c.iy1
    w, d = ix1 - ix0, iy1 - iy0
    door_left = c.room.x0 > 1e-6
    sw, ss = ("E", "W") if door_left else ("W", "E")
    Lw = min(d - 2.2, 9.0)
    c.against(lambda: machine_row(c, Lw, R, False), sw, iy1 - 0.2 - Lw / 2, Lw, 0.74, origin=0.0)
    c.against(lambda: machine_row(c, Lw, R, True), ss, iy1 - 0.2 - Lw / 2, Lw, 0.74, origin=0.0)
    # stacked dryers along the back wall
    for a, b in c.free("N", 2.0):
        if b - a > 1.6:
            Ln = min(b - a - 0.3, 7.2)
            c.against(lambda: machine_row(c, Ln, R, True), "N", (a + b) / 2, Ln, 0.74, origin=0.0)
            break
    # islands of back-to-back washers running front-to-back
    inner = w - 2 * 0.76 - 2 * 1.5
    n_is = max(1, min(3, int((inner + 1.5) / 3.3)))
    Li = min(d - 4.4, 5.8)
    xs = [ix0 + 0.76 + 1.5 + 0.85 + k * (inner - 1.7) / max(1, n_is - 1) for k in range(n_is)] if n_is > 1 else [(ix0 + ix1) / 2]
    yc = iy1 - 0.2 - 0.74 - 1.6 - Li / 2
    for x in xs:
        r = c.rect(x, yc, 90, Li + 0.1, 1.7)
        if c.fits(r):
            c.put(island(c, Li, R), x, yc, 90)
            c.occ.append(r)
    # folding tables near the front, seating facing the window
    yf = iy0 + 2.3
    for k, x in enumerate(xs):
        tb = MB(c.nm("Fold"))
        tb.box(-1.0, -0.38, 0.86, 1.0, 0.38, 0.9, "Granite")
        tb.box(-0.95, -0.33, 0.0, -0.9, 0.33, 0.86, "Chrome")
        tb.box(0.9, -0.33, 0.0, 0.95, 0.33, 0.86, "Chrome")
        tb.box(-0.95, -0.33, 0.25, 0.95, 0.33, 0.28, "TrimWhite")
        c.try_put(lambda: tb.build(c.coll, bevel=0.003), x, yf, 90, 2.0, 0.76)
    for k in range(int((w - 3.0) / 0.55)):
        x = ix0 + 1.5 + k * 0.55
        c.try_put(lambda: FU.chair(c.coll, c.nm("LChair")), x, iy0 + 0.75, 180 + R.uniform(-8, 8), 0.48, 0.48)
    for k in range(R.randint(2, 4)):
        for _ in range(12):
            x, y = R.uniform(ix0 + 1.2, ix1 - 1.2), R.uniform(iy0 + 1.4, iy1 - 2.0)
            if c.try_put(lambda: cart(c, R), x, y, R.uniform(0, 180), 0.8, 0.8):
                break
    vm = MB(c.nm("Vend"))
    vm.box(-0.45, -0.4, 0.0, 0.45, 0.4, 1.85, "BlackGloss")
    vm.box(-0.38, -0.405, 0.6, 0.15, -0.4, 1.75, "FridgeGlow")
    vm.box(0.2, -0.405, 1.2, 0.38, -0.4, 1.5, "Screen")
    vm.box(0.22, -0.41, 0.8, 0.36, -0.4, 0.95, "Chrome")
    c.against_any(lambda: vm.build(c.coll, bevel=0.005), (sw, ss, "N"), 0.9, 0.8, 1.9)
    ch = MB(c.nm("Changer"))
    ch.box(-0.3, -0.25, 0.0, 0.3, 0.0, 1.6, "Steel")
    ch.box(-0.2, -0.255, 1.0, 0.2, -0.25, 1.45, "Screen")
    ch.box(-0.05, -0.26, 0.7, 0.05, -0.25, 0.75, "BlackGloss")
    c.against_any(lambda: ch.build(c.coll, bevel=0.004), (sw, ss, "N"), 0.6, 0.27, 1.7, origin=0.0)
    # wall TV and posters
    tv = MB(c.nm("TV"))
    tv.box(-0.6, -0.06, -0.35, 0.6, 0.0, 0.35, "BlackGloss")
    tv.box(-0.57, -0.062, -0.32, 0.57, -0.06, 0.32, "Screen")
    tob = tv.build(c.coll, bevel=0.004)
    x, y = c.pos("N", ix0 + w * 0.5, 0.0)
    from furnish import ROT_AG
    place(tob, x, y, c.zf + 2.55, ROT_AG["N"])
    c.obs.append(tob)
    for side in (sw, ss):
        if c.wall_ok(side, iy0 + 0.6, iy0 + 1.6, 2.7):
            c.art(side, iy0 + 1.1, 0.7, 0.95, 2.1)
    for gx in range(max(1, int(w / 2.6))):
        for gy in range(max(1, int(d / 2.8))):
            fluor(c, ix0 + (gx + 0.5) * w / max(1, int(w / 2.6)), iy0 + (gy + 0.5) * d / max(1, int(d / 2.8)), 45.0)


def stock(c):
    R = c.R
    for side in ("W", "E", "N"):
        for a, b in c.free(side, 2.2):
            if b - a >= 1.4:
                L = min(b - a - 0.2, 3.0)
                c.against(lambda: shelving(c, L, R), side, (a + b) / 2, L, 0.5, origin=0.0)
                break
    fluor(c, (c.ix0 + c.ix1) / 2, (c.iy0 + c.iy1) / 2, 40.0, cool=False)


def lobby(c):
    if getattr(c.P, "hotel", False):
        return hotel_lobby(c)
    R = c.R
    mb = MB(c.nm("Mailboxes"))
    cols, rows = 4, 5
    for i in range(cols):
        for j in range(rows):
            x, z = -0.6 + i * 0.3, 0.9 + j * 0.2
            mb.box(x + 0.005, -0.06, z + 0.005, x + 0.295, 0.0, z + 0.195, "Steel")
            mb.box(x + 0.2, -0.07, z + 0.08, x + 0.26, -0.06, z + 0.11, "Chrome")
    side = "W"
    got = c.against(lambda: mb.build(c.coll, bevel=0.002), side, c.iy0 + 2.4, 1.2, 0.07, z=c.zf)
    c.plant(1, (1.1, 1.6))
    rob = FU.rug(c.coll, c.nm("Mat"), c.ix1 - c.ix0 - 0.5, 1.4, (0.25, 0.25, 0.28))
    place(rob, (c.ix0 + c.ix1) / 2, c.iy0 + 1.0, c.zf)
    c.obs.append(rob)
    for y in (c.iy0 + 1.5, c.iy0 + 4.5, c.iy1 - 2.0):
        c.ceiling_light((c.ix0 + c.ix1) / 2, y, "flush", 50.0)


def corridor(c):
    L = c.ix1 - c.ix0
    rob = FU.rug(c.coll, c.nm("Runner"), L - 0.6, c.iy1 - c.iy0 - 0.4, (0.35, 0.18, 0.15))
    place(rob, (c.ix0 + c.ix1) / 2, (c.iy0 + c.iy1) / 2, c.zf)
    c.obs.append(rob)
    n = max(1, int(L / 4.0))
    for k in range(n):
        c.ceiling_light(c.ix0 + L * (k + 0.5) / n, (c.iy0 + c.iy1) / 2, "flush", 35.0)


def stair_room(c):
    c.ceiling_light((c.ix0 + c.ix1) / 2, c.iy0 + 0.6, "flush", 40.0)


def furnish_special(c):
    n, k = c.room.name, c.room.kind
    if k == "shop":
        shop(c)
    elif k == "stock":
        stock(c)
    elif n == "lobby":
        lobby(c)
    elif n == "corridor":
        corridor(c)
    elif n == "stair":
        stair_room(c)


# ------------------------------------------------------------------------------------- hotel (art deco)
def hotel_desk(c, L, R):
    """Reception desk: stepped deco front with chrome bands, marble top, bell, screen, lamp. Guests at -y."""
    mb = MB(c.nm("Desk"))
    d = 0.75
    mb.tint((0.95, 0.93, 0.88))
    mb.box(-L / 2, -d / 2, 0.0, L / 2, d / 2, 1.05, "Plaster")
    mb.box(-L / 2 + 0.15, -d / 2 - 0.06, 0.0, L / 2 - 0.15, -d / 2, 1.0, "Plaster")
    mb.tint((1, 1, 1))
    for z in (0.3, 0.55, 0.8):
        mb.box(-L / 2 + 0.15, -d / 2 - 0.075, z, L / 2 - 0.15, -d / 2 - 0.06, z + 0.03, "Chrome")
    mb.box(-L / 2 - 0.04, -d / 2 - 0.12, 1.05, L / 2 + 0.04, d / 2 + 0.02, 1.1, "Marble")
    mb.box(-L / 2, -d / 2 - 0.09, 0.0, L / 2, -d / 2 - 0.02, 0.08, "BlackGloss")
    # staff side: lower work top, screen, keyboard
    mb.box(-L / 2 + 0.1, 0.0, 0.72, L / 2 - 0.1, d / 2, 0.76, "WoodMid")
    mb.box(0.2, 0.1, 1.1, 0.75, 0.13, 1.42, "Screen")
    mb.box(0.45, 0.13, 1.1, 0.5, 0.2, 1.25, "BlackGloss")
    mb.cyl(-0.4, -0.1, 0.05, 1.1, 1.13, "Chrome", 12)
    mb.cyl(-0.4, -0.1, 0.008, 1.13, 1.16, "Chrome", 6)
    mb.cyl(-L / 2 + 0.35, 0.05, 0.07, 1.1, 1.12, "Chrome", 12)
    mb.cyl(-L / 2 + 0.35, 0.05, 0.01, 1.12, 1.45, "Chrome", 6)
    mb.cyl(-L / 2 + 0.35, 0.05, 0.13, 1.42, 1.56, "Shade", 16)
    return mb.build(c.coll, bevel=0.004)


def key_wall(c, w, R):
    """Pigeon-hole key rack with a clock above. Back at local y=0, faces -y."""
    mb = MB(c.nm("Keys"))
    cols, rows = int(w / 0.22), 6
    mb.box(-w / 2 - 0.04, -0.2, -0.04, w / 2 + 0.04, 0.0, rows * 0.2 + 0.04, "WoodDark")
    for i in range(cols):
        for j in range(rows):
            x, z = -w / 2 + i * w / cols, j * 0.2
            mb.box(x + 0.01, -0.21, z + 0.01, x + w / cols - 0.01, -0.19, z + 0.19, "WoodMid")
            if R.random() < 0.6:
                mb.box(x + w / cols * 0.45, -0.23, z + 0.05, x + w / cols * 0.55, -0.21, z + 0.13, "Chrome")
    mb.cyl(0.0, -0.03, 0.22, rows * 0.2 + 0.25, rows * 0.2 + 0.27, "Chrome", 24)
    return mb.build(c.coll, bevel=0.002)


def hotel_lobby(c):
    R = c.R
    ix0, iy0, ix1, iy1 = c.ix0, c.iy0, c.ix1, c.iy1
    ystop = iy1
    for r in c.P.rooms:
        if r.name == "stair" and r.lvl == 1:
            ystop = r.y0 + 1.3
    cx = (ix0 + ix1) / 2
    # reception along the west side, guests facing west
    yd = min(iy0 + 5.2, ystop - 1.8)
    L = 2.6
    c.try_put(lambda: hotel_desk(c, L, R), ix0 + 1.45, yd, 90, L, 0.9)
    c.occ.append((ix0, yd - L / 2, ix0 + 1.0, yd + L / 2))
    ob = key_wall(c, 1.8, R)
    place(ob, ix0 + 0.01, yd, c.zf + 1.05, 90)
    c.obs.append(ob)
    # lounge on the east side: sofa, armchairs, coffee table
    ys = iy0 + 4.6
    so = c.against(lambda: FU.sofa(c.coll, c.nm("Sofa"), 2.1, 0.9, "Plush", (0.45, 0.85, 0.8)), "E", ys, 2.1, 0.9)
    if so:
        tb = MB(c.nm("CTab"))
        tb.cyl(0, 0, 0.45, 0.4, 0.44, "Marble", 24)
        tb.cyl(0, 0, 0.12, 0.0, 0.4, "Chrome", 16)
        c.try_put(lambda: tb.build(c.coll, bevel=0.003), ix1 - 1.75, ys, 0, 0.9, 0.9)
        for dy in (-1.0, 1.0):
            c.try_put(lambda: FU.armchair(c.coll, c.nm("Arm"), "Plush"), ix1 - 2.75, ys + dy, -90 + dy * 25, 0.8, 0.8)
        c.art("E", ys, 1.4, 0.9, 1.75)
    rob = FU.rug(c.coll, c.nm("Rug"), min(3.0, ix1 - ix0 - 1.2), 3.6, (0.55, 0.75, 0.75))
    place(rob, cx + 0.4, ys, c.zf)
    c.obs.append(rob)
    for (x, y) in ((ix0 + 0.45, iy0 + 0.45), (ix1 - 0.45, iy0 + 0.45)):
        c.put(FU.plant(c.coll, c.nm("Palm"), R, R.uniform(1.6, 2.1), 0.3, 18, 0.12), x, y, R.uniform(0, 360), 0.6, 0.6)
    for y in (iy0 + 2.0, ys):
        c.ceiling_light(cx, y, "chandelier")
    c.obs.append(FU.light(c.coll, None, (cx, iy0 + 3.5, c.ceil - 0.5), 120.0, name=c.nm("LL")))


def back_bar(c, L, R):
    """Back bar: cabinet, mirror, three lit glass shelves of bottles. Back at local y=0, front toward -y."""
    mb = MB(c.nm("BackBar"))
    d = 0.55
    mb.box(-L / 2, -d, 0.0, L / 2, 0.0, 0.95, "WoodDark")
    mb.box(-L / 2 - 0.02, -d - 0.02, 0.95, L / 2 + 0.02, 0.0, 0.99, "Granite")
    mb.box(-L / 2, -0.03, 0.99, L / 2, 0.0, 2.45, "Mirror")
    for x in (-L / 2, L / 2 - 0.08):
        mb.box(x, -0.3, 0.99, x + 0.08, 0.0, 2.55, "WoodDark")
    mb.box(-L / 2, -0.32, 2.45, L / 2, 0.0, 2.55, "WoodDark")
    for z in (1.25, 1.65, 2.05):
        mb.box(-L / 2 + 0.08, -0.26, z, L / 2 - 0.08, -0.03, z + 0.015, "Glass")
        mb.box(-L / 2 + 0.08, -0.05, z + 0.015, L / 2 - 0.08, -0.03, z + 0.03, "LampWarm")
        x = -L / 2 + 0.16
        while x < L / 2 - 0.14:
            h = R.uniform(0.22, 0.34)
            r = R.uniform(0.03, 0.045)
            mb.tint(R.choice([(0.45, 0.2, 0.05), (0.1, 0.3, 0.12), (0.85, 0.8, 0.7), (0.5, 0.06, 0.08), (0.2, 0.25, 0.5),
                              (0.9, 0.6, 0.15), (0.1, 0.1, 0.1)]))
            mb.cyl(x, -0.14, r, z + 0.015, z + 0.015 + h * 0.7, "Paint", 10)
            mb.cyl(x, -0.14, r * 0.35, z + 0.015 + h * 0.7, z + 0.015 + h, "Paint", 8)
            x += r * 2 + R.uniform(0.02, 0.06)
        mb.tint((1, 1, 1))
    for k in range(int(L / 0.9)):
        x = -L / 2 + 0.45 + k * 0.9
        mb.cyl(x, -0.3, 0.035, 0.99, 1.09, "Glass", 10)
    return mb.build(c.coll, bevel=0.003)


def bar_counter(c, L, R, neon):
    """Bar counter: rounded deco ends, chrome bands, neon under the top lip, foot rail. Guests at -y."""
    mb = MB(c.nm("BarC"))
    d = 0.65
    mb.tint((0.5, 0.4, 0.35))
    mb.box(-L / 2 + d / 2, -d / 2, 0.0, L / 2 - d / 2, d / 2, 1.05, "WoodDark")
    mb.cyl(-L / 2 + d / 2, 0.0, d / 2, 0.0, 1.05, "WoodDark", 24)
    mb.cyl(L / 2 - d / 2, 0.0, d / 2, 0.0, 1.05, "WoodDark", 24)
    mb.tint((1, 1, 1))
    for z in (0.25, 0.5, 0.75):
        mb.box(-L / 2 + d / 2, -d / 2 - 0.012, z, L / 2 - d / 2, -d / 2, z + 0.025, "Chrome")
    mb.box(-L / 2 + d / 2, -d / 2 - 0.12, 1.05, L / 2 - d / 2, d / 2 + 0.02, 1.1, "Granite")
    mb.cyl(-L / 2 + d / 2, 0.0, d / 2 + 0.1, 1.05, 1.1, "Granite", 24)
    mb.cyl(L / 2 - d / 2, 0.0, d / 2 + 0.1, 1.05, 1.1, "Granite", 24)
    mb.box(-L / 2 + d / 2, -d / 2 - 0.1, 1.0, L / 2 - d / 2, -d / 2 - 0.08, 1.04, neon)
    for x in (-L / 2 + d / 2 + 0.1, L / 2 - d / 2 - 0.1):
        mb.box(x - 0.015, -d / 2 - 0.3, 0.0, x + 0.015, -d / 2 - 0.26, 0.2, "Chrome")
    mb.tube([Vector((-L / 2 + d / 2 + 0.1, -d / 2 - 0.28, 0.2)), Vector((L / 2 - d / 2 - 0.1, -d / 2 - 0.28, 0.2))],
            [0.025, 0.025], "Chrome", 10)
    for k in range(int(L / 1.1)):
        x = -L / 2 + 0.6 + k * 1.1 + R.uniform(-0.2, 0.2)
        mb.cyl(x, -0.1, 0.006, 1.1, 1.22, "Glass", 6)
        mb.cyl(x, -0.1, 0.05, 1.22, 1.3, "Glass", 12)
    return mb.build(c.coll, bevel=0.004)


def hotel_bar(c):
    R = c.R
    ix0, iy0, ix1, iy1 = c.ix0, c.iy0, c.ix1, c.iy1
    w = ix1 - ix0
    neon = R.choice(["NeonPink", "NeonBlue"])
    L = min(w - 1.2, 6.5)
    got = c.against_any(lambda: back_bar(c, L, R), ["N"], L, 0.6, 2.6, origin=0.0)
    al = got[1] if got else (ix0 + ix1) / 2
    yb = iy1 - 0.6 - 1.15
    Lc = L - 0.4
    c.try_put(lambda: bar_counter(c, Lc, R, neon), al, yb, 0, Lc, 0.9)
    c.occ.append((al - Lc / 2, yb, al + Lc / 2, iy1))
    n = int((Lc - 0.6) / 0.65)
    for k in range(n):
        x = al - Lc / 2 + 0.6 + k * 0.65
        c.try_put(lambda: FU.stool(c.coll, c.nm("Stool")), x, yb - 0.75, R.uniform(0, 90), 0.42, 0.42)
    for k in range(3):
        p = FU.pendant(c.coll, c.nm("PendB"), 1.5, 0.14, 35.0)
        place(p, al + (k - 1) * Lc * 0.33, yb, c.ceil)
        c.obs.append(p)
    from block import sign_text
    c.obs.append(sign_text(c.coll, "COCKTAILS", (al, iy1 - 0.04, c.zf + 3.0), 0.32, neon, c.nm("Neon"), extrude=0.02))
    col = (1, 0.3, 0.6) if neon == "NeonPink" else (0.3, 0.5, 1)
    c.obs.append(FU.light(c.coll, None, (al, iy1 - 0.5, c.zf + 3.0), 30.0, color=col, name=c.nm("NL")))
    # lounge by the windows: low tables with pairs of plush armchairs
    for gx in range(max(1, int(w / 2.6))):
        x = ix0 + 1.3 + gx * 2.6
        y = iy0 + 1.6
        if c.fits((x - 1.1, y - 0.6, x + 1.1, y + 0.6)):
            tb = MB(c.nm("LTab"))
            tb.cyl(0, 0, 0.32, 0.5, 0.53, "Marble", 20)
            tb.cyl(0, 0, 0.05, 0.0, 0.5, "Chrome", 10)
            tb.cyl(0.08, 0.05, 0.035, 0.53, 0.66, "Glass", 10)
            c.put(tb.build(c.coll, bevel=0.003), x, y, 0, 0.7, 0.7)
            for s in (-1, 1):
                c.put(FU.armchair(c.coll, c.nm("LArm"), "Plush"), x + s * 0.72, y, s * 90 + R.uniform(-15, 15), 0.8, 0.8)
    for x, y in c.corners(0.5, 0.35)[:2]:
        c.put(FU.plant(c.coll, c.nm("Plant"), R, R.uniform(1.3, 1.9), 0.26, 16, 0.1), x, y, 0, 0.5, 0.5)
    for gx in range(max(1, int(w / 3.4))):
        c.obs.append(FU.light(c.coll, None, (ix0 + (gx + 0.5) * w / max(1, int(w / 3.4)), iy0 + 2.0, c.ceil - 0.3), 45.0,
                              color=(1.0, 0.7, 0.45), name=c.nm("BL")))
