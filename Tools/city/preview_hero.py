"""Draft Cycles preview of the hero's home (Tools/city/hero.py).

  blender -b --factory-startup -P Tools/city/preview_hero.py -- [shots=hero_front,...] [samples=48] [res=1280x720]
"""
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hero  # noqa: E402
import mats  # noqa: E402
import preview as PV  # noqa: E402
from kit import MB  # noqa: E402


def main():
    PV.clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    obs, lights, info = hero.build(coll)
    g = MB("Around")
    g.box(-400, -400, -0.3, 400, 400, -0.06, "Lawn")
    g.box(-400, -22.0, -0.06, 400, -12.0, -0.01, "Asphalt")
    g.box(-400, -12.0, -0.06, 400, -9.6, 0.0, "Concrete")
    g.build(coll)
    for lt in lights:
        ld = bpy.data.lights.new("Lamp", "POINT")
        ld.energy = lt[1]
        tag = lt[2] if len(lt) > 2 else None
        ld.color = {"WarnRed": (1, 0.05, 0.03), "Cool": (0.85, 0.92, 1.0)}.get(tag, (1.0, 0.75, 0.48))
        lo = bpy.data.objects.new("Lamp", ld)
        lo.visible_camera = False
        coll.objects.link(lo)
        lo.location = lt[0]
    PV.haze()
    PV.sky_and_sun(sun_xy=(-0.5, -0.85), elev=22.0)
    PV.render_setup()
    dc = info["door_x"]
    cams = {
        "hero_front": PV.camera("CamFront", (dc + 6.0, -20.0, 1.7), (dc + 2.0, 2.0, 3.6), 24),
        "hero_corner": PV.camera("CamCorner", (-13.0, -17.0, 2.2), (9.0, 4.0, 3.0), 22),
        "hero_drive": PV.camera("CamDrive", (29.0, -14.0, 1.7), (14.0, 3.0, 2.6), 22),
        "hero_air": PV.camera("CamAir", (-30.0, -40.0, 32.0), (8.0, 12.0, 0.0), 26),
        "hero_back": PV.camera("CamBack", (14.0, 36.0, 2.0), (5.0, 8.0, 2.5), 20),
    }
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
