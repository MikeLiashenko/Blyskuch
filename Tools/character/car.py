"""Jack's storm chaser truck, built in Blender: RawAssets/Car/SM_Chaser_Body.fbx, SM_Chaser_Wheel.fbx + car.json.

  blender -b --python Tools/character/car.py -- [rebuild] [preview]

A rugged 4x4 wagon with a roof rack full of weather gear (anemometer, wind vane, GPS dome, light bar), a bull bar,
fender flares and mud. The body shell is a signed distance shape (rounded boxes, smooth blends, carved door gaps and
window openings) meshed with OpenVDB; tubes, rails, the instrument mast and the interior are Blender primitives.
Frame: metres, the car faces +X, origin on the ground between the axles. Each material is its own object; the FBX
importer combines them into one static mesh with a slot per material.
"""
import json
import math
import os
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sdf as S  # noqa: E402
from sdf import smin, smax, sub, sphere, ellipsoid, box, plane, capsule, round_cone  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "RawAssets", "Car")
CACHE = os.path.join(OUT, "cache")
os.makedirs(CACHE, exist_ok=True)
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
REBUILD = "rebuild" in ARGS

WB = 2.86          # wheelbase
TRACK = 1.66
WR = 0.40          # wheel radius
AX = (WB / 2, -WB / 2)
WHEELS = [(x, s * TRACK / 2, WR) for x in AX for s in (1, -1)]

MATERIALS = {
    "Car_Paint": {"parent": "M_CarPaint", "v": {"Color": (0.78, 0.78, 0.76), "Color2": (0.85, 0.22, 0.015)}, "s": {"Dirt": 0.9}},
    "Car_Trim": {"parent": "M_CarSimple", "v": {"Color": (0.025, 0.026, 0.028)}, "s": {"Roughness": 0.62}},
    "Car_Metal": {"parent": "M_CarSimple", "v": {"Color": (0.55, 0.56, 0.58)}, "s": {"Roughness": 0.25, "Metallic": 1.0}},
    "Car_Glass": {"parent": "M_CarGlass", "v": {"Color": (0.05, 0.06, 0.07)}, "s": {"Opacity": 0.55, "Roughness": 0.05}},
    "Car_Light": {"parent": "M_CarSimple", "v": {"Color": (0.9, 0.9, 0.9), "Glow": (1.0, 0.95, 0.85)}, "s": {"Roughness": 0.1, "GlowStrength": 2.0}},
    "Car_Amber": {"parent": "M_CarSimple", "v": {"Color": (0.9, 0.5, 0.05), "Glow": (1.0, 0.45, 0.02)}, "s": {"Roughness": 0.2, "GlowStrength": 1.0}},
    "Car_Tail": {"parent": "M_CarSimple", "v": {"Color": (0.5, 0.02, 0.02), "Glow": (1.0, 0.02, 0.01)}, "s": {"Roughness": 0.2, "GlowStrength": 1.5}},
    "Car_Interior": {"parent": "M_CarSimple", "v": {"Color": (0.03, 0.03, 0.032)}, "s": {"Roughness": 0.8}},
    "Car_Tire": {"parent": "M_CarSimple", "v": {"Color": (0.018, 0.018, 0.018)}, "s": {"Roughness": 0.92}},
    "Car_Rim": {"parent": "M_CarSimple", "v": {"Color": (0.09, 0.09, 0.095)}, "s": {"Roughness": 0.35, "Metallic": 1.0}},
}


