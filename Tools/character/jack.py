"""Builds Jack (the player) in Blender and exports RawAssets/Jack/SK_Jack.fbx + jack.json.

  blender -b --python Tools/character/jack.py -- [parts=all|head,hands,...] [preview]

Shapes come from jack_parts.py (signed distance fields meshed with OpenVDB). Each part is decimated, UV mapped
(cube projection in metres: the materials tile their weave per metre), painted with vertex colours (skin blush /
stubble / lips, jacket panels, dirt) and skinned to the Rocketbox male armature by distance to the bones, so the
Rocketbox animations play on him. Meshes are cached in RawAssets/Jack/cache/<part>.npz; pass parts=... to rebuild
only some of them.
"""
import json
import math
import os
import sys
import time

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sdf as S  # noqa: E402
import jack_parts as J  # noqa: E402
import jack_wear as W  # noqa: E402
import rb_common as RB  # noqa: E402

ROOT = J.ROOT
OUT = os.path.join(ROOT, "RawAssets", "Jack")
CACHE = os.path.join(OUT, "cache")
os.makedirs(CACHE, exist_ok=True)
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
REBUILD = next((a.split("=", 1)[1] for a in ARGS if a.startswith("parts=")), "")
PREVIEW = "preview" in ARGS

# part: (sdf fn, box lo, box hi, voxel, target tris, material slot, bone set)
L, R = 1, -1
PARTS = {
    "cap": (W.cap, (-0.13, -0.27, 1.66), (0.13, 0.15, 1.86), 0.0014, 8000, "Jack_Cap", "head"),
    "jacket": (W.jacket, (-0.74, -0.27, 0.77), (0.74, 0.24, 1.66), 0.0028, 30000, "Jack_Jacket", "jacket"),
    "pants": (W.pants, (-0.32, -0.25, 0.12), (0.32, 0.23, 1.09), 0.003, 20000, "Jack_Pants", "pants"),
    "boot_l": (lambda p: W.boot(p, L), (0.0, -0.3, -0.01), (0.27, 0.15, 0.25), 0.0018, 8000, "Jack_Boots", "boot_l"),
    "boot_r": (lambda p: W.boot(p, R), (-0.27, -0.3, -0.01), (0.0, 0.15, 0.25), 0.0018, 8000, "Jack_Boots", "boot_r"),
}
BASE_BLEND = os.path.join(OUT, "base.blend")

# Linear colours. Pattern: 0 plain, 1 woven fabric, 2 denim, 3 leather, 4 skin, 5 hair, 6 eye, 8 rubber
MATERIALS = {
    "Jack_Cap": {"s": {"Pattern": 1, "Scale": 14, "Rough": 0.78, "NStr": 0.6}, "v": {"Color": (0.018, 0.019, 0.021), "Color2": (0.95, 0.62, 0.02)}},
    "Jack_Jacket": {"s": {"Pattern": 1, "Scale": 9, "Rough": 0.55, "NStr": 0.45, "Dirt": 0.8},
                    "v": {"Color": (0.024, 0.028, 0.033), "Color2": (0.024, 0.028, 0.033)}},
    "Jack_Pants": {"s": {"Pattern": 1, "Scale": 11, "Rough": 0.82, "NStr": 0.6, "Dirt": 1.0},
                   "v": {"Color": (0.13, 0.115, 0.075), "Color2": (0.09, 0.08, 0.05)}},
    "Jack_Boots": {"s": {"Pattern": 3, "Scale": 1, "Rough": 0.5, "NStr": 0.5, "Dirt": 1.0},
                   "v": {"Color": (0.11, 0.05, 0.022), "Color2": (0.018, 0.016, 0.015)}},
}


# textured skin from the base avatar (ue_char_import.py makes M_RB instances from these)
SKIN_TEX = {"Jack_Head": {"Color": "T_Jack_Head_Color", "Normal": "m112_head_normal", "Specular": "m112_head_specular"},
            "Jack_Hands": {"Color": "m112_body_color", "Normal": "m112_body_normal", "Specular": "m112_body_specular"}}
