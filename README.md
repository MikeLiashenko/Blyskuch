# Blyskuch — охота за грозами (XCollider)

Unreal Engine 5.8, C++ + Slate. Сейчас готовы интро и главное меню.

## Запуск
- Открыть `Blyskuch.uproject` в UE 5.8 → Play (лучше **Standalone Game**: в PIE клавиша Esc останавливает игру).
- Из консоли без редактора:
  `UnrealEditor.exe C:/Work/Games/Blyskuch/Blyskuch.uproject -game -windowed -ResX=1600 -ResY=900`
- Ключи: `-BlyskuchSkipIntro` — сразу в меню; `-BlyskuchShots` — автоскриншоты в `Saved/AutoShots` и выход.

## Управление в меню
Q/E, ←/→, LB/RB, мышь — вкладки (Лобби / Сюжет / Мультиплеер) · Enter/A/клик — выбрать · Esc/B — выход.
В интро любая клавиша — пропустить.

## Где что
| Что | Файл |
|---|---|
| Интро: небо, размытые молнии, удар → XCollider → BLYSKUCH | `Source/Blyskuch/Private/UI/SBlyskuchIntro.cpp` (тайминги — `TStrike`, `TTitle`, `TEnd` в .h) |
| Меню: вкладки, карточка, подсказки, диалоги | `Source/Blyskuch/Private/UI/SBlyskuchMainMenu.cpp` (тексты вкладок — в `Construct`) |
| Загрузка ассетов, звук, музыка | `Source/Blyskuch/Private/Menu/BlyskuchMenuController.cpp` |
| Молнии, дождь, отрисовка | `Source/Blyskuch/Private/UI/BlyskuchPaint.cpp` |

## Генераторы ассетов (`Tools/`)
Все картинки и звуки сделаны скриптами — можно править и перегенерировать:
- `blender_logos.py` (Blender) + `post_logos.py` — 3D-логотипы XCollider и BLYSKUCH
- `gen_art.py` — арты карточек, тёмное небо интро, размытые молнии
- `gen_audio.py` — гром, дождь, музыка меню, звуки интерфейса
- `ue_import.py` — импорт в `/Game/UI/Textures`, `/Game/Audio`, создание карты `MainMenu`

```
blender -b --factory-startup -P Tools/blender_logos.py -- RawAssets/Render
python Tools/post_logos.py
python Tools/gen_art.py
python Tools/gen_audio.py
UnrealEditor-Cmd.exe Blyskuch.uproject -run=pythonscript -script="C:/Work/Games/Blyskuch/Tools/ue_import.py"
```
(редактор UE при импорте должен быть закрыт)

## Сюжет: остров Блискуч (карта)
Вкладка «Сюжет» → «Начать сюжет» загружает `/Game/Maps/Island` — остров 8,2 × 8,2 км, который можно свободно облетать.

**Управление:** WASD — полёт · мышь — обзор · E/Q (Space/C) — вверх/вниз · Shift — ускорение, Alt — медленно ·
колесо — скорость · 1–9 / Tab — точки острова · M — карта (клик по точке — перелёт) · [ ] — время суток ·
H — подсказки · Esc — пауза (продолжить / главное меню / выход). Геймпад: стики, триггеры, LB/RB, Y, View/Menu.

**Пайплайн острова** (`Tools/island`, `Tools/assets`):
```
python Tools/island/gen_island.py          # рельеф, маски, цвет из map.png
blender -b --factory-startup -P Tools/assets/blender_assets.py -- RawAssets/Meshes   # детальные модели
blender -b --factory-startup -P Tools/assets/dump_bounds.py -- RawAssets/Meshes      # габариты для расстановки
python Tools/island/gen_placement.py       # улицы, кварталы, здания, леса, пальмы, дороги, мосты
blender -b --factory-startup -P Tools/island/blender_roads.py -- RawAssets/Island/roads.json RawAssets/Roads
python Tools/island/gen_textures.py        # шум, нормали воды, карта для HUD
UnrealEditor.exe Blyskuch.uproject -ExecutePythonScript="C:/Work/Games/Blyskuch/Tools/island/ue_island_build.py"
```
Последний шаг (редактор закрыт) импортирует всё с Nanite, создаёт материалы, ландшафт, океан (Single Layer Water),
небо/облака/Lumen и расставляет ~134 тыс. инстансов. Раскладка районов, гор, рек, дорог и названия точек —
`Tools/island/layout.py`. Код уровня: `Source/BlyskuchEditor` (сборщик), `Source/Blyskuch/.../Island` (камера, контроллер),
`UI/SBlyskuchIslandHUD.cpp` (HUD, карта, пауза). Проверка: `Blyskuch.exe /Game/Maps/Island -BlyskuchShots`.
