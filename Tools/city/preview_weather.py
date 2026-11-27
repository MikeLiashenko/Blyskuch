"""Storm center preview: the weather station compound on the prairie by the highway (Cycles, golden hour).

  blender -b --factory-startup -P Tools/city/preview_weather.py -- [shots=ws_front,...] [samples=128] [res=1920x1080]
"""
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import farm  # noqa: E402
import mats  # noqa: E402
import palm  # noqa: E402
import preview as PV  # noqa: E402
import preview_rural as PR  # noqa: E402
import props  # noqa: E402
import weather  # noqa: E402
from kit import MB, rng  # noqa: E402

OY = 40.0          # compound sits north of the highway; office front at y = OY


def main():
    PV.clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    R = rng(5)
    PR.highway(coll, -900.0, 900.0)
    PR.ground(coll, [])
    obs, lights, info = weather.site(coll)
    for o in obs:
        if o.parent is None:
            o.location.y += OY
    W, D = info["W"], info["D"]
    # access drive from the highway to the lot
    dr = MB("Drive")
    dr.box(-2.0, PR.LANE + PR.SH - 0.5, -0.06, 6.0, OY - 25.0, 0.0, "Asphalt")
    dr.box(-1.4, PR.LANE + PR.SH + 0.2, -0.75, 5.4, PR.LANE + PR.SH + 4.4, -0.06, "Gravel2")
    dr.build(coll)
    for lt in lights:
        p = lt[0]
        ld = bpy.data.lights.new("Lamp", "POINT")
        ld.energy = lt[1]
        ld.color = (1, 0.05, 0.03) if len(lt) > 2 and lt[2] == "WarnRed" else (1.0, 0.75, 0.48)
        lo = bpy.data.objects.new("Lamp", ld)
        lo.visible_camera = False
        lo.visible_transmission = False
        coll.objects.link(lo)
        lo.location = (p[0], p[1] + OY, p[2])
    # fields and a windbreak around the compound
    wheat = farm.wheat_tile(coll, "WheatSrc", R)
    corn = farm.corn_tile(coll, "CornSrc", R)
    T = farm.TILE
    farm.field(coll, wheat, -240.0, 14.0, 12, 14)
    farm.field(coll, corn, 110.0, 14.0, 10, 12)
    farm.field(coll, wheat, -200.0, -12.0 - 10 * T, 25, 10)
    bushes = [palm.bush(f"TreeSrc{i}", coll, seed=300 + i, rx=2.6 + 0.4 * i, ry=2.4 + 0.3 * i, rz=3.2 + 0.5 * (i % 2), n=3200, leaf=0.12)
              for i in range(3)]
    for o in bushes:
        o.hide_render = True
        o.hide_viewport = True
    for k in range(14):
        src = bushes[k % 3]
        ob = src.copy()
        ob.hide_render = False
        ob.hide_viewport = False
        coll.objects.link(ob)
        ob.location = (-30.0 + k * 7.0 + R.uniform(-1, 1), OY + D + 30.0 + R.uniform(-2, 2), R.uniform(2.0, 3.5))
        tr = MB(f"Trunk{k}")
        tr.tube([Vector((ob.location.x, ob.location.y, 0.0)), Vector((ob.location.x, ob.location.y, ob.location.z))], [0.25, 0.18],
                "PalmBark", 8)
        tr.build(coll)
    props.power_line(coll, [-600.0 + 45.0 * j for j in range(27)], 9.5, R)
    PV.hills(coll)
    PV.haze()
    PV.sky_and_sun()
    PV.render_setup()

    rx, ry, h, rd = info["radar"]
    ry += OY
    gx, gy = info["garden"]
    gy += OY
    oi = info["office"]
    ex = oi["entry_x"]
    cams = {
        "ws_front": PV.camera("CamWSFront", (-22.0, OY - 34.0, 1.7), (ex + 8.0, OY + 4.0, 7.0), 20),
        "ws_road": PV.camera("CamWSRoad", (-90.0, -1.8, 1.6), (rx - 10.0, ry, h * 0.6), 30),
        "ws_radar": PV.camera("CamWSRadar", (rx - 9.0, ry - 16.0, 1.6), (rx, ry, h + rd * 0.8), 18),
        "ws_garden": PV.camera("CamWSGarden", (gx + 7.0, gy - 7.5, 1.6), (gx - 2.0, gy + 0.5, 1.8), 18),
        "ws_aerial": PV.camera("CamWSAerial", (-60.0, OY - 80.0, 55.0), (W * 0.6, OY + D * 0.5, 4.0), 24),
    }
    for r in oi["rooms"]:
        ix0, iy0, ix1, iy1 = r["inner"]
        iy0, iy1 = iy0 + OY, iy1 + OY
        z = weather.FZ
        if r["kind"] == "ops":
            cams["ws_ops"] = PV.camera("CamWSOps", (ix1 - 0.6, iy0 + 0.6, z + 1.75), (ix0 + 0.5, (iy0 + iy1) / 2 + 0.6, z + 1.4), 16)
        elif r["name"] == "foyer":
            cams["ws_foyer"] = PV.camera("CamWSFoyer", ((ix0 + ix1) / 2 + 0.6, iy0 + 0.8, z + 1.6), ((ix0 + ix1) / 2, iy1, z + 1.8), 18)
        elif r["kind"] == "break":
            cams["ws_break"] = PV.camera("CamWSBreak", (ix1 - 0.4, iy0 + 0.4, z + 1.6), (ix0 + 1.0, iy1 - 0.5, z + 1.0), 16)
    print("cameras:", " ".join(sorted(cams)), flush=True)
    os.makedirs(os.path.join(PV.ROOT, "RawAssets", "City"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PV.ROOT, "RawAssets", "City", "preview_weather.blend"))
    sc = bpy.context.scene
    for s in PV.SHOTS:
        if s not in cams:
            continue
        sc.camera = cams[s]
        inside = s in ("ws_ops", "ws_foyer", "ws_break")
        sc.cycles.samples = PV.SAMPLES * (2 if inside else 1)
        sc.render.filepath = os.path.join(PV.OUT, f"{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)


if __name__ == "__main__":
    main()