# ============================================================================================ shapes
def body_outer(p):
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    # lower body: slab sides, rounded edges, slight tumblehome
    d = box(p, (0.0, 0, 0.80), (2.36, 0.955, 0.34), 0.10)
    # hood slopes down to the nose, tail slightly up
    d = smax(d, plane(p, (2.3, 0, 1.06), (0.05, 0, 1.0)), 0.06)
    d = smax(d, plane(p, (2.36, 0, 0.9), (1.0, 0, 0.25)), 0.08)
    d = smax(d, plane(p, (-2.36, 0, 0.9), (-1.0, 0, 0.12)), 0.06)
    # greenhouse: from the windshield base back to the tailgate, narrower at the roof
    g = box(p, (-0.72, 0, 1.45), (1.5, 0.87, 0.37), 0.09)
    g = smax(g, plane(p, (0.78, 0, 1.12), (0.82, 0, 0.57)), 0.05)        # raked windshield
    g = smax(g, plane(p, (0, 0.86, 1.12), (0, 0.98, 0.2)), 0.03)         # tumblehome
    g = smax(g, plane(p, (0, -0.86, 1.12), (0, -0.98, 0.2)), 0.03)
    g = smax(g, plane(p, (-2.24, 0, 1.1), (-1.0, 0, 0.08)), 0.03)
    d = smin(d, g, 0.05)
    # wheel arches cut out, with fender flares added round them
    for wx, wy, wr in WHEELS:
        s = 1 if wy > 0 else -1
        cyl = np.maximum(np.hypot(x - wx, z - wr) - 0.475, np.abs(y - wy) - 0.4)
        d = smax(d, -cyl, 0.02)
    for wx, wy, wr in WHEELS:
        s = 1 if wy > 0 else -1
        r = np.hypot(x - wx, z - wr)
        flare = np.maximum.reduce([np.abs(r - 0.52) - 0.055, np.abs(y - s * 0.93) - 0.075, wr - 0.02 - z])
        d = smin(d, flare, 0.015)
    return d


def door_gaps(p):
    """thin slots: door edges, hood, tailgate"""
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    cuts = []
    side = np.abs(np.abs(y) - 0.95) < 0.04
    for gx in (0.86, -0.42, -1.62):
        cuts.append(np.maximum(np.abs(x - gx) - 0.004, np.maximum(0.52 - z, z - 1.12)))
    cuts.append(np.maximum(np.abs(z - 0.52) - 0.004, np.maximum(np.abs(x + 0.38) - 1.24, -1)))
    hood = np.maximum(np.abs(x - 0.82) - 0.004, np.abs(y) - 0.8)
    cuts.append(np.maximum(hood, 1.0 - z))
    d = np.minimum.reduce(cuts)
    return d


def windows(p):
    """window openings through the greenhouse (pillars stay)"""
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    ops = []
    # windshield (front face of the greenhouse)
    ops.append(np.maximum.reduce([np.abs(y) - 0.74, z - 1.74, 1.2 - z, -(x - 0.25)]))
    # side windows: front door, rear door, quarter
    for x0, x1 in ((0.13, 0.8), (-1.10, 0.05), (-2.10, -1.20)):
        w = np.maximum.reduce([np.maximum(x - x1, x0 - x), z - 1.72, 1.2 - z, 0.62 - np.abs(y)])
        # windshield pillar slant on the front window
        if x1 > 0.5:
            w = np.maximum(w, (x - 0.8) * 0.82 + (z - 1.12) * 0.57)
        ops.append(w)
    # back window
    ops.append(np.maximum.reduce([np.abs(y) - 0.72, z - 1.72, 1.22 - z, x + 2.0]))
    return np.minimum.reduce(ops)


def body(p):
    d = body_outer(p)
    gap = door_gaps(p)
    d = np.maximum(d, -np.maximum(gap, -(d + 0.006)))
    # hollow cabin (a 25 mm shell above the belt line) with the window openings cut through it
    hollow = np.maximum(body_outer(p) + 0.025, 1.15 - p[:, 2])
    d = np.maximum(d, -hollow)
    d = np.maximum(d, -windows(p))
    # character line along the sides
    line = np.maximum(np.abs(p[:, 2] - 0.96) - 0.006, np.abs(p[:, 0]) - 2.2)
    d = np.maximum(d, -np.maximum(line, -(d + 0.003)))
    return d


