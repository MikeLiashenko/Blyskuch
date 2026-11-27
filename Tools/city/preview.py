"""Blender preview of the hand-made city pieces (Cycles, golden hour).

  blender -b --factory-startup -P Tools/city/preview.py -- [shots=ext,int,kit] [samples=128] [res=1920x1080]

Renders to Saved/AutoShots/city_<shot>.png and saves RawAssets/City/preview.blend.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import house  # noqa: E402
import mats  # noqa: E402
import palm  # noqa: E402
import props  # noqa: E402
from kit import MB, rng  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ARGS = dict(a.split("=", 1) for a in (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []) if "=" in a)
SHOTS = ARGS.get("shots", "ext,int,kit").split(",")
SAMPLES = int(ARGS.get("samples", "128"))
RES = [int(v) for v in ARGS.get("res", "1920x1080").split("x")]
OUT = os.path.join(ROOT, "Saved", "AutoShots")
PHM = os.path.join(ROOT, "RawAssets", "PolyHaven", "models")


def clear():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)


def import_gltf(name):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(PHM, name, f"{name}_2k.gltf"))
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    for o in new:
        o.hide_render = True
        o.hide_viewport = True
    return meshes


def _in(node, name):
    return [i for i in node.inputs if i.name == name and i.enabled][0]


def scatter(target, sources, density, seed, scale=(0.8, 1.3), name="Scatter"):
    """Geometry-nodes instancing of 'sources' (objects) over target's top faces."""
    coll = bpy.data.collections.new(name + "_Src")
    for s in sources:
        coll.objects.link(s)
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes
    L = ng.links
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")
    dist = N.new("GeometryNodeDistributePointsOnFaces")
    dist.inputs["Density"].default_value = density
    dist.inputs["Seed"].default_value = seed
    ci = N.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = coll
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    inst = N.new("GeometryNodeInstanceOnPoints")
    inst.inputs["Pick Instance"].default_value = True
    rnd_i = N.new("FunctionNodeRandomValue")
    rnd_i.data_type = "INT"
    _in(rnd_i, "Max").default_value = 100
    rnd_r = N.new("FunctionNodeRandomValue")
    rnd_r.data_type = "FLOAT_VECTOR"
    _in(rnd_r, "Min").default_value = (0, 0, 0)
    _in(rnd_r, "Max").default_value = (0, 0, 6.283)
    rnd_s = N.new("FunctionNodeRandomValue")
    rnd_s.data_type = "FLOAT"
    _in(rnd_s, "Min").default_value = scale[0]
    _in(rnd_s, "Max").default_value = scale[1]
    # only faces pointing up
    nrm = N.new("GeometryNodeInputNormal")
    sep = N.new("ShaderNodeSeparateXYZ")
    cmp = N.new("FunctionNodeCompare")
    cmp.data_type = "FLOAT"
    cmp.operation = "GREATER_THAN"
    cmp.inputs[1].default_value = 0.7
    L.new(nrm.outputs[0], sep.inputs[0])
    L.new(sep.outputs[2], cmp.inputs[0])
    L.new(cmp.outputs[0], dist.inputs["Selection"])
    L.new(gi.outputs[0], dist.inputs["Mesh"])
    L.new(dist.outputs["Points"], inst.inputs["Points"])
    L.new(ci.outputs[0], inst.inputs["Instance"])
    L.new(_out(rnd_i), inst.inputs["Instance Index"])
    L.new(_out(rnd_r), inst.inputs["Rotation"])
    L.new(_out(rnd_s), inst.inputs["Scale"])
    join = N.new("GeometryNodeJoinGeometry")
    L.new(gi.outputs[0], join.inputs[0])
    L.new(inst.outputs[0], join.inputs[0])
    L.new(join.outputs[0], go.inputs[0])
    md = target.modifiers.new(name, "NODES")
    md.node_group = ng


