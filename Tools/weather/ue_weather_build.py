"""Weather render assets (run inside the editor, after Tools/weather/gen_weather.py):

  /Game/Weather/T_CloudNoiseAtlas   16 x 8 atlas of 128 z slices (from RawAssets/Weather/T_CloudNoise.png)
  /Game/Weather/VT_CloudNoise       128^3 volume texture built from the atlas
  /Game/Weather/T_WeatherNull       4x4 black placeholder for the runtime weather maps
  /Game/Weather/M_StormClouds       volumetric cloud material driven by ABlyskuchWeather:
        WeatherA (256^2, 250 m texels over the 64 km map): R tower coverage, G tower top km, B anvil coverage, A rain mm/h
        WeatherB: R cloud base km, G wall-cloud lowering 0..1, B anvil base km, A anvil top km
        Drift (m): x,y noise drift with the cloud-layer wind, z boiling of the detail noise
        Flash: xyz position (m), w intensity
  /Game/Weather/M_Lightning         unlit additive bolt segments

  MSYS_NO_PATHCONV=1 UnrealEditor-Cmd.exe Blyskuch.uproject -run=pythonscript -script=<abs>/Tools/weather/ue_weather_build.py -unattended
Log lines are prefixed with "WEATHER:".
"""
import os
import traceback

import unreal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "RawAssets", "Weather")
DST = "/Game/Weather"

AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary


def log(msg):
    unreal.log("WEATHER: " + str(msg))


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


def fresh_material(name):
    path = f"{DST}/{name}"
    if EAL.does_asset_exist(path):
        m = EAL.load_asset(path)
        MEL.delete_all_material_expressions(m)
        for e in list(MEL.get_material_expressions(m)):
            MEL.delete_material_expression(m, e)
        return m
    return AT.create_asset(name, DST, unreal.Material, unreal.MaterialFactoryNew())


def import_png(fname, name):
    t = unreal.AssetImportTask()
    t.filename = os.path.join(RAW, fname)
    t.destination_path = DST
    t.destination_name = name
    t.automated = True
    t.replace_existing = True
    t.save = False
    AT.import_asset_tasks([t])
    tex = EAL.load_asset(f"{DST}/{name}")
    if tex is None:
        raise RuntimeError("import failed " + fname)
    tex.set_editor_property("srgb", False)
    tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_VECTOR_DISPLACEMENTMAP)
    tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    tex.set_editor_property("never_stream", True)
    EAL.save_asset(f"{DST}/{name}", only_if_is_dirty=False)
    return tex


def textures():
    atlas = import_png("T_CloudNoise.png", "T_CloudNoiseAtlas")
    null = import_png("T_WeatherNull.png", "T_WeatherNull")
    path = f"{DST}/VT_CloudNoise"
    if EAL.does_asset_exist(path):
        vt = EAL.load_asset(path)
    else:
        f = unreal.VolumeTextureFactory()
        vt = AT.create_asset("VT_CloudNoise", DST, unreal.VolumeTexture, f)
    vt.set_editor_property("srgb", False)
    vt.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_VECTOR_DISPLACEMENTMAP)
    vt.set_editor_property("never_stream", True)
    vt.set_editor_property("source2d_texture", atlas)
    vt.set_editor_property("source2d_tile_size_x", 128)
    vt.set_editor_property("source2d_tile_size_y", 128)
    EAL.save_asset(path, only_if_is_dirty=False)
    log("volume texture tile " + str(vt.get_editor_property("source2d_tile_size_x")))
    return vt, null


