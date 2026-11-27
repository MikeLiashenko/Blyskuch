"""Renders a Rocketbox avatar posed by an exported animation (workbench, quick) to check the bake."""
import bpy, sys, os, math
args = sys.argv[sys.argv.index("--") + 1:]
blend, anim, out = args[0], args[1], args[2]
bpy.ops.wm.open_mainfile(filepath=blend)
arm = bpy.data.objects["Armature"]
before = set(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath=anim, automatic_bone_orientation=False)
new = [o for o in bpy.data.objects if o not in before]
a2 = next(o for o in new if o.type == "ARMATURE")
act = a2.animation_data.action
arm.animation_data_create(); arm.animation_data.action = act
if hasattr(act, "slots") and len(act.slots): arm.animation_data.action_slot = act.slots[0]
for o in new: bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.render.resolution_x, sc.render.resolution_y = 900, 600
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (3.2, -3.2, 1.3); cam.rotation_euler = (math.radians(85), 0, math.radians(45))
n = int(act.frame_range[1])
for i, f in enumerate([1, max(1, n // 3), max(1, 2 * n // 3)]):
    sc.frame_set(f)
    sc.render.filepath = out.replace(".png", f"_{i}.png")
    bpy.ops.render.render(write_still=True)
