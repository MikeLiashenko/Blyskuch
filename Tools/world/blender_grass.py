"""Landscape grass meshes for the world (placed by the landscape grass types of M_World_Landscape).

  blender -b --factory-startup -P Tools/world/blender_grass.py -- <out_dir>

Every clump is real blade geometry (tapered, curved strips), one material slot MI_WGrass. Vertex colour RGB = blade
colour (dark at the root, lighter / straw at the tip), A = height along the blade (0 root .. 1 tip) for the wind.
Normals are bent towards +Z so a clump shades softly like a tuft rather than like flat cards.
"""
import math
import os
import random
import sys

import bpy
import bmesh
from mathutils import Vector

out_dir = sys.argv[sys.argv.index("--") + 1]
os.makedirs(out_dir, exist_ok=True)


def lerp3(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


class Clump:
    def __init__(self, name):
        self.name = name
        self.v, self.n, self.c, self.f = [], [], [], []

    def blade(self, base, height, width, bend, heading, lean_dir, root_col, tip_col, segs=4, twist=0.0):
        """a tapered strip rising from base, bending along lean_dir by `bend` (fraction of height)"""
        side = Vector((-math.sin(heading), math.cos(heading), 0.0))
        lean = Vector((lean_dir[0], lean_dir[1], 0.0))
        rows = []
        for i in range(segs + 1):
            t = i / segs
            # quadratic arc: the blade droops more towards the tip
            p = base + Vector((0, 0, height * (t - 0.35 * bend * t * t))) + lean * (bend * height * t * t)
            w = width * (1.0 - t) ** 0.8 * (0.6 + 0.4 * math.sin(math.pi * min(1.0, t * 1.3 + 0.15)))
            s = side.copy()
            if twist:
                a = twist * t
                s = Vector((side.x * math.cos(a) - lean.x * math.sin(a) * 0.3, side.y * math.cos(a) - lean.y * math.sin(a) * 0.3, 0.0))
                if s.length > 1e-6:
                    s.normalize()
            col = lerp3(root_col, tip_col, t ** 0.8)
            k = len(self.v)
            if i < segs:
                self.v += [p - s * w * 0.5, p + s * w * 0.5]
                self.c += [col + (t,), col + (t,)]
                rows.append((k, k + 1))
            else:
                self.v.append(p)
                self.c.append(col + (1.0,))
                rows.append((k,))
        for a, b in zip(rows[:-1], rows[1:]):
            if len(b) == 2:
                self.f.append((a[0], a[1], b[1], b[0]))
            else:
                self.f.append((a[0], a[1], b[0]))

    def head(self, centre, radius, col, petals=5, tilt=0.3, rnd=None):
        """a tiny flower head: a fan of petals around a centre (A = 1, it sways with the tip)"""
        k0 = len(self.v)
        self.v.append(centre + Vector((0, 0, radius * 0.15)))
        self.c.append((col[0] * 0.6, col[1] * 0.55, col[2] * 0.3, 1.0))
        ring = []
        for p in range(petals * 2):
            a = 2 * math.pi * p / (petals * 2) + (rnd.uniform(0, 1) if rnd else 0)
            r = radius * (1.0 if p % 2 == 0 else 0.45)
            ring.append(len(self.v))
            self.v.append(centre + Vector((math.cos(a) * r, math.sin(a) * r, math.sin(a) * r * tilt)))
            self.c.append(col + (1.0,))
        for i in range(len(ring)):
            self.f.append((k0, ring[i], ring[(i + 1) % len(ring)]))

    def build(self):
        me = bpy.data.meshes.new(self.name)
        me.from_pydata([tuple(v) for v in self.v], [], self.f)
        me.update()
        ca = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
        for i, c in enumerate(self.c):
            ca.data[i].color = c
        # soft tuft shading: normals bent towards up
        nrm = []
        for poly in me.polygons:
            fn = poly.normal.copy()
            if fn.z < 0:
                fn = -fn
            for li in poly.loop_indices:
                v = me.vertices[me.loops[li].vertex_index].co
                out = Vector((v.x, v.y, 0.0))
                if out.length > 1e-4:
                    out.normalize()
                nn = (fn * 0.35 + Vector((0, 0, 1)) * 0.75 + out * 0.25).normalized()
                nrm.append(nn)
        me.normals_split_custom_set(nrm)
        me.materials.append(bpy.data.materials.get("MI_WGrass") or bpy.data.materials.new("MI_WGrass"))
        ob = bpy.data.objects.new(self.name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


GREEN_ROOT = (0.035, 0.07, 0.018)
GREEN_TIP = (0.16, 0.27, 0.06)
YELLOW_TIP = (0.34, 0.32, 0.10)
STRAW_ROOT = (0.16, 0.13, 0.06)
STRAW_TIP = (0.55, 0.45, 0.24)


def tuft(name, seed, n, h0, h1, w0, w1, rad, bend, root, tips, seed_heads=0, flowers=None, segs=4):
    rnd = random.Random(seed)
    C = Clump(name)
    for _ in range(n):
        a = rnd.uniform(0, 2 * math.pi)
        r = rad * math.sqrt(rnd.uniform(0, 1))
        base = Vector((math.cos(a) * r, math.sin(a) * r, -0.02))
        out = (math.cos(a), math.sin(a))
        ld = rnd.uniform(-0.8, 0.8)
        lean = (out[0] * math.cos(ld) - out[1] * math.sin(ld), out[0] * math.sin(ld) + out[1] * math.cos(ld))
        h = rnd.uniform(h0, h1)
        tip = tips[rnd.randrange(len(tips))]
        tip = lerp3(tip, (tip[0] * 1.2, tip[1] * 1.15, tip[2] * 1.1), rnd.uniform(0, 1))
        rc = lerp3(root, (root[0] * 1.3, root[1] * 1.2, root[2] * 1.1), rnd.uniform(0, 1))
        C.blade(base, h, rnd.uniform(w0, w1), bend * rnd.uniform(0.5, 1.3) * (r / rad * 0.7 + 0.3), rnd.uniform(0, math.pi),
                lean, rc, tip, segs=segs, twist=rnd.uniform(-1.2, 1.2))
    for _ in range(seed_heads):
        # thin stalk with a seed head (an elongated cluster of tiny strips)
        a = rnd.uniform(0, 2 * math.pi)
        base = Vector((math.cos(a) * rad * 0.4, math.sin(a) * rad * 0.4, -0.02))
        h = h1 * rnd.uniform(1.1, 1.45)
        C.blade(base, h, 0.006, 0.12, rnd.uniform(0, math.pi), (math.cos(a), math.sin(a)), STRAW_ROOT, STRAW_TIP, segs=4)
        top = base + Vector((math.cos(a) * 0.12 * h * 0.8, math.sin(a) * 0.12 * h * 0.8, h * 0.95))
        for k in range(7):
            C.blade(top - Vector((0, 0, 0.012 * k)), 0.06, 0.012, 0.6, rnd.uniform(0, math.pi),
                    (math.cos(a + k), math.sin(a + k)), STRAW_TIP, (0.62, 0.55, 0.36), segs=1)
    if flowers:
        for _ in range(flowers[0]):
            a = rnd.uniform(0, 2 * math.pi)
            r = rad * 0.8 * math.sqrt(rnd.uniform(0, 1))
            base = Vector((math.cos(a) * r, math.sin(a) * r, -0.02))
            h = rnd.uniform(h0, h1) * 1.15
            C.blade(base, h, 0.005, 0.08, rnd.uniform(0, math.pi), (math.cos(a), math.sin(a)), GREEN_ROOT, GREEN_TIP, segs=3)
            col = flowers[1][rnd.randrange(len(flowers[1]))]
            C.head(base + Vector((math.cos(a) * 0.08 * h * 0.6, math.sin(a) * 0.08 * h * 0.6, h * 0.97)), rnd.uniform(0.012, 0.02), col,
                   rnd=rnd)
    return C.build()


bpy.ops.wm.read_factory_settings(use_empty=True)
objs = [
    tuft("SM_WGrass_Meadow_A", 11, 46, 0.16, 0.36, 0.014, 0.022, 0.26, 0.45, GREEN_ROOT, [GREEN_TIP, (0.20, 0.30, 0.07)]),
    tuft("SM_WGrass_Meadow_B", 12, 40, 0.22, 0.46, 0.012, 0.020, 0.30, 0.55, GREEN_ROOT, [GREEN_TIP, YELLOW_TIP, (0.13, 0.24, 0.05)],
         seed_heads=2),
    tuft("SM_WGrass_Verge", 13, 42, 0.38, 0.80, 0.010, 0.018, 0.32, 0.5, (0.05, 0.075, 0.02), [GREEN_TIP, YELLOW_TIP, STRAW_TIP],
         seed_heads=5),
    tuft("SM_WGrass_Dry", 14, 40, 0.30, 0.70, 0.009, 0.016, 0.32, 0.6, STRAW_ROOT, [STRAW_TIP, (0.47, 0.38, 0.18), (0.40, 0.36, 0.16)],
         seed_heads=4),
    tuft("SM_WGrass_Dune", 15, 34, 0.55, 1.05, 0.008, 0.012, 0.25, 0.9, (0.12, 0.14, 0.06), [(0.36, 0.40, 0.20), (0.45, 0.44, 0.26), (0.30, 0.36, 0.17)],
         segs=5),
    tuft("SM_WGrass_Flowers", 16, 30, 0.14, 0.34, 0.012, 0.020, 0.28, 0.45, GREEN_ROOT, [GREEN_TIP],
         flowers=(9, [(0.85, 0.85, 0.80), (0.85, 0.70, 0.08), (0.45, 0.25, 0.65), (0.80, 0.30, 0.15)])),
]
for ob in objs:
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    path = os.path.join(out_dir, ob.name + ".fbx")
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, apply_scale_options="FBX_SCALE_UNITS", bake_anim=False,
                             axis_forward="-Z", axis_up="Y", mesh_smooth_type="FACE", add_leaf_bones=False,
                             colors_type="LINEAR", use_custom_props=False)
    print("grass", ob.name, "tris", sum(len(p.vertices) - 2 for p in ob.data.polygons), "->", path)
