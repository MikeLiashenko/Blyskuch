"""Stadium preview: bowl, pitch, roof, plaza and parking (Cycles, golden hour).

  blender -b --factory-startup -P Tools/city/preview_stadium.py -- [shots=sd_exterior,...] [samples=40] [res=1280x720]
"""
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cars  # noqa: E402
import mats  # noqa: E402
import palm  # noqa: E402
import preview as PV  # noqa: E402
import props  # noqa: E402
import stadium as SD  # noqa: E402
from kit import MB, rng  # noqa: E402


def main():
    PV.clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    R = rng(41)
    obs, lights, info = SD.build(coll)
    dF = info["dF"]
    g = MB("Plaza")
    g.box(-240.0, -200.0, -0.1, 240.0, 200.0, -0.06, "Pavers")
    g.box(-900.0, -900.0, -0.2, 900.0, 900.0, -0.12, "HillDry")
    for sx in (-1, 1):
        g.box(sx * 130.0 if sx > 0 else -230.0, -150.0, -0.08, 230.0 if sx > 0 else -130.0, 150.0, -0.04, "Asphalt")
    g.tint((0.95, 0.95, 0.93))
    for sx in (-1, 1):
        for row in range(5):
            x0 = sx * (136.0 + row * 18.0)
            for k in range(int(290.0 / 2.7)):
                y = -145.0 + k * 2.7
                g.box(x0 - 5.2, y, -0.04, x0, y + 0.1, -0.035, "Paint")
                g.box(x0 + 1.4, y, -0.04, x0 + 6.6, y + 0.1, -0.035, "Paint")
    g.tint((1, 1, 1))
    g.build(coll)
    for sx in (-1, 1):
        for row in range(5):
            x0 = sx * (136.0 + row * 18.0)
            for side, (xx, rot) in enumerate(((x0 - 2.6, 90.0), (x0 + 4.0, -90.0))):
                for ob in cars.parking_row(coll, 0.0, 0.0, int(290.0 / 2.7), 2.7, R, rot=0.0, fill=0.55, prefix=f"P{sx}{row}{side}"):
                    y = ob.location.x - 145.0 + 1.35
                    ob.location = (xx, y, -0.04)
                    ob.rotation_euler.z = math.radians(rot + R.uniform(-3, 3))
    k = 0
    for t in [2 * math.pi * i / 40 for i in range(40)]:
        p = SD.ring_pt(t, dF + 14.0, 0.0)
        if abs(p.x) > 125.0:
            continue
        pl = palm.fan(f"PlazaPalm{k}", coll, seed=400 + k, h=R.uniform(11.0, 16.0))
        pl.location = (p.x, p.y, -0.06)
        k += 1
    for t in [2 * math.pi * i / 24 + 0.13 for i in range(24)]:
        p = SD.ring_pt(t, dF + 22.0, 0.0)
        if abs(p.x) > 125.0:
            continue
        props.street_light(coll, p.x, p.y, toward=-1.0)
    for lt in lights:
        ld = bpy.data.lights.new("Lamp", "POINT")
        ld.energy = lt[1]
        ld.color = (1.0, 0.88, 0.72)
        lo = bpy.data.objects.new("Lamp", ld)
        lo.visible_camera = False
        lo.visible_transmission = False
        coll.objects.link(lo)
        lo.location = lt[0]
    PV.hills(coll)
    PV.haze(density=0.0003)
    PV.sky_and_sun(sun_xy=(0.5, -0.86), elev=14.0)
    PV.render_setup()

    d1, z1 = info["d1"], info["z1"]
    up_d = d1 + 3.0 + 12 * 0.8
    up_z = z1 + 5.6 + 12 * 0.5 + 0.5 + 1.2
    lo_p = SD.ring_pt(-0.75, 12.0, 0.0)
    lo_z = 1.5 + (12.0 - 4.0) / 0.85 * 0.42 + 0.42 + 1.2
    cams = {
        "sd_exterior": PV.camera("CamSdExt", (-70.0, -178.0, 1.7), (0.0, -80.0, 20.0), 22),
        "sd_plaza": PV.camera("CamSdPlaza", (36.0, -128.0, 1.7), (0.0, -96.0, 14.0), 18),
        "sd_aerial": PV.camera("CamSdAerial", (-200.0, -290.0, 190.0), (0.0, 0.0, 0.0), 26),
        "sd_field": PV.camera("CamSdField", (-28.0, -37.0, 1.6), (30.0, 25.0, 9.0), 16),
        "sd_upper": PV.camera("CamSdUpper", (0.0, -(SD.B0 + up_d), up_z), (15.0, 5.0, 0.0), 20),
        "sd_lower": PV.camera("CamSdLower", (lo_p.x, lo_p.y, lo_z), (0.0, 0.0, 1.0), 18),
        "sd_goal": PV.camera("CamSdGoal", (-58.5, 6.0, 1.4), (0.0, 0.0, 2.0), 20),
    }
    print("cameras:", " ".join(sorted(cams)), flush=True)
    os.makedirs(os.path.join(PV.ROOT, "RawAssets", "City"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PV.ROOT, "RawAssets", "City", "preview_stadium.blend"))
    sc = bpy.context.scene
    for s in PV.SHOTS:
        if s not in cams:
            continue
        sc.camera = cams[s]
        sc.cycles.samples = PV.SAMPLES
        sc.render.filepath = os.path.join(PV.OUT, f"{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)


if __name__ == "__main__":
    main()
