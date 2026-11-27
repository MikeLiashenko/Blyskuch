"""River surface meshes from RawAssets/World/rivers_mesh.json, split in 1 km tiles (world space).

  blender -b --factory-startup -P Tools/world/blender_water.py -- <rivers_mesh.json> <out_dir>

UV0: u = lateral position (m, 0 at the centre), v = distance downstream (m) -> the material pans
normals along +v so the water flows downstream. Ends taper into the sea / source.
"""
import json
import math
import os
import sys

import bpy
import numpy as np

args = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = args[0], args[1]
TILE = 1024.0
MARGIN = 9.0        # water extends past the bank line so it always meets the slope
rivers = json.load(open(SRC, encoding="utf-8"))
CH = {}


def chunk(bx, by):
    k = (int(math.floor(bx / TILE)), int(math.floor(-by / TILE)))
    if k not in CH:
        CH[k] = ([], [], [])   # verts, faces, uvs (per face loop)
    return CH[k]


for r in rivers:
    P = np.stack([np.array(r["x"]), -np.array(r["y"])], -1)   # Blender coords
    z = np.array(r["z"])
    t = np.zeros_like(P)
    t[1:-1] = P[2:] - P[:-2]
    t[0] = P[1] - P[0]
    t[-1] = P[-1] - P[-2]
    t /= np.maximum(np.hypot(t[:, 0], t[:, 1]), 1e-9)[:, None]
    nrm = np.stack([-t[:, 1], t[:, 0]], -1)
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(P, axis=0).T))])
    hw = r["width"] / 2 + MARGIN
    lanes = [-1.0, -0.5, 0.0, 0.5, 1.0]
    for i in range(len(P) - 1):
        ch = chunk((P[i, 0] + P[i + 1, 0]) / 2, (P[i, 1] + P[i + 1, 1]) / 2)
        V, F, UV = ch
        for a, b in zip(lanes[:-1], lanes[1:]):
            quad = []
            uvs = []
            for (k, o) in ((i, a), (i + 1, a), (i + 1, b), (i, b)):
                p = P[k] + nrm[k] * o * hw
                quad.append((p[0], p[1], z[k]))
                uvs.append((o * hw, s[k]))
            # make it face up
            ar = (quad[1][0] - quad[0][0]) * (quad[2][1] - quad[0][1]) - (quad[2][0] - quad[0][0]) * (quad[1][1] - quad[0][1])
            if ar < 0:
                quad, uvs = quad[::-1], uvs[::-1]
            base = len(V)
            V.extend(quad)
            F.append((base, base + 1, base + 2, base + 3))
            UV.extend(uvs)

os.makedirs(OUT, exist_ok=True)
names = []
for (tx, ty), (V, F, UV) in sorted(CH.items()):
    name = "SM_River_%d_%d" % (tx + 32, ty + 32)
    me = bpy.data.meshes.new(name)
    me.from_pydata(V, [], F)
    me.update()
    me.materials.append(bpy.data.materials.get("MI_River_Water") or bpy.data.materials.new("MI_River_Water"))
    uv = me.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", np.array(UV, np.float32).ravel())
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    for o in bpy.context.scene.objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, name + ".fbx"), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             mesh_smooth_type="FACE", add_leaf_bones=False, bake_anim=False, axis_forward="-Z", axis_up="Y")
    bpy.data.objects.remove(obj, do_unlink=True)
    names.append(name)
open(os.path.join(os.path.dirname(os.path.abspath(SRC)), "river_tiles.txt"), "w").write("\n".join(names))
print("river tiles", len(names))