TEX_DIR = os.path.join(ROOT, "RawAssets", "NPC", "Avatars", "Delivery_Male_01", "Textures")


# ============================================================================================ build
def build_part(name):
    fn, lo, hi, vox, _t, _m, _b = PARTS[name]
    f = os.path.join(CACHE, name + ".npz")
    if os.path.exists(f) and name not in REBUILD.split(",") and REBUILD != "all":
        z = np.load(f)
        return z["v"], z["q"]
    t0 = time.time()
    v, q = S.mesh_sdf(fn, lo, hi, vox)
    np.savez_compressed(f, v=v, q=q)
    print(f"JACK part {name}: {len(v)} verts {len(q)} quads in {time.time() - t0:.0f}s")
    return v, q


def make_object(name, v, q, target):
    me = bpy.data.meshes.new(name)
    me.from_pydata(v.tolist(), [], q.tolist())
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    # keep only the biggest connected piece (stray bits of the iso-surface)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    ntri = sum(len(p.vertices) - 2 for p in me.polygons)
    if ntri > target:
        m = ob.modifiers.new("dec", "DECIMATE")
        m.ratio = target / ntri
        m.use_collapse_triangulate = False
        bpy.ops.object.modifier_apply(modifier="dec")
    for poly in me.polygons:
        poly.use_smooth = True
    ob.select_set(False)
    return ob


def cube_uv(ob):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.cube_project(cube_size=1.0, correct_aspect=True, clip_to_bounds=False, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.select_set(False)


def eye_object(s):
    E, r = J.EYE[s], J.EYE_R
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=r, location=tuple(E))
    ob = bpy.context.active_object
    ob.name = "eye_" + ("l" if s > 0 else "r")
    ob.rotation_euler = (math.radians(90), 0, 0)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    me = ob.data
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        poly.use_smooth = True
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co + ob.location
            # front-facing planar projection: iris centre at uv (0.5, 0.5), 6 mm iris radius = 0.1
            uv.data[li].uv = (0.5 + (co.x - E[0]) / 0.06, 0.5 + (co.z - E[2]) / 0.06)
    return ob


# ============================================================================================ vertex colours
def smooth(e0, e1, x):
    return J.smoothstep(e0, e1, x)


