"""Builds /Game/Maps/Island inside the Unreal Editor from the generated island data.

Run with the full editor (landscape edit layers need the GPU):
  UnrealEditor.exe Blyskuch.uproject -ExecutePythonScript="<abs>/Tools/island/ue_island_build.py"
The editor quits when done. Log lines are prefixed with "ISLAND:".
Steps: textures -> materials (+ instances for every mesh slot) -> FBX meshes (Nanite) ->
level (landscape, environment, instances, roads) -> save.
"""
import glob
import os
import traceback

import unreal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ISL = os.path.join(ROOT, "RawAssets", "Island")
MESH_DIR = os.path.join(ROOT, "RawAssets", "Meshes")
ROAD_DIR = os.path.join(ROOT, "RawAssets", "Roads")
TEX = "/Game/Island/Textures"
MAT = "/Game/Island/Materials"
MESH = "/Game/Island/Meshes"
ROADS = "/Game/Island/Roads"
MAP = "/Game/Maps/Island"

AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary


def log(msg):
    unreal.log("ISLAND: " + str(msg))


# =============================================================================================== textures
def import_tasks(files, dest, options=None, names=None):
    tasks = []
    for i, f in enumerate(files):
        t = unreal.AssetImportTask()
        t.filename = f
        t.destination_path = dest
        t.destination_name = names[i] if names else os.path.splitext(os.path.basename(f))[0]
        t.automated = True
        t.replace_existing = True
        t.save = False
        if options is not None:
            t.options = options
        tasks.append(t)
    AT.import_asset_tasks(tasks)


def textures():
    spec = [
        ("T_IslandColor_Final.png", "T_IslandColor", dict(srgb=True, comp=unreal.TextureCompressionSettings.TC_DEFAULT, group=unreal.TextureGroup.TEXTUREGROUP_WORLD)),
        ("T_IslandSplatA.png", "T_IslandSplatA", dict(srgb=False, comp=unreal.TextureCompressionSettings.TC_DEFAULT, group=unreal.TextureGroup.TEXTUREGROUP_WORLD)),
        ("T_IslandSplatB.png", "T_IslandSplatB", dict(srgb=False, comp=unreal.TextureCompressionSettings.TC_DEFAULT, group=unreal.TextureGroup.TEXTUREGROUP_WORLD)),
        ("T_DetailNoise.png", "T_DetailNoise", dict(srgb=False, comp=unreal.TextureCompressionSettings.TC_DEFAULT, group=unreal.TextureGroup.TEXTUREGROUP_WORLD, wrap=True)),
        ("T_WaterNormal.png", "T_WaterNormal", dict(srgb=False, comp=unreal.TextureCompressionSettings.TC_NORMALMAP, group=unreal.TextureGroup.TEXTUREGROUP_WORLD_NORMAL_MAP, wrap=True)),
        ("T_IslandMap.png", "T_IslandMap", dict(srgb=True, comp=unreal.TextureCompressionSettings.TC_DEFAULT, group=unreal.TextureGroup.TEXTUREGROUP_UI, ui=True)),
    ]
    import_tasks([os.path.join(ISL, s[0]) for s in spec], TEX, names=[s[1] for s in spec])
    for _, name, o in spec:
        path = f"{TEX}/{name}"
        t = EAL.load_asset(path)
        if t is None:
            raise RuntimeError("texture import failed " + path)
        t.set_editor_property("srgb", o["srgb"])
        t.set_editor_property("compression_settings", o["comp"])
        t.set_editor_property("lod_group", o["group"])
        if not o.get("wrap"):
            t.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
            t.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
        if o.get("ui"):
            t.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
            t.set_editor_property("never_stream", True)
        EAL.save_asset(path, only_if_is_dirty=False)
    log("textures imported")


# =============================================================================================== materials
def new_material(name):
    path = f"{MAT}/{name}"
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    return AT.create_asset(name, MAT, unreal.Material, unreal.MaterialFactoryNew())


