"""Downtown high-rise generator (LA style: glass curtain walls, stone grids, ribbon windows, helipad roofs).

Local frame: street front faces -y at y=0, x runs 0..W, z up.  A tower is a stack of masses (podium + shaft with
optional setbacks).  Every typical floor is built once per (mass, fit-out variant) and then instanced as linked
duplicates up the shaft, so a 40-storey tower stays light.

build(coll, style, seed, W, D, floors) -> (obs, lights, info)
"""
import math

import bpy

import furniture as FU
from kit import MB, place, rng

H0 = 6.2        # lobby floor-to-floor
HF = 3.9        # typical floor-to-floor
SLAB = 0.3
CH = 2.85       # office ceiling height (plenum above)
STYLES = ("curtain", "frame", "ribbon")


def zf(l):
    return 0.0 if l == 0 else H0 + (l - 1) * HF


# --------------------------------------------------------------------------------------------- helpers
def sides(x0, y0, x1, y1):
    """(name, length, F) for the four faces; F(t, n, z) with n>0 outward, t running counter-clockwise."""
    return [
        ("S", x1 - x0, lambda t, n, z: (x0 + t, y0 - n, z)),
        ("E", y1 - y0, lambda t, n, z: (x1 + n, y0 + t, z)),
        ("N", x1 - x0, lambda t, n, z: (x1 - t, y1 + n, z)),
        ("W", y1 - y0, lambda t, n, z: (x0 - n, y1 - t, z)),
    ]


def fbox(mb, F, t0, t1, n0, n1, z0, z1, mat):
    a, b = F(t0, n0, z0), F(t1, n1, z1)
    mb.box(min(a[0], b[0]), min(a[1], b[1]), min(a[2], b[2]), max(a[0], b[0]), max(a[1], b[1]), max(a[2], b[2]), mat)


def instance(src, coll, z):
    ob = src.copy()          # shares mesh data
    coll.objects.link(ob)
    ob.location.z = z
    return ob


# --------------------------------------------------------------------------------------------- facades
def facade_floor(mb, rect, h, sty, glass):
    """One storey of envelope for a rectangular mass, local z 0..h (z=0 is the finished floor)."""
    x0, y0, x1, y1 = rect
    kind = sty["kind"]
    spd = h - CH - 0.05          # spandrel covers plenum + slab
    for name, L, F in sides(x0, y0, x1, y1):
        if kind == "curtain":
            mod = sty["mod"]
            n = max(1, round(L / mod))
            m = L / n
            fbox(mb, F, 0.0, L, -0.04, -0.01, 0.0, h - spd, glass)
            fbox(mb, F, 0.0, L, -0.05, 0.0, h - spd, h, "Spandrel")
            fbox(mb, F, 0.0, L, -0.02, 0.05, h - spd - 0.04, h - spd + 0.04, "Aluminum")
            fbox(mb, F, 0.0, L, -0.02, 0.04, -0.03, 0.03, "Aluminum")
            fd = sty["fin"]
            for i in range(n + 1):
                t = i * m
                w = 0.06 if 0 < i < n else 0.12
                fbox(mb, F, max(0.0, t - w / 2), min(L, t + w / 2), -0.05, fd, 0.0, h, "Aluminum")
        elif kind == "frame":
            bay = sty["bay"]
            n = max(1, round(L / bay))
            m = L / n
            col = 0.55
            # recessed glass and a heavy stone grid
            fbox(mb, F, 0.0, L, -0.42, -0.39, 0.0, h, glass)
            fbox(mb, F, 0.0, L, -0.4, 0.05, h - spd, h, "Limestone")
            fbox(mb, F, 0.0, L, -0.4, 0.0, 0.0, 0.55, "Limestone")
            for i in range(n + 1):
                t = i * m
                a, b = max(0.0, t - col / 2), min(L, t + col / 2)
                fbox(mb, F, a, b, -0.4, 0.12, 0.0, h, "Limestone")
            for i in range(n):
                t = (i + 0.5) * m
                fbox(mb, F, t - 0.03, t + 0.03, -0.42, -0.36, 0.55, h - spd, "FrameBlack")
            fbox(mb, F, 0.0, L, -0.4, -0.34, 0.55, 0.6, "FrameBlack")
        else:  # ribbon
            mod = 1.5
            n = max(1, round(L / mod))
            m = L / n
            band = max(spd + 0.25, 1.25)
            fbox(mb, F, 0.0, L, -0.04, -0.01, 0.0, h - band, glass)
            fbox(mb, F, 0.0, L, -0.06, 0.18, h - band, h, "PanelWhite")
            fbox(mb, F, 0.0, L, -0.02, 0.22, h - band - 0.04, h - band, "PanelWhite")
            for i in range(n + 1):
                t = i * m
                fbox(mb, F, max(0.0, t - 0.03), min(L, t + 0.03), -0.05, 0.03, 0.0, h - band, "FrameBlack")