def paint(ob, kind):
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    P = co.reshape(-1, 3) + np.array(ob.location)
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    ax = np.abs(x)
    col = np.zeros((n, 4))
    if kind == "head":
        # R blush: cheeks, nose, ears, lids; G stubble + brows; B lips
        blush = np.exp(-((ax - 0.045) ** 2 + (y + 0.105) ** 2 + (z - 1.645) ** 2) / 0.0006)
        blush += np.exp(-(x ** 2 + (y + 0.14) ** 2 + (z - 1.65) ** 2) / 0.00025) * 0.8
        blush += (ax > 0.07) * np.exp(-((y - 0.0) ** 2 + (z - 1.668) ** 2) / 0.0012) * 0.7
        col[:, 0] = np.clip(blush * 0.55, 0, 1)
        zline = 1.667 - 0.034 * smooth(-0.025, -0.118, y)
        beard_area = (z < zline + 0.004) & (y < 0.0)
        neck = smooth(1.47, 1.53, z) * (z < 1.58) * (y < 0.03)
        brow = np.zeros(n)
        for s in (1, -1):
            # brow band from inner to outer brow
            t = np.clip((s * x - 0.008) / 0.048, 0, 1)
            cy = -0.118 + 0.014 * t
            cz = 1.704 - 0.001 * t + 0.004 * np.sin(t * 3.1)
            brow = np.maximum(brow, np.exp(-((y - cy) ** 2 + (z - cz) ** 2) / (0.000022 * (1.2 - 0.6 * t))) * (s * x > 0.004) * (s * x < 0.06))
        col[:, 1] = np.clip(np.maximum(beard_area * 0.65 + neck * 0.35, brow), 0, 1)
        lips = np.exp(-((x / 0.022) ** 2 + ((y + 0.127) / 0.012) ** 2 + ((z - 1.613) / 0.0105) ** 2) * 2.2)
        col[:, 2] = np.clip(lips * 1.3, 0, 0.8)
    elif kind == "hand":
        knuck = np.zeros(n)
        col[:, 0] = 0.25
    elif kind == "jacket":
        # orange shoulder yoke and upper sleeves, grey reflective bands, dark zip line; dirt at the hem
        yoke = (z > 1.385 + 0.02 * (y > 0)) & (ax < 0.3)
        sleeve_top = (ax > 0.2) & (z > 1.33 - (ax - 0.2) * 0.4)
        col[:, 0] = np.where(yoke | sleeve_top, 1.0, 0.0)
        band = np.zeros(n)
        for s in (1, -1):
            f, h = J.side("# Forearm", s), J.side("# Hand", s)
            ax_ = (h - f) / np.linalg.norm(h - f)
            t = (P - f) @ ax_ / np.linalg.norm(h - f)
            band = np.maximum(band, ((t > 0.55) & (t < 0.68)) * (s * x > 0.2))
            # collar rim and cuffs
        col[:, 2] = 0.0  # (no reflective tape: it showed the mesh's triangles)
        col[:, 1] = np.clip(1.0 - np.abs(x) / 0.003, 0, 1) * (y < -0.03) * (z < 1.56)
        col[:, 3] = smooth(0.95, 0.84, z) * 0.35
    elif kind == "pants":
        col[:, 3] = smooth(0.42, 0.11, z) * 0.9 + 0.1
        col[:, 1] = smooth(0.58, 0.48, z) * 0.0
    elif kind == "boots":
        col[:, 0] = smooth(0.034, 0.026, z)          # sole
        col[:, 1] = np.clip(smooth(0.06, 0.03, z) * (1 - col[:, 0]) + 0.25, 0, 1)
        col[:, 3] = 0.65
    layer = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    layer.data.foreach_set("color", col.astype(np.float32).ravel())
    return col


def cap_logo(ob):
    """Yellow lightning bolt on the cap's front panel (vertex colour R)."""
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    P = co.reshape(-1, 3)
    poly = np.array([(-0.004, 1.797), (0.016, 1.797), (0.004, 1.778), (0.015, 1.778), (-0.012, 1.748), (-0.002, 1.770), (-0.014, 1.770)]) - np.array([0, 0.016])
    inside = np.zeros(n, bool)
    xs, zs = P[:, 0], P[:, 2]
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, zi = poly[i]
        xj, zj = poly[j]
        cond = ((zi > zs) != (zj > zs)) & (xs < (xj - xi) * (zs - zi) / (zj - zi + 1e-12) + xi)
        inside ^= cond
        j = i
    inside &= P[:, 1] < -0.1
    layer = me.color_attributes["Col"]
    col = np.zeros(n * 4, np.float32)
    layer.data.foreach_get("color", col)
    col = col.reshape(-1, 4)
    col[:, 0] = np.maximum(col[:, 0], inside.astype(np.float32))
    layer.data.foreach_set("color", col.ravel())


# ============================================================================================ skinning
BONESETS = {
    "head": ["Head", "Neck", "Spine2"],
    "hand_l": ["L Forearm", "L Hand"] + [f"L Finger{i}{k}" for i in range(5) for k in ("", "1", "2")],
    "hand_r": ["R Forearm", "R Hand"] + [f"R Finger{i}{k}" for i in range(5) for k in ("", "1", "2")],
    "jacket": ["Pelvis", "Spine", "Spine1", "Spine2", "Neck", "Head", "L Clavicle", "R Clavicle", "L UpperArm", "R UpperArm",
               "L Forearm", "R Forearm", "L Hand", "R Hand"],
    "pants": ["Pelvis", "Spine", "L Thigh", "R Thigh", "L Calf", "R Calf", "L Foot", "R Foot"],
    "boot_l": ["L Calf", "L Foot", "L Toe0"],
    "boot_r": ["R Calf", "R Foot", "R Toe0"],
}
CHILD = {"Pelvis": "Spine", "Spine": "Spine1", "Spine1": "Spine2", "Spine2": "Neck", "Neck": "Head", "Head": None,
         "L Clavicle": "L UpperArm", "R Clavicle": "R UpperArm", "L UpperArm": "L Forearm", "R UpperArm": "R Forearm",
         "L Forearm": "L Hand", "R Forearm": "R Hand", "L Thigh": "L Calf", "R Thigh": "R Calf", "L Calf": "L Foot",
         "R Calf": "R Foot", "L Foot": "L Toe0", "R Foot": "R Toe0", "L Toe0": None, "R Toe0": None, "L Hand": None, "R Hand": None}


