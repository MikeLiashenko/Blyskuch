"""Precipitation particle meshes (GPU particles: the material's vertex shader moves every quad).

  blender -b --factory-startup -P Tools/weather/gen_precip_mesh.py

Each quad k is a tiny square at its seed position in a 1 m cube; UV0 = corner (0..1), UV1 = seed.xy, UV2 = (seed.z, r)
with r a second random number (drop size / visibility rank). Writes RawAssets/Weather/SM_RainDrops.fbx (40000 quads)
and SM_HailStones.fbx (6000 quads).
"""
import os
import random

import bpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "RawAssets", "Weather")


def build(name, count, seed):
    rnd = random.Random(seed)
    verts, faces, uv0, uv1, uv2 = [], [], [], [], []
    corners = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
    for k in range(count):
        s = (rnd.random(), rnd.random(), rnd.random())
        r = rnd.random()
        base = len(verts)
        for cx, cy in corners:
            verts.append((s[0] - 0.5 + cx * 0.01, s[1] - 0.5, s[2] - 0.5 + cy * 0.01))
        faces.append((base, base + 1, base + 2, base + 3))
        for cx, cy in corners:
            uv0 += [cx, cy]
            uv1 += [s[0], s[1]]
            uv2 += [s[2], r]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for lname, data in (("UV0", uv0), ("Seed", uv1), ("Seed2", uv2)):
        layer = me.uv_layers.new(name=lname)
        layer.data.foreach_set("uv", data)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, name + ".fbx"), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             mesh_smooth_type="FACE", add_leaf_bones=False, bake_anim=False, axis_forward="-Z", axis_up="Y")
    bpy.data.objects.remove(ob, do_unlink=True)
    print("precip mesh", name, count)


for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
os.makedirs(OUT, exist_ok=True)
build("SM_RainDrops", 40000, 11)
build("SM_HailStones", 6000, 23)
