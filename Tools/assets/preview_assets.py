"""Render a contact sheet of exported meshes to check detail and scale.

blender -b --factory-startup -P Tools/assets/preview_assets.py -- RawAssets/Meshes out.png SM_Condo_A SM_Palm_A ...
"""
import bpy, sys, os, math

args = sys.argv[sys.argv.index("--") + 1:]
src, out, names = args[0], args[1], args[2:]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

COLORS = {
    "Glass": (0.15, 0.35, 0.45, 1), "Concrete_White": (0.85, 0.85, 0.82, 1), "Concrete_Cream": (0.85, 0.78, 0.62, 1),
    "Concrete_Grey": (0.5, 0.5, 0.5, 1), "Metal_White": (0.9, 0.9, 0.9, 1), "Metal_Dark": (0.1, 0.1, 0.1, 1),
    "Pink": (0.95, 0.55, 0.65, 1), "Mint": (0.55, 0.9, 0.75, 1), "Yellow": (0.95, 0.85, 0.4, 1),
    "Pastel_Blue": (0.5, 0.7, 0.95, 1), "Peach": (0.95, 0.7, 0.5, 1), "Stucco": (0.9, 0.88, 0.8, 1),
    "Terracotta": (0.7, 0.3, 0.15, 1), "Leaf": (0.15, 0.4, 0.1, 1), "Needle": (0.08, 0.25, 0.1, 1),
    "Grass": (0.3, 0.55, 0.15, 1), "Trunk": (0.45, 0.35, 0.25, 1), "Bark": (0.3, 0.2, 0.12, 1),
    "Rock": (0.45, 0.43, 0.4, 1), "Container_Red": (0.7, 0.1, 0.1, 1), "Container_Blue": (0.1, 0.25, 0.6, 1),
    "Container_Orange": (0.9, 0.45, 0.1, 1), "Container_Green": (0.1, 0.5, 0.2, 1), "Neon": (1, 0.2, 0.6, 1),
    "Pool": (0.2, 0.7, 0.9, 1), "Awning_Red": (0.8, 0.1, 0.1, 1), "Awning_Blue": (0.1, 0.3, 0.8, 1),
}

def color_for(name):
    for k, c in COLORS.items():
        if k in name:
            return c
    return (0.7, 0.7, 0.7, 1)

mats = {}
x = 0.0
for n in names:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=os.path.join(src, n + ".fbx"))
    objs = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    width = 0
    for o in objs:
        for i, slot in enumerate(o.material_slots):
            m = slot.material
            if m and m.name not in mats:
                m.use_nodes = True
                b = m.node_tree.nodes.get("Principled BSDF")
                if b:
                    b.inputs["Base Color"].default_value = color_for(m.name)
                    b.inputs["Roughness"].default_value = 0.2 if "Glass" in m.name else 0.7
                mats[m.name] = m
        bb = [o.matrix_world @ __import__("mathutils").Vector(c) for c in o.bound_box]
        width = max(width, max(v.x for v in bb) - min(v.x for v in bb))
    for o in objs:
        o.location.x += x + width / 2
    x += width + 4

# ground, light, camera
bpy.ops.mesh.primitive_plane_add(size=2000, location=(x / 2, 0, 0))
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 4
so = bpy.data.objects.new("sun", sun); scene.collection.objects.link(so)
so.rotation_euler = (math.radians(50), 0, math.radians(35))
world = bpy.data.worlds.new("w"); scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.5, 0.65, 0.85, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.8

cam = bpy.data.cameras.new("cam"); cam.type = "ORTHO"; cam.ortho_scale = x * 1.02
co = bpy.data.objects.new("cam", cam); scene.collection.objects.link(co); scene.camera = co
co.location = (x / 2, -x, x * 0.42)
co.rotation_euler = (math.radians(72), 0, 0)
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = 2400, 1000
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
print("rendered", out)
