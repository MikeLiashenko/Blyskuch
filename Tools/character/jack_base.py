"""Jack's anatomical base: the Rocketbox Delivery_Male_01 avatar (MIT licence, a photo-scanned head) on a clean
armature. Step 1 of the Jack build:

  blender -b --python Tools/character/jack_base.py      -> RawAssets/Jack/base.blend, bones.json, cache/base_mesh.npz
  python Tools/character/jack_body_sdf.py               -> cache/body_sdf.npz (signed distance to the body)
  blender -b --python Tools/character/jack.py -- ...    -> SK_Jack.fbx

Jack keeps the base's head (reshaped crown, his own skin grade - see jack_tex.py) and hands; his clothes are
modelled as shells around the base body's signed distance field, so they follow real proportions.
"""
import json
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rb_common as RB  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "RawAssets", "Jack")
BASE = "Delivery_Male_01"

RB.reset()
src, meshes, _ = RB.import_fbx(os.path.join(ROOT, "RawAssets", "NPC", "Avatars", BASE, BASE + ".fbx"))
arm = RB.build_armature(src)
for m in meshes:
    RB.rebind_mesh(m, arm)
for o in list(bpy.data.objects):
    if o not in meshes and o != arm:
        bpy.data.objects.remove(o, do_unlink=True)
base = meshes[0]
base.name = "Base"

bones = {}
for b in arm.data.bones:
    M = arm.matrix_world @ b.matrix_local
    bones[b.name] = {"head": list(arm.matrix_world @ b.head_local), "tail": list(arm.matrix_world @ b.tail_local),
                     "parent": b.parent.name if b.parent else None, "x": list(M.to_3x3().col[0]),
                     "y": list(M.to_3x3().col[1]), "z": list(M.to_3x3().col[2])}
json.dump(bones, open(os.path.join(OUT, "bones.json"), "w"), indent=1)

me = base.data
me.calc_loop_triangles()
v = np.array([x.co for x in me.vertices], np.float32)
t = np.array([x.vertices for x in me.loop_triangles], np.int64)
mat = np.array([x.material_index for x in me.loop_triangles], np.int64)
names = [s.name for s in me.materials]
os.makedirs(os.path.join(OUT, "cache"), exist_ok=True)
np.savez_compressed(os.path.join(OUT, "cache", "base_mesh.npz"), v=v, t=t, mat=mat, names=np.array(names))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "base.blend"))
print("JACKBASE", len(v), "verts", len(t), "tris", names, "bounds", v.min(0), v.max(0))
