"""Imports the hand-made city (RawAssets/City/Export from Tools/city/export_ue.py) into Unreal.

  UnrealEditor-Cmd.exe Blyskuch.uproject -run=pythonscript -script="C:/Work/Games/Blyskuch/Tools/city/ue_city_import.py"
Env CITY_STEPS = comma list of tex,mat,mesh,catalog (default all); CITY_FILTER = substrings of mesh names (comma list).

Creates:
  /Game/City/Textures/<set>/T_<set>_{D,N,ARM}
  /Game/City/Materials/M_CityTex, M_CityProc, M_CityProc2S, M_CityEmissive, M_CityGlass + MI_<blender material>
  /Game/City/Meshes/<part>   (Nanite, complex collision; *_Glass parts translucent, not Nanite)
  Content/WorldData/CityCatalog.json (catalog with asset paths for ABlyskuchCity)
Log lines start with "CITY:".
"""
import json
import os
import sys
import shutil
import traceback

import unreal

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "weather"))
from wet import add_wet  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXP = os.path.join(ROOT, "RawAssets", "City", "Export")
PH = os.path.join(ROOT, "RawAssets", "PolyHaven", "textures")
TEX = "/Game/City/Textures"
MAT = "/Game/City/Materials"
MESH = "/Game/City/Meshes"

AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
STEPS = [s.strip() for s in os.environ.get("CITY_STEPS", "tex,mat,mesh,catalog").split(",")]
FILTER = os.environ.get("CITY_FILTER", "")


def log(msg):
    unreal.log_warning("CITY: " + msg)


MATS = json.load(open(os.path.join(EXP, "materials.json")))
CAT = json.load(open(os.path.join(EXP, "catalog.json")))


# ============================================================================================ textures
def import_files(files, dest, names):
    tasks = []
    for f, n in zip(files, names):
        t = unreal.AssetImportTask()
        t.filename = f
        t.destination_path = dest
        t.destination_name = n
        t.automated = True
        t.replace_existing = True
        t.save = False
        tasks.append(t)
    AT.import_asset_tasks(tasks)


def set_tex(path, srgb, comp, group):
    t = EAL.load_asset(path)
    if t is None:
        raise RuntimeError("texture import failed " + path)
    t.set_editor_property("srgb", srgb)
    t.set_editor_property("compression_settings", comp)
    t.set_editor_property("lod_group", group)
    EAL.save_asset(path, only_if_is_dirty=False)


def tex_sets():
    return sorted({d["args"][0] for d in MATS.values() if d["kind"] == "textured"})


def textures():
    TC = unreal.TextureCompressionSettings
    TG = unreal.TextureGroup
    for name in tex_sets():
        dest = f"{TEX}/{name}"
        if EAL.does_asset_exist(f"{dest}/T_{name}_ARM"):
            continue
        d = os.path.join(PH, name)
        files = [os.path.join(d, f"{name}_{k}_2k.jpg") for k in ("diff", "nor_dx", "arm")]
        import_files(files, dest, [f"T_{name}_D", f"T_{name}_N", f"T_{name}_ARM"])
        set_tex(f"{dest}/T_{name}_D", True, TC.TC_DEFAULT, TG.TEXTUREGROUP_WORLD)
        set_tex(f"{dest}/T_{name}_N", False, TC.TC_NORMALMAP, TG.TEXTUREGROUP_WORLD_NORMAL_MAP)
        set_tex(f"{dest}/T_{name}_ARM", False, TC.TC_MASKS, TG.TEXTUREGROUP_WORLD)
        log("texture set " + name)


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
        # clear in place: instances and meshes keep pointing at it
        m = EAL.load_asset(path)
        MEL.delete_all_material_expressions(m)
        for e in list(MEL.get_material_expressions(m)):
            MEL.delete_material_expression(m, e)
        return m
    return AT.create_asset(name, MAT, unreal.Material, unreal.MaterialFactoryNew())


def custom(m, x, y, code, ins, outs=()):
    c = expr(m, unreal.MaterialExpressionCustom, x, y, code=code, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
             description="City")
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


def sp(m, name, v, x, y):
    return expr(m, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=v)


