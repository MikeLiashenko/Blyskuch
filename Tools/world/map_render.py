"""In-game map image from the rendered world.

1. render (hidden window, ~12 min): UnrealEditor.exe Blyskuch.uproject /Game/Maps/World -game -RenderOffScreen -BlyskuchNoWeather
       -BlyskuchMapRender -BlyskuchMapTiles=8 -BlyskuchMapTilePx=1024 -BlyskuchSunPitch=50
   -> Saved/MapRender/WorldMap_full.png (8192 px, 7.8 m/px, north up, x east)
2. python Tools/world/map_render.py
   evens out the per-tile sea tone, writes RawAssets/World/T_WorldMap.png (8192, the game's map / minimap texture)
   and RawAssets/World/T_WorldMap_preview.jpg (2048) ; the previous stylised map is kept as T_WorldMap_stylized.png
3. UnrealEditor-Cmd ... -run=pythonscript -script=Tools/world/ue_map_import.py   (re-imports /Game/World/Textures/T_WorldMap)
"""
import os
import shutil

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "Saved", "MapRender", "WorldMap_full.png")
WD = os.path.join(ROOT, "RawAssets", "World")


def sea_and_roads(img):
    """A map, not only a photo: the sea from the water depth (shallows turquoise, deep water blue) and every road drawn
    from city.json on top (from 150 km up an 8 m country road is a single grey pixel)."""
    import json
    from PIL import ImageDraw, ImageFilter
    n = img.shape[0]
    wi = Image.open(os.path.join(WD, "T_WaterInfo.png")).convert("RGBA").resize((n, n), Image.BILINEAR)
    wi = np.asarray(wi).astype(np.float32) / 255.0
    depth = wi[..., 1] * 40.0
    sea = np.clip(depth / 0.157, 0, 1)
    # the capture's own dark water along the coast (between the depth texels): also water if dark and next to the sea
    from scipy import ndimage as ndi
    lum = img.mean(axis=2)
    near = ndi.maximum_filter(sea, size=9) > 0.5
    sea = np.maximum(sea, ((lum < 62) & near).astype(np.float32))
    sea = ndi.gaussian_filter(sea, 0.8)[..., None]
    t = np.clip(depth / 25.0, 0, 1)[..., None] ** 0.6
    shallow = np.array([62, 168, 178], np.float32)
    deep = np.array([18, 62, 118], np.float32)
    water = shallow * (1 - t) + deep * t
    # a thin bright surf line along the beaches
    surf = np.clip(1 - np.abs(depth - 0.4) / 0.5, 0, 1)[..., None] * 0.35
    water = water * (1 - surf) + np.array([215, 225, 220], np.float32) * surf
    img = img * (1 - sea) + water * sea
    # roads
    city = json.load(open(os.path.join(WD, "city.json"), encoding="utf-8"))
    S = n / 64000.0
    lay = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    dr = ImageDraw.Draw(lay)
    order = {"street": 0, "arterial": 1, "rural": 2, "highway": 3}
    style = {"street": ((118, 118, 112, 170), 1), "arterial": ((235, 232, 220, 235), 2), "rural": ((250, 246, 232, 255), 2),
             "highway": ((255, 196, 72, 255), 4)}
    roads = sorted(city["roads"], key=lambda r: order.get(r["type"], 0))
    for casing in (True, False):
        for r in roads:
            col, w = style.get(r["type"], ((200, 200, 200, 255), 1))
            pts = [((x + 32000) * S, (y + 32000) * S) for x, y in zip(r["x"], r["y"])]
            if len(pts) < 2:
                continue
            if casing:
                if r["type"] in ("rural", "highway"):
                    dr.line(pts, fill=(40, 36, 30, 200), width=w + 2)   # dark casing under the main roads
            else:
                dr.line(pts, fill=col, width=w)
    lay = np.asarray(lay).astype(np.float32) / 255.0
    a = lay[..., 3:4]
    return img * (1 - a) + lay[..., :3] * 255.0 * a


def main():
    img = np.asarray(Image.open(SRC).convert("RGB")).astype(np.float32)
    n = img.shape[0]
    tiles = 8
    tp = n // tiles
    # open sea is one colour in reality, but each tile's capture lands its water a little lighter or darker; shift only the
    # deep-water pixels of every tile onto the median sea colour (land is left exactly as rendered)
    blue = (img[..., 0] < 14) & (img[..., 2] > img[..., 1] * 1.5) & (img[..., 2] > 100)
    ref = np.median(img[blue], axis=0)
    out = img.copy()
    for j in range(tiles):
        for i in range(tiles):
            sl = (slice(j * tp, (j + 1) * tp), slice(i * tp, (i + 1) * tp))
            m = blue[sl]
            if m.sum() > 1000:
                d = ref - np.median(img[sl][m], axis=0)
                t = out[sl]
                t[m] += d
                out[sl] = t
    out = sea_and_roads(out)
    out = np.clip(out, 0, 255).astype(np.uint8)
    old = os.path.join(WD, "T_WorldMap.png")
    keep = os.path.join(WD, "T_WorldMap_stylized.png")
    if os.path.exists(old) and not os.path.exists(keep):
        shutil.copy2(old, keep)
    im = Image.fromarray(out)
    im.save(old)
    im.resize((2048, 2048), Image.LANCZOS).save(os.path.join(WD, "T_WorldMap_preview.jpg"), quality=92)
    print("map", old, out.shape)


if __name__ == "__main__":
    main()
