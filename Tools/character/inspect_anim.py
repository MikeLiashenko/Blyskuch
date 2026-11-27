import bpy, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
f = sys.argv[sys.argv.index("--") + 1]
bpy.ops.import_scene.fbx(filepath=f, automatic_bone_orientation=False)
arm = bpy.data.objects["Bip01"]
print("ARM", arm.location[:], arm.rotation_euler[:], arm.scale[:], arm.animation_data.action.name if arm.animation_data else None)
act = arm.animation_data.action
s = bpy.context.scene
fr = act.frame_range
print("fps", s.render.fps, s.render.fps_base, fr[:])
for t in range(int(fr[0]), int(fr[1]) + 1, 6):
    s.frame_set(t)
    pb = arm.pose.bones["Bip01 Pelvis"]
    w = arm.matrix_world @ pb.head
    lf = arm.matrix_world @ arm.pose.bones["Bip01 L Foot"].head
    print(t, "pelvis", tuple(round(v, 3) for v in w), "lfoot", tuple(round(v, 3) for v in lf))
for o in s.objects:
    if o.animation_data and o.animation_data.action:
        print("animated", o.name, [fc.data_path for fc in (o.animation_data.action.fcurves if hasattr(o.animation_data.action, 'fcurves') else [])][:6])
