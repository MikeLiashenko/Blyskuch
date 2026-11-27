"""Imports generated textures/sounds into the Blyskuch project and creates the MainMenu map.

Run (editor must be closed):
  UnrealEditor-Cmd.exe Blyskuch.uproject -run=pythonscript -script="<abs path>/Tools/ue_import.py"
"""
import glob
import os

import unreal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TEX_DIR = os.path.join(ROOT, "RawAssets", "Textures")
AUD_DIR = os.path.join(ROOT, "RawAssets", "Audio")
LOOPS = {"S_RainLoop", "S_MenuMusic"}


def import_files(files, dest):
    tasks = []
    for f in files:
        t = unreal.AssetImportTask()
        t.filename = f
        t.destination_path = dest
        t.destination_name = os.path.splitext(os.path.basename(f))[0]
        t.automated = True
        t.replace_existing = True
        t.save = False
        tasks.append(t)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    return [os.path.splitext(os.path.basename(f))[0] for f in files]


def setup_textures():
    names = import_files(sorted(glob.glob(os.path.join(TEX_DIR, "*.png"))), "/Game/UI/Textures")
    for n in names:
        path = f"/Game/UI/Textures/{n}"
        tex = unreal.EditorAssetLibrary.load_asset(path)
        if tex is None:
            unreal.log_error(f"Blyskuch import: failed {path}")
            continue
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_EDITOR_ICON)
        tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
        tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
        tex.set_editor_property("never_stream", True)
        tex.set_editor_property("srgb", True)
        unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
        unreal.log(f"Blyskuch import: texture {path}")


def setup_audio():
    names = import_files(sorted(glob.glob(os.path.join(AUD_DIR, "*.wav"))), "/Game/Audio")
    for n in names:
        path = f"/Game/Audio/{n}"
        snd = unreal.EditorAssetLibrary.load_asset(path)
        if snd is None:
            unreal.log_error(f"Blyskuch import: failed {path}")
            continue
        snd.set_editor_property("looping", n in LOOPS)
        unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
        unreal.log(f"Blyskuch import: sound {path} loop={n in LOOPS}")


def make_map():
    path = "/Game/Maps/MainMenu"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.log("Blyskuch import: map exists")
        return
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ok = les.new_level(path)
    if ok:
        les.save_current_level()
        unreal.log("Blyskuch import: created MainMenu map")
    else:
        world = unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
        unreal.EditorLoadingAndSavingUtils.save_map(world, path)
        unreal.log("Blyskuch import: created MainMenu map (fallback)")


setup_textures()
setup_audio()
make_map()
unreal.log("Blyskuch import: DONE")