def glass(p):
    g = body_outer(p) + 0.006
    win = windows(p)
    return np.maximum.reduce([g, -(g + 0.016), win - 0.012])


def trim(p):
    """black lower cladding, bumpers, grille, mirrors"""
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    outer = body_outer(p)
    clad = np.maximum(outer - 0.012, z - 0.58)
    clad = np.maximum(clad, 0.42 - z)
    d = clad
    # bumpers
    d = np.minimum(d, box(p, (2.4, 0, 0.6), (0.12, 0.98, 0.13), 0.04))
    d = np.minimum(d, box(p, (-2.42, 0, 0.62), (0.1, 0.97, 0.12), 0.04))
    # grille panel
    d = np.minimum(d, box(p, (2.37, 0, 0.88), (0.04, 0.6, 0.14), 0.02))
    # mirrors
    for s in (1, -1):
        d = np.minimum(d, box(p, (0.72, s * 1.07, 1.22), (0.07, 0.11, 0.085), 0.025))
        d = np.minimum(d, capsule(p, (0.74, s * 0.93, 1.16), (0.73, s * 1.0, 1.2), 0.02))
    # roof rack platform
    d = np.minimum(d, box(p, (-0.8, 0, 1.88), (1.25, 0.78, 0.018), 0.01))
    return d


def lights(p):
    d = 1e3
    for s in (1, -1):
        d = np.minimum(d, box(p, (2.36, s * 0.74, 0.92), (0.05, 0.17, 0.085), 0.03))
    return d


def tails(p):
    d = 1e3
    for s in (1, -1):
        d = np.minimum(d, box(p, (-2.38, s * 0.86, 1.0), (0.04, 0.08, 0.16), 0.02))
    return d


def tire(p):
    # axis along y, centred at the origin
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    r = np.hypot(x, z)
    d = np.sqrt(np.maximum(r - (WR - 0.11), 0) ** 2 + np.maximum(np.abs(y) - 0.1, 0) ** 2) - 0.11
    d = smax(d, -(r - 0.24), 0.01)
    # chunky tread lugs
    ang = np.arctan2(z, x)
    lug = (np.sin(ang * 26 + np.sign(y) * 0.6) > 0.1) & (np.abs(y) < 0.15)
    d = d - lug * (r > WR - 0.03) * 0.012
    # sidewall lettering ring
    d = d - (np.abs(r - 0.33) < 0.012) * (np.abs(y) > 0.17) * 0.002
    return d


def rim(p):
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    r = np.hypot(x, z)
    dish = np.maximum(r - 0.255, np.abs(y - 0.03) - 0.09)
    dish = smax(dish, -np.maximum(r - 0.22, -(y - 0.09)), 0.01)     # recessed face
    ang = np.arctan2(z, x)
    spokes = np.maximum.reduce([np.abs(np.sin(ang * 3)) * r - 0.035, r - 0.23, np.abs(y - 0.06) - 0.03])
    hub = np.maximum(r - 0.09, np.abs(y - 0.07) - 0.03)
    d = np.minimum.reduce([dish, spokes, hub])
    # holes between the spokes go through the dish
    holes = np.maximum.reduce([0.045 - np.abs(np.sin(ang * 3)) * r, r - 0.2, r - 0.0 + 0.1 - 0.2])
    d = np.maximum(d, -np.maximum(holes, np.abs(y - 0.03) - 0.2))
    return d


PARTS = {
    "body": (body, (-2.55, -1.08, 0.25), (2.55, 1.08, 1.95), 0.011, 70000, "Car_Paint"),
    "glass": (glass, (-2.4, -1.0, 1.05), (1.0, 1.0, 1.9), 0.006, 8000, "Car_Glass"),
    "trim": (trim, (-2.6, -1.25, 0.3), (2.6, 1.25, 1.95), 0.011, 40000, "Car_Trim"),
    "lights": (lights, (2.2, -1.0, 0.75), (2.5, 1.0, 1.1), 0.006, 3000, "Car_Light"),
    "tails": (tails, (-2.5, -1.0, 0.75), (-2.25, 1.0, 1.25), 0.006, 2000, "Car_Tail"),
    "tire": (tire, (-0.42, -0.2, -0.42), (0.42, 0.2, 0.42), 0.005, 16000, "Car_Tire"),
    "rim": (rim, (-0.27, -0.14, -0.27), (0.27, 0.16, 0.27), 0.004, 8000, "Car_Rim"),
}


