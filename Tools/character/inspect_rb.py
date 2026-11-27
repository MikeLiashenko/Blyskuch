import bpy, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
f = sys.argv[sys.argv.index("--") + 1]
bpy.ops.import_scene.fbx(filepath=f, automatic_bone_orientation=False)
for o in bpy.context.scene.objects:
    print("OBJ", o.name, o.type, tuple(round(v, 3) for v in o.dimensions), tuple(round(v, 3) for v in o.scale), o.parent.name if o.parent else None)
    if o.type == "MESH":
        print("   verts", len(o.data.vertices), "mats", [m.name for m in o.data.materials], "vgroups", len(o.vertex_groups))
    if o.type == "ARMATURE":
        for b in o.data.bones:
            print("   BONE", b.name, b.parent.name if b.parent else "-", tuple(round(v, 3) for v in b.head_local), tuple(round(v, 3) for v in b.tail_local))
for a in bpy.data.actions:
    print("ACTION", a.name, a.frame_range[:])
