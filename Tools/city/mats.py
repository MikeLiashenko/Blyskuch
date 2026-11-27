"""Preview materials (Blender Cycles) for the hand-made city. Slot names are the contract with UE later.

Textures: CC0 Poly Haven sets already in RawAssets/PolyHaven/textures. UVs are world metres (kit.MB),
so 'size' is how many metres one texture tile covers. The "Col" attribute tints per piece.
"""
import os

import bpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PH = os.path.join(ROOT, "RawAssets", "PolyHaven", "textures")


def _img(path, data=False):
    im = bpy.data.images.load(path, check_existing=True)
    if data:
        im.colorspace_settings.name = "Non-Color"
    return im


def _new(name):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return m, nt, bsdf


def _uv(nt, size):
    tc = nt.nodes.new("ShaderNodeUVMap")
    tc.uv_map = "UVMap"
    mp = nt.nodes.new("ShaderNodeMapping")
    s = 1.0 / size
    mp.inputs["Scale"].default_value = (s, s, s)
    nt.links.new(tc.outputs[0], mp.inputs[0])
    return mp.outputs[0]


def _col_attr(nt):
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = "Col"
    return a.outputs["Color"]


def _mul(nt, a, b):
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    m.blend_type = "MULTIPLY"
    m.inputs["Factor"].default_value = 1.0
    nt.links.new(a, m.inputs[6])
    if isinstance(b, tuple):
        m.inputs[7].default_value = b
    else:
        nt.links.new(b, m.inputs[7])
    return m.outputs[2]


