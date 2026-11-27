"""The hero's home in Pine Cove: a two-storey farmhouse with a wrap-around porch on a big garden lot.

Lot special "hero" (Tools/world/town_plan.py reserves a 46 x 52 m lot). Builder frame like house.py: the house front
looks at -Y (the street) with its facade at y = 0, x 0..W along the street, ground z = 0.

  * house.build("farm") with a fixed palette: sage siding, white trim, charcoal shutters and roof, a red front door
  * detached two-car garage / workshop with a storm chaser's SUV in the drive (roof rack, light bar, antennas)
  * home weather station: a lattice mast with anemometer, wind vane, rain gauge, antenna and a solar panel
  * white picket fence with a gate, mailbox, stone path, flower beds along the porch, hedges, big shade trees
  * back deck with a table, chairs and a grill under string lights, raised vegetable beds, a tire swing
"""
import math

from mathutils import Vector

import cars
import furniture as FU
import house
import palm
import props
import roofs
import trees
from house_spanish import FZ, T, Op, fbox, wall, window
from kit import MB, place, rng
import kit

W, D = 13.2, 10.8
LOT_X0, LOT_X1 = -15.0, 31.0          # 46 m frontage
LOT_Y0, LOT_Y1 = -9.4, 40.0           # front fence line .. back hedge
FENCE_Y = -9.0
GX0, GY0, GW, GD = 18.2, 4.6, 7.2, 7.6   # detached garage
DRIVE = (18.8, 24.8)                  # driveway x range

SAGE = (0.56, 0.67, 0.53)
DOOR_RED = (0.36, 0.035, 0.03)
CHARCOAL = (0.07, 0.075, 0.08)
ROOF = (0.5, 0.52, 0.56)


def _inst(coll, src, x, y, z=0.0, rot=0.0, s=1.0):
    ob = src.copy()
    ob.hide_render = False
    ob.hide_viewport = False
    coll.objects.link(ob)
    ob.location = (x, y, z)
    ob.rotation_euler.z = math.radians(rot)
    ob.scale = (s, s, s)
    return ob


