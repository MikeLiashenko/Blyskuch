"""Hospital + high school preview on a palm boulevard (Cycles, golden hour).

  blender -b --factory-startup -P Tools/city/preview_campus.py -- [shots=hs_hosp,...] [samples=40] [res=1280x720]
"""
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import campus  # noqa: E402
import cars  # noqa: E402
import mats  # noqa: E402
import palm  # noqa: E402
import preview as PV  # noqa: E402
import preview_block as PB  # noqa: E402
import props  # noqa: E402
from kit import MB, rng  # noqa: E402

SET = 20.0
HX, SX = 0.0, 150.0


def main():
    PV.clear()
    mats.make_all()
    campus.make_mats()
    coll = bpy.context.scene.collection
    R = rng(53)
    hobs, hl, hi = campus.hospital(coll)
    sobs, sl, si = campus.school(coll)
    lamps = []
    for obs, lts, ox in ((hobs, hl, HX), (sobs, sl, SX)):
        for o in obs:
            if o.parent is None:
                o.location.x += ox
                o.location.y += SET
        lamps += [((p[0][0] + ox, p[0][1] + SET, p[0][2]),) + tuple(p[1:]) for p in lts]
    for lt in lamps:
        ld = bpy.data.lights.new("Lamp", "POINT")
        ld.energy = lt[1]
        ld.color = (1.0, 0.9, 0.78)
        lo = bpy.data.objects.new("Lamp", ld)
        lo.visible_camera = False
        lo.visible_transmission = False
        coll.objects.link(lo)
        lo.location = lt[0]
    x0, x1 = -120.0, SX + 260.0
    PB.street(coll, x0, x1)
    yS = -PB.SW * 2 - PB.RW
    g = MB("CampusGround")
    g.box(x0, 0.0, -0.05, x1, 260.0, 0.0, "Lawn")
    g.box(x0, yS - 60.0, -0.05, x1, yS, 0.0, "Lawn")
    ex0, ex1, ey0, ey1 = hi["er"]
    # hospital: ambulance drive, visitor lot
    g.box(HX + ex0 - 4.0, -0.01, -0.03, HX + ex1 + 4.0, SET + ey0, 0.012, "Asphalt")
    g.box(HX - 70.0, -0.01, -0.03, HX - 6.0, SET + 30.0, 0.012, "Asphalt")
    g.box(HX - 4.0, -0.01, -0.03, HX + hi["W"] * 0.4 + 8.0, SET - 6.0, 0.015, "Concrete")
    # school: bus loop, walkway, track access
    g.box(SX - 2.0, -0.01, -0.03, SX + 40.0, SET - 8.0, 0.012, "Asphalt")
    g.box(SX + si["ent"][0] - 2.0, -0.01, -0.03, SX + si["ent"][1] + 2.0, SET - 4.5, 0.02, "Concrete")
    g.tint((0.95, 0.95, 0.93))
    for row in range(3):
        for k in range(22):
            x = HX - 68.0 + k * 2.7
            y = 4.0 + row * 9.0
            g.box(x, y, 0.012, x + 0.1, y + 5.0, 0.017, "Paint")
    g.tint((1, 1, 1))
    g.build(coll)
    for row in range(3):
        cars.parking_row(coll, HX - 66.65, 6.5 + row * 9.0, 22, 2.7, R, rot=0.0 if row % 2 else 180.0, fill=0.7, prefix=f"HLot{row}")
    bushes = [palm.bush(f"BushSrc{i}", coll, seed=100 + i, rx=0.55 + 0.15 * i, ry=0.5 + 0.1 * i, rz=0.45 + 0.12 * (i % 2)) for i in range(4)]
    for o in bushes:
        o.hide_render = True
        o.hide_viewport = True
    sub = PV.suburb(coll, bushes)
    sub.location.y += 230.0
    sub2 = sub.copy()
    coll.objects.link(sub2)
    sub2.location.y = yS - 945.0
    k = 0
    for yy in (-PB.SW + 0.9, yS + PB.SW - 0.9):
        xx = x0 + 6.0
        while xx < x1 - 6.0:
            drive = (HX + ex0 - 4 < xx < HX + ex1 + 4) or (HX - 70 < xx < HX - 6) or (SX - 2 < xx < SX + 40)
            if not (drive and yy > -PB.SW):
                p = palm.fan(f"Palm{k}", coll, seed=60 + k, h=R.uniform(13.0, 19.0))
                p.location = (xx + R.uniform(-0.3, 0.3), yy, 0.14)
                k += 1
            xx += R.uniform(10.0, 13.0)
    for xx in range(int(x0) + 10, int(x1) - 10, 26):
        props.street_light(coll, xx, -PB.SW + 0.4, toward=-1.0)
        props.street_light(coll, xx + 13, yS + 0.4, toward=1.0)
    PV.hills(coll)
    PV.haze()
    PV.sky_and_sun()
    PV.render_setup()

    W, ZT = hi["W"], hi["ZT"]
    hx, hy, hz = hi["heli"]
    cx, _ = hi["lobby_desk"]
    sW = si["W"]
    gx0, gx1, gy0, gy1, GH = si["gym"]
    fx, fy, rr, st, tw = si["field"]
    by0 = si["bleach"]
    cams = {
        "hs_hosp": PV.camera("CamHsHosp", (HX + W * 0.25, yS + 1.5, 1.7), (HX + W * 0.5, SET, 11.0), 16),
        "hs_er": PV.camera("CamHsEr", (HX + ex1 + 9.0, SET - 22.0, 1.7), (HX + ex0 + 12.0, SET + 1.0, 3.0), 20),
        "hs_lobby": PV.camera("CamHsLobby", (HX + 3.0, SET + 1.5, 1.7), (HX + cx, SET + 12.0, 1.5), 16),
        "hs_erin": PV.camera("CamHsErIn", (HX + ex0 + 1.5, SET + ey0 + 1.2, 1.75), (HX + ex0 + 14.0, SET + ey1 - 4.0, 1.0), 16),
        "hs_heli": PV.camera("CamHsHeli", (HX + W + 30.0, SET - 40.0, ZT + 28.0), (HX + hx, SET + hy, ZT), 24),
        "sc_front": PV.camera("CamScFront", (SX + sW / 2 - 26.0, yS + PB.SW + 3.0, 1.7), (SX + sW / 2, SET, 5.0), 20),
        "sc_buses": PV.camera("CamScBuses", (SX + 32.0, SET - 26.0, 1.7), (SX + 12.0, SET - 14.0, 1.5), 20),
        "sc_class": PV.camera("CamScClass", (SX + 11.4, SET + 0.9, 1.7), (SX + 5.0, SET + 9.9, 1.3), 18),
        "sc_gym": PV.camera("CamScGym", (SX + gx0 + 5.0, SET + gy0 + 1.5, 1.7), (SX + (gx0 + gx1) / 2, SET + gy1 - 2.0, 3.5), 16),
        "sc_field": PV.camera("CamScField", (SX + fx - 12.0, SET + by0 + 7.0, 7.5), (SX + fx + 12.0, SET + fy, 0.0), 20),
        "sc_aerial": PV.camera("CamScAerial", (-60.0, yS - 120.0, 120.0), (140.0, SET + 40.0, 0.0), 24),
    }
    print("cameras:", " ".join(sorted(cams)), flush=True)
    os.makedirs(os.path.join(PV.ROOT, "RawAssets", "City"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PV.ROOT, "RawAssets", "City", "preview_campus.blend"))
    sc = bpy.context.scene
    for s in PV.SHOTS:
        if s not in cams:
            continue
        sc.camera = cams[s]
        inside = s in ("hs_lobby", "hs_erin", "sc_class", "sc_gym")
        sc.cycles.samples = PV.SAMPLES * (2 if inside else 1)
        sc.render.filepath = os.path.join(PV.OUT, f"{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)


if __name__ == "__main__":
    main()
