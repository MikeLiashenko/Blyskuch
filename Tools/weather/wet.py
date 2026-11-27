"""Shared wet-surface layer for the world / road / city master materials.

/Game/Weather/RT_Wetness covers the 64 km map (256^2, 250 m texels), written by ABlyskuchWeather:
  R surface wetness 0..1, G standing water 0..3 (0..1 puddles, 1..3 floodwater), B rain falling now 0..1 (ripples),
  A hail cover 0..1.
/Game/World/Textures/T_WorldFlood (4096^2, from Tools/world/gen_flood.py): R how readily a spot floods (the low, flat
  ground where the runoff of the slopes collects: hollows, river plains, coastal flats), G flow speed of the water there.

add_wet(...) inserts a Custom node between a material's base colour / roughness / normal and its outputs:
 - wet porous surfaces darken (water fills the pores: less diffuse scattering), every wet surface gets smoother
 - on flat ground water collects in low spots of a noise field: puddles with rain ripple rings
 - after a long downpour brown floodwater spreads over the low ground, rising and draining with the rain
 - hail lies as a white pellet layer on surfaces that face the sky
"""
import unreal

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
RT_PATH = "/Game/Weather/RT_Wetness"
FLOOD_PATH = "/Game/World/Textures/T_WorldFlood"

WET_HLSL = r"""
float3 p = WP * 0.01;
float2 uv = (p.xy + 32000.0) / 64000.0;
float4 w = WT.SampleLevel(WTSampler, uv, 0);
float3 bc = BC;
float r = R;
float3 n = N;
float up = saturate((VN.z - 0.15) / 0.7);
#define BLY_H(v) frac(sin(dot(v, float2(127.1, 311.7))) * 43758.5453)
#define BLY_VN(q_, o_) (lerp(lerp(BLY_H(floor(q_) + o_), BLY_H(floor(q_) + o_ + float2(1, 0)), smoothstep(0.0, 1.0, frac(q_).x)), lerp(BLY_H(floor(q_) + o_ + float2(0, 1)), BLY_H(floor(q_) + o_ + float2(1, 1)), smoothstep(0.0, 1.0, frac(q_).x)), smoothstep(0.0, 1.0, frac(q_).y)))
if (w.x + w.w > 0.003 || w.y > 0.005)
{
    // walls only get wet where rain drives onto them; streaks run down
    float streak = BLY_H(float2(floor(p.x * 3.0 + p.y * 3.0), 7.0));
    float wet = saturate(w.x) * lerp(0.25 + 0.35 * streak, 1.0, up);
    bc *= lerp(1.0, 0.5, wet * Por);
    r = lerp(r, r * 0.3 + 0.08, wet * Gls);   // a water film makes asphalt glossy; wet grass and soil stay rough
    n = normalize(lerp(n, float3(0, 0, 1), wet * 0.4));

    // rain ripples: a ring per drop, random cell centres and phases (shared by puddles and floodwater)
    float2 nr = 0;
    float water = 0.0;
    if (VN.z > 0.97 && Pud > 0.0)
    {
        float low = BLY_VN(p.xy / 4.3, 0.0) * 0.6 + BLY_VN(p.xy / 1.4, 17.0) * 0.4;
        float4 fl = FT.SampleLevel(FTSampler, uv, 0);
        // puddles in the low spots of the surface: even a soaked street keeps its crown and high spots dry; on open ground
        // they gather in the low flats (T_WorldFlood R)
        float fill = saturate(w.y) * Pud * lerp(1.0, 0.25 + 0.75 * fl.r, saturate(1.0 - Gls));
        float depth = saturate((fill * 0.34 - low) * 10.0);
        // floodwater: rises from the lowest ground as the standing water grows past the puddle stage
        float level = saturate((w.y - 1.0) * 0.5);
        float fdep = 0.0, fband = 0.0;
        if (level > 0.0)
        {
            float edge = BLY_VN(p.xy / 23.0, 41.0) * 0.6 + low * 0.4;
            float f = (fl.r - (1.0 - level * 0.6)) * 7.0 + (edge - 0.5) * 0.35;
            fdep = saturate(f * 3.0);
            fband = saturate(1.0 + f * 4.0) * (1.0 - fdep);    // soaked, muddy margin around the water
        }
        bc = lerp(bc, bc * 0.55, fband);
        r = lerp(r, 0.12, fband);
        water = max(depth, fdep);
        if (water > 0.0)
        {
            if (w.z > 0.02)
            {
                float2 rp = p.xy / 0.32;
                float2 c0 = floor(rp);
                for (int j = -1; j <= 1; j++)
                for (int i = -1; i <= 1; i++)
                {
                    float2 cell = c0 + float2(i, j);
                    float h1 = BLY_H(cell), h2 = BLY_H(cell + 31.7), h3 = BLY_H(cell + 71.3);
                    if (h3 > w.z * 1.3) continue;
                    float2 ctr = cell + float2(h1, h2);
                    float ph = frac(Tm * 1.3 + h1 * 7.0);
                    float2 d = rp - ctr;
                    float dist = length(d);
                    float ring = dist - ph * 1.1;
                    float wave = sin(ring * 25.0) * saturate(1.0 - abs(ring) * 5.0) * (1.0 - ph) * (1.0 - ph);
                    nr += d / max(dist, 1e-3) * wave;
                }
            }
            // puddles: dark water over the asphalt, reflecting the grey sky
            bc = lerp(bc, bc * 0.35, depth);
            r = lerp(r, 0.035, depth);
            n = normalize(lerp(n, float3(nr * 0.6, 1.0), depth));
            if (fdep > 0.0)
            {
                // floodwater: brown with silt, slowly drifting swirls and a few clumps of foam and debris
                float2 fq = p.xy / 5.0 + float2(Tm * 0.05, Tm * 0.031);
                float sw1 = BLY_VN(fq, 3.0), sw2 = BLY_VN(fq * 2.7 + 13.0, 9.0);
                float3 mud = lerp(float3(0.150, 0.112, 0.068), float3(0.215, 0.165, 0.100), sw1 * 0.6 + sw2 * 0.4);   // silty, opaque
                float foam = saturate((BLY_VN(p.xy / 1.3 + Tm * 0.08, 77.0) - 0.82) * 6.0) * saturate(1.0 - fdep * 1.3 + 0.4);
                bc = lerp(bc, lerp(mud, float3(0.55, 0.52, 0.45), foam), fdep);
                r = lerp(r, lerp(0.07 + 0.08 * w.z, 0.45, foam), fdep);   // rain roughens the surface
                float2 fn = (float2(BLY_VN(fq * 1.9, 5.0), BLY_VN(fq * 1.9, 8.0)) - 0.5) * 0.12;
                n = normalize(lerp(n, float3(nr * 0.5 + fn, 1.0), fdep));
            }
        }
    }
    // hail: white pellets lying on surfaces that face the sky, thicker where it piled up (melts away in floodwater)
    if (w.w > 0.003)
    {
        float2 hp = floor(p.xy / 0.012);
        float pel = BLY_H(hp);
        float cover = saturate((w.w * 1.4 - (1.0 - up))) * up * (1.0 - water);
        float h = saturate((w.w * 1.1 - pel * 0.95) * 4.0) * cover * 0.8;
        bc = lerp(bc, float3(0.70, 0.73, 0.76), h);
        r = lerp(r, 0.4, h);
        n = normalize(lerp(n, float3(0, 0, 1), h * 0.5));
    }
}
#undef BLY_VN
WR = r;
WN = n;
return bc;
"""