def seg(bn):
    a = J.H(bn)
    c = CHILD.get(bn, "x")
    if c and c != "x":
        return a, J.H(c)
    if bn == "Head":
        return a, a + np.array([0, -0.01, 0.2])
    if bn.endswith("Hand"):
        s = 1 if bn.startswith("L") else -1
        k = np.mean([J.side(f"# Finger{i}", s) for i in (1, 2, 3, 4)], 0)
        return a, k
    if bn.endswith("Toe0"):
        return a, a + np.array([0, -0.08, 0])
    if "Finger" in bn:
        # finger bone to the next joint (or the tip)
        base = bn[:-1] if bn[-1] in "12" else bn
        idx = "" if bn == base else bn[-1]
        nxt = {"": "1", "1": "2", "2": None}[idx]
        if nxt:
            return a, J.H(base + nxt)
        prev = J.H(base + "1")
        return a, a + (a - prev) * 0.9
    return a, a + np.array([0, 0, 0.05])


def seg_dist(P, a, b):
    ab = b - a
    t = np.clip(((P - a) @ ab) / max(1e-9, ab @ ab), 0, 1)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1)


def skin(ob, setname, arm):
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    P = co.reshape(-1, 3) + np.array(ob.location)
    names = BONESETS.get(setname, ["Head"])
    sigma = 0.006 if setname.startswith("hand") else 0.022
    D = np.stack([seg_dist(P, *seg(b)) for b in names], 1)
    if setname == "head":
        # skull rigid on the head bone, the neck blends to the chest
        D[:, 0] = np.where(P[:, 2] > 1.6, 0.0, D[:, 0])
    W = np.exp(-(D - D.min(1, keepdims=True)) / sigma)
    top = np.argsort(-W, 1)[:, :3]
    for k in range(len(names)):
        vg = ob.vertex_groups.new(name="Bip01 " + names[k])
    Wn = np.take_along_axis(W, top, 1)
    Wn /= Wn.sum(1, keepdims=True)
    for vi in range(n):
        for j in range(3):
            w = float(Wn[vi, j])
            if w > 0.01:
                ob.vertex_groups[top[vi, j]].add([vi], w, "REPLACE")
    ob.parent = arm
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = arm


def weight_source():
    """The Rocketbox male body (same skeleton, artist-made weights) baked to world space: Jack's clothes copy its
    skin weights from the nearest point of its surface, so shoulders, elbows and hips bend like a real rig."""
    src, meshes, new = RB.import_fbx(os.path.join(ROOT, "RawAssets", "NPC", "Avatars", "Male_Adult_01", "Male_Adult_01.fbx"))
    keep = []
    print("JACK weight source meshes", [m.name for m in meshes], [o.name for o in new])
    for m in meshes:
        # (the whole avatar is one mesh; its hair cards / lashes use the "opacity" material - not a skin surface)
        bm = bmesh.new()
        bm.from_mesh(m.data)
        cut = [f for f in bm.faces if m.data.materials[f.material_index].name.endswith("opacity")]
        bmesh.ops.delete(bm, geom=cut, context="FACES")
        bm.to_mesh(m.data)
        bm.free()
        M = m.matrix_world.copy()
        m.parent = None
        m.data.transform(M)
        m.matrix_world = Matrix.Identity(4)
        for md in list(m.modifiers):
            m.modifiers.remove(md)
        keep.append(m)
    for o in new:
        if o not in keep:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.object.select_all(action="DESELECT")
    for m in keep:
        m.select_set(True)
    bpy.context.view_layer.objects.active = keep[0]
    if len(keep) > 1:
        bpy.ops.object.join()
    ws = bpy.context.view_layer.objects.active
    ws.name = "WeightSource"
    print("JACK weight source", len(ws.data.vertices), "verts,", len(ws.vertex_groups), "groups")
    return ws


