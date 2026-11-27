"""Writes the template armature's bone rest positions (world, metres) to RawAssets/Jack/bones.json."""
import bpy, json, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, "RawAssets", "NPC", "Export", "template_male.blend"))
arm = bpy.data.objects["Armature"]
out = {}
for b in arm.data.bones:
    M = arm.matrix_world @ b.matrix_local
    out[b.name] = {"head": list(arm.matrix_world @ b.head_local), "tail": list(arm.matrix_world @ b.tail_local),
                   "parent": b.parent.name if b.parent else None, "x": list(M.to_3x3().col[0]), "y": list(M.to_3x3().col[1]), "z": list(M.to_3x3().col[2])}
os.makedirs(os.path.join(ROOT, "RawAssets", "Jack"), exist_ok=True)
json.dump(out, open(os.path.join(ROOT, "RawAssets", "Jack", "bones.json"), "w"), indent=1)
m = next(o for o in bpy.data.objects if o.type == "MESH")
import numpy as np
co = np.array([m.matrix_world @ v.co for v in m.data.vertices])
print("MESH bounds", co.min(0), co.max(0))
