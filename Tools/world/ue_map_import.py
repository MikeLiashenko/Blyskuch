"""Re-import the rendered map (RawAssets/World/T_WorldMap.png) as /Game/World/Textures/T_WorldMap.

UnrealEditor-Cmd.exe Blyskuch.uproject -run=pythonscript -script=Tools/world/ue_map_import.py -unattended -nop4 -nosplash
8192 px with mipmaps (the map screen shows it at ~900 px, the minimap zooms in to ~200 texels across), BC1, never streamed.
"""
import os
import traceback

import unreal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EAL = unreal.EditorAssetLibrary
PATH = "/Game/World/Textures/T_WorldMap"


def log(m):
    unreal.log_warning("MAP: " + m)


def main():
    try:
        t = unreal.AssetImportTask()
        t.filename = os.path.join(ROOT, "RawAssets", "World", "T_WorldMap.png")
        t.destination_path = "/Game/World/Textures"
        t.destination_name = "T_WorldMap"
        t.automated = True
        t.replace_existing = True
        t.save = False
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
        tex = EAL.load_asset(PATH)
        tex.set_editor_property("srgb", True)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
        tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
        tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_SIMPLE_AVERAGE)
        tex.set_editor_property("never_stream", True)
        tex.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
        tex.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
        tex.set_editor_property("max_texture_size", 8192)
        EAL.save_asset(PATH, only_if_is_dirty=False)
        log("T_WorldMap imported")
        log("DONE")
    except Exception:
        log("FAILED\n" + traceback.format_exc())


main()
