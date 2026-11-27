"""Imports the illustrated art (Tools/intro/make_art.py) into /Game/UI/Textures."""
import glob
import os
import unreal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
files = [os.path.join(ROOT, "RawAssets", "Textures", n + ".png") for n in
         ("T_Art_Lobby", "T_Art_Story", "T_Art_Multiplayer")]
files += sorted(glob.glob(os.path.join(ROOT, "RawAssets", "Textures", "T_Load_*.png")))
tasks = []
for f in files:
    t = unreal.AssetImportTask()
    t.filename = f
    t.destination_path = "/Game/UI/Textures"
    t.destination_name = os.path.splitext(os.path.basename(f))[0]
    t.automated = True
    t.replace_existing = True
    t.save = False
    tasks.append(t)
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
for f in files:
    n = os.path.splitext(os.path.basename(f))[0]
    path = f"/Game/UI/Textures/{n}"
    tex = unreal.EditorAssetLibrary.load_asset(path)
    if tex is None:
        unreal.log_error(f"Blyskuch art: failed {path}")
        continue
    tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
    tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
    tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    tex.set_editor_property("never_stream", True)
    tex.set_editor_property("srgb", True)
    unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
    unreal.log(f"Blyskuch art: {path}")
