"""Storm center (weather station) compound: Doppler radar on a lattice tower under a geodesic radome, a flat-roofed
forecast office (ops room with a video wall and radar desks, offices, break room, restroom), an instrument garden
(louvered screen, rain gauge, wind mast), a balloon launch shed with gas cylinders, chaser trucks with roof rigs.

Office local frame like the blocks: front facade at y=0 facing -Y, x 0..W, ground z=0. Everything else is placed
around it by site(); site() returns obs, lights and an info dict with the key positions for cameras.
"""
import math

import bmesh
import bpy
from mathutils import Vector

import farm
import furnish
import furniture as FU
import mats
import roofs
from block import sign_text
from house import Plan, baseboards, build_partitions, side_frame
from house_spanish import T, Op, fbox, wall, window
from kit import MB, place, rng

FZ = 0.2
CEIL = 3.3
ZE = 3.9


def zf_of(l):
    return FZ


def ceil_of(l):
    return FZ + CEIL


# ----------------------------------------------------------------------------------- materials
def make_mats():
    if bpy.data.materials.get("RadarScreen"):
        return
    # radar sweep: dark map, green-yellow-red echoes from noise, ring grid
    for name, scale, thr, base in (("RadarScreen", 6.0, 0.55, (0.01, 0.02, 0.04)), ("MapScreen", 3.0, 0.62, (0.03, 0.06, 0.1))):
        m, nt, bsdf = mats._new(name)
        nt.nodes.remove(bsdf)
        out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = scale
        nz.inputs["Detail"].default_value = 6.0
        nz.inputs["Roughness"].default_value = 0.6
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        rp = nt.nodes.new("ShaderNodeValToRGB")
        e = rp.color_ramp.elements
        e[0].position, e[0].color = thr - 0.02, (*base, 1)
        e[1].position, e[1].color = 0.82, (1.0, 0.05, 0.05, 1)
        for pos, col in ((thr, (0.05, 0.6, 0.1, 1)), (thr + 0.1, (0.2, 0.9, 0.1, 1)), (0.7, (1.0, 0.9, 0.05, 1)), (0.76, (1.0, 0.45, 0.02, 1))):
            el = e.new(pos)
            el.color = col
        nt.links.new(nz.outputs["Fac"], rp.inputs[0])
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Strength"].default_value = 3.0
        nt.links.new(rp.outputs[0], em.inputs["Color"])
        nt.links.new(em.outputs[0], out.inputs[0])


# ----------------------------------------------------------------------------------- props
def office_chair(coll, name, R):
    mb = MB(name)
    for k in range(5):
        a = 2 * math.pi * k / 5
        mb.tube([Vector((0, 0, 0.08)), Vector((0.3 * math.cos(a), 0.3 * math.sin(a), 0.06))], [0.02, 0.018], "BlackGloss", 6)
        mb.cyl(0.3 * math.cos(a), 0.3 * math.sin(a), 0.03, 0.0, 0.05, "BlackGloss", 8)
    mb.cyl(0, 0, 0.03, 0.08, 0.42, "Chrome", 10)
    mb.box(-0.25, -0.25, 0.42, 0.25, 0.23, 0.5, "FabricDark")
    mb.box(-0.23, 0.2, 0.55, 0.23, 0.27, 1.05, "FabricDark")
    mb.box(-0.03, 0.22, 0.45, 0.03, 0.26, 0.58, "BlackGloss")
    for s in (-1, 1):
        mb.box(s * 0.25 - 0.02, -0.15, 0.5, s * 0.25 + 0.02, 0.1, 0.68, "BlackGloss")
        mb.box(s * 0.25 - 0.03, -0.15, 0.68, s * 0.25 + 0.03, 0.1, 0.7, "BlackGloss")
    return mb.build(coll, bevel=0.004)


