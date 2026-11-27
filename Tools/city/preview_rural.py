"""Rural highway preview: two-lane road through farmland with a gas station, diner, motel, billboard and a working farm.

  blender -b --factory-startup -P Tools/city/preview_rural.py -- [shots=r_road,...] [samples=128] [res=1920x1080]
"""
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import farm  # noqa: E402
import house  # noqa: E402
import mats  # noqa: E402
import palm  # noqa: E402
import preview as PV  # noqa: E402
import preview_block as PB  # noqa: E402
import props  # noqa: E402
import roadside  # noqa: E402
from kit import MB, place, rng  # noqa: E402

LANE = 3.7
SH = 2.4            # gravel shoulder


def highway(coll, x0, x1):
    mb = MB("Highway")
    hw = LANE
    mb.box(x0, -hw - SH, -0.12, x1, hw + SH, -0.04, "Gravel2")
    mb.box(x0, -hw, -0.05, x1, hw, 0.0, "Asphalt")
    mb.box(x0, -0.17, 0.0, x1, -0.07, 0.004, "PaintYellow")
    for k in range(int((x1 - x0) / 12)):
        xx = x0 + k * 12
        if (k // 4) % 2:
            mb.box(xx, 0.07, 0.0, xx + 8.0, 0.17, 0.004, "PaintYellow")
    for y in (-hw + 0.25, hw - 0.25):
        mb.box(x0, y - 0.06, 0.0, x1, y + 0.06, 0.004, "TrimWhite")
    # roadside ditches
    for s in (-1, 1):
        y0 = s * (hw + SH)
        mb.face([(x0, y0, -0.04), (x1, y0, -0.04), (x1, y0 + s * 2.0, -0.7), (x0, y0 + s * 2.0, -0.7)], "Lawn")
        mb.face([(x0, y0 + s * 2.0, -0.7), (x1, y0 + s * 2.0, -0.7), (x1, y0 + s * 4.0, -0.05), (x0, y0 + s * 4.0, -0.05)], "Lawn")
    mb.build(coll)


def ground(coll, holes):
    """Big dry-grass plain; crop fields and lots sit slightly above it."""
    g = MB("Plain")
    g.box(-4000, -4000, -0.4, 4000, -10.0, -0.06, "Lawn")
    g.box(-4000, 10.0, -0.4, 4000, 4000, -0.06, "Lawn")
    po = g.build(coll)
    return po


def main():
    PV.clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    R = rng(77)
    lamps = []

    def add_lights(lts, tf=None):
        for lt in lts:
            p = lt[0]
            q = tf(p) if tf else p
            lamps.append((q,) + tuple(lt[1:]))

    highway(coll, -900.0, 900.0)
    po = ground(coll, [])
    # ------------------------------------------------------------------ north side: gas station, diner, motel
    obs, lts, gi = roadside.gas_station(coll, R)
    gx, gy = -10.0, 36.5
    for o in obs:
        if o.parent is None:
            o.location.x += gx
            o.location.y += gy
    add_lights(lts, lambda p: (p[0] + gx, p[1] + gy, p[2]))
    obs, lts, di = roadside.diner(coll, R)
    dx, dy = 40.0, 26.5
    for o in obs:
        if o.parent is None:
            o.location.x += dx
            o.location.y += dy
    add_lights(lts, lambda p: (p[0] + dx, p[1] + dy, p[2]))
    obs, lts, mi = roadside.motel(coll, R, n=10)
    mx, my = 82.0, 34.5
    # driveways bridging the north ditch, each over a culvert with concrete headwalls
    dw = MB("Driveways")
    y0d, y1d = LANE + SH, LANE + SH + 4.6
    for (xa, xb) in ((gx - 4.0, gx + 4.0), (gx + 18.0, gx + 26.0), (dx - 6.0, dx + 1.0), (dx + 16.0, dx + 23.0),
                     (mx + mi["W"] * 0.3, mx + mi["W"] * 0.3 + 8.0)):
        dw.box(xa, y0d, -0.06, xb, y1d, 0.0, "Asphalt")
        dw.box(xa + 0.6, y0d + 0.2, -0.72, xb - 0.6, y1d - 0.2, -0.06, "Gravel2")
        for (u0, u1) in ((xa - 0.3, xa + 0.6), (xb - 0.6, xb + 0.3)):
            dw.box(u0, y0d + 0.1, -0.75, u1, y1d - 0.1, -0.02, "Concrete")
        for xc in (xa - 0.3, xb + 0.3):
            dw.face([(xc, y0d + 1.4, -0.7), (xc, y1d - 1.4, -0.7), (xc, y1d - 1.4, -0.25), (xc, y0d + 1.4, -0.25)], "Iron")
    dw.build(coll)
    for o in obs:
        if o.parent is None:
            o.location.x += mx
            o.location.y += my
    add_lights(lts, lambda p: (p[0] + mx, p[1] + my, p[2]))
    # billboard on the south side, facing the road (north)
    obs, lts, bi = roadside.billboard(coll, R)
    bx, by = -60.0, -14.0
    for o in obs:
        if o.parent is None:
            o.location.x, o.location.y = bx - o.location.x, by - o.location.y
            o.rotation_euler.z += math.pi
    add_lights(lts, lambda p: (bx - p[0], by - p[1], p[2]))

    # ------------------------------------------------------------------ south side: the farm (front faces the road, +y)
    yard = MB("FarmYard")
    yard.box(10.0, -78.0, -0.06, 125.0, -24.0, 0.0, "Gravel2")
    yard.box(57.0, -24.0, -0.06, 63.0, -6.5, 0.0, "Gravel2")
    yard.build(coll)
    hobs, hl, hi = house.build(coll, "farm", 5)
    b = dict(obs=hobs, lights=hl, info=hi, x=52.0, y=-30.0, flip=True)
    add_lights(PB.place_block(b, 52.0, -30.0, True))
    lawn = MB("FarmLawn")
    lawn.box(36.0, -29.5, -0.05, 56.0, -6.5, 0.0, "Lawn")
    lawn.build(coll)
    bobs, bl, bnfo = farm.barn(coll, "Barn", R)
    for o in bobs:
        place(o, 82.0, -40.0, 0.0, 180)
    add_lights(bl, lambda p: (82.0 - p[0], -40.0 - p[1], p[2]))
    s1 = farm.silo(coll, "Silo1", R, r=3.0, h=20.0)
    place(s1, 82.0 + bnfo["W"] / 2 + 4.0, -40.0 - bnfo["L"] * 0.55, 0.0, 180)
    s2 = farm.silo(coll, "Silo2", R, r=2.6, h=17.0)
    place(s2, 82.0 + bnfo["W"] / 2 + 10.5, -40.0 - bnfo["L"] * 0.6, 0.0, 180)
    tops = []
    for k, (x, y) in enumerate(((104.0, -36.0), (115.0, -36.0), (115.0, -48.0))):
        gb = farm.grain_bin(coll, f"Bin{k}", R, r=4.6, h=7.5)
        place(gb, x, y, 0.0)
        tops.append((x, y, 7.5 + 4.6 * math.tan(math.radians(28))))
    farm.grain_leg(coll, "Leg", (108.0, -45.0), tops, h=22.0)
    sobs = farm.machine_shed(coll, "MShed", R, 18.0, 12.0)
    for o in sobs:
        place(o, 38.0, -58.0, 0.0, 180)
    t = farm.tractor(coll, "Tractor", R, "TractorGreen")
    place(t, 26.0, -52.0, 0.0, 150)
    pk = farm.pickup(coll, "Pickup", R)
    place(pk, 64.0, -24.0, 0.0, 200)
    wm = farm.windmill(coll, "Windmill", R, 11.0)
    place(wm, 128.0, -30.0, 0.0, 200)
    # mailbox at the drive, rail fence along the frontage
    pm = MB("FarmProps")
    props.mailbox(pm, 55.5, -6.8)
    pm.build(coll)
    farm.fence(coll, "FrontFence1", [(10.0, -7.0), (56.0, -7.0)], "rail")
    farm.fence(coll, "FrontFence2", [(64.0, -7.0), (125.0, -7.0)], "rail")
    farm.fence(coll, "Pasture", [(125.0, -7.0), (320.0, -7.0), (320.0, -160.0), (125.0, -160.0), (125.0, -7.0)], "wire", R)
    # round bales in the pasture
    bale = farm.round_bale(coll, "BaleSrc", R)
    bale.hide_render = True
    bale.hide_viewport = True
    for k in range(26):
        x, y = R.uniform(140, 310), R.uniform(-150, -20)
        ob = bale.copy()
        ob.hide_render = False
        ob.hide_viewport = False
        coll.objects.link(ob)
        ob.location = (x, y, 0.0)
        ob.rotation_euler.z = R.uniform(0, math.pi)
    # windbreak trees behind the farm
    bushes = [palm.bush(f"TreeSrc{i}", coll, seed=300 + i, rx=2.6 + 0.4 * i, ry=2.4 + 0.3 * i, rz=3.2 + 0.5 * (i % 2), n=3200, leaf=0.12)
              for i in range(3)]
    for o in bushes:
        o.hide_render = True
        o.hide_viewport = True
    for k in range(18):
        src = bushes[k % 3]
        ob = src.copy()
        ob.hide_render = False
        ob.hide_viewport = False
        coll.objects.link(ob)
        ob.location = (12.0 + k * 6.5 + R.uniform(-1, 1), -86.0 + R.uniform(-2, 2), R.uniform(2.0, 3.5))
        tr = MB(f"Trunk{k}")
        tr.tube([Vector((ob.location.x, ob.location.y, 0.0)), Vector((ob.location.x, ob.location.y, ob.location.z))], [0.25, 0.18],
                "PalmBark", 8)
        tr.build(coll)
    # ------------------------------------------------------------------ fields
    corn = farm.corn_tile(coll, "CornSrc", R)
    wheat = farm.wheat_tile(coll, "WheatSrc", R)
    soil = farm.soil_tile(coll, "SoilSrc", R)
    T = farm.TILE
    farm.field(coll, corn, -230.0, -12.0 - 13 * T, 13, 13)
    farm.field(coll, wheat, -230.0, 14.0, 13, 12)
    farm.field(coll, wheat, 200.0, 50.0, 12, 10)
    farm.field(coll, soil, 330.0, -12.0 - 10 * T, 14, 10)
    farm.field(coll, corn, 10.0, -100.0 - 8 * T, 10, 8)
    # power line along the north shoulder
    props.power_line(coll, [-600.0 + 45.0 * j for j in range(27)], 9.5, R)
    for lt in lamps:
        ld = bpy.data.lights.new("Lamp", "POINT")
        ld.energy = lt[1]
        neon = lt[2] if len(lt) > 2 else None
        ld.color = {"NeonRed": (1, 0.1, 0.08), "NeonGreen": (0.3, 1, 0.4), "NeonBlue": (0.2, 0.5, 1), "NeonYellow": (1, 0.75, 0.2),
                    "WarnRed": (1, 0.05, 0.03)}.get(neon, (1.0, 0.75, 0.48))
        lo = bpy.data.objects.new("Lamp", ld)
        lo.visible_camera = False
        lo.visible_transmission = False
        coll.objects.link(lo)
        lo.location = lt[0]
    PV.hills(coll)
    PV.haze()
    PV.sky_and_sun()
    PV.render_setup()

    st = gi["store"]
    cams = {
        "r_road": PV.camera("CamRoad", (-80.0, -2.0, 1.6), (40.0, 6.0, 4.0), 22),
        "r_gas": PV.camera("CamGas", (gx + 34.0, 2.0, 1.7), (gx + 8.0, gy - 14.0, 3.5), 18),
        "r_store": PV.camera("CamStore", (gx + st[0] + 1.0, gy + st[1] + 1.0, 1.75), (gx + st[0] + st[2] - 2.0, gy + st[1] + 7.0, 1.1), 16),
        "r_diner": PV.camera("CamDiner", (dx + 2.0, dy - 16.0, 1.6), (dx + 8.5, dy + 2.0, 2.6), 20),
        "r_dinerin": PV.camera("CamDinerIn", (dx + 0.45, dy + 2.45, di["z0"] + 1.55), (dx + 15.0, dy + 1.5, di["z0"] + 0.85), 16),
        "r_motel": PV.camera("CamMotel", (mx + mi["W"] + 6.0, my - 26.0, 1.7), (mx + 10.0, my - 2.0, 3.5), 20),
        "r_room": PV.camera("CamRoom", (mx + 4 * 4.0 + 0.6, my + 0.6, 1.95 + 0.3), (mx + 4 * 4.0 + 3.2, my + 5.6, 0.9), 16),
        "r_farm": PV.camera("CamFarm", (62.0, -9.5, 1.7), (45.0, -34.0, 4.2), 22),
        "r_yard": PV.camera("CamYard", (64.0, -14.0, 1.7), (78.0, -40.0, 6.0), 20),
        "r_barn": PV.camera("CamBarn", (82.0 - 0.3, -40.0 - 1.5, 1.7), (82.0 + 1.5, -40.0 - bnfo["L"] + 2.0, 2.5), 16),
        "r_field": PV.camera("CamField", (-30.0, -16.0, 3.4), (70.0, -42.0, 5.0), 26),
        "r_row": PV.camera("CamRow", (-29.64, -10.5, 1.55), (-29.64, -90.0, 1.2), 24),
        "r_aerial": PV.camera("CamRAerial", (-120.0, 120.0, 90.0), (60.0, -20.0, 0.0), 24),
    }
    print("cameras:", " ".join(sorted(cams)), flush=True)
    os.makedirs(os.path.join(PV.ROOT, "RawAssets", "City"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PV.ROOT, "RawAssets", "City", "preview_rural.blend"))
    sc = bpy.context.scene
    for s in PV.SHOTS:
        if s not in cams:
            continue
        sc.camera = cams[s]
        inside = s in ("r_store", "r_dinerin", "r_room", "r_barn")
        sc.cycles.samples = PV.SAMPLES * (2 if inside else 1)
        sc.render.filepath = os.path.join(PV.OUT, f"{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)


if __name__ == "__main__":
    main()