def lobby_facade(mb, rect, h, sty, glass, entry_t):
    """Double-height glass lobby with heavy mullions, revolving door and canopy on the south face."""
    x0, y0, x1, y1 = rect
    for name, L, F in sides(x0, y0, x1, y1):
        n = max(1, round(L / 3.0))
        m = L / n
        fbox(mb, F, 0.0, L, -0.05, -0.02, 0.0, h - 0.9, "Glass")
        fbox(mb, F, 0.0, L, -0.1, 0.12, h - 0.9, h, "Spandrel" if sty["kind"] != "frame" else "Limestone")
        fbox(mb, F, 0.0, L, -0.08, 0.04, 2.9, 2.98, "FrameBlack")
        fbox(mb, F, 0.0, L, -0.08, 0.04, 0.0, 0.1, "FrameBlack")
        for i in range(n + 1):
            t = i * m
            w = 0.1 if 0 < i < n else 0.5
            fbox(mb, F, max(0.0, t - w / 2), min(L, t + w / 2), -0.1, 0.12, 0.0, h, "FrameBlack" if w < 0.3 else
                 ("Limestone" if sty["kind"] == "frame" else "Aluminum"))
        if name == "S":
            # revolving door drum + canopy
            t = entry_t
            cx, cy, _ = F(t, 0.0, 0.0)
            mb.cyl(cx, cy, 1.25, 0.0, 0.08, "Steel", 32)
            mb.cyl(cx, cy, 1.25, 2.55, 2.75, "Steel", 32)
            for k in range(4):
                a = k * math.pi / 2 + 0.4
                mb.box(cx + 0.6 * math.cos(a) - 0.02, cy + 0.6 * math.sin(a) - 0.02, 0.08,
                       cx + 0.6 * math.cos(a) + 0.02, cy + 0.6 * math.sin(a) + 0.02, 2.55, "Steel")
            for k in range(28):
                a = math.pi * (0.15 + 0.7 * k / 27) + math.pi
                if 0.35 < k / 27 < 0.65:
                    continue
                mb.box(cx + 1.22 * math.cos(a) - 0.03, cy + 1.22 * math.sin(a) - 0.03, 0.08,
                       cx + 1.22 * math.cos(a) + 0.03, cy + 1.22 * math.sin(a) + 0.03, 2.55, "Glass")
            for dt in (-2.6, 2.6):
                fbox(mb, F, t + dt - 0.9, t + dt + 0.9, -0.06, 0.02, 0.0, 2.6, "Glass")
                fbox(mb, F, t + dt - 0.02, t + dt + 0.02, -0.07, 0.03, 0.0, 2.6, "Steel")
            fbox(mb, F, t - 5.0, t + 5.0, 0.0, 3.2, 3.6, 3.85, "Aluminum")
            fbox(mb, F, t - 5.05, t + 5.05, 0.0, 3.25, 3.55, 3.6, "FrameBlack")
            fbox(mb, F, t - 4.6, t + 4.6, 0.3, 2.9, 3.54, 3.55, "LampCool")


# --------------------------------------------------------------------------------------------- interiors
def core_box(mb, core, h, lobby=False):
    cx0, cy0, cx1, cy1 = core
    mb.box(cx0, cy0, 0.0, cx1, cy1, h, "Concrete" if not lobby else "Limestone",
           mats={"y-": "Paint", "y+": "Paint", "x-": "Paint", "x+": "Paint"} if not lobby else None)
    # elevator doors on the long faces
    n = max(2, int((cx1 - cx0 - 1.0) / 2.4))
    for k in range(n):
        x = cx0 + (cx1 - cx0) * (k + 0.5) / n
        for y, s in ((cy0, -1), (cy1, 1)):
            yy = (y - 0.035, y) if s < 0 else (y, y + 0.035)
            mb.box(x - 0.65, yy[0], 0.0, x + 0.65, yy[1], 2.55, "Steel")
            ys = (yy[0] - 0.003, yy[1]) if s < 0 else (yy[0], yy[1] + 0.003)
            mb.box(x - 0.008, ys[0], 0.02, x + 0.008, ys[1], 2.5, "FrameBlack")
            mb.box(x - 0.75, yy[0], 2.55, x + 0.75, yy[1], 2.7, "Chrome")
            mb.box(x + 0.85, ys[0], 1.0, x + 0.95, ys[1], 1.2, "Chrome")


