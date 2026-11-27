"""Rocketbox avatars and animations -> clean FBX for Unreal (RawAssets/NPC/Export).

  blender -b --python Tools/character/rb_convert.py -- [avatars|anims|all]

Avatars: mesh rebound to the clean armature (rb_common.build_armature), textures listed in manifest.json.
Animations: baked bone by bone onto the template armature of the matching gender (Male_Adult_01 / Female_Adult_01),
with the forward travel taken out (walk and run play in place; the game moves the character) and the cycle speed
written to the manifest so the game can match the stride.
Also writes RawAssets/NPC/Export/template_male.blend (the armature Jack is built on).
"""
import json
import os
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rb_common as RB  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
NPC = os.path.join(ROOT, "RawAssets", "NPC")
OUT = os.path.join(NPC, "Export")
os.makedirs(OUT, exist_ok=True)
MAN = os.path.join(OUT, "manifest.json")
manifest = json.load(open(MAN)) if os.path.exists(MAN) else {"avatars": {}, "anims": {}}


def convert_avatar(name):
    RB.reset()
    src, meshes, _new = RB.import_fbx(os.path.join(NPC, "Avatars", name, name + ".fbx"))
    arm = RB.build_armature(src)
    mats = {}
    for m in meshes:
        RB.rebind_mesh(m, arm)
        for s in m.data.materials:
            mats[s.name] = s.name
    # drop the source rig (and its helpers)
    for o in list(bpy.data.objects):
        if o not in meshes and o != arm:
            bpy.data.objects.remove(o, do_unlink=True)
    # rest pose height and bounds
    zs = [(m.matrix_world @ v.co).z for m in meshes for v in m.data.vertices]
    tex = sorted(os.listdir(os.path.join(NPC, "Avatars", name, "Textures")))
    gender = "female" if name.startswith(("Female", "Medical_Female")) else "male"
    manifest["avatars"][name] = {"gender": gender, "materials": sorted(mats), "textures": tex,
                                 "height": round(max(zs) - min(zs), 3)}
    if name in ("Male_Adult_01", "Female_Adult_01"):
        # template armature (no mesh) for the animation bakes and for Jack
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f"template_{gender}.blend"))
    RB.export_fbx(os.path.join(OUT, f"SK_{name}.fbx"), [arm] + meshes)
    print("avatar", name, gender, manifest["avatars"][name]["height"], "m", [m.name for m in meshes])


def convert_anim(name):
    gender = "female" if name.startswith("f_") else "male"
    RB.reset()
    bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, f"template_{gender}.blend"))
    for o in [o for o in bpy.data.objects if o.type == "MESH"]:
        bpy.data.objects.remove(o, do_unlink=True)
    tgt = bpy.data.objects["Armature"]
    src, _m, new = RB.import_fbx(os.path.join(NPC, "Animations", name + ".fbx"))
    act = src.animation_data.action
    f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
    sc = bpy.context.scene
    # forward travel of the whole body over the clip (removed linearly)
    sc.frame_set(f0)
    p0 = src.matrix_world.to_translation().copy()
    sc.frame_set(f1)
    p1 = src.matrix_world.to_translation().copy()
    travel = Vector((p1.x - p0.x, p1.y - p0.y, 0.0))
    moving = travel.length > 0.25
    secs = (f1 - f0) / sc.render.fps
    speed = travel.length / secs if moving else 0.0

    tgt.animation_data_create()
    out = bpy.data.actions.new(name)
    tgt.animation_data.action = out
    rest = {b.name: b.matrix_local.copy() for b in tgt.data.bones}
    order = [b.name for b in tgt.data.bones]          # parents come before children
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        off = Matrix.Translation(-travel * ((f - f0) / max(1, f1 - f0))) if moving else Matrix.Identity(4)
        if moving:
            off = off @ Matrix.Translation(Vector((-p0.x, -p0.y, 0.0)))
        world = {}
        for pb in src.pose.bones:
            M = off @ src.matrix_world @ pb.matrix
            # bone matrices without the 0.01 scale
            loc, rot, _s = M.decompose()
            world[pb.name] = Matrix.LocRotScale(loc, rot, None)
        posed = {"root": rest["root"]}
        for bn in order:
            if bn == "root" or bn not in world:
                continue
            b = tgt.data.bones[bn]
            P = posed[b.parent.name] if b.parent else Matrix.Identity(4)
            Rp = rest[b.parent.name] if b.parent else Matrix.Identity(4)
            Mb = world[bn]
            posed[bn] = Mb
            basis = (Rp.inverted() @ rest[bn]).inverted() @ P.inverted() @ Mb
            loc, rot, _s = basis.decompose()
            pb = tgt.pose.bones[bn]
            pb.rotation_mode = "QUATERNION"
            pb.location = loc
            pb.rotation_quaternion = rot
            pb.keyframe_insert("location", frame=f - f0 + 1)
            pb.keyframe_insert("rotation_quaternion", frame=f - f0 + 1)
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    sc.frame_start, sc.frame_end = 1, f1 - f0 + 1
    manifest["anims"][name] = {"gender": gender, "frames": f1 - f0 + 1, "seconds": round(secs, 3),
                               "speed": round(speed, 3)}
    RB.export_fbx(os.path.join(OUT, f"A_{name}.fbx"), [tgt], anim=True)
    print("anim", name, gender, f1 - f0 + 1, "frames", round(speed, 2), "m/s")


what = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "all"
if what in ("avatars", "all"):
    order = ["Male_Adult_01", "Female_Adult_01"] + sorted(n for n in os.listdir(os.path.join(NPC, "Avatars"))
                                                         if n not in ("Male_Adult_01", "Female_Adult_01"))
    for n in order:
        convert_avatar(n)
        json.dump(manifest, open(MAN, "w"), indent=1)
if what in ("anims", "all"):
    for f in sorted(os.listdir(os.path.join(NPC, "Animations"))):
        convert_anim(f[:-4])
        json.dump(manifest, open(MAN, "w"), indent=1)
json.dump(manifest, open(MAN, "w"), indent=1)
