"""Exports the hand-made city (Tools/city builders) to FBX for Unreal + a catalog for the runtime placer.

  blender -b --factory-startup -P Tools/city/export_ue.py -- [filter=substr] [list]

Output: RawAssets/City/Export/<Part>.fbx, RawAssets/City/Export/catalog.json, materials.json.

Conventions (match Tools/world/*):
  * Lot buildings: pivot = centre of the street facade at ground level, street facade looks along +X (UE +X).
    Builders use front = -Y at y = 0, so geometry is shifted to the facade centre and turned +90 deg.
  * Special sites keep their own origin (also turned +90 deg so the main front looks along +X).
  * Blender FBX (-Z forward, Y up, FBX_SCALE_UNITS) -> UE (x, -y, z) in cm.
  * Objects sharing one mesh (tower floors, cars, palms) become a separate part with instance transforms.
  * Faces with the "Glass" material go to a separate <Part>_Glass mesh (translucent, non-Nanite in UE).
"""
import json
import math
import os
import sys
import traceback

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mats  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "RawAssets", "City", "Export")
ARGS = dict(a.split("=", 1) if "=" in a else (a, "1") for a in (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
FILTER = ARGS.get("filter", "")
os.makedirs(OUT, exist_ok=True)

GLASS = {"Glass"}

# ------------------------------------------------------------------------------------------- material recorder
MATDEF = {}


def _wrap(kind, fn):
    def w(name, *a, **k):
        MATDEF[name] = dict(kind=kind, args=[list(x) if isinstance(x, tuple) else x for x in a],
                            kw={kk: (list(v) if isinstance(v, tuple) else v) for kk, v in k.items()})
        return fn(name, *a, **k)
    return w


for _k in ("textured", "plain", "wood", "tiles", "emissive", "leaf", "siding", "terrazzo"):
    setattr(mats, _k, _wrap(_k, getattr(mats, _k)))
_glass = mats.glass


def _glass_w(name="Glass", tint=(0.9, 0.95, 0.95)):
    MATDEF[name] = dict(kind="glass", args=[list(tint)], kw={})
    return _glass(name, tint)


mats.glass = _glass_w


def matdef_fallback(m):
    """Material made directly with _new(): read the principled defaults."""
    d = dict(kind="plain", args=[[0.6, 0.6, 0.6]], kw={})
    if not m or not m.use_nodes:
        return d
    for n in m.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            c = n.inputs["Base Color"].default_value
            em = n.inputs["Emission Strength"].default_value
            d = dict(kind="plain", args=[[c[0], c[1], c[2]]], kw=dict(rough=n.inputs["Roughness"].default_value,
                                                                       metal=n.inputs["Metallic"].default_value))
            if em > 0.01:
                e = n.inputs["Emission Color"].default_value
                d = dict(kind="emissive", args=[[e[0], e[1], e[2]], em], kw={})
        if n.type == "EMISSION":
            e = n.inputs["Color"].default_value
            d = dict(kind="emissive", args=[[e[0], e[1], e[2]], n.inputs["Strength"].default_value], kw={})
    if m.name in ("RadarScreen", "MapScreen"):
        d = dict(kind="emissive", args=[[0.1, 0.7, 0.25], 3.0], kw={})
    if m.name == "Container":
        d = dict(kind="plain", args=[[1, 1, 1]], kw=dict(rough=0.55, metal=0.3))
    return d


# ------------------------------------------------------------------------------------------- scene helpers
def reset():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    for me in list(bpy.data.meshes):
        if me.users == 0:
            bpy.data.meshes.remove(me)
    for cu in list(bpy.data.curves):
        if cu.users == 0:
            bpy.data.curves.remove(cu)


def ue_loc(v):
    return [round(v.x * 100.0, 2), round(-v.y * 100.0, 2), round(v.z * 100.0, 2)]


def ue_xf(M):
    loc, rot, sc = M.decompose()
    yaw = -math.degrees(rot.to_euler("XYZ").z)
    return dict(loc=ue_loc(loc), yaw=round(yaw, 3), scale=round(sc.z, 4))


def realize(coll):
    """Convert fonts/curves to meshes; returns visible mesh objects with world matrices applied to parents."""
    obs = [o for o in coll.all_objects if not o.hide_render and o.type in ("MESH", "FONT", "CURVE")]
    bpy.ops.object.select_all(action="DESELECT")
    conv = [o for o in obs if o.type in ("FONT", "CURVE")]
    for o in conv:
        mw = o.matrix_world.copy()
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        no = bpy.data.objects.new(o.name + "_m", me)
        coll.objects.link(no)
        no.matrix_world = mw
        o.hide_render = True
    return [o for o in coll.all_objects if not o.hide_render and o.type == "MESH" and len(o.data.polygons)]


def split_glass(me):
    """Returns (opaque_mesh_or_None, glass_mesh_or_None) copies of me."""
    gi = {i for i, m in enumerate(me.materials) if m and m.name in GLASS}
    if not gi:
        return me, None
    import bmesh
    out = []
    for keep_glass in (False, True):
        bm = bmesh.new()
        bm.from_mesh(me)
        kill = [f for f in bm.faces if (f.material_index in gi) != keep_glass]
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        if not bm.faces:
            bm.free()
            out.append(None)
            continue
        nm = me.copy()
        bm.to_mesh(nm)
        bm.free()
        out.append(nm)
    return out[0], out[1]


def export_mesh(name, items):
    """items: list of (mesh, matrix) joined into one object at the given transforms (already pivot space)."""
    bpy.ops.object.select_all(action="DESELECT")
    tmp = []
    for me, M in items:
        o = bpy.data.objects.new(name + "_t", me.copy())
        bpy.context.scene.collection.objects.link(o)
        o.matrix_world = M
        tmp.append(o)
    if not tmp:
        return 0
    for o in tmp:
        o.select_set(True)
    bpy.context.view_layer.objects.active = tmp[0]
    if len(tmp) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    ob.name = name
    ob.data.name = name
    ca = ob.data.color_attributes.get("Col")
    if ca:
        ob.data.color_attributes.active_color = ca
        ob.data.color_attributes.render_color_index = list(ob.data.color_attributes).index(ca)
    # triangulate here: UE fans concave / non-planar n-gons differently from Blender (shards on planes, hangars)
    ngons = sum(1 for p in ob.data.polygons if len(p.vertices) > 4)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.to_mesh(ob.data)
    bm.free()
    NGONS[name] = ngons
    tris = len(ob.data.polygons)
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, name + ".fbx"), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             mesh_smooth_type="FACE", add_leaf_bones=False, bake_anim=False, axis_forward="-Z", axis_up="Y",
                             colors_type="SRGB", use_mesh_modifiers=True)
    me = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.meshes.remove(me)
    return tris