def expr(m, cls, x, y, **props):
    e = MEL.create_material_expression(m, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def vparam(m, name, x, y, default=(1, 1, 1, 1)):
    return expr(m, unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name, default_value=unreal.LinearColor(*default))


def sparam(m, name, x, y, default=0.0):
    return expr(m, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=default)


def tex_sample(m, tex_path, x, y, sampler=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR):
    return expr(m, unreal.MaterialExpressionTextureSample, x, y, texture=EAL.load_asset(tex_path), sampler_type=sampler)


def custom(m, x, y, code, inputs, out=unreal.CustomMaterialOutputType.CMOT_FLOAT3, desc="Custom"):
    c = expr(m, unreal.MaterialExpressionCustom, x, y, code=code, output_type=out, description=desc)
    ins = []
    for n in inputs:
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", n)
        ins.append(ci)
    c.set_editor_property("inputs", ins)
    return c


def link(a, a_out, b, b_in):
    if not MEL.connect_material_expressions(a, a_out, b, b_in):
        raise RuntimeError(f"connect failed {a.get_name()}:{a_out} -> {b.get_name()}:{b_in}")


def to_prop(e, out, prop):
    if not MEL.connect_material_property(e, out, prop):
        raise RuntimeError(f"property connect failed {e.get_name()} -> {prop}")


def finish(m, ism=True):
    if ism:
        m.set_editor_property("used_with_instanced_static_meshes", True)
    try:
        m.set_editor_property("used_with_nanite", True)
    except Exception:
        pass
    MEL.recompile_material(m)
    EAL.save_asset(m.get_path_name(), only_if_is_dirty=False)


def m_surface():
    """Opaque PBR surface with procedural detail; parameters drive every hard-surface instance."""
    m = new_material("M_Surface")
    col = vparam(m, "Color", -900, -300, (0.8, 0.8, 0.8, 1))
    rough = sparam(m, "Roughness", -400, 0, 0.7)
    metal = sparam(m, "Metallic", -400, 80, 0.0)
    spec = sparam(m, "Specular", -400, 160, 0.5)
    emi = vparam(m, "EmissiveColor", -900, 300, (0, 0, 0, 1))
    emis = sparam(m, "EmissiveStrength", -900, 450, 0.0)
    amt = sparam(m, "DetailAmount", -900, -150, 0.25)
    scale = sparam(m, "DetailScale", -1300, -50, 1.0)
    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1300, -200)
    mul = expr(m, unreal.MaterialExpressionMultiply, -1100, -150)
    link(uv, "", mul, "A")
    link(scale, "", mul, "B")
    noise = tex_sample(m, f"{TEX}/T_DetailNoise", -900, -50)
    link(mul, "", noise, "UVs")
    c = custom(m, -600, -250,
               "float n = lerp(1.0, (0.78 + 0.44 * N.r) * (0.9 + 0.2 * N.b), Amt); return C * n;",
               ["C", "N", "Amt"], desc="DetailColor")
    link(col, "", c, "C")
    link(noise, "RGB", c, "N")
    link(amt, "", c, "Amt")
    to_prop(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rc = custom(m, -200, 0, "return saturate(R + (N.g - 0.5) * 0.25 * Amt);", ["R", "N", "Amt"],
                unreal.CustomMaterialOutputType.CMOT_FLOAT1, "DetailRough")
    link(rough, "", rc, "R")
    link(noise, "RGB", rc, "N")
    link(amt, "", rc, "Amt")
    to_prop(rc, "", unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(metal, "", unreal.MaterialProperty.MP_METALLIC)
    to_prop(spec, "", unreal.MaterialProperty.MP_SPECULAR)
    em = expr(m, unreal.MaterialExpressionMultiply, -600, 350)
    link(emi, "", em, "A")
    link(emis, "", em, "B")
    to_prop(em, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    finish(m)
    return m


def m_foliage():
    m = new_material("M_Foliage")
    m.set_editor_property("two_sided", True)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    a = vparam(m, "ColorA", -900, -300, (0.1, 0.25, 0.05, 1))
    b = vparam(m, "ColorB", -900, -150, (0.2, 0.35, 0.08, 1))
    rough = sparam(m, "Roughness", -400, 100, 0.65)
    trans = sparam(m, "Translucency", -900, 300, 0.6)
    rnd = expr(m, unreal.MaterialExpressionPerInstanceRandom, -900, 0)
    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1300, 150, u_tiling=3.0, v_tiling=3.0)
    noise = tex_sample(m, f"{TEX}/T_DetailNoise", -1100, 150)
    link(uv, "", noise, "UVs")
    c = custom(m, -600, -200,
               "float t = saturate(R * 0.8 + N.g * 0.4); float3 c = lerp(A, B, t); c *= 0.8 + 0.4 * N.r; return c;",
               ["A", "B", "R", "N"], desc="FoliageColor")
    link(a, "", c, "A")
    link(b, "", c, "B")
    link(rnd, "", c, "R")
    link(noise, "RGB", c, "N")
    to_prop(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    sss = expr(m, unreal.MaterialExpressionMultiply, -300, 250)
    link(c, "", sss, "A")
    link(trans, "", sss, "B")
    to_prop(sss, "", unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    to_prop(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    finish(m)
    return m


def m_water():
    """Single Layer Water for the ocean and rivers: depth-based turquoise comes from absorption."""
    m = new_material("M_Water")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
    uvs = sparam(m, "UVScale", -1500, 0, 1.0)
    spd = sparam(m, "WaveSpeed", -1500, 100, 1.0)
    strength = sparam(m, "NormalStrength", -700, 300, 0.6)
    tc = expr(m, unreal.MaterialExpressionTextureCoordinate, -1500, -150)
    uv = expr(m, unreal.MaterialExpressionMultiply, -1300, -100)
    link(tc, "", uv, "A")
    link(uvs, "", uv, "B")
    t = expr(m, unreal.MaterialExpressionTime, -1500, 200)
    tt = expr(m, unreal.MaterialExpressionMultiply, -1300, 150)
    link(t, "", tt, "A")
    link(spd, "", tt, "B")
    p1 = expr(m, unreal.MaterialExpressionPanner, -1100, -150, speed_x=0.012, speed_y=0.006)
    p2 = expr(m, unreal.MaterialExpressionPanner, -1100, 50, speed_x=-0.007, speed_y=0.011)
    link(uv, "", p1, "Coordinate")
    link(tt, "", p1, "Time")
    uv2 = expr(m, unreal.MaterialExpressionMultiply, -1250, 50, const_b=0.37)
    link(uv, "", uv2, "A")
    link(uv2, "", p2, "Coordinate")
    link(tt, "", p2, "Time")
    n1 = tex_sample(m, f"{TEX}/T_WaterNormal", -850, -150, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    n2 = tex_sample(m, f"{TEX}/T_WaterNormal", -850, 50, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    link(p1, "", n1, "UVs")
    link(p2, "", n2, "UVs")
    nc = custom(m, -500, 0, "float3 n = float3(A.xy + B.xy, A.z * B.z); n.xy *= S; return normalize(n);",
                ["A", "B", "S"], desc="WaterNormal")
    link(n1, "RGB", nc, "A")
    link(n2, "RGB", nc, "B")
    link(strength, "", nc, "S")
    to_prop(nc, "", unreal.MaterialProperty.MP_NORMAL)
    base = vparam(m, "SurfaceColor", -500, -300, (0.0, 0.0, 0.0, 1))
    to_prop(base, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rough = sparam(m, "Roughness", -500, 200, 0.03)
    to_prop(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    out = expr(m, unreal.MaterialExpressionSingleLayerWaterMaterialOutput, -100, 450)
    sc = vparam(m, "Scattering", -500, 400, (0.003, 0.03, 0.03, 1))
    ab = vparam(m, "Absorption", -500, 550, (0.35, 0.084, 0.0737, 1))
    for nm in ("Scattering Coefficients", "ScatteringCoefficients"):
        if MEL.connect_material_expressions(sc, "", out, nm):
            break
    for nm in ("Absorption Coefficients", "AbsorptionCoefficients"):
        if MEL.connect_material_expressions(ab, "", out, nm):
            break
    finish(m)
    return m


def m_landscape():
    m = new_material("M_IslandLandscape")
    def coords(scale, x, y):
        return expr(m, unreal.MaterialExpressionLandscapeLayerCoords, x, y, mapping_scale=scale)
    macro_uv = coords(4080.0, -1600, -400)
    fine_uv = coords(2.0, -1600, 0)
    med_uv = coords(30.0, -1600, 300)
    col = tex_sample(m, f"{TEX}/T_IslandColor", -1300, -500, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    sa = tex_sample(m, f"{TEX}/T_IslandSplatA", -1300, -250)
    sb = tex_sample(m, f"{TEX}/T_IslandSplatB", -1300, -50)
    n1 = tex_sample(m, f"{TEX}/T_DetailNoise", -1300, 150)
    n2 = tex_sample(m, f"{TEX}/T_DetailNoise", -1300, 350)
    for s in (col, sa, sb):
        link(macro_uv, "", s, "UVs")
    link(fine_uv, "", n1, "UVs")
    link(med_uv, "", n2, "UVs")
    nrm = expr(m, unreal.MaterialExpressionVertexNormalWS, -1300, 550)
    code = """
float fine = N1.r; float med = N2.g; float big = N2.b;
float3 c = Col;
float urban = saturate(SB.g);
float natural = 1.0 - urban;
c *= lerp(1.0, lerp(0.74, 1.24, fine) * lerp(0.86, 1.14, med), 0.8 * natural + 0.3);
float3 sandC = float3(0.62, 0.52, 0.36) * lerp(0.9, 1.08, fine);
c = lerp(c, lerp(c, sandC, 0.4), saturate(SA.r));
float steep = saturate((0.80 - Nrm.z) * 5.0);
float rockW = saturate(max(SA.a * 0.55, steep)) * natural;
float3 rockC = float3(0.20, 0.19, 0.17) * lerp(0.7, 1.3, fine) * lerp(0.85, 1.15, big);
c = lerp(c, rockC, rockW * 0.7);
float snow = saturate(SB.r * 1.5) * saturate((Nrm.z - 0.5) * 4.0);
c = lerp(c, float3(0.82, 0.85, 0.9) * lerp(0.92, 1.04, fine), snow);
return c;
"""
    c = custom(m, -800, -200, code, ["Col", "SA", "SB", "N1", "N2", "Nrm"], desc="IslandColor")
    link(col, "RGB", c, "Col")
    link(sa, "RGBA", c, "SA")
    link(sb, "RGBA", c, "SB")
    link(n1, "RGB", c, "N1")
    link(n2, "RGB", c, "N2")
    link(nrm, "", c, "Nrm")
    to_prop(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rc = custom(m, -800, 200, "float snow = saturate(SB.r * 1.5); return saturate(0.92 - 0.3 * snow - 0.12 * SB.g + (N1.g - 0.5) * 0.12);",
                ["SB", "N1"], unreal.CustomMaterialOutputType.CMOT_FLOAT1, "IslandRough")
    link(sb, "RGBA", rc, "SB")
    link(n1, "RGB", rc, "N1")
    to_prop(rc, "", unreal.MaterialProperty.MP_ROUGHNESS)
    spec = expr(m, unreal.MaterialExpressionConstant, -400, 300, r=0.35)
    to_prop(spec, "", unreal.MaterialProperty.MP_SPECULAR)
    MEL.recompile_material(m)
    EAL.save_asset(m.get_path_name(), only_if_is_dirty=False)
    return m


# Every material slot used by the Blender assets / road meshes -> parameters.
S = dict
SURFACES = {
    "MI_Concrete_White": S(c=(0.78, 0.78, 0.76), r=0.75),
    "MI_Concrete_Cream": S(c=(0.72, 0.62, 0.46), r=0.75),
    "MI_Concrete_Grey": S(c=(0.36, 0.36, 0.35), r=0.85, d=0.4),
    "MI_Glass_Blue": S(c=(0.035, 0.08, 0.13), r=0.05, m=0.6, s=1.0, d=0.05),
    "MI_Glass_Teal": S(c=(0.03, 0.12, 0.13), r=0.05, m=0.6, s=1.0, d=0.05),
    "MI_Glass_Dark": S(c=(0.015, 0.02, 0.03), r=0.06, m=0.5, s=1.0, d=0.05),
    "MI_Glass_Railing": S(c=(0.2, 0.32, 0.34), r=0.05, m=0.4, s=1.0, d=0.0),
    "MI_Metal_White": S(c=(0.8, 0.8, 0.8), r=0.35, m=0.6, d=0.1),
    "MI_Metal_Dark": S(c=(0.05, 0.05, 0.06), r=0.4, m=0.7, d=0.1),
    "MI_Window_Frame": S(c=(0.6, 0.6, 0.62), r=0.4, m=0.5, d=0.05),
    "MI_Spandrel": S(c=(0.09, 0.11, 0.13), r=0.25, m=0.4, d=0.05),
    "MI_Pastel_Pink": S(c=(0.88, 0.42, 0.5), r=0.8),
    "MI_Pastel_Mint": S(c=(0.4, 0.8, 0.62), r=0.8),
    "MI_Pastel_Yellow": S(c=(0.95, 0.78, 0.32), r=0.8),
    "MI_Pastel_Blue": S(c=(0.38, 0.6, 0.88), r=0.8),
    "MI_Pastel_Peach": S(c=(0.95, 0.58, 0.38), r=0.8),
    "MI_Stucco_White": S(c=(0.82, 0.8, 0.74), r=0.85, d=0.35),
    "MI_Stucco_Cream": S(c=(0.8, 0.68, 0.48), r=0.85, d=0.35),
    "MI_Roof_Terracotta": S(c=(0.5, 0.17, 0.08), r=0.75, d=0.45),
    "MI_Roof_Gravel": S(c=(0.3, 0.3, 0.28), r=0.95, d=0.5),
    "MI_Awning_Red": S(c=(0.6, 0.04, 0.04), r=0.8),
    "MI_Awning_White": S(c=(0.85, 0.85, 0.82), r=0.8),
    "MI_Awning_Blue": S(c=(0.04, 0.16, 0.55), r=0.8),
    "MI_Wood": S(c=(0.3, 0.19, 0.11), r=0.8, d=0.5),
    "MI_Pool_Water": S(c=(0.05, 0.4, 0.6), r=0.03, s=1.0, e=(0.0, 0.08, 0.12), d=0.0),
    "MI_Sidewalk": S(c=(0.5, 0.48, 0.44), r=0.9, d=0.45),
    "MI_Asphalt": S(c=(0.055, 0.055, 0.06), r=0.85, d=0.55, ds=0.6),
    "MI_Line_White": S(c=(0.8, 0.8, 0.76), r=0.7, d=0.3),
    "MI_Line_Yellow": S(c=(0.8, 0.55, 0.06), r=0.7, d=0.3),
    "MI_Neon_Pink": S(c=(1.0, 0.2, 0.6), r=0.4, e=(1.0, 0.08, 0.5), es=12.0, d=0.0),
    "MI_Neon_Cyan": S(c=(0.2, 0.9, 1.0), r=0.4, e=(0.08, 0.8, 1.0), es=12.0, d=0.0),
    "MI_Neon_Red": S(c=(1.0, 0.05, 0.05), r=0.4, e=(1.0, 0.03, 0.02), es=25.0, d=0.0),
    "MI_Lamp_Glow": S(c=(1.0, 0.9, 0.7), r=0.4, e=(1.0, 0.82, 0.55), es=6.0, d=0.0),
    "MI_Ribbed_Metal_Grey": S(c=(0.45, 0.46, 0.48), r=0.5, m=0.5),
    "MI_Ribbed_Metal_Blue": S(c=(0.14, 0.26, 0.48), r=0.5, m=0.4),
    "MI_Container_Red": S(c=(0.45, 0.05, 0.04), r=0.6, m=0.3, d=0.45),
    "MI_Container_Blue": S(c=(0.04, 0.13, 0.36), r=0.6, m=0.3, d=0.45),
    "MI_Container_Orange": S(c=(0.8, 0.28, 0.04), r=0.6, m=0.3, d=0.45),
    "MI_Container_Green": S(c=(0.04, 0.3, 0.12), r=0.6, m=0.3, d=0.45),
    "MI_Crane_Red": S(c=(0.6, 0.08, 0.05), r=0.55, m=0.3),
    "MI_Dome_White": S(c=(0.88, 0.88, 0.88), r=0.4, d=0.1),
    "MI_Lounger_White": S(c=(0.85, 0.85, 0.85), r=0.6, d=0.1),
    "MI_Palm_Trunk": S(c=(0.3, 0.24, 0.17), r=0.9, d=0.6, ds=3.0),
    "MI_Palm_Crownshaft": S(c=(0.18, 0.3, 0.1), r=0.6),
    "MI_Coconut": S(c=(0.25, 0.18, 0.06), r=0.6),
    "MI_Bark": S(c=(0.16, 0.11, 0.07), r=0.9, d=0.6, ds=3.0),
    "MI_Rock": S(c=(0.24, 0.23, 0.21), r=0.9, d=0.7, ds=0.5),
}
FOLIAGE = {
    "MI_Palm_Leaf": ((0.12, 0.28, 0.05), (0.24, 0.36, 0.08)),
    "MI_Leaf_Broad": ((0.05, 0.16, 0.025), (0.12, 0.26, 0.04)),
    "MI_Leaf_Broad2": ((0.12, 0.22, 0.03), (0.2, 0.3, 0.05)),
    "MI_Conifer_Needle": ((0.02, 0.08, 0.03), (0.05, 0.14, 0.05)),
    "MI_Bush_Leaf": ((0.06, 0.18, 0.03), (0.12, 0.26, 0.05)),
    "MI_Grass": ((0.12, 0.3, 0.04), (0.22, 0.38, 0.06)),
    "MI_Grass_Dry": ((0.4, 0.33, 0.15), (0.5, 0.42, 0.22)),
}
WATERS = {
    "MI_Ocean": S(uv=2400.0, ab=(0.35, 0.084, 0.0737), sc=(0.003, 0.025, 0.03), ns=0.55),
    "MI_River_Water": S(uv=0.18, ab=(0.45, 0.16, 0.12), sc=(0.01, 0.025, 0.02), ns=0.35),
}


def new_mi(name, parent):
    path = f"{MAT}/{name}"
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    mi = AT.create_asset(name, MAT, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, parent)
    return mi


def lc(t):
    return unreal.LinearColor(t[0], t[1], t[2], 1.0)


def materials():
    surf = m_surface()
    fol = m_foliage()
    wat = m_water()
    land = m_landscape()
    for name, p in SURFACES.items():
        mi = new_mi(name, surf)
        MEL.set_material_instance_vector_parameter_value(mi, "Color", lc(p["c"]))
        MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", p.get("r", 0.7))
        MEL.set_material_instance_scalar_parameter_value(mi, "Metallic", p.get("m", 0.0))
        MEL.set_material_instance_scalar_parameter_value(mi, "Specular", p.get("s", 0.5))
        MEL.set_material_instance_scalar_parameter_value(mi, "DetailAmount", p.get("d", 0.25))
        MEL.set_material_instance_scalar_parameter_value(mi, "DetailScale", p.get("ds", 1.0))
        if "e" in p:
            MEL.set_material_instance_vector_parameter_value(mi, "EmissiveColor", lc(p["e"]))
            MEL.set_material_instance_scalar_parameter_value(mi, "EmissiveStrength", p.get("es", 1.0))
        EAL.save_asset(mi.get_path_name(), only_if_is_dirty=False)
    for name, (a, b) in FOLIAGE.items():
        mi = new_mi(name, fol)
        MEL.set_material_instance_vector_parameter_value(mi, "ColorA", lc(a))
        MEL.set_material_instance_vector_parameter_value(mi, "ColorB", lc(b))
        EAL.save_asset(mi.get_path_name(), only_if_is_dirty=False)
    for name, p in WATERS.items():
        mi = new_mi(name, wat)
        MEL.set_material_instance_scalar_parameter_value(mi, "UVScale", p["uv"])
        MEL.set_material_instance_vector_parameter_value(mi, "Absorption", lc(p["ab"]))
        MEL.set_material_instance_vector_parameter_value(mi, "Scattering", lc(p["sc"]))
        MEL.set_material_instance_scalar_parameter_value(mi, "NormalStrength", p["ns"])
        EAL.save_asset(mi.get_path_name(), only_if_is_dirty=False)
    log("materials created")
    return land


# =============================================================================================== meshes
def fbx_options(collision):
    o = unreal.FbxImportUI()
    o.set_editor_property("import_mesh", True)
    o.set_editor_property("import_materials", False)
    o.set_editor_property("import_textures", False)
    o.set_editor_property("import_as_skeletal", False)
    o.set_editor_property("import_animations", False)
    o.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_STATIC_MESH)
    sm = o.get_editor_property("static_mesh_import_data")
    sm.set_editor_property("combine_meshes", True)
    sm.set_editor_property("build_nanite", True)
    sm.set_editor_property("generate_lightmap_u_vs", False)
    sm.set_editor_property("auto_generate_collision", collision)
    sm.set_editor_property("import_uniform_scale", 100.0)  # Blender metres arrive as cm
    return o


def assign_materials(path):
    mesh = EAL.load_asset(path)
    if mesh is None:
        log("missing mesh " + path)
        return
    mats = mesh.get_editor_property("static_materials")
    for i, sm in enumerate(mats):
        slot = str(sm.get_editor_property("material_slot_name"))
        base = slot.split(".")[0]
        mi = EAL.load_asset(f"{MAT}/{base}") if EAL.does_asset_exist(f"{MAT}/{base}") else None
        if mi is None:
            log(f"no material for slot {slot} on {path}")
            continue
        mesh.set_material(i, mi)
    name = path.rsplit("/", 1)[-1]
    veg = name.startswith(("SM_Palm", "SM_Tree", "SM_Conifer", "SM_Bush", "SM_Grass"))
    ns = mesh.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", True)
    if veg:
        try:
            ns.set_editor_property("preserve_area", True)
        except Exception:
            pass
    mesh.set_editor_property("nanite_settings", ns)
    if name.startswith(("SM_Road", "SM_River")):
        bs = mesh.get_editor_property("body_setup")
        if bs:
            bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    EAL.save_asset(path, only_if_is_dirty=False)


def meshes():
    unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX 0")
    files = sorted(glob.glob(os.path.join(MESH_DIR, "SM_*.fbx")))
    bld = [f for f in files if not os.path.basename(f).startswith(("SM_Palm", "SM_Tree", "SM_Conifer", "SM_Bush", "SM_Grass", "SM_Umbrella", "SM_Rock"))]
    veg = [f for f in files if f not in bld]
    if os.environ.get("ISLAND_ROADS_ONLY") == "1":
        files = []
    else:
        import_tasks(bld, MESH, fbx_options(True))
        import_tasks(veg, MESH, fbx_options(False))
    road_files = sorted(glob.glob(os.path.join(ROAD_DIR, "SM_*.fbx")))
    import_tasks(road_files, ROADS, fbx_options(False))
    for f in files:
        assign_materials(f"{MESH}/{os.path.splitext(os.path.basename(f))[0]}")
    for f in road_files:
        assign_materials(f"{ROADS}/{os.path.splitext(os.path.basename(f))[0]}")
    # sanity: scale check on one mesh (Condo A should be ~108 m tall)
    m = EAL.load_asset(f"{MESH}/SM_Condo_A")
    if m:
        b = m.get_bounds()
        log(f"SM_Condo_A bounds origin={b.origin} extent={b.box_extent}")
    m = EAL.load_asset(f"{MESH}/SM_Deco_Pink")
    if m:
        bb = m.get_bounding_box()
        log(f"SM_Deco_Pink box min={bb.min} max={bb.max}")
    log(f"meshes imported: {len(files)} assets, {len(road_files)} road tiles")


# =============================================================================================== level
def level(land_mat):
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if EAL.does_asset_exist(MAP):
        EAL.delete_asset(MAP)
    if not les.new_level(MAP):
        raise RuntimeError("new_level failed")
    ocean = EAL.load_asset(f"{MAT}/MI_Ocean")
    MEL.set_material_instance_scalar_parameter_value(ocean, "UVScale", 2400.0)  # 60 km tile -> 25 m waves
    EAL.save_asset(ocean.get_path_name(), only_if_is_dirty=False)
    B = unreal.BlyskuchIslandBuilder
    B.clear_level()
    B.setup_environment(ocean, None)  # no seabed plane: it showed as a dark slab in the bay
    ok = B.create_landscape(os.path.join(ISL, "height_final.r16"), 4081, 200.0, 500.0, land_mat)
    log(f"landscape ok={ok}")
    n = B.spawn_instances(os.path.join(ISL, "placements.csv"), [MESH, ROADS])
    n2 = B.spawn_instances(os.path.join(ISL, "road_placements.csv"), [ROADS, MESH])
    log(f"instances {n} + road tiles {n2}")
    B.setup_gameplay(unreal.Vector(-60000, 120000, 30000), unreal.Rotator(0, -10, -40))
    les.save_current_level()
    log("level saved " + MAP)


def main():
    try:
        only = os.environ.get("ISLAND_STEPS", "tex,mat,mesh,level").split(",")
        if "tex" in only:
            textures()
        land = materials() if "mat" in only else EAL.load_asset(f"{MAT}/M_IslandLandscape")
        if "mesh" in only:
            meshes()
        if "level" in only:
            level(land)
        log("DONE")
    except Exception:
        log("FAILED\n" + traceback.format_exc())
    finally:
        if os.environ.get("ISLAND_NOQUIT") != "1":
            unreal.SystemLibrary.quit_editor()


main()
