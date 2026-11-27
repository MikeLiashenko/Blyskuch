"""Builds /Game/Maps/World (64 x 64 km, World Partition) inside the Unreal Editor.

  UnrealEditor.exe Blyskuch.uproject -ExecutePythonScript="<abs>/Tools/world/ue_world_build.py"
Env WORLD_STEPS = comma list of tex,mat,level (default all); WORLD_NOQUIT=1 keeps the editor open.
Log lines are prefixed with "WORLD:".
"""
import json
import os
import traceback

import sys

import unreal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "Tools", "weather"))
from wet import add_wet  # noqa: E402
WD = os.path.join(ROOT, "RawAssets", "World")
PH = os.path.join(ROOT, "RawAssets", "PolyHaven", "textures")
TEX = "/Game/World/Textures"
GROUND = "/Game/World/Ground"
MAT = "/Game/World/Materials"
MAP = "/Game/Maps/World"

AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
B = unreal.BlyskuchIslandBuilder

# ground layer sets: short id -> (poly haven name, tile size m)
GROUND_SETS = [
    ("GR", "forrest_ground_01", 4.0),
    ("LG", "leafy_grass", 3.2),
    ("AM", "rocky_terrain_02", 46.0),
    ("DG", "grass_ground", 4.5),
    ("FL", "forest_leaves_02", 4.0),
    ("MF", "mud_forest", 4.0),
    ("RK", "mossy_rock", 8.0),
    ("SC", "rocks_ground_02", 5.0),
    ("AR", "aerial_rocks_02", 70.0),
    ("SN", "snow_02", 7.0),
    ("SD", "coast_sand_01", 6.0),
    ("WS", "damp_beach_sand_02", 5.0),
    ("FS", "farm_soil", 5.0),
    ("GV", "gravel_ground_01", 5.0),
    ("WG", "withered_grass", 4.0),
]


def log(msg):
    unreal.log("WORLD: " + str(msg))


# =============================================================================================== textures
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


def set_tex(path, srgb, comp, group, clamp=False, ui=False):
    t = EAL.load_asset(path)
    if t is None:
        raise RuntimeError("texture import failed " + path)
    t.set_editor_property("srgb", srgb)
    t.set_editor_property("compression_settings", comp)
    t.set_editor_property("lod_group", group)
    if clamp:
        t.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
        t.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
    if ui:
        t.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
        t.set_editor_property("never_stream", True)
    EAL.save_asset(path, only_if_is_dirty=False)


def textures():
    TC = unreal.TextureCompressionSettings
    TG = unreal.TextureGroup
    spec = [("T_WorldSplatA.png", "T_WorldSplatA"), ("T_WorldSplatB.png", "T_WorldSplatB"), ("T_WorldMap.png", "T_WorldMap")]
    import_files([os.path.join(WD, s[0]) for s in spec], TEX, [s[1] for s in spec])
    set_tex(f"{TEX}/T_WorldSplatA", False, TC.TC_DEFAULT, TG.TEXTUREGROUP_WORLD, clamp=True)
    set_tex(f"{TEX}/T_WorldSplatB", False, TC.TC_DEFAULT, TG.TEXTUREGROUP_WORLD, clamp=True)
    set_tex(f"{TEX}/T_WorldMap", True, TC.TC_DEFAULT, TG.TEXTUREGROUP_UI, clamp=True, ui=True)
    for sid, name, _ in GROUND_SETS:
        d = os.path.join(PH, name)
        files = [os.path.join(d, f"{name}_{k}_2k.jpg") for k in ("diff", "nor_dx", "arm")]
        names = [f"T_{name}_D", f"T_{name}_N", f"T_{name}_ARM"]
        import_files(files, f"{GROUND}/{name}", names)
        set_tex(f"{GROUND}/{name}/T_{name}_D", True, TC.TC_DEFAULT, TG.TEXTUREGROUP_WORLD)
        set_tex(f"{GROUND}/{name}/T_{name}_N", False, TC.TC_NORMALMAP, TG.TEXTUREGROUP_WORLD_NORMAL_MAP)
        set_tex(f"{GROUND}/{name}/T_{name}_ARM", False, TC.TC_MASKS, TG.TEXTUREGROUP_WORLD)
    log("textures imported")


