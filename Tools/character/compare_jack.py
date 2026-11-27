"""Jack next to a real-proportioned Rocketbox man (Male_Adult_01), clay renders from the same cameras.

    blender -b --python Tools/character/compare_jack.py -- [tex]
Output: RawAssets/Jack/compare/<shot>.png
"""
import os, sys
import bpy
from mathutils import Vector
sys.path.insert(0, os.path.dirname(__file__))
import rb_common as RB

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "RawAssets", "Jack", "compare")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DX = 1.5

bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, "RawAssets", "Jack", "jack.blend"))
jack = [o for o in bpy.data.objects if o.type == "MESH"]
_, meshes, new = RB.import_fbx(os.path.join(ROOT, "RawAssets", "NPC", "Avatars", "Male_Adult_01", "Male_Adult_01.fbx"))
from mathutils import Matrix
for m in meshes:
    M = m.matrix_world.copy()
    m.parent = None
    m.data.transform(Matrix.Translation((DX, 0, 0)) @ M)
    m.matrix_world = Matrix.Identity(4)
    for md in list(m.modifiers):
        m.modifiers.remove(md)
for o in new:
    if o not in meshes:
        bpy.data.objects.remove(o, do_unlink=True)
bpy.context.view_layer.update()
for m in meshes:
    bb = [m.matrix_world @ Vector(c) for c in m.bound_box]
    print("REF bbox", m.name, [round(min(v[i] for v in bb), 3) for i in range(3)], [round(max(v[i] for v in bb), 3) for i in range(3)])
for o in jack:
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    print("JACK bbox", o.name, [round(min(v[i] for v in bb), 3) for i in range(3)], [round(max(v[i] for v in bb), 3) for i in range(3)])

sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading
sh.light = "STUDIO"
sh.color_type = "TEXTURE" if "tex" in ARGS else "SINGLE"
sh.single_color = (0.7, 0.66, 0.62)
sh.show_cavity = True
sh.cavity_type = "BOTH"
sh.show_shadows = True
sc.world = bpy.data.worlds.new("w")
sc.world.color = (0.5, 0.53, 0.57)
sc.render.resolution_x, sc.render.resolution_y = 800, 1000
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
ref = meshes
# camera offsets relative to the character (x, y, z), look-at, lens
shots = {
    "full_front": ((0, -5.2, 1.0), (0, 0, 0.92), 40),
    "full_side": ((4.8, 0.0, 1.0), (0, 0, 0.92), 40),
    "full_34": ((2.8, -4.0, 1.3), (0, 0, 0.92), 40),
    "torso_front": ((0, -2.2, 1.3), (0, 0, 1.25), 50),
    "face_front": ((0, -1.0, 1.66), (0, 0, 1.64), 70),
    "face_side": ((1.0, -0.06, 1.66), (0, -0.06, 1.64), 70),
    "face_34": ((0.62, -0.8, 1.68), (0, -0.04, 1.64), 70),
    "hand": ((0.6, -0.9, 1.0), (0.6, -0.1, 1.0), 70),
}
import numpy as np
for k, (eye, at, lens) in shots.items():
    tiles = []
    for who, ox, show in (("jack", 0.0, jack), ("ref", DX, ref)):
        for o in jack + ref:
            o.hide_render = o not in show
        cam.location = Vector(eye) + Vector((ox, 0, 0))
        cam.rotation_euler = (Vector(at) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = lens
        f = os.path.join(OUT, f"_{who}.png")
        sc.render.filepath = f
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(f)
        a = np.array(img.pixels[:], np.float32).reshape(img.size[1], img.size[0], 4)
        bpy.data.images.remove(img)
        tiles.append(a)
    both = np.concatenate(tiles, 1)
    out = bpy.data.images.new(k, both.shape[1], both.shape[0], alpha=True)
    out.pixels = both.ravel()
    out.filepath_raw = os.path.join(OUT, ("tex_" if "tex" in ARGS else "") + k + ".png")
    out.file_format = "PNG"
    out.save()