def vp(m, name, c, x, y):
    return expr(m, unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name, default_value=unreal.LinearColor(c[0], c[1], c[2], 1))


F1 = unreal.CustomMaterialOutputType.CMOT_FLOAT1
F3 = unreal.CustomMaterialOutputType.CMOT_FLOAT3

TEX_HLSL = r"""
float3 c = D * Tint * (UseVC > 0.5 ? VC : float3(1, 1, 1));
Rgh = lerp(A.g, RoughVal, RoughOv);
Met = lerp(A.b, MetalVal, MetalOv);
AO = A.r;
Nrm = normalize(lerp(float3(0, 0, 1), N, NStr));
return c;
"""

PROC_HLSL = r"""
float2 u = UV;
float3 c = C1;
float bump = 0;
if (Pattern > 0.5 && Pattern < 1.5) {
  float row = floor(u.y / P2);
  float off = frac(row * 0.37) * P1;
  float col = floor((u.x + off) / P1);
  float h = frac(sin(row * 12.9898 + col * 78.233) * 43758.5453);
  float g = sin((u.x + h * 7.0) * 2.1 + sin(u.y * 37.0 + h * 5.0) * 1.4) * 0.5 + 0.5;
  c = lerp(C1, C2, saturate(g * 0.55 + h * 0.45));
  float2 f = float2(frac((u.x + off) / P1), frac(u.y / P2));
  float edge = (f.y < 0.02 || f.x < 0.004) ? 1 : 0;
  c *= 1 - edge * 0.6;
} else if (Pattern > 1.5 && Pattern < 2.5) {
  float2 id = floor(u / P1);
  float2 f = frac(u / P1) * P1;
  float gr = (f.x < P2 || f.y < P2) ? 1 : 0;
  float h = frac(sin(dot(id, float2(12.9898, 78.233))) * 43758.5453);
  float chk = Checker > 0.5 ? fmod(abs(id.x + id.y), 2.0) : h;
  c = lerp(lerp(C1, C2, chk), Grout, gr);
} else if (Pattern > 2.5 && Pattern < 3.5) {
  float2 id = floor(u * 40.0);
  float h = frac(sin(dot(id, float2(12.9898, 78.233))) * 43758.5453);
  float2 f = frac(u * 40.0) - 0.5;
  float chip = (h > 0.55 && length(f) < 0.32) ? 1 : 0;
  c = lerp(C1, lerp(C1 * 0.45, float3(0.85, 0.8, 0.74), frac(h * 7.0)), chip);
} else if (Pattern > 3.5) {
  float f = frac(u.y / P1);
  c = C1 * (f < 0.06 ? 0.65 : (0.92 + 0.08 * f));
}
if (UseVC > 0.5) c *= VC;
return c;
"""