def workstation_row(mb, x, y0, y1, R, occupied=0.8):
    """Back-to-back benching along y from y0 to y1, centred on x (desks 1.6 wide, 0.8 deep each side)."""
    L = y1 - y0
    n = int(L / 1.6)
    if n < 1:
        return
    mb.box(x - 0.82, y0, 0.72, x + 0.82, y0 + n * 1.6, 0.75, "TrimWhite")
    mb.box(x - 0.02, y0, 0.75, x + 0.02, y0 + n * 1.6, 1.15, "Fabric")
    for k in range(n + 1):
        yy = y0 + k * 1.6
        mb.box(x - 0.8, yy - 0.025, 0.0, x - 0.75, yy + 0.025, 0.72, "Steel")
        mb.box(x + 0.75, yy - 0.025, 0.0, x + 0.8, yy + 0.025, 0.72, "Steel")
    for k in range(n):
        yc = y0 + k * 1.6 + 0.8
        for s in (-1, 1):
            if R.random() > occupied:
                continue
            mx = x + s * 0.25
            mb.box(mx - 0.02 * s - 0.02, yc - 0.3, 0.9, mx - 0.02 * s + 0.02, yc + 0.3, 1.25, "BlackGloss")
            mb.box(mx - 0.015, yc - 0.28, 0.92, mx + 0.015, yc + 0.28, 1.23, "Screen")
            mb.box(mx - 0.05, yc - 0.04, 0.75, mx + 0.05, yc + 0.04, 0.9, "BlackGloss")
            mb.box(x + s * 0.5 - 0.12, yc - 0.22, 0.75, x + s * 0.5 + 0.06, yc + 0.22, 0.765, "BlackGloss")
            if R.random() < 0.4:
                mb.tint((R.uniform(0.7, 1.0), R.uniform(0.7, 1.0), R.uniform(0.7, 1.0)))
                mb.box(x + s * 0.6, yc + 0.35, 0.75, x + s * 0.72, yc + 0.6, 0.78, "Canvas")
                mb.tint((1, 1, 1))
            # task chair
            cx, cy = x + s * 1.15 + R.uniform(-0.1, 0.1), yc + R.uniform(-0.15, 0.15)
            mb.cyl(cx, cy, 0.3, 0.0, 0.03, "BlackGloss", 5)
            mb.cyl(cx, cy, 0.025, 0.03, 0.45, "Chrome", 8)
            mb.box(cx - 0.24, cy - 0.24, 0.45, cx + 0.24, cy + 0.24, 0.52, "FabricDark")
            bx = cx + s * 0.24
            mb.box(min(bx, bx + s * 0.06), cy - 0.22, 0.55, max(bx, bx + s * 0.06), cy + 0.22, 1.05, "FabricDark")