def skin_transfer(ob, src, arm, smooth=3):
    for vg in src.vertex_groups:
        ob.vertex_groups.new(name=vg.name)
    m = ob.modifiers.new("DT", "DATA_TRANSFER")
    m.object = src
    m.use_vert_data = True
    m.data_types_verts = {"VGROUP_WEIGHTS"}
    m.vert_mapping = "POLYINTERP_NEAREST"
    m.layers_vgroup_select_src = "ALL"
    m.layers_vgroup_select_dst = "NAME"
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=m.name)
    # weights as a matrix, smoothed over the mesh edges, top 4 per vertex, normalised (numpy: the vertex group
    # operators need a UI context)
    me = ob.data
    nv, ng = len(me.vertices), len(ob.vertex_groups)
    W = np.zeros((nv, ng), np.float32)
    for v in me.vertices:
        for g in v.groups:
            W[v.index, g.group] = g.weight
    if smooth:
        e = np.empty(len(me.edges) * 2, np.int64)
        me.edges.foreach_get("vertices", e)
        e = e.reshape(-1, 2)
        deg = np.bincount(e.ravel(), minlength=nv).astype(np.float32)[:, None]
        for _ in range(smooth):
            acc = np.zeros_like(W)
            np.add.at(acc, e[:, 0], W[e[:, 1]])
            np.add.at(acc, e[:, 1], W[e[:, 0]])
            W = 0.5 * W + 0.5 * acc / np.maximum(deg, 1.0)
    top = np.argsort(-W, 1)[:, :4]
    Wt = np.take_along_axis(W, top, 1)
    Wt[Wt < 0.01] = 0.0
    Wt /= np.maximum(Wt.sum(1, keepdims=True), 1e-6)
    names = [vg.name for vg in ob.vertex_groups]
    for vg in list(ob.vertex_groups):
        ob.vertex_groups.remove(vg)
    used = sorted(set(top[Wt > 0].ravel().tolist()))
    groups = {gi: ob.vertex_groups.new(name=names[gi]) for gi in used}
    for vi in range(nv):
        for j in range(4):
            w = float(Wt[vi, j])
            if w > 0.0:
                groups[int(top[vi, j])].add([vi], w, "REPLACE")
    ob.parent = arm
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = arm


def rigid(ob, bone, arm):
    vg = ob.vertex_groups.new(name="Bip01 " + bone)
    vg.add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")
    ob.parent = arm
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = arm


def material(ob, slot):
    m = bpy.data.materials.get(slot) or bpy.data.materials.new(slot)
    c = MATERIALS.get(slot, {}).get("v", {}).get("Color", (0.5, 0.5, 0.5))
    m.diffuse_color = (c[0] ** 0.45, c[1] ** 0.45, c[2] ** 0.45, 1)
    m.use_nodes = True
    bs = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = (c[0], c[1], c[2], 1)
    bs.inputs["Roughness"].default_value = 0.8
    if ob.data.color_attributes:
        # second colour where vertex colour R is set (yoke, logo, soles)
        c2 = MATERIALS.get(slot, {}).get("v", {}).get("Color2", c)
        va = m.node_tree.nodes.new("ShaderNodeVertexColor")
        va.layer_name = "Col"
        sep = m.node_tree.nodes.new("ShaderNodeSeparateColor")
        mix = m.node_tree.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs[6].default_value = (c[0], c[1], c[2], 1)
        mix.inputs[7].default_value = (c2[0], c2[1], c2[2], 1)
        m.node_tree.links.new(va.outputs[0], sep.inputs[0])
        m.node_tree.links.new(sep.outputs[0], mix.inputs[0])
        m.node_tree.links.new(mix.outputs[2], bs.inputs["Base Color"])
    ob.data.materials.append(m)