def radar_desk(coll, name, L, R, n_mon=3):
    """Long console desk with a row of monitors (radar / maps) facing -y, keyboards, phone, papers."""
    mb = MB(name)
    d = 0.8
    mb.box(-L / 2, -d / 2, 0.72, L / 2, d / 2, 0.75, "Cabinet")
    for x in (-L / 2 + 0.05, L / 2 - 0.1):
        mb.box(x, -d / 2 + 0.05, 0.0, x + 0.05, d / 2 - 0.05, 0.72, "Steel")
    mb.box(-L / 2 + 0.05, d / 2 - 0.08, 0.3, L / 2 - 0.05, d / 2 - 0.05, 0.72, "Steel")
    per = max(1, int(L / 1.6))
    for p in range(per):
        cx = -L / 2 + (p + 0.5) * L / per
        for k in range(n_mon):
            a = (k - (n_mon - 1) / 2) * 0.62
            mx = cx + a
            mb.box(mx - 0.29, 0.12, 0.98, mx + 0.29, 0.15, 1.33, "BlackGloss")
            mb.box(mx - 0.27, 0.115, 1.0, mx + 0.27, 0.12, 1.31, "RadarScreen" if (k + p) % 2 == 0 else "MapScreen")
            mb.box(mx - 0.03, 0.15, 0.75, mx + 0.03, 0.2, 0.98, "BlackGloss")
            mb.box(mx - 0.12, 0.1, 0.75, mx + 0.12, 0.25, 0.76, "BlackGloss")
        mb.box(cx - 0.24, -0.25, 0.75, cx + 0.24, -0.1, 0.77, "BlackGloss")
        mb.box(cx + 0.32, -0.2, 0.75, cx + 0.38, -0.12, 0.77, "BlackGloss")
        if R.random() < 0.6:
            mb.box(cx - 0.75, -0.3, 0.75, cx - 0.5, -0.02, 0.752, "Canvas")
        if R.random() < 0.5:
            mb.cyl(cx + 0.6, -0.15, 0.045, 0.75, 0.86, "Ceramic", 12)
    return mb.build(coll, bevel=0.003)


def video_wall(coll, name, cols, rows, sw, sh):
    """Grid of large screens, back at y=0, facing -y."""
    mb = MB(name)
    W, H = cols * sw, rows * sh
    mb.box(-W / 2 - 0.08, -0.1, -0.08, W / 2 + 0.08, 0.0, H + 0.08, "BlackGloss")
    for i in range(cols):
        for j in range(rows):
            x0 = -W / 2 + i * sw
            z0 = j * sh
            mat = "RadarScreen" if (i + j) % 3 != 1 else "MapScreen"
            mb.box(x0 + 0.02, -0.11, z0 + 0.02, x0 + sw - 0.02, -0.1, z0 + sh - 0.02, mat)
    return mb.build(coll)


def stevenson_screen(mb, x, y):
    """White louvered instrument shelter on legs."""
    for dx in (-0.4, 0.4):
        for dy in (-0.3, 0.3):
            mb.box(x + dx - 0.03, y + dy - 0.03, 0.0, x + dx + 0.03, y + dy + 0.03, 1.2, "TrimWhite")
    mb.box(x - 0.45, y - 0.35, 1.2, x + 0.45, y + 0.35, 1.25, "TrimWhite")
    for k in range(9):
        z = 1.27 + k * 0.07
        for (x0, y0, x1, y1) in ((x - 0.45, y - 0.36, x + 0.45, y - 0.34), (x - 0.45, y + 0.34, x + 0.45, y + 0.36),
                                 (x - 0.46, y - 0.35, x - 0.44, y + 0.35), (x + 0.44, y - 0.35, x + 0.46, y + 0.35)):
            mb.box(x0, y0, z, x1, y1, z + 0.05, "TrimWhite")
    mb.face([(x - 0.55, y - 0.45, 1.95), (x + 0.55, y - 0.45, 1.95), (x + 0.55, y + 0.45, 2.1), (x - 0.55, y + 0.45, 2.1)], "TrimWhite")
    mb.face([(x - 0.55, y - 0.45, 1.93), (x - 0.55, y + 0.45, 2.08), (x + 0.55, y + 0.45, 2.08), (x + 0.55, y - 0.45, 1.93)], "TrimWhite")


def wind_mast(mb, x, y, h=10.0):
    mb.tube([Vector((x, y, 0.0)), Vector((x, y, h))], [0.06, 0.04], "Galv", 8)
    for k in range(3):
        a = 2 * math.pi * k / 3
        mb.tube([Vector((x, y, h * 0.6)), Vector((x + 3.0 * math.cos(a), y + 3.0 * math.sin(a), 0.0))], [0.008, 0.008], "Steel", 4,
                cap=False)
    # crossarm: cup anemometer on one end, vane on the other
    mb.box(x - 0.8, y - 0.02, h - 0.02, x + 0.8, y + 0.02, h + 0.02, "Galv")
    ax = x - 0.8
    mb.cyl(ax, y, 0.012, h, h + 0.35, "Steel", 6)
    for k in range(3):
        a = 2 * math.pi * k / 3
        cx, cy = ax + 0.16 * math.cos(a), y + 0.16 * math.sin(a)
        mb.tube([Vector((ax, y, h + 0.335)), Vector((cx, cy, h + 0.335))], [0.006, 0.006], "Steel", 4, cap=False)
        mb.cyl(cx, cy, 0.04, h + 0.3, h + 0.37, "TrimWhite", 10)
    vx = x + 0.8
    mb.cyl(vx, y, 0.012, h, h + 0.3, "Steel", 6)
    mb.box(vx - 0.35, y - 0.005, h + 0.28, vx + 0.25, y + 0.005, h + 0.31, "Steel")
    mb.face([(vx - 0.35, y, h + 0.2), (vx - 0.55, y, h + 0.2), (vx - 0.55, y, h + 0.42), (vx - 0.35, y, h + 0.38)], "TrimWhite")
    mb.cyl(vx + 0.27, y, 0.03, h + 0.27, h + 0.32, "Iron", 8)
    mb.box(x - 0.12, y - 0.1, 1.2, x + 0.12, y + 0.1, 1.6, "PanelWhite")   # logger box
    mb.box(x - 0.3, y - 0.01, 2.0, x + 0.3, y + 0.01, 2.4, "Spandrel")      # solar panel


