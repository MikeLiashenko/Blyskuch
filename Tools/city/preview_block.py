"""Commercial street preview: mixed-use blocks on both sides of a street (Cycles, golden hour).

  blender -b --factory-startup -P Tools/city/preview_block.py -- [shots=street,front,...] [samples=128] [res=1920x1080]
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
import props  # noqa: E402
from kit import MB, rng  # noqa: E402

NORTH = [("mission", 1, ("market", "cafe")), ("modern", 2, ("laundry", "market")), ("mission", 3, None), ("modern", 4, None)]
SOUTH = [("modern", 5, None), ("mission", 6, None), ("modern", 7, None), ("mission", 8, None)]
SW = 4.5     # sidewalk width
RW = 14.0    # roadway width


def place_block(b, xoff, yoff, flip):
    """flip: rotate 180 degrees (south side of the street, facing +y)."""
    for o in b["obs"]:
        if o.parent is not None:
            continue
        if flip:
            o.location.x, o.location.y = xoff - o.location.x, yoff - o.location.y
            o.rotation_euler.z += math.pi
        else:
            o.location.x += xoff
            o.location.y += yoff
    out = []
    for lt in b["lights"]:
        p = lt[0]
        q = (xoff - p[0], yoff - p[1], p[2]) if flip else (xoff + p[0], yoff + p[1], p[2])
        out.append((q,) + tuple(lt[1:]))
    return out


def world(b, lx, ly, z):
    if b["flip"]:
        return (b["x"] - lx, b["y"] - ly, z)
    return (b["x"] + lx, b["y"] + ly, z)


def street(coll, x0, x1):
    mb = MB("Street")
    yn, ys = -SW, -SW - RW            # curb lines
    mb.box(x0, ys, -0.05, x1, yn, 0.0, "Asphalt")
    for yy, sgn in ((yn, 1), (ys, -1)):
        x = x0
        while x < x1:
            a, b = (yy, yy + 0.2) if sgn > 0 else (yy - 0.2, yy)
            mb.box(x + 0.005, a, 0.0, x + 1.495, b, 0.15, "Concrete")
            x += 1.5
        # sidewalk slabs
        a, b = (yy + 0.2, 0.0) if sgn > 0 else (ys - SW, yy - 0.2)
        x = x0
        while x < x1:
            mb.box(x + 0.006, a, 0.0, x + 1.494, b, 0.14, "Concrete")
            x += 1.5
    mb.tint((0.95, 0.95, 0.92))
    for x in range(int(x0), int(x1), 6):
        mb.box(x, -SW - RW / 2 - 0.06, 0.0, x + 3.0, -SW - RW / 2 + 0.06, 0.004, "TrimWhite")
    for yy in (yn - 2.4, ys + 2.4):
        x = x0
        while x < x1:
            mb.box(x, yy - 0.05, 0.0, x + 0.1, yy + 0.05, 0.004, "TrimWhite")
            x += 6.0
    mb.tint((1, 1, 1))
    mb.build(coll, bevel=0.008)
    g = MB("Ground")
    g.box(-3000, -3000, -0.4, 3000, 1300, -0.06, "Dirt")
    g.build(coll)


def main():
    PV.clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    blocks = []
    x = 0.0
    for st, seed, sh in NORTH:
        obs, lights, info = block.build(coll, st, seed, shops=sh)
        blocks.append(dict(obs=obs, lights=lights, info=info, x=x, y=0.0, flip=False, style=st))
        x += info["W"] + 0.12
        print("built", st, seed, info["W"], info["floors"], flush=True)
    xn = x
    x = -6.0
    yS = -SW * 2 - RW
    for st, seed, sh in SOUTH:
        obs, lights, info = block.build(coll, st, seed, shops=sh)
        x += info["W"] + 0.12
        blocks.append(dict(obs=obs, lights=lights, info=info, x=x, y=yS, flip=True, style=st))
        print("built", st, seed, info["W"], info["floors"], flush=True)
    lamps = []
    for b in blocks:
        lamps += place_block(b, b["x"], b["y"], b["flip"])
    neon_col = {"NeonRed": (1, 0.1, 0.08), "NeonPink": (1, 0.2, 0.6), "NeonBlue": (0.2, 0.5, 1), "NeonGreen": (0.3, 1, 0.4),
                "NeonYellow": (1, 0.75, 0.2), "WarnRed": (1, 0.05, 0.03)}
    for lt in lamps:
        p, wts = lt[0], lt[1]
        col = neon_col.get(lt[2], (1.0, 0.72, 0.42)) if len(lt) > 2 and lt[2] else (1.0, 0.72, 0.42)
        ld = bpy.data.lights.new("Lamp", "POINT")
        ld.energy = wts
        ld.color = col
        lo = bpy.data.objects.new("Lamp", ld)
        lo.visible_camera = False
        lo.visible_transmission = False
        coll.objects.link(lo)
        lo.location = p
    x0, x1 = -40.0, max(xn, x) + 40.0
    street(coll, x0, x1)
    PV.hills(coll)
    PV.haze()
    R = rng(5)
    bushes = [palm.bush(f"BushSrc{i}", coll, seed=100 + i, rx=0.55 + 0.15 * i, ry=0.5 + 0.1 * i, rz=0.45 + 0.12 * (i % 2)) for i in range(4)]
    for o in bushes:
        o.hide_render = True
        o.hide_viewport = True
    PV.suburb(coll, bushes)
    # palms in tree wells, street lights, props
    pm = MB("StreetProps")
    k = 0
    for yy in (-SW + 0.9, -SW - RW - 0.9):
        xx = 3.0
        while xx < max(xn, x) - 2:
            pm.box(xx - 0.6, yy - 0.6, 0.0, xx + 0.6, yy + 0.6, 0.145, "Soil")
            p = palm.fan(f"Palm{k}", coll, seed=80 + k, h=R.uniform(13.0, 19.0))
            p.location = (xx + R.uniform(-0.2, 0.2), yy, 0.14)
            k += 1
            xx += R.uniform(11.0, 14.0)
    for xx in range(-10, int(max(xn, x)) + 10, 26):
        props.street_light(coll, xx + 6.0, -SW + 0.4, toward=-1.0)
        props.street_light(coll, xx + 19.0, -SW - RW - 0.4, toward=1.0)
        props.hydrant(pm, xx + 9.0, -SW + 0.55)
    for xx in range(0, int(max(xn, x)), 3):
        if R.random() < 0.15:
            props.trash_bin(pm, xx + 0.5, -SW + 0.6, R.choice(((0.1, 0.25, 0.12), (0.08, 0.08, 0.09))), rot=0.0)
    pm.build(coll, bevel=0.005)
    props.power_line(coll, [-30.0 + 33.0 * j for j in range(int((x1 + 30) / 33) + 1)], -SW - RW - 1.2, R)
    PV.sky_and_sun()
    PV.render_setup()
    b0 = blocks[0]
    i0 = b0["info"]
    cams = {
        "street": PV.camera("CamStreet", (-6.0, -6.2, 1.7), (38.0, -3.0, 7.5), 22),
        "front": PV.camera("CamFront", (b0["x"] + i0["W"] * 0.5 + 4.0, -15.5, 1.7), (b0["x"] + i0["W"] * 0.5, 0.0, 6.5), 20),
        "high": PV.camera("CamHigh", (-18.0, -30.0, 24.0), (30.0, 0.0, 6.0), 24),
        "roof": PV.camera("CamRoof", (b0["x"] - 4.0, -8.0, i0["ZE"] + 9.0), (b0["x"] + i0["W"] * 0.6, i0["D"] * 0.6, i0["ZE"]), 22),
        "rev": PV.camera("CamRev", (max(xn, x) + 4.0, -SW - RW + 2.0, 1.7), (max(xn, x) - 40.0, -SW - 2.0, 8.0), 22),
    }
    # interiors of the first two north blocks
    for bi, b in enumerate(blocks[:2]):
        for r in b["info"]["rooms"]:
            ix0, iy0, ix1, iy1 = r["inner"]
            zf = r["zf"]
            if r["kind"] == "shop":
                tag = f"{r['name']}{bi}"
                cams[tag] = PV.camera("Cam_" + tag, world(b, ix0 + 0.5, iy0 + 0.5, zf + 1.75), world(b, ix1 - 1.0, iy1 - 1.2, zf + 0.9), 16)
            elif r["kind"] == "living" and r["lvl"] == 2 and f"apt{bi}" not in cams and iy0 < 1.0:
                def near_door(cx, cy):
                    for o in r["ops"]:
                        side, a, b2, kind = o[0], o[1], o[2], o[5]
                        if kind not in ("door", "open"):
                            continue
                        if side in ("W", "E") and abs(cx - (ix0 if side == "W" else ix1)) < 1.0 and a - 1.0 < cy < b2 + 1.0:
                            return True
                        if side in ("N", "S") and kind == "door" and abs(cy - (iy0 if side == "S" else iy1)) < 1.0 and a - 1.0 < cx < b2 + 1.0:
                            return True
                    return False
                cx, tx = next(((cx, tx) for cx, tx in ((ix1 - 0.4, ix0 + 0.4), (ix0 + 0.4, ix1 - 0.4)) if not near_door(cx, iy1 - 0.4)),
                              (ix1 - 0.4, ix0 + 0.4))
                cams[f"apt{bi}"] = PV.camera(f"Cam_apt{bi}", world(b, cx, iy1 - 0.4, zf + 1.5),
                                             world(b, tx, iy0 + 0.2, zf + 1.0), 16)
            elif r["name"] == "corridor" and r["lvl"] == 1 and f"cor{bi}" not in cams:
                cams[f"cor{bi}"] = PV.camera(f"Cam_cor{bi}", world(b, ix0 + 0.4, (iy0 + iy1) / 2, zf + 1.6),
                                             world(b, ix1, (iy0 + iy1) / 2, zf + 1.3), 18)
            elif r["name"] == "stair" and r["lvl"] == 1 and f"stair{bi}" not in cams:
                cams[f"stair{bi}"] = PV.camera(f"Cam_stair{bi}", world(b, (ix0 + ix1) / 2, iy0 + 0.2, zf + 1.7),
                                               world(b, (ix0 + ix1) / 2, iy1, zf - 1.0), 14)
    print("cameras:", " ".join(sorted(cams)), flush=True)
    os.makedirs(os.path.join(PV.ROOT, "RawAssets", "City"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PV.ROOT, "RawAssets", "City", "preview_block.blend"))
    sc = bpy.context.scene
    for s in PV.SHOTS:
        if s not in cams:
            continue
        sc.camera = cams[s]
        inside = s not in ("street", "front", "high", "rev", "roof")
        sc.cycles.samples = PV.SAMPLES * (2 if inside else 1)
        sc.render.filepath = os.path.join(PV.OUT, f"block_{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)


if __name__ == "__main__":
    main()