CLOUD_HLSL = r"""
// all distances in metres, p = world position
float3 p = WP * 0.01;
float2 uv = (p.xy + 32000.0) / 64000.0;
float4 a = WA.SampleLevel(WASampler, uv, 0);
float4 b = WB.SampleLevel(WBSampler, uv, 0);
float4 c = WC.SampleLevel(WCSampler, uv, 0);
float z = p.z;
float base = b.x * 1000.0 - b.y * 450.0;
float top = max(a.y * 1000.0, base + 50.0);
float ab = b.z * 1000.0;
float at = max(b.w * 1000.0, ab + 50.0);

float dens = 0.0;
float hf = saturate((z - base) / (top - base));
float3 q = float3(p.xy - Drift.xy, z);
float alb = 0.92;
float ao = 1.0;
// ---------------------------------------------------------------- convective towers (cumulus .. cumulonimbus)
if (a.x > 0.002 && z > base && z < top)
{
    float4 n = NV.SampleLevel(NVSampler, q / float3(6000.0, 6000.0, 4400.0), 0);
    float lowFbm = n.g * 0.625 + n.b * 0.25 + n.a * 0.125;
    float shape = saturate((n.r - (1.0 - lowFbm)) / lowFbm) ;
    shape = saturate(lerp(n.r, shape, 0.55));
    // vertical profile: flat base, widest a third up, rounded cauliflower top
    float prof = saturate(hf * 14.0) * saturate((1.0 - hf) * 3.2);
    float cov = a.x * lerp(1.0, 0.55, hf * hf);
    float cc = saturate((shape * prof - (1.0 - cov)) / max(cov, 0.05)) * cov;
    if (cc > 0.0)
    {
        float4 d = NV.SampleLevel(NVSampler, (q + float3(0.0, 0.0, -Drift.z)) / 2200.0, 0);
        float hiFbm = d.g * 0.625 + d.b * 0.25 + d.a * 0.125;
        float hiMod = lerp(1.0 - hiFbm, hiFbm, saturate(hf * 6.0));   // ragged base, billows above
        cc = saturate((cc - hiMod * 0.25 * (1.0 - cc)) / (1.0 - hiMod * 0.25 * (1.0 - cc) + 1e-3));
        dens = cc;
    }
    ao = 0.05 + 0.95 * hf * hf;
}
// ---------------------------------------------------------------- anvil (cirrus plate spreading downshear) + mammatus
if (a.z > 0.002 && z > ab - 900.0 && z < at)
{
    float ha = saturate((z - ab) / (at - ab));
    float4 n = NV.SampleLevel(NVSampler, q / float3(14000.0, 14000.0, 2200.0), 0);
    float prof = smoothstep(0.0, 0.18, ha) * smoothstep(1.0, 0.55, ha);
    float c2 = saturate((n.r * prof - (1.0 - a.z)) / max(a.z, 0.05)) * a.z;
    // mammatus: pouches hanging below the anvil near the core
    if (z < ab)
    {
        float4 m = NV.SampleLevel(NVSampler, q / float3(1300.0, 1300.0, 1300.0), 0);
        float depth = (ab - z) / 900.0;
        c2 = saturate((m.g - 0.35 - depth * 0.6) * 3.0) * saturate(c.w * 3.0 - 2.0);
    }
    dens = max(dens, c2 * 0.65);
    ao = min(ao, lerp(1.0, 0.75, ha));
}
// ---------------------------------------------------------------- frontal decks: nimbostratus / stratus with ragged scud below
float lb = c.y * 1000.0;
float lt = max(c.z * 1000.0, lb + 200.0);
if (c.x > 0.01 && z > lb - 250.0 && z < lt)
{
    float hl = saturate((z - lb) / (lt - lb));
    float4 n = NV.SampleLevel(NVSampler, q / float3(9000.0, 9000.0, 3200.0), 0);
    float4 d = NV.SampleLevel(NVSampler, (q + float3(0.0, 0.0, -Drift.z)) / float3(2400.0, 2400.0, 1100.0), 0);
    float sh = n.r * 0.6 + (d.g * 0.5 + d.b * 0.3 + d.a * 0.2) * 0.4;
    float prof = smoothstep(0.0, 0.05, hl) * smoothstep(1.0, 0.82, hl);
    float s = saturate((sh * prof - (1.0 - c.x) * 0.85) / max(c.x, 0.1)) * c.x;
    if (z < lb)
    {
        s = saturate((d.r - 0.58 - (lb - z) / 250.0 * 0.3) * 2.5) * c.x;
    }
    dens = max(dens, s * 0.75);
    ao = min(ao, lerp(0.3, 1.0, hl));
}
// ---------------------------------------------------------------- rain shafts below the base
float ext = dens * 0.08;
if (a.w > 0.05 && z < max(base, lb * step(0.01, c.x)) + 300.0)
{
    float4 r = NV.SampleLevel(NVSampler, float3(q.xy / 1600.0, (z + Drift.z * 3.0) / 9000.0), 0);
    float curtain = saturate(r.r * 1.6 - 0.25);
    float rain = 4.0e-4 * pow(a.w, 0.63) * curtain * saturate((base + 300.0 - z) / 600.0);
    ext += rain;
    alb = lerp(alb, 0.55, saturate(rain / max(ext, 1e-6)));
}
// ---------------------------------------------------------------- lightning: light the cloud around the channel
float3 em = 0;
if (Flash.w > 0.0)
{
    float dist = length(p - Flash.xyz);
    em = float3(0.78, 0.82, 1.0) * Flash.w * ext * exp(-dist / 1700.0);
}
Alb = alb.xxx;
Emis = em;
AO = ao;
return ext.xxx;
"""