def lattice_tower(mb, x, y, h, w):
    """Square steel lattice tower, legs tapering slightly, X-bracing per bay, top platform with rail and a caged ladder."""
    bays = int(h / 3.0)
    def leg(sx, sy, z):
        t = z / h
        ww = w * (1.0 - 0.25 * t) / 2
        return Vector((x + sx * ww, y + sy * ww, z))
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for sx, sy in corners:
        mb.tube([leg(sx, sy, 0.0), leg(sx, sy, h)], [0.09, 0.07], "Galv", 6)
        mb.box(leg(sx, sy, 0).x - 0.3, leg(sx, sy, 0).y - 0.3, -0.1, leg(sx, sy, 0).x + 0.3, leg(sx, sy, 0).y + 0.3, 0.3, "Concrete")
    for b in range(bays):
        z0, z1 = b * h / bays, (b + 1) * h / bays
        for i in range(4):
            a, c = corners[i], corners[(i + 1) % 4]
            mb.tube([leg(*a, z0), leg(*c, z1)], [0.035, 0.035], "Galv", 4, cap=False)
            mb.tube([leg(*c, z0), leg(*a, z1)], [0.035, 0.035], "Galv", 4, cap=False)
            mb.tube([leg(*a, z1), leg(*c, z1)], [0.04, 0.04], "Galv", 4, cap=False)
    # platform
    tw = w * 0.75 / 2 + 0.8
    mb.box(x - tw, y - tw, h, x + tw, y + tw, h + 0.12, "Galv")
    for (x0, y0, x1, y1) in ((x - tw, y - tw, x + tw, y - tw + 0.05), (x - tw, y + tw - 0.05, x + tw, y + tw),
                             (x - tw, y - tw, x - tw + 0.05, y + tw), (x + tw - 0.05, y - tw, x + tw, y + tw)):
        mb.box(x0, y0, h + 1.05, x1, y1, h + 1.1, "PaintYellow")
        mb.box(x0, y0, h + 0.55, x1, y1, h + 0.6, "PaintYellow")
    for k in range(int(2 * tw / 1.2) + 1):
        t = -tw + k * 2 * tw / int(2 * tw / 1.2)
        for (px, py) in ((x + t, y - tw), (x + t, y + tw), (x - tw, y + t), (x + tw, y + t)):
            mb.box(px - 0.03, py - 0.03, h + 0.12, px + 0.03, py + 0.03, h + 1.1, "PaintYellow")
    # caged ladder up the -y face
    lx, ly = x, y - w / 2 - 0.25
    for k in range(int(h / 0.3)):
        z = 0.3 + k * 0.3
        mb.box(lx - 0.22, ly - 0.02, z, lx + 0.22, ly + 0.02, z + 0.03, "Galv")
    for s in (-1, 1):
        mb.box(lx + s * 0.22 - 0.02, ly - 0.03, 0.0, lx + s * 0.22 + 0.02, ly + 0.03, h + 1.0, "Galv")
    for k in range(int((h - 2.4) / 1.0)):
        z = 2.4 + k * 1.0
        pts = [Vector((lx - 0.3, ly, z))] + [Vector((lx + 0.36 * math.cos(math.pi + a), ly - 0.36 * math.sin(a) * 1.0 - 0.0, z))
                                               for a in (0.6, 1.2, 1.9, 2.5)] + [Vector((lx + 0.3, ly, z))]
        mb.tube(pts, [0.015] * len(pts), "Galv", 4, cap=False)