def textured(name, tex, size, tint=(1, 1, 1, 1), rough=None, normal=1.0, use_col=True, metal=None):
    m, nt, bsdf = _new(name)
    d = os.path.join(PH, tex)
    vec = _uv(nt, size)
    diff = nt.nodes.new("ShaderNodeTexImage")
    diff.image = _img(os.path.join(d, f"{tex}_diff_2k.jpg"))
    nt.links.new(vec, diff.inputs[0])
    c = _mul(nt, diff.outputs[0], tint)
    if use_col:
        c = _mul(nt, c, _col_attr(nt))
    nt.links.new(c, bsdf.inputs["Base Color"])
    arm = nt.nodes.new("ShaderNodeTexImage")
    arm.image = _img(os.path.join(d, f"{tex}_arm_2k.jpg"), True)
    nt.links.new(vec, arm.inputs[0])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(arm.outputs[0], sep.inputs[0])
    if rough is None:
        nt.links.new(sep.outputs[1], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = rough
    if metal is None:
        nt.links.new(sep.outputs[2], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Metallic"].default_value = metal
    nor = nt.nodes.new("ShaderNodeTexImage")
    nor.image = _img(os.path.join(d, f"{tex}_nor_dx_2k.jpg"), True)
    nt.links.new(vec, nor.inputs[0])
    # DirectX normal -> OpenGL: flip green
    sp = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(nor.outputs[0], sp.inputs[0])
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(sp.outputs[1], inv.inputs[1])
    cb = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(sp.outputs[0], cb.inputs[0])
    nt.links.new(inv.outputs[0], cb.inputs[1])
    nt.links.new(sp.outputs[2], cb.inputs[2])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.uv_map = "UVMap"
    nm.inputs["Strength"].default_value = normal
    nt.links.new(cb.outputs[0], nm.inputs["Color"])
    nt.links.new(nm.outputs[0], bsdf.inputs["Normal"])
    return m


def plain(name, color, rough=0.5, metal=0.0, use_col=True, bump=0.0, bump_scale=40.0, coat=0.0):
    m, nt, bsdf = _new(name)
    c = color if len(color) == 4 else (*color, 1.0)
    if use_col:
        nt.links.new(_mul(nt, _col_attr(nt), c), bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = c
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if coat:
        bsdf.inputs["Coat Weight"].default_value = coat
    if bump:
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = bump_scale
        nz.inputs["Detail"].default_value = 8.0
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        bp.inputs["Distance"].default_value = 0.002
        nt.links.new(nz.outputs[0], bp.inputs["Height"])
        nt.links.new(bp.outputs[0], bsdf.inputs["Normal"])
    return m


def wood(name, c1, c2, planks=None, rough=0.45, coat=0.2):
    """Procedural wood grain; planks=(length, width) adds a plank floor pattern with per-plank tone."""
    m, nt, bsdf = _new(name)
    vec = _uv(nt, 1.0)
    st = nt.nodes.new("ShaderNodeMapping")
    st.inputs["Scale"].default_value = (0.5, 22.0, 1.0)
    nt.links.new(vec, st.inputs[0])
    grain = nt.nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 1.6
    grain.inputs["Detail"].default_value = 6.0
    grain.inputs["Roughness"].default_value = 0.55
    nt.links.new(st.outputs[0], grain.inputs["Vector"])
    st2 = nt.nodes.new("ShaderNodeMapping")
    st2.inputs["Scale"].default_value = (0.25, 3.0, 1.0)
    nt.links.new(vec, st2.inputs[0])
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Y"
    wave.inputs["Scale"].default_value = 3.0
    wave.inputs["Distortion"].default_value = 1.2
    wave.inputs["Detail"].default_value = 2.0
    nt.links.new(st2.outputs[0], wave.inputs[0])
    mixf = nt.nodes.new("ShaderNodeMix")
    mixf.data_type = "FLOAT"
    mixf.inputs[0].default_value = 0.35
    nt.links.new(grain.outputs["Fac"], mixf.inputs[2])
    nt.links.new(wave.outputs["Fac"], mixf.inputs[3])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[1].position = 0.7
    ramp.color_ramp.elements[0].color = (*c1, 1)
    ramp.color_ramp.elements[1].color = (*c2, 1)
    nt.links.new(mixf.outputs[0], ramp.inputs[0])
    col = ramp.outputs[0]
    if planks:
        br = nt.nodes.new("ShaderNodeTexBrick")
        br.offset = 0.37
        br.inputs["Scale"].default_value = 1.0
        br.inputs["Brick Width"].default_value = planks[0]
        br.inputs["Row Height"].default_value = planks[1]
        br.inputs["Mortar Size"].default_value = 0.0025
        br.inputs["Bias"].default_value = 0.0
        br.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1)
        br.inputs["Color2"].default_value = (0.72, 0.68, 0.64, 1)
        br.inputs["Mortar"].default_value = (0.08, 0.06, 0.05, 1)
        nt.links.new(vec, br.inputs[0])
        col = _mul(nt, col, br.outputs["Color"])
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = 0.3
        bp.inputs["Distance"].default_value = 0.002
        nt.links.new(br.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs[0], bsdf.inputs["Normal"])
    col = _mul(nt, col, _col_attr(nt))
    nt.links.new(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Coat Weight"].default_value = coat
    return m


def tiles(name, c1, c2, size, grout=(0.55, 0.52, 0.48), rough=0.35, gap=0.004, checker=False):
    m, nt, bsdf = _new(name)
    vec = _uv(nt, 1.0)
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.offset = 0.0
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value = size
    br.inputs["Row Height"].default_value = size
    br.inputs["Mortar Size"].default_value = gap
    br.inputs["Color1"].default_value = (*c1, 1)
    br.inputs["Color2"].default_value = (*c2, 1)
    br.inputs["Mortar"].default_value = (*grout, 1)
    nt.links.new(vec, br.inputs[0])
    if checker:
        ck = nt.nodes.new("ShaderNodeTexChecker")
        ck.inputs["Scale"].default_value = 0.5 / size
        ck.inputs["Color1"].default_value = (*c1, 1)
        ck.inputs["Color2"].default_value = (*c2, 1)
        nt.links.new(vec, ck.inputs[0])
        nt.links.new(ck.outputs["Color"], br.inputs["Color1"])
        nt.links.new(ck.outputs["Color"], br.inputs["Color2"])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.0
    nt.links.new(vec, nz.inputs[0])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "OVERLAY"
    mix.inputs["Factor"].default_value = 0.25
    nt.links.new(br.outputs["Color"], mix.inputs[6])
    nt.links.new(nz.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.5
    bp.inputs["Distance"].default_value = 0.003
    nt.links.new(br.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs[0], bsdf.inputs["Normal"])
    return m


def glass(name="Glass", tint=(0.9, 0.95, 0.95)):
    m, nt, bsdf = _new(name)
    bsdf.inputs["Base Color"].default_value = (*tint, 1)
    bsdf.inputs["Roughness"].default_value = 0.0
    bsdf.inputs["Transmission Weight"].default_value = 1.0
    bsdf.inputs["IOR"].default_value = 1.45
    return m


def emissive(name, color, strength):
    m, nt, bsdf = _new(name)
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Emission Color"].default_value = (*color, 1)
    bsdf.inputs["Emission Strength"].default_value = strength
    return m


def leaf(name, color, color2=None):
    m, nt, bsdf = _new(name)
    c = _mul(nt, _col_attr(nt), (*color, 1))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.45
    bsdf.inputs["Subsurface Weight"].default_value = 0.0
    bsdf.inputs["Sheen Weight"].default_value = 0.2
    # thin leaves let light through
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    tr.inputs["Color"].default_value = (*(color2 or color), 1)
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.3
    out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    nt.links.new(bsdf.outputs[0], mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m


def siding(name, color, board=0.2, rough=0.55):
    """Painted lap siding: per-board shadow line (saw profile in Z) + bump."""
    m, nt, bsdf = _new(name)
    vec = _uv(nt, 1.0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(vec, sep.inputs[0])
    dv = nt.nodes.new("ShaderNodeMath"); dv.operation = "DIVIDE"; dv.inputs[1].default_value = board
    nt.links.new(sep.outputs[1], dv.inputs[0])
    fr = nt.nodes.new("ShaderNodeMath"); fr.operation = "FRACT"
    nt.links.new(dv.outputs[0], fr.inputs[0])
    shade = nt.nodes.new("ShaderNodeMapRange")
    shade.inputs["From Min"].default_value = 0.0
    shade.inputs["From Max"].default_value = 0.18
    shade.inputs["To Min"].default_value = 0.55
    shade.inputs["To Max"].default_value = 1.0
    nt.links.new(fr.outputs[0], shade.inputs["Value"])
    cc = nt.nodes.new("ShaderNodeCombineColor")
    for i in range(3):
        nt.links.new(shade.outputs[0], cc.inputs[i])
    base = _mul(nt, _col_attr(nt), (*color, 1))
    nt.links.new(_mul(nt, base, cc.outputs[0]), bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.8
    bp.inputs["Distance"].default_value = 0.006
    nt.links.new(fr.outputs[0], bp.inputs["Height"])
    nt.links.new(bp.outputs[0], bsdf.inputs["Normal"])
    return m


def terrazzo(name, base, rough=0.18):
    """Polished terrazzo: tinted base with scattered stone chips of varied colour."""
    m, nt, bsdf = _new(name)
    vec = _uv(nt, 1.0)
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 70.0
    nt.links.new(vec, vor.inputs["Vector"])
    lt = nt.nodes.new("ShaderNodeMath")
    lt.operation = "LESS_THAN"
    lt.inputs[1].default_value = 0.3
    nt.links.new(vor.outputs["Distance"], lt.inputs[0])
    chip = nt.nodes.new("ShaderNodeMix")
    chip.data_type = "RGBA"
    chip.inputs["Factor"].default_value = 0.65
    nt.links.new(vor.outputs["Color"], chip.inputs[6])
    chip.inputs[7].default_value = (0.55, 0.52, 0.5, 1)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(lt.outputs[0], mix.inputs[0])
    nt.links.new(_mul(nt, _col_attr(nt), (*base, 1)), mix.inputs[6])
    nt.links.new(chip.outputs[2], mix.inputs[7])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Coat Weight"].default_value = 0.4
    return m


def make_all():
    textured("Stucco", "white_stucco", 2.5, tint=(1.0, 0.97, 0.92, 1), normal=1.2)
    textured("StuccoTan", "beige_wall_001", 2.5, normal=1.0)
    textured("Plaster", "plastered_wall_02", 3.0, tint=(1.0, 0.98, 0.95, 1), normal=0.35)
    textured("Concrete", "concrete_pavement", 3.0, normal=0.8)
    textured("Asphalt", "asphalt_02", 4.0)
    textured("Lawn", "leafy_grass", 2.0, tint=(0.75, 0.95, 0.55, 1), use_col=False)
    textured("Dirt", "dry_ground_01", 4.0, use_col=False)
    textured("HillDry", "aerial_grass_rock", 90.0, tint=(1.0, 0.85, 0.7, 1), use_col=False)
    plain("Mulch", (0.11, 0.07, 0.045), rough=1.0, bump=0.6, bump_scale=25.0, use_col=False)
    plain("Plastic", (0.5, 0.5, 0.5), rough=0.5)
    leaf("Grass", (0.13, 0.26, 0.05), (0.25, 0.4, 0.05))
    plain("Agave", (0.36, 0.47, 0.42), rough=0.45)
    textured("Granite", "granite_tile_03", 1.2, rough=0.12, normal=0.3)
    textured("Brick", "brick_wall_02", 2.0)
    plain("Clay", (0.62, 0.27, 0.15), rough=0.6, bump=0.25, bump_scale=30.0)
    plain("Paint", (0.86, 0.84, 0.80), rough=0.7)
    plain("TrimWhite", (0.9, 0.89, 0.86), rough=0.35)
    plain("Iron", (0.03, 0.03, 0.03), rough=0.45, metal=0.8)
    plain("Steel", (0.75, 0.75, 0.74), rough=0.22, metal=1.0)
    plain("Chrome", (0.9, 0.9, 0.9), rough=0.05, metal=1.0)
    plain("BlackGloss", (0.01, 0.01, 0.012), rough=0.08, coat=1.0)
    plain("Ceramic", (0.92, 0.92, 0.9), rough=0.08, coat=0.6)
    plain("Fabric", (0.55, 0.52, 0.47), rough=0.95, bump=0.15, bump_scale=600.0)
    plain("FabricDark", (0.12, 0.14, 0.17), rough=0.95, bump=0.15, bump_scale=600.0)
    plain("Linen", (0.9, 0.88, 0.84), rough=0.9, bump=0.1, bump_scale=400.0)
    plain("Leather", (0.32, 0.16, 0.08), rough=0.45, bump=0.1, bump_scale=120.0, coat=0.2)
    plain("Rug", (0.45, 0.2, 0.12), rough=1.0, bump=0.3, bump_scale=300.0)
    plain("Soil", (0.14, 0.09, 0.06), rough=1.0, bump=0.4)
    plain("Mirror", (0.95, 0.95, 0.95), rough=0.0, metal=1.0, use_col=False)
    plain("Canvas", (1, 1, 1), rough=0.8)
    wood("WoodDark", (0.09, 0.045, 0.02), (0.2, 0.1, 0.05), rough=0.5, coat=0.1)
    wood("WoodMid", (0.28, 0.15, 0.07), (0.45, 0.27, 0.13), rough=0.4)
    wood("WoodFloor", (0.26, 0.14, 0.07), (0.42, 0.25, 0.12), planks=(1.4, 0.16), rough=0.3, coat=0.35)
    tiles("Saltillo", (0.62, 0.3, 0.16), (0.55, 0.25, 0.13), 0.33, grout=(0.6, 0.55, 0.48), rough=0.5, gap=0.012)
    tiles("BathTile", (0.92, 0.92, 0.9), (0.88, 0.89, 0.88), 0.3, grout=(0.7, 0.7, 0.68), rough=0.1)
    tiles("Pavers", (0.6, 0.55, 0.48), (0.5, 0.45, 0.4), 0.4, grout=(0.3, 0.28, 0.25), rough=0.8, gap=0.01)
    glass("Glass")
    emissive("LampWarm", (1.0, 0.78, 0.5), 25.0)
    emissive("LampSodium", (1.0, 0.6, 0.28), 6.0)
    emissive("Fire", (1.0, 0.32, 0.05), 6.0)
    emissive("Shade", (1.0, 0.8, 0.55), 0.35)
    emissive("Screen", (0.05, 0.08, 0.12), 0.5)
    leaf("PalmLeaf", (0.16, 0.24, 0.07), (0.3, 0.4, 0.05))
    leaf("PlantLeaf", (0.07, 0.2, 0.05), (0.2, 0.35, 0.05))
    plain("PalmDry", (0.36, 0.27, 0.16), rough=0.8)
    plain("Cabinet", (0.42, 0.47, 0.4), rough=0.45)
    wood("PalmBark", (0.18, 0.15, 0.12), (0.33, 0.29, 0.24), rough=0.9, coat=0.0)
    plain("Shingle", (0.2, 0.19, 0.18), rough=0.9, bump=0.8, bump_scale=90.0)
    plain("Bitumen", (0.16, 0.16, 0.16), rough=0.85, bump=0.4, bump_scale=60.0, use_col=False)
    plain("Gravel", (0.42, 0.4, 0.37), rough=1.0, bump=1.0, bump_scale=140.0, use_col=False)
    plain("FrameBlack", (0.025, 0.025, 0.027), rough=0.35, metal=0.6)
    wood("WoodClad", (0.32, 0.16, 0.07), (0.55, 0.32, 0.16), planks=(3.0, 0.11), rough=0.5, coat=0.05)
    siding("Siding", (0.88, 0.87, 0.83))
    plain("Shutter", (0.9, 0.9, 0.9), rough=0.5)
    emissive("NeonRed", (1.0, 0.08, 0.06), 14.0)
    emissive("NeonPink", (1.0, 0.15, 0.55), 14.0)
    emissive("NeonBlue", (0.15, 0.45, 1.0), 14.0)
    emissive("NeonGreen", (0.2, 1.0, 0.35), 12.0)
    emissive("NeonYellow", (1.0, 0.75, 0.15), 12.0)
    emissive("LampCool", (0.92, 0.96, 1.0), 12.0)
    emissive("FridgeGlow", (0.85, 0.92, 1.0), 2.5)
    plain("Cardboard", (0.55, 0.4, 0.25), rough=0.9, bump=0.2, bump_scale=200.0)
    # downtown towers
    glass("CurtainBlue", (0.55, 0.72, 0.82))
    glass("CurtainGreen", (0.6, 0.8, 0.74))
    glass("CurtainBronze", (0.8, 0.68, 0.55))
    plain("Spandrel", (0.025, 0.04, 0.055), rough=0.04, metal=0.3, coat=1.0, use_col=True)
    plain("Aluminum", (0.62, 0.64, 0.66), rough=0.28, metal=1.0)
    plain("Limestone", (0.8, 0.76, 0.68), rough=0.65, bump=0.12, bump_scale=60.0)
    plain("PanelWhite", (0.86, 0.87, 0.88), rough=0.3, metal=0.4)
    tiles("Marble", (0.85, 0.84, 0.82), (0.78, 0.77, 0.75), 0.9, grout=(0.7, 0.7, 0.68), rough=0.06, gap=0.002)
    plain("Carpet", (0.22, 0.24, 0.27), rough=1.0, bump=0.25, bump_scale=500.0)
    plain("CeilTile", (0.88, 0.88, 0.87), rough=0.9, bump=0.08, bump_scale=200.0)
    emissive("LightPanel", (0.95, 0.97, 1.0), 9.0)
    emissive("WarnRed", (1.0, 0.05, 0.03), 40.0)
    plain("HeliDeck", (0.16, 0.17, 0.17), rough=0.75, bump=0.3, bump_scale=80.0)
    plain("PaintYellow", (0.95, 0.72, 0.05), rough=0.5)
    # farm / roadside
    plain("BarnRed", (0.36, 0.055, 0.035), rough=0.8, bump=0.35, bump_scale=30.0)
    plain("Galv", (0.66, 0.68, 0.69), rough=0.32, metal=1.0, bump=0.15, bump_scale=8.0)
    plain("Hay", (0.72, 0.58, 0.3), rough=1.0, bump=1.0, bump_scale=160.0)
    plain("Straw", (0.82, 0.68, 0.36), rough=1.0, bump=0.6, bump_scale=300.0)
    leaf("CornLeaf", (0.27, 0.38, 0.1), (0.45, 0.55, 0.12))
    plain("Wheat", (0.78, 0.6, 0.26), rough=0.85)
    textured("FarmSoil", "dry_ground_01", 3.0, tint=(0.75, 0.6, 0.48, 1), use_col=False)
    plain("Gravel2", (0.34, 0.31, 0.27), rough=1.0, bump=1.2, bump_scale=90.0, use_col=False)
    plain("Rubber", (0.03, 0.03, 0.03), rough=0.8, bump=0.3, bump_scale=60.0)
    plain("TractorGreen", (0.05, 0.25, 0.06), rough=0.3, coat=0.5)
    plain("TractorRed", (0.55, 0.05, 0.03), rough=0.3, coat=0.5)
    plain("Vinyl", (0.6, 0.04, 0.05), rough=0.35, coat=0.3)
    tiles("Checker", (0.9, 0.9, 0.88), (0.04, 0.04, 0.04), 0.3, grout=(0.5, 0.5, 0.5), rough=0.15, gap=0.002, checker=True)
    plain("WaterPool", (0.1, 0.45, 0.55), rough=0.02, coat=1.0)
    emissive("Billboard", (1.0, 0.95, 0.85), 1.5)
    terrazzo("Terrazzo", (0.93, 0.9, 0.86))
    plain("CarPaint", (1.0, 1.0, 1.0), rough=0.22, metal=0.35, coat=1.0)
    plain("Container", (1.0, 1.0, 1.0), rough=0.55, bump=0.0)
    plain("SignWhite", (0.9, 0.9, 0.88), rough=0.35, use_col=False)
    plain("DecoStucco", (0.8, 0.79, 0.77), rough=0.8, bump=0.12, bump_scale=45.0)
    tiles("GlassBlock", (0.7, 0.82, 0.86), (0.66, 0.78, 0.84), 0.2, grout=(0.9, 0.9, 0.88), rough=0.05, gap=0.01)
    plain("Sand", (0.7, 0.6, 0.45), rough=1.0, bump=0.5, bump_scale=200.0)
    plain("Ocean", (0.01, 0.1, 0.13), rough=0.12, bump=0.35, bump_scale=4.0, use_col=False)
    plain("Plush", (0.6, 0.3, 0.35), rough=0.9, bump=0.1, bump_scale=600.0)