# ============================================================================================ main
def load_base():
    """the base avatar (jack_base.py) as one world-space mesh with its skin weights, no modifiers"""
    with bpy.data.libraries.load(BASE_BLEND, link=False) as (src, dst):
        dst.objects = ["Base"]
    ob = dst.objects[0]
    bpy.context.scene.collection.objects.link(ob)
    extra = ob.parent
    ob.parent = None
    for md in list(ob.modifiers):
        ob.modifiers.remove(md)
    ob.matrix_world = Matrix.Identity(4)
    if extra is not None and extra.name != "Armature":
        bpy.data.objects.remove(extra, do_unlink=True)
    return ob


def base_part(base, name, keep, faces=None):
    """copy of the base with only the faces keep(face, centre) -> True; Catmull-Clark once (UVs and weights carry)"""
    ob = base.copy()
    ob.data = base.data.copy()
    ob.name = name
    bpy.context.scene.collection.objects.link(ob)
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    mats = [m.name for m in me.materials]
    cut = [f for f in bm.faces if not keep(mats[f.material_index], np.array(f.calc_center_median()))
           or (faces is not None and f.index not in faces)]
    bmesh.ops.delete(bm, geom=cut, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(me)
    bm.free()
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    m = ob.modifiers.new("sub", "SUBSURF")
    m.levels = 1
    m.uv_smooth = "PRESERVE_BOUNDARIES"
    bpy.ops.object.modifier_apply(modifier="sub")
    ob.select_set(False)
    for poly in me.polygons:
        poly.use_smooth = True
    me.materials.clear()
    return ob


def press_under_cap(ob):
    """the base's beanie-shaped crown pressed inside the cap (smoothly, from just below the cap's edge)"""
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", co)
    P = co.reshape(-1, 3)
    w = J.smoothstep(-0.012, 0.004, W.cap_band(P))[:, None]
    q = (P - W.CAP_C) / (W.CAP_R - W.CAP_IN)
    r = np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1.0)
    target = W.CAP_C + (P - W.CAP_C) / r
    P = P + (target - P) * w
    me.vertices.foreach_set("co", P.astype(np.float32).ravel())
    me.update()
    print("JACK pressed", int((r[:, 0] > 1.0).sum()), "crown verts")


def keep_hand(s):
    u, f, h = J.arm_pts(s)
    ax = (h - f) / np.linalg.norm(h - f)
    return lambda mat, c: mat.endswith("_body") and c[0] * s > 0.3 and (c - (h - ax * 0.07)) @ ax > 0


def hand_uv(base):
    """faces of the base whose UVs lie in the skin (hands) area of the body texture - not the shirt cuffs"""
    me = base.data
    uv = me.uv_layers.active.data
    return {f.index for f in me.polygons if max(uv[li].uv[1] for li in f.loop_indices) < 0.175}


def tex_material(ob, slot):
    """preview material with the base texture (Workbench TEXTURE mode)"""
    m = bpy.data.materials.new(slot)
    m.use_nodes = True
    nt = m.node_tree
    n = nt.nodes.new("ShaderNodeTexImage")
    f = os.path.join(OUT, "tex", SKIN_TEX[slot]["Color"] + ".png")
    if not os.path.exists(f):
        f = os.path.join(TEX_DIR, SKIN_TEX[slot]["Color"] + ".tga")
    n.image = bpy.data.images.load(f)
    bs = next(x for x in nt.nodes if x.type == "BSDF_PRINCIPLED")
    nt.links.new(n.outputs[0], bs.inputs[0])
    nt.nodes.active = n
    ob.data.materials.append(m)


def attach(ob, arm):
    ob.parent = arm
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = arm


