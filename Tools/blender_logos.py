"""Renders the XCollider studio logo and the BLYSKUCH game logo with Blender.

Run headless:
    blender -b --factory-startup -P Tools/blender_logos.py -- <out_dir>
Produces transparent PNGs; glow is added afterwards by Tools/post_logos.py.
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_DIR = os.path.abspath(ARGS[0] if ARGS else os.path.join(os.path.dirname(__file__), "..", "RawAssets", "Render"))
ENGINE_FONTS = r"C:\Program Files\Epic Games\UE_5.8\Engine\Content\Slate\Fonts"
FONT_BLACK = os.path.join(ENGINE_FONTS, "Roboto-Black.ttf")
FONT_COND = os.path.join(ENGINE_FONTS, "Roboto-BoldCondensed.ttf")


# ------------------------------------------------------------------ scene
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "16"
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Punchy"
    except TypeError:
        scene.view_settings.view_transform = "Filmic"
    try:
        scene.eevee.taa_render_samples = 128
        scene.eevee.use_raytracing = True
    except AttributeError:
        pass

    world = bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    # Studio-like gradient environment so chrome has something to reflect.
    tex = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    bg = nt.nodes.new("ShaderNodeBackground")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    ramp.color_ramp.elements[0].position = 0.40
    ramp.color_ramp.elements[0].color = (0.004, 0.006, 0.015, 1)
    ramp.color_ramp.elements[1].position = 0.62
    ramp.color_ramp.elements[1].color = (0.55, 0.65, 0.95, 1)
    mid = ramp.color_ramp.elements.new(0.52)
    mid.color = (0.02, 0.035, 0.09, 1)
    nt.links.new(tex.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.2
    nt.links.new(bg.outputs[0], out.inputs[0])
    return scene


def add_camera(scene, ortho_scale, z=0.0, tilt_deg=6.0):
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = ortho_scale
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    dist = 20
    tilt = math.radians(tilt_deg)
    cam.location = (0, -dist * math.cos(tilt), z + dist * math.sin(tilt))
    cam.rotation_euler = (math.radians(90) - tilt, 0, 0)
    scene.camera = cam


def add_area(scene, name, loc, rot, size, power, color):
    d = bpy.data.lights.new(name, "AREA")
    d.size = size
    d.energy = power
    d.color = color
    o = bpy.data.objects.new(name, d)
    o.location = loc
    o.rotation_euler = [math.radians(a) for a in rot]
    scene.collection.objects.link(o)
    return o


def studio_lights(scene):
    add_area(scene, "Key", (-6, -6, 6), (55, 0, -40), 6, 2500, (0.85, 0.9, 1.0))
    add_area(scene, "Fill", (7, -5, 1), (80, 0, 50), 5, 900, (0.55, 0.7, 1.0))
    add_area(scene, "RimTop", (0, 4, 8), (-30, 0, 0), 10, 3000, (0.6, 0.8, 1.0))
    add_area(scene, "Bottom", (0, -4, -6), (130, 0, 0), 8, 600, (0.3, 0.5, 1.0))


# ------------------------------------------------------------------ materials
def mat_chrome(name="Chrome", tint=(0.8, 0.84, 0.9), rough=0.22):
    """Logo chrome: vertical silver->steel gradient with a sharp horizon line."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.interpolation = "LINEAR"
    cr.elements[0].position = 0.0
    cr.elements[0].color = (tint[0] * 0.55, tint[1] * 0.62, tint[2] * 0.8, 1)
    cr.elements[1].position = 1.0
    cr.elements[1].color = (1.0, 1.0, 1.0, 1)
    e = cr.elements.new(0.47); e.color = (tint[0] * 0.95, tint[1] * 0.97, tint[2], 1)
    e = cr.elements.new(0.50); e.color = (0.06, 0.08, 0.14, 1)
    e = cr.elements.new(0.56); e.color = (tint[0] * 0.45, tint[1] * 0.5, tint[2] * 0.7, 1)
    e = cr.elements.new(0.80); e.color = (tint[0], tint[1], tint[2], 1)
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], p.inputs["Base Color"])
    p.inputs["Metallic"].default_value = 0.55
    p.inputs["Roughness"].default_value = rough
    return m


def mat_dark_metal(name="DarkMetal"):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.05, 0.06, 0.08, 1)
    p.inputs["Metallic"].default_value = 1.0
    p.inputs["Roughness"].default_value = 0.32
    return m


def mat_emit(name, color, strength):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    key = "Emission Color" if "Emission Color" in p.inputs else "Emission"
    p.inputs[key].default_value = (*color, 1)
    p.inputs["Emission Strength"].default_value = strength
    return m


def assign(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)


# ------------------------------------------------------------------ geometry
def text_obj(scene, body, font_path, size, extrude, bevel, loc, spacing=1.0, align="CENTER"):
    cu = bpy.data.curves.new(body, "FONT")
    cu.body = body
    cu.font = bpy.data.fonts.load(font_path, check_existing=True)
    cu.size = size
    cu.extrude = extrude
    cu.bevel_depth = bevel
    cu.bevel_resolution = 4
    cu.space_character = spacing
    cu.align_x = align
    cu.align_y = "CENTER"
    o = bpy.data.objects.new(body, cu)
    o.location = loc
    o.rotation_euler = (math.radians(90), 0, 0)
    scene.collection.objects.link(o)
    return o


