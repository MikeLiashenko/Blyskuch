"""Imports the characters and Jack's car into Unreal.

  UnrealEditor-Cmd.exe Blyskuch.uproject -run=pythonscript -script="C:/Work/Games/Blyskuch/Tools/character/ue_char_import.py"
Env CHAR_STEPS = comma list of npctex,npcmat,npc,anim,jack,car (default all).

Creates
  /Game/Characters/NPC/<Avatar>/SK_<Avatar> (+ textures, material instances)   from RawAssets/NPC/Export (rb_convert.py)
  /Game/Characters/Anims/<gender>/A_<clip>
  /Game/Characters/Jack/SK_Jack (+ materials)                                   from RawAssets/Jack (jack.py)
  /Game/Vehicles/Chaser/SM_Chaser_* (+ materials)                               from RawAssets/Car (car.py)
  Content/WorldData/Characters.json   (asset paths, gender, clip speeds for the game)
Log lines start with "CHAR:".
"""
import json
import os
import sys

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
NPC = os.path.join(ROOT, "RawAssets", "NPC")
EXP = os.path.join(NPC, "Export")
JACK = os.path.join(ROOT, "RawAssets", "Jack")
CAR = os.path.join(ROOT, "RawAssets", "Car")
AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
STEPS = [s.strip() for s in os.environ.get("CHAR_STEPS", "npctex,npcmat,npc,anim,jack,car").split(",")]
MAN = json.load(open(os.path.join(EXP, "manifest.json")))
MAT = "/Game/Characters/Materials"
SKEL = {"male": "/Game/Characters/NPC/Male_Adult_01/SK_Male_Adult_01_Skeleton",
        "female": "/Game/Characters/NPC/Female_Adult_01/SK_Female_Adult_01_Skeleton"}


def log(msg):
    unreal.log_warning("CHAR: " + msg)


def task(f, dest, name, options=None):
    t = unreal.AssetImportTask()
    t.filename = f
    t.destination_path = dest
    t.destination_name = name
    t.automated = True
    t.replace_existing = True
    t.save = True
    if options:
        t.options = options
    AT.import_asset_tasks([t])
    return EAL.load_asset(f"{dest}/{name}")


