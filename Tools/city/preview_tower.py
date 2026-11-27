"""Downtown preview: glass towers and a mid-rise around a palm-lined avenue (Cycles, golden hour).

  blender -b --factory-startup -P Tools/city/preview_tower.py -- [shots=dt_street,...] [samples=128] [res=1920x1080]
"""
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import block  # noqa: E402
import mats  # noqa: E402
import palm  # noqa: E402
import preview as PV  # noqa: E402
import preview_block as PB  # noqa: E402
import props  # noqa: E402
import tower  # noqa: E402
from kit import MB, rng  # noqa: E402

# (kind, style, seed, gap after)
NORTH = [("tower", "curtain", 1, 12.0, 56), ("tower", "frame", 2, 9.0, None), ("tower", "ribbon", 3, 10.0, None), ("tower", "curtain", 4, 0.0, 44)]
SOUTH = [("tower", "curtain", 5, 10.0, None), ("block", "modern", 9, 8.0, None), ("tower", "frame", 6, 11.0, 38), ("tower", "curtain", 7, 0.0, None)]


def build_one(coll, kind, style, seed, floors=None):
    if kind == "tower":
        return tower.build(coll, style, seed, floors=floors)
    obs, lights, info = block.build(coll, style, seed)
    return obs, lights, info


def plaza(pm, coll, x0, x1, R, k0):
    """Paved plaza between buildings with palms in raised planters and benches."""
    pm.box(x0, 0.0, 0.0, x1, 30.0, 0.15, "Pavers")
    k = k0
    for i in range(max(1, int((x1 - x0) / 5.5))):
        x = x0 + 2.8 + i * 5.5
        if x > x1 - 2.0:
            break
        for y in (4.0, 13.0, 22.0):
            pm.box(x - 1.1, y - 1.1, 0.15, x + 1.1, y + 1.1, 0.6, "Limestone")
            pm.box(x - 1.0, y - 1.0, 0.6, x + 1.0, y + 1.0, 0.62, "Soil")
            p = palm.queen(f"PPalm{k}", coll, seed=200 + k, h=R.uniform(7.0, 10.0)) if R.random() < 0.5 else \
                palm.fan(f"PPalm{k}", coll, seed=200 + k, h=R.uniform(11.0, 16.0))
            p.location = (x, y, 0.62)
            k += 1
            pm.box(x - 1.1, y + 1.4, 0.15, x + 1.1, y + 1.85, 0.6, "WoodMid")
    return k


