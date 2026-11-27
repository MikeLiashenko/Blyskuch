"""Download CC0 assets from Poly Haven (polyhaven.com) into RawAssets/PolyHaven.
Models: glTF 2k with textures. Textures: diffuse, DX normal, ARM, displacement at 2k (jpg)."""
import json, os, sys, urllib.request, concurrent.futures as cf

ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "RawAssets", "PolyHaven")
UA = {"User-Agent": "blyskuch-asset-fetch"}

MODELS = """fir_tree_01 pine_tree_01 fir_sapling fir_sapling_medium pine_sapling_medium jacaranda_tree island_tree_01
island_tree_02 island_tree_03 tree_small_02 quiver_tree_01 searsia_lucida dead_tree_trunk_02 tree_stump_01
shrub_01 shrub_02 shrub_03 shrub_04 fern_02 wild_rooibos_bush grass_medium_01 grass_medium_02 grass_bermuda_01
dandelion_01 celandine_01 moss_01 boulder_01 rock_07 rock_09 stone_01 rock_face_01 rock_face_02 mountainside
coastal_cliff_01 coastal_cliff_02 coastal_cliff_04 coast_rocks_01 coast_rocks_02 coast_rocks_05 coast_land_rocks_02
namaqualand_boulder_02 namaqualand_cliff_01 rock_moss_set_01 sand_rocks_small_01""".split()

TEXTURES = """aerial_grass_rock aerial_rocks_02 aerial_ground_rock aerial_beach_01 cliff_side rock_06 dry_ground_01
dry_ground_rocks coast_sand_01 snow_02 snow_field_aerial forest_ground_04 forrest_ground_01 forest_leaves_02 gravel_ground_01
mud_cracked_dry_03 brown_mud_leaves_01 grass_path_2 rocky_trail_02 red_sand
asphalt_02 asphalt_04 road_damaged_clean worn_asphalt concrete_pavement concrete_pavers_02 brick_pavement
interlocking_concrete_pavers concrete_tile_facade rectangular_facade_tiles white_stucco beige_wall_001 plastered_wall_02
yellow_plaster_02 brick_wall_02 large_red_bricks painted_brick concrete_wall_004 brushed_concrete grey_roof_tiles
clay_roof_tiles bitumen corrugated_iron metal_plate factory_wall granite_tile_03 terrazzo_tiles
grass_ground leafy_grass sparse_grass withered_grass farm_soil farm_furrows rocky_terrain_02 rock_face_03 mossy_rock
rocks_ground_02 damp_beach_sand_02 sand_01 snow_03 mud_forest leaves_forest_ground rock_ground_02""".split()
TEX_MAPS = {"Diffuse": "diff", "nor_dx": "nor_dx", "arm": "arm", "Displacement": "disp"}

def get(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(path + ".part", "wb") as f:
        f.write(r.read())
    os.replace(path + ".part", path)
    return os.path.getsize(path)

def files(aid):
    with urllib.request.urlopen(urllib.request.Request("https://api.polyhaven.com/files/" + aid, headers=UA), timeout=60) as r:
        return json.load(r)

def jobs():
    out = []
    for m in MODELS:
        try:
            g = files(m)["gltf"]["2k"]["gltf"]
        except Exception as e:
            print("skip model", m, e); continue
        d = os.path.join(ROOT, "models", m)
        out.append((g["url"], os.path.join(d, os.path.basename(g["url"]))))
        for rel, inc in g["include"].items():
            out.append((inc["url"], os.path.join(d, rel)))
    for t in TEXTURES:
        try:
            fs = files(t)
        except Exception as e:
            print("skip tex", t, e); continue
        for key, short in TEX_MAPS.items():
            try:
                u = fs[key]["2k"]["jpg"]["url"]
            except KeyError:
                continue
            out.append((u, os.path.join(ROOT, "textures", t, f"{t}_{short}_2k.jpg")))
    return out

if __name__ == "__main__":
    J = jobs()
    print("files", len(J), flush=True)
    total = 0
    with cf.ThreadPoolExecutor(8) as ex:
        for i, n in enumerate(ex.map(lambda a: get(*a), J)):
            total += n
            if i % 50 == 0: print(i, total // 1048576, "MB", flush=True)
    print("DONE", total // 1048576, "MB")