def office_floor(coll, name, rect, core, h, variant, R, cols):
    """Fit-out for one storey; returns the mesh object (local z=0 at finished floor)."""
    x0, y0, x1, y1 = rect
    cx0, cy0, cx1, cy1 = core
    mb = MB(name)
    lit = variant != "vacant"
    mb.box(x0 + 0.02, y0 + 0.02, -SLAB, x1 - 0.02, y1 - 0.02, 0.0, "Concrete",
           mats={"z+": "Carpet" if lit else "Concrete"})
    # ceiling (vacant floors: exposed slab, no ceiling)
    if lit:
        mb.box(x0 + 0.02, y0 + 0.02, CH, x1 - 0.02, y1 - 0.02, CH + 0.03, "CeilTile")
        px = x0 + 1.8
        while px < x1 - 1.2:
            py = y0 + 1.6
            while py < y1 - 1.0:
                if not (cx0 - 0.6 < px < cx1 + 0.6 and cy0 - 0.6 < py < cy1 + 0.6):
                    mb.box(px - 0.6, py - 0.3, CH - 0.01, px + 0.6, py + 0.3, CH, "LightPanel")
                py += 2.4
            px += 2.7
    core_box(mb, core, CH if lit else h - SLAB)
    for (x, y) in cols:
        mb.box(x - 0.35, y - 0.35, 0.0, x + 0.35, y + 0.35, CH if lit else h, "Paint")
    if variant == "open":
        x = x0 + 2.6
        while x < x1 - 2.0:
            if cx0 - 1.8 < x < cx1 + 1.8:
                spans = ((y0 + 1.6, cy0 - 1.6), (cy1 + 1.6, y1 - 1.6))
            else:
                spans = ((y0 + 1.6, y1 - 1.6),)
            for (a, b) in spans:
                if b - a > 1.6:
                    workstation_row(mb, x, a, b, R)
            x += 4.2
    elif variant == "exec":
        # glass-walled offices along the south and north perimeter, conference room, lounge
        for (ya, yb) in ((y0 + 0.3, y0 + 4.2), (y1 - 4.2, y1 - 0.3)):
            wall_y = yb if ya < cy0 else ya
            mb.box(x0 + 0.3, wall_y - 0.03, 0.0, x1 - 0.3, wall_y + 0.03, CH, "Glass")
            x = x0 + 0.3
            while x < x1 - 4.0:
                mb.box(x - 0.04, ya, 0.0, x + 0.04, yb, CH, "Paint")
                xm = x + 1.8
                yd = (ya + yb) / 2
                mb.box(xm - 0.8, yd - 0.4, 0.72, xm + 0.8, yd + 0.4, 0.76, "WoodMid")
                mb.box(xm - 0.75, yd - 0.35, 0.0, xm - 0.7, yd + 0.35, 0.72, "WoodMid")
                mb.box(xm + 0.7, yd - 0.35, 0.0, xm + 0.75, yd + 0.35, 0.72, "WoodMid")
                mb.box(xm - 0.25, yd - 0.05, 0.76, xm + 0.25, yd, 1.1, "Screen")
                mb.cyl(xm, yd + 0.7 if ya < cy0 else yd - 0.7, 0.28, 0.42, 0.52, "Leather", 10)
                if R.random() < 0.5:
                    mb.cyl(x + 3.4, yb - 0.4 if ya < cy0 else ya + 0.4, 0.18, 0.0, 0.4, "Ceramic", 12)
                    mb.cyl(x + 3.4, yb - 0.4 if ya < cy0 else ya + 0.4, 0.3, 0.4, 1.3, "PlantLeaf", 8)
                x += 3.8
        # conference table east of the core
        tx = (cx1 + x1) / 2
        ty = (cy0 + cy1) / 2
        if x1 - cx1 > 6:
            mb.box(tx - 2.4, ty - 0.7, 0.72, tx + 2.4, ty + 0.7, 0.76, "WoodDark")
            mb.box(tx - 1.8, ty - 0.2, 0.0, tx + 1.8, ty + 0.2, 0.72, "FrameBlack")
            for k in range(6):
                for s in (-1, 1):
                    xx = tx - 2.0 + k * 0.8
                    mb.box(xx - 0.25, ty + s * 1.05 - 0.25, 0.45, xx + 0.25, ty + s * 1.05 + 0.25, 0.5, "Leather")
                    mb.box(xx - 0.25, ty + s * 1.32 - 0.04, 0.5, xx + 0.25, ty + s * 1.32 + 0.04, 1.0, "Leather")
    else:  # vacant / under construction
        for k in range(R.randint(2, 6)):
            x, y = R.uniform(x0 + 2, x1 - 2), R.uniform(y0 + 2, y1 - 2)
            if cx0 - 1 < x < cx1 + 1 and cy0 - 1 < y < cy1 + 1:
                continue
            mb.box(x - 0.6, y - 0.4, 0.0, x + 0.6, y + 0.4, R.uniform(0.3, 1.0), "Cardboard")
    return mb.build(coll, bevel=0.0)


