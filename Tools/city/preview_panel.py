"""Northfield panel housing preview: two slabs around a courtyard and a point tower (Cycles, fast draft).

  blender -b --factory-startup -P Tools/city/preview_panel.py -- [shots=pn_street,...] samples=40 res=1280x720
"""
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mats  # noqa: E402
import palm  # noqa: E402
import panel  # noqa: E402
import preview as PV  # noqa: E402
from kit import MB, rng  # noqa: E402


def place(obs, x, y, yaw):
    e = bpy.data.objects.new("Bld", None)
    bpy.context.scene.collection.objects.link(e)
    for o in obs:
        if o.parent is None:
            o.parent = e
    e.location = (x, y, 0.0)
    e.rotation_euler = (0.0, 0.0, math.radians(yaw))
    return e


def tree(coll, x, y, R, k, crowns):
    mb = MB(f"Trunk{k}")
    h = R.uniform(3.5, 6.0)
    mb.cyl(x, y, R.uniform(0.12, 0.2), 0.0, h, "PalmBark", 10)
    mb.build(coll)
    c = crowns[k % len(crowns)].copy()
    coll.objects.link(c)
    c.hide_render = False
    s = R.uniform(2.6, 4.0)
    c.scale = (s, s, s * 1.2)
    c.location = (x, y, h - 0.4)


def main():
    PV.clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    A = panel.build(coll, "slab", 1, floors=9, sections=4)
    print("built slab A", A[2]["W"], flush=True)
    B = panel.build(coll, "slab", 2, floors=12, sections=5)
    print("built slab B", B[2]["W"], flush=True)
    C = panel.build(coll, "point", 3, floors=16)
    print("built point", flush=True)
    WA = A[2]["W"]
    place(A[0], 0.0, 0.0, 0.0)
    # slab B across the courtyard, entrances towards it (turned 180)
    place(B[0], WA + 12.0, 70.0, 180.0)
    place(C[0], WA + 22.0, 8.0, 0.0)
    lights = A[1]
    for lt in lights:
        ld = bpy.data.lights.new("Lamp", "POINT")
        ld.energy = lt[1]
        ld.color = (1.0, 0.75, 0.45)
        lo = bpy.data.objects.new("Lamp", ld)
        lo.visible_camera = False
        coll.objects.link(lo)
        lo.location = lt[0]
    # interior lamps for the room shots (the exported floors carry no lights)
    zl0 = panel.zf(2)
    for x, y, z, e in ((2.8, 10.0, zl0 + 2.3, 120.0), (7.9, 10.0, zl0 + 2.3, 80.0), (3.6, 5.9, zl0 + 2.3, 50.0),
                       (11.7, 3.0, panel.ZP - 1.05 + 2.0, 60.0), (11.7, 6.0, panel.ZP + 2.2, 60.0)):
        ld = bpy.data.lights.new("Room", "POINT")
        ld.energy = e
        ld.color = (1.0, 0.82, 0.6)
        ld.shadow_soft_size = 0.3
        lo = bpy.data.objects.new("Room", ld)
        lo.visible_camera = False
        coll.objects.link(lo)
        lo.location = (x, y, z)
    g = MB("Ground")
    g.box(-200.0, -200.0, -0.3, 300.0, 300.0, -0.02, "Lawn")
    g.box(-200.0, -16.0, -0.3, 300.0, -7.0, 0.0, "Asphalt")
    g.box(-200.0, -7.0, -0.3, 300.0, -4.5, 0.12, "Concrete")
    g.box(-200.0, -18.5, -0.3, 300.0, -16.0, 0.12, "Concrete")
    for s in range(4):
        c = s * panel.SW + 11.7
        g.box(c - 1.6, -4.5, -0.3, c + 1.6, -1.9, 0.1, "Concrete")
    # courtyard paths and a playground patch
    g.box(-5.0, 18.0, -0.3, WA + 5.0, 21.0, 0.03, "Asphalt")
    g.box(30.0, 28.0, -0.3, 60.0, 46.0, 0.02, "Sand")
    g.build(coll)
    R = rng(5)
    crowns = [palm.bush(f"Crown{i}", coll, seed=40 + i, rx=0.8, ry=0.75, rz=0.9) for i in range(4)]
    for o in crowns:
        o.hide_render = True
    k = 0
    for x in range(-10, int(WA) + 40, 9):
        tree(coll, x + R.uniform(-1, 1), -20.5 + R.uniform(-0.5, 0.5), R, k, crowns)
        k += 1
    for i in range(14):
        tree(coll, R.uniform(0, WA), R.uniform(24, 50), R, k, crowns)
        k += 1
    PV.sky_and_sun(sun_xy=(-0.5, -0.8), elev=24.0)
    PV.render_setup()
    zl = panel.zf(2)
    cams = {
        "pn_street": PV.camera("CamStreet", (8.0, -17.0, 1.7), (30.0, 0.0, 12.0), 18),
        "pn_aerial": PV.camera("CamAerial", (-55.0, -75.0, 60.0), (55.0, 25.0, 12.0), 24),
        "pn_court": PV.camera("CamCourt", (25.0, 40.0, 1.7), (45.0, 10.0, 16.0), 16),
        "pn_point": PV.camera("CamPoint", (WA + 50.0, -14.0, 1.7), (WA + 30.0, 12.0, 30.0), 18),
        "pn_living": PV.camera("CamLiving", (5.0, 7.9, zl + 1.55), (0.9, 12.0, zl + 1.0), 14),
        "pn_stair": PV.camera("CamStair", (11.0, 0.6, panel.ZP - 1.05 + 1.6), (12.5, 5.0, panel.ZP + 0.6), 14),
    }
    os.makedirs(os.path.join(PV.ROOT, "RawAssets", "City"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PV.ROOT, "RawAssets", "City", "preview_panel.blend"))
    sc = bpy.context.scene
    for s in PV.SHOTS:
        if s not in cams:
            continue
        sc.camera = cams[s]
        inside = s in ("pn_living", "pn_stair")
        sc.cycles.samples = PV.SAMPLES * (2 if inside else 1)
        sc.render.filepath = os.path.join(PV.OUT, f"{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)


if __name__ == "__main__":
    main()