# ============================================================================================ meshing helpers
def build(name):
    fn, lo, hi, vox, _t, _m = PARTS[name]
    f = os.path.join(CACHE, name + ".npz")
    if os.path.exists(f) and not REBUILD:
        z = np.load(f)
        return z["v"], z["q"]
    v, q = S.mesh_sdf(fn, lo, hi, vox)
    np.savez_compressed(f, v=v, q=q)
    print(f"CAR part {name}: {len(v)} verts")
    return v, q


def mesh_object(name, v, q, target, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata(v.tolist(), [], q.tolist())
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ntri = sum(len(p.vertices) - 2 for p in me.polygons)
    if ntri > target:
        m = ob.modifiers.new("dec", "DECIMATE")
        m.ratio = target / ntri
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier="dec")
    for poly in me.polygons:
        poly.use_smooth = True
    assign(ob, mat)
    return ob


def assign(ob, mat):
    m = bpy.data.materials.get(mat) or bpy.data.materials.new(mat)
    c = MATERIALS[mat]["v"]["Color"]
    m.diffuse_color = (c[0] ** 0.45, c[1] ** 0.45, c[2] ** 0.45, 1)
    ob.data.materials.clear()
    ob.data.materials.append(m)


def tube(name, pts, r, mat, seg=12):
    """polyline of cylinders with ball joints"""
    obs = []
    for a, b in zip(pts[:-1], pts[1:]):
        a, b = Vector(a), Vector(b)
        d = b - a
        bpy.ops.mesh.primitive_cylinder_add(vertices=seg, radius=r, depth=d.length, location=(a + b) / 2)
        o = bpy.context.active_object
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = d.to_track_quat("Z", "Y")
        obs.append(o)
    for pnt in pts[1:-1]:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=r, location=pnt)
        obs.append(bpy.context.active_object)
    return join(name, obs, mat)


def join(name, obs, mat):
    for o in obs:
        o.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.context.view_layer.objects.active = obs[0]
    for o in obs:
        o.select_set(True)
    bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.select_all(action="DESELECT")
    for poly in o.data.polygons:
        poly.use_smooth = True
    assign(o, mat)
    return o


def cube(loc, size, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.scale = size
    bev = o.modifiers.new("b", "BEVEL")
    bev.width = min(size) * 0.18
    bev.segments = 2
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier="b")
    return o


def cylinder(loc, r, depth, rot=(0, 0, 0), seg=16):
    bpy.ops.mesh.primitive_cylinder_add(vertices=seg, radius=r, depth=depth, location=loc, rotation=rot)
    return bpy.context.active_object


# ============================================================================================ vertex colours (stripes, mud)
def paint(ob, kind):
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    P = co.reshape(-1, 3) + np.array(ob.location)
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    col = np.zeros((n, 4), np.float32)
    if kind == "body":
        # orange side stripe that kicks up over the rear wheel, twin hood stripes
        stripe = (np.abs(z - (0.74 + 0.09 * np.clip((-x - 0.6) / 0.6, 0, 1))) < 0.05) & (np.abs(y) > 0.85)
        hood = (z > 1.0) & (x > 0.85) & ((np.abs(np.abs(y) - 0.16) < 0.06))
        roof = (z > 1.75) & (np.abs(np.abs(y) - 0.16) < 0.06)
        col[:, 0] = (stripe | hood | roof).astype(np.float32)
        rng = np.random.default_rng(3)
        mud = np.clip((0.95 - z) / 0.5, 0, 1) ** 1.3
        # spatter behind the wheels
        for wx, wy, wr in WHEELS:
            dd = np.hypot(x - (wx - 0.55), z - 0.55)
            mud = np.maximum(mud, np.clip(1.0 - dd / 0.7, 0, 1) * (np.sign(y) == np.sign(wy)))
        noise = S.noise3(P.astype(np.float32), 3.0, seed=4, octaves=3)
        col[:, 3] = np.clip(mud * (0.75 + 0.45 * noise), 0, 1)
    layer = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    layer.data.foreach_set("color", col.ravel())