USED_MATS = set()
NGONS = {}


def evmesh(o):
    if not o.modifiers:
        return o.data
    dg = bpy.context.evaluated_depsgraph_get()
    return bpy.data.meshes.new_from_object(o.evaluated_get(dg))


LEAVES = {}


def door_leaf(rec):
    """Stand-alone mesh of an exterior door leaf (kit.record_door): hinge edge at the origin, width along +x,
    outside towards -y (UE +Y), bottom at z 0. Same leaves are shared between buildings."""
    import hashlib
    import house
    import house_spanish
    from house_spanish import Op
    from kit import MB
    # the leaf's shape only (the opening moved to t = 0, z = 0): equal doors share one mesh
    a, b, oz0, oz1, arch = rec["leaf"]["o"]
    lf = dict(rec["leaf"], o=[0.0, round(b - a, 3), 0.0, round(oz1 - oz0, 3), round(arch, 3)])
    if "tint" in lf:
        lf["tint"] = [round(c, 3) for c in lf["tint"]]
    key = json.dumps(lf, sort_keys=True)
    if key in LEAVES:
        return LEAVES[key]
    name = "SM_DoorLeaf_" + hashlib.md5(key.encode()).hexdigest()[:8]
    t0, z0, ng = rec["t0"] - a, rec["z0"] - oz0, rec["ng"]

    def F(t, n, z):
        return (t - t0, n - ng, z - z0)

    o = Op(lf["o"][0], lf["o"][1], lf["o"][2], lf["o"][3], arch=lf["o"][4], kind="door")
    mb = MB(name)
    if lf["fn"] == "entry":
        house_spanish.entry_door(mb, F, o, ng, leaf_only=True)
    else:
        house.panel_door(mb, F, o, ng, tuple(lf["tint"]), modern=lf.get("modern", False), leaf_only=True)
    ob = mb.build(bpy.context.scene.collection, bevel=0.003)
    me = evmesh(ob)
    for m in me.materials:
        if m:
            USED_MATS.add(m.name)
    export_mesh(name, [(me, Matrix.Identity(4))])
    bpy.data.objects.remove(ob, do_unlink=True)
    LEAVES[key] = name
    print(f"DOOR LEAF {name} {lf['fn']}", flush=True)
    return name