def radome(coll, name, center, r):
    """Geodesic radome: icosphere panels with the bottom cut off, and a steel seam wireframe over it."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=r)
    cut = [v for v in bm.verts if v.co.z < -0.45 * r]
    bmesh.ops.delete(bm, geom=cut, context="VERTS")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bpy.data.materials["PanelWhite"])
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    ob.location = center
    for p in me.polygons:
        p.use_smooth = False
    me2 = me.copy()
    me2.materials.clear()
    me2.materials.append(bpy.data.materials["Steel"])
    wf = bpy.data.objects.new(name + "Seams", me2)
    coll.objects.link(wf)
    wf.location = center
    mod = wf.modifiers.new("WF", "WIREFRAME")
    mod.thickness = 0.05
    mod.offset = 1.0
    wf.scale = (1.002, 1.002, 1.002)
    return [ob, wf]


def chaser_truck(coll, name, R, col):
    """Pickup with a roof instrument rack: anemometer, light bar, antennas."""
    ob = farm.pickup(coll, name, R, col=col)
    mb = MB(name + "Rig")
    z = 1.84
    mb.box(-0.65, -0.55, z, 0.65, 0.55, z + 0.05, "Steel")
    for sx in (-0.6, 0.6):
        mb.box(sx - 0.02, -0.55, z - 0.15, sx + 0.02, 0.55, z, "Steel")
    mb.box(-0.6, -0.12, z + 0.05, 0.6, 0.12, z + 0.17, "BlackGloss")
    mb.box(-0.55, -0.1, z + 0.08, -0.05, 0.1, z + 0.15, "NeonYellow")
    mb.box(0.05, -0.1, z + 0.08, 0.55, 0.1, z + 0.15, "NeonYellow")
    mb.cyl(0.3, 0.4, 0.015, z, z + 1.1, "Steel", 6)
    for k in range(3):
        a = 2 * math.pi * k / 3
        mb.cyl(0.3 + 0.12 * math.cos(a), 0.4 + 0.12 * math.sin(a), 0.03, z + 1.08, z + 1.14, "TrimWhite", 8)
    for x in (-0.4, -0.2):
        mb.cyl(x, 0.45, 0.008, z, z + 1.4, "BlackGloss", 4)
    mb.cyl(-0.3, -0.35, 0.12, z + 0.05, z + 0.2, "PanelWhite", 16)
    rig = mb.build(coll, bevel=0.003)
    rig.parent = ob
    rig.location.y = 0.2
    return ob


# ----------------------------------------------------------------------------------- office
def plan_office(W, D):
    P = Plan(W, D, 1)
    xo0, xo1 = round(W * 0.4, 2), round(W * 0.4 + 3.4, 2)
    ops = P.add(0.0, 0.0, xo0, D, "ops")
    foy = P.add(xo0, 0.0, xo1, D, "hall")
    foy.name = "foyer"
    ym = round(D * 0.5, 2)
    xm = round(xo1 + (W - xo1) * 0.5, 2)
    o1 = P.add(xo1, 0.0, xm, ym, "office")
    o2 = P.add(xm, 0.0, W, ym, "office")
    o2.name = "director"
    brk = P.add(xo1, ym, W - 3.0, D, "break")
    bat = P.add(W - 3.0, ym, W, D, "bath")
    P.link(ops, foy, "door", lo=2.0, hi=D - 2.0)
    P.link(o1, foy, "door")
    P.link(o2, o1, "door")
    P.link(brk, foy, "door")
    P.link(bat, brk, "door")
    P.entry_room = foy
    return P


def furnish_office(coll, P, R, W, D):
    obs = []
    for room in P.rooms:
        c = furnish.Ctx(coll, room, P, W, D, FZ, FZ + CEIL, R, "modern")
        ix0, iy0, ix1, iy1 = c.ix0, c.iy0, c.ix1, c.iy1
        w, d = ix1 - ix0, iy1 - iy0
        if room.kind == "ops":
            vw = video_wall(coll, c.nm("VWall"), 4, 2, 1.45, 0.82)
            place(vw, ix0 + 0.02, (iy0 + iy1) / 2, FZ + 0.9, -90)
            c.obs.append(vw)
            c.occ.append((ix0, iy0 + 1.0, ix0 + 1.2, iy1 - 1.0))
            # rows of consoles facing the wall (west)
            nrow = max(1, int((w - 3.2) / 2.3))
            L = min(d - 2.6, 6.4)
            for k in range(nrow):
                x = ix0 + 3.0 + k * 2.3
                desk = radar_desk(coll, c.nm("Desk"), L, R)
                c.put(desk, x, (iy0 + iy1) / 2, -90, L, 0.8)
                per = max(1, int(L / 1.6))
                for p in range(per):
                    y = (iy0 + iy1) / 2 - L / 2 + (p + 0.5) * L / per
                    c.put(office_chair(coll, c.nm("Chair"), R), x + 0.75, y, -90 + R.uniform(-25, 25))
            for gx in range(max(1, int(w / 3.0))):
                for gy in range(max(1, int(d / 3.0))):
                    c.obs.append(FU.light(coll, None, (ix0 + (gx + 0.5) * w / max(1, int(w / 3.0)),
                                                       iy0 + (gy + 0.5) * d / max(1, int(d / 3.0)), c.ceil - 0.1), 35.0,
                                          color=(0.85, 0.9, 1.0), name=c.nm("L")))
                    pm = MB(c.nm("Panel"))
                    pm.box(-0.6, -0.3, -0.02, 0.6, 0.3, 0.0, "LightPanel")
                    ob = pm.build(coll)
                    place(ob, ix0 + (gx + 0.5) * w / max(1, int(w / 3.0)), iy0 + (gy + 0.5) * d / max(1, int(d / 3.0)), c.ceil)
                    c.obs.append(ob)
            c.plant(2, (1.2, 1.7))
        elif room.kind in ("office",):
            L = 1.8
            got = c.against_any(lambda: radar_desk(coll, c.nm("ODesk"), L, R, 2), ["N", "E", "W"], L, 0.8, 1.4)
            if got:
                side, al = got
                x, y = c.pos(side, al, 1.4)
                c.try_put(lambda: office_chair(coll, c.nm("OChair"), R), x, y, {"N": 0, "E": -90, "W": 90}[side] + 180, 0.6, 0.6)
            c.plant(1)
            c.ceiling_light((ix0 + ix1) / 2, (iy0 + iy1) / 2, "flush", 60.0)
            if c.wall_ok("W", iy0 + 0.5, iy1 - 0.5, 2.5):
                c.art("W", (iy0 + iy1) / 2, 1.2, 0.8, 1.6)
        elif room.kind == "break":
            km = MB(c.nm("Kitchenette"))
            Lk = min(w - 0.6, 3.6)
            km.box(-Lk / 2, -0.6, 0.0, Lk / 2, 0.0, 0.9, "Cabinet")
            km.box(-Lk / 2 - 0.02, -0.62, 0.9, Lk / 2 + 0.02, 0.0, 0.94, "Granite")
            km.box(-Lk / 2, -0.35, 1.45, Lk / 2, 0.0, 2.2, "Cabinet")
            km.box(Lk / 2 - 0.7, -0.6, 0.0, Lk / 2, 0.0, 1.85, "Steel")
            km.box(-0.4, -0.45, 0.94, -0.05, -0.15, 1.3, "Steel")
            km.box(0.2, -0.4, 0.94, 0.55, -0.15, 1.2, "BlackGloss")
            c.against(lambda: km.build(coll, bevel=0.003), "N", (ix0 + ix1) / 2, Lk, 0.62, origin=0.0)
            tb = MB(c.nm("BTable"))
            tb.box(-0.9, -0.45, 0.72, 0.9, 0.45, 0.75, "WoodMid")
            for (sx, sy) in ((-0.85, -0.4), (0.8, -0.4), (-0.85, 0.35), (0.8, 0.35)):
                tb.box(sx, sy, 0.0, sx + 0.05, sy + 0.05, 0.72, "Steel")
            cy = (iy0 + iy1) / 2 - 0.3
            if c.try_put(lambda: tb.build(coll, bevel=0.003), (ix0 + ix1) / 2, cy, 0, 1.8, 0.9):
                for dx in (-0.5, 0.5):
                    for s in (-1, 1):
                        c.put(FU.chair(coll, c.nm("BChair")), (ix0 + ix1) / 2 + dx, cy + s * 0.65, 0 if s < 0 else 180)
            c.ceiling_light((ix0 + ix1) / 2, cy, "pendant", 60.0)
        elif room.kind == "bath":
            furnish.bath(c)
        elif room.name == "foyer":
            sg = sign_text(coll, "STORM CENTER", ((ix0 + ix1) / 2, iy1 - 0.03, FZ + 2.3), 0.3, "NeonBlue", c.nm("Logo"))
            c.obs.append(sg)
            c.plant(2, (1.4, 1.9))
            for y in (iy0 + 2.0, (iy0 + iy1) / 2, iy1 - 2.0):
                c.ceiling_light((ix0 + ix1) / 2, y, "flush", 50.0)
            # weather display case: a kiosk screen
            ks = MB(c.nm("Kiosk"))
            ks.box(-0.35, -0.2, 0.0, 0.35, 0.2, 0.9, "PanelWhite")
            ks.box(-0.45, -0.15, 0.9, 0.45, 0.1, 1.6, "BlackGloss")
            ks.box(-0.42, -0.16, 0.93, 0.42, -0.15, 1.57, "RadarScreen")
            c.try_put(lambda: ks.build(coll, bevel=0.003), ix0 + 0.6, iy0 + 3.0, -90, 0.9, 0.5)
        obs += c.obs
    return obs


def office(coll, R, W=26.0, D=15.0):
    P = plan_office(W, D)
    shell, trim, roof = MB("WShell"), MB("WTrim"), MB("WRoof")
    deco = MB("WDeco")
    lights = []
    ops = {}

    def add(r, side, a, b, z0, z1, kind, **kw):
        o = Op(a, b, z0, z1, 0.0, kind, **kw)
        ops.setdefault(side, []).append(o)
        r.ops.append((side, a, b, z0, z1, kind))
        return o

    for r in P.rooms:
        ix0, iy0, ix1, iy1 = r.inner(W, D)
        for side in r.ext_sides(W, D):
            a0, a1 = (ix0, ix1) if side in "SN" else (iy0, iy1)
            L = a1 - a0
            c = (a0 + a1) / 2
            if r.name == "foyer" and side == "S":
                add(r, side, c - 1.2, c + 1.2, FZ, FZ + 2.7, "entry")
            elif r.name == "foyer" and side == "N":
                add(r, side, c - 0.5, c + 0.5, FZ, FZ + 2.2, "backdoor")
            elif r.kind == "ops" and side in "SN":
                # ribbon of windows
                n = max(1, int((L - 0.6) / 1.6))
                for k in range(n):
                    x0 = a0 + 0.3 + k * (L - 0.6) / n
                    add(r, side, x0 + 0.05, x0 + (L - 0.6) / n - 0.05, FZ + 0.9, FZ + 2.6, "window")
            elif r.kind in ("office", "break") and L > 2.0:
                w = min(L - 1.0, 2.4)
                add(r, side, c - w / 2, c + w / 2, FZ + 0.9, FZ + 2.6, "window")
            elif r.kind == "bath":
                add(r, side, c - 0.4, c + 0.4, FZ + 1.7, FZ + 2.5, "window")
    tint = (0.82, 0.8, 0.76)
    for side in ("S", "N", "W", "E"):
        F, L, conv = side_frame(side, W, D)
        os_ = []
        for o in ops.get(side, []):
            a, b = conv(o.a, o.b)
            os_.append(Op(a, b, o.z0, o.z1, 0.0, o.kind))
        shell.tint(tint)
        wall(shell, F, L, 0.0, ZE + 0.9, 0.0, T, os_, "Concrete", "Paint")
        shell.tint((1, 1, 1))
        baseboards(trim, F, L, os_, FZ, ["in"], T)
        ext = (-0.04, L + 0.04) if side in "SN" else (-T - 0.04, L + T + 0.04)
        deco.tint((0.15, 0.35, 0.6))
        fbox(deco, F, ext[0], ext[1], -0.05, 0.0, ZE + 0.3, ZE + 0.6, "Paint")
        deco.tint((1, 1, 1))
        fbox(deco, F, ext[0], ext[1], -0.04, 0.0, 0.0, 0.5, "Granite")
        for o in os_:
            if o.kind == "entry":
                from block import storefront
                storefront(trim, F, Op(o.a, o.b, o.z0, o.z1, 0.0, "x"), 0.12, "Aluminum", True)
                storefront(trim, F, Op(o.a, o.b, o.z0, o.z1, 0.0, "x"), 0.12, "Aluminum", False)
            elif o.kind == "backdoor":
                fbox(trim, F, o.a, o.b, 0.12, 0.17, o.z0, o.z1, "Steel")
            else:
                window(trim, F, o, 0.09, "Aluminum", (3.0, 3.0))
                fbox(deco, F, o.a - 0.1, o.b + 0.1, -0.35, 0.0, o.z1 + 0.05, o.z1 + 0.15, "Aluminum")
    build_partitions(shell, trim, P, zf_of, ceil_of, R, "modern")
    shell.box(-0.05, -0.05, 0.0, W + 0.05, D + 0.05, FZ - 0.03, "Concrete")
    fm = {"ops": "Carpet", "office": "Carpet", "hall": "Terrazzo", "break": "BathTile", "bath": "BathTile"}
    for r in P.rooms:
        x0 = T if r.x0 < 1e-6 else r.x0
        y0 = T if r.y0 < 1e-6 else r.y0
        x1 = W - T if r.x1 > W - 1e-6 else r.x1
        y1 = D - T if r.y1 > D - 1e-6 else r.y1
        shell.box(x0, y0, FZ - 0.03, x1, y1, FZ, fm.get(r.kind, "Carpet"))
    shell.box(T - 0.02, T - 0.02, FZ + CEIL, W - T + 0.02, D - T + 0.02, ZE - 0.08, "Concrete", mats={"z-": "CeilTile"})
    roofs.flat_roof(roof, 0.0, 0.0, W, D, ZE, T, 0.9, R=R, coping="Aluminum", hvac=True)
    # entrance canopy + name
    xc = (P.entry_room.x0 + P.entry_room.x1) / 2
    deco.tint((0.15, 0.35, 0.6))
    deco.box(xc - 3.0, -2.6, FZ + 3.0, xc + 3.0, 0.0, FZ + 3.35, "Paint", mats={"z-": "Aluminum"})
    deco.tint((1, 1, 1))
    for x in (xc - 2.8, xc + 2.8):
        deco.cyl(x, -2.35, 0.1, 0.0, FZ + 3.0, "Aluminum", 12)
    for x in (xc - 1.5, xc, xc + 1.5):
        deco.cyl(x, -1.3, 0.14, FZ + 2.97, FZ + 3.0, "LampWarm", 12)
        lights.append(((x, -1.3, FZ + 2.8), 40.0, None))
    obs = [shell.build(coll, bevel=0.01), trim.build(coll, bevel=0.004), roof.build(coll), deco.build(coll, bevel=0.005)]
    obs.append(sign_text(coll, "STORM CENTER", (xc, -2.62, FZ + 3.17), 0.24, "SignWhite", "WSign", extrude=0.02))
    # rooftop: antenna masts and a satellite dish
    ant = MB("WAntennas")
    for (x, y, h) in ((W * 0.15, D * 0.8, 6.0), (W * 0.22, D * 0.75, 4.0), (W * 0.85, D * 0.2, 5.0)):
        ant.tube([Vector((x, y, ZE)), Vector((x, y, ZE + h))], [0.05, 0.025], "Galv", 6)
        for k in range(4):
            z = ZE + h * (0.5 + 0.12 * k)
            ant.box(x - 0.5 + 0.08 * k, y - 0.01, z, x + 0.5 - 0.08 * k, y + 0.01, z + 0.02, "Galv")
    dx, dy = W * 0.7, D * 0.75
    ant.cyl(dx, dy, 0.08, ZE, ZE + 1.4, "Galv", 8)
    rings = []
    for k in range(7):
        t = k / 6
        rr = 1.2 * t
        z = 0.35 * t * t
        rings.append([Vector((dx + rr * math.cos(a), dy - 0.4 + z * 0.6, ZE + 1.9 + rr * math.sin(a) * 0.9 + z)) for a in
                      (2 * math.pi * j / 20 for j in range(20))])
    for r0, r1 in zip(rings, rings[1:]):
        for j in range(20):
            ant.face([r0[j], r0[(j + 1) % 20], r1[(j + 1) % 20], r1[j]], "PanelWhite")
    obs.append(ant.build(coll))
    obs += furnish_office(coll, P, R, W, D)
    info = dict(W=W, D=D, rooms=[dict(kind=r.kind, name=r.name, inner=r.inner(W, D)) for r in P.rooms], entry_x=xc)
    return obs, lights, info


# ----------------------------------------------------------------------------------- site
def site(coll, seed=1):
    """Whole compound around the origin. Office front at y=0 facing -y (toward the access road)."""
    make_mats()
    R = rng(seed * 577 + 3)
    obs, lights, oi = office(coll, R)
    W, D = oi["W"], oi["D"]
    yard = MB("WYard")
    yard.box(-20.0, -26.0, -0.05, W + 46.0, D + 22.0, 0.0, "Asphalt")
    for k in range(10):
        x = 2.0 + k * 2.8
        yard.box(x, -14.0, 0.0, x + 0.1, -8.5, 0.005, "TrimWhite")
    yard.box(oi["entry_x"] - 1.5, -8.0, 0.0, oi["entry_x"] + 1.5, 0.0, 0.15, "Concrete")
    yard.build(coll)
    # radar tower + radome
    rx, ry, h = W + 24.0, D * 0.5, 24.0
    tw = MB("RadarTower")
    lattice_tower(tw, rx, ry, h, 6.0)
    tw.box(rx - 2.2, ry - 2.2, h + 0.12, rx + 2.2, ry + 2.2, h + 0.8, "PanelWhite")
    tw.cyl(rx + 2.2, ry + 2.2, 0.25, h + 0.12, h + 1.2, "WarnRed", 8)
    obs.append(tw.build(coll))
    r_dome = 5.2
    obs += radome(coll, "Radome", (rx, ry, h + 0.8 + r_dome * 0.45), r_dome)
    lights.append(((rx, ry, h + 0.8 + r_dome * 1.5), 30.0, "WarnRed"))
    # equipment shelter at the tower base
    sh = MB("RadarShelter")
    sh.tint((0.9, 0.9, 0.86))
    sh.box(rx + 4.5, ry - 2.0, 0.0, rx + 9.0, ry + 2.0, 3.0, "PanelWhite")
    sh.tint((1, 1, 1))
    sh.box(rx + 4.45, ry - 0.5, 0.0, rx + 4.5, ry + 0.5, 2.2, "Steel")
    for k in range(2):
        sh.box(rx + 5.0 + k * 1.8, ry + 2.0, 0.6, rx + 6.4 + k * 1.8, ry + 2.6, 1.6, "Steel")
    sh.box(rx + 9.0, ry - 1.5, 0.0, rx + 11.5, ry + 1.5, 1.8, "TractorGreen")
    obs.append(sh.build(coll, bevel=0.01))
    farm.fence(coll, "RadarFence", [(rx - 6, ry - 6), (rx + 13, ry - 6), (rx + 13, ry + 6), (rx - 6, ry + 6), (rx - 6, ry - 6)], "wire", R)
    # instrument garden west of the office
    ig = MB("Instruments")
    gx, gy = -14.0, D * 0.4
    ig.box(gx - 6.0, gy - 6.0, -0.04, gx + 6.0, gy + 6.0, 0.03, "Lawn")
    stevenson_screen(ig, gx - 2.0, gy + 1.5)
    ig.cyl(gx + 2.0, gy + 2.5, 0.12, 0.0, 0.9, "Steel", 16)
    ig.cyl(gx + 2.0, gy + 2.5, 0.1, 0.88, 0.92, "BlackGloss", 16)
    ig.cyl(gx + 3.5, gy - 2.0, 0.6, 0.0, 0.6, "Galv", 24)
    ig.cyl(gx + 3.5, gy - 2.0, 0.55, 0.58, 0.6, "WaterPool", 24)
    wind_mast(ig, gx - 2.5, gy - 3.0, 10.0)
    obs.append(ig.build(coll, bevel=0.003))
    farm.fence(coll, "InstrFence", [(gx - 6, gy - 6), (gx + 6, gy - 6), (gx + 6, gy + 6), (gx - 6, gy + 6), (gx - 6, gy - 6)], "rail", R)
    # balloon launch shed behind
    bs = MB("BalloonShed")
    bx, by = W + 6.0, D + 6.0
    bs.tint((0.85, 0.85, 0.82))
    bs.box(bx, by, 0.0, bx + 8.0, by + 6.0, 4.5, "PanelWhite")
    bs.tint((1, 1, 1))
    bs.box(bx + 1.5, by - 0.05, 0.0, bx + 6.5, by, 4.0, "Galv")
    for k in range(14):
        bs.box(bx + 1.5, by - 0.07, 0.2 + k * 0.27, bx + 6.5, by - 0.05, 0.24 + k * 0.27, "Steel")
    bs.face([(bx - 0.3, by - 0.3, 4.5), (bx + 8.3, by - 0.3, 4.5), (bx + 8.3, by + 6.3, 5.4), (bx - 0.3, by + 6.3, 5.4)], "Galv")
    for k in range(6):
        bs.cyl(bx + 8.5 + 0.0, by + 0.6 + k * 0.45, 0.11, 0.0, 1.5, "PaintYellow", 12)
        bs.cyl(bx + 8.5, by + 0.6 + k * 0.45, 0.05, 1.5, 1.65, "Steel", 8)
    bs.box(bx + 8.3, by + 0.3, 0.9, bx + 8.75, by + 3.0, 0.95, "Steel")
    obs.append(bs.build(coll, bevel=0.005))
    # chaser trucks in the lot
    for k, (x, col) in enumerate(((4.0, (0.85, 0.85, 0.82)), (9.6, (0.15, 0.2, 0.35)), (15.2, (0.7, 0.1, 0.08)))):
        t = chaser_truck(coll, f"Chaser{k}", R, col)
        place(t, x, -11.0, 0.0, 90)
        obs.append(t)
    # flagpole + monument sign at the drive
    fp = MB("Flag")
    fp.cyl(-4.0, -18.0, 0.06, 0.0, 9.0, "Chrome", 10)
    fp.tint((0.15, 0.35, 0.6))
    fp.face([(-3.95, -18.0, 8.9), (-2.2, -18.0, 8.7), (-2.2, -18.0, 7.8), (-3.95, -18.0, 7.95)], "Canvas")
    fp.tint((0.15, 0.35, 0.6))
    fp.box(-12.0, -25.0, 0.0, -6.0, -24.4, 1.4, "Paint")
    fp.tint((1, 1, 1))
    fp.box(-12.2, -25.1, 0.0, -5.8, -24.3, 0.3, "Granite")
    obs.append(fp.build(coll))
    obs.append(sign_text(coll, "STORM CENTER", (-9.0, -25.03, 0.85), 0.42, "SignWhite", "MonSign", extrude=0.02))
    info = dict(office=oi, radar=(rx, ry, h, r_dome), garden=(gx, gy), shed=(bx, by), W=W, D=D)
    return obs, lights, info
