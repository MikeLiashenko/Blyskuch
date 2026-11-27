"""Water data for the 64 km world.

  python Tools/world/gen_water.py

Writes RawAssets/World/T_WaterInfo.png  4096 RGBA over +-32 km (16 m/px)
          R  shore foam band (1 at the shoreline, fading out ~70 m into the sea)
          G  water depth 0..1 (0 m .. 40 m)
          B  shallow-wave damping (1 deep water, 0 at the shore)
          A  0 on land; in the sea 0.03 + distance to shore / 2 km (clip mask + colour / foam variation)
       RawAssets/World/rivers_mesh.json  river centre lines with surface z and width (metres, UE axes)
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_terrain as G  # noqa: E402
import layout as L  # noqa: E402

OUT = G.OUT


def main():
    h = np.load(os.path.join(OUT, "terrain4k.npy"))
    res = h.shape[0]
    px = L.WORLD_KM * 1000 / res
    sea = h < 0.0
    land = ~sea
    d_sea = ndi.distance_transform_edt(sea) * px       # metres from the shore, inside the sea
    shore = np.clip(1 - d_sea / 70.0, 0, 1) * sea
    # break the foam band up so it is not a perfect contour
    n = G.noise(res, 0.25, 3, 911)
    shore = np.clip(shore * (0.7 + 0.6 * n), 0, 1)
    depth = np.clip(-h / 40.0, 0, 1)
    damp = np.clip(d_sea / 400.0, 0, 1) * sea
    # A doubles as the ocean clip mask: 0 on land, >= 0.03 in the sea and a 48 m band past the shoreline,
    # so flat coastal land rendered at a coarse LOD never shows the sea-level plane through it
    wet = ndi.binary_dilation(sea, iterations=3)
    dist = np.where(wet, np.clip(0.03 + d_sea / 2000.0, 0, 1), 0.0)
    img = np.stack([shore, depth, damp, dist], -1)
    img = ndi.gaussian_filter(img, (1.0, 1.0, 0))
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, "T_WaterInfo.png"))
    hp = os.path.join(OUT, "height.r16")
    H = np.memmap(hp, dtype="<u2", mode="r", shape=(16321, 16321)) if os.path.exists(hp) else None
    rivers = json.load(open(os.path.join(OUT, "rivers.json"), encoding="utf-8"))
    out = []
    for r in rivers:
        x = np.array(r["x"]) * 1000
        y = np.array(r["y"]) * 1000
        z = np.array(r["z"])
        # resample every 12 m, keep the surface monotone downstream
        seg = np.hypot(np.diff(x), np.diff(y))
        s = np.concatenate([[0], np.cumsum(seg)])
        ss = np.arange(0, s[-1], 12.0)
        xs, ys, zs = np.interp(ss, s, x), np.interp(ss, s, y), np.interp(ss, s, z)
        zs = np.minimum.accumulate(zs)
        # stop the ribbon where it reaches open sea (otherwise it floats as a 1 m step above the ocean)
        if H is not None:
            i = np.clip(np.round((ys + 32640.0) / 4.0).astype(int), 0, H.shape[0] - 1)
            j = np.clip(np.round((xs + 32640.0) / 4.0).astype(int), 0, H.shape[1] - 1)
            g = (H[i, j].astype(np.float64) - 32768.0) * 12.0 / 128.0
            sea_idx = np.where((g < -1.5) & (ss > ss[-1] * 0.5))[0]
            if len(sea_idx):
                cut = min(len(ss), sea_idx[0] + 6)
                xs, ys, zs, ss = xs[:cut], ys[:cut], zs[:cut], ss[:cut]
                zs[-1] = 0.03
        if zs[-1] < 4.0:   # river mouth: ease the surface down to sea level over the last 400 m
            k = np.clip((ss - (ss[-1] - 400.0)) / 400.0, 0, 1)
            zs = zs * (1 - k) + 0.03 * k
        out.append({"name": r["name"], "x": xs.round(2).tolist(), "y": ys.round(2).tolist(), "z": zs.round(3).tolist(),
                    "width": r["width_m"]})
    json.dump(out, open(os.path.join(OUT, "rivers_mesh.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("water info + rivers", len(out))


if __name__ == "__main__":
    main()