def lobby(coll, rect, core, h, R, entry_x):
    x0, y0, x1, y1 = rect
    cx0, cy0, cx1, cy1 = core
    mb = MB("Lobby")
    mb.box(x0 + 0.05, y0 + 0.05, -0.3, x1 - 0.05, y1 - 0.05, 0.0, "Concrete", mats={"z+": "Marble"})
    mb.box(x0 + 0.05, y0 + 0.05, h - 0.9, x1 - 0.05, y1 - 0.05, h - 0.86, "CeilTile")
    core_box(mb, core, h - 0.9, lobby=True)
    # reception desk facing the entrance
    dx, dy = entry_x, cy0 - 3.2
    mb.box(dx - 2.6, dy - 0.45, 0.0, dx + 2.6, dy + 0.45, 1.1, "Limestone")
    mb.box(dx - 2.7, dy - 0.6, 1.1, dx + 2.7, dy + 0.5, 1.15, "Granite")
    mb.box(dx - 2.5, dy - 0.47, 0.06, dx + 2.5, dy - 0.45, 1.0, "WoodDark")
    for k in (-1, 1):
        mb.box(dx + k * 1.2 - 0.25, dy + 0.1, 1.15, dx + k * 1.2 + 0.25, dy + 0.12, 1.45, "Screen")
    # feature wall: wood slats on the core's south face
    for k in range(int((cx1 - cx0) / 0.12)):
        x = cx0 + 0.05 + k * 0.12
        mb.box(x, cy0 - 0.12, 0.0, x + 0.06, cy0, h - 0.9, "WoodMid")
    # security turnstiles
    for k in range(4):
        x = cx0 - 2.4 + k * 0.9
        mb.box(x - 0.1, cy0 - 1.4, 0.0, x + 0.1, cy0 - 0.4, 1.0, "Steel")
        mb.box(x - 0.11, cy0 - 1.38, 1.0, x + 0.11, cy0 - 0.42, 1.03, "BlackGloss")
    # seating clusters and planters
    for (sx, sy) in ((x0 + 4.0, y0 + 4.0), (x1 - 4.0, y0 + 4.0)):
        mb.box(sx - 1.1, sy - 0.45, 0.0, sx + 1.1, sy + 0.45, 0.42, "Leather")
        mb.box(sx - 1.1, sy + 0.3, 0.42, sx + 1.1, sy + 0.45, 0.85, "Leather")
        mb.cyl(sx, sy - 1.2, 0.45, 0.0, 0.4, "Granite", 24)
        for k in range(2):
            px = sx + (k * 2 - 1) * 2.0
            mb.box(px - 0.6, sy - 0.6, 0.0, px + 0.6, sy + 0.6, 0.75, "Limestone")
            mb.box(px - 0.55, sy - 0.55, 0.75, px + 0.55, sy + 0.55, 0.77, "Soil")
    ob = mb.build(coll, bevel=0.004)
    obs = [ob]
    for (sx, sy) in ((x0 + 2.0, y0 + 4.0), (x0 + 6.0, y0 + 4.0), (x1 - 2.0, y0 + 4.0), (x1 - 6.0, y0 + 4.0)):
        p = FU.plant(coll, "LobbyPlant", R, R.uniform(1.6, 2.3), 0.3, 18, 0.11)
        place(p, sx, sy, 0.77)
        obs.append(p)
    lights = []
    gx = max(2, int((x1 - x0) / 6))
    for i in range(gx):
        for yy in (y0 + 3.0, cy0 - 3.0):
            x = x0 + (i + 0.5) * (x1 - x0) / gx
            pd = FU.pendant(coll, "LobbyPend", 1.6, 0.35, 120.0)
            place(pd, x, yy, h - 0.86)
            obs.append(pd)
    return obs, lights