def ground(coll, door_x):
    g = MB("HeroGround")
    # lawn over the whole lot (a little above the terrain so it reads crisp), drive, paths
    g.box(LOT_X0, LOT_Y0, -0.06, LOT_X1, LOT_Y1, 0.015, "Lawn")
    g.box(DRIVE[0], LOT_Y0 - 1.0, -0.05, DRIVE[1], GY0 + 0.2, 0.04, "Concrete")
    for k in range(1, int((GY0 - LOT_Y0) / 3.0) + 1):           # expansion joints
        y = GY0 - k * 3.0
        g.box(DRIVE[0], y - 0.012, 0.04, DRIVE[1], y + 0.012, 0.042, "Asphalt")
    # flagstone path: gate -> porch steps, and porch -> drive
    R = rng(41)

    def stones(x0, y0, x1, y1, w):
        L = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        nx, ny = -uy, ux
        t = 0.0
        while t < L:
            sl = R.uniform(0.45, 0.75)
            for k in (-1, 1):
                off = k * w * 0.25 + R.uniform(-0.05, 0.05)
                cx, cy = x0 + ux * (t + sl / 2) + nx * off, y0 + uy * (t + sl / 2) + ny * off
                hw = w * 0.24 * R.uniform(0.85, 1.05)
                g.tint((R.uniform(0.85, 1.05),) * 3)
                pts = [(cx + ux * a * sl / 2 + nx * b * hw, cy + uy * a * sl / 2 + ny * b * hw) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                g.prism(pts, 0.0, 0.045, "Limestone")
            t += sl + 0.08
        g.tint((1, 1, 1))
    stones(door_x, FENCE_Y + 0.2, door_x, -3.4, 1.3)
    stones(door_x + 0.7, -5.8, DRIVE[0], -5.8, 1.1)
    # flower beds along the porch front (mulch) and around the mailbox
    for xa, xb in ((-0.6, door_x - 1.15), (door_x + 1.15, W + 2.6)):
        g.box(xa, -3.5, 0.0, xb, -2.45, 0.06, "Mulch")
    g.box(LOT_X0 + 0.5, FENCE_Y + 0.25, 0.0, door_x - 1.2, FENCE_Y + 1.15, 0.05, "Mulch")
    g.box(door_x + 1.2, FENCE_Y + 0.25, 0.0, DRIVE[0] - 0.6, FENCE_Y + 1.15, 0.05, "Mulch")
    # back deck (raised to the floor level), steps down to the garden
    dx0, dx1, dy0, dy1 = 1.0, 11.0, D, D + 4.6
    g.box(dx0, dy0, 0.0, dx1, dy1, FZ - 0.05, "Concrete")
    n = int((dx1 - dx0) / 0.15)
    for k in range(n):
        x = dx0 + k * (dx1 - dx0) / n
        g.tint((R.uniform(0.9, 1.08),) * 3)
        g.box(x + 0.006, dy0, FZ - 0.05, x + (dx1 - dx0) / n - 0.006, dy1, FZ, "WoodMid")
    g.tint((1, 1, 1))
    for k in range(3):
        g.box(4.5, dy1 + 0.32 * k, 0.0, 7.5, dy1 + 0.32 * (k + 1), FZ * (3 - k) / 3.0, "WoodMid")
    for x in (dx0, dx1 - 0.08):
        g.box(x, dy0, FZ, x + 0.08, dy1, FZ + 0.95, "TrimWhite")
    g.box(dx0, dy1 - 0.08, FZ, 4.4, dy1, FZ + 0.95, "TrimWhite")
    g.box(7.6, dy1 - 0.08, FZ, dx1, dy1, FZ + 0.95, "TrimWhite")
    return g.build(coll, bevel=0.004), (dx0, dy0, dx1, dy1)


def picket_fence(coll, door_x):
    mb = MB("HeroFence")

    def run(x0, x1, y):
        n = int((x1 - x0) / 0.14)
        for k in range(n + 1):
            x = x0 + k * (x1 - x0) / n
            mb.box(x - 0.035, y - 0.012, 0.05, x + 0.035, y + 0.012, 0.95, "TrimWhite")
            mb.face([(x - 0.035, y - 0.012, 0.95), (x + 0.035, y - 0.012, 0.95), (x, y - 0.012, 1.03)], "TrimWhite")
            mb.face([(x + 0.035, y + 0.012, 0.95), (x - 0.035, y + 0.012, 0.95), (x, y + 0.012, 1.03)], "TrimWhite")
        for z in (0.25, 0.75):
            mb.box(x0, y + 0.012, z, x1, y + 0.05, z + 0.08, "TrimWhite")
        for x in (x0, x1):
            mb.box(x - 0.06, y - 0.06, 0.0, x + 0.06, y + 0.06, 1.1, "TrimWhite")
            mb.box(x - 0.08, y - 0.08, 1.1, x + 0.08, y + 0.08, 1.16, "TrimWhite")
    run(LOT_X0, door_x - 0.75, FENCE_Y)
    run(door_x + 0.75, DRIVE[0] - 0.4, FENCE_Y)
    run(DRIVE[1] + 0.4, LOT_X1, FENCE_Y)
    # gate: arbour with a little arch over the path
    for x in (door_x - 0.75, door_x + 0.75):
        mb.box(x - 0.07, FENCE_Y - 0.07, 0.0, x + 0.07, FENCE_Y + 0.07, 2.25, "TrimWhite")
    for k in range(9):
        a0, a1 = math.pi * k / 9, math.pi * (k + 1) / 9
        p0 = (door_x - 0.75 * math.cos(a0), 2.25 + 0.3 * math.sin(a0))
        p1 = (door_x - 0.75 * math.cos(a1), 2.25 + 0.3 * math.sin(a1))
        mb.tube([Vector((p0[0], FENCE_Y, p0[1])), Vector((p1[0], FENCE_Y, p1[1]))], [0.05, 0.05], "TrimWhite", 6, cap=True, smooth=False)
    for k in range(6):
        y = FENCE_Y - 0.25 + k * 0.1
        mb.box(door_x - 0.85, y - 0.015, 2.3, door_x + 0.85, y + 0.015, 2.34, "TrimWhite")
    # half-open gate leaf
    G = 0.66
    a = math.radians(55)
    for k in range(6):
        t = (k + 0.5) / 6 * G
        x, y = door_x - 0.7 + math.cos(a) * t, FENCE_Y + math.sin(a) * t
        mb.box(x - 0.03, y - 0.03, 0.08, x + 0.03, y + 0.03, 0.98, "TrimWhite")
    mb.tube([Vector((door_x - 0.7, FENCE_Y, 0.3)), Vector((door_x - 0.7 + math.cos(a) * G, FENCE_Y + math.sin(a) * G, 0.3))], [0.03, 0.03],
            "TrimWhite", 4, smooth=False)
    mb.tube([Vector((door_x - 0.7, FENCE_Y, 0.8)), Vector((door_x - 0.7 + math.cos(a) * G, FENCE_Y + math.sin(a) * G, 0.8))], [0.03, 0.03],
            "TrimWhite", 4, smooth=False)
    # mailbox with a red flag and the house number
    props.mailbox(mb, DRIVE[0] - 1.0, FENCE_Y - 0.45)
    mb.box(DRIVE[0] - 0.86, FENCE_Y - 0.4, 1.2, DRIVE[0] - 0.84, FENCE_Y - 0.3, 1.45, "WarnRed")
    return mb.build(coll, bevel=0.003)


def garage(coll, lights):
    shell, trim, roof = MB("HeroGarage"), MB("HeroGarageTrim"), MB("HeroGarageRoof")
    shell.tint(SAGE)
    R = rng(51)
    gz = 0.12
    gze = 3.1
    Ff = lambda t, n, z: (GX0 + t, GY0 + n, z)
    Fb = lambda t, n, z: (GX0 + GW - t, GY0 + GD - n, z)
    Fr = lambda t, n, z: (GX0 + GW - n, GY0 + T + t, z)
    Fl = lambda t, n, z: (GX0 + n, GY0 + GD - T - t, z)
    gd = Op(0.55, GW - 0.55, gz, 2.45, 0.0, "garage")
    wall(shell, Ff, GW, 0.0, gze, 0.0, T, [gd], "Siding", "Paint")
    wins_b = [Op(1.2, 2.6, 1.1, 2.2), Op(GW - 2.6, GW - 1.2, 1.1, 2.2)]
    wall(shell, Fb, GW, 0.0, gze, 0.0, T, wins_b, "Siding", "Paint")
    wall(shell, Fr, GD - 2 * T, 0.0, gze, 0.0, T, [Op(1.0, 1.95, gz, 2.2, 0.0, "door"), Op(3.4, 5.4, 1.1, 2.2)], "Siding", "Paint")
    wall(shell, Fl, GD - 2 * T, 0.0, gze, 0.0, T, [Op(2.4, 4.6, 1.1, 2.2)], "Siding", "Paint")
    tp = math.tan(math.radians(30))
    for F in (Ff, Fb):
        shell.slab([(-T, gze), (GW + T, gze), (GW * 0.5, gze + (GW * 0.5 + T) * tp)], F, 0.0, T, "Siding", "Paint", "Siding")
    shell.tint((1, 1, 1))
    shell.box(GX0, GY0, 0.0, GX0 + GW, GY0 + GD, gz, "Concrete")
    shell.box(GX0 + T - 0.02, GY0 + T - 0.02, gze - 0.08, GX0 + GW - T + 0.02, GY0 + GD - T + 0.02, gze, "Paint")
    house.garage_door(trim, Ff, 0.55, GW - 0.55, gz, 2.45, "panel", R)
    for o in wins_b:
        window(trim, Fb, o, 0.1, "TrimWhite", (0.4, 0.5))
        house.shutters(trim, Fb, o, CHARCOAL)
    window(trim, Fr, Op(3.4, 5.4, 1.1, 2.2), 0.1, "TrimWhite", (0.4, 0.5))
    window(trim, Fl, Op(2.4, 4.6, 1.1, 2.2), 0.1, "TrimWhite", (0.4, 0.5))
    house.panel_door(trim, Fr, Op(1.0, 1.95, gz, 2.2, 0.0, "door"), 0.14, DOOR_RED)
    # gable vent + lantern pair beside the door, corner boards
    trim.slab([(GW * 0.5 - 0.35, gze + 0.55), (GW * 0.5 + 0.35, gze + 0.55), (GW * 0.5, gze + 0.95)], Ff, -0.03, 0.02, "TrimWhite")
    for x in (0.25, GW - 0.25):
        lights.append(house.lantern(trim, GX0 + x, GY0 - 0.02, 2.55))
    for x, y in ((GX0, GY0), (GX0 + GW, GY0), (GX0, GY0 + GD), (GX0 + GW, GY0 + GD)):
        trim.box(x - 0.1, y - 0.1, 0.0, x + 0.1, y + 0.1, gze, "TrimWhite")
    roofs.gable(roof, GX0, GY0, GD, GW, gze, math.radians(30), ov_e=0.45, ov_g=0.35, R=R, cover="shingle", col=ROOF, axis="y")
    # workshop inside: bench along the back wall, shelves with storm gear, a ceiling light
    wb = MB("HeroWorkshop")
    yb = GY0 + GD - T
    wb.box(GX0 + 0.6, yb - 0.75, 0.0, GX0 + GW - 0.6, yb, 0.9, "WoodMid")
    wb.box(GX0 + 0.6, yb - 0.05, 0.9, GX0 + GW - 0.6, yb, 2.0, "WoodDark")
    for k, x in enumerate((GX0 + 1.0, GX0 + 2.6, GX0 + 4.4)):
        wb.box(x, yb - 0.5, 0.9, x + 0.9, yb - 0.1, 1.15, ["Plastic", "WarnRed", "Steel"][k])
    for z in (0.5, 1.2, 1.9):
        wb.box(GX0 + T, GY0 + 1.2, z, GX0 + T + 0.5, GY0 + GD - 1.5, z + 0.04, "Steel")
        for k in range(5):
            y = GY0 + 1.4 + k * 0.95
            wb.box(GX0 + T + 0.05, y, z + 0.04, GX0 + T + 0.45, y + 0.6, z + 0.34, ["Cardboard", "Plastic", "Cardboard", "WarnRed", "Cardboard"][k])
    wb.box(GX0 + GW * 0.5 - 0.6, GY0 + GD * 0.5 - 0.1, gze - 0.12, GX0 + GW * 0.5 + 0.6, GY0 + GD * 0.5 + 0.1, gze - 0.08, "LightPanel")
    lights.append(((GX0 + GW * 0.5, GY0 + GD * 0.5, gze - 0.3), 60.0, "Cool"))
    return [shell.build(coll, bevel=0.01), trim.build(coll, bevel=0.004), roof.build(coll), wb.build(coll, bevel=0.004)]


def chaser_suv(coll):
    """The hero's storm chasing SUV: dark grey, roof rack with a light bar, antennas and a weather instrument mast."""
    ob = cars.car(coll, "HeroSUV", "suv", col=(0.16, 0.17, 0.18), R=rng(61))
    P = cars.KINDS["suv"]
    mb = MB("HeroSUVRack")
    zr = P["roof"]
    for y in (-0.55, 0.75):
        mb.box(-0.78, y - 0.04, zr, 0.78, y + 0.04, zr + 0.1, "BlackGloss")
    for x in (-0.72, 0.72):
        mb.box(x - 0.03, -0.7, zr + 0.08, x + 0.03, 0.9, zr + 0.12, "BlackGloss")
    mb.box(-0.7, -0.68, zr + 0.12, 0.7, -0.5, zr + 0.22, "BlackGloss")          # light bar
    for k in range(8):
        x = -0.62 + k * 0.165
        mb.box(x, -0.7, zr + 0.14, x + 0.13, -0.68, zr + 0.2, "LampCool" if k % 3 else "NeonYellow")
    mb.tube([Vector((0.0, 0.6, zr + 0.12)), Vector((0.0, 0.6, zr + 1.0))], [0.02, 0.015], "Steel", 6)
    for k in range(3):                                                         # cup anemometer
        a = 2 * math.pi * k / 3
        c = Vector((0.18 * math.cos(a), 0.6 + 0.18 * math.sin(a), zr + 1.02))
        mb.tube([Vector((0.0, 0.6, zr + 1.02)), c], [0.008, 0.008], "Steel", 4)
        mb.cyl(c.x, c.y, 0.045, c.z - 0.03, c.z + 0.03, "BlackGloss", 10)
    for x in (-0.55, 0.55):
        mb.tube([Vector((x, 0.95, zr + 0.1)), Vector((x, 1.0, zr + 1.3))], [0.006, 0.003], "BlackGloss", 4)
    mb.box(-0.3, 0.15, zr + 0.12, 0.3, 0.45, zr + 0.2, "Plastic")              # GPS / modem dome
    rack = mb.build(coll, bevel=0.004)
    return [ob, rack]


def weather_mast(coll, x0, y0, lights):
    """Home weather station: 9 m lattice mast with anemometer, vane, antenna; rain gauge and solar panel below."""
    mb = MB("HeroMast")
    h = 9.0
    b = 0.22
    cs = [(-b, -b), (b, -b), (0.0, b)]
    for cx, cy in cs:
        mb.tube([Vector((x0 + cx, y0 + cy, 0.0)), Vector((x0 + cx, y0 + cy, h))], [0.018, 0.018], "Galv", 6)
    for k in range(int(h / 0.45)):
        z0, z1 = k * 0.45, (k + 1) * 0.45
        for i in range(3):
            (ax, ay), (bx, by) = cs[i], cs[(i + 1) % 3]
            mb.tube([Vector((x0 + ax, y0 + ay, z0)), Vector((x0 + bx, y0 + by, z1))], [0.006, 0.006], "Galv", 4, smooth=False)
    mb.box(x0 - 0.35, y0 - 0.35, 0.0, x0 + 0.35, y0 + 0.35, 0.12, "Concrete")
    top = Vector((x0, y0, h))
    mb.tube([top, top + Vector((0, 0, 1.6))], [0.025, 0.02], "Galv", 8)
    arm = top + Vector((0, 0, 1.2))
    mb.tube([arm + Vector((-0.8, 0, 0)), arm + Vector((0.8, 0, 0))], [0.015, 0.015], "Galv", 6)
    a1 = arm + Vector((-0.8, 0, 0))
    mb.tube([a1, a1 + Vector((0, 0, 0.3))], [0.012, 0.012], "Galv", 6)
    for k in range(3):
        a = 2 * math.pi * k / 3 + 0.3
        c = a1 + Vector((0.16 * math.cos(a), 0.16 * math.sin(a), 0.32))
        mb.tube([a1 + Vector((0, 0, 0.32)), c], [0.006, 0.006], "Galv", 4)
        mb.cyl(c.x, c.y, 0.05, c.z - 0.035, c.z + 0.035, "PanelWhite", 12)
    a2 = arm + Vector((0.8, 0, 0))
    mb.tube([a2, a2 + Vector((0, 0, 0.25))], [0.012, 0.012], "Galv", 6)
    v = a2 + Vector((0, 0, 0.28))
    mb.tube([v + Vector((0, -0.25, 0)), v + Vector((0, 0.35, 0))], [0.008, 0.008], "Galv", 4)
    mb.face([v + Vector((0, 0.2, -0.08)), v + Vector((0, 0.45, -0.1)), v + Vector((0, 0.45, 0.12)), v + Vector((0, 0.2, 0.08))], "PanelWhite")
    mb.tube([top + Vector((0, 0, 1.6)), top + Vector((0, 0, 3.4))], [0.008, 0.004], "Iron", 4)      # whip antenna
    mb.cyl(x0, y0, 0.012, h + 3.35, h + 3.42, "WarnRed", 8)
    lights.append(((x0, y0, h + 3.45), 4.0, "WarnRed"))
    # solar panel and logger box at 2.5 m, rain gauge on a post beside the mast
    mb.box(x0 + 0.25, y0 - 0.2, 2.2, x0 + 0.45, y0 + 0.2, 2.75, "PanelWhite")
    S = 0.6
    ang = math.radians(40)
    o = Vector((x0 - 0.3, y0 - 0.26, 3.2))
    u = Vector((-S, 0, 0))
    w = Vector((0, -math.cos(ang), math.sin(ang))) * 0.5
    mb.face([o, o + u, o + u + w, o + w], "Spandrel")
    mb.cyl(x0 + 1.4, y0 + 0.6, 0.04, 0.0, 1.1, "Galv", 8)
    mb.cyl(x0 + 1.4, y0 + 0.6, 0.11, 1.1, 1.45, "PanelWhite", 18)
    # Stevenson screen (louvred white box) on legs
    sx, sy = x0 - 1.6, y0 + 0.8
    for dx in (-0.3, 0.3):
        for dy in (-0.25, 0.25):
            mb.box(sx + dx - 0.03, sy + dy - 0.03, 0.0, sx + dx + 0.03, sy + dy + 0.03, 1.2, "WoodMid")
    mb.box(sx - 0.38, sy - 0.32, 1.2, sx + 0.38, sy + 0.32, 1.75, "PanelWhite")
    for k in range(6):
        z = 1.25 + k * 0.08
        mb.box(sx - 0.39, sy - 0.33, z, sx + 0.39, sy - 0.32, z + 0.03, "TrimWhite")
    mb.box(sx - 0.45, sy - 0.4, 1.75, sx + 0.45, sy + 0.4, 1.8, "PanelWhite")
    return mb.build(coll, bevel=0.002)


def backyard(coll, deck, lights):
    dx0, dy0, dx1, dy1 = deck
    obs = []
    # deck furniture: table + 4 chairs, a grill, planters
    t = FU.dining_table(coll, "HeroDeckTable", 1.8, 0.95)
    place(t, 5.0, dy0 + 2.4, FZ)
    obs.append(t)
    for k, (x, y, r) in enumerate(((4.4, dy0 + 1.6, 0), (5.6, dy0 + 1.6, 0), (4.4, dy0 + 3.2, 180), (5.6, dy0 + 3.2, 180))):
        c = FU.chair(coll, f"HeroDeckChair{k}")
        place(c, x, y, FZ, r)
        obs.append(c)
    g = MB("HeroGrill")
    gx, gy = 9.6, dy0 + 2.8
    g.box(gx - 0.5, gy - 0.3, FZ, gx + 0.5, gy + 0.3, FZ + 0.85, "Steel")
    g.cyl(gx, gy, 0.3, FZ + 0.85, FZ + 1.05, "BlackGloss", 20)
    g.box(gx - 0.8, gy - 0.3, FZ + 0.8, gx - 0.5, gy + 0.3, FZ + 0.85, "Steel")
    for k, x in enumerate((dx0 + 0.4, dx1 - 0.4)):
        g.box(x - 0.3, dy0 + 0.3, FZ, x + 0.3, dy0 + 0.9, FZ + 0.5, "Clay")
    obs.append(g.build(coll, bevel=0.01))
    # string lights in zigzag over the deck between two posts and the eave
    sl = MB("HeroStringLights")
    posts = [(dx0 + 0.1, dy1 - 0.1), (dx1 - 0.1, dy1 - 0.1)]
    for x, y in posts:
        sl.box(x - 0.06, y - 0.06, FZ, x + 0.06, y + 0.06, FZ + 2.9, "WoodDark")
    pts = []
    n = 6
    for k in range(n + 1):
        x = dx0 + 0.2 + (dx1 - dx0 - 0.4) * k / n
        y = D + 0.1 if k % 2 == 0 else dy1 - 0.1
        pts.append(Vector((x, y, FZ + 2.75)))
    for a, b in zip(pts, pts[1:]):
        L = (b - a).length
        m = max(2, int(L / 0.45))
        prev = a
        for j in range(1, m + 1):
            t = j / m
            p = a.lerp(b, t) - Vector((0, 0, 0.35 * 4 * t * (1 - t)))
            sl.tube([prev, p], [0.004, 0.004], "BlackGloss", 3, cap=False)
            if j < m:
                sl.cyl(p.x, p.y, 0.03, p.z - 0.07, p.z - 0.02, "LampWarm", 8)
            prev = p
    for k in range(0, len(pts) - 1, 2):
        q = pts[k].lerp(pts[k + 1], 0.5)
        lights.append(((q.x, q.y, q.z - 0.4), 6.0))
    obs.append(sl.build(coll))
    # raised vegetable beds, a compost bin
    vb = MB("HeroGardenBeds")
    for k in range(3):
        x0, y0 = -12.5 + k * 2.6, 24.0
        vb.box(x0, y0, 0.0, x0 + 1.6, y0 + 4.0, 0.42, "WoodMid")
        vb.box(x0 + 0.05, y0 + 0.05, 0.42, x0 + 1.55, y0 + 3.95, 0.44, "Soil")
    vb.box(-13.6, 31.0, 0.0, -12.4, 32.2, 1.0, "WoodDark")
    obs.append(vb.build(coll, bevel=0.005))
    leafy = palm.bush("HeroVeg", coll, seed=71, rx=0.22, ry=0.22, rz=0.16, n=180, leaf=0.06)
    leafy.hide_render = True
    leafy.hide_viewport = True
    R = rng(72)
    for k in range(3):
        for j in range(6):
            obs.append(_inst(coll, leafy, -12.5 + k * 2.6 + 0.45 + (j % 2) * 0.7, 24.5 + (j // 2) * 1.3, 0.42, R.uniform(0, 360), R.uniform(0.8, 1.2)))
    return obs


def planting(coll, door_x):
    """Hedges along the side and back boundaries, flowering shrubs in the beds, shade trees."""
    obs = []
    R = rng(81)
    hedge = palm.bush("HeroHedge", coll, seed=82, rx=1.6, ry=0.6, rz=0.85, n=3600, leaf=0.06)
    hedge.hide_render = True
    hedge.hide_viewport = True
    shrub = palm.bush("HeroShrub", coll, seed=83, rx=0.45, ry=0.4, rz=0.38, n=900, leaf=0.05)
    shrub.hide_render = True
    shrub.hide_viewport = True
    for x in (LOT_X0 + 0.7, LOT_X1 - 0.7):
        y = FENCE_Y + 2.5
        while y < LOT_Y1 - 1.0:
            obs.append(_inst(coll, hedge, x, y, -0.05, 90 + R.uniform(-4, 4), R.uniform(0.95, 1.08)))
            y += 3.0
    x = LOT_X0 + 2.0
    while x < LOT_X1 - 1.5:
        obs.append(_inst(coll, hedge, x, LOT_Y1 - 0.7, -0.05, R.uniform(-4, 4), R.uniform(0.95, 1.1)))
        x += 3.0
    # shrubs + flowers in the beds along the porch and the fence
    fl = MB("HeroFlowers")
    cols = [(0.95, 0.35, 0.55), (0.95, 0.85, 0.3), (0.65, 0.4, 0.9), (1.0, 1.0, 0.95), (0.95, 0.25, 0.2), (1.0, 0.6, 0.2)]

    def bed(xa, xb, ya, yb, step):
        x = xa + step * 0.5
        while x < xb:
            if R.random() < 0.55:
                obs.append(_inst(coll, shrub, x, (ya + yb) * 0.5 + R.uniform(-0.1, 0.1), 0.02, R.uniform(0, 360), R.uniform(0.75, 1.1)))
            else:
                c = R.choice(cols)
                for j in range(14):
                    px, py = x + R.uniform(-0.4, 0.4), R.uniform(ya + 0.1, yb - 0.1)
                    h = R.uniform(0.25, 0.55)
                    fl.tint((0.25, 0.45, 0.18))
                    fl.box(px - 0.006, py - 0.006, 0.04, px + 0.006, py + 0.006, h, "Paint")
                    fl.tint(c)
                    s = R.uniform(0.035, 0.06)
                    fl.face([(px - s, py, h), (px, py - s, h + 0.02), (px + s, py, h), (px, py + s, h + 0.02)], "Paint")
                    fl.face([(px, py - s, h + 0.02), (px - s, py, h), (px, py + s, h + 0.02), (px + s, py, h)], "Paint")
            x += step
    bed(-0.5, door_x - 1.2, -3.45, -2.5, 0.85)
    bed(door_x + 1.2, W + 2.5, -3.45, -2.5, 0.85)
    bed(LOT_X0 + 0.6, door_x - 1.3, FENCE_Y + 0.3, FENCE_Y + 1.1, 1.0)
    bed(door_x + 1.3, DRIVE[0] - 0.8, FENCE_Y + 0.3, FENCE_Y + 1.1, 1.0)
    fl.tint((1, 1, 1))
    obs.append(fl.build(coll, recalc=False))
    # trees: a big maple in the front yard (with a tire swing), birches by the drive, spruces and a linden at the back
    tr = []
    for sp, sd, x, y, s in (("maple", 2, -8.5, -3.0, 1.2), ("birch", 1, 27.5, -4.0, 1.0), ("birch", 3, 28.5, 1.5, 0.9),
                            ("linden", 2, -6.0, 30.0, 1.15), ("spruce", 1, 22.0, 33.0, 1.1), ("spruce", 2, 27.0, 28.0, 1.0),
                            ("maple", 3, 13.0, 31.0, 1.0), ("spruce", 3, -12.5, 12.0, 0.95)):
        ob = trees.build(coll, sp, sd)[0][0]
        place(ob, x, y, 0.0, R.uniform(0, 360))
        ob.scale = (s, s, s)
        tr.append(ob)
    obs += tr
    sw = MB("HeroSwing")
    bx, by = -8.5 + 1.6, -3.0
    sw.tube([Vector((bx, by, 4.2)), Vector((bx, by, 1.0))], [0.012, 0.012], "Iron", 4)
    sw.tube([Vector((bx + 0.28 * math.cos(a * math.pi / 8), by + 0.28 * math.sin(a * math.pi / 8), 0.85)) for a in range(17)],
            [0.1] * 17, "Rubber", 10, cap=False)
    obs.append(sw.build(coll))
    return obs


def porch_details(coll, info):
    """Window boxes with flowers under the ground-floor front windows, a porch swing, hanging ferns."""
    mb = MB("HeroPorchDetails")
    R = rng(91)
    cols = [(0.95, 0.3, 0.45), (0.98, 0.9, 0.95), (0.75, 0.35, 0.9), (0.95, 0.55, 0.15)]
    for r in info["rooms"]:
        if r["lvl"] != 0:
            continue
        for side, a, b, z0, z1, kind in r["ops"]:
            if side != "S" or kind != "window":
                continue
            mb.box(a - 0.05, -0.32, z0 - 0.28, b + 0.05, -0.02, z0 - 0.04, "TrimWhite")
            mb.box(a, -0.3, z0 - 0.06, b, -0.04, z0 - 0.03, "Soil")
            c = R.choice(cols)
            n = int((b - a) / 0.07)
            for k in range(n):
                x = a + 0.03 + k * (b - a - 0.06) / max(1, n - 1)
                y = R.uniform(-0.27, -0.07)
                h = R.uniform(0.08, 0.22)
                mb.tint((0.22, 0.42, 0.16))
                mb.face([(x - 0.06, y, z0 - 0.04), (x + 0.06, y, z0 - 0.04), (x, y + R.uniform(-0.06, 0.06), z0 + h)], "Paint")
                mb.tint(c if R.random() < 0.6 else (0.3, 0.55, 0.2))
                sz = R.uniform(0.03, 0.05)
                mb.face([(x - sz, y, z0 + h), (x, y - sz, z0 + h + 0.02), (x + sz, y, z0 + h), (x, y + sz, z0 + h + 0.02)], "Paint")
            mb.tint((1, 1, 1))
    # porch swing at the west end of the porch, hung from the porch ceiling
    PZ = FZ + 2.45
    x0, y0 = 0.4, -1.6
    mb.box(x0, y0 - 0.3, FZ + 0.42, x0 + 1.5, y0 + 0.3, FZ + 0.47, "WoodMid")
    mb.box(x0, y0 + 0.25, FZ + 0.47, x0 + 1.5, y0 + 0.3, FZ + 0.95, "WoodMid")
    for x in (x0 + 0.05, x0 + 1.45):
        mb.box(x - 0.03, y0 - 0.3, FZ + 0.47, x + 0.03, y0 + 0.3, FZ + 0.65, "WoodMid")
        for y in (y0 - 0.25, y0 + 0.25):
            mb.tube([Vector((x, y, FZ + 0.47)), Vector((x, y0, PZ - 0.25))], [0.006, 0.006], "Iron", 4, smooth=False)
    for k, x in enumerate((x0 + 0.35, x0 + 1.15)):
        mb.tint([(0.85, 0.3, 0.25), (0.25, 0.4, 0.6)][k])
        mb.box(x - 0.2, y0 + 0.08, FZ + 0.47, x + 0.2, y0 + 0.24, FZ + 0.8, "Fabric")
    mb.tint((1, 1, 1))
    ob = mb.build(coll, bevel=0.003, recalc=False)
    fern = palm.bush("HeroFern", coll, seed=92, rx=0.35, ry=0.35, rz=0.25, n=500, leaf=0.07)
    fern.hide_render = True
    fern.hide_viewport = True
    out = [ob]
    hb = MB("HeroBaskets")
    for x in (info["door_x"] - 2.6, info["door_x"] + 2.6, W - 0.6):
        hb.tube([Vector((x, -2.1, PZ - 0.25)), Vector((x, -2.1, PZ - 0.75))], [0.005, 0.005], "Iron", 4, smooth=False)
        hb.cyl(x, -2.1, 0.2, PZ - 1.0, PZ - 0.78, "Clay", 16)
        out.append(_inst(coll, fern, x, -2.1, PZ - 0.95, R.uniform(0, 360), 0.9))
    out.append(hb.build(coll))
    return out


def build(coll, seed=3):
    lights = []
    obs, hl, info = house.build(coll, "farm", seed, W=W, D=D,
                                opts=dict(tint=SAGE, door=DOOR_RED, shutter=CHARCOAL, roof=ROOF, wrap=True))
    lights += hl
    dc = info["door_x"]
    obs += porch_details(coll, info)
    g, deck = ground(coll, dc)
    obs.append(g)
    obs.append(picket_fence(coll, dc))
    obs += garage(coll, lights)
    if not kit.DOOR_REC:
        # (in the game Jack's own drivable car is parked here instead: export_ue.py sets DOOR_REC)
        suv = chaser_suv(coll)
        for o in suv:
            place(o, (DRIVE[0] + DRIVE[1]) * 0.5, -1.2, 0.04, 8.0)
        obs += suv
    obs.append(weather_mast(coll, GX0 + GW + 2.4, GY0 + GD + 3.0, lights))
    obs += backyard(coll, deck, lights)
    obs += planting(coll, dc)
    info = dict(info, lot=(LOT_X0, LOT_Y0, LOT_X1, LOT_Y1), garage=(GX0, GY0, GW, GD), deck=deck, fence_y=FENCE_Y, drive=DRIVE)
    return obs, lights, info