def m_tex():
    m = fresh("M_CityTex")
    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1600, 0)
    mul = expr(m, unreal.MaterialExpressionMultiply, -1400, 0)
    link(uv, "", mul, "A")
    link(sp(m, "UVScale", 0.33, -1600, 120), "", mul, "B")
    ST = unreal.MaterialSamplerType
    dflt = "/Game/City/Textures/white_stucco/T_white_stucco"
    tex = {}
    for i, (pn, st, t) in enumerate((("Diffuse", ST.SAMPLERTYPE_COLOR, dflt + "_D"), ("Normal", ST.SAMPLERTYPE_NORMAL, dflt + "_N"),
                                      ("ARM", ST.SAMPLERTYPE_MASKS, dflt + "_ARM"))):
        e = expr(m, unreal.MaterialExpressionTextureSampleParameter2D, -1100, -300 + i * 260, parameter_name=pn,
                 texture=EAL.load_asset(t), sampler_type=st)
        link(mul, "", e, "UVs")
        tex[pn] = e
    c = custom(m, -500, 0, TEX_HLSL, ["D", "A", "N", "Tint", "VC", "UseVC", "RoughOv", "RoughVal", "MetalOv", "MetalVal", "NStr"],
               [("Rgh", F1), ("Met", F1), ("AO", F1), ("Nrm", F3)])
    link(tex["Diffuse"], "RGB", c, "D")
    link(tex["ARM"], "RGB", c, "A")
    link(tex["Normal"], "RGB", c, "N")
    link(vp(m, "Tint", (1, 1, 1), -800, 400), "", c, "Tint")
    link(expr(m, unreal.MaterialExpressionVertexColor, -800, 500), "", c, "VC")
    for i, (n, v) in enumerate((("UseVC", 1.0), ("RoughOv", 0.0), ("RoughVal", 0.5), ("MetalOv", 1.0), ("MetalVal", 0.0), ("NStr", 1.0))):
        link(sp(m, n, v, -800, 600 + i * 80), "", c, n)
    w = add_wet(m, expr, link, (c, ""), (c, "Rgh"), (c, "Nrm"), por=0.6, pud=0.7)
    to_prop(w, "", unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(w, "WR", unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(c, "Met", unreal.MaterialProperty.MP_METALLIC)
    to_prop(c, "AO", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    to_prop(w, "WN", unreal.MaterialProperty.MP_NORMAL)
    finish(m)


def m_proc(name, two_sided):
    m = fresh(name)
    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1200, 0)
    c = custom(m, -500, 0, PROC_HLSL, ["UV", "C1", "C2", "Grout", "Pattern", "P1", "P2", "Checker", "VC", "UseVC"])
    link(uv, "", c, "UV")
    link(vp(m, "Color", (0.6, 0.6, 0.6), -900, 100), "", c, "C1")
    link(vp(m, "Color2", (0.5, 0.5, 0.5), -900, 200), "", c, "C2")
    link(vp(m, "Grout", (0.55, 0.52, 0.48), -900, 300), "", c, "Grout")
    for i, (n, v) in enumerate((("Pattern", 0.0), ("P1", 1.0), ("P2", 0.2), ("Checker", 0.0), ("UseVC", 1.0))):
        link(sp(m, n, v, -900, 400 + i * 80), "", c, n)
    link(expr(m, unreal.MaterialExpressionVertexColor, -900, 820), "", c, "VC")
    w = add_wet(m, expr, link, (c, ""), (sp(m, "Roughness", 0.5, -300, 300), ""), None, por=0.5, pud=0.7)
    to_prop(w, "", unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(w, "WR", unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(w, "WN", unreal.MaterialProperty.MP_NORMAL)
    to_prop(sp(m, "Metallic", 0.0, -300, 380), "", unreal.MaterialProperty.MP_METALLIC)
    if two_sided:
        m.set_editor_property("two_sided", True)
    finish(m)


def m_emissive():
    m = fresh("M_CityEmissive")
    col = vp(m, "Color", (1, 0.8, 0.5), -800, 0)
    mul = expr(m, unreal.MaterialExpressionMultiply, -500, 0)
    link(col, "", mul, "A")
    link(sp(m, "Strength", 5.0, -800, 120), "", mul, "B")
    to_prop(mul, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    to_prop(expr(m, unreal.MaterialExpressionConstant3Vector, -500, 200, constant=unreal.LinearColor(0.02, 0.02, 0.02, 1)), "",
            unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(sp(m, "Roughness", 0.3, -500, 300), "", unreal.MaterialProperty.MP_ROUGHNESS)
    finish(m)


def m_glass():
    m = fresh("M_CityGlass")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
    m.set_editor_property("two_sided", True)
    to_prop(vp(m, "Tint", (0.6, 0.66, 0.68), -500, 0), "", unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(sp(m, "Opacity", 0.16, -500, 120), "", unreal.MaterialProperty.MP_OPACITY)
    to_prop(expr(m, unreal.MaterialExpressionConstant, -500, 200, r=0.03), "", unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(expr(m, unreal.MaterialExpressionConstant, -500, 260, r=1.0), "", unreal.MaterialProperty.MP_SPECULAR)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    MEL.recompile_material(m)
    EAL.save_asset(f"{MAT}/M_CityGlass", only_if_is_dirty=False)


def finish(m):
    m.set_editor_property("used_with_nanite", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    MEL.recompile_material(m)
    EAL.save_asset(f"{MAT}/{m.get_name()}", only_if_is_dirty=False)


def mi(name, parent, scalars=(), vectors=(), textures=()):
    path = f"{MAT}/{name}"
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    inst = AT.create_asset(name, MAT, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(inst, EAL.load_asset(f"{MAT}/{parent}"))
    for k, v in scalars:
        MEL.set_material_instance_scalar_parameter_value(inst, k, float(v))
    for k, c in vectors:
        MEL.set_material_instance_vector_parameter_value(inst, k, unreal.LinearColor(c[0], c[1], c[2], 1))
    for k, t in textures:
        MEL.set_material_instance_texture_parameter_value(inst, k, EAL.load_asset(t))
    EAL.save_asset(path, only_if_is_dirty=False)


def avg(a, b):
    return [(x + y) / 2 for x, y in zip(a, b)]


def instances():
    for name, d in MATS.items():
        k, a, kw = d["kind"], d["args"], d["kw"]
        n = "MI_" + name
        try:
            if k == "textured":
                tex, size = a[0], a[1]
                tint = kw.get("tint", a[2] if len(a) > 2 else (1, 1, 1, 1))
                rough = kw.get("rough")
                metal = kw.get("metal")
                base = f"{TEX}/{tex}/T_{tex}"
                mi(n, "M_CityTex",
                   [("UVScale", 1.0 / size), ("UseVC", 1.0 if kw.get("use_col", True) else 0.0), ("NStr", kw.get("normal", 1.0)),
                    ("RoughOv", 0.0 if rough is None else 1.0), ("RoughVal", 0.5 if rough is None else rough),
                    ("MetalOv", 0.0 if metal is None else 1.0), ("MetalVal", 0.0 if metal is None else metal)],
                   [("Tint", tint)], [("Diffuse", base + "_D"), ("Normal", base + "_N"), ("ARM", base + "_ARM")])
            elif k == "plain":
                mi(n, "M_CityProc", [("Roughness", kw.get("rough", 0.5)), ("Metallic", kw.get("metal", 0.0)),
                                     ("UseVC", 1.0 if kw.get("use_col", True) else 0.0)], [("Color", a[0])])
            elif k == "wood":
                planks = kw.get("planks", a[2] if len(a) > 2 else None)
                pl = planks or (1.2, 0.14)
                mi(n, "M_CityProc", [("Pattern", 1.0), ("P1", pl[0]), ("P2", pl[1]), ("Roughness", kw.get("rough", 0.45))],
                   [("Color", a[0]), ("Color2", a[1])])
            elif k == "tiles":
                size = kw.get("size", a[2] if len(a) > 2 else 0.3)
                grout = kw.get("grout", (0.55, 0.52, 0.48))
                mi(n, "M_CityProc", [("Pattern", 2.0), ("P1", size), ("P2", max(0.002, kw.get("gap", 0.004))),
                                     ("Checker", 1.0 if kw.get("checker") else 0.0), ("Roughness", kw.get("rough", 0.35))],
                   [("Color", a[0]), ("Color2", a[1]), ("Grout", grout)])
            elif k == "terrazzo":
                mi(n, "M_CityProc", [("Pattern", 3.0), ("Roughness", kw.get("rough", 0.18))], [("Color", a[0])])
            elif k == "siding":
                mi(n, "M_CityProc", [("Pattern", 4.0), ("P1", kw.get("board", 0.2)), ("Roughness", kw.get("rough", 0.55))], [("Color", a[0])])
            elif k == "leaf":
                c2 = a[1] if len(a) > 1 and a[1] else a[0]
                mi(n, "M_CityProc2S", [("Roughness", 0.55)], [("Color", avg(a[0], c2))])
            elif k == "emissive":
                mi(n, "M_CityEmissive", [("Strength", a[1])], [("Color", a[0])])
            elif k == "glass":
                mi(n, "M_CityGlass", [], [("Tint", [x * 0.7 for x in a[0]])])
            else:
                log(f"unknown kind {k} for {name}")
        except Exception as e:
            log(f"material {name} failed: {e}")
    log(f"material instances {len(MATS)}")


def materials():
    m_tex()
    m_proc("M_CityProc", False)
    m_proc("M_CityProc2S", True)
    m_emissive()
    m_glass()
    instances()


# ============================================================================================ meshes
def fbx_options(nanite):
    o = unreal.FbxImportUI()
    o.set_editor_property("import_mesh", True)
    o.set_editor_property("import_materials", False)
    o.set_editor_property("import_textures", False)
    o.set_editor_property("import_as_skeletal", False)
    o.set_editor_property("import_animations", False)
    o.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_STATIC_MESH)
    sm = o.get_editor_property("static_mesh_import_data")
    sm.set_editor_property("combine_meshes", True)
    sm.set_editor_property("build_nanite", nanite)
    sm.set_editor_property("generate_lightmap_u_vs", False)
    sm.set_editor_property("auto_generate_collision", False)
    sm.set_editor_property("import_uniform_scale", 1.0)
    sm.set_editor_property("vertex_color_import_option", unreal.VertexColorImportOption.REPLACE)
    sm.set_editor_property("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)
    return o


def part_names():
    names = []
    for b in CAT["buildings"]:
        for p in b["parts"]:
            if p["mesh"] not in names:
                names.append(p["mesh"])
        for d in b.get("doors", []):
            if d["leaf"] not in names:
                names.append(d["leaf"])
    return [n for n in names if any(f in n for f in FILTER.split(","))]


def meshes():
    names = part_names()
    for i, n in enumerate(names):
        glass = n.endswith("_Glass")
        t = unreal.AssetImportTask()
        t.filename = os.path.join(EXP, n + ".fbx")
        t.destination_path = MESH
        t.destination_name = n
        t.automated = True
        t.replace_existing = True
        t.save = False
        t.options = fbx_options(not glass)
        AT.import_asset_tasks([t])
        path = f"{MESH}/{n}"
        mesh = EAL.load_asset(path)
        if mesh is None:
            log("missing " + path)
            continue
        mats = list(mesh.get_editor_property("static_materials"))
        for s in mats:
            base = str(s.get_editor_property("material_slot_name")).split(".")[0]
            mp = f"{MAT}/MI_{base}"
            if EAL.does_asset_exist(mp):
                s.set_editor_property("material_interface", EAL.load_asset(mp))
            else:
                log(f"{n}: no material {base}")
        bs = mesh.get_editor_property("body_setup")
        if bs:
            bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
        if n.startswith("SM_Tree"):
            # leaves are tiny loose quads: without area preservation Nanite simplifies whole crowns away
            ns = mesh.get_editor_property("nanite_settings")
            done = False
            for prop, val in (("shape_preservation", "PRESERVE_AREA"), ("preserve_area", True)):
                try:
                    if prop == "shape_preservation":
                        val = getattr(unreal.NaniteShapePreservation, val)
                    ns.set_editor_property(prop, val)
                    done = True
                    break
                except Exception:
                    continue
            mesh.set_editor_property("nanite_settings", ns)
            log(f"{n}: nanite preserve area {done}")
        mesh.set_editor_property("static_materials", mats)   # one rebuild for all slots
        EAL.save_asset(path, only_if_is_dirty=False)
        log(f"mesh {i + 1}/{len(names)} {n}")


def catalog():
    out = {"buildings": []}
    for b in CAT["buildings"]:
        nb = dict(b)
        nb["parts"] = [dict(p, mesh=f"{MESH}/{p['mesh']}.{p['mesh']}") for p in b["parts"]]
        nb["doors"] = [dict(d, leaf=f"{MESH}/{d['leaf']}.{d['leaf']}") for d in b.get("doors", [])]
        out["buildings"].append(nb)
    dst = os.path.join(ROOT, "Content", "WorldData", "CityCatalog.json")
    json.dump(out, open(dst, "w"))
    log("catalog -> " + dst)


try:
    if "tex" in STEPS:
        textures()
    if "mat" in STEPS:
        materials()
    if "wet" in STEPS:
        # masters only (wet layer): instances keep their parents
        m_tex()
        m_proc("M_CityProc", False)
        m_proc("M_CityProc2S", True)
    if "mesh" in STEPS:
        meshes()
    if "catalog" in STEPS:
        catalog()
    log("done")
except Exception:
    log("FAILED " + traceback.format_exc())
