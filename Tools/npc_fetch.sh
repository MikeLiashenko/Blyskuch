#!/bin/sh
# Downloads the Microsoft Rocketbox avatars / animations used for NPCs (MIT license) into RawAssets/NPC.
set -e
R=https://raw.githubusercontent.com/microsoft/Microsoft-Rocketbox/master/Assets
API=https://api.github.com/repos/microsoft/Microsoft-Rocketbox/contents/Assets
OUT=$(dirname "$0")/../RawAssets/NPC
mkdir -p "$OUT/Avatars" "$OUT/Animations"
for a in Adults/Male_Adult_01 Adults/Male_Adult_03 Adults/Male_Adult_06 Adults/Male_Adult_10 Adults/Male_Adult_14 \
         Adults/Female_Adult_01 Adults/Female_Adult_04 Adults/Female_Adult_07 Adults/Female_Adult_10 Adults/Female_Adult_13 \
         Professions/Police_Male_01 Professions/Construction_Male_01 Professions/Delivery_Male_01 Professions/Medical_Female_01; do
  n=$(basename $a); d="$OUT/Avatars/$n"; mkdir -p "$d/Textures"
  [ -s "$d/$n.fbx" ] || curl -sfL "$R/Avatars/$a/Export/$n.fbx" -o "$d/$n.fbx"
  for t in $(curl -s "$API/Avatars/$a/Textures" | python -c "import json,sys;print(' '.join(x['name'] for x in json.load(sys.stdin)))"); do
    [ -s "$d/Textures/$t" ] || curl -sfL "$R/Avatars/$a/Textures/$t" -o "$d/Textures/$t"
  done
  echo "avatar $n $(du -sh "$d" | cut -f1)"
done
for f in static/m_idle_neutral_01 static/m_idle_look_around_01 static/m_idle_breathe_01 static/m_cell_phone_textmessage \
         static/f_idle_neutral_01 static/f_cell_phone_textmessage \
         xy/m_walk_neutral_01 xy/m_walk_fast_01 xy/m_run_neutral_01 xy/f_walk_neutral_01 xy/f_run_neutral_01; do
  dir=all_animations_max_motextr_${f%%/*}; n=${f##*/}
  [ -s "$OUT/Animations/$n.fbx" ] || curl -sfL "$R/Animations/$dir/$n.max.fbx" -o "$OUT/Animations/$n.fbx"
  echo "anim $n $(du -h "$OUT/Animations/$n.fbx" | cut -f1)"
done
echo DONE
