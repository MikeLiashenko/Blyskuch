"""Shared Blender helpers for the characters (Rocketbox NPCs and Jack).

Rocketbox FBX files come from 3ds Max: the armature object carries a 0.01 scale, a rotation and (in the
animations) the whole-body motion. Everything is rebuilt onto a clean armature named "Armature":
identity transform, metres, Z up, facing -Y (Blender's FBX -> UE +X), a "root" bone on the ground and the
Biped bones under it with the same names. Meshes and animations exported from this armature share one skeleton
in Unreal.
"""
import bpy
from mathutils import Matrix, Vector

BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 30


def import_fbx(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False, use_anim=True)
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == "ARMATURE")
    meshes = [o for o in new if o.type == "MESH"]
    return arm, meshes, new


def rest_matrices(src):
    """World rest matrices of the source armature's bones (evaluated with the pose cleared)."""
    return {b.name: src.matrix_world @ b.matrix_local for b in src.data.bones}


def build_armature(src, name="Armature"):
    """Clean armature with the source's bones at their world rest placement, plus a root bone at the origin."""
    mats = rest_matrices(src)
    data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    root = data.edit_bones.new("root")
    root.head = (0, 0, 0)
    root.tail = (0, -0.25, 0)
    eb = {}
    for b in src.data.bones:
        M = mats[b.name]
        e = data.edit_bones.new(b.name)
        # keep the source bone's length; scale removed (rest matrices carry the 0.01 object scale)
        length = max(0.005, (src.matrix_world.to_scale()[0]) * b.length)
        e.head = M.to_translation()
        R = M.to_3x3().normalized()
        e.tail = e.head + R @ Vector((0, length, 0))
        e.align_roll(R @ Vector((0, 0, 1)))
        eb[b.name] = e
    for b in src.data.bones:
        eb[b.name].parent = eb[b.parent.name] if b.parent else root
        eb[b.name].use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm


def rebind_mesh(mesh, arm):
    """Mesh data baked to world space and skinned to the clean armature (same vertex group names)."""
    M = mesh.matrix_world.copy()
    mesh.parent = None
    mesh.data.transform(M)
    mesh.matrix_world = Matrix.Identity(4)
    for m in list(mesh.modifiers):
        if m.type == "ARMATURE":
            mesh.modifiers.remove(m)
    mesh.parent = arm
    mod = mesh.modifiers.new("Armature", "ARMATURE")
    mod.object = arm


def export_fbx(path, objs, anim=False):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"},
                             add_leaf_bones=False, primary_bone_axis="Y", secondary_bone_axis="X",
                             armature_nodetype="NULL", bake_anim=anim, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True,
                             bake_anim_simplify_factor=0.0, mesh_smooth_type="FACE", use_tspace=True,
                             apply_scale_options="FBX_SCALE_ALL")