def poly_prism(scene, name, pts2d, depth, loc=(0, 0, 0), rot_y=0.0, bevel=0.0):
    """Extrude a 2D outline (in X/Z plane) toward the camera."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    verts = [bm.verts.new((x, 0, z)) for x, z in pts2d]
    face = bm.faces.new(verts)
    bmesh.ops.recalc_face_normals(bm, faces=[face])
    ext = bmesh.ops.extrude_face_region(bm, geom=[face])
    moved = [v for v in ext["geom"] if isinstance(v, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=Vector((0, depth, 0)), verts=moved)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    o.location = Vector(loc) + Vector((0, -depth / 2, 0))
    o.rotation_euler = (0, math.radians(rot_y), 0)
    scene.collection.objects.link(o)
    if bevel > 0:
        b = o.modifiers.new("Bevel", "BEVEL")
        b.width = bevel
        b.segments = 3
        b.limit_method = "ANGLE"
    return o


def torus(scene, name, major, minor, loc=(0, 0, 0)):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor,
                                     major_segments=160, minor_segments=32,
                                     location=loc, rotation=(math.radians(90), 0, 0))
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.shade_smooth()
    return o


def sphere(scene, name, r, loc):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=48, ring_count=24)
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.shade_smooth()
    return o


# Classic lightning glyph, roughly 1 unit tall, centred at origin (X right, Z up).
BOLT = [(0.10, 0.50), (-0.20, 0.02), (-0.02, 0.02), (-0.14, -0.50),
        (0.22, 0.06), (0.03, 0.06), (0.16, 0.50)]


def scaled(pts, sx, sz):
    return [(x * sx, z * sz) for x, z in pts]


# ------------------------------------------------------------------ logos
def render(scene, path, w, h):
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("rendered", path)


def build_xcollider():
    scene = reset_scene()
    studio_lights(scene)
    chrome = mat_chrome()
    dark = mat_dark_metal()
    cyan = mat_emit("Cyan", (0.1, 0.6, 1.0), 7)
    white_hot = mat_emit("WhiteHot", (0.85, 0.95, 1.0), 40)
    violet = mat_emit("Violet", (0.55, 0.3, 1.0), 14)

    ez = 1.0  # emblem centre height
    # Accelerator ring: dark outer ring, chrome lip, glowing inner groove.
    assign(torus(scene, "RingOuter", 1.0, 0.11, (0, 0, ez)), dark)
    assign(torus(scene, "RingLip", 1.0, 0.075, (0, -0.06, ez)), chrome)
    assign(torus(scene, "RingGlow", 0.86, 0.022, (0, -0.02, ez)), cyan)
    assign(torus(scene, "RingGlow2", 1.14, 0.012, (0, -0.02, ez)), violet)
    # Two particles racing around the ring.
    for ang, m in ((35, white_hot), (215, white_hot)):
        a = math.radians(ang)
        assign(sphere(scene, f"P{ang}", 0.07, (math.cos(a) * 1.0, -0.2, ez + math.sin(a) * 1.0)), m)
    # Two lightning bolts crossing into an X.
    for rot in (-38, 38):
        b = poly_prism(scene, f"Bolt{rot}", scaled(BOLT, 1.25, 1.45), 0.14, (0, 0, ez), rot, 0.012)
        assign(b, chrome)
        core = poly_prism(scene, f"BoltCore{rot}", scaled(BOLT, 0.78, 1.18), 0.03, (0, -0.1, ez), rot)
        assign(core, cyan)
    assign(sphere(scene, "Collision", 0.12, (0, -0.15, ez)), white_hot)

    # Wordmark: one text object, the X glows cyan (per-character material).
    word = text_obj(scene, "XCOLLIDER", FONT_BLACK, 0.95, 0.07, 0.012, (0, 0, -0.75), spacing=1.1)
    word.data.materials.append(chrome)
    word.data.materials.append(mat_emit("XLetter", (0.1, 0.62, 1.0), 4.5))
    word.data.body_format[0].material_index = 1
    tag = text_obj(scene, "S T U D I O S", FONT_COND, 0.26, 0.0, 0.0, (0, 0, -1.5), spacing=1.6)
    assign(tag, mat_emit("TagBlue", (0.35, 0.6, 1.0), 2.5))

    add_camera(scene, 6.4, z=0.1, tilt_deg=4)
    render(scene, os.path.join(OUT_DIR, "xcollider_raw.png"), 2048, 1600)


def build_blyskuch():
    scene = reset_scene()
    studio_lights(scene)
    chrome = mat_chrome("ChromeWarm", (0.92, 0.9, 0.86), 0.15)
    yellow = mat_emit("Volt", (1.0, 0.75, 0.12), 5)
    cyan = mat_emit("CyanB", (0.1, 0.55, 1.0), 5)

    t = text_obj(scene, "BLYSKUCH", FONT_BLACK, 1.6, 0.18, 0.02, (0, 0, 0), spacing=1.02)
    assign(t, chrome)
    # Heavy bolt slashing behind the text.
    bolt = poly_prism(scene, "BigBolt", scaled(BOLT, 1.5, 2.6), 0.06, (0.42, -0.3, 0.05), -12, 0.01)
    assign(bolt, yellow)
    halo = poly_prism(scene, "BoltBack", scaled(BOLT, 2.1, 3.1), 0.06, (0.42, 0.4, 0.05), -12, 0.01)
    assign(halo, mat_dark_metal("BoltBackMetal"))
    under = poly_prism(scene, "Bar", [(-3.9, -0.035), (3.9, -0.035), (3.9, 0.035), (-3.9, 0.035)],
                       0.04, (0, 0.1, -1.05))
    assign(under, cyan)
    add_camera(scene, 9.2, z=0.0, tilt_deg=5)
    render(scene, os.path.join(OUT_DIR, "blyskuch_raw.png"), 2048, 900)


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    which = ARGS[1] if len(ARGS) > 1 else "all"
    if which in ("all", "xcollider"):
        build_xcollider()
    if which in ("all", "blyskuch"):
        build_blyskuch()