def main():
    RB.reset()
    bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, "RawAssets", "NPC", "Export", "template_male.blend"))
    for o in [o for o in bpy.data.objects if o.type == "MESH"]:
        bpy.data.objects.remove(o, do_unlink=True)
    arm = bpy.data.objects["Armature"]
    base = load_base()
    objs = []
    # the real head (face, eyes, ears, neck) and hands, keeping the avatar's own skin weights
    head = base_part(base, "Jack_head", lambda mat, c: mat.endswith("_head"))
    press_under_cap(head)
    tex_material(head, "Jack_Head")
    skin = hand_uv(base)
    hands = [base_part(base, "Jack_hand_" + k, keep_hand(s), skin) for k, s in (("l", L), ("r", R))]
    bpy.ops.object.select_all(action="DESELECT")
    for h in hands:
        h.select_set(True)
    bpy.context.view_layer.objects.active = hands[0]
    bpy.ops.object.join()
    hand = bpy.context.view_layer.objects.active
    hand.name = "Jack_hands"
    bpy.ops.object.select_all(action="DESELECT")
    tex_material(hand, "Jack_Hands")
    for ob in (head, hand):
        attach(ob, arm)
        objs.append(ob)
        print(f"JACK object {ob.name}: {len(ob.data.polygons)} faces")
    for name, (fn, lo, hi, vox, target, slot, bones) in PARTS.items():
        v, q = build_part(name)
        ob = make_object("Jack_" + name, v, q, target)
        cube_uv(ob)
        kind = {"boot_l": "boots", "boot_r": "boots"}.get(name, name)
        paint(ob, kind)
        if name == "cap":
            cap_logo(ob)
            rigid(ob, "Head", arm)
        else:
            skin_transfer(ob, base, arm, smooth=3)
        material(ob, slot)
        objs.append(ob)
        print(f"JACK object {ob.name}: {len(ob.data.polygons)} faces")
    bpy.data.objects.remove(base, do_unlink=True)
    for o in [o for o in bpy.data.objects if o.type == "ARMATURE" and o != arm]:
        bpy.data.objects.remove(o, do_unlink=True)
    meta = {"materials": MATERIALS, "textured": {k: v for k, v in SKIN_TEX.items()}}
    json.dump(meta, open(os.path.join(OUT, "jack.json"), "w"), indent=1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "jack.blend"))
    RB.export_fbx(os.path.join(OUT, "SK_Jack.fbx"), [arm] + objs)
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs)
    print(f"JACK exported {len(objs)} parts, {tris} triangles")
    if PREVIEW:
        preview(objs)


def preview(objs):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.42, 0.45, 0.5, 1)
    bg.inputs[1].default_value = 0.6
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.5
    sun.data.angle = 0.12
    sun.rotation_euler = (math.radians(50), math.radians(-10), math.radians(-35))
    sc.collection.objects.link(sun)
    fill = bpy.data.objects.new("fill", bpy.data.lights.new("fill", "AREA"))
    fill.data.energy = 120
    fill.data.size = 2.0
    fill.location = (-2.0, -2.0, 1.8)
    fill.rotation_euler = (Vector((0, 0, 1.2)) - fill.location).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(fill)
    sc.view_settings.view_transform = "AgX"
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    shots = {"full": ((1.9, -3.1, 1.25), (0, 0, 0.95), 30),
             "face": ((0.3, -0.75, 1.68), (0, -0.04, 1.66), 60),
             "face_front": ((0.0, -0.9, 1.62), (0, -0.04, 1.6), 50),
             "back": ((-1.6, 2.6, 1.4), (0, 0, 0.95), 30)}
    if "faceonly" in ARGS:
        shots = {k: v for k, v in shots.items() if k.startswith("face")}
        shots["face_side"] = ((0.6, -0.12, 1.67), (0, -0.05, 1.66), 50)
    for k, (eye, at, lens) in shots.items():
        cam.location = eye
        d = Vector(at) - Vector(eye)
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = lens
        sc.render.filepath = os.path.join(OUT, f"preview_{k}.png")
        bpy.ops.render.render(write_still=True)


main()
