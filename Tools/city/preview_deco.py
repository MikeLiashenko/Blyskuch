"""Ocean Drive preview: a row of art deco hotels facing a palm park, promenade, beach and the ocean (Cycles).
Morning sun from the ocean side; night shots switch to blue hour with the neon on.

  blender -b --factory-startup -P Tools/city/preview_deco.py -- [shots=od_street,...] [samples=128] [res=1920x1080]
"""
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import deco  # noqa: E402
import mats  # noqa: E402
import palm  # noqa: E402
import pier  # noqa: E402
import preview as PV  # noqa: E402
import preview_block as PB  # noqa: E402
import props  # noqa: E402
import tower  # noqa: E402
from kit import MB, rng  # noqa: E402

SEEDS = [3, 1, 6, 2, 8, 5, 4]
HERO = 1
SETBACK = 2.0          # facade line behind the back of the sidewalk
NIGHT = ("od_night", "od_nightfin")


def lifeguard(coll, name, x, y, col, rot=0.0):
    """Lifeguard stand: hut on stilts, wrap deck, ramp down to the sand, flag."""
    mb = MB(name)
    z = 2.0
    for dx in (-1.3, 1.3):
        for dy in (-1.3, 1.3):
            mb.box(dx - 0.08, dy - 0.08, -0.4, dx + 0.08, dy + 0.08, z, "WoodMid")
    mb.box(-1.6, -1.6, z, 1.6, 1.6, z + 0.12, "WoodMid")
    for (x0, y0, x1, y1) in ((-1.6, -1.6, 1.6, -1.55), (-1.6, 1.55, 1.6, 1.6), (-1.6, -1.6, -1.55, 1.6), (1.55, -1.6, 1.6, 1.6)):
        mb.box(x0, y0, z + 0.95, x1, y1, z + 1.02, "TrimWhite")
    for k in range(9):
        t = -1.55 + k * 3.1 / 8
        for (px, py) in ((t, -1.57), (t, 1.57), (-1.57, t), (1.57, t)):
            mb.box(px - 0.03, py - 0.03, z + 0.12, px + 0.03, py + 0.03, z + 0.95, "TrimWhite")
    # hut: horizontal stripes in the accent colour
    h = 2.2
    for k in range(5):
        mb.tint(col if k % 2 == 0 else (0.97, 0.96, 0.92))
        mb.box(-1.1, -1.1, z + 0.12 + k * h / 5, 1.1, 1.1, z + 0.12 + (k + 1) * h / 5, "Paint")
    mb.tint((1, 1, 1))
    mb.box(-0.9, -1.12, z + 1.1, 0.9, -1.1, z + 1.9, "Glass")
    mb.box(-1.12, -0.7, z + 1.1, -1.1, 0.7, z + 1.9, "Glass")
    mb.box(1.1, -0.7, z + 1.1, 1.12, 0.7, z + 1.9, "Glass")
    mb.box(-0.4, 1.1, z + 0.12, 0.4, 1.13, z + 2.0, "WoodDark")
    mb.tint(col)
    zr = z + 0.12 + h
    mb.face([(-1.4, -1.5, zr), (1.4, -1.5, zr), (1.4, 1.4, zr + 0.5), (-1.4, 1.4, zr + 0.5)], "Paint")
    mb.face([(-1.4, -1.5, zr - 0.1), (-1.4, 1.4, zr + 0.4), (1.4, 1.4, zr + 0.4), (1.4, -1.5, zr - 0.1)], "Paint")
    mb.tint((1, 1, 1))
    # ramp from the deck to the sand behind
    L = 6.0
    for s in (-0.55, 0.55):
        mb.face([(s, 1.6, z + 0.1), (s, 1.6 + L, -0.1), (s + 0.04 * (1 if s > 0 else -1), 1.6 + L, -0.1),
                 (s + 0.04 * (1 if s > 0 else -1), 1.6, z + 0.1)], "WoodMid")
    for k in range(int(L / 0.18)):
        t = k / (L / 0.18)
        yy, zz = 1.6 + L * t, z + 0.12 - (z + 0.2) * t
        mb.box(-0.55, yy, zz - 0.04, 0.55, yy + 0.14, zz, "WoodMid")
    mb.cyl(1.0, -0.9, 0.025, zr, zr + 2.4, "Chrome", 6)
    mb.tint((0.9, 0.15, 0.1))
    mb.box(1.02, -0.9, zr + 1.8, 1.04, -0.2, zr + 2.3, "Canvas")
    mb.tint((1, 1, 1))
    ob = mb.build(coll, bevel=0.006)
    ob.location = (x, y, 0.0)
    ob.rotation_euler.z = math.radians(rot)
    return ob