def export_variant(name, coll, pivot, lights, extra):
    obs = realize(coll)
    # exterior doors recorded by the builders (kit.DOOR_REC): leaf mesh + hinge (p0), far edge (p1), a point inside (pn)
    doors = []
    for o in obs:
        if "doors" not in o.keys():
            continue
        M = pivot @ o.matrix_world
        for d in json.loads(o["doors"]):
            doors.append(dict(leaf=door_leaf(d), p0=ue_loc(M @ Vector(d["p0"])), p1=ue_loc(M @ Vector(d["p1"])),
                              pn=ue_loc(M @ Vector(d["pn"]))))
    groups = {}
    for o in obs:
        groups.setdefault(o.data.name, []).append(o)
    main, parts, tris = [], [], 0
    k = 0
    for key, olist in groups.items():
        for o in olist:
            for m in o.data.materials:
                if m:
                    USED_MATS.add(m.name)
        if len(olist) == 1:
            main.append((evmesh(olist[0]), pivot @ olist[0].matrix_world))
            continue
        # shared mesh -> instanced part (mesh in its own space)
        me = evmesh(olist[0])
        op, gl = split_glass(me)
        pname = f"{name}__{k}"
        k += 1
        xfs = [ue_xf(pivot @ o.matrix_world) for o in olist]
        if op is not None:
            tris += export_mesh(pname, [(op, Matrix.Identity(4))]) * len(olist)
            parts.append(dict(mesh=pname, glass=False, xf=xfs))
        if gl is not None:
            export_mesh(pname + "_Glass", [(gl, Matrix.Identity(4))])
            parts.append(dict(mesh=pname + "_Glass", glass=True, xf=xfs))
    op_items, gl_items = [], []
    for me, M in main:
        op, gl = split_glass(me)
        if op is not None:
            op_items.append((op, M))
        if gl is not None:
            gl_items.append((gl, M))
    ident = [dict(loc=[0, 0, 0], yaw=0.0, scale=1.0)]
    if op_items:
        tris += export_mesh(name, op_items)
        parts.insert(0, dict(mesh=name, glass=False, xf=ident))
    if gl_items:
        export_mesh(name + "_Glass", gl_items)
        parts.insert(1, dict(mesh=name + "_Glass", glass=True, xf=ident))
    lts = []
    for lt in lights or []:
        p = pivot @ Vector(lt[0])
        tag = lt[2] if len(lt) > 2 else None
        col = (1.0, 0.05, 0.03) if tag == "WarnRed" else ((0.85, 0.92, 1.0) if tag == "Cool" else (1.0, 0.86, 0.68))
        lts.append(ue_loc(p) + [round(float(lt[1]), 1)] + list(col))
    # bounds in UE space from the opaque geometry
    lo, hi = Vector((1e9, 1e9, 1e9)), Vector((-1e9, -1e9, -1e9))
    for o in obs:
        M = pivot @ o.matrix_world
        for c in o.bound_box:
            w = M @ Vector(c)
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    entry = dict(name=name, parts=parts, lights=lts, tris=tris, doors=doors,
                 bounds=[round(lo.x * 100, 1), round(-hi.y * 100, 1), round(lo.z * 100, 1), round(hi.x * 100, 1), round(-lo.y * 100, 1),
                         round(hi.z * 100, 1)])
    entry.update(extra)
    print(f"EXPORT {name}: parts={len(parts)} tris={tris} lights={len(lts)} doors={len(doors)}", flush=True)
    return entry


def lot_pivot(obs):
    """Facade centre (x) at y=0, turned so -Y (front) -> +X."""
    xs = []
    for o in obs:
        if o.type not in ("MESH",) or o.hide_render:
            continue
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            xs.append(w.x)
    cx = (min(xs) + max(xs)) / 2 if xs else 0.0
    return Matrix.Rotation(math.radians(90.0), 4, "Z") @ Matrix.Translation((-cx, 0.0, 0.0))