# =============================================================================================== materials
def expr(m, cls, x, y, **props):
    e = MEL.create_material_expression(m, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def link(a, a_out, b, b_in):
    if not MEL.connect_material_expressions(a, a_out, b, b_in):
        raise RuntimeError(f"connect failed {a.get_name()}:{a_out} -> {b.get_name()}:{b_in}")


def flood_textures():
    """splat maps and T_WorldFlood (flood readiness / flow / road-edge distance), uncompressed so the road edges stay sharp"""
    TC = unreal.TextureCompressionSettings
    TG = unreal.TextureGroup
    spec = [("T_WorldSplatA.png", "T_WorldSplatA"), ("T_WorldSplatB.png", "T_WorldSplatB"), ("T_WorldFlood.png", "T_WorldFlood")]
    import_files([os.path.join(WD, s_[0]) for s_ in spec], TEX, [s_[1] for s_ in spec])
    set_tex(f"{TEX}/T_WorldSplatA", False, TC.TC_DEFAULT, TG.TEXTUREGROUP_WORLD, clamp=True)
    set_tex(f"{TEX}/T_WorldSplatB", False, TC.TC_DEFAULT, TG.TEXTUREGROUP_WORLD, clamp=True)
    set_tex(f"{TEX}/T_WorldFlood", False, TC.TC_VECTOR_DISPLACEMENTMAP, TG.TEXTUREGROUP_WORLD, clamp=True)
    log("splats + flood texture imported")


# =============================================================================================== grass
GRASS = "/Game/World/Grass"
# grass type -> [(mesh, density per 100 m2, start cull m, end cull m, scale min, max)]
GRASS_TYPES = {
    "Meadow": [("SM_WGrass_Meadow_A", 110.0, 30, 55, 0.8, 1.3), ("SM_WGrass_Meadow_B", 70.0, 30, 55, 0.8, 1.25)],
    "Verge": [("SM_WGrass_Verge", 90.0, 70, 110, 0.85, 1.35), ("SM_WGrass_Meadow_B", 60.0, 40, 60, 0.9, 1.3)],
    "Dry": [("SM_WGrass_Dry", 110.0, 40, 70, 0.8, 1.3), ("SM_WGrass_Meadow_B", 30.0, 30, 50, 0.8, 1.2)],
    "Dune": [("SM_WGrass_Dune", 45.0, 90, 140, 0.8, 1.5)],
    "Flowers": [("SM_WGrass_Flowers", 45.0, 30, 50, 0.8, 1.25)],
}

GRASS_BC_HLSL = r"""
float2 p = WP.xy * 0.01;
float n = Texture2DSample(NZ, NZSampler, p / 97.0).r;
float n2 = Texture2DSample(NZ, NZSampler, p / 13.0).g;
float3 c = VC * lerp(0.82, 1.15, PR);
c *= lerp(float3(0.92, 1.03, 0.82), float3(1.14, 1.0, 0.78), n) * lerp(0.9, 1.1, n2);
// self shadowing inside the tuft: dark at the root
c *= lerp(0.45, 1.0, saturate(VA * 1.5));
SS = c * float3(1.05, 1.25, 0.45) * (0.4 + 0.6 * VA);
return c;
"""

GRASS_WPO_HLSL = r"""
float2 d = normalize(float2(GX, GY) + float2(1e-4, 0.0));
float2 e = float2(-d.y, d.x);
float2 p = WP.xy * 0.01;
float U = WS;
// gust bands travelling with the wind over the field
float gust = (0.5 + 0.5 * sin(dot(p, d) * 0.21 - Tm * (1.3 + U * 0.13))) * (0.6 + 0.4 * sin(dot(p, e) * 0.09 + Tm * 0.37));
float bendM = min((0.025 + 0.011 * U + 0.0011 * U * U) * (0.55 + 0.9 * gust), 0.5);
float flut = sin(Tm * (4.5 + U * 0.35) + PR * 31.0 + dot(p, float2(1.3, 0.7))) * (0.01 + 0.004 * U);
float2 off = (d * bendM + e * flut) * VA * VA;
return float3(off, -0.55 * length(off) * VA) * 100.0;
"""


def grass_material():
    name = "M_WorldGrass"
    path = f"{MAT}/{name}"
    m = fresh_material(name)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    m.set_editor_property("two_sided", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    mpc = ocean_mpc()
    vc = expr(m, unreal.MaterialExpressionVertexColor, -1000, 0)
    wp = expr(m, unreal.MaterialExpressionWorldPosition, -1000, 100)
    wp.set_editor_property("world_position_shader_offset", unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS)
    pr = expr(m, unreal.MaterialExpressionPerInstanceRandom, -1000, 200)
    tm = expr(m, unreal.MaterialExpressionTime, -1000, 300)
    nz = expr(m, unreal.MaterialExpressionTextureObject, -1000, 400, texture=EAL.load_asset("/Game/Island/Textures/T_DetailNoise"))
    col = {}
    for i, (n, pn) in enumerate((("WS", "WindSpeed"), ("GX", "GustX"), ("GY", "GustY"))):
        col[n] = expr(m, unreal.MaterialExpressionCollectionParameter, -1000, 500 + i * 80, collection=mpc, parameter_name=pn)

    def custom(code, ins, out_type, outs=(), y=0):
        c = expr(m, unreal.MaterialExpressionCustom, -500, y, code=code, output_type=out_type, description="Grass")
        lst = []
        for n in ins:
            ci = unreal.CustomInput()
            ci.set_editor_property("input_name", n)
            lst.append(ci)
        c.set_editor_property("inputs", lst)
        ol = []
        for n, t in outs:
            co = unreal.CustomOutput()
            co.set_editor_property("output_name", n)
            co.set_editor_property("output_type", t)
            ol.append(co)
        c.set_editor_property("additional_outputs", ol)
        return c

    F3 = unreal.CustomMaterialOutputType.CMOT_FLOAT3
    bc = custom(GRASS_BC_HLSL, ["VC", "VA", "WP", "PR", "NZ"], F3, [("SS", F3)], 0)
    link(vc, "", bc, "VC")
    link(vc, "A", bc, "VA")
    link(wp, "", bc, "WP")
    link(pr, "", bc, "PR")
    link(nz, "", bc, "NZ")
    wpo = custom(GRASS_WPO_HLSL, ["VA", "WP", "PR", "Tm", "WS", "GX", "GY"], F3, (), 400)
    link(vc, "A", wpo, "VA")
    link(wp, "", wpo, "WP")
    link(pr, "", wpo, "PR")
    link(tm, "", wpo, "Tm")
    for n in ("WS", "GX", "GY"):
        link(col[n], "", wpo, n)
    to_prop(bc, "", unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(bc, "SS", unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    to_prop(wpo, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    to_prop(expr(m, unreal.MaterialExpressionConstant, -300, 200, r=0.62), "", unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(expr(m, unreal.MaterialExpressionConstant, -300, 260, r=0.3), "", unreal.MaterialProperty.MP_SPECULAR)
    MEL.recompile_material(m)
    EAL.save_asset(path, only_if_is_dirty=False)
    return m


def grass():
    mat = grass_material()
    opts = fbx_options()
    sm = opts.get_editor_property("static_mesh_import_data")
    sm.set_editor_property("build_nanite", False)
    sm.set_editor_property("vertex_color_import_option", unreal.VertexColorImportOption.REPLACE)
    sm.set_editor_property("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)
    meshes = sorted({v[0] for vs in GRASS_TYPES.values() for v in vs})
    tasks = []
    for n in meshes:
        t = unreal.AssetImportTask()
        t.filename = os.path.join(WD, "Grass", n + ".fbx")
        t.destination_path = GRASS
        t.destination_name = n
        t.automated = True
        t.replace_existing = True
        t.save = False
        t.options = opts
        tasks.append(t)
    AT.import_asset_tasks(tasks)
    sms = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    for n in meshes:
        mesh = EAL.load_asset(f"{GRASS}/{n}")
        if mesh is None:
            raise RuntimeError("grass mesh import failed " + n)
        mesh.set_material(0, mat)
        try:
            ro = unreal.StaticMeshReductionOptions()
            ro.set_editor_property("auto_compute_lod_screen_size", False)
            rs = []
            for pct, scr in ((1.0, 1.0), (0.5, 0.12), (0.22, 0.05)):
                r = unreal.StaticMeshReductionSettings()
                r.set_editor_property("percent_triangles", pct)
                r.set_editor_property("screen_size", scr)
                rs.append(r)
            ro.set_editor_property("reduction_settings", rs)
            sms.set_lods(mesh, ro)
        except Exception as ex:   # LODs are an optimisation only
            log("grass LODs skipped: " + str(ex))
        EAL.save_asset(f"{GRASS}/{n}", only_if_is_dirty=False)
    for tname, vs in GRASS_TYPES.items():
        path = f"{GRASS}/LGT_{tname}"
        gt = EAL.load_asset(path) if EAL.does_asset_exist(path) else None
        if gt is None:
            fac = unreal.LandscapeGrassTypeFactory() if hasattr(unreal, "LandscapeGrassTypeFactory") else None
            gt = AT.create_asset(f"LGT_{tname}", GRASS, unreal.LandscapeGrassType, fac)
        vars_ = []
        for mn, dens, c0, c1, s0, s1 in vs:
            g = unreal.GrassVariety()
            g.set_editor_property("grass_mesh", EAL.load_asset(f"{GRASS}/{mn}"))
            pf = unreal.PerPlatformFloat()
            pf.set_editor_property("default", dens)
            g.set_editor_property("grass_density", pf)
            for k, v in (("start_cull_distance", c0), ("end_cull_distance", c1)):
                pi = unreal.PerPlatformInt()
                pi.set_editor_property("default", int(v * 100))
                g.set_editor_property(k, pi)
            g.set_editor_property("use_grid", False)
            g.set_editor_property("scaling", unreal.GrassScaling.UNIFORM)
            g.set_editor_property("scale_x", unreal.FloatInterval(s0, s1))
            g.set_editor_property("random_rotation", True)
            g.set_editor_property("align_to_surface", True)
            g.set_editor_property("cast_dynamic_shadow", False)
            g.set_editor_property("receives_decals", False)
            vars_.append(g)
        gt.set_editor_property("grass_varieties", vars_)
        EAL.save_asset(path, only_if_is_dirty=False)
    log("grass types " + ", ".join(GRASS_TYPES))


GRASSW_HLSL = r"""
float3 N = normalize(NWS);
float2 m = WP.xy * 0.01;
float hgt = WP.z * 0.01;
float2 suv = (m + 32000.0) / 64000.0;
float4 sa = Texture2DSampleLevel(SA, SASampler, suv, 0);
float4 sb = Texture2DSampleLevel(SB, SBSampler, suv, 0);
float4 ft = Texture2DSampleLevel(FT, FTSampler, suv, 0);
float n1 = Texture2DSampleLevel(NZ, NZSampler, m / 230.0, 0).r;
float n2 = Texture2DSampleLevel(NZ, NZSampler, m / 37.0, 0).r;
float n3 = Texture2DSampleLevel(NZ, NZSampler, m / 11.0, 0).g;
float roadE = ft.b * 80.0 - 10.0;                 // m from the nearest road edge
float offroad = smoothstep(3.0, 5.0, roadE);
float slope = 1.0 - saturate(N.z);
float open = (1.0 - smoothstep(0.24, 0.36, slope)) * smoothstep(0.7, 1.4, hgt) * smoothstep(1950.0, 1750.0, hgt);
open *= 1.0 - saturate(sa.b * 2.5);                // towns: lawns are mowed, lots are built on
float beach = saturate(sb.r * 1.3);
float dry = saturate(sa.a * 0.8 + (n1 - 0.55) * 0.9) * (1.0 - sa.r);
float land = open * (1.0 - beach) * (1.0 - sa.r * 0.75) * (1.0 - sa.g * 0.8) * offroad;
float patchy = lerp(0.45, 1.0, smoothstep(0.25, 0.7, n2));
Dry = land * dry * patchy;
Verge = open * (1.0 - beach) * offroad * (1.0 - smoothstep(7.0, 15.0, roadE)) * lerp(0.6, 1.0, n3);
Dune = open * beach * smoothstep(1.6, 2.8, hgt) * smoothstep(0.42, 0.62, n2 * 0.6 + n3 * 0.4) * offroad;
Flowers = land * (1.0 - dry) * smoothstep(0.55, 0.75, n2) * smoothstep(0.3, 0.6, n3);
return land * (1.0 - dry) * patchy;
"""


def add_grass_output(m, c_x=-400, c_y=900):
    """landscape grass: weights from the splats / road distance, one output per grass type"""
    if not EAL.does_asset_exist(f"{GRASS}/LGT_Meadow"):
        log("no grass types yet (WORLD_STEPS=grass): landscape without grass")
        return
    c = expr(m, unreal.MaterialExpressionCustom, c_x, c_y, code=GRASSW_HLSL,
             output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT1, description="GrassWeights")
    ins = []
    for n in ("WP", "NWS", "SA", "SB", "FT", "NZ"):
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", n)
        ins.append(ci)
    c.set_editor_property("inputs", ins)
    outs = []
    for n in ("Dry", "Verge", "Dune", "Flowers"):
        co = unreal.CustomOutput()
        co.set_editor_property("output_name", n)
        co.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
        outs.append(co)
    c.set_editor_property("additional_outputs", outs)
    link(expr(m, unreal.MaterialExpressionWorldPosition, c_x - 400, c_y), "", c, "WP")
    link(expr(m, unreal.MaterialExpressionVertexNormalWS, c_x - 400, c_y + 60), "", c, "NWS")
    for i, (n, pth) in enumerate((("SA", f"{TEX}/T_WorldSplatA"), ("SB", f"{TEX}/T_WorldSplatB"), ("FT", f"{TEX}/T_WorldFlood"),
                                  ("NZ", "/Game/Island/Textures/T_DetailNoise"))):
        link(expr(m, unreal.MaterialExpressionTextureObject, c_x - 400, c_y + 120 + i * 60, texture=EAL.load_asset(pth)), "", c, n)
    go = expr(m, unreal.MaterialExpressionLandscapeGrassOutput, c_x + 400, c_y)
    gis = []
    for tname in GRASS_TYPES:
        gi = unreal.GrassInput()
        gi.set_editor_property("name", tname)
        gi.set_editor_property("grass_type", EAL.load_asset(f"{GRASS}/LGT_{tname}"))
        gis.append(gi)
    go.set_editor_property("grass_types", gis)
    for tname in GRASS_TYPES:
        link(c, "" if tname == "Meadow" else tname, go, tname)
    log("landscape grass output")



def to_prop(e, out, prop):
    if not MEL.connect_material_property(e, out, prop):
        raise RuntimeError(f"property connect failed {e.get_name()}:{out} -> {prop}")


LANDSCAPE_HLSL = r"""
#define BLY_SS View.MaterialTextureBilinearWrapedSampler
#define SMP(T, uv, s) Texture2DSampleGrad(T, GetMaterialSharedSampler(T##Sampler, BLY_SS), uv, dX / (s), dY / (s))
#define LAYER(P, s) { float2 uv_ = m / (s); \
    lc = SMP(P##D, uv_, s).rgb; \
    float2 nn_ = SMP(P##N, uv_, s).rg * 2.0 - 1.0; ln = float3(nn_, sqrt(saturate(1.0 - dot(nn_, nn_)))); \
    float3 a_ = SMP(P##M, uv_, s).rgb; lr = a_.g; lo = a_.r; }
#define MIXL(w) { float w_ = saturate(w); col = lerp(col, lc, w_); nrm = lerp(nrm, ln, w_); rgh = lerp(rgh, lr, w_); ao = lerp(ao, lo, w_); }

float3 N = normalize(NWS);
float2 m = WP.xy * 0.01;
float hgt = WP.z * 0.01;
float2 dX = ddx(m);
float2 dY = ddy(m);
float2 suv = (m + 32000.0) / 64000.0;
float4 sa = Texture2DSample(SA, SASampler, suv);
float4 sb = Texture2DSample(SB, SBSampler, suv);
float n1 = SMP(NZ, m / 230.0, 230.0).r;
float n2 = SMP(NZ, m / 41.0, 41.0).r;
float n3 = SMP(NZ, m / 7.7, 7.7).r;
float slope = 1.0 - saturate(N.z);
float far = saturate((Dist - 6000.0) / 30000.0);
float3 lc, ln; float lr, lo;

// ---- meadow grass: two scans mixed by noise, aerial scan in the distance
LAYER(GR, 4.0)
float3 col = lc; float3 nrm = ln; float rgh = lr; float ao = lo;
LAYER(LG, 3.2) MIXL(smoothstep(0.35, 0.75, n2) * 0.7)
col *= lerp(float3(0.92, 1.0, 0.86), float3(1.05, 1.0, 0.92), n1);
if (far > 0.01) { LAYER(GR, 19.0) lc *= float3(0.95, 1.0, 0.9); MIXL(far * 0.55) }
// dry grass (south, patches)
float dryw = saturate(sa.a * 0.8 + (n1 - 0.55) * 0.9) * (1.0 - sa.r) * (1.0 - saturate(sa.b * 2.0));
if (dryw > 0.01) { LAYER(DG, 4.5) MIXL(dryw) }
// alpine meadow: yellowed grass mixed with scree
float alp = sb.a;
if (alp > 0.01) { col = lerp(col, col * float3(1.12, 1.0, 0.72), alp * 0.6); LAYER(SC, 5.0) MIXL(alp * smoothstep(0.4, 0.8, n2) * 0.8) }
// forest floor
float fw = sa.r;
if (fw > 0.01) { LAYER(FL, 4.0) MIXL(fw) LAYER(MF, 4.0) MIXL(fw * smoothstep(0.45, 0.8, n3) * 0.6) }
// distant forest canopy (seen from far away the forest reads as dark green crowns)
float canopy = smoothstep(0.3, 0.65, fw) * saturate((Dist - 30000.0) / 120000.0);
if (canopy > 0.01) {
    float cn = SMP(NZ, m / 61.0, 61.0).r;
    float3 cc = lerp(float3(0.030, 0.052, 0.026), float3(0.075, 0.100, 0.042), cn) * lerp(0.8, 1.2, n2);
    col = lerp(col, cc, canopy * 0.92); nrm = lerp(nrm, float3(0, 0, 1), canopy * 0.4); rgh = lerp(rgh, 0.9, canopy); ao = lerp(ao, 0.7, canopy);
}
// farmland: field type from the field id
float farm = sa.g;
if (farm > 0.01) {
    float fid = sb.g;
    if (fid < 0.3) { LAYER(FS, 5.0) lc *= float3(1.02, 0.9, 0.76); }
    else if (fid < 0.62) { LAYER(GR, 4.0) lc *= float3(0.78, 1.12, 0.62); }
    else if (fid < 0.85) { LAYER(WG, 4.0) lc *= float3(1.15, 1.0, 0.62); }
    else { LAYER(DG, 4.5) }
    float rows = 0.5 + 0.5 * sin(dot(m, float2(0.990, 0.139)) * 6.2832 / 0.75);
    lc *= lerp(1.0, lerp(0.85, 1.05, rows), saturate(1.0 - far * 2.0) * step(0.3, fid));
    MIXL(farm)
}
// urban ground: mowed lawns in yards, parks and verges, worn bald patches here and there
if (sa.b > 0.01) {
    float u = saturate(sa.b * 1.6);
    LAYER(LG, 2.4) lc *= lerp(float3(0.80, 1.04, 0.66), float3(0.92, 1.08, 0.72), n2); MIXL(u * 0.9)
    LAYER(GR, 3.0) lc *= float3(0.86, 1.06, 0.72); MIXL(u * smoothstep(0.3, 0.7, n3) * 0.45)
    LAYER(GV, 5.0) MIXL(u * smoothstep(0.66, 0.86, n2 * 0.7 + n3 * 0.3) * 0.7)
}
// high altitude scree
float scree = smoothstep(1450.0, 1850.0, hgt + (n1 - 0.5) * 300.0) * smoothstep(0.06, 0.18, slope + (n2 - 0.5) * 0.1);
if (scree > 0.01) { LAYER(SC, 5.0) MIXL(scree) }
// wet river banks
if (sb.b > 0.01) { LAYER(MF, 4.0) MIXL(sb.b * 0.7) }
// beach / sea floor
float beach = saturate(sb.r * 1.4 + smoothstep(2.2, 0.8, hgt));
if (beach > 0.01) {
    // dry sand: sun-bleached, warm, with wind ripples running across the beach
    LAYER(SD, 6.0) lc *= lerp(float3(1.10, 1.04, 0.92), float3(1.22, 1.13, 0.97), n2) * lerp(0.94, 1.04, n3);
    float2 rd = float2(0.81, 0.59);
    float rph = (dot(m, rd) / 0.6 + (n3 - 0.5) * 2.5 + n2 * 6.0) * 6.2832;
    float near_ = 1.0 - saturate(Dist / 6000.0);
    ln = normalize(ln + float3(rd * cos(rph) * 0.3 * near_ * smoothstep(1.2, 2.2, hgt), 0.0));
    lc *= 1.0 + sin(rph) * 0.035 * near_;
    MIXL(beach)
    // strand line of dried seaweed and shell grit where the high tide stops
    float sl = hgt - 1.25 - (n2 - 0.5) * 0.5;
    float strand = exp(-sl * sl / 0.006) * smoothstep(0.35, 0.65, n3) * beach;
    col = lerp(col, col * float3(0.48, 0.44, 0.37), strand * 0.75);
    // wet sand below: darker, smooth and glossy (it mirrors the sky), with a sharp but wavy wet line
    float wl = 0.95 + (n2 - 0.5) * 0.45 + (n3 - 0.5) * 0.15;
    float wet = smoothstep(wl, wl - 0.25, hgt) * beach;
    if (wet > 0.01) { LAYER(WS, 5.0) lc *= float3(0.74, 0.72, 0.68); lr = lr * 0.3 + 0.03; ln = normalize(lerp(ln, float3(0, 0, 1), 0.7)); MIXL(wet) }
}
// rock on steep slopes
float rock = smoothstep(0.19, 0.33, slope + (n2 - 0.5) * 0.14);
if (rock > 0.01) {
    LAYER(RK, 8.0) lc *= float3(0.86, 0.88, 0.9);
    if (far > 0.01) { float3 c0 = lc; float3 n0 = ln; float r0 = lr; float o0 = lo; LAYER(AR, 70.0) lc = lerp(c0, lc * float3(0.9, 0.92, 0.98), far * 0.45); ln = lerp(n0, ln, far * 0.45); lr = lerp(r0, lr, far * 0.45); lo = lerp(o0, lo, far * 0.45); }
    MIXL(rock)
}
// snow above the snow line on gentler slopes
float snowL = 2150.0 + (n1 - 0.5) * 320.0;
float snow = smoothstep(snowL, snowL + 200.0, hgt) * (1.0 - smoothstep(0.30, 0.46, slope + (n3 - 0.5) * 0.12));
if (snow > 0.01) { LAYER(SN, 7.0) MIXL(snow) }
// macro variation and distance normal fade
col *= lerp(0.88, 1.08, n1) * lerp(0.94, 1.04, n2);
nrm = normalize(lerp(nrm, float3(0, 0, 1), far * 0.5));
Nrm = nrm;
Rgh = saturate(rgh);
AO = saturate(lerp(1.0, ao, 0.8));
return col;
#undef LAYER
#undef MIXL
#undef SMP
#undef BLY_SS
"""


def m_landscape():
    name = "M_World_Landscape"
    path = f"{MAT}/{name}"
    m = fresh_material(name)   # keep the asset: the landscape references it
    c = expr(m, unreal.MaterialExpressionCustom, -400, 0, code=LANDSCAPE_HLSL,
             output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, description="WorldLandscape")
    names = ["WP", "NWS", "Dist", "SA", "SB", "NZ"]
    for sid, _, _ in GROUND_SETS:
        names += [sid + "D", sid + "N", sid + "M"]
    ins = []
    for n in names:
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", n)
        ins.append(ci)
    c.set_editor_property("inputs", ins)
    outs = []
    for n, t in (("Nrm", unreal.CustomMaterialOutputType.CMOT_FLOAT3), ("Rgh", unreal.CustomMaterialOutputType.CMOT_FLOAT1),
                 ("AO", unreal.CustomMaterialOutputType.CMOT_FLOAT1)):
        co = unreal.CustomOutput()
        co.set_editor_property("output_name", n)
        co.set_editor_property("output_type", t)
        outs.append(co)
    c.set_editor_property("additional_outputs", outs)

    wp = expr(m, unreal.MaterialExpressionWorldPosition, -1200, -400)
    link(wp, "", c, "WP")
    nws = expr(m, unreal.MaterialExpressionVertexNormalWS, -1200, -320)
    link(nws, "", c, "NWS")
    dist = expr(m, unreal.MaterialExpressionPixelDepth, -1200, -240)
    link(dist, "", c, "Dist")
    y = -160

    def tobj(path, input_name):
        nonlocal y
        t = expr(m, unreal.MaterialExpressionTextureObject, -1200, y, texture=EAL.load_asset(path))
        y += 60
        link(t, "", c, input_name)
        return t

    t = tobj(f"{TEX}/T_WorldSplatA", "SA")
    t = tobj(f"{TEX}/T_WorldSplatB", "SB")
    nz = tobj("/Game/Island/Textures/T_DetailNoise", "NZ")
    for sid, name, _ in GROUND_SETS:
        tobj(f"{GROUND}/{name}/T_{name}_D", sid + "D")
        tn = tobj(f"{GROUND}/{name}/T_{name}_N", sid + "N")
        tn.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        tm = tobj(f"{GROUND}/{name}/T_{name}_ARM", sid + "M")
        tm.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    w = add_wet(m, expr, link, (c, ""), (c, "Rgh"), (c, "Nrm"), por=1.0, pud=0.55, gls=0.3)
    to_prop(w, "", unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(w, "WN", unreal.MaterialProperty.MP_NORMAL)
    to_prop(w, "WR", unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(c, "AO", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    spec = expr(m, unreal.MaterialExpressionConstant, -400, 300, r=0.35)
    to_prop(spec, "", unreal.MaterialProperty.MP_SPECULAR)
    add_grass_output(m)
    MEL.recompile_material(m)
    EAL.save_asset(path, only_if_is_dirty=False)
    log("landscape material compiled")
    return m


# =============================================================================================== level
def level(land_mat, ocean=None):
    info = json.load(open(os.path.join(WD, "world_info.json")))
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if EAL.does_asset_exist(MAP):
        EAL.delete_asset(MAP)
    if not les.new_level(MAP, True):
        raise RuntimeError("new_level failed")
    world = unreal.EditorLevelLibrary.get_editor_world()
    log("partitioned world: " + str(world.get_world_partition() is not None if hasattr(world, "get_world_partition") else "?"))
    ocean = ocean or EAL.load_asset("/Game/Island/Materials/MI_Ocean")
    B.setup_environment(ocean, None)
    fix_ocean_tiles()
    tune_lighting()
    log("environment")
    ok = B.create_landscape(os.path.join(WD, "height.r16"), info["size"], info["spacing_m"] * 100.0, info["zscale_cm"],
                            land_mat, info["sections_per_component"], 2, True)
    if not ok:
        raise RuntimeError("landscape failed")
    log("landscape")
    B.setup_gameplay(unreal.Vector(-1100000.0, -300000.0, 250000.0), unreal.Rotator(0.0, -12.0, 40.0))
    unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    log("level saved")


# =============================================================================================== surfaces
SURF = "/Game/World/Surfaces"
# MI name -> (poly haven set, tile m, tint, variation, roughness mult)
SURFACE_MIS = [
    ("MI_Road_Hwy", "asphalt_02", 4.0, (0.9, 0.9, 0.93), 0.16, 1.0),
    ("MI_Road_City", "worn_asphalt", 3.5, (1.0, 1.0, 1.0), 0.2, 1.0),
    ("MI_Road_Rural", "road_damaged_clean", 4.0, (1.0, 1.0, 1.0), 0.2, 1.0),
    ("MI_Road_Patch", "asphalt_04", 4.0, (0.95, 0.95, 0.97), 0.15, 1.0),
    ("MI_Line_White", "worn_asphalt", 3.5, (6.5, 6.5, 6.2), 0.22, 0.85),
    ("MI_Line_Yellow", "worn_asphalt", 3.5, (6.8, 4.4, 0.7), 0.22, 0.85),
    ("MI_Sidewalk", "concrete_pavers_02", 2.4, (1.0, 1.0, 1.0), 0.14, 1.0),
    ("MI_Curb", "concrete_wall_004", 2.0, (1.05, 1.05, 1.05), 0.1, 1.0),
    ("MI_Concrete_Bridge", "brushed_concrete", 4.0, (0.95, 0.95, 0.95), 0.18, 1.0),
    ("MI_Barrier", "brushed_concrete", 2.0, (1.08, 1.08, 1.06), 0.1, 1.0),
    ("MI_Shoulder", "gravel_ground_01", 3.0, (1.0, 1.0, 1.0), 0.2, 1.0),
    ("MI_Tunnel_Dark", "brushed_concrete", 4.0, (0.012, 0.012, 0.012), 0.0, 1.0),
]

SURFACE_HLSL = r"""
float n = Texture2DSample(NZ, NZSampler, WP.xy * 0.00027).r;
float n2 = Texture2DSample(NZ, NZSampler, WP.xy * 0.0013).g;
Rgh = saturate(A.g * RM + (n2 - 0.5) * 0.12);
AO = A.r;
float v = lerp(1.0 - Var, 1.0 + Var, saturate(n * 0.7 + n2 * 0.3));
return saturate(D * Tint * v);
"""


def import_texture_set(name, dest_root):
    TC = unreal.TextureCompressionSettings
    TG = unreal.TextureGroup
    d = os.path.join(PH, name)
    base = f"{dest_root}/{name}"
    if EAL.does_asset_exist(f"{base}/T_{name}_D"):
        return base
    files = [os.path.join(d, f"{name}_{k}_2k.jpg") for k in ("diff", "nor_dx", "arm")]
    import_files(files, base, [f"T_{name}_D", f"T_{name}_N", f"T_{name}_ARM"])
    set_tex(f"{base}/T_{name}_D", True, TC.TC_DEFAULT, TG.TEXTUREGROUP_WORLD)
    set_tex(f"{base}/T_{name}_N", False, TC.TC_NORMALMAP, TG.TEXTUREGROUP_WORLD_NORMAL_MAP)
    set_tex(f"{base}/T_{name}_ARM", False, TC.TC_MASKS, TG.TEXTUREGROUP_WORLD)
    return base


def fresh_material(name):
    """reuse the asset (keeps references from instances / meshes valid) but clear its graph."""
    path = f"{MAT}/{name}"
    if EAL.does_asset_exist(path):
        m = EAL.load_asset(path)
        MEL.delete_all_material_expressions(m)
        # custom-output nodes (Single Layer Water output) survive delete_all: remove them explicitly
        for e in list(MEL.get_material_expressions(m)):
            MEL.delete_material_expression(m, e)
        log(f"{name}: {MEL.get_num_material_expressions(m)} nodes left after clear")
        return m
    return AT.create_asset(name, MAT, unreal.Material, unreal.MaterialFactoryNew())


def m_world_surface():
    name = "M_WorldSurface"
    path = f"{MAT}/{name}"
    m = fresh_material(name)
    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1500, 0)
    sc = expr(m, unreal.MaterialExpressionScalarParameter, -1500, 120, parameter_name="UVScale", default_value=0.25)
    mul = expr(m, unreal.MaterialExpressionMultiply, -1300, 0)
    link(uv, "", mul, "A")
    link(sc, "", mul, "B")
    ST = unreal.MaterialSamplerType
    tex = {}
    dflt = f"{SURF}/worn_asphalt/T_worn_asphalt"
    for i, (pn, st, t) in enumerate((("Diffuse", ST.SAMPLERTYPE_COLOR, dflt + "_D"),
                                      ("Normal", ST.SAMPLERTYPE_NORMAL, dflt + "_N"),
                                      ("ARM", ST.SAMPLERTYPE_MASKS, dflt + "_ARM"))):
        e = expr(m, unreal.MaterialExpressionTextureSampleParameter2D, -1050, -300 + i * 260, parameter_name=pn,
                 texture=EAL.load_asset(t), sampler_type=st)
        link(mul, "", e, "UVs")
        tex[pn] = e
    c = expr(m, unreal.MaterialExpressionCustom, -500, -200, code=SURFACE_HLSL,
             output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, description="WorldSurface")
    ins = []
    for n in ("D", "A", "WP", "NZ", "Tint", "Var", "RM"):
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", n)
        ins.append(ci)
    c.set_editor_property("inputs", ins)
    outs = []
    for n in ("Rgh", "AO"):
        co = unreal.CustomOutput()
        co.set_editor_property("output_name", n)
        co.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
        outs.append(co)
    c.set_editor_property("additional_outputs", outs)
    link(tex["Diffuse"], "RGB", c, "D")
    link(tex["ARM"], "RGB", c, "A")
    link(expr(m, unreal.MaterialExpressionWorldPosition, -800, 200), "", c, "WP")
    link(expr(m, unreal.MaterialExpressionTextureObject, -800, 260, texture=EAL.load_asset("/Game/Island/Textures/T_DetailNoise")), "", c, "NZ")
    link(expr(m, unreal.MaterialExpressionVectorParameter, -800, 340, parameter_name="Tint",
              default_value=unreal.LinearColor(1, 1, 1, 1)), "", c, "Tint")
    link(expr(m, unreal.MaterialExpressionScalarParameter, -800, 480, parameter_name="Variation", default_value=0.15), "", c, "Var")
    link(expr(m, unreal.MaterialExpressionScalarParameter, -800, 560, parameter_name="RoughnessMul", default_value=1.0), "", c, "RM")
    w = add_wet(m, expr, link, (c, ""), (c, "Rgh"), (tex["Normal"], "RGB"), por=0.7, pud=1.0)
    to_prop(w, "", unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(w, "WR", unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(c, "AO", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    to_prop(w, "WN", unreal.MaterialProperty.MP_NORMAL)
    to_prop(expr(m, unreal.MaterialExpressionConstant, -500, 300, r=0.4), "", unreal.MaterialProperty.MP_SPECULAR)
    m.set_editor_property("used_with_nanite", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    MEL.recompile_material(m)
    EAL.save_asset(path, only_if_is_dirty=False)
    return m


# interiors: box-projected in world space so walls / floors of any size keep the real texel size
INTERIOR_MIS = [
    ("MI_Int_Plaster", "plastered_wall_02", 2.5, (1.0, 1.0, 1.0), 0.06, 1.0),
    ("MI_Int_Stucco", "white_stucco", 2.0, (1.0, 1.0, 1.0), 0.05, 1.0),
    ("MI_Int_Beige", "beige_wall_001", 2.0, (1.0, 1.0, 1.0), 0.05, 1.0),
    ("MI_Int_Terrazzo", "terrazzo_tiles", 1.6, (1.0, 1.0, 1.0), 0.05, 0.8),
    ("MI_Int_Granite", "granite_tile_03", 1.6, (1.0, 1.0, 1.0), 0.05, 0.7),
    ("MI_Int_Concrete", "brushed_concrete", 3.0, (0.85, 0.85, 0.85), 0.1, 1.0),
    ("MI_Int_Metal", "metal_plate", 1.5, (0.8, 0.8, 0.82), 0.05, 0.8),
]

BOXUV_HLSL = r"""
float3 an = abs(N);
float2 uv = an.z > 0.6 ? WP.xy : (an.x > an.y ? WP.yz : WP.xz);
return uv * 0.01 / Tile;
"""


def m_interior():
    name = "M_Interior"
    path = f"{MAT}/{name}"
    m = fresh_material(name)
    uvc = expr(m, unreal.MaterialExpressionCustom, -1500, 0, code=BOXUV_HLSL,
               output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT2, description="BoxUV")
    ins = []
    for n in ("WP", "N", "Tile"):
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", n)
        ins.append(ci)
    uvc.set_editor_property("inputs", ins)
    link(expr(m, unreal.MaterialExpressionWorldPosition, -1800, 0), "", uvc, "WP")
    link(expr(m, unreal.MaterialExpressionVertexNormalWS, -1800, 100), "", uvc, "N")
    link(expr(m, unreal.MaterialExpressionScalarParameter, -1800, 200, parameter_name="TileM", default_value=2.0), "", uvc, "Tile")
    ST = unreal.MaterialSamplerType
    tex = {}
    dflt = f"{SURF}/plastered_wall_02/T_plastered_wall_02"
    for i, (pn, st, t) in enumerate((("Diffuse", ST.SAMPLERTYPE_COLOR, dflt + "_D"),
                                      ("Normal", ST.SAMPLERTYPE_NORMAL, dflt + "_N"),
                                      ("ARM", ST.SAMPLERTYPE_MASKS, dflt + "_ARM"))):
        e = expr(m, unreal.MaterialExpressionTextureSampleParameter2D, -1050, -300 + i * 260, parameter_name=pn,
                 texture=EAL.load_asset(t), sampler_type=st)
        link(uvc, "", e, "UVs")
        tex[pn] = e
    c = expr(m, unreal.MaterialExpressionCustom, -500, -200, code=SURFACE_HLSL,
             output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, description="InteriorSurface")
    ins = []
    for n in ("D", "A", "WP", "NZ", "Tint", "Var", "RM"):
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", n)
        ins.append(ci)
    c.set_editor_property("inputs", ins)
    outs = []
    for n in ("Rgh", "AO"):
        co = unreal.CustomOutput()
        co.set_editor_property("output_name", n)
        co.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
        outs.append(co)
    c.set_editor_property("additional_outputs", outs)
    link(tex["Diffuse"], "RGB", c, "D")
    link(tex["ARM"], "RGB", c, "A")
    link(expr(m, unreal.MaterialExpressionWorldPosition, -800, 200), "", c, "WP")
    link(expr(m, unreal.MaterialExpressionTextureObject, -800, 260, texture=EAL.load_asset("/Game/Island/Textures/T_DetailNoise")), "", c, "NZ")
    link(expr(m, unreal.MaterialExpressionVectorParameter, -800, 340, parameter_name="Tint",
              default_value=unreal.LinearColor(1, 1, 1, 1)), "", c, "Tint")
    link(expr(m, unreal.MaterialExpressionScalarParameter, -800, 480, parameter_name="Variation", default_value=0.05), "", c, "Var")
    link(expr(m, unreal.MaterialExpressionScalarParameter, -800, 560, parameter_name="RoughnessMul", default_value=1.0), "", c, "RM")
    to_prop(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(c, "Rgh", unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(c, "AO", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    to_prop(tex["Normal"], "RGB", unreal.MaterialProperty.MP_NORMAL)
    to_prop(expr(m, unreal.MaterialExpressionConstant, -500, 300, r=0.5), "", unreal.MaterialProperty.MP_SPECULAR)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    MEL.recompile_material(m)
    EAL.save_asset(path, only_if_is_dirty=False)
    return m


def interior_materials():
    for _mi, ph, *_r in INTERIOR_MIS:
        import_texture_set(ph, SURF)
    base = m_interior()
    for mi_name, ph, tile, tint, var, rm in INTERIOR_MIS:
        tb = f"{SURF}/{ph}"
        path = f"{MAT}/{mi_name}"
        if EAL.does_asset_exist(path):
            EAL.delete_asset(path)
        mi = AT.create_asset(mi_name, MAT, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        MEL.set_material_instance_parent(mi, base)
        MEL.set_material_instance_texture_parameter_value(mi, "Diffuse", EAL.load_asset(f"{tb}/T_{ph}_D"))
        MEL.set_material_instance_texture_parameter_value(mi, "Normal", EAL.load_asset(f"{tb}/T_{ph}_N"))
        MEL.set_material_instance_texture_parameter_value(mi, "ARM", EAL.load_asset(f"{tb}/T_{ph}_ARM"))
        MEL.set_material_instance_scalar_parameter_value(mi, "TileM", tile)
        MEL.set_material_instance_scalar_parameter_value(mi, "Variation", var)
        MEL.set_material_instance_scalar_parameter_value(mi, "RoughnessMul", rm)
        MEL.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(tint[0], tint[1], tint[2], 1))
        EAL.save_asset(path, only_if_is_dirty=False)
    # ceiling lamp diffuser: warm emissive
    lamp = fresh_material("M_Int_Lamp")
    e = expr(lamp, unreal.MaterialExpressionConstant3Vector, -400, 0, constant=unreal.LinearColor(1.0, 0.9, 0.78, 1))
    k = expr(lamp, unreal.MaterialExpressionMultiply, -200, 0)
    link(e, "", k, "A")
    link(expr(lamp, unreal.MaterialExpressionScalarParameter, -400, 120, parameter_name="Glow", default_value=30.0), "", k, "B")
    to_prop(k, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    to_prop(expr(lamp, unreal.MaterialExpressionConstant3Vector, -400, 240, constant=unreal.LinearColor(0.9, 0.9, 0.88, 1)), "", unreal.MaterialProperty.MP_BASE_COLOR)
    lamp.set_editor_property("used_with_instanced_static_meshes", True)
    MEL.recompile_material(lamp)
    EAL.save_asset(f"{MAT}/M_Int_Lamp", only_if_is_dirty=False)
    log("interior materials")


def surfaces():
    for _mi, ph, *_r in SURFACE_MIS:
        import_texture_set(ph, SURF)
    base = m_world_surface()
    for mi_name, ph, tile, tint, var, rm in SURFACE_MIS:
        tb = import_texture_set(ph, SURF)
        path = f"{MAT}/{mi_name}"
        if EAL.does_asset_exist(path):
            EAL.delete_asset(path)
        mi = AT.create_asset(mi_name, MAT, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        MEL.set_material_instance_parent(mi, base)
        MEL.set_material_instance_texture_parameter_value(mi, "Diffuse", EAL.load_asset(f"{tb}/T_{ph}_D"))
        MEL.set_material_instance_texture_parameter_value(mi, "Normal", EAL.load_asset(f"{tb}/T_{ph}_N"))
        MEL.set_material_instance_texture_parameter_value(mi, "ARM", EAL.load_asset(f"{tb}/T_{ph}_ARM"))
        MEL.set_material_instance_scalar_parameter_value(mi, "UVScale", 1.0 / tile)
        MEL.set_material_instance_scalar_parameter_value(mi, "Variation", var)
        MEL.set_material_instance_scalar_parameter_value(mi, "RoughnessMul", rm)
        MEL.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(tint[0], tint[1], tint[2], 1))
        EAL.save_asset(path, only_if_is_dirty=False)
    log("surface materials")


# =============================================================================================== road meshes
ROADS = "/Game/World/Roads"


def fbx_options():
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
    sm.set_editor_property("auto_generate_collision", False)
    sm.set_editor_property("import_uniform_scale", 1.0)  # Blender FBX_SCALE_UNITS already carries metres -> cm
    return o


def roads():
    # ROAD_TILES=partial imports only the tiles of the last filtered blender_roads run (road_tiles_partial.txt)
    lst = "road_tiles_partial.txt" if os.environ.get("ROAD_TILES") == "partial" else "road_tiles.txt"
    names = [n.strip() for n in open(os.path.join(WD, lst)).read().split() if n.strip()]
    files = [os.path.join(WD, "Roads", n + ".fbx") for n in names]
    opts = fbx_options()
    for i in range(0, len(files), 40):
        tasks = []
        for f, n in zip(files[i:i + 40], names[i:i + 40]):
            t = unreal.AssetImportTask()
            t.filename = f
            t.destination_path = ROADS
            t.destination_name = n
            t.automated = True
            t.replace_existing = True
            t.save = False
            t.options = opts
            tasks.append(t)
        AT.import_asset_tasks(tasks)
        log(f"roads imported {min(i + 40, len(files))}/{len(files)}")
    for n in names:
        path = f"{ROADS}/{n}"
        mesh = EAL.load_asset(path)
        if mesh is None:
            log("missing " + path)
            continue
        for i, sm in enumerate(mesh.get_editor_property("static_materials")):
            base = str(sm.get_editor_property("material_slot_name")).split(".")[0]
            if EAL.does_asset_exist(f"{MAT}/{base}"):
                mesh.set_material(i, EAL.load_asset(f"{MAT}/{base}"))
            else:
                log(f"no material {base}")
        bs = mesh.get_editor_property("body_setup")
        if bs:
            bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
        EAL.save_asset(path, only_if_is_dirty=False)
    return names


# =============================================================================================== water
WATER = "/Game/World/Water"

# Gerstner waves shared by the vertex offset (near-camera grid) and the pixel normal (every ocean surface):
# 9 trains around the wind direction, a 120 m swell down to 3 m chop; WA = wave amplitude (m) from the weather (wind,
# never below a background swell), damped towards the shore (T_WaterInfo B). Near = 1 on the moving near grid
# (displaced), 0 on the flat far tiles.
# Surf: a shoreward swell rides on the distance to the shore (T_WaterInfo A): it steepens over the last ~250 m and
# breaks into white water; contact foam where the water is shallow over rocks and sand comes from the scene depth
# under the water (SD), so it hugs the real shoreline.
OCEAN_WAVES = r"""
const float WL[9] = { 120.0, 80.0, 47.0, 29.0, 18.0, 11.5, 7.3, 4.6, 3.0 };
const float WAng[9] = { 0.12, 0.0, -0.45, 0.38, -0.85, 0.22, 1.05, -0.6, 0.7 };
const float WRel[9] = { 0.36, 0.27, 0.19, 0.13, 0.09, 0.065, 0.045, 0.03, 0.02 };
const float WPh[9] = { 2.2, 0.0, 1.7, 4.1, 2.6, 5.3, 0.9, 3.7, 6.0 };
float2 wd0 = normalize(float2(WX, WY) + float2(1e-4, 0.0));
float2 wn0 = float2(-wd0.y, wd0.x);
"""

OCEAN_WPO_HLSL = r"""
float2 x = WP.xy * 0.01;
float4 wi = WI.SampleLevel(WISampler, (x + 32000.0) / 64000.0, 0);
float dc = length(x - Cam.xy * 0.01);
// waves shorten and drop as the sea floor rises: never deeper than ~1/3 of the water depth (no dry troughs)
float depthM = wi.g * 40.0;
float nearF = Near * (1.0 - smoothstep(2500.0, 5200.0, dc));
float fade = nearF * lerp(0.12, 1.0, wi.b) * saturate(depthM / max(3.0 * WA, 0.1));
float3 o = 0;
if (nearF > 0.001)
{
""" + OCEAN_WAVES + r"""
    if (fade > 0.001)
    {
        for (int i = 0; i < 9; i++)
        {
            float2 d = wd0 * cos(WAng[i]) + wn0 * sin(WAng[i]);
            float k = 6.2832 / WL[i];
            float w = sqrt(9.81 * k);
            float A = WA * WRel[i];
            float ph = k * dot(d, x) - w * Tm + WPh[i];
            float Q = min(0.75 / max(k * A * 9.0, 1e-3), 1.0);
            o.xy += Q * A * d * cos(ph) * fade;
            o.z += A * sin(ph) * fade;
        }
    }
    // surf: peaky crests, long flat troughs, rising as the water shoals
    float dS = max(wi.a - 0.03, 0.0) * 2000.0;
    float sa = (0.32 + 0.22 * WA) * smoothstep(280.0, 80.0, dS) * smoothstep(4.0, 30.0, dS);
    float sw = 0.5 + 0.5 * sin(dS * (6.2832 / 27.0) + Tm * 1.05);
    o.z += sa * (2.0 * sw * sw * sw - 0.5) * nearF;
}
return o * 100.0;
"""

OCEAN_HLSL = r"""
#define SN(uv_) (Texture2DSample(NT, NTSampler, (uv_)).rg * 2.0 - 1.0)
float2 m = WP.xy * 0.01;
float2 wuv = (m + 32000.0) / 64000.0;
float4 wi = Texture2DSample(WI, WISampler, wuv);
float t = Tm;
float distF = saturate(Dist / 250000.0);
float dc = length(m - Cam.xy * 0.01);
// the near grid owns the water within 6 km of the camera, the flat tiles the rest
float own = Near > 0.5 ? step(dc, 6000.0) : step(5995.0, dc);
""" + OCEAN_WAVES + r"""
// analytic slope of the Gerstner trains (small ones fade out with distance so they do not alias)
float damp = lerp(0.12, 1.0, wi.b);
float2 sl = 0;
float crest = 0;
for (int i = 0; i < 9; i++)
{
    float2 d = wd0 * cos(WAng[i]) + wn0 * sin(WAng[i]);
    float k = 6.2832 / WL[i];
    float w = sqrt(9.81 * k);
    float A = WA * WRel[i] * damp * saturate(1.0 - Dist / (WL[i] * 1600.0));
    float ph = k * dot(d, m) - w * t + WPh[i];
    sl += d * (A * k * cos(ph));
    crest += A * sin(ph);
}
// surf swell: slope along the gradient of the shore distance (finite differences of the water info texture)
float dS = max(wi.a - 0.03, 0.0) * 2000.0;
float dSx = max(Texture2DSample(WI, WISampler, wuv + float2(8.0 / 64000.0, 0.0)).a - 0.03, 0.0) * 2000.0;
float dSy = max(Texture2DSample(WI, WISampler, wuv + float2(0.0, 8.0 / 64000.0)).a - 0.03, 0.0) * 2000.0;
float2 gS = float2(dSx - dS, dSy - dS) / 8.0;
float sa = (0.32 + 0.22 * WA) * smoothstep(280.0, 80.0, dS) * smoothstep(4.0, 30.0, dS) * saturate(1.0 - Dist / 300000.0);
float sph = dS * (6.2832 / 27.0) + t * 1.05;
float sw = 0.5 + 0.5 * sin(sph);
sl += gS * (sa * 6.0 * sw * sw * 0.5 * cos(sph) * (6.2832 / 27.0));
// detail ripples
float2 a = SN(m / 71.0 + float2(0.0090, 0.0035) * t);
float2 b = SN(m / 23.0 + float2(-0.016, 0.012) * t);
float2 c = SN(m / 6.7 + float2(0.040, -0.027) * t);
float2 d2 = SN(m / 2.3 + float2(-0.07, -0.05) * t);
float amp = lerp(1.0, 0.45, distF) * lerp(0.35, 1.0, wi.b) * lerp(0.7, 1.4, saturate(WA / 2.5));
float nearF = 1.0 - saturate(Dist / 40000.0);
float2 xy = (a * 0.35 + b * 0.32 + c * 0.22 * (1.0 - distF) + d2 * 0.14 * nearF) * NS * amp - sl;
Msk = max(smoothstep(0.004, 0.014, wi.a), step(31900.0, max(abs(m.x), abs(m.y)))) * own;
// ---- foam
float fn = Texture2DSample(NZ, NZSampler, m / 9.0 + float2(0.02, 0.013) * t).r;
float fn2 = Texture2DSample(NZ, NZSampler, m / 3.1 - float2(0.015, 0.02) * t).g;
float fn3 = Texture2DSample(NZ, NZSampler, m / 1.3 + float2(0.03, -0.011) * t).b;
// lace: thin bright threads between the bubbles
float lace = saturate(1.0 - abs(fn2 - 0.5) * 7.0) * 0.6 + smoothstep(0.62, 0.8, fn3) * 0.5;
// breakers: the surf crest turns white where it breaks (~40..150 m out), white water rolls on behind it
float brk = smoothstep(110.0, 50.0, dS) * smoothstep(8.0, 25.0, dS);
// sets: each crest breaks in pieces along the shore (big slow noise), not as one line round the whole island
float sets = smoothstep(0.32, 0.62, Texture2DSample(NZ, NZSampler, m / 70.0 + float2(0.004, -0.003) * t).r);
brk *= sets;
// (only the very top of each surf crest breaks, torn by the noise; the white water behind it is thin lace, not a sheet)
float crestW = smoothstep(0.86, 0.985, sw) * brk * smoothstep(0.3, 0.7, fn);
float trail = smoothstep(0.6, 0.97, 0.5 + 0.5 * sin(sph - 0.9)) * smoothstep(50.0, 20.0, dS) * smoothstep(4.0, 14.0, dS) * (0.3 + 0.7 * sets);
float surfF = saturate(crestW * (0.6 + 0.4 * fn) + trail * lace * smoothstep(0.45, 0.75, fn) * 0.8);
// contact foam: shallow water over the rocks / the beach, from the scene depth behind the water
float thick = max(SD - Dist, 0.0) * 0.01;
float swash = 0.5 + 0.5 * sin(t * 1.05 + fn * 3.0);
float contact = (1.0 - smoothstep(0.03, 0.2 + 0.25 * swash, thick)) * smoothstep(0.0, 0.03, thick + 0.02);
contact *= smoothstep(0.35, 0.65, fn2 + 0.2 * swash) * step(Dist, 60000.0);
// the old shore band (far away, where the scene depth is coarse) and whitecaps on the crests in wind
float shore = saturate(1.0 - dS / 60.0) * (0.45 * smoothstep(0.35, 0.8, fn)) * (1.0 - nearF);
float storm = saturate((WA - 0.6) / 2.5);
float caps = smoothstep(0.9 - 0.2 * storm, 0.985, Texture2DSample(NZ, NZSampler, m / 13.0 + float2(0.011, 0.007) * t).b) * wi.b * (0.2 + 0.8 * storm) * (0.4 + 0.6 * lace);
caps *= smoothstep(0.2, 0.9, crest / max(WA * 0.6, 0.05));
float foam = saturate(max(max(surfF, contact * (0.4 + 0.6 * lace)), shore) + caps * smoothstep(0.35, 0.85, fn2)) * 0.9;
Foam = foam;
Rgh = lerp(0.02 + distF * 0.04, 0.55, foam);
#undef SN
return normalize(float3(xy * (1.0 - foam * 0.6), 1.0));
"""

RIVER_HLSL = r"""
#define SN(uv_) (Texture2DSample(NT, NTSampler, (uv_)).rg * 2.0 - 1.0)
float t = Tm;
float2 uv = UV;
float2 a = SN(uv / float2(9.0, 13.0) + float2(0.0, 0.055) * t);
float2 b = SN(uv / float2(3.3, 4.1) + float2(0.013, 0.12) * t);
float2 c = SN(uv / float2(1.4, 1.7) + float2(-0.02, 0.21) * t);
float nearF = 1.0 - saturate(Dist / 30000.0);
float2 xy = (a * 0.5 + b * 0.35 + c * 0.2 * nearF) * NS;
float fn = Texture2DSample(NZ, NZSampler, uv / 6.0 + float2(0.0, 0.08) * t).r;
float edge = smoothstep(HW - 14.0, HW - 2.0, abs(uv.x));
Foam = saturate(edge * smoothstep(0.55, 0.85, fn) * 0.6);
Msk = 1.0;
Rgh = lerp(0.05, 0.5, Foam);
#undef SN
return normalize(float3(xy, 1.0));
"""


def slw_material(name, code, inputs, scatter, absorb, masked=False, wpo=None):
    path = f"{MAT}/{name}"
    m = fresh_material(name)
    mpc = EAL.load_asset(f"{MAT}/MPC_Ocean")
    cache = {}
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED if masked else unreal.BlendMode.BLEND_OPAQUE)
    c = expr(m, unreal.MaterialExpressionCustom, -500, 0, code=code, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
             description=name)
    ins = []
    for n in inputs:
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", n)
        ins.append(ci)
    c.set_editor_property("inputs", ins)
    outs = []
    for n in ("Foam", "Rgh", "Msk"):
        co = unreal.CustomOutput()
        co.set_editor_property("output_name", n)
        co.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
        outs.append(co)
    c.set_editor_property("additional_outputs", outs)
    y = -400
    for n in inputs:
        src = None
        if n == "WP":
            src = expr(m, unreal.MaterialExpressionWorldPosition, -900, y)
        elif n == "Dist":
            src = expr(m, unreal.MaterialExpressionPixelDepth, -900, y)
        elif n == "SD":
            src = expr(m, unreal.MaterialExpressionSceneDepthWithoutWater, -900, y)
        elif n == "Tm":
            src = expr(m, unreal.MaterialExpressionTime, -900, y)
        elif n == "UV":
            src = expr(m, unreal.MaterialExpressionTextureCoordinate, -900, y)
        elif n == "NT":
            src = expr(m, unreal.MaterialExpressionTextureObject, -900, y, texture=EAL.load_asset("/Game/Island/Textures/T_WaterNormal"))
        elif n == "NZ":
            src = expr(m, unreal.MaterialExpressionTextureObject, -900, y, texture=EAL.load_asset("/Game/Island/Textures/T_DetailNoise"))
        elif n == "WI":
            src = expr(m, unreal.MaterialExpressionTextureObject, -900, y, texture=EAL.load_asset(f"{TEX}/T_WaterInfo"))
        elif n == "NS":
            src = expr(m, unreal.MaterialExpressionScalarParameter, -900, y, parameter_name="NormalStrength", default_value=0.75)
        elif n == "HW":
            src = expr(m, unreal.MaterialExpressionScalarParameter, -900, y, parameter_name="HalfWidth", default_value=40.0)
        elif n == "Cam":
            src = expr(m, unreal.MaterialExpressionCameraPositionWS, -900, y)
        elif n == "Near":
            src = expr(m, unreal.MaterialExpressionScalarParameter, -900, y, parameter_name="Near", default_value=0.0)
        elif n in ("WA", "WX", "WY"):
            src = expr(m, unreal.MaterialExpressionCollectionParameter, -900, y, collection=mpc,
                       parameter_name={"WA": "WaveAmp", "WX": "WindX", "WY": "WindY"}[n])
        cache[n] = src
        link(src, "", c, n)
        y += 90
    if wpo:
        wc = expr(m, unreal.MaterialExpressionCustom, -500, 800, code=wpo, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                  description=name + "Waves")
        wins = []
        for n in ("WP", "WI", "Tm", "Cam", "Near", "WA", "WX", "WY"):
            ci = unreal.CustomInput()
            ci.set_editor_property("input_name", n)
            wins.append(ci)
        wc.set_editor_property("inputs", wins)
        for n in ("WP", "WI", "Tm", "Cam", "Near", "WA", "WX", "WY"):
            src = cache.get(n)
            if src is None or n == "WP":
                # the vertex offset must read the undisplaced position
                src = expr(m, unreal.MaterialExpressionWorldPosition, -900, 900)
                src.set_editor_property("world_position_shader_offset", unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS)
            link(src, "", wc, n)
        to_prop(wc, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    to_prop(c, "", unreal.MaterialProperty.MP_NORMAL)
    to_prop(c, "Rgh", unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(c, "Foam", unreal.MaterialProperty.MP_OPACITY)
    if masked:
        to_prop(c, "Msk", unreal.MaterialProperty.MP_OPACITY_MASK)
    to_prop(expr(m, unreal.MaterialExpressionConstant3Vector, -500, 300, constant=unreal.LinearColor(0.85, 0.87, 0.88, 1)), "",
            unreal.MaterialProperty.MP_BASE_COLOR)
    out = expr(m, unreal.MaterialExpressionSingleLayerWaterMaterialOutput, -100, 450)
    sc = expr(m, unreal.MaterialExpressionVectorParameter, -500, 400, parameter_name="Scattering",
              default_value=unreal.LinearColor(*scatter, 1))
    ab = expr(m, unreal.MaterialExpressionVectorParameter, -500, 550, parameter_name="Absorption",
              default_value=unreal.LinearColor(*absorb, 1))
    try:
        pins = [str(p) for p in MEL.get_material_expression_input_names(out)]
    except Exception:
        pins = []
    log(f"SLW output pins: {pins}")
    ok_s = ok_a = False
    for nm in [p for p in pins if "catter" in p] + ["Scattering Coefficients", "ScatteringCoefficients", "Scattering Coefficients (Albedo)"]:
        if MEL.connect_material_expressions(sc, "", out, nm):
            ok_s = True
            break
    for nm in [p for p in pins if "bsorp" in p] + ["Absorption Coefficients", "AbsorptionCoefficients"]:
        if MEL.connect_material_expressions(ab, "", out, nm):
            ok_a = True
            break
    log(f"{name}: scattering linked {ok_s}, absorption linked {ok_a}")
    MEL.recompile_material(m)
    EAL.save_asset(path, only_if_is_dirty=False)
    return m


def ocean_mpc():
    path = f"{MAT}/MPC_Ocean"
    if EAL.does_asset_exist(path):
        mpc = EAL.load_asset(path)
    else:
        mpc = AT.create_asset("MPC_Ocean", MAT, unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    # keep the existing parameters (materials reference them by id), only add the missing ones
    ps = list(mpc.get_editor_property("scalar_parameters"))
    have = {str(p.get_editor_property("parameter_name")) for p in ps}
    added = False
    for n, v in (("WaveAmp", 0.8), ("WindX", 1.0), ("WindY", 0.3), ("WindSpeed", 3.0), ("GustX", 1.0), ("GustY", 0.0)):
        if n in have:
            continue
        sp = unreal.CollectionScalarParameter()
        sp.set_editor_property("parameter_name", n)
        sp.set_editor_property("default_value", v)
        ps.append(sp)
        added = True
    if added:
        mpc.set_editor_property("scalar_parameters", ps)
    EAL.save_asset(path, only_if_is_dirty=False)
    log("MPC_Ocean")
    return mpc


def ocean_near(ocean):
    """the displaced near-camera grid (Tools/world/blender_ocean.py) and its material instance"""
    mi_path = f"{MAT}/MI_OceanNear"
    if EAL.does_asset_exist(mi_path):
        EAL.delete_asset(mi_path)
    mi = AT.create_asset("MI_OceanNear", MAT, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, ocean)
    MEL.set_material_instance_scalar_parameter_value(mi, "Near", 1.0)
    EAL.save_asset(mi_path, only_if_is_dirty=False)
    opts = fbx_options()
    opts.get_editor_property("static_mesh_import_data").set_editor_property("build_nanite", False)
    t = unreal.AssetImportTask()
    t.filename = os.path.join(WD, "Ocean", "SM_OceanNear.fbx")
    t.destination_path = WATER
    t.destination_name = "SM_OceanNear"
    t.automated = True
    t.replace_existing = True
    t.save = False
    t.options = opts
    AT.import_asset_tasks([t])
    mesh = EAL.load_asset(f"{WATER}/SM_OceanNear")
    if mesh:
        mesh.set_material(0, mi)
        mesh.set_editor_property("positive_bounds_extension", unreal.Vector(0, 0, 1500))
        mesh.set_editor_property("negative_bounds_extension", unreal.Vector(0, 0, 1500))
        EAL.save_asset(f"{WATER}/SM_OceanNear", only_if_is_dirty=False)
    log("ocean near grid " + str(mesh is not None))


def water_materials():
    TC = unreal.TextureCompressionSettings
    TG = unreal.TextureGroup
    import_files([os.path.join(WD, "T_WaterInfo.png")], TEX, ["T_WaterInfo"])
    set_tex(f"{TEX}/T_WaterInfo", False, TC.TC_DEFAULT, TG.TEXTUREGROUP_WORLD, clamp=True)
    ocean_mpc()
    ocean = slw_material("M_WorldOcean", OCEAN_HLSL, ["WP", "Dist", "SD", "Tm", "NT", "NZ", "WI", "NS", "Cam", "Near", "WA", "WX", "WY"],
                         (0.0022, 0.012, 0.019), (0.52, 0.115, 0.072), masked=True, wpo=OCEAN_WPO_HLSL)
    ocean_near(ocean)
    river = slw_material("M_WorldRiver", RIVER_HLSL, ["UV", "Dist", "Tm", "NT", "NZ", "NS", "HW"],
                         (0.025, 0.045, 0.035), (0.40, 0.22, 0.18))
    log("water materials")
    return ocean, river


def rivers(river_mat):
    names = [n.strip() for n in open(os.path.join(WD, "river_tiles.txt")).read().split() if n.strip()]
    opts = fbx_options()
    tasks = []
    for n in names:
        t = unreal.AssetImportTask()
        t.filename = os.path.join(WD, "Rivers", n + ".fbx")
        t.destination_path = WATER
        t.destination_name = n
        t.automated = True
        t.replace_existing = True
        t.save = False
        t.options = opts
        tasks.append(t)
    AT.import_asset_tasks(tasks)
    rivers_json = json.load(open(os.path.join(WD, "rivers_mesh.json"), encoding="utf-8"))
    hw = max(r["width"] for r in rivers_json) / 2 + 9.0
    mi_path = f"{MAT}/MI_River_Water"
    if EAL.does_asset_exist(mi_path):
        EAL.delete_asset(mi_path)
    mi = AT.create_asset("MI_River_Water", MAT, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, river_mat)
    MEL.set_material_instance_scalar_parameter_value(mi, "HalfWidth", hw)
    EAL.save_asset(mi_path, only_if_is_dirty=False)
    for n in names:
        mesh = EAL.load_asset(f"{WATER}/{n}")
        if mesh:
            mesh.set_material(0, mi)
            EAL.save_asset(f"{WATER}/{n}", only_if_is_dirty=False)
    return names


def place_tiles(names, folder, prefix, cast_shadow=True, collision=True):
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if a.get_actor_label().startswith(prefix):
            eas.destroy_actor(a)
    root = WATER if prefix == "SM_River_" else ROADS
    for n in names:
        mesh = EAL.load_asset(f"{root}/{n}")
        if mesh is None:
            continue
        a = eas.spawn_actor_from_object(mesh, unreal.Vector(0, 0, 0))
        if a is None:
            # (UE 5.8 commandlet: the asset factory path may refuse; spawn the class and set the mesh)
            a = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0))
            if a is not None:
                a.static_mesh_component.set_static_mesh(mesh)
        if a is None:
            log("could not place " + n)
            continue
        a.set_actor_label(n)
        a.set_folder_path(folder)
        smc = a.get_component_by_class(unreal.StaticMeshComponent)
        if smc:
            smc.set_editor_property("cast_shadow", cast_shadow)
            if not collision:
                smc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)


def environment(ocean_mat):
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if str(a.get_folder_path()).startswith("Island/Environment"):
            eas.destroy_actor(a)
    B.setup_environment(ocean_mat, None)
    fix_ocean_tiles()
    tune_lighting()
    log("environment rebuilt")


def fix_ocean_tiles():
    """the engine Plane is 1 m: older editor builds spawned the ocean tiles 100x too small (600 m instead of 60 km)."""
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if a.get_actor_label().startswith("Ocean_"):
            sc = a.get_actor_scale3d()
            if sc.x < 10000.0:
                a.set_actor_scale3d(unreal.Vector(sc.x * 100.0, sc.y * 100.0, 1.0))
            # the far tiles sit beyond the distance-field origin limit (~167 km): the renderer ensures on them,
            # which stalls packaged builds. Flat water needs neither distance fields nor shadows.
            for smc in a.get_components_by_class(unreal.StaticMeshComponent):
                _set(smc, affect_distance_field_lighting=False, cast_shadow=False, affect_dynamic_indirect_lighting=False)
            o, e = a.get_actor_bounds(False)
            log(f"{a.get_actor_label()} half size {e.x / 100000.0:.1f} km")


def _set(obj, **kw):
    for k, v in kw.items():
        try:
            obj.set_editor_property(k, v)
        except Exception as e:  # property names differ between engine versions
            log(f"skip {k}: {e}")


def tune_lighting():
    """photographic look: lower sun, cloud shadows, softer haze, lens imperfections."""
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if isinstance(a, unreal.DirectionalLight):
            a.set_actor_rotation(unreal.Rotator(0.0, -31.0, 35.0), False)
            lc = a.get_component_by_class(unreal.DirectionalLightComponent)
            _set(lc, light_color=unreal.Color(255, 242, 224, 255), light_source_angle=0.53, cast_cloud_shadows=True,
                 cloud_shadow_strength=0.55, cloud_shadow_on_surface_strength=0.7, cloud_shadow_on_atmosphere_strength=0.5)
        elif isinstance(a, unreal.SkyLight):
            # open-sky fill: cloud and terrain shadows should read as blue-grey, not near black
            _set(a.get_component_by_class(unreal.SkyLightComponent), intensity=1.45)
        elif isinstance(a, unreal.ExponentialHeightFog):
            fc = a.get_component_by_class(unreal.ExponentialHeightFogComponent)
            _set(fc, fog_density=0.0011, fog_height_falloff=0.2, start_distance=3000.0, directional_inscattering_exponent=6.0)
        elif isinstance(a, unreal.PostProcessVolume):
            s = a.get_editor_property("settings")
            vals = dict(auto_exposure_bias=0.5, bloom_intensity=0.5, vignette_intensity=0.32,
                        color_saturation=unreal.Vector4(1.0, 1.0, 1.0, 1.0), color_contrast=unreal.Vector4(1.05, 1.05, 1.05, 1.0),
                        film_grain_intensity=0.12, scene_fringe_intensity=0.35, lens_flare_intensity=0.12,
                        local_exposure_highlight_contrast_scale=0.8, local_exposure_shadow_contrast_scale=0.72,
                        lumen_final_gather_quality=2.0, lumen_reflection_quality=2.0)
            for k, v in vals.items():
                try:
                    s.set_editor_property("override_" + k, True)
                    s.set_editor_property(k, v)
                except Exception as e:
                    log(f"skip pp {k}: {e}")
            a.set_editor_property("settings", s)
        else:
            vc = a.get_component_by_class(unreal.VolumetricCloudComponent)
            if vc:
                _set(vc, layer_bottom_altitude=1.6, layer_height=3.4)   # fair-weather cumulus: tops ~5 km


def main():
    try:
        only = os.environ.get("WORLD_STEPS", "tex,mat,surf,water,level,roads,rivers").split(",")
        if "tex" in only:
            textures()
        if "flood" in only:
            flood_textures()
        if "grass" in only:
            grass()
        if "wet" in only:
            m_world_surface()
            log("surface master rebuilt with the wet layer")
            if set(only) <= {"wet", "tex"}:
                m_landscape()
                log("DONE")
                return
        land = m_landscape() if ("mat" in only or "wet" in only) else EAL.load_asset(f"{MAT}/M_World_Landscape")
        if "surf" in only:
            surfaces()
        if "intmat" in only:
            interior_materials()
        if "water" in only:
            ocean, river = water_materials()
        else:
            ocean, river = EAL.load_asset(f"{MAT}/M_WorldOcean"), EAL.load_asset(f"{MAT}/M_WorldRiver")
        if "level" in only:
            level(land, ocean)
        else:
            unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(MAP)
        if "env" in only and "level" not in only:
            environment(ocean)
        if "roads" in only and os.environ.get("ROAD_TILES") == "partial":
            # reimport in place only: the level's tile actors keep pointing at the same assets. (World Partition: the
            # commandlet does not load the actors, so place_tiles could not remove the old ones and would duplicate them)
            roads()
            log("road tiles reimported")
        elif "roads" in only:
            place_tiles(roads(), "Roads", "SM_Road_")
            log("roads placed")
        elif "placeroads" in only:
            place_tiles([n.strip() for n in open(os.path.join(WD, "road_tiles.txt")).read().split() if n.strip()], "Roads", "SM_Road_")
        if "rivers" in only:
            place_tiles(rivers(river), "Water", "SM_River_", cast_shadow=False, collision=False)
            log("rivers placed")
        unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
        log("DONE")
    except Exception:
        log("FAILED\n" + traceback.format_exc())
    if not os.environ.get("WORLD_NOQUIT"):
        unreal.SystemLibrary.quit_editor()


main()
