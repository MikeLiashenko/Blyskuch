"""Shot list for checking the storm center, the mountain roads and the forests in game.

  python Tools/world/check_shots.py [out=Saved/mtn_shots.txt]
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_city as GC  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
city = json.load(open(os.path.join(ROOT, "RawAssets", "World", "city.json"), encoding="utf-8"))
lines = []


def look(name, eye, at):
    dx, dy, dz = at[0] - eye[0], at[1] - eye[1], at[2] - eye[2]
    yaw = math.degrees(math.atan2(dy, dx))
    pitch = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
    lines.append(f"{eye[0] * 100:.0f} {eye[1] * 100:.0f} {eye[2] * 100:.0f} {pitch:.1f} {yaw:.1f} {name}.png")


ws = city["weather"]
z = ws["z"]
c = GC.wx_to_world(ws, *GC.WX_CENTRE)
# in front of the compound (down the slope it looks at), from the access drive, and from above
f = GC.wx_to_world(ws, 26.0, -75.0)
look("wx_front", (f[0], f[1], z + 6.0), (c[0], c[1], z + 8.0))
s = GC.wx_to_world(ws, -70.0, -40.0)
look("wx_side", (s[0], s[1], z + 14.0), (c[0], c[1], z + 6.0))
a = GC.wx_to_world(ws, 140.0, -230.0)
look("wx_air", (a[0], a[1], z + 170.0), (c[0], c[1], z))
b = GC.wx_to_world(ws, 30.0, 260.0)
look("wx_back_valley", (b[0], b[1], z + 120.0), (c[0], c[1], z + 10.0))

for r in city["roads"]:
    if r["name"] not in ("ash_summit_road", "storm_ridge_road", "ash_east_road", "weather_access"):
        continue
    x, y, zz = np.array(r["x"]), np.array(r["y"]), np.array(r["z"])
    br = np.array(r["bridge"]) | np.array(r["tunnel"])
    n = len(x)
    for k, frac in enumerate((0.35, 0.7)):
        i = int(n * frac)
        while i < n - 30 and br[i:i + 30].any():
            i += 5
        j = min(n - 1, i + 12)
        look(f"road_{r['name']}_{k}", (x[i], y[i], zz[i] + 2.2), (x[j], y[j], zz[j] + 1.6))
    # serpentine from above
    i = int(n * 0.5)
    look(f"road_{r['name']}_air", (x[i] + 250.0, y[i] + 250.0, zz[i] + 260.0), (x[i], y[i], zz[i]))

out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "Saved", "mtn_shots.txt")
open(out, "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