# --------------------------------------------------------------------------------------------- roof
def roof(mb, rect, z, sty, R, core):
    x0, y0, x1, y1 = rect
    cx0, cy0, cx1, cy1 = core
    W, D = x1 - x0, y1 - y0
    # parapet / screen wall continuing the facade
    par = 1.4 if sty["kind"] != "curtain" else 2.4
    for name, L, F in sides(x0, y0, x1, y1):
        mat = {"curtain": sty["glass"], "frame": "Limestone", "ribbon": "PanelWhite"}[sty["kind"]]
        fbox(mb, F, 0.0, L, -0.3, 0.0, 0.0, par, mat)
        fbox(mb, F, 0.0, L, -0.35, 0.06, par, par + 0.08, "Aluminum")
        if sty["kind"] == "curtain":
            fbox(mb, F, 0.0, L, -0.06, -0.04, 0.0, par, "Spandrel")
    mb.box(x0 + 0.3, y0 + 0.3, -0.05, x1 - 0.3, y1 - 0.3, 0.0, "Bitumen")
    # crown light strip
    for name, L, F in sides(x0, y0, x1, y1):
        fbox(mb, F, 0.0, L, 0.06, 0.1, par - 0.12, par - 0.05, "LampCool")
    # mechanical penthouse over the core
    px0, py0, px1, py1 = cx0 - 1.0, cy0 - 1.0, cx1 + 1.0, cy1 + 1.0
    ph = 5.2
    mb.box(px0, py0, 0.0, px1, py1, ph, "Concrete")
    for name, L, F in sides(px0, py0, px1, py1):
        for k in range(int(L / 0.16)):
            t = 0.1 + k * 0.16
            fbox(mb, F, t, t + 0.04, 0.0, 0.2, 0.6, ph - 0.4, "Aluminum")
        fbox(mb, F, 0.0, L, 0.0, 0.25, ph - 0.4, ph, "Aluminum")
    # cooling towers
    for k in range(2):
        tx = px0 + 1.5 + k * 3.2
        if tx + 1.4 > px1:
            break
        mb.box(tx - 1.4, py1 + 0.6, 0.0, tx + 1.4, py1 + 3.4, 2.8, "PanelWhite")
        mb.cyl(tx, py1 + 2.0, 1.1, 2.8, 3.3, "Steel", 24)
        mb.cyl(tx, py1 + 2.0, 0.9, 3.3, 3.32, "Iron", 24)
    # helipad: LA high-rise roofs carry one, here on steel above the penthouse
    hp = min(18.0, W - 3.0, D - 3.0)
    lights = []
    roof.heli = None
    if hp >= 12.0:
        hx, hy = (px0 + px1) / 2, (py0 + py1) / 2
        zt = ph + 1.6
        roof.heli = (hx, hy, zt, hp)
        for i in range(4):
            for j in range(4):
                sx, sy = hx - hp / 2 + 0.6 + i * (hp - 1.2) / 3, hy - hp / 2 + 0.6 + j * (hp - 1.2) / 3
                inside = px0 < sx < px1 and py0 < sy < py1
                mb.box(sx - 0.15, sy - 0.15, ph if inside else 0.0, sx + 0.15, sy + 0.15, zt - 0.3, "Iron")
        mb.box(hx - hp / 2, hy - hp / 2, zt - 0.5, hx + hp / 2, hy + hp / 2, zt - 0.3, "Iron")
        mb.box(hx - hp / 2, hy - hp / 2, zt - 0.3, hx + hp / 2, hy + hp / 2, zt, "HeliDeck")
        e = 0.3
        for a in ((hx - hp / 2 + e, hy - hp / 2 + e, hx + hp / 2 - e, hy - hp / 2 + e + 0.3),
                  (hx - hp / 2 + e, hy + hp / 2 - e - 0.3, hx + hp / 2 - e, hy + hp / 2 - e),
                  (hx - hp / 2 + e, hy - hp / 2 + e, hx - hp / 2 + e + 0.3, hy + hp / 2 - e),
                  (hx + hp / 2 - e - 0.3, hy - hp / 2 + e, hx + hp / 2 - e, hy + hp / 2 - e)):
            mb.box(a[0], a[1], zt, a[2], a[3], zt + 0.005, "TrimWhite")
        r0, r1 = hp * 0.32, hp * 0.32 - 0.5
        n = 48
        for k in range(n):
            a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
            mb.face([(hx + r1 * math.cos(a0), hy + r1 * math.sin(a0), zt + 0.006), (hx + r0 * math.cos(a0), hy + r0 * math.sin(a0), zt + 0.006),
                     (hx + r0 * math.cos(a1), hy + r0 * math.sin(a1), zt + 0.006), (hx + r1 * math.cos(a1), hy + r1 * math.sin(a1), zt + 0.006)],
                    "PaintYellow")
        s = hp * 0.12
        mb.box(hx - s * 1.0, hy - s * 1.5, zt, hx - s * 0.6, hy + s * 1.5, zt + 0.007, "TrimWhite")
        mb.box(hx + s * 0.6, hy - s * 1.5, zt, hx + s * 1.0, hy + s * 1.5, zt + 0.007, "TrimWhite")
        mb.box(hx - s * 0.6, hy - s * 0.2, zt, hx + s * 0.6, hy + s * 0.2, zt + 0.007, "TrimWhite")
        for name, L, F in sides(hx - hp / 2, hy - hp / 2, hx + hp / 2, hy + hp / 2):
            fbox(mb, F, 0.0, L, 0.0, 1.5, zt - 0.32, zt - 0.28, "Iron")
            fbox(mb, F, 0.0, L, 1.45, 1.5, zt - 0.32, zt + 0.1, "Iron")
            for k in range(int(L / 2.5) + 1):
                fbox(mb, F, k * 2.5, k * 2.5 + 0.12, -0.05, 0.05, zt, zt + 0.08, "LampWarm")
        # access stair down to the roof
        nst = int(zt / 0.18)
        for k in range(nst):
            yy = hy - hp / 2 - 1.6 - k * 0.27
            mb.box(hx - 0.6, yy - 0.27, zt - 0.18 * (k + 1), hx + 0.6, yy, zt - 0.18 * (k + 1) + 0.05, "Iron")
    # aircraft warning lights on the corners
    for (x, y) in ((x0 + 0.3, y0 + 0.3), (x1 - 0.3, y0 + 0.3), (x0 + 0.3, y1 - 0.3), (x1 - 0.3, y1 - 0.3)):
        mb.cyl(x, y, 0.03, par + 0.08, par + 0.9, "Iron", 8)
        mb.cyl(x, y, 0.09, par + 0.9, par + 1.05, "WarnRed", 12)
        lights.append(((x, y, z + par + 1.2), 15.0, "WarnRed"))
    # window-washing davit track
    mb.box(x0 + 1.0, y0 + 0.8, 0.0, x1 - 1.0, y0 + 0.95, 0.12, "Steel")
    return lights