CONSERVATIVE_HLSL = r"""
float3 p = WP * 0.01;
float2 uv = (p.xy + 32000.0) / 64000.0;
float4 a = WA.SampleLevel(WASampler, uv, 0);
float4 b = WB.SampleLevel(WBSampler, uv, 0);
float4 c = WC.SampleLevel(WCSampler, uv, 0);
float top = max(max(a.y, b.w), c.z) * 1000.0 + 300.0;
return (p.z < top && (a.x > 0.002 || a.z > 0.002 || a.w > 0.05 || c.x > 0.01)) ? 1.0 : 0.0;
"""


def custom(m, x, y, code, out_type, inputs, outputs=()):
    c = expr(m, unreal.MaterialExpressionCustom, x, y, code=code, output_type=out_type)
    ins = []
    for n in inputs:
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", n)
        ins.append(ci)
    c.set_editor_property("inputs", ins)
    outs = []
    for n, t in outputs:
        co = unreal.CustomOutput()
        co.set_editor_property("output_name", n)
        co.set_editor_property("output_type", t)
        outs.append(co)
    c.set_editor_property("additional_outputs", outs)
    return c


def m_clouds(vt, null):
    name = "M_StormClouds"
    m = fresh_material(name)
    m.set_editor_property("material_domain", unreal.MaterialDomain.MD_VOLUME)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    m.set_editor_property("used_with_volumetric_cloud", True)   # without it no cloud shaders are compiled
    T = unreal.CustomMaterialOutputType
    c = custom(m, -500, 0, CLOUD_HLSL, T.CMOT_FLOAT3, ["WP", "WA", "WB", "WC", "NV", "Drift", "Flash"],
               [("Alb", T.CMOT_FLOAT3), ("Emis", T.CMOT_FLOAT3), ("AO", T.CMOT_FLOAT1)])
    cd = custom(m, -500, 500, CONSERVATIVE_HLSL, T.CMOT_FLOAT1, ["WP", "WA", "WB", "WC"])
    wp = expr(m, unreal.MaterialExpressionWorldPosition, -1000, -200)
    wa = expr(m, unreal.MaterialExpressionTextureObjectParameter, -1000, -50, parameter_name="WeatherA", texture=null,
              sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    wb = expr(m, unreal.MaterialExpressionTextureObjectParameter, -1000, 150, parameter_name="WeatherB", texture=null,
              sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    wc = expr(m, unreal.MaterialExpressionTextureObjectParameter, -1000, 250, parameter_name="WeatherC", texture=null,
              sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    nv = expr(m, unreal.MaterialExpressionTextureObject, -1000, 350, texture=vt,
              sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    dr = expr(m, unreal.MaterialExpressionVectorParameter, -1000, 500, parameter_name="Drift",
              default_value=unreal.LinearColor(0, 0, 0, 0))
    fl = expr(m, unreal.MaterialExpressionVectorParameter, -1000, 650, parameter_name="Flash",
              default_value=unreal.LinearColor(0, 0, 0, 0))
    for src, pin in ((wp, "WP"), (wa, "WA"), (wb, "WB"), (wc, "WC"), (nv, "NV"), (dr, "Drift")):
        link(src, "", c, pin)
    link(fl, "RGBA", c, "Flash")
    for src, pin in ((wp, "WP"), (wa, "WA"), (wb, "WB"), (wc, "WC")):
        link(src, "", cd, pin)
    P = unreal.MaterialProperty
    to_prop(c, "", P.MP_SUBSURFACE_COLOR)
    to_prop(c, "Alb", P.MP_BASE_COLOR)
    to_prop(c, "Emis", P.MP_EMISSIVE_COLOR)
    to_prop(c, "AO", P.MP_AMBIENT_OCCLUSION)
    out = expr(m, unreal.MaterialExpressionVolumetricAdvancedMaterialOutput, -100, 500,
               const_phase_g=0.65, const_phase_g2=-0.25, const_phase_blend=0.25,
               multi_scattering_approximation_octave_count=2, const_multi_scattering_contribution=0.3,
               const_multi_scattering_occlusion=0.6, const_multi_scattering_eccentricity=0.55,
               ground_contribution=False, gray_scale_material=False)
    link(cd, "", out, "ConservativeDensity")
    MEL.recompile_material(m)
    EAL.save_asset(f"{DST}/{name}", only_if_is_dirty=False)
    log(f"{name} compiled")
    return m


def m_lightning():
    name = "M_Lightning"
    m = fresh_material(name)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    m.set_editor_property("two_sided", True)
    m.set_editor_property("use_translucency_vertex_fog", False)   # a flash outshines the haze
    col = expr(m, unreal.MaterialExpressionVectorParameter, -600, 0, parameter_name="Color",
               default_value=unreal.LinearColor(0.75, 0.8, 1.0, 1))
    glow = expr(m, unreal.MaterialExpressionScalarParameter, -600, 200, parameter_name="Glow", default_value=0.0)
    mul = expr(m, unreal.MaterialExpressionMultiply, -300, 100)
    link(col, "", mul, "A")
    link(glow, "", mul, "B")
    # fresnel-ish core: brighter where the cylinder faces the camera
    fr = expr(m, unreal.MaterialExpressionFresnel, -600, 350, exponent=1.5)
    inv = expr(m, unreal.MaterialExpressionOneMinus, -450, 350)
    link(fr, "", inv, "")
    mul2 = expr(m, unreal.MaterialExpressionMultiply, -150, 200)
    link(mul, "", mul2, "A")
    link(inv, "", mul2, "B")
    # per-segment brightness: main channel 1, branches dimmer
    pc = expr(m, unreal.MaterialExpressionPerInstanceCustomData, -450, 500, data_index=0, const_default_value=1.0)
    mul3 = expr(m, unreal.MaterialExpressionMultiply, 0, 300)
    link(mul2, "", mul3, "A")
    link(pc, "", mul3, "B")
    to_prop(mul3, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.recompile_material(m)
    EAL.save_asset(f"{DST}/{name}", only_if_is_dirty=False)
    log(f"{name} compiled")


PRECIP_WPO = r"""
// GPU particles: every quad is one drop / hailstone; positions wrap in a Box (m) around the camera but stay fixed in
// the world, so moving the camera never drags the rain along.
float3 cam = Cam * 0.01;
float r = S2.y;
float D, v;
if (Hail > 0.5)
{
    D = MaxD * (0.3 + 0.7 * r * r);          // cm, most stones are small
    v = 14.5 * sqrt(D);                      // terminal fall speed of hail, m/s
    D *= 0.01;
}
else
{
    // Marshall-Palmer: N(D) ~ exp(-Lambda D); Atlas et al. terminal velocity
    D = clamp(-log(max(1.0 - r, 1e-4)) / Lambda, 0.25, 6.5);
    v = max(9.65 - 10.3 * exp(-0.6 * D), 0.6);
    D *= 0.001;
}
float3 vel = float3(Wind.x, Wind.y, -v);
float3 seed = float3(S1.x, S1.y, S2.x);
float3 pp = seed * Box + vel * Tm;
float3 rel = pp - cam;
rel -= Box * floor(rel / Box + 0.5);
float3 ctr = cam + rel;
float vis = step(frac(r * 13.7 + seed.y * 5.3), Density);
vis *= saturate((0.5 * Box - max(abs(rel.x), max(abs(rel.y), abs(rel.z)))) / (0.08 * Box));
float dist = max(length(rel), 0.05);
float3 toCam = -rel / dist;
float3 pos;
if (Hail > 0.5)
{
    float3 right = normalize(cross(float3(0, 0, 1), toCam));
    float3 up = cross(toCam, right);
    // falling at 15-25 m/s a stone smears into a short streak during the exposure
    float3 dir = normalize(vel);
    float3 side = normalize(cross(dir, toCam));
    float wd = max(D, dist * 0.0024);
    float len = length(vel) * Exposure * 0.6 + wd;
    pos = ctr + (side * (UV0.x - 0.5) * wd + dir * (UV0.y - 0.5) * len) * vis;
}
else
{
    float3 dir = normalize(vel);
    float3 side = normalize(cross(dir, toCam));
    float len = length(vel) * Exposure + D;
    float wdt = max(D, dist * 0.0018);   // never thinner than ~1 px at 1280 px / 90 deg, or the streaks alias away
    pos = ctr + (side * (UV0.x - 0.5) * wdt + dir * (UV0.y - 0.5) * len) * vis;
}
return pos * 100.0 - AWP;
"""

RAIN_PS = r"""
float a = 1.0 - abs(UV0.x * 2.0 - 1.0);
float b = sin(saturate(UV0.y) * 3.14159);
return a * a * b * Opac;
"""

HAIL_PS = r"""
float2 d = UV0 * 2.0 - 1.0;
float rr = dot(d, d);
float3 V = normalize(CV);
float3 right = normalize(cross(float3(0, 0, 1), V));
float3 up = cross(V, right);
Nw = normalize(right * d.x + up * d.y + V * sqrt(saturate(1.0 - rr)));
return rr < 1.0 ? 1.0 : 0.0;
"""


SPLASH_COMMON = r"""
// splash k of this quad: re-seeded every cycle at a new spot of a Box (m) square on the ground plane under the camera
float r = S2.y;
float rate = 1.2 + 1.6 * r;
float cyc = Tm * rate + r * 13.1;
float kk = floor(cyc);
float ph = frac(cyc);
float2 hh = frac(sin(float2(kk * 12.9898 + S1.x * 78.233, kk * 39.346 + S1.y * 11.135)) * 43758.5453);
"""

SPLASH_WPO = SPLASH_COMMON + r"""
float3 cam = Cam * 0.01;
float2 seed = frac(S1.xy + hh);
float2 rel = seed * Box - cam.xy;
rel -= Box * floor(rel / Box + 0.5);
float3 ctr = float3(cam.xy + rel, Ground * 0.01 + 0.01);
float vis = step(frac(r * 7.3 + S2.x * 3.1), Density);
vis *= saturate((0.5 * Box - max(abs(rel.x), abs(rel.y))) / (0.12 * Box));
float2 tc = cam.xy - ctr.xy;
float3 right = normalize(float3(-tc.y, tc.x, 0.0) + float3(1e-4, 0, 0));
// crown of a ~2-4 mm drop: ~4-9 cm wide, rising to ~3-5 cm in 30-60 ms, then the droplets fall back
float sz = (0.05 + 0.05 * frac(r * 31.7)) * (0.55 + 0.45 * Big) * (0.5 + ph);
float3 pos = ctr + (right * (UV0.x - 0.5) * sz + float3(0, 0, 1) * UV0.y * sz * 0.75) * vis;
return pos * 100.0 - AWP;
"""

SPLASH_PS = SPLASH_COMMON + r"""
float2 d = float2(UV0.x * 2.0 - 1.0, UV0.y);
float rad = length(d);
float ang = atan2(d.y, d.x);
float spikes = pow(abs(cos(ang * 5.0 + hh.x * 6.28)), 6.0);
float tip = ph * 0.85 + 0.12;
float shell = saturate(1.0 - abs(rad - tip) / 0.09);
float sheet = saturate(1.0 - abs(rad - tip * 0.7) / 0.05) * (1.0 - ph) * 0.5;
float base = saturate(1.0 - d.y / 0.06) * saturate(1.0 - abs(rad - tip) / 0.25) * 0.6;
return (shell * spikes + sheet + base) * (1.0 - ph) * (1.0 - ph) * Opac * step(rad, 1.0);
"""


def m_splash():
    m = fresh_material("M_Splash")
    T = unreal.CustomMaterialOutputType
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    w = custom(m, -500, 300, SPLASH_WPO, T.CMOT_FLOAT3, ["UV0", "S1", "S2", "AWP", "Cam", "Tm", "Box", "Density", "Ground", "Big"])
    ps = custom(m, -500, -200, SPLASH_PS, T.CMOT_FLOAT1, ["UV0", "S1", "S2", "Tm", "Opac"])
    tc = [expr(m, unreal.MaterialExpressionTextureCoordinate, -1000, 100 + i * 60, coordinate_index=i) for i in range(3)]
    tm = expr(m, unreal.MaterialExpressionTime, -1000, 420)
    for node in (w, ps):
        link(tc[0], "", node, "UV0")
        link(tc[1], "", node, "S1")
        link(tc[2], "", node, "S2")
        link(tm, "", node, "Tm")
    link(expr(m, unreal.MaterialExpressionWorldPosition, -1000, 300,
              world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS), "", w, "AWP")
    link(expr(m, unreal.MaterialExpressionCameraPositionWS, -1000, 360), "", w, "Cam")
    y = 480
    for pn, dv in (("Box", 10.0), ("Density", 0.0), ("Ground", 0.0), ("Big", 0.0)):
        link(expr(m, unreal.MaterialExpressionScalarParameter, -1000, y, parameter_name=pn, default_value=dv), "", w, pn)
        y += 60
    link(expr(m, unreal.MaterialExpressionScalarParameter, -1000, -150, parameter_name="Opacity", default_value=0.5), "", ps, "Opac")
    to_prop(w, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    to_prop(ps, "", unreal.MaterialProperty.MP_OPACITY)
    col = expr(m, unreal.MaterialExpressionVectorParameter, -900, -350, parameter_name="Color",
               default_value=unreal.LinearColor(0.85, 0.88, 0.92, 1))
    to_prop(mul(m, sky_sample(m, -900, -500), col, -500, -450), "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.recompile_material(m)
    EAL.save_asset(f"{DST}/M_Splash", only_if_is_dirty=False)
    log("M_Splash compiled")


def import_mesh(fname, name):
    t = unreal.AssetImportTask()
    t.filename = os.path.join(RAW, fname)
    t.destination_path = DST
    t.destination_name = name
    t.automated = True
    t.replace_existing = True
    t.save = False
    o = unreal.FbxImportUI()
    o.set_editor_property("import_mesh", True)
    o.set_editor_property("import_materials", False)
    o.set_editor_property("import_textures", False)
    o.set_editor_property("import_as_skeletal", False)
    sm = o.get_editor_property("static_mesh_import_data")
    sm.set_editor_property("combine_meshes", True)
    sm.set_editor_property("auto_generate_collision", False)
    sm.set_editor_property("generate_lightmap_u_vs", False)
    sm.set_editor_property("remove_degenerates", False)
    sm.set_editor_property("build_nanite", False)
    sm.set_editor_property("import_uniform_scale", 1.0)
    t.options = o
    AT.import_asset_tasks([t])
    mesh = EAL.load_asset(f"{DST}/{name}")
    if mesh is None:
        raise RuntimeError("mesh import failed " + fname)
    # half-float UVs quantise the seeds to ~1/2048 of the box (~2 cm): invisible, so default build settings are fine
    mesh.set_editor_property("positive_bounds_extension", unreal.Vector(5000, 5000, 5000))
    mesh.set_editor_property("negative_bounds_extension", unreal.Vector(5000, 5000, 5000))
    EAL.save_asset(f"{DST}/{name}", only_if_is_dirty=False)
    log(f"mesh {name}: {mesh.get_num_vertices(0)} verts")
    return mesh


def m_precip(name, hail):
    m = fresh_material(name)
    T = unreal.CustomMaterialOutputType
    if hail:
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        m.set_editor_property("tangent_space_normal", False)
    else:
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT if hail else unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    w = custom(m, -500, 300, PRECIP_WPO, T.CMOT_FLOAT3, ["UV0", "S1", "S2", "AWP", "Cam", "Tm", "Box", "Density", "Lambda", "Wind",
                                                          "Exposure", "Hail", "MaxD"])
    tc = [expr(m, unreal.MaterialExpressionTextureCoordinate, -1000, 100 + i * 60, coordinate_index=i) for i in range(3)]
    link(tc[0], "", w, "UV0")
    link(tc[1], "", w, "S1")
    link(tc[2], "", w, "S2")
    link(expr(m, unreal.MaterialExpressionWorldPosition, -1000, 300,
              world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS), "", w, "AWP")
    link(expr(m, unreal.MaterialExpressionCameraPositionWS, -1000, 360), "", w, "Cam")
    link(expr(m, unreal.MaterialExpressionTime, -1000, 420), "", w, "Tm")
    y = 480
    for pn, dv in (("Box", 36.0), ("Density", 0.0), ("Lambda", 2.0), ("Exposure", 0.025), ("MaxD", 2.0)):
        link(expr(m, unreal.MaterialExpressionScalarParameter, -1000, y, parameter_name=pn, default_value=dv), "", w, pn)
        y += 60
    link(expr(m, unreal.MaterialExpressionVectorParameter, -1000, y, parameter_name="Wind", default_value=unreal.LinearColor(0, 0, 0, 0)),
         "", w, "Wind")
    link(expr(m, unreal.MaterialExpressionConstant, -1000, y + 80, r=1.0 if hail else 0.0), "", w, "Hail")
    to_prop(w, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    if hail:
        ps = custom(m, -500, -200, HAIL_PS, T.CMOT_FLOAT1, ["UV0", "CV"], [("Nw", T.CMOT_FLOAT3)])
        link(tc[0], "", ps, "UV0")
        link(expr(m, unreal.MaterialExpressionCameraVectorWS, -1000, -200), "", ps, "CV")
        to_prop(ps, "", unreal.MaterialProperty.MP_OPACITY_MASK)
        to_prop(ps, "Nw", unreal.MaterialProperty.MP_NORMAL)
        to_prop(expr(m, unreal.MaterialExpressionConstant3Vector, -500, -350, constant=unreal.LinearColor(0.78, 0.82, 0.86, 1)), "",
                unreal.MaterialProperty.MP_BASE_COLOR)
        to_prop(expr(m, unreal.MaterialExpressionConstant, -500, -420, r=0.22), "", unreal.MaterialProperty.MP_ROUGHNESS)
        # ice scatters the overcast sky light through the stone
        sk = sky_sample(m, -700, -500)
        to_prop(mul(m, sk, expr(m, unreal.MaterialExpressionConstant, -700, -560, r=0.12), -400, -500), "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    else:
        ps = custom(m, -500, -200, RAIN_PS, T.CMOT_FLOAT1, ["UV0", "Opac"])
        link(tc[0], "", ps, "UV0")
        link(expr(m, unreal.MaterialExpressionScalarParameter, -1000, -150, parameter_name="Opacity", default_value=0.35), "", ps, "Opac")
        to_prop(ps, "", unreal.MaterialProperty.MP_OPACITY)
        # a falling drop is a tiny lens: it shows a refracted, inverted picture of the sky above and behind it, so a streak
        # is about as bright as the sky light (brighter than the shaded ground, darker than the open sky)
        col = expr(m, unreal.MaterialExpressionVectorParameter, -900, -350, parameter_name="Color",
                   default_value=unreal.LinearColor(0.85, 0.88, 0.92, 1))
        sk = sky_sample(m, -900, -500)
        br = expr(m, unreal.MaterialExpressionScalarParameter, -900, -580, parameter_name="Bright", default_value=0.8)
        to_prop(mul(m, mul(m, sk, col, -650, -450), br, -400, -450), "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.recompile_material(m)
    EAL.save_asset(f"{DST}/{name}", only_if_is_dirty=False)
    log(f"{name} compiled")


def mul(m, a, b, x, y):
    n = expr(m, unreal.MaterialExpressionMultiply, x, y)
    link(a, "", n, "A")
    link(b, "", n, "B")
    return n


def sky_sample(m, x, y):
    """sky light radiance averaged over the upper hemisphere (rough sample straight up)"""
    s = expr(m, unreal.MaterialExpressionSkyLightEnvMapSample, x, y)
    link(expr(m, unreal.MaterialExpressionConstant3Vector, x - 250, y, constant=unreal.LinearColor(0, 0, 1, 1)), "", s, "Direction")
    link(expr(m, unreal.MaterialExpressionConstant, x - 250, y + 60, r=1.0), "", s, "Roughness")
    return s


def wetness_target():
    path = f"{DST}/RT_Wetness"
    if EAL.does_asset_exist(path):
        rt = EAL.load_asset(path)
    else:
        rt = AT.create_asset("RT_Wetness", DST, unreal.TextureRenderTarget2D, unreal.TextureRenderTargetFactoryNew())
    rt.set_editor_property("size_x", 256)
    rt.set_editor_property("size_y", 256)
    rt.set_editor_property("render_target_format", unreal.TextureRenderTargetFormat.RTF_RGBA16F)
    rt.set_editor_property("clear_color", unreal.LinearColor(0, 0, 0, 0))
    rt.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
    rt.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
    EAL.save_asset(path, only_if_is_dirty=False)
    log("RT_Wetness ready")


def hail_sound():
    t = unreal.AssetImportTask()
    t.filename = os.path.join(RAW, "S_HailLoop.wav")
    t.destination_path = "/Game/Audio"
    t.destination_name = "S_HailLoop"
    t.automated = True
    t.replace_existing = True
    t.save = False
    AT.import_asset_tasks([t])
    w = EAL.load_asset("/Game/Audio/S_HailLoop")
    w.set_editor_property("looping", True)
    EAL.save_asset("/Game/Audio/S_HailLoop", only_if_is_dirty=False)
    log("hail sound imported")


def main():
    try:
        only = os.environ.get("WEATHER_STEPS", "clouds,precip").split(",")
        if "clouds" in only:
            vt, null = textures()
            m_clouds(vt, null)
            m_lightning()
        if "precip" in only:
            wetness_target()
            import_mesh("SM_RainDrops.fbx", "SM_RainDrops")
            import_mesh("SM_HailStones.fbx", "SM_HailStones")
            m_precip("M_Rain", False)
            m_precip("M_Hail", True)
            hail_sound()
        if "precip" in only or "splash" in only:
            m_splash()
        log("DONE")
    except Exception:
        log("FAILED\n" + traceback.format_exc())


main()