def main():
    PV.clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    R = rng(11)
    items = []
    x = 0.0
    plazas = []
    for kind, st, seed, gap, fl in NORTH:
        obs, lights, info = build_one(coll, kind, st, seed, fl)
        items.append(dict(obs=obs, lights=lights, info=info, x=x, y=0.0, flip=False, kind=kind))
        print("built", kind, st, seed, info["W"], info.get("floors"), flush=True)
        if gap > 0:
            plazas.append((x + info["W"] + 0.3, x + info["W"] + gap - 0.3))
        x += info["W"] + gap
    xn = x
    x = -8.0
    yS = -PB.SW * 2 - PB.RW
    for kind, st, seed, gap, fl in SOUTH:
        obs, lights, info = build_one(coll, kind, st, seed, fl)
        x += info["W"]
        items.append(dict(obs=obs, lights=lights, info=info, x=x, y=yS, flip=True, kind=kind))
        print("built", kind, st, seed, info["W"], info.get("floors"), flush=True)
        x += gap
    xs = x
    lamps = []
    for b in items:
        lamps += PB.place_block(b, b["x"], b["y"], b["flip"])
    cols = {"WarnRed": (1, 0.05, 0.03), "NeonRed": (1, 0.1, 0.08), "NeonPink": (1, 0.2, 0.6), "NeonBlue": (0.2, 0.5, 1),
            "NeonGreen": (0.3, 1, 0.4), "NeonYellow": (1, 0.75, 0.2)}
    for lt in lamps:
        ld = bpy.data.lights.new("Lamp", "POINT")
        ld.energy = lt[1]
        ld.color = cols.get(lt[2], (1.0, 0.72, 0.42)) if len(lt) > 2 and lt[2] else (1.0, 0.72, 0.42)
        lo = bpy.data.objects.new("Lamp", ld)
        lo.visible_camera = False
        lo.visible_transmission = False
        coll.objects.link(lo)
        lo.location = lt[0]
    x1 = max(xn, xs) + 60.0
    PB.street(coll, -60.0, x1)
    gp = MB("CityPad")      # paved downtown ground under and behind the buildings
    gp.box(-80.0, 0.0, -0.05, x1 + 20.0, 70.0, -0.02, "Concrete")
    gp.box(-80.0, yS - 70.0, -0.05, x1 + 20.0, yS, -0.02, "Concrete")
    gp.build(coll)
    # background city: rows of simpler mid/high-rises behind both frontages
    xc = max(xn, xs) * 0.5
    fk = 0
    for ys0, sgn in ((48.0, 1), (yS - 48.0, -1)):
        for row in range(4):
            yy = ys0 + sgn * row * 52.0
            xx = -70.0
            while xx < x1 - 20:
                w, d = R.uniform(22, 40), R.uniform(22, 36)
                dist = math.hypot((xx - xc) / 1.6, yy) / 150.0
                fl = max(4, int(R.uniform(8, 38) * max(0.25, 1.1 - dist)))
                y0 = yy if sgn > 0 else yy - d
                if R.random() < 0.85:
                    tower.filler(coll, xx, y0, w, d, fl, R.choice(tower.STYLES), R, name=f"Fill{fk}")
                    fk += 1
                xx += w + R.uniform(14, 22)
    PV.hills(coll)
    PV.haze()
    bushes = [palm.bush(f"BushSrc{i}", coll, seed=100 + i, rx=0.55 + 0.15 * i, ry=0.5 + 0.1 * i, rz=0.45 + 0.12 * (i % 2)) for i in range(4)]
    for o in bushes:
        o.hide_render = True
        o.hide_viewport = True
    sub = PV.suburb(coll, bushes)
    sub2 = sub.copy()                 # mirror neighbourhood on the south side of downtown
    coll.objects.link(sub2)
    sub2.location.y = yS - 945.0
    pm = MB("DTProps")
    k = 0
    for a, b in plazas:
        k = plaza(pm, coll, a, b, R, k)
    for yy in (-PB.SW + 0.9, -PB.SW - PB.RW - 0.9):
        xx = 4.0
        while xx < max(xn, xs) - 2:
            pm.box(xx - 0.6, yy - 0.6, 0.0, xx + 0.6, yy + 0.6, 0.145, "Soil")
            p = palm.fan(f"Palm{k}", coll, seed=80 + k, h=R.uniform(15.0, 21.0))
            p.location = (xx + R.uniform(-0.2, 0.2), yy, 0.14)
            k += 1
            xx += R.uniform(9.0, 12.0)
    for xx in range(-20, int(max(xn, xs)) + 20, 24):
        props.street_light(coll, xx + 6.0, -PB.SW + 0.4, toward=-1.0)
        props.street_light(coll, xx + 18.0, -PB.SW - PB.RW - 0.4, toward=1.0)
        props.hydrant(pm, xx + 9.0, -PB.SW + 0.55)
    pm.build(coll, bevel=0.004)
    PV.sky_and_sun()
    PV.render_setup()

    t0 = items[0]
    i0 = t0["info"]
    W0, D0 = i0["W"], i0["D"]
    cams = {
        "dt_street": PV.camera("CamDTStreet", (-14.0, -PB.SW - 2.0, 1.7), (60.0, -6.0, 32.0), 16),
        "dt_up": PV.camera("CamDTUp", (W0 * 0.5 + 6.0, -PB.SW - 1.0, 1.6), (W0 * 0.45, 2.0, 70.0), 14),
        "dt_aerial": PV.camera("CamDTAerial", (-90.0, -170.0, 150.0), (75.0, 5.0, 60.0), 24),
        "dt_rev": PV.camera("CamDTRev", (max(xn, xs) + 10.0, -PB.SW - PB.RW + 1.5, 1.7), (max(xn, xs) - 60.0, -6.0, 30.0), 16),
    }
    # interiors of the first tower
    lx0, ly0, lx1, ly1 = i0["lobby"]
    core = i0["core"]
    cams["dt_lobby"] = PV.camera("CamDTLobby", (lx0 + 1.2, ly0 + 1.2, 1.65), (i0["entry_x"] + 2.0, core[1] - 2.0, 2.2), 16)
    opens = [f for f in i0["floors_info"] if f["variant"] == "open" and 4 < f["lvl"] < i0["floors"] - 3]
    if opens:
        f = opens[0]
        rx0, ry0, rx1, ry1 = f["rect"]
        z = f["zf"]
        cams["dt_office"] = PV.camera("CamDTOffice", (rx0 + 1.0, ry0 + 1.0, z + 1.6), (rx1 - 3.0, core[1] - 1.0, z + 1.1), 16)
        cams["dt_view"] = PV.camera("CamDTView", (rx1 - 3.0, ry0 + 1.1, z + 1.6), (rx1 + 60.0, ry0 - 90.0, z - 10.0), 18)
    zt = i0["ZE"]
    t3 = items[len(NORTH) - 1]
    i3 = t3["info"]
    m = i0["masses"][-1][0]
    if i0["heli"]:
        hx, hy, hz, hp = i0["heli"]
        cams["dt_heli"] = PV.camera("CamDTHeli", (hx + 30.0, hy - 42.0, zt + hz + 16.0),
                                    (hx - 2.0, hy + 4.0, zt - 6.0), 24)
    else:
        cams["dt_heli"] = PV.camera("CamDTHeli", (m[0] + 1.5, m[1] + 1.5, zt + 3.2), (m[2] + 60.0, m[3] - 40.0, zt - 25.0), 18)
    print("cameras:", " ".join(sorted(cams)), flush=True)
    os.makedirs(os.path.join(PV.ROOT, "RawAssets", "City"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PV.ROOT, "RawAssets", "City", "preview_tower.blend"))
    sc = bpy.context.scene
    for s in PV.SHOTS:
        if s not in cams:
            continue
        sc.camera = cams[s]
        inside = s in ("dt_lobby", "dt_office")
        sc.cycles.samples = PV.SAMPLES * (2 if inside else 1)
        sc.render.filepath = os.path.join(PV.OUT, f"{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)


if __name__ == "__main__":
    main()