# --------------------------------------------------------------------------------------------- tower
def build(coll, style="curtain", seed=1, W=None, D=None, floors=None):
    R = rng(seed * 7727 + sum(map(ord, style)))
    W = W or round(R.uniform(30.0, 42.0), 1)
    D = D or round(R.uniform(28.0, 36.0), 1)
    floors = floors or R.randint(18, 40)
    glass = R.choice(("CurtainBlue", "CurtainGreen", "CurtainBronze")) if style != "frame" else R.choice(("CurtainBronze", "CurtainBlue"))
    sty = dict(kind=style, glass=glass, mod=R.choice((1.5, 1.5, 1.2, 1.8)), fin=R.choice((0.06, 0.12, 0.3, 0.45)),
               bay=R.choice((3.0, 3.0, 4.5)))
    # masses: podium + shaft (+ optional upper setback)
    masses = []
    pod = R.randint(3, 6) if R.random() < 0.7 else 0
    inset = R.uniform(2.5, 5.0)
    if pod:
        masses.append(((0.0, 0.0, W, D), 1, pod))
        masses.append(((inset, inset, W - inset, D - inset * 0.7), pod + 1, floors))
    else:
        masses.append(((0.0, 0.0, W, D), 1, floors))
    if floors > 26 and R.random() < 0.5:
        r, a, b = masses[-1]
        cut = floors - R.randint(5, 9)
        masses[-1] = (r, a, cut)
        s2 = R.uniform(2.0, 3.5)
        masses.append(((r[0] + s2, r[1] + s2, r[2] - s2, r[3] - s2), cut + 1, floors))
    # core (shared by every mass, sized from the top mass)
    tr = masses[-1][0]
    tw, td = tr[2] - tr[0], tr[3] - tr[1]
    cw, cd = max(9.0, tw * 0.36), max(7.0, td * 0.32)
    cxm, cym = (tr[0] + tr[2]) / 2, (tr[1] + tr[3]) / 2 + 1.0
    core = (round(cxm - cw / 2, 2), round(cym - cd / 2, 2), round(cxm + cw / 2, 2), round(cym + cd / 2, 2))

    obs, lights = [], []
    # lobby (ground floor of the first mass)
    r0 = masses[0][0]
    entry_x = W * 0.5
    fm = MB("LobbyFacade")
    lobby_facade(fm, r0, H0, sty, glass, entry_x - r0[0])
    obs.append(fm.build(coll, bevel=0.004))
    lo, ll = lobby(coll, r0, core, H0, R, entry_x)
    obs += lo
    lights += ll
    # typical floors
    floor_info = []
    for mi, (rect, fa, fb) in enumerate(masses):
        x0, y0, x1, y1 = rect
        cols = []
        for x in (x0 + 0.5 * (x1 - x0) / 3, x0 + 2.5 * (x1 - x0) / 3):
            for y in (y0 + (y1 - y0) * 0.18, y0 + (y1 - y0) * 0.82):
                if not (core[0] - 1 < x < core[2] + 1 and core[1] - 1 < y < core[3] + 1):
                    cols.append((x, y))
        fac = MB(f"Facade{mi}")
        facade_floor(fac, rect, HF, sty, glass)
        fsrc = fac.build(coll, bevel=0.0)
        fsrc.location.z = zf(fa)
        obs.append(fsrc)
        srcs = {}
        for v in ("open", "exec", "vacant"):
            o = office_floor(coll, f"Office{mi}_{v}", rect, core, HF, v, R, cols)
            o.hide_render = True
            o.hide_viewport = True
            srcs[v] = o
        for l in range(fa, fb + 1):
            if l != fa:
                obs.append(instance(fsrc, coll, zf(l)))
            v = R.choices(("open", "exec", "vacant"), (0.55, 0.3, 0.15))[0]
            fo = instance(srcs[v], coll, zf(l))
            fo.hide_render = False
            fo.hide_viewport = False
            obs.append(fo)
            floor_info.append(dict(lvl=l, variant=v, rect=rect, zf=zf(l)))
        # setback terrace: roof of a lower mass where the next one steps in
        if mi + 1 < len(masses):
            rm = MB(f"Terrace{mi}")
            zt = zf(fb + 1)
            rm.box(x0, y0, zt - SLAB, x1, y1, zt, "Concrete", mats={"z+": "Pavers"})
            for name, L, F in sides(x0, y0, x1, y1):
                fbox(rm, F, 0.0, L, -0.05, 0.0, zt, zt + 1.1, "Glass")
                fbox(rm, F, 0.0, L, -0.08, 0.03, zt + 1.1, zt + 1.15, "Aluminum")
            ob = rm.build(coll, bevel=0.003)
            obs.append(ob)
            nr = masses[mi + 1][0]
            for k in range(5):
                px = R.uniform(x0 + 1, x1 - 1)
                py = y0 + 1.2
                if nr[1] - y0 > 2.5:
                    tp = FU.plant(coll, "TerracePlant", R, R.uniform(1.0, 1.8), 0.3, 14, 0.1)
                    place(tp, px, py, zt)
                    obs.append(tp)
    ztop = zf(floors + 1)
    top = masses[-1][0]
    rm = MB("Roof")
    rm.box(top[0], top[1], -SLAB, top[2], top[3], 0.0, "Concrete")
    rl = roof(rm, top, ztop, sty, R, core)
    ro = rm.build(coll, bevel=0.003)
    ro.location.z = ztop
    obs.append(ro)
    lights += rl
    info = dict(heli=roof.heli, W=W, D=D, floors=floors, ZE=ztop, style=style, glass=glass, core=core, masses=masses,
                lobby=r0, entry_x=entry_x, floors_info=floor_info, width=W)
    return obs, lights, info