def rsub(rects, e):
    """Subtract rectangle e from a list of rectangles (x0, y0, x1, y1)."""
    out = []
    for r in rects:
        if e[2] <= r[0] or e[0] >= r[2] or e[3] <= r[1] or e[1] >= r[3]:
            out.append(r)
            continue
        if e[0] > r[0]:
            out.append((r[0], r[1], e[0], r[3]))
        if e[2] < r[2]:
            out.append((e[2], r[1], r[2], r[3]))
        xa, xb = max(r[0], e[0]), min(r[2], e[2])
        if e[1] > r[1]:
            out.append((xa, r[1], xb, e[1]))
        if e[3] < r[3]:
            out.append((xa, e[3], xb, r[3]))
    return [r for r in out if r[2] - r[0] > 0.02 and r[3] - r[1] > 0.02]


def wx(h, lx):
    return h["x"] + h["info"]["width"] - lx if h["mirror"] else h["x"] + lx


def wrect(h, r):
    a, b = wx(h, r[0]), wx(h, r[2])
    return (min(a, b), r[1], max(a, b), r[3])


def site(coll, houses):
    x0 = min(h["x"] for h in houses) - 30
    x1 = max(h["x"] + h["info"]["width"] for h in houses) + 30
    drives, paths, beds, porches, foot = [], [], [], [], []
    for h in houses:
        inf = h["info"]
        drives.append(wrect(h, (inf["gx0"] + 0.3, -10.95, inf["gx0"] + inf["GW"] - 0.3, inf["gy0"])))
        dc = inf["door_x"]
        paths.append((wrect(h, (dc - 0.65, -8.1, dc + 0.65, inf["path_y"])), "Concrete" if inf["style"] == "modern" else "Pavers"))
        for r in inf["porch"]:
            porches.append(wrect(h, r))
        foot.append(wrect(h, (-0.1, -0.1, inf["W"] + inf["GW"] + 0.1, max(inf["D"], inf["gy0"] + inf["GD"]) + 0.1)))
        pr = inf["porch"][0]
        for a, b in ((-0.6, pr[0] - 0.15), (pr[2] + 0.15, inf["W"] - 0.4)):
            if b - a > 0.8:
                beds.append(wrect(h, (a, -1.5, b, 0.0)))
    mb = MB("Site")
    mb.box(x0, -26, -0.05, x1, -11.15, 0.0, "Asphalt")
    mb.tint((0.85, 0.85, 0.85))
    x = x0
    while x < x1:
        mb.box(x + 0.005, -11.15, 0.0, x + 1.495, -10.95, 0.15, "Concrete")
        x += 1.5
    mb.tint((1, 1, 1))
    x = x0
    while x < x1:
        c = x + 0.75
        if not any(d[0] < c < d[2] for d in drives):
            mb.box(x + 0.005, -9.6, 0.0, x + 1.495, -8.1, 0.13, "Concrete")
        x += 1.5
    for d in drives:
        mb.box(d[0], d[1], 0.0, d[2], d[3], 0.12, "Concrete")
    for (r, m) in paths:
        mb.box(r[0], r[1], 0.0, r[2], r[3], 0.115, m)
    mb.tint((0.9, 0.75, 0.2))
    x = x0
    while x < x1:
        mb.box(x, -18.65, 0.0, x + 3.0, -18.5, 0.004, "TrimWhite")
        x += 5.0
    mb.tint((1, 1, 1))
    so = mb.build(coll, bevel=0.01)
    excl = drives + [r for r, m in paths] + beds + porches
    front = [(x0, -10.95, x1, -9.6), (x0, -8.1, x1, 0.0)]
    for e in excl:
        front = rsub(front, e)
    lawn = MB("Lawn")
    for r in front:
        lawn.box(r[0], r[1], -0.05, r[2], r[3], 0.1, "Lawn")
    lo = lawn.build(coll)
    g = MB("Ground")
    g.box(-3000, -3000, -0.4, 3000, 1300, -0.06, "Dirt")
    g.build(coll)
    bm = MB("Beds")
    for r in beds:
        bm.box(r[0], r[1], 0.0, r[2], r[3], 0.115, "Mulch")
    bm.build(coll)
    backr = [(x0, 0.0, x1, 30.0)]
    for e in foot + drives:
        backr = rsub(backr, e)
    back = MB("Backyard")
    for r in backr:
        back.box(r[0], r[1], -0.05, r[2], r[3], 0.1, "Lawn")
    bo = back.build(coll)
    return so, lo, bo, beds, drives


def _out(node):
    return [o for o in node.outputs if o.enabled][0]


