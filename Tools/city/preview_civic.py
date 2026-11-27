"""Civic preview: fire station and police station on a palm-lined boulevard (Cycles, golden hour).

  blender -b --factory-startup -P Tools/city/preview_civic.py -- [shots=cv_street,...] [samples=128] [res=1920x1080]
"""
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import civic  # noqa: E402
import mats  # noqa: E402
import palm  # noqa: E402
import preview as PV  # noqa: E402
import preview_block as PB  # noqa: E402
import props  # noqa: E402
from kit import MB, rng  # noqa: E402

SET = 18.5          # buildings stand behind a forecourt; facade line at y = SET


def main():
    PV.clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    R = rng(17)
    fobs, flts, fi = civic.fire_station(coll, 1, 7)
    pobs, plts, pi = civic.police_station(coll, 1)
    FX, PX = 0.0, fi["W"] + 18.0
    lamps = []
    for obs, lts, ox in ((fobs, flts, FX), (pobs, plts, PX)):
        for o in obs:
            if o.parent is None:
                o.location.x += ox
                o.location.y += SET
        lamps += [((p[0][0] + ox, p[0][1] + SET, p[0][2]),) + tuple(p[1:]) for p in lts]
    for lt in lamps:
        ld = bpy.data.lights.new("Lamp", "POINT")
        ld.energy = lt[1]
        ld.color = (1, 0.05, 0.03) if len(lt) > 2 and lt[2] == "WarnRed" else (1.0, 0.75, 0.48)
        lo = bpy.data.objects.new("Lamp", ld)
        lo.visible_camera = False
        lo.visible_transmission = False
        coll.objects.link(lo)
        lo.location = lt[0]
    x0, x1 = -90.0, PX + pi["W"] + 90.0
    PB.street(coll, x0, x1)
    yS = -PB.SW * 2 - PB.RW
    g = MB("CivGround")
    g.box(x0, 0.0, -0.05, x1, 60.0, 0.0, "Lawn")
    # driveways from the street to the aprons / lot
    g.box(FX - 1.0, -0.01, -0.03, FX + fi["W"] + 1.0, SET - 13.95, 0.012, "Concrete")
    g.box(PX - 12.0, -0.01, -0.03, PX + pi["W"] + 12.0, SET - 17.95, 0.012, "Asphalt")
    g.box(x0, yS - 60.0, -0.05, x1, yS, 0.0, "Lawn")
    g.build(coll)
    bushes = [palm.bush(f"BushSrc{i}", coll, seed=100 + i, rx=0.55 + 0.15 * i, ry=0.5 + 0.1 * i, rz=0.45 + 0.12 * (i % 2)) for i in range(4)]
    for o in bushes:
        o.hide_render = True
        o.hide_viewport = True
    sub = PV.suburb(coll, bushes)
    sub2 = sub.copy()
    coll.objects.link(sub2)
    sub2.location.y = yS - 945.0
    k = 0
    for yy in (-PB.SW + 0.9, yS + PB.SW - 0.9):
        xx = x0 + 6.0
        while xx < x1 - 6.0:
            if not (FX - 1 < xx < FX + fi["W"] + 1 and yy > -PB.SW) and not (PX - 12 < xx < PX + pi["W"] + 12 and yy > -PB.SW):
                p = palm.fan(f"Palm{k}", coll, seed=60 + k, h=R.uniform(13.0, 19.0))
                p.location = (xx + R.uniform(-0.3, 0.3), yy, 0.14)
                k += 1
            xx += R.uniform(10.0, 13.0)
    for xx in range(int(x0) + 10, int(x1) - 10, 26):
        props.street_light(coll, xx, -PB.SW + 0.4, toward=-1.0)
        props.street_light(coll, xx + 13, yS + 0.4, toward=1.0)
    # shrubs along the police frontage
    pm = MB("CivProps")
    for xx in range(int(PX) + 1, int(PX + pi["W"]), 3):
        if pi["entry"][0] - 2 < xx - PX < pi["entry"][1] + 2:
            continue
        ob = bushes[k % 4].copy()
        coll.objects.link(ob)
        ob.hide_render = False
        ob.hide_viewport = False
        ob.location = (xx, SET - 0.8, 0.3)
        k += 1
    pm.build(coll)
    PV.hills(coll)
    PV.haze()
    PV.sky_and_sun()
    PV.render_setup()

    W = fi["W"]
    ob_ = fi["bays"][fi["open_bay"]] + fi["bw"] / 2
    hx0, hy0, hx1, hy1, HT = fi["tower"]
    ex0, ex1 = pi["entry"]
    cams = {
        "cv_street": PV.camera("CamCvStreet", (-40.0, -PB.SW - 2.5, 1.7), (40.0, SET + 4.0, 7.0), 20),
        "cv_fire": PV.camera("CamCvFire", (FX + W * 0.45, yS + 1.5, 1.7), (FX + W * 0.5, SET, 6.5), 20),
        "cv_bay": PV.camera("CamCvBay", (FX + ob_ + 1.5, SET - 9.0, 1.6), (FX + ob_ - 0.5, SET + 6.0, 2.2), 20),
        "cv_tower": PV.camera("CamCvTower", (FX + W + 6.0, SET - 6.0, 1.6), (FX + (hx0 + hx1) / 2, SET + hy0, HT), 16),
        "cv_inbay": PV.camera("CamCvInBay", (FX + 15.3, SET + 1.0, 1.7), (FX + 2.0, SET + 12.0, 1.6), 16),
        "cv_police": PV.camera("CamCvPolice", (PX + pi["W"] * 0.75, yS + 1.5, 1.7), (PX + pi["W"] * 0.5, SET, 5.5), 20),
        "cv_plobby": PV.camera("CamCvPLobby", (PX + 1.0, SET + 0.9, 1.75), (PX + (ex0 + ex1) / 2, SET + 7.5, 1.6), 16),
        "cv_aerial": PV.camera("CamCvAerial", (-60.0, yS - 70.0, 60.0), (PX * 0.6, SET + 8.0, 2.0), 24),
    }
    print("cameras:", " ".join(sorted(cams)), flush=True)
    os.makedirs(os.path.join(PV.ROOT, "RawAssets", "City"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PV.ROOT, "RawAssets", "City", "preview_civic.blend"))
    sc = bpy.context.scene
    for s in PV.SHOTS:
        if s not in cams:
            continue
        sc.camera = cams[s]
        inside = s in ("cv_inbay", "cv_plobby")
        sc.cycles.samples = PV.SAMPLES * (2 if inside else 1)
        sc.render.filepath = os.path.join(PV.OUT, f"{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)


if __name__ == "__main__":
    main()
