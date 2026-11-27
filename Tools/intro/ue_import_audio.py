"""Imports the cinematic sounds (Tools/gen_audio_cine.py) into /Game/Audio.

  UnrealEditor-Cmd.exe Blyskuch.uproject -run=pythonscript -script="<abs>/Tools/intro/ue_import_audio.py"
"""
import os
import unreal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
AUD = os.path.join(ROOT, "RawAssets", "Audio")
NAMES_ALL = ["S_IntroScore", "S_MenuMusic", "S_ThunderStrike", "S_ThunderDistant_01", "S_ThunderDistant_02",
         "S_LogoHit", "S_RainLoop", "S_Engine_Loop", "S_CarCrash", "S_GlassBreak", "S_BodyThud"]
# AUDIO_NAMES = comma list to import only those
NAMES = [n for n in os.environ.get("AUDIO_NAMES", ",".join(NAMES_ALL)).split(",") if n]
LOOPS = {"S_RainLoop", "S_MenuMusic", "S_Engine_Loop"}

tasks = []
for n in NAMES:
    t = unreal.AssetImportTask()
    t.filename = os.path.join(AUD, n + ".wav")
    t.destination_path = "/Game/Audio"
    t.destination_name = n
    t.automated = True
    t.replace_existing = True
    t.save = False
    tasks.append(t)
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
for n in NAMES:
    path = f"/Game/Audio/{n}"
    snd = unreal.EditorAssetLibrary.load_asset(path)
    if snd is None:
        unreal.log_error(f"Blyskuch audio: failed {path}")
        continue
    snd.set_editor_property("looping", n in LOOPS)
    unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
    unreal.log(f"Blyskuch audio: {path} loop={n in LOOPS}")