# ============================================================================================ materials
def expr(m, cls, x, y, **props):
    e = MEL.create_material_expression(m, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def link(a, a_out, b, b_in):
    if not MEL.connect_material_expressions(a, a_out, b, b_in):
        raise RuntimeError(f"connect failed {a.get_name()}:{a_out} -> {b.get_name()}:{b_in}")


def to_prop(e, out, prop):
    if not MEL.connect_material_property(e, out, prop):
        raise RuntimeError(f"property connect failed {e.get_name()}:{out} -> {prop}")


def fresh(name):
    path = f"{MAT}/{name}"
    if EAL.does_asset_exist(path):
        m = EAL.load_asset(path)
        MEL.delete_all_material_expressions(m)
        return m
    return AT.create_asset(name, MAT, unreal.Material, unreal.MaterialFactoryNew())


def sp(m, name, v, x, y):
    return expr(m, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=v)


def vp(m, name, c, x, y):
    return expr(m, unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name,
                default_value=unreal.LinearColor(c[0], c[1], c[2], 1))


def custom(m, x, y, code, ins, outs=(), otype=None):
    c = expr(m, unreal.MaterialExpressionCustom, x, y, code=code,
             output_type=otype or unreal.CustomMaterialOutputType.CMOT_FLOAT3, description="Char")
    cis = []
    for n in ins:
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", n)
        cis.append(ci)
    c.set_editor_property("inputs", cis)
    cos = []
    for n, t in outs:
        co = unreal.CustomOutput()
        co.set_editor_property("output_name", n)
        co.set_editor_property("output_type", t)
        cos.append(co)
    c.set_editor_property("additional_outputs", cos)
    return c


F1 = unreal.CustomMaterialOutputType.CMOT_FLOAT1
F3 = unreal.CustomMaterialOutputType.CMOT_FLOAT3
ST = unreal.MaterialSamplerType


def finish(m, skel=True):
    if skel:
        m.set_editor_property("used_with_skeletal_mesh", True)
    MEL.recompile_material(m)
    EAL.save_asset(f"{MAT}/{m.get_name()}", only_if_is_dirty=False)


def texparam(m, name, path, stype, x, y):
    return expr(m, unreal.MaterialExpressionTextureSampleParameter2D, x, y, parameter_name=name,
                texture=EAL.load_asset(path), sampler_type=stype)


def m_rocketbox(masked):
    """Rocketbox skin/clothes: colour, normal and a specular map (bright = shiny)."""
    m = fresh("M_RB_Masked" if masked else "M_RB")
    base = "/Game/Characters/NPC/Male_Adult_01/T_m002_"
    if masked:
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        m.set_editor_property("two_sided", True)
        c = texparam(m, "Color", base + "opacity_color", ST.SAMPLERTYPE_COLOR, -800, 0)
        to_prop(c, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
        to_prop(c, "A", unreal.MaterialProperty.MP_OPACITY_MASK)
        to_prop(sp(m, "Roughness", 0.55, -400, 200), "", unreal.MaterialProperty.MP_ROUGHNESS)
    else:
        c = texparam(m, "Color", base + "body_color", ST.SAMPLERTYPE_COLOR, -900, -200)
        n = texparam(m, "Normal", base + "body_normal", ST.SAMPLERTYPE_NORMAL, -900, 60)
        s = texparam(m, "Specular", base + "body_specular", ST.SAMPLERTYPE_MASKS, -900, 320)
        k = custom(m, -450, 260, "return saturate(lerp(0.85, 0.32, S.g * Shine));", ["S", "Shine"], otype=F1)
        link(s, "RGB", k, "S")
        link(sp(m, "Shine", 1.0, -700, 520), "", k, "Shine")
        to_prop(c, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
        to_prop(n, "RGB", unreal.MaterialProperty.MP_NORMAL)
        to_prop(k, "", unreal.MaterialProperty.MP_ROUGHNESS)
    finish(m)


def mi(name, folder, parent, scalars=(), vectors=(), textures=()):
    path = f"{folder}/{name}"
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    inst = AT.create_asset(name, folder, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(inst, EAL.load_asset(parent))
    for k, v in scalars:
        MEL.set_material_instance_scalar_parameter_value(inst, k, float(v))
    for k, c in vectors:
        MEL.set_material_instance_vector_parameter_value(inst, k, unreal.LinearColor(c[0], c[1], c[2], 1))
    for k, t in textures:
        MEL.set_material_instance_texture_parameter_value(inst, k, EAL.load_asset(t))
    EAL.save_asset(path, only_if_is_dirty=False)
    return inst


# ============================================================================================ NPC
def npc_textures():
    TC = unreal.TextureCompressionSettings
    for name, a in MAN["avatars"].items():
        dest = f"/Game/Characters/NPC/{name}"
        for f in a["textures"]:
            if not f.endswith(".tga"):
                continue
            tn = "T_" + f[:-4]
            if EAL.does_asset_exist(f"{dest}/{tn}"):
                continue
            t = task(os.path.join(NPC, "Avatars", name, "Textures", f), dest, tn)
            if t is None:
                log("texture failed " + f)
                continue
            normal = f.endswith("_normal.tga")
            spec = f.endswith("_specular.tga")
            t.set_editor_property("max_texture_size", 1024)
            t.set_editor_property("srgb", not (normal or spec))
            t.set_editor_property("compression_settings", TC.TC_NORMALMAP if normal else (TC.TC_MASKS if spec else TC.TC_DEFAULT))
            t.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_CHARACTER_NORMAL_MAP if normal
                                  else unreal.TextureGroup.TEXTUREGROUP_CHARACTER)
            EAL.save_asset(f"{dest}/{tn}", only_if_is_dirty=False)
        log("textures " + name)


def npc_materials():
    m_rocketbox(False)
    m_rocketbox(True)
    for name, a in MAN["avatars"].items():
        dest = f"/Game/Characters/NPC/{name}"
        for slot in a["materials"]:
            pre = f"{dest}/T_{slot}"
            if slot.endswith("_opacity"):
                mi("MI_" + slot, dest, f"{MAT}/M_RB_Masked", textures=[("Color", pre + "_color")])
            else:
                mi("MI_" + slot, dest, f"{MAT}/M_RB", textures=[("Color", pre + "_color"), ("Normal", pre + "_normal"),
                                                                ("Specular", pre + "_specular")])
        log("materials " + name)


def sk_options(skeleton=None, anims=False, mesh=True):
    o = unreal.FbxImportUI()
    o.set_editor_property("import_mesh", mesh)
    o.set_editor_property("import_as_skeletal", True)
    o.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_ANIMATION if not mesh else unreal.FBXImportType.FBXIT_SKELETAL_MESH)
    o.set_editor_property("import_materials", False)
    o.set_editor_property("import_textures", False)
    o.set_editor_property("import_animations", anims)
    o.set_editor_property("create_physics_asset", False)
    if skeleton:
        o.set_editor_property("skeleton", EAL.load_asset(skeleton))
    sk = o.get_editor_property("skeletal_mesh_import_data")
    sk.set_editor_property("import_uniform_scale", 1.0)
    sk.set_editor_property("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS_AND_TANGENTS)
    sk.set_editor_property("vertex_color_import_option", unreal.VertexColorImportOption.REPLACE)
    sk.set_editor_property("use_t0_as_ref_pose", False)
    if anims:
        ad = o.get_editor_property("anim_sequence_import_data")
        ad.set_editor_property("import_uniform_scale", 1.0)
        ad.set_editor_property("animation_length", unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
        ad.set_editor_property("remove_redundant_keys", False)
    return o


def assign_materials(mesh, folder):
    mats = list(mesh.get_editor_property("materials"))
    for s in mats:
        slot = str(s.get_editor_property("material_slot_name"))
        p = f"{folder}/MI_{slot}"
        if EAL.does_asset_exist(p):
            s.set_editor_property("material_interface", EAL.load_asset(p))
        else:
            log(f"no material {p}")
    mesh.set_editor_property("materials", mats)


def npcs():
    order = ["Male_Adult_01", "Female_Adult_01"] + [n for n in MAN["avatars"] if n not in ("Male_Adult_01", "Female_Adult_01")]
    for name in order:
        a = MAN["avatars"][name]
        dest = f"/Game/Characters/NPC/{name}"
        first = name in ("Male_Adult_01", "Female_Adult_01")
        mesh = task(os.path.join(EXP, f"SK_{name}.fbx"), dest, f"SK_{name}",
                    sk_options(None if first else SKEL[a["gender"]]))
        if mesh is None:
            log("mesh failed " + name)
            continue
        assign_materials(mesh, dest)
        EAL.save_asset(f"{dest}/SK_{name}", only_if_is_dirty=False)
        sk = mesh.get_editor_property("skeleton")
        log(f"npc {name}: skeleton {sk.get_path_name() if sk else None}, bounds {mesh.get_bounds()}")


def anims():
    for name, a in MAN["anims"].items():
        dest = f"/Game/Characters/Anims/{a['gender']}"
        seq = task(os.path.join(EXP, f"A_{name}.fbx"), dest, f"A_{name}", sk_options(SKEL[a["gender"]], anims=True, mesh=False))
        if seq is None:
            log("anim failed " + name)
            continue
        seq.set_editor_property("enable_root_motion", False)
        EAL.save_asset(f"{dest}/A_{name}", only_if_is_dirty=False)
        log(f"anim {name}: {seq.get_editor_property('sequence_length') if hasattr(seq, 'sequence_length') else ''}")


# ============================================================================================ Jack
def m_skin_tex():
    """Jack's photo-textured skin (head, hands): colour / normal / specular maps with subsurface scattering"""
    m = fresh("M_Jack_SkinTex")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SUBSURFACE)
    base = f"{JACK_TEX_SRC}/T_m112_"
    c = texparam(m, "Color", base + "head_color", ST.SAMPLERTYPE_COLOR, -900, -200)
    n = texparam(m, "Normal", base + "head_normal", ST.SAMPLERTYPE_NORMAL, -900, 60)
    s = texparam(m, "Specular", base + "head_specular", ST.SAMPLERTYPE_MASKS, -900, 320)
    k = custom(m, -450, 260, "return saturate(lerp(0.78, 0.36, S.g * Shine));", ["S", "Shine"], otype=F1)
    link(s, "RGB", k, "S")
    link(sp(m, "Shine", 1.0, -700, 520), "", k, "Shine")
    to_prop(c, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(n, "RGB", unreal.MaterialProperty.MP_NORMAL)
    to_prop(k, "", unreal.MaterialProperty.MP_ROUGHNESS)
    # light scattered through the skin takes the skin's own colour (dark hair and beard stay dark)
    sss = custom(m, -450, 420, "return C * C * Tint * 1.6;", ["C", "Tint"])
    link(c, "RGB", sss, "C")
    link(vp(m, "ScatterTint", (1.0, 0.5, 0.36), -700, 640), "", sss, "Tint")
    to_prop(sss, "", unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    to_prop(sp(m, "ScatterAmount", 0.25, -450, 560), "", unreal.MaterialProperty.MP_OPACITY)
    finish(m)


JACK_TEX_SRC = "/Game/Characters/NPC/Delivery_Male_01"


def jack():
    jm = json.load(open(os.path.join(JACK, "jack.json")))
    dest = "/Game/Characters/Jack"
    # one master with the cloth variants picked by parameters (see jack.py for the slot list)
    m_jack()
    for slot, d in jm["materials"].items():
        mi("MI_" + slot, dest, f"{MAT}/M_Jack", scalars=[(k, v) for k, v in d.get("s", {}).items()],
           vectors=[(k, v) for k, v in d.get("v", {}).items()])
    # textured skin: Jack's own head colour map, the base avatar's normal / specular maps and hands
    TC = unreal.TextureCompressionSettings
    t = task(os.path.join(JACK, "tex", "T_Jack_Head_Color.png"), dest, "T_Jack_Head_Color")
    t.set_editor_property("srgb", True)
    t.set_editor_property("compression_settings", TC.TC_DEFAULT)
    t.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_CHARACTER)
    EAL.save_asset(f"{dest}/T_Jack_Head_Color", only_if_is_dirty=False)
    m_skin_tex()
    for slot, maps in jm.get("textured", {}).items():
        tex = [(k, f"{dest}/{v}" if v.startswith("T_Jack") else f"{JACK_TEX_SRC}/T_{v}") for k, v in maps.items()]
        mi("MI_" + slot, dest, f"{MAT}/M_Jack_SkinTex", textures=tex)
    mesh = task(os.path.join(JACK, "SK_Jack.fbx"), dest, "SK_Jack", sk_options(SKEL["male"]))
    assign_materials(mesh, dest)
    EAL.save_asset(f"{dest}/SK_Jack", only_if_is_dirty=False)
    log(f"jack: bounds {mesh.get_bounds()} slots {[str(x.get_editor_property('material_slot_name')) for x in mesh.get_editor_property('materials')]}")


JACK_HLSL = r"""
// Pattern: 0 plain, 1 woven fabric, 3 leather, 4 skin, 5 hair, 6 eye, 8 rubber
// Vertex colour: fabric R = second colour panel, G = dark seam / zip, B = reflective tape, A = mud
float3 c = C1;
float r = Rough;
float3 n = float3(0, 0, 1);
float2 u = UV * Scale;
if (Pattern < 0.5) {
  c = lerp(C1, C2, VC.r);
} else if (Pattern < 1.5) {
  float wx = sin(u.x * 6.2831 * 40.0), wy = sin(u.y * 6.2831 * 40.0);
  n = normalize(float3(wx * 0.12, wy * 0.12, 1));
  c = lerp(C1, C2, VC.r) * (0.94 + 0.06 * wx * wy);
  c = lerp(c, float3(0.5, 0.52, 0.52), VC.b);
  r = lerp(r, 0.3, VC.b);
  c *= 1.0 - 0.7 * VC.g;
} else if (Pattern < 3.5) {
  float g = frac(sin(dot(floor(u * 900.0), float2(12.9898, 78.233))) * 43758.5453);
  n = normalize(float3((g - 0.5) * 0.25, (frac(g * 7.0) - 0.5) * 0.25, 1));
  c = C1 * (0.9 + 0.2 * g);
  c = lerp(c, C1 * 1.7, VC.g * 0.35);
  c = lerp(c, C2, VC.r);
  r = lerp(Rough, 0.85, VC.r);
} else if (Pattern < 4.5) {
  // skin: R blush, G stubble + brows, B lips
  float pore = frac(sin(dot(floor(u * 2600.0), float2(12.9898, 78.233))) * 43758.5453);
  n = normalize(float3((pore - 0.5) * 0.08, (frac(pore * 3.1) - 0.5) * 0.08, 1));
  c = lerp(C1, C1 * float3(1.1, 0.78, 0.74), VC.r);
  c = lerp(c, C1 * float3(0.95, 0.55, 0.5), VC.b);
  float stub = step(0.4, frac(sin(dot(floor(u * 5200.0), float2(39.346, 11.135))) * 43758.5453));
  c = lerp(c, C2, VC.g * (0.5 + 0.5 * stub));
  r = lerp(Rough, 0.62, VC.g) - VC.b * 0.12;
} else if (Pattern < 5.5) {
  float s = sin(u.x * 6.2831 * 160.0 + sin(u.y * 30.0) * 2.0);
  float h1 = frac(sin(dot(floor(u * 40.0), float2(12.9898, 78.233))) * 43758.5453);
  n = normalize(float3(s * 0.35, 0, 1));
  c = C1 * (0.75 + 0.25 * s) * (0.85 + 0.3 * h1);
} else if (Pattern < 6.5) {
  // eyeball: UV (0.5, 0.5) looks forward
  float d = length(UV - 0.5);
  float ir = smoothstep(0.105, 0.095, d);
  float pu = smoothstep(0.045, 0.038, d);
  float ang = atan2(UV.y - 0.5, UV.x - 0.5);
  float fib = 0.75 + 0.25 * sin(ang * 37.0) * sin(ang * 11.0 + 1.0);
  float limbal = smoothstep(0.07, 0.1, d) * ir;
  c = lerp(C1, C2 * fib * (0.7 + 3.0 * d), ir);
  c *= 1.0 - limbal * 0.6;
  c = lerp(c, float3(0.005, 0.005, 0.005), pu);
  r = 0.04;
} else {
  float g = frac(sin(dot(floor(u * 60.0), float2(12.9898, 78.233))) * 43758.5453);
  c = lerp(C1, C2, VC.r) * (0.92 + 0.12 * g);
}
c = lerp(c, c * float3(0.55, 0.47, 0.36) + float3(0.03, 0.022, 0.012), saturate(VC.a * Dirt));
r = lerp(r, saturate(r + 0.15), saturate(VC.a * Dirt));
Rgh = saturate(r);
Nrm = normalize(lerp(float3(0, 0, 1), n, NStr));
return c;
"""


def m_jack():
    m = fresh("M_Jack")
    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1200, 0)
    vc = expr(m, unreal.MaterialExpressionVertexColor, -1200, 120)
    c = custom(m, -500, 0, JACK_HLSL, ["UV", "VC", "C1", "C2", "Pattern", "Scale", "Rough", "NStr", "Dirt"],
               [("Rgh", F1), ("Nrm", F3)])
    link(uv, "", c, "UV")
    app = expr(m, unreal.MaterialExpressionAppendVector, -1000, 120)
    link(vc, "", app, "A")
    link(vc, "A", app, "B")
    link(app, "", c, "VC")
    link(vp(m, "Color", (0.5, 0.5, 0.5), -900, 200), "", c, "C1")
    link(vp(m, "Color2", (0.3, 0.3, 0.3), -900, 300), "", c, "C2")
    for i, (n, v) in enumerate((("Pattern", 0.0), ("Scale", 1.0), ("Rough", 0.6), ("NStr", 1.0), ("Dirt", 0.0))):
        link(sp(m, n, v, -900, 400 + i * 80), "", c, n)
    to_prop(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(c, "Rgh", unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(c, "Nrm", unreal.MaterialProperty.MP_NORMAL)
    to_prop(sp(m, "Metallic", 0.0, -300, 300), "", unreal.MaterialProperty.MP_METALLIC)
    to_prop(sp(m, "Subsurface", 0.0, -300, 380), "", unreal.MaterialProperty.MP_SPECULAR)
    finish(m)


# ============================================================================================ car
def m_car_paint():
    m = fresh("M_CarPaint")
    vc = expr(m, unreal.MaterialExpressionVertexColor, -900, 0)
    code = r"""
// VC.r = paint 1 / 2 mix (stripe), VC.a = dirt
float3 c = lerp(C1, C2, VC.r);
c = lerp(c, float3(0.32, 0.27, 0.2), saturate(VC.a * Dirt));
return c;
"""
    c = custom(m, -500, 0, code, ["VC", "C1", "C2", "Dirt"])
    app = expr(m, unreal.MaterialExpressionAppendVector, -700, 0)
    link(vc, "", app, "A")
    link(vc, "A", app, "B")
    link(app, "", c, "VC")
    link(vp(m, "Color", (0.6, 0.05, 0.02), -900, 200), "", c, "C1")
    link(vp(m, "Color2", (0.9, 0.9, 0.9), -900, 300), "", c, "C2")
    link(sp(m, "Dirt", 0.8, -900, 400), "", c, "Dirt")
    to_prop(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(sp(m, "Metallic", 0.15, -300, 200), "", unreal.MaterialProperty.MP_METALLIC)
    to_prop(sp(m, "Roughness", 0.28, -300, 280), "", unreal.MaterialProperty.MP_ROUGHNESS)
    finish(m, skel=False)


def m_car_simple(name, translucent=False, emissive=False):
    m = fresh(name)
    if translucent:
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
        m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
        m.set_editor_property("two_sided", True)
        to_prop(sp(m, "Opacity", 0.35, -500, 400), "", unreal.MaterialProperty.MP_OPACITY)
    col = vp(m, "Color", (0.1, 0.1, 0.1), -800, 0)
    to_prop(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(sp(m, "Roughness", 0.5, -500, 120), "", unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(sp(m, "Metallic", 0.0, -500, 200), "", unreal.MaterialProperty.MP_METALLIC)
    if emissive:
        mul = expr(m, unreal.MaterialExpressionMultiply, -500, 300)
        link(vp(m, "Glow", (0, 0, 0), -800, 300), "", mul, "A")
        link(sp(m, "GlowStrength", 1.0, -800, 400), "", mul, "B")
        to_prop(mul, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    finish(m, skel=False)


def car():
    cm = json.load(open(os.path.join(CAR, "car.json")))
    dest = "/Game/Vehicles/Chaser"
    m_car_paint()
    m_car_simple("M_CarSimple", emissive=True)
    m_car_simple("M_CarGlass", translucent=True)
    for slot, d in cm["materials"].items():
        mi("MI_" + slot, dest, f"{MAT}/{d['parent']}", scalars=list(d.get("s", {}).items()), vectors=list(d.get("v", {}).items()))
    for part in cm["parts"]:
        o = unreal.FbxImportUI()
        o.set_editor_property("import_mesh", True)
        o.set_editor_property("import_materials", False)
        o.set_editor_property("import_textures", False)
        o.set_editor_property("import_as_skeletal", False)
        o.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_STATIC_MESH)
        sm = o.get_editor_property("static_mesh_import_data")
        sm.set_editor_property("combine_meshes", True)
        sm.set_editor_property("build_nanite", False)
        sm.set_editor_property("generate_lightmap_u_vs", False)
        sm.set_editor_property("auto_generate_collision", False)
        sm.set_editor_property("vertex_color_import_option", unreal.VertexColorImportOption.REPLACE)
        sm.set_editor_property("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)
        mesh = task(os.path.join(CAR, part + ".fbx"), dest, part, o)
        if mesh is None:
            log("car part failed " + part)
            continue
        mats = list(mesh.get_editor_property("static_materials"))
        for s in mats:
            slot = str(s.get_editor_property("material_slot_name"))
            p = f"{dest}/MI_{slot}"
            if EAL.does_asset_exist(p):
                s.set_editor_property("material_interface", EAL.load_asset(p))
            else:
                log(f"car: no material {p}")
        mesh.set_editor_property("static_materials", mats)
        EAL.save_asset(f"{dest}/{part}", only_if_is_dirty=False)
        log(f"car part {part}: {mesh.get_bounds()}")
    car_cpu_access()


def car_cpu_access():
    """the game copies the body into a procedural mesh that crashes dent (ABlyskuchCar::BuildShell): CPU access"""
    path = "/Game/Vehicles/Chaser/SM_Chaser_Body"
    mesh = EAL.load_asset(path)
    if mesh is None:
        log("no " + path)
        return
    mesh.set_editor_property("allow_cpu_access", True)
    EAL.save_asset(path, only_if_is_dirty=False)
    log("car body: allow CPU access")


# ============================================================================================ catalog for the game
JACK_BASE = "Delivery_Male_01"


def catalog():
    out = {"male_skeleton": SKEL["male"], "npcs": [], "anims": {}}
    for name, a in MAN["avatars"].items():
        if name == JACK_BASE:
            continue  # Jack's face: never on a pedestrian
        out["npcs"].append({"name": name, "gender": a["gender"], "mesh": f"/Game/Characters/NPC/{name}/SK_{name}.SK_{name}"})
    for name, a in MAN["anims"].items():
        out["anims"][name] = {"path": f"/Game/Characters/Anims/{a['gender']}/A_{name}.A_{name}", "speed": a["speed"],
                              "gender": a["gender"]}
    json.dump(out, open(os.path.join(ROOT, "Content", "WorldData", "Characters.json"), "w"), indent=1)


try:
    if "npctex" in STEPS:
        npc_textures()
    if "npcmat" in STEPS:
        npc_materials()
    if "npc" in STEPS:
        npcs()
    if "anim" in STEPS:
        anims()
    if "jack" in STEPS:
        jack()
    if "car" in STEPS:
        car()
    if "carcpu" in STEPS:
        car_cpu_access()
    catalog()
    log("done")
except Exception as e:
    import traceback
    log("FAILED " + traceback.format_exc())