def lounger(mb, x, y, a, col):
    ca, sa = math.cos(a), math.sin(a)

    def P(u, v, z):
        return (x + u * ca - v * sa, y + u * sa + v * ca, z)

    mb.tint(col)
    mb.face([P(-0.33, -0.95, 0.3), P(0.33, -0.95, 0.3), P(0.33, 0.35, 0.3), P(-0.33, 0.35, 0.3)], "Canvas")
    mb.face([P(-0.33, 0.35, 0.3), P(0.33, 0.35, 0.3), P(0.33, 0.95, 0.85), P(-0.33, 0.95, 0.85)], "Canvas")
    mb.tint((1, 1, 1))
    for (u, v) in ((-0.3, -0.9), (0.3, -0.9), (-0.3, 0.35), (0.3, 0.35)):
        px, py, _ = P(u, v, 0)
        mb.box(px - 0.02, py - 0.02, 0.0, px + 0.02, py + 0.02, 0.3, "Chrome")


def main():
    PV.clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    R = rng(31)
    items = []
    x = 0.0
    for k, sd in enumerate(SEEDS):
        obs, lights, info = deco.build(coll, sd, palette=k, name=deco.NAMES[k])
        items.append(dict(obs=obs, lights=lights, info=info, x=x, y=SETBACK, flip=False))
        print("built hotel", sd, info["name"], info["W"], info["floors"], flush=True)
        x += info["W"] + R.uniform(1.2, 3.2)
    xe = x
    lamps = []
    for b in items:
        lamps += PB.place_block(b, b["x"], b["y"], b["flip"])
    cols = {"NeonRed": (1, 0.1, 0.08), "NeonPink": (1, 0.2, 0.6), "NeonBlue": (0.2, 0.5, 1), "NeonGreen": (0.3, 1, 0.4),
            "NeonYellow": (1, 0.75, 0.2), "WarnRed": (1, 0.05, 0.03)}
    for lt in lamps:
        ld = bpy.data.lights.new("Lamp", "POINT")
        ld.energy = lt[1]
        ld.color = cols.get(lt[2], (1.0, 0.72, 0.42)) if len(lt) > 2 and lt[2] else (1.0, 0.72, 0.42)
        lo = bpy.data.objects.new("Lamp", ld)
        lo.visible_camera = False
        lo.visible_transmission = False
        coll.objects.link(lo)
        lo.location = lt[0]
    x0, x1 = -70.0, xe + 70.0
    PB.street(coll, x0, x1)
    g = bpy.data.objects.get("Ground")          # the street kit's dirt plane would bury the beach
    if g:
        bpy.data.objects.remove(g, do_unlink=True)
    yS = -PB.SW * 2 - PB.RW
    # ground behind the hotels: sidewalk continuation, alleys, city pad
    gp = MB("ODPad")
    gp.box(x0, 0.0, 0.0, x1, SETBACK, 0.14, "Concrete")
    gp.box(x0 - 40, SETBACK, -0.05, x1 + 40, 140.0, 0.0, "Concrete")
    gp.box(-3000, yS, -0.3, 3000, 2000, -0.08, "Dirt")
    gp.build(coll)
    # skyline of condos behind
    fk = 0
    for row, yy in enumerate((34.0, 82.0, 130.0)):
        xx = x0
        while xx < x1:
            w, d = R.uniform(20, 34), R.uniform(18, 28)
            fl = int(R.uniform(5, 12) + row * R.uniform(3, 9))
            tower.filler(coll, xx, yy, w, d, fl, R.choice(tower.STYLES), R, name=f"Fill{fk}")
            fk += 1
            xx += w + R.uniform(10, 18)
    # park strip, promenade, beach, ocean (south of the street)
    yp0, yp1 = yS, yS - 34.0
    yb1 = yp1 - 70.0
    pk = MB("Park")
    pk.box(x0 - 200, yp1, -0.05, x1 + 200, yp0, 0.08, "Lawn")
    # serpentine promenade
    n = 80
    pts = [(x0 - 200 + (x1 - x0 + 400) * i / n, yp0 - 15.0 + 3.5 * math.sin(i * 0.9)) for i in range(n + 1)]
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        pk.face([(ax, ay - 2.2, 0.1), (bx, by - 2.2, 0.1), (bx, by + 2.2, 0.1), (ax, ay + 2.2, 0.1)], "Pavers")
    # coral-stone wall between the park and the sand
    pk.tint((0.95, 0.88, 0.75))
    pk.box(x0 - 200, yp1 - 0.5, -0.4, x1 + 200, yp1, 0.65, "Limestone")
    pk.tint((1, 1, 1))
    pk.build(coll)
    sand = MB("Beach")
    sand.face([(x0 - 400, yp1, 0.0), (x1 + 400, yp1, 0.0), (x1 + 400, yb1, -0.25), (x0 - 400, yb1, -0.25)], "Sand")
    sand.tint((0.62, 0.55, 0.45))
    sand.face([(x0 - 400, yb1, -0.25), (x1 + 400, yb1, -0.25), (x1 + 400, yb1 - 14.0, -0.6), (x0 - 400, yb1 - 14.0, -0.6)], "Sand")
    sand.tint((1, 1, 1))
    sand.build(coll)
    oc = MB("Ocean")
    oc.box(-6000, yb1 - 4000, -0.6, 6000, yb1 - 6.0, -0.42, "Ocean")
    oc.build(coll)
    # palms along the park: tall coconut-like fans and queens
    k = 0
    xx = x0
    while xx < x1:
        for yy in (yp0 - 6.0 + R.uniform(-1, 1), yp0 - 24.0 + R.uniform(-2, 2)):
            if R.random() < 0.85:
                p = palm.fan(f"Palm{k}", coll, seed=40 + k, h=R.uniform(10.0, 17.0)) if R.random() < 0.6 else \
                    palm.queen(f"Palm{k}", coll, seed=40 + k, h=R.uniform(7.0, 10.0))
                p.location = (xx + R.uniform(-2, 2), yy, 0.08)
                k += 1
        xx += R.uniform(7.0, 11.0)
    # street lights and palms on the hotel sidewalk side
    for xx in range(int(x0) + 10, int(x1) - 10, 26):
        props.street_light(coll, xx, -PB.SW + 0.4, toward=-1.0)
        props.street_light(coll, xx + 13, yS + 0.4, toward=1.0)
    # beach: umbrellas, loungers, lifeguard stands
    bm = MB("BeachProps")
    cols_u = [(0.95, 0.35, 0.3), (0.2, 0.55, 0.75), (0.95, 0.75, 0.2), (0.25, 0.65, 0.55), (0.9, 0.45, 0.6)]
    for i in range(22):
        ux = R.uniform(x0 + 10, x1 - 10)
        uy = R.uniform(yp1 - 30.0, yp1 - 52.0)
        col = R.choice(cols_u)
        deco.umbrella(bm, ux, uy, 0.0, 1.4, col)
        for s in (-1, 1):
            lounger(bm, ux + s * 0.8, uy - 0.6, R.uniform(-0.2, 0.2), col)
    bm.build(coll, bevel=0.004)
    for k, (fx, colr) in enumerate(((0.25, (0.95, 0.4, 0.55)), (0.75, (0.2, 0.7, 0.75)))):
        lifeguard(coll, f"Guard{k}", x0 + (x1 - x0) * fx, yp1 - 58.0, colr, 0.0)
    # fishing pier out to sea, east of the hotel row
    px = mid_p = xe + 40.0
    span = yp1 - yb1

    def zbeach(ly):
        d = -ly
        return -0.25 * d / span if d < span else -0.25 - 0.35 * min(1.0, (d - span) / 14.0)
    pobs, plts, pinfo = pier.build(coll, L=230.0, z_beach=zbeach)
    for o in pobs:
        if o.parent is None:
            o.location.x += px
            o.location.y += yp1
    for lt in plts:
        q = (lt[0][0] + px, lt[0][1] + yp1, lt[0][2])
        ld = bpy.data.lights.new("PierLamp", "POINT")
        ld.energy = lt[1]
        ld.color = cols.get(lt[2], (1.0, 0.72, 0.42)) if len(lt) > 2 and lt[2] else (1.0, 0.72, 0.42)
        lo = bpy.data.objects.new("PierLamp", ld)
        lo.visible_camera = False
        lo.visible_transmission = False
        coll.objects.link(lo)
        lo.location = q
    PV.haze(density=0.00025)
    PV.sky_and_sun(sun_xy=(0.45, -0.9), elev=17.0)
    PV.render_setup()
    bpy.context.scene.view_settings.exposure = -0.15

    # ---- cameras
    h = items[HERO]
    hi = h["info"]
    hx, hy = h["x"], h["y"]
    W = hi["W"]
    mid = xe * 0.5
    cams = {
        "od_street": PV.camera("CamODStreet", (-12.0, -PB.SW - 1.5, 1.7), (50.0, 2.0, 9.0), 18),
        "od_hero": PV.camera("CamODHero", (hx + W * 0.5 + 4.0, yS + 1.2, 1.7), (hx + W * 0.5, hy, 8.0), 18),
        "od_beach": PV.camera("CamODBeach", (mid - 22.0, yp1 - 60.0, 1.7), (mid + 14.0, yp1 - 18.0, 3.5), 22),
        "od_aerial": PV.camera("CamODAerial", (mid - 70.0, yb1 - 90.0, 70.0), (mid, -10.0, 0.0), 24),
        "od_porch": PV.camera("CamODPorch", (hx + 0.9, hy - deco.PORCH + 0.6, 1.75), (hx + W - 2.0, hy - 1.6, 1.4), 18),
        "od_night": PV.camera("CamODNight", (-12.0, -PB.SW - 1.5, 1.7), (50.0, 2.0, 9.0), 18),
    }
    ZD = pinfo["ZD"]
    cams["od_pier"] = PV.camera("CamODPier", (px - 50.0, yb1 + 6.0, 1.7), (px + 4.0, yb1 - 90.0, 3.5), 22)
    cams["od_pierdeck"] = PV.camera("CamODPierDeck", (px + 1.2, yp1 - 45.0, ZD + 1.7), (px - 0.5, yp1 - 260.0, ZD + 1.6), 22)
    lc, fd, zf0, zf1 = hi["fin"]
    cams["od_nightfin"] = PV.camera("CamODNightFin", (hx + lc + 7.0, hy - 8.0, 1.7), (hx + lc, hy - 0.6, (zf0 + zf1) * 0.6), 16)
    for r in hi["rooms"]:
        ix0, iy0, ix1, iy1 = r["inner"]
        z = r["zf"]
        if r["name"] == "lobby":
            cams["od_lobby"] = PV.camera("CamODLobby", (hx + ix1 - 1.15, hy + iy0 + 0.75, z + 1.6),
                                         (hx + ix0 + 1.2, hy + iy0 + 5.4, z + 1.1), 16)
        elif r["kind"] == "shop" and r["shop"] == "bar":
            cx_ = ix0 + 0.7 if ix0 < 1 else ix1 - 0.7
            cams["od_bar"] = PV.camera("CamODBar", (hx + cx_, hy + iy0 + 2.9, z + 1.7),
                                       (hx + (ix0 + ix1) / 2, hy + iy1 - 1.0, z + 1.1), 16)
        elif r["kind"] == "bed" and r["lvl"] == 1 and iy0 < 1.0 and "od_room" not in cams:
            cams["od_room"] = PV.camera("CamODRoom", (hx + ix0 + 0.4, hy + iy1 - 0.3, z + 1.6), (hx + ix1 - 0.3, hy + iy0, z + 0.95), 16)
    print("cameras:", " ".join(sorted(cams)), flush=True)
    os.makedirs(os.path.join(PV.ROOT, "RawAssets", "City"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(PV.ROOT, "RawAssets", "City", "preview_deco.blend"))
    sc = bpy.context.scene
    shots = [s for s in PV.SHOTS if s in cams]
    day = [s for s in shots if s not in NIGHT]
    night = [s for s in shots if s in NIGHT]
    for s in day + night:
        if s == (night[0] if night else None):
            blue_hour()
        sc.camera = cams[s]
        inside = s in ("od_lobby", "od_bar", "od_room")
        sc.cycles.samples = PV.SAMPLES * (2 if inside or s in NIGHT else 1)
        sc.render.filepath = os.path.join(PV.OUT, f"{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)


def blue_hour():
    """Sun below the horizon: deep blue sky, sun lamp off, neon and interiors carry the scene."""
    w = bpy.context.scene.world
    for n in w.node_tree.nodes:
        if n.type == "TEX_SKY":
            n.sun_elevation = math.radians(-4.0)
            n.sun_disc = False
        if n.type == "BACKGROUND":
            n.inputs["Strength"].default_value = 0.35
    bpy.context.scene.view_settings.exposure = 0.25
    for m in bpy.data.materials:
        if m.name.startswith("Neon") and m.node_tree:
            for n in m.node_tree.nodes:
                if n.type == "EMISSION":
                    n.inputs["Strength"].default_value *= 2.5
                elif n.type == "BSDF_PRINCIPLED":
                    n.inputs["Emission Strength"].default_value *= 2.5
    for o in bpy.data.objects:
        if o.type == "LIGHT" and o.data.type == "SUN":
            o.data.energy = 0.0
    for o in bpy.data.objects:
        if o.type == "LIGHT" and o.data.type == "POINT":
            o.data.energy *= 1.6


if __name__ == "__main__":
    main()
