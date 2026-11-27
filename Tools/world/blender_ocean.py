"""Near-camera ocean surface: a polar grid, dense under the camera (1 m) and coarse at its 6 km rim, so the material can
displace it into real Gerstner waves. The game moves it with the camera (ABlyskuchOcean); the flat ocean tiles are masked
out inside its radius.

  blender -b --factory-startup -P Tools/world/blender_ocean.py -- <out.fbx>
"""
import math
import sys

import bpy
import bmesh

out = sys.argv[sys.argv.index("--") + 1]
SEG = 384            # around
R0, R1 = 1.6, 6000.0
Q = 1.0 + 2.0 * math.pi / SEG   # ring ratio that keeps the cells roughly square

bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new("SM_OceanNear")
bm = bmesh.new()
centre = bm.verts.new((0.0, 0.0, 0.0))
rings = []
r = R0
while True:
    ring = [bm.verts.new((r * math.cos(2 * math.pi * k / SEG), r * math.sin(2 * math.pi * k / SEG), 0.0)) for k in range(SEG)]
    rings.append(ring)
    if r >= R1:
        break
    r = min(r * Q, R1) if r * Q < R1 * 0.995 else R1
for k in range(SEG):
    bm.faces.new((centre, rings[0][k], rings[0][(k + 1) % SEG]))
for a, b in zip(rings[:-1], rings[1:]):
    for k in range(SEG):
        k1 = (k + 1) % SEG
        bm.faces.new((a[k], b[k], b[k1], a[k1]))
bmesh.ops.triangulate(bm, faces=bm.faces[:])
for f in bm.faces:
    if f.normal.z < 0:
        f.normal_flip()
bm.to_mesh(mesh)
bm.free()
mesh.materials.append(bpy.data.materials.new("MI_OceanNear"))
obj = bpy.data.objects.new("SM_OceanNear", mesh)
bpy.context.scene.collection.objects.link(obj)
print("ocean grid: rings", len(rings), "verts", len(mesh.vertices), "tris", len(mesh.polygons))
bpy.ops.export_scene.fbx(filepath=out, use_selection=False, apply_scale_options="FBX_SCALE_UNITS", bake_anim=False,
                         axis_forward="-Z", axis_up="Y", mesh_smooth_type="FACE", add_leaf_bones=False)
