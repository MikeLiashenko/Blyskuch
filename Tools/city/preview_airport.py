"""Airport preview: terminal, gates with airliners, tower, hangar, runway (Cycles, golden hour).

  blender -b --factory-startup -P Tools/city/preview_airport.py -- [shots=ap_apron,...] [samples=128] [res=1920x1080]
"""
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import airport as AP  # noqa: E402
import cars  # noqa: E402
import mats  # noqa: E402
import palm  # noqa: E402
import preview as PV  # noqa: E402
import props  # noqa: E402
from kit import MB, rng  # noqa: E402


def main():
    PV.clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    R = rng(31)
    obs, lights, info = AP.build(coll, 1)
    TW, TD = info["TW"], info["TD"]
    # landside: sidewalk, curb road, parking lot, dry grass beyond
    g = MB("Landside")
    g.box(-700.0, TD, -0.1, 1100.0, TD + 9.0, 0.15, "Concrete")
    g.box(-60.0, TD + 9.0, -0.1, TW + 60.0, TD + 30.0, 0.0, "Asphalt")
    g.box(-60.0, TD + 30.0, -0.1, TW + 60.0, TD + 34.0, 0.15, "Concrete")
    g.box(-60.0, TD + 34.0, -0.1, TW + 60.0, TD + 110.0, 0.0, "Asphalt")
    g.box(-700.0, TD + 9.0, -0.12, -60.0, 600.0, -0.02, "HillDry")
    g.box(TW + 60.0, TD + 9.0, -0.12, 1100.0, 600.0, -0.02, "HillDry")
    g.box(-60.0, TD + 110.0, -0.12, TW + 60.0, 600.0, -0.02, "HillDry")
    g.box(-700.0, 0.0, -0.1, 0.0, TD, 0.0, "Concrete")
    g.box(TW, 0.0, -0.1, 1100.0, TD, 0.0, "Concrete")
    g.tint((0.95, 0.95, 0.93))
    for x in range(-50, int(TW) + 50, 6):
        g.box(x, TD + 19.4, 0.0, x + 3.0, TD + 19.6, 0.006, "Paint")
    for row in range(4):
        yr = TD + 40.0 + row * 17.0
        for k in range(int((TW + 100.0) / 2.7)):
            x = -50.0 + k * 2.7
            g.box(x, yr, 0.0, x + 0.1, yr + 5.2, 0.006, "Paint")
            g.box(x, yr + 6.6, 0.0, x + 0.1, yr + 11.8, 0.006, "Paint")
    g.tint((1, 1, 1))
    g.build(coll)
    for row in range(4):
        yr = TD + 40.0 + row * 17.0
        for side, (yy, rot) in enumerate(((yr + 2.6, 0.0), (yr + 9.2, 180.0))):
            cars.parking_row(coll, -48.65, yy, int((TW + 96.0) / 2.7), 2.7, R, rot=rot, fill=0.72, prefix=f"Lot{row}{side}")
    # curbside traffic: taxis, shuttles, drop-offs
    for k in range(9):
        x = 4.0 + k * 16.0 + R.uniform(-2, 2)
        lv = "taxi" if k % 3 == 0 else None
        c = cars.car(coll, f"Curb{k}", "sedan" if lv else R.choice(["suv", "van", "sedan"]), None, R, livery=lv)
        c.location = (x, TD + 11.5, 0.0)
        c.rotation_euler.z = -1.5708
    for k in range(6):
        c = cars.random_car(coll, f"Road{k}", R)
        c.location = (-20.0 + k * 31.0, TD + (18.0 if k % 2 else 23.5), 0.0)
        c.rotation_euler.z = -1.5708 if k % 2 else 1.5708
    k = 0
    for x in range(-40, int(TW) + 40, 12):
        p = palm.fan(f"CurbPalm{k}", coll, seed=200 + k, h=R.uniform(12.0, 17.0))
        p.location = (x + 6.0, TD + 32.0, 0.15)
        k += 1
    for x in range(-40, int(TW) + 40, 30):
        props.street_light(coll, x, TD + 31.0, toward=-1.0)
    for lt in lights:
        ld = bpy.data.lights.new("Lamp", "POINT")
        ld.energy = lt[1]
        ld.color = (1, 0.05, 0.03) if len(lt) > 2 and lt[2] == "WarnRed" else (1.0, 0.88, 0.72)
        lo = bpy.data.objects.new("Lamp", ld)
        lo.visible_camera = False
        lo.visible_transmission = False
        coll.objects.link(lo)
        lo.location = lt[0]
    PV.hills(coll)
    PV.haze(density=0.00025)
    PV.sky_and_sun(sun_xy=(0.55, -0.83), elev=12.0)
    PV.render_setup()

    G = info["gates"]
    YP = info["yp"]
    tx, ty, th = info["tower"]
    hx, hy, hw, hd = info["hangar"]
    rx, ryy = info["runway"]
    cams = {
        "ap_apron": PV.camera("CamApApron", (G[1] + 30.0, -48.0, 1.7), (G[1] - 6.0, -10.0, 5.0), 20),
        "ap_plane": PV.camera("CamApPlane", (G[0] + 17.0, YP - 13.0, 1.5), (G[0], YP + 2.0, 3.5), 18),
        "ap_tower": PV.camera("CamApTower", (tx - 22.0, -52.0, 1.7), (tx, ty, th * 0.85), 20),
        "ap_runway": PV.camera("CamApRunway", (rx - 70.0, ryy - 45.0, 1.6), (rx, ryy, 4.5), 35),
        "ap_aerial": PV.camera("CamApAerial", (-170.0, -340.0, 170.0), (185.0, -55.0, 0.0), 24),
        "ap_curb": PV.camera("CamApCurb", (-14.0, TD + 13.0, 1.7), (60.0, TD - 2.0, 8.0), 20),
        "ap_checkin": PV.camera("CamApCheckin", (6.0, TD - 4.0, 1.7), (72.0, 22.0, 4.0), 16),
        "ap_boards": PV.camera("CamApBoards", (50.0, TD - 6.0, 1.7), (50.0, 15.0, 8.8), 20),
        "ap_gate": PV.camera("CamApGate", (G[1] + 12.0, 11.0, 1.7), (G[1] - 6.0, -20.0, 3.5), 18),
        "ap_hangar": PV.camera("CamApHangar", (hx + hw / 2 + 8.0, hy - 42.0, 1.7), (hx + hw / 2, hy + 20.0, 7.0), 20),
    }
    print("cameras:", " ".join(sorted(cams)), flush=True)
    os.makedirs(os.path.join(PV.ROOT, "RawAssets", "City"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PV.ROOT, "RawAssets", "City", "preview_airport.blend"))
    sc = bpy.context.scene
    for s in PV.SHOTS:
        if s not in cams:
            continue
        sc.camera = cams[s]
        inside = s in ("ap_checkin", "ap_boards", "ap_gate")
        sc.cycles.samples = PV.SAMPLES * (2 if inside else 1)
        sc.render.filepath = os.path.join(PV.OUT, f"{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)


if __name__ == "__main__":
    main()
