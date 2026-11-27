"""Writes Saved/citymesh_shots.txt: in-game camera shots of the hand-made city (one per kind + sites).

  python Tools/city/city_shots.py
Run the game:  UnrealEditor.exe Blyskuch.uproject /Game/Maps/World -game -BlyskuchShots -BlyskuchShotFile=<abs path>
"""
import math
import os
import struct

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
KINDS = ["tower", "office", "hotel", "condo", "midrise", "apartment", "deco", "warehouse", "house",
         "airport", "stadium", "hospital", "school", "fire", "police", "weather", "pier", "port", "gas", "motel", "diner", "barn", "panel"]
data = open(os.path.join(ROOT, "Content", "WorldData", "Lots.bin"), "rb").read()
n = struct.unpack_from("<i", data)[0]
lots = [struct.unpack_from("<6f3i", data, 4 + i * 36) for i in range(n)]
DOWN = (-266000 / 100.0, -499000 / 100.0)


def cam(x, y, z, tx, ty, tz, fov_name):
    yaw = math.degrees(math.atan2(ty - y, tx - x))
    pitch = math.degrees(math.atan2(tz - z, math.hypot(tx - x, ty - y)))
    return f"{x * 100:.0f} {y * 100:.0f} {z * 100:.0f} {pitch:.1f} {yaw:.1f} {fov_name}"


def local(o, yaw, u, v):
    r = math.radians(yaw)
    return o[0] + u * math.cos(r) - v * math.sin(r), o[1] + u * math.sin(r) + v * math.cos(r)


out = []
for kind, cnt in (("house", 2), ("deco", 2), ("apartment", 1), ("midrise", 1), ("tower", 2), ("office", 1), ("hospital", 1), ("school", 1),
                  ("fire", 1), ("police", 1), ("gas", 1), ("motel", 1), ("diner", 1), ("warehouse", 1)):
    k = KINDS.index(kind)
    cand = sorted((l for l in lots if l[7] == k), key=lambda l: (l[0] - DOWN[0]) ** 2 + (l[1] - DOWN[1]) ** 2)
    for i, l in enumerate(cand[:cnt * 7:7]):
        x, y, z, w, d, yaw = l[:6]
        fx, fy = local((x, y), yaw, d / 2 + 14.0, -w * 0.45)
        tx, ty = local((x, y), yaw, d / 2 - 12.0, 0.0)
        h = 1.7 if kind in ("house", "deco", "gas", "diner", "motel", "fire", "police") else 1.7
        tz = z + (4.0 if kind in ("house", "deco", "diner", "gas") else 14.0)
        if kind == "tower":
            fx, fy = local((x, y), yaw, d / 2 + 60.0, -w * 1.2)
            h, tz = 30.0, z + 60.0
        out.append(cam(fx, fy, z + h, tx, ty, tz, f"cm_{kind}_{i}.png"))
        if kind == "house" and i == 0:
            out.append(f"lot {x * 100:.0f} {y * 100:.0f} 170 0 180 cm_house_interior.png")
sites = {KINDS[l[7]]: l for l in lots if l[7] >= 9}
if "stadium" in sites:
    x, y, z = sites["stadium"][:3]
    out.append(cam(x - 190.0, y - 170.0, z + 45.0, x, y, z + 15.0, "cm_stadium.png"))
    out.append(cam(x - 20.0, y - 38.0, z + 1.7, x + 30.0, y + 25.0, z + 9.0, "cm_stadium_field.png"))
if "airport" in sites:
    x, y, z, w, d, yaw = sites["airport"][:6]
    cx, cy = local((x, y), yaw, 60.0, -100.0)
    tx, ty = local((x, y), yaw, -20.0, -70.0)
    out.append(cam(cx, cy, z + 2.0, tx, ty, z + 6.0, "cm_airport_apron.png"))
    cx, cy = local((x, y), yaw, 330.0, 150.0)
    tx, ty = local((x, y), yaw, -10.0, -90.0)
    out.append(cam(cx, cy, z + 120.0, tx, ty, z, "cm_airport_aerial.png"))
    cx, cy = local((x, y), yaw, -36.0, -6.0)
    tx, ty = local((x, y), yaw, -20.0, -72.0)
    out.append(cam(cx, cy, z + 1.85, tx, ty, z + 4.0, "cm_airport_checkin.png"))
if "port" in sites:
    x, y, z, w, d, yaw = sites["port"][:6]
    cx, cy = local((x, y), yaw, 180.0, -260.0)
    tx, ty = local((x, y), yaw, -20.0, -150.0)
    out.append(cam(cx, cy, z + 8.0, tx, ty, z + 20.0, "cm_port.png"))
if "pier" in sites:
    x, y, z, w, d, yaw = sites["pier"][:6]
    cx, cy = local((x, y), yaw, -40.0, 30.0)
    tx, ty = local((x, y), yaw, 120.0, 0.0)
    out.append(cam(cx, cy, z + 3.0, tx, ty, z + 4.0, "cm_pier.png"))
if "weather" in sites:
    x, y, z, w, d, yaw = sites["weather"][:6]
    cx, cy = local((x, y), yaw, 40.0, 30.0)
    tx, ty = local((x, y), yaw, -10.0, -20.0)
    out.append(cam(cx, cy, z + 3.0, tx, ty, z + 8.0, "cm_weather.png"))
out.append("-360000 -360000 36000 -12 -55 cm_downtown_aerial.png")
out.append("-266000 -499000 1260 2 0 cm_downtown_street.png")
dst = os.path.join(ROOT, "Saved", "citymesh_shots.txt")
open(dst, "w").write("\n".join(out) + "\n")
print("\n".join(out))
print(len(out), "shots ->", dst)