def uv_cube(ob):
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.cube_project(cube_size=1.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.select_set(False)


# ============================================================================================ main
def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body_objs = []
    for name in ("body", "glass", "trim", "lights", "tails"):
        v, q = build(name)
        o = mesh_object("Car_" + name, v, q, PARTS[name][4], PARTS[name][5])
        body_objs.append(o)
    paint(body_objs[0], "body")
    # bull bar
    bb = []
    for s in (1, -1):
        bb.append(tube("bb", [(2.5, s * 0.62, 0.48), (2.58, s * 0.62, 0.8), (2.5, s * 0.5, 1.02), (2.5, 0.0, 1.04)], 0.032, "Car_Metal"))
    bb.append(tube("bb", [(2.58, 0.62, 0.8), (2.58, -0.62, 0.8)], 0.028, "Car_Metal"))
    body_objs.append(join("Car_bullbar", bb, "Car_Metal"))
    # roof rack rails and the instrument mast
    rails = []
    for s in (1, -1):
        rails.append(tube("r", [(0.4, s * 0.8, 1.83), (0.42, s * 0.8, 1.93), (-2.0, s * 0.8, 1.93), (-2.02, s * 0.8, 1.83)], 0.02, "Car_Trim"))
    for xx in (0.3, -0.6, -1.5):
        rails.append(tube("r", [(xx, 0.8, 1.93), (xx, -0.8, 1.93)], 0.018, "Car_Trim"))
    body_objs.append(join("Car_rails", rails, "Car_Trim"))
    gear = []
    # light bar at the front of the rack
    gear.append(cube((0.42, 0, 1.99), (0.12, 1.3, 0.09)))
    # mast with anemometer cups and vane at the back
    gear.append(cylinder((-1.75, 0.45, 2.35), 0.022, 0.85))
    gear.append(cylinder((-1.75, 0.45, 2.78), 0.035, 0.06))
    for k in range(3):
        a = k * 2 * math.pi / 3
        arm_end = (-1.75 + 0.16 * math.cos(a), 0.45 + 0.16 * math.sin(a), 2.8)
        gear.append(tube("arm", [(-1.75, 0.45, 2.8), arm_end], 0.006, "Car_Trim"))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.04, location=arm_end)
        cup = bpy.context.active_object
        cup.scale = (1, 1, 0.8)
        gear.append(cup)
    gear.append(tube("vane", [(-1.75, 0.45, 2.62), (-1.45, 0.45, 2.62)], 0.008, "Car_Trim"))
    gear.append(cube((-1.47, 0.45, 2.66), (0.14, 0.012, 0.12)))
    # GPS / radio domes and antennas
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.09, location=(-0.5, -0.4, 1.95))
    dome = bpy.context.active_object
    dome.scale = (1, 1, 0.55)
    gear.append(dome)
    for xx, yy, h in ((-1.2, -0.55, 0.9), (-0.9, 0.6, 0.6), (-1.95, -0.6, 1.1)):
        gear.append(cylinder((xx, yy, 1.95 + h / 2), 0.006, h, seg=6))
    # camera / instrument box
    gear.append(cube((-1.1, 0.1, 2.0), (0.35, 0.3, 0.14)))
    body_objs.append(join("Car_gear", gear, "Car_Trim"))
    # light bar lenses (amber outer, white inner)
    lens = [cube((0.485, k * 0.16 - 0.48, 1.99), (0.02, 0.12, 0.05)) for k in range(7)]
    body_objs.append(join("Car_lightbar", lens, "Car_Amber"))
    # interior: seats, dash, steering wheel
    inner = []
    for s in (1, -1):
        inner.append(cube((-0.05, s * 0.42, 0.95), (0.55, 0.5, 0.18)))
        inner.append(cube((-0.32, s * 0.42, 1.28), (0.14, 0.5, 0.6), rot=(0, math.radians(-12), 0)))
    inner.append(cube((-1.0, 0, 0.95), (0.55, 1.5, 0.18)))
    inner.append(cube((-1.25, 0, 1.25), (0.14, 1.5, 0.55)))
    inner.append(cube((0.62, 0, 1.12), (0.4, 1.7, 0.2)))
    inner.append(cube((0.0, 0, 0.6), (3.6, 1.7, 0.05)))
    bpy.ops.mesh.primitive_torus_add(major_radius=0.19, minor_radius=0.018, location=(0.3, 0.42, 1.24), rotation=(0, math.radians(65), 0))
    inner.append(bpy.context.active_object)
    inner.append(cylinder((0.42, 0.42, 1.18), 0.03, 0.35, rot=(0, math.radians(65), 0)))
    body_objs.append(join("Car_interior", inner, "Car_Interior"))
    for o in body_objs:
        uv_cube(o)
        if "Col" not in o.data.color_attributes:
            layer = o.data.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    # wheel
    wheel_objs = []
    for name in ("tire", "rim"):
        v, q = build(name)
        wheel_objs.append(mesh_object("Wheel_" + name, v, q, PARTS[name][4], PARTS[name][5]))
    for o in wheel_objs:
        uv_cube(o)
        o.data.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    export(body_objs, "SM_Chaser_Body")
    export(wheel_objs, "SM_Chaser_Wheel")
    seat = {"driver_seat": [0.0, 0.42, 0.95], "wheels": WHEELS, "wheel_radius": WR, "wheelbase": WB, "track": TRACK}
    json.dump({"materials": MATERIALS, "parts": ["SM_Chaser_Body", "SM_Chaser_Wheel"], "layout": seat},
              open(os.path.join(OUT, "car.json"), "w"), indent=1)
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in body_objs + wheel_objs)
    print(f"CAR exported, {tris} triangles")
    if "preview" in ARGS:
        preview(body_objs, wheel_objs)


