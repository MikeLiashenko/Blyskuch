"""Port preview: container terminal with STS cranes, berthed ship, yard stacks, warehouse (Cycles, golden hour).

  blender -b --factory-startup -P Tools/city/preview_port.py -- [shots=pt_quay,...] [samples=128] [res=1920x1080]
"""
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cars  # noqa: E402
import mats  # noqa: E402
import port  # noqa: E402
import preview as PV  # noqa: E402
from kit import MB, rng  # noqa: E402

ZQ = port.ZQ


def main():
    PV.clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    R = rng(23)
    obs, lights, info = port.build(coll, 2)
    wx, wy, WW, WD = info["warehouse"]
    # land around the terminal: paved apron, truck court, staff lot, dry ground beyond
    g = MB("PortLand")
    g.box(-420.0, 0.0, -4.0, -20.0, 600.0, ZQ, "Concrete")
    g.box(440.0, 0.0, -4.0, 900.0, 600.0, ZQ, "Concrete")
    g.box(-20.0, 220.0, -4.0, 440.0, 600.0, ZQ - 0.02, "Dirt")
    g.box(wx - 10.0, wy + WD + 2.0, ZQ - 0.02, wx + WW + 40.0, wy + WD + 30.0, ZQ + 0.01, "Asphalt")
    g.tint((0.95, 0.95, 0.9))
    for k in range(16):
        x = wx + 4.0 + k * 3.0
        g.box(x, wy + WD + 4.0, ZQ + 0.01, x + 0.12, wy + WD + 9.5, ZQ + 0.015, "Paint")
    g.tint((1, 1, 1))
    g.build(coll)
    for ob in cars.parking_row(coll, wx + 5.5, wy + WD + 6.8, 15, 3.0, R, rot=180.0, fill=0.7, prefix="StaffCar"):
        ob.location.z = ZQ + 0.01
    for k, x in enumerate((60.0, 120.0, 300.0)):
        c = cars.car(coll, f"QuayCar{k}", "suv" if k % 2 else "van", (0.95, 0.95, 0.93) if k != 1 else (0.95, 0.55, 0.05), R)
        c.location = (x, 40.0, ZQ)
        c.rotation_euler.z = 1.5708
    for k in range(4):
        t = port.yard_truck(coll, f"DockTruck{k}", R, (0.9, 0.9, 0.88) if k % 2 else (0.75, 0.1, 0.06))
        t.location = (wx + 1.5 + 1.7 + (2 + 3 * k) * 6.0, wy - 8.6, ZQ)
        t.rotation_euler.z = 1.5708
    for lt in lights:
        ld = bpy.data.lights.new("Lamp", "POINT")
        ld.energy = lt[1]
        tag = lt[2] if len(lt) > 2 else None
        ld.color = (1, 0.05, 0.03) if tag == "WarnRed" else ((0.85, 0.92, 1.0) if tag == "Cool" else (1.0, 0.85, 0.65))
        if tag is None:
            ld.energy = 1600.0
        lo = bpy.data.objects.new("Lamp", ld)
        lo.visible_camera = False
        lo.visible_transmission = False
        coll.objects.link(lo)
        lo.location = lt[0]
    PV.hills(coll)
    PV.haze(density=0.0003)
    PV.sky_and_sun(sun_xy=(0.6, -0.8), elev=11.0)
    PV.render_setup()

    zf = ZQ + 1.2
    aisle = wy + 6.0 + 2 * 4.0 + 3.1
    cams = {
        "pt_quay": PV.camera("CamPtQuay", (-14.0, 9.0, ZQ + 1.7), (190.0, -12.0, ZQ + 26.0), 20),
        "pt_ship": PV.camera("CamPtShip", (215.0, -150.0, 5.0), (150.0, -12.0, 22.0), 24),
        "pt_crane": PV.camera("CamPtCrane", (146.0, 16.0, ZQ + 1.6), (140.0, -10.0, ZQ + 44.0), 14),
        "pt_yard": PV.camera("CamPtYard", (4.0, 78.0, ZQ + 1.7), (160.0, 78.0, ZQ + 7.0), 24),
        "pt_aerial": PV.camera("CamPtAerial", (-70.0, -190.0, 105.0), (190.0, 60.0, 0.0), 26),
        "pt_wh": PV.camera("CamPtWh", (wx + 6.0, wy - 19.0, ZQ + 1.7), (wx + 48.0, wy, ZQ + 6.0), 18),
        "pt_whin": PV.camera("CamPtWhIn", (wx + 4.0, aisle, zf + 1.7), (wx + 70.0, aisle, zf + 3.5), 18),
        "pt_dock": PV.camera("CamPtDock", (wx + 50.0, wy + 4.8, zf + 1.7), (wx + 30.0, wy + 0.5, zf + 1.6), 18),
    }
    print("cameras:", " ".join(sorted(cams)), flush=True)
    os.makedirs(os.path.join(PV.ROOT, "RawAssets", "City"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PV.ROOT, "RawAssets", "City", "preview_port.blend"))
    sc = bpy.context.scene
    for s in PV.SHOTS:
        if s not in cams:
            continue
        sc.camera = cams[s]
        inside = s in ("pt_whin", "pt_dock")
        sc.cycles.samples = PV.SAMPLES * (2 if inside else 1)
        sc.render.filepath = os.path.join(PV.OUT, f"{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)


if __name__ == "__main__":
    main()