# ------------------------------------------------------------------------------------------- variants
def V(name, kinds, fn, special=None, z0=0.0, center=False, drop=(), floors=None):
    return dict(name=name, kinds=kinds, fn=fn, special=special, z0=z0, center=center, drop=drop, floors=floors)


def variants():
    import airport
    import block
    import campus
    import civic
    import deco
    import farm
    import house
    import pier
    import port
    import roadside
    import stadium
    import tower
    import weather
    from kit import rng

    out = []
    # houses (lot kind "house", ~21 x 48 m lots)
    for st, seeds in (("spanish", (1, 2, 3, 4)), ("monterey", (1, 2)), ("ranch", (1, 2)), ("modern", (1, 2, 3)), ("farm", (1,))):
        for s in seeds:
            out.append(V(f"SM_House_{st}_{s}", ["house"], lambda c, st=st, s=s: house.build(c, st, s)))
    # shop / apartment blocks
    for st, s, W, fl, kinds in (("mission", 1, 14.5, 2, ["deco", "apartment"]), ("mission", 2, 19.0, 3, ["deco", "apartment", "midrise"]),
                                ("modern", 3, 19.0, 4, ["deco", "apartment", "midrise"]), ("mission", 4, 24.0, 3, ["apartment", "midrise"]),
                                ("modern", 5, 24.0, 5, ["apartment", "midrise"]), ("mission", 6, 29.0, 4, ["apartment", "midrise"]),
                                ("modern", 7, 29.0, 3, ["apartment", "midrise", "deco"]), ("modern", 8, 38.0, 6, ["apartment", "midrise"])):
        out.append(V(f"SM_Block_{st}_{s}", kinds, lambda c, st=st, s=s, W=W, fl=fl: block.build(c, st, s, W=W, floors=fl), floors=fl))
    # Northfield panel housing (lot kind "panel"): slabs of 2-6 entrance sections, 16-storey point towers
    import panel
    for fl, secs in ((5, (2, 4, 6)), (9, (2, 4, 5, 6)), (12, (4, 5, 6))):
        for k, sc in enumerate(secs):
            sd = (fl * 7 + sc * 3 + k) % 6
            out.append(V(f"SM_Panel_{fl}_{sc}", ["panel"], lambda c, fl=fl, sc=sc, sd=sd: panel.build(c, "slab", sd, floors=fl, sections=sc),
                         floors=fl))
    for sd in (0, 3):
        out.append(V(f"SM_PanelPoint_{sd}", ["panel"], lambda c, sd=sd: panel.build(c, "point", sd, floors=16), floors=16))
    # town trees (Trees in Lots.bin, kind "tree": floors = species index, seed picks the variant; origin = trunk base)
    import palm
    import trees
    for sp in trees.SPECIES:
        for sd in (1, 2, 3):
            out.append(V(f"SM_Tree_{sp}_{sd}", ["tree"], lambda c, sp=sp, sd=sd: (trees.make_mats(), trees.build(c, sp, sd))[1], special="tree"))
    for sd in (1, 2):
        out.append(V(f"SM_Tree_palmfan_{sd}", ["tree"], lambda c, sd=sd: [palm.fan("PalmFan", c, seed=10 + sd, h=14.0 + sd * 2.0)], special="tree"))
        out.append(V(f"SM_Tree_palmqueen_{sd}", ["tree"], lambda c, sd=sd: [palm.queen("PalmQueen", c, seed=20 + sd, h=7.5 + sd)], special="tree"))
    # art deco hotels (lot kind "deco", Ocean Drive)
    for k, sd in enumerate((3, 1, 6, 2, 8, 5, 4)):
        out.append(V(f"SM_Deco_{k}", ["deco", "hotel"], lambda c, sd=sd, k=k: deco.build(c, sd, palette=k, name=deco.NAMES[k])))
    # towers
    for st, s, fl in (("curtain", 1, 14), ("frame", 2, 20), ("ribbon", 3, 26), ("curtain", 4, 34), ("frame", 5, 44), ("ribbon", 6, 56),
                      ("curtain", 7, 70)):
        out.append(V(f"SM_Tower_{st}_{fl}", ["office", "tower", "condo", "hotel", "midrise"],
                     lambda c, st=st, s=s, fl=fl: tower.build(c, st, s, floors=fl), floors=fl))
    # warehouse
    out.append(V("SM_Warehouse_0", ["warehouse"], lambda c: (lambda r: (r[0], r[1], {}))(port.warehouse(c, "Warehouse", 70.0, 40.0, 12.0, rng(5))),
                 z0=port.ZQ))
    # special sites (own origin)
    out.append(V("SM_Airport", [], lambda c: airport.build(c, 1), special="airport", drop=("Airfield",)))
    out.append(V("SM_Stadium", [], lambda c: stadium.build(c, 1), special="stadium"))
    out.append(V("SM_Hospital", [], lambda c: (campus.make_mats(), campus.hospital(c))[1], special="hospital"))
    out.append(V("SM_School", [], lambda c: (campus.make_mats(), campus.school(c))[1], special="school"))
    out.append(V("SM_FireStation", [], lambda c: civic.fire_station(c, 1, 7), special="fire"))
    out.append(V("SM_PoliceStation", [], lambda c: civic.police_station(c, 1), special="police"))
    out.append(V("SM_WeatherStation", [], lambda c: weather.site(c), special="weather"))
    out.append(V("SM_Pier", [], lambda c: pier.build(c, seed=1), special="pier"))
    out.append(V("SM_Port", [], lambda c: port.build(c, 2), special="port", drop=("PortWater",)))
    out.append(V("SM_GasStation", [], lambda c: roadside.gas_station(c, rng(3)), special="gas"))
    out.append(V("SM_Motel", [], lambda c: roadside.motel(c, rng(4)), special="motel"))
    out.append(V("SM_Diner", [], lambda c: roadside.diner(c, rng(5)), special="diner"))
    out.append(V("SM_Barn", [], lambda c: farm.barn(c, "Barn", rng(6)), special="barn"))
    import hero
    out.append(V("SM_HeroHouse", [], lambda c: hero.build(c), special="hero"))
    return out


