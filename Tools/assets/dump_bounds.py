"""Write mesh bounds (Blender metres, as exported) to RawAssets/Meshes/bounds.json."""
import bpy, sys, os, json, glob
src = sys.argv[sys.argv.index("--") + 1]
out = {}
for f in sorted(glob.glob(os.path.join(src, "SM_*.fbx"))):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=f)
    xs, ys, zs = [], [], []
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        for v in o.data.vertices:
            w = o.matrix_world @ v.co
            xs.append(w.x); ys.append(w.y); zs.append(w.z)
    out[os.path.basename(f)[:-4]] = [min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)]
json.dump(out, open(os.path.join(src, "bounds.json"), "w"), indent=0)
print("bounds", len(out))