def filler(coll, x, y, W, D, floors, style, R, name="Filler"):
    """Background building: one facade storey instanced up the height, dark core behind the glass, simple roof."""
    glass = R.choice(("CurtainBlue", "CurtainGreen", "CurtainBronze"))
    sty = dict(kind=style, glass=glass, mod=R.choice((1.5, 1.8)), fin=R.choice((0.06, 0.2)), bay=R.choice((3.0, 4.5)))
    fac = MB(name + "F")
    facade_floor(fac, (0.0, 0.0, W, D), HF, sty, glass)
    fac.box(1.2, 1.2, 0.0, W - 1.2, D - 1.2, HF, "Spandrel")
    if R.random() < 0.6:
        fac.box(1.0, 1.0, CH - 0.02, W - 1.0, D - 1.0, CH, "LightPanel" if R.random() < 0.5 else "CeilTile")
    src = fac.build(coll)
    obs = [src]
    src.location = (x, y, 0.0)
    for l in range(1, floors):
        ob = src.copy()
        coll.objects.link(ob)
        ob.location = (x, y, l * HF)
        obs.append(ob)
    rm = MB(name + "R")
    rm.box(0.0, 0.0, 0.0, W, D, 1.2, "Concrete")
    rm.box(W * 0.3, D * 0.3, 1.2, W * 0.7, D * 0.7, 4.5, "Aluminum")
    ro = rm.build(coll)
    ro.location = (x, y, floors * HF)
    obs.append(ro)
    return obs