def unpack(res):
    """Builders return obs | (obs, lights, info) | (obs, lights)."""
    if isinstance(res, tuple):
        lights = res[1] if len(res) > 1 and isinstance(res[1], list) else []
        info = res[2] if len(res) > 2 and isinstance(res[2], dict) else {}
        return lights, info
    return [], {}


def main():
    import kit
    kit.DOOR_REC = True     # exterior doors become separate swinging leaves in the game
    mats.make_all()
    cat_path = os.path.join(OUT, "catalog.json")
    catalog = json.load(open(cat_path)) if (FILTER and os.path.exists(cat_path)) else {"buildings": []}
    keep = {b["name"]: b for b in catalog["buildings"]}
    for v in variants():
        if FILTER and not any(f and f in v["name"] for f in FILTER.split(",")):
            continue
        if "list" in ARGS:
            print("VARIANT", v["name"])
            continue
        reset()
        coll = bpy.data.collections.new(v["name"])
        bpy.context.scene.collection.children.link(coll)
        try:
            res = v["fn"](coll)
            lights, info = unpack(res)
            for o in list(coll.all_objects):
                if any(o.name.startswith(d) for d in v["drop"]):
                    o.hide_render = True
            if v["z0"]:
                for o in coll.all_objects:
                    if o.parent is None:
                        o.location.z -= v["z0"]
                lights = [((p[0][0], p[0][1], p[0][2] - v["z0"]),) + tuple(p[1:]) for p in lights]
            bpy.context.view_layer.update()
            if v["special"]:
                pivot = Matrix.Rotation(math.radians(90.0), 4, "Z")
            else:
                pivot = lot_pivot(list(coll.all_objects))
            extra = dict(kinds=v["kinds"], special=v["special"], floors=v.get("floors"))
            keep[v["name"]] = export_variant(v["name"], coll, pivot, lights, extra)
        except Exception:
            traceback.print_exc()
            print("FAILED", v["name"], flush=True)
    # material table for UE
    allm = dict(json.load(open(os.path.join(OUT, "materials.json")))) if (FILTER and os.path.exists(os.path.join(OUT, "materials.json"))) else {}
    for n in USED_MATS:
        allm[n] = MATDEF.get(n) or matdef_fallback(bpy.data.materials.get(n))
    json.dump(allm, open(os.path.join(OUT, "materials.json"), "w"), indent=1)
    catalog["buildings"] = list(keep.values())
    json.dump(catalog, open(cat_path, "w"))
    print("CATALOG", len(catalog["buildings"]), "materials", len(allm), flush=True)
    json.dump(NGONS, open(os.path.join(OUT, "ngons.json"), "w"), indent=0)


if __name__ == "__main__":
    main()