def sky_and_sun(sun_xy=(-0.72, -0.7), elev=8.0):
    dx, dy = sun_xy
    ln = math.hypot(dx, dy)
    dx, dy = dx / ln, dy / ln
    w = bpy.data.worlds.new("Sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    N, L = nt.nodes, nt.links
    sky = N.new("ShaderNodeTexSky")
    for t in ("MULTIPLE_SCATTERING", "SINGLE_SCATTERING", "NISHITA"):
        try:
            sky.sky_type = t
            break
        except Exception:
            pass
    sky.sun_disc = True
    sky.sun_size = math.radians(1.2)
    sky.sun_intensity = 0.4
    sky.sun_elevation = math.radians(elev)
    sky.sun_rotation = math.atan2(dx, dy)
    sky.air_density = 1.8
    sky.aerosol_density = 4.0
    # cloud layer: project the view direction onto a plane high above, fbm noise -> coverage
    tc = N.new("ShaderNodeTexCoord")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Generated"], sep.inputs[0])
    zc = N.new("ShaderNodeMath"); zc.operation = "MAXIMUM"; zc.inputs[1].default_value = 0.03
    L.new(sep.outputs[2], zc.inputs[0])
    du = N.new("ShaderNodeMath"); du.operation = "DIVIDE"
    dv = N.new("ShaderNodeMath"); dv.operation = "DIVIDE"
    L.new(sep.outputs[0], du.inputs[0]); L.new(zc.outputs[0], du.inputs[1])
    L.new(sep.outputs[1], dv.inputs[0]); L.new(zc.outputs[0], dv.inputs[1])
    cb = N.new("ShaderNodeCombineXYZ")
    L.new(du.outputs[0], cb.inputs[0]); L.new(dv.outputs[0], cb.inputs[1])
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.9, 2.2, 1.0)
    mp.inputs["Location"].default_value = (3.1, 7.7, 0.0)
    L.new(cb.outputs[0], mp.inputs[0])
    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1.4
    nz.inputs["Detail"].default_value = 12.0
    nz.inputs["Roughness"].default_value = 0.62
    nz.inputs["Distortion"].default_value = 0.4
    L.new(mp.outputs[0], nz.inputs["Vector"])
    cov = N.new("ShaderNodeMapRange")
    cov.inputs["From Min"].default_value = 0.5
    cov.inputs["From Max"].default_value = 0.68
    L.new(nz.outputs["Fac"], cov.inputs["Value"])
    hz = N.new("ShaderNodeMapRange")
    hz.inputs["From Min"].default_value = 0.02
    hz.inputs["From Max"].default_value = 0.22
    L.new(sep.outputs[2], hz.inputs["Value"])
    mask = N.new("ShaderNodeMath"); mask.operation = "MULTIPLY"
    L.new(cov.outputs[0], mask.inputs[0]); L.new(hz.outputs[0], mask.inputs[1])
    # cloud colour: hot near the sun, pink-violet away from it
    dot = N.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
    ce, se = math.cos(math.radians(elev)), math.sin(math.radians(elev))
    dot.inputs[1].default_value = (dx * ce, dy * ce, se)
    L.new(tc.outputs["Generated"], dot.inputs[0])
    sun_r = N.new("ShaderNodeMapRange")
    sun_r.inputs["From Min"].default_value = -0.6
    sun_r.inputs["From Max"].default_value = 1.0
    L.new(_out(dot), sun_r.inputs["Value"])
    ramp = N.new("ShaderNodeValToRGB")
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, (0.16, 0.1, 0.2, 1)
    e[1].position, e[1].color = 1.0, (2.6, 1.3, 0.45, 1)
    mid = e.new(0.55); mid.color = (0.75, 0.32, 0.38, 1)
    m2 = e.new(0.85); m2.color = (1.6, 0.75, 0.38, 1)
    L.new(sun_r.outputs[0], ramp.inputs[0])
    # darker thick cores
    core = N.new("ShaderNodeMapRange")
    core.inputs["From Min"].default_value = 0.6
    core.inputs["From Max"].default_value = 0.85
    core.inputs["To Min"].default_value = 1.0
    core.inputs["To Max"].default_value = 0.55
    L.new(nz.outputs["Fac"], core.inputs["Value"])
    shade = N.new("ShaderNodeMix"); shade.data_type = "RGBA"; shade.blend_type = "MULTIPLY"
    shade.inputs["Factor"].default_value = 1.0
    L.new(ramp.outputs[0], shade.inputs[6])
    cc = N.new("ShaderNodeCombineColor")
    L.new(core.outputs[0], cc.inputs[0]); L.new(core.outputs[0], cc.inputs[1]); L.new(core.outputs[0], cc.inputs[2])
    L.new(cc.outputs[0], shade.inputs[7])
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"
    L.new(mask.outputs[0], mix.inputs["Factor"])
    L.new(sky.outputs[0], mix.inputs[6])
    L.new(shade.outputs[2], mix.inputs[7])
    bg = N.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.25
    out = N.new("ShaderNodeOutputWorld")
    L.new(mix.outputs[2], bg.inputs[0])
    L.new(bg.outputs[0], out.inputs[0])
    ld = bpy.data.lights.new("Sun", "SUN")
    ld.energy = 7.0
    ld.color = (1.0, 0.66, 0.4)
    ld.angle = math.radians(0.8)
    so = bpy.data.objects.new("Sun", ld)
    bpy.context.scene.collection.objects.link(so)
    so.rotation_euler = (math.radians(90 - elev), 0.0, math.atan2(dx, -dy))


