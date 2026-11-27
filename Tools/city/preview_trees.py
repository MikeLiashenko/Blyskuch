"""Tree species preview: a row of every species / seed on a lawn (Cycles, fast draft).

  blender -b --factory-startup -P Tools/city/preview_trees.py -- samples=40 res=1280x720
"""
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mats  # noqa: E402
import preview as PV  # noqa: E402
import trees  # noqa: E402
from kit import MB  # noqa: E402


def main():
    PV.clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    x = 0.0
    for sp in trees.SPECIES:
        for sd in (1, 2):
            obs, _l, info = trees.build(coll, sp, sd)
            for o in obs:
                o.location = (x, 0.0, 0.0)
            print("tree", sp, sd, "H %.1f leaves %d faces %d" % (info["H"], info["leaves"], len(obs[0].data.polygons)), flush=True)
            x += 11.0
    g = MB("Ground")
    g.box(-60, -60, -0.3, 160, 80, 0.0, "Lawn")
    g.build(coll)
    PV.sky_and_sun(sun_xy=(-0.5, -0.8), elev=30.0)
    PV.render_setup()
    cams = {"tr_row": PV.camera("CamRow", (x * 0.5 - 6, -88.0, 6.0), (x * 0.5 - 6, 0.0, 8.0), 30),
            "tr_close": PV.camera("CamClose", (5.0, -12.0, 1.7), (10.0, 0.0, 7.0), 20)}
    sc = bpy.context.scene
    for s, c in cams.items():
        sc.camera = c
        sc.render.filepath = os.path.join(PV.OUT, f"{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)


if __name__ == "__main__":
    main()
