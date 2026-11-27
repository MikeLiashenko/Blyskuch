"""Cut the dangling bridge tails off the roads in RawAssets/World/city.json.

Some rural roads (road_net country roads into the voids, a few regional roads) run into the mountains and finish as
kilometre-long bridges hundreds of metres above the slopes, ending in mid-air ("bridges flying in the sky"). A road's
end span is dropped when it is a bridge over land that rises more than MAX_DZ above the ground and the road ends in the
air there; the road then ends at its last point on the ground. Bridges between two roads, over the sea or in towns stay.

Run after gen_final (reads height.r16), before gen_roadgraph / blender_roads:

  python Tools/world/fix_bridges.py            -> rewrites city.json (backup city_prebridgefix.json), prints the tiles
"""
import json
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
WD = os.path.join(ROOT, "RawAssets", "World")
N, SPACING, ORIGIN, ZSCALE = 16321, 4.0, -32640.0, 1200.0
MAX_DZ = 40.0
TILE = 1024.0

H = np.memmap(os.path.join(WD, "height.r16"), dtype="<u2", mode="r").reshape(N, N)


def ground(x, y):
    iy = np.clip(np.round((np.asarray(y) - ORIGIN) / SPACING).astype(int), 0, N - 1)
    ix = np.clip(np.round((np.asarray(x) - ORIGIN) / SPACING).astype(int), 0, N - 1)
    return (H[iy, ix].astype(np.float64) - 32768.0) * (ZSCALE / 128.0 / 100.0)


def cut(r, keep):
    for k in ("x", "y", "z", "bridge", "tunnel"):
        r[k] = [v for v, m in zip(r[k], keep) if m]


def main():
    src = os.path.join(WD, "city.json")
    c = json.load(open(src, encoding="utf-8"))
    tiles = set()
    out = []
    for r in c["roads"]:
        b = np.asarray(r["bridge"], bool)
        n = len(b)
        if not b.any() or r.get("town"):
            out.append(r)
            continue
        x, y, z = (np.asarray(r[k], np.float64) for k in ("x", "y", "z"))
        g = ground(x, y)
        dz = z - g
        keep = np.ones(n, bool)
        for end in (0, n - 1):
            if not b[end] or dz[end] < 8.0:
                continue
            # the bridge span that reaches this end
            k = end
            step = 1 if end == 0 else -1
            while 0 <= k < n and b[k]:
                k += step
            span = slice(min(end, k - step), max(end, k - step) + 1)
            if dz[span].max() < MAX_DZ or (g[span] < 0.5).mean() > 0.2:
                continue
            keep[span] = False
            print(f"{r['name']}: drop {'start' if end == 0 else 'end'} span of {int((~keep[span]).sum())} points, up to "
                  f"{dz[span].max():.0f} m above the ground", flush=True)
            for px, py in zip(x[span], y[span]):
                tiles.add((int(np.floor(px / TILE)), int(np.floor(py / TILE))))
        if keep.all():
            out.append(r)
            continue
        if keep.sum() < 2:
            print(f"{r['name']}: removed", flush=True)
            continue
        cut(r, keep)
        if "jn" in r:
            r["jn"] = [r["jn"][0] and keep[0], r["jn"][-1] and keep[-1]]
        out.append(r)
    if len(tiles) == 0:
        print("nothing to fix")
        return
    bak = os.path.join(WD, "city_prebridgefix.json")
    if not os.path.exists(bak):
        shutil.copy(src, bak)
    c["roads"] = out
    json.dump(c, open(src, "w", encoding="utf-8"))
    print("tiles", " ".join(f"{tx}_{ty}" for tx, ty in sorted(tiles)))


if __name__ == "__main__":
    main()