def add_wet(m, expr, link, bc, rough, normal, por, pud, x=-150, y=0, gls=1.0):
    """bc/rough/normal: (expression, output name) or None (normal None = flat). Returns the Custom node:
    "" = base colour, "WR" = roughness, "WN" = tangent-space normal."""
    c = expr(m, unreal.MaterialExpressionCustom, x, y, code=WET_HLSL,
             output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, description="Wet")
    ins = []
    for nm in ("BC", "R", "N", "WP", "VN", "WT", "FT", "Tm", "Por", "Pud", "Gls"):
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", nm)
        ins.append(ci)
    c.set_editor_property("inputs", ins)
    outs = []
    for nm, t in (("WR", unreal.CustomMaterialOutputType.CMOT_FLOAT1), ("WN", unreal.CustomMaterialOutputType.CMOT_FLOAT3)):
        co = unreal.CustomOutput()
        co.set_editor_property("output_name", nm)
        co.set_editor_property("output_type", t)
        outs.append(co)
    c.set_editor_property("additional_outputs", outs)
    link(bc[0], bc[1], c, "BC")
    link(rough[0], rough[1], c, "R")
    if normal is None:
        normal = (expr(m, unreal.MaterialExpressionConstant3Vector, x - 300, y + 120, constant=unreal.LinearColor(0, 0, 1, 1)), "")
    link(normal[0], normal[1], c, "N")
    link(expr(m, unreal.MaterialExpressionWorldPosition, x - 300, y + 180), "", c, "WP")
    link(expr(m, unreal.MaterialExpressionVertexNormalWS, x - 300, y + 240), "", c, "VN")
    rt = EAL.load_asset(RT_PATH)
    if rt is None:
        raise RuntimeError("missing " + RT_PATH + " (run Tools/weather/ue_weather_build.py first)")
    link(expr(m, unreal.MaterialExpressionTextureObject, x - 300, y + 300, texture=rt), "", c, "WT")
    ft = EAL.load_asset(FLOOD_PATH)
    if ft is None:
        raise RuntimeError("missing " + FLOOD_PATH + " (run Tools/world/gen_flood.py and WORLD_STEPS=flood first)")
    link(expr(m, unreal.MaterialExpressionTextureObject, x - 300, y + 330, texture=ft), "", c, "FT")
    link(expr(m, unreal.MaterialExpressionTime, x - 300, y + 360), "", c, "Tm")
    link(expr(m, unreal.MaterialExpressionConstant, x - 300, y + 420, r=por), "", c, "Por")
    link(expr(m, unreal.MaterialExpressionConstant, x - 300, y + 480, r=pud), "", c, "Pud")
    link(expr(m, unreal.MaterialExpressionConstant, x - 300, y + 540, r=gls), "", c, "Gls")
    return c