def export(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, name + ".fbx"), use_selection=True, object_types={"MESH"},
                             mesh_smooth_type="FACE", apply_scale_options="FBX_SCALE_ALL", colors_type="LINEAR")


def preview(body_objs, wheel_objs):
    # place wheel copies for the picture
    for wx, wy, wr in WHEELS:
        for o in wheel_objs:
            c = o.copy()
            c.data = o.data
            bpy.context.scene.collection.objects.link(c)
            c.location = (wx, wy, wr)
            if wy < 0:
                c.rotation_euler = (0, 0, math.pi)
    for o in wheel_objs:
        o.hide_render = True
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light = "STUDIO"
    sh.color_type = "MATERIAL"
    sh.show_cavity = True
    sh.show_shadows = True
    sc.world = bpy.data.worlds.new("w")
    sc.world.color = (0.55, 0.58, 0.62)
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    for k, (eye, at) in {"front34": ((6.5, -4.5, 2.2), (0, 0, 1.0)), "rear34": ((-6.0, 4.8, 2.6), (0, 0, 1.0)),
                         "side": ((0.0, -8.0, 1.3), (0, 0, 1.0))}.items():
        cam.location = eye
        cam.rotation_euler = (Vector(at) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = 40
        sc.render.filepath = os.path.join(OUT, f"preview_{k}.png")
        bpy.ops.render.render(write_still=True)


main()