def haze(density=0.0008, size=(2400, 2400, 160)):
    me = bpy.data.meshes.new("Haze")
    sx, sy, sz = size
    me.from_pydata([(x, y, z) for z in (-1, sz) for y in (-sy / 2, sy / 2) for x in (-sx / 2, sx / 2)], [],
                   [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (3, 2, 6, 7), (2, 0, 4, 6), (1, 3, 7, 5)])
    ob = bpy.data.objects.new("Haze", me)
    bpy.context.scene.collection.objects.link(ob)
    m = bpy.data.materials.new("HazeVol")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    v = nt.nodes.new("ShaderNodeVolumePrincipled")
    v.inputs["Density"].default_value = density
    v.inputs["Color"].default_value = (0.9, 0.8, 0.85, 1)
    v.inputs["Anisotropy"].default_value = 0.55
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(v.outputs[0], o.inputs["Volume"])
    me.materials.append(m)
    return ob


def aerial(m, falloff, col=(0.5, 0.34, 0.33), strength=1.0):
    """Fake aerial perspective: blend the surface toward a glowing haze colour with camera distance."""
    nt = m.node_tree
    out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    surf = out.inputs["Surface"].links[0].from_socket
    cam = nt.nodes.new("ShaderNodeCameraData")
    mr = nt.nodes.new("ShaderNodeMath"); mr.operation = "DIVIDE"; mr.inputs[1].default_value = falloff
    nt.links.new(cam.outputs["View Distance"], mr.inputs[0])
    ex = nt.nodes.new("ShaderNodeMath"); ex.operation = "EXPONENT"
    ng = nt.nodes.new("ShaderNodeMath"); ng.operation = "MULTIPLY"; ng.inputs[1].default_value = -1.0
    nt.links.new(mr.outputs[0], ng.inputs[0]); nt.links.new(ng.outputs[0], ex.inputs[0])
    inv = nt.nodes.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    nt.links.new(ex.outputs[0], inv.inputs[1])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*col, 1)
    em.inputs["Strength"].default_value = strength
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(inv.outputs[0], mix.inputs[0])
    nt.links.new(surf, mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return m


def suburb(coll, bushes):
    """Distant neighbourhood: tree canopies and little tiled houses scattered on the plain behind."""
    hm = MB("FarHouseSrc")
    hm.tint((1.0, 0.93, 0.85))
    hm.box(-5, -4, 0, 5, 4, 3.2, "Stucco")
    hm.tint((1, 1, 1))
    hm.face([(-5.5, -4.6, 3.0), (5.5, -4.6, 3.0), (5.5, 0, 5.2), (-5.5, 0, 5.2)], "Clay")
    hm.face([(5.5, 4.6, 3.0), (-5.5, 4.6, 3.0), (-5.5, 0, 5.2), (5.5, 0, 5.2)], "Clay")
    hsrc = hm.build(coll)
    hsrc.hide_render = True
    hsrc.hide_viewport = True
    pl = MB("SuburbPlain")
    pl.box(-6000, 45, -0.3, 6000, 900, 0.0, "Lawn")
    po = pl.build(coll)
    scatter(po, bushes, 0.0025, 21, (2.5, 4.5), "FarTrees")
    scatter(po, [hsrc], 0.004, 22, (0.8, 1.3), "FarHouses")
    for m in ("Lawn",):
        pass
    return po


def hills(coll):
    """Distant dry hills behind the neighbourhood (read through the haze)."""
    import random
    R = random.Random(9)
    nx, ny = 220, 90
    x0, x1, y0, y1 = -6000, 6000, 700, 6000
    verts, faces = [], []
    from mathutils import noise
    for j in range(ny + 1):
        for i in range(nx + 1):
            x = x0 + (x1 - x0) * i / nx
            y = y0 + (y1 - y0) * j / ny
            t = (y - y0) / (y1 - y0)
            n1 = noise.fractal(Vector((x / 2200, y / 2200, 0.3)), 1.0, 2.0, 6) * 0.5 + 0.5
            ramp = min(1.0, t * 2.2) ** 1.5
            hgt = max(0.0, n1) ** 1.6 * 620 * ramp + t * 260
            verts.append((x, y, hgt - 5))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    me = bpy.data.meshes.new("Hills")
    me.from_pydata(verts, [], faces)
    for p in me.polygons:
        p.use_smooth = True
    uv = me.uv_layers.new(name="UVMap")
    for lp in me.loops:
        co = me.vertices[lp.vertex_index].co
        uv.data[lp.index].uv = (co.x, co.y)
    me.materials.append(aerial(bpy.data.materials["HillDry"], 2600.0))
    ob = bpy.data.objects.new("Hills", me)
    coll.objects.link(ob)
    return ob


def camera(name, loc, target, lens):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.05
    cd.clip_end = 20000.0
    ob = bpy.data.objects.new(name, cd)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    d = Vector(target) - Vector(loc)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return ob


def render_setup():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for dev in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = dev
            prefs.get_devices()
            ok = False
            for d in prefs.devices:
                d.use = d.type == dev
                ok = ok or d.use
            if ok:
                sc.cycles.device = "GPU"
                print("render device", dev)
                break
        except Exception as e:
            print("device", dev, e)
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 8
    sc.cycles.transparent_max_bounces = 16
    sc.render.resolution_x, sc.render.resolution_y = RES
    sc.render.resolution_percentage = 100
    vs = sc.view_settings
    try:
        vs.view_transform = "AgX"
        for lk in ("AgX - Punchy", "Punchy", "AgX - Medium High Contrast", "Medium High Contrast"):
            try:
                vs.look = lk
                break
            except Exception:
                pass
    except Exception as e:
        print("colour", e)
    vs.exposure = 0.25
    print("colour", vs.view_transform, vs.look)


STREET = [("modern", 7, False), ("ranch", 2, True), ("spanish", 1, False), ("monterey", 3, True),
          ("modern", 4, False), ("spanish", 5, True), ("ranch", 6, False), ("monterey", 8, True)]
HERO = 2


def room_cam(h, kind, name, lvl=0, which=0, lens=16):
    rooms = [r for r in h["info"]["rooms"] if r["kind"] == kind and r["lvl"] == lvl]
    if not rooms:
        return None
    r = rooms[min(which, len(rooms) - 1)]
    ix0, iy0, ix1, iy1 = r["inner"]
    zf = r["zf"]
    if kind == "living":
        p, t = (ix1 - 0.35, iy0 + 0.45, zf + 1.45), (ix0 + 0.2, (iy0 + iy1) * 0.58, zf + 1.05)
    elif kind == "kitchen":
        p, t = (ix1 - 0.3, iy0 + 0.35, zf + 1.6), (ix0 + (ix1 - ix0) * 0.3, iy1, zf + 0.95)
    elif kind == "dining":
        p, t = (ix1 - 0.3, iy1 - 0.35, zf + 1.55), (ix0 + 0.3, iy0 + 0.3, zf + 0.9)
    else:
        p, t = (ix0 + 0.3, iy0 + 0.3, zf + 1.6), (ix1, iy1, zf + 0.6)
        dr = [o for o in r["ops"] if o[5] == "door"]
        if dr:
            sd, a, b = dr[0][0], dr[0][1], dr[0][2]
            al = (a + b) * 0.5
            p = {"S": (al, iy0 + 1.05), "N": (al, iy1 - 1.05), "W": (ix0 + 1.05, al), "E": (ix1 - 1.05, al)}[sd] + (zf + 1.6,)
            cx, cy = (ix0 + ix1) * 0.5, (iy0 + iy1) * 0.5
            t = (p[0] + (cx - p[0]) * 2.0, p[1] + (cy - p[1]) * 2.0, zf + 0.7)
    p = (wx(h, p[0]), p[1], p[2])
    t = (wx(h, t[0]), t[1], t[2])
    return camera(name, p, t, lens)


def main():
    clear()
    mats.make_all()
    coll = bpy.context.scene.collection
    houses = []
    for style, seed, mirror in STREET:
        obs, lights, inf = house.build(coll, style, seed)
        houses.append(dict(obs=obs, lights=lights, info=inf, mirror=mirror, style=style))
        print("built", style, seed, inf["W"], inf["D"], flush=True)
    R = rng(11)
    # lay the lots out left -> right with the hero at x = 0
    houses[HERO]["x"] = 0.0
    for i in range(HERO + 1, len(houses)):
        houses[i]["x"] = houses[i - 1]["x"] + houses[i - 1]["info"]["width"] + R.uniform(4.5, 7.0)
    for i in range(HERO - 1, -1, -1):
        houses[i]["x"] = houses[i + 1]["x"] - houses[i]["info"]["width"] - R.uniform(4.5, 7.0)
    lamps = []
    for h in houses:
        W = h["info"]["width"]
        x = h["x"]
        for o in h["obs"]:
            if o.parent is None:
                if h["mirror"]:
                    o.scale.x = -1.0
                    o.location.x = x + W - o.location.x
                    o.rotation_euler.z = -o.rotation_euler.z
                else:
                    o.location.x += x
        for (p, wts) in h["lights"]:
            lamps.append(((wx(h, p[0]), p[1], p[2]), wts))
    for (p, wts) in lamps:
        ld = bpy.data.lights.new("Lantern", "POINT")
        ld.energy = wts
        ld.color = (1.0, 0.72, 0.42)
        lo = bpy.data.objects.new("Lantern", ld)
        lo.visible_camera = False
        lo.visible_transmission = False
        coll.objects.link(lo)
        lo.location = p
    so, lawn, back, beds, drives = site(coll, houses)
    hills(coll)
    haze()
    turfs = [palm.turf(f"Turf{i}", coll, seed=300 + i) for i in range(3)]
    for t in turfs:
        t.hide_render = True
        t.hide_viewport = True
    scatter(lawn, turfs, 5.0, 3, (0.95, 1.1), "Grass")
    scatter(back, turfs, 1.5, 4, (0.95, 1.1), "GrassBack")
    xmin = min(h["x"] for h in houses)
    xmax = max(h["x"] + h["info"]["width"] for h in houses)
    props.power_line(coll, [xmin - 20 + 33.0 * k for k in range(int((xmax - xmin + 40) / 33) + 2)], -10.7, R)
    x = xmin - 5
    while x < xmax + 10:
        if not any(d[0] - 1 < x < d[2] + 1 for d in drives):
            props.street_light(coll, x, -10.75, toward=-1.0)
            x += 32.0
        else:
            x += 2.0
    pm = MB("StreetProps")
    for k, h in enumerate(houses):
        inf = h["info"]
        gx = wx(h, inf["gx0"] - 0.9)
        props.mailbox(pm, wx(h, inf["door_x"] + 1.4), -8.6)
        for j, col in enumerate(((0.1, 0.25, 0.12), (0.08, 0.08, 0.09), (0.1, 0.2, 0.45))):
            if (k + j) % 3 == 2:
                continue
            props.trash_bin(pm, gx + (-j * 0.9 if not h["mirror"] else j * 0.9), -11.6, col, rot=R.uniform(-0.2, 0.2))
        if k % 3 == 1:
            props.hydrant(pm, wx(h, inf["width"] * 0.5), -10.2)
    pm.build(coll, bevel=0.005)
    bushes = [palm.bush(f"BushSrc{i}", coll, seed=100 + i, rx=0.55 + 0.15 * i, ry=0.5 + 0.1 * i, rz=0.45 + 0.12 * (i % 2)) for i in range(4)]
    agaves = [palm.agave(f"AgaveSrc{i}", coll, seed=200 + i, size=0.7 + 0.2 * i) for i in range(3)]
    for o in bushes + agaves:
        o.hide_render = True
        o.hide_viewport = True
    suburb(coll, bushes)
    for bi, r in enumerate(beds):
        n = max(1, int((r[2] - r[0]) / 1.1))
        for k in range(n):
            src = bushes[R.randrange(len(bushes))] if (k + bi) % 4 else agaves[R.randrange(len(agaves))]
            ob = bpy.data.objects.new(f"Bush{bi}_{k}", src.data)
            coll.objects.link(ob)
            ob.location = (r[0] + (r[2] - r[0]) * (k + 0.5) / n + R.uniform(-0.15, 0.15), -0.75 + R.uniform(-0.2, 0.2), 0.11)
            ob.rotation_euler = (0, 0, R.uniform(0, 6.28))
    x = xmin - 4
    k = 0
    while x < xmax + 4:
        if not any(d[0] - 1.5 < x < d[2] + 1.5 for d in drives):
            p = palm.fan(f"FanPalm{k}", coll, seed=20 + k, h=R.uniform(14.0, 19.0))
            p.location = (x + R.uniform(-1, 1), -10.3, 0.1)
            k += 1
            x += R.uniform(11, 16)
        else:
            x += 1.5
    for k, h in enumerate(houses):
        if k % 2 == 0:
            inf = h["info"]
            lx = inf["door_x"] - 3.6 if inf["door_x"] > 4.5 else inf["door_x"] + 3.6
            p = palm.queen(f"QueenPalm{k}", coll, seed=40 + k, h=6.5 + R.uniform(0, 2.5))
            p.location = (wx(h, lx), -5.0 + R.uniform(-0.8, 0.8), 0.1)
    for k in range(int((xmax - xmin) / 12) + 2):
        p = palm.fan(f"FanPalmS{k}", coll, seed=60 + k, h=R.uniform(13.0, 20.0))
        p.location = (xmin - 6 + k * 12 + R.uniform(-1.5, 1.5), -28.0, 0.0)
    sky_and_sun()
    render_setup()
    hero = houses[HERO]
    hw = hero["info"]["width"]
    cams = {
        "ext": camera("CamExt", (hw * 0.55 + 9.0, -20.5, 1.65), (hw * 0.3, 0.5, 3.6), 22),
        "ext2": camera("CamExt2", (-22.0, -30.0, 11.0), (8.0, 3.0, 2.5), 22),
        "rev": camera("CamRev", (xmax + 6.0, -14.5, 1.55), (xmax - 40.0, -1.0, 3.8), 26),
    }
    for i, h in enumerate(houses):
        if i == HERO:
            continue
        cx = h["x"] + h["info"]["width"] * 0.5
        tag = f"{h['style']}{i}"
        cams["h_" + tag] = camera("Cam_" + tag, (cx + 6.5, -21.5, 1.7), (cx - 1.0, 1.5, 3.6), 24)
        for kind, lvl in (("living", 0), ("kitchen", 0), ("bed", h["info"]["levels"] - 1), ("dining", 0)):
            c = room_cam(h, kind, f"Cam_{kind}_{tag}", lvl)
            if c:
                cams[f"{kind}_{tag}"] = c
    for kind, lvl in (("living", 0), ("kitchen", 0), ("bed", 0)):
        c = room_cam(hero, kind, f"Cam_{kind}_hero", lvl)
        if c:
            cams[f"{kind}_hero"] = c
    print("cameras:", " ".join(sorted(cams)), flush=True)
    os.makedirs(os.path.join(ROOT, "RawAssets", "City"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, "RawAssets", "City", "preview.blend"))
    sc = bpy.context.scene
    for s in SHOTS:
        if s not in cams:
            continue
        sc.camera = cams[s]
        inside = s.split("_")[0] in ("living", "kitchen", "bed", "dining")
        sc.cycles.samples = SAMPLES * (2 if inside else 1)
        sc.render.filepath = os.path.join(OUT, f"city_{s}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", s, flush=True)

if __name__ == "__main__":
    main()
