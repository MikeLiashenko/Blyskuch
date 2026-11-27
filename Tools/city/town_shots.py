"""Writes Saved/town_shots.txt: in-game shots of the new organic towns (Northfield panel housing, BliskCity).

  python Tools/city/town_shots.py
Run the game:  UnrealEditor.exe Blyskuch.uproject /Game/Maps/World -game -BlyskuchShots -BlyskuchShotFile=<abs path>
"""
import math
import os
import struct

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
data = open(os.path.join(ROOT, "Content", "WorldData", "Lots.bin"), "rb").read()
n = struct.unpack_from("<i", data)[0]
lots = [struct.unpack_from("<6f3i", data, 4 + i * 36) for i in range(n)]
PANEL, TOWER, APT = 22, 0, 5


def cam(x, y, z, tx, ty, tz, name):
    yaw = math.degrees(math.atan2(ty - y, tx - x))
    pitch = math.degrees(math.atan2(tz - z, math.hypot(tx - x, ty - y)))
    return f"{x * 100:.0f} {y * 100:.0f} {z * 100:.0f} {pitch:.1f} {yaw:.1f} {name}"


def local(o, yaw, u, v):
    r = math.radians(yaw)
    return o[0] + u * math.cos(r) - v * math.sin(r), o[1] + u * math.sin(r) + v * math.cos(r)


def centroid(ls):
    return sum(l[0] for l in ls) / len(ls), sum(l[1] for l in ls) / len(ls), sum(l[2] for l in ls) / len(ls)


out = []
pan = [l for l in lots if l[7] == PANEL]
cx, cy, cz = centroid(pan)
near = sorted(pan, key=lambda l: (l[0] - cx) ** 2 + (l[1] - cy) ** 2)
slabs = [l for l in near if l[3] > 40][:40:8]
points = [l for l in near if l[3] < 40][:2]
for i, l in enumerate(slabs[:3]):
    x, y, z, w, d, yaw = l[:6]
    fx, fy = local((x, y), yaw, 32.0, -w * 0.35)
    out.append(cam(fx, fy, z + 1.7, x, y, z + 14.0, f"tw_panel_street_{i}.png"))
for i, l in enumerate(points):
    x, y, z, w, d, yaw = l[:6]
    fx, fy = local((x, y), yaw, 45.0, -25.0)
    out.append(cam(fx, fy, z + 1.7, x, y, z + 22.0, f"tw_panel_point_{i}.png"))
out.append(cam(cx - 380.0, cy - 380.0, cz + 220.0, cx, cy, cz, "tw_northfield_aerial.png"))
out.append(cam(cx + 150.0, cy - 60.0, cz + 60.0, cx - 100.0, cy + 120.0, cz + 10.0, "tw_northfield_low.png"))
tw = [l for l in lots if l[7] == TOWER]
if tw:   # BliskCity cluster: the tower with the most towers within 800 m and its neighbours
    hub = max(tw, key=lambda l: sum((o[0] - l[0]) ** 2 + (o[1] - l[1]) ** 2 < 800 ** 2 for o in tw))
    tw = [o for o in tw if (o[0] - hub[0]) ** 2 + (o[1] - hub[1]) ** 2 < 800 ** 2]
if tw:
    bx, by, bz = centroid(tw)
    out.append(cam(bx - 650.0, by - 450.0, bz + 320.0, bx, by, bz + 60.0, "tw_bliskcity_aerial.png"))
    t0 = sorted(tw, key=lambda l: (l[0] - bx) ** 2 + (l[1] - by) ** 2)[0]
    fx, fy = local(t0[:2], t0[5], 70.0, -40.0)
    out.append(cam(fx, fy, t0[2] + 1.7, t0[0], t0[1], t0[2] + 80.0, "tw_bliskcity_street.png"))
    ap = sorted((l for l in lots if l[7] == APT), key=lambda l: (l[0] - bx) ** 2 + (l[1] - by) ** 2)
    if len(ap) > 400:
        l = ap[400]
        fx, fy = local(l[:2], l[5], l[4] / 2 + 12.0, -l[3] * 0.4)
        tx, ty = local(l[:2], l[5], l[4] / 2 + 12.0, l[3] * 3.0)
        out.append(cam(fx, fy, l[2] + 1.7, tx, ty, l[2] + 6.0, "tw_bliskuch_street.png"))
# greenery: a park walk near the BliskCity hub, a palm street in South Beach, a yard in Northfield
import json  # noqa: E402
import numpy as np  # noqa: E402
city = json.load(open(os.path.join(ROOT, "RawAssets", "World", "city.json"), encoding="utf-8"))
hx, hy = (bx, by) if tw else (cx, cy)


def area(p):
    a = np.array(p)
    return 0.5 * abs(np.dot(a[:, 0], np.roll(a[:, 1], 1)) - np.dot(a[:, 1], np.roll(a[:, 0], 1)))


parks = [b for b in city["blocks"] if b.get("park") and area(b["poly"]) > 9000.0]
if parks:
    pk = min(parks, key=lambda b: (np.mean([q[0] for q in b["poly"]]) - hx) ** 2 + (np.mean([q[1] for q in b["poly"]]) - hy) ** 2)
    pc = np.mean(np.array(pk["poly"]), axis=0)
    e = np.array(pk["poly"][0])
    f = e + (pc - e) * 0.12
    out.append(cam(f[0], f[1], pk["z"] + 1.7, pc[0], pc[1], pk["z"] + 5.0, "tw_park.png"))
TR = np.load(os.path.join(ROOT, "RawAssets", "World", "trees.npy"))
palm = TR[TR[:, 5] == 5]
if len(palm) > 2:
    sbx, sby = np.median(palm[:, 0]), np.median(palm[:, 1])
    a = palm[np.argmin((palm[:, 0] - sbx) ** 2 + (palm[:, 1] - sby) ** 2)]
    d2 = (TR[:, 0] - a[0]) ** 2 + (TR[:, 1] - a[1]) ** 2
    nb = TR[(d2 > 64) & (d2 < 225)]
    if len(nb):
        b = nb[0]
        dx, dy = (b[0] - a[0]), (b[1] - a[1])
        ln = math.hypot(dx, dy)
        dx, dy = dx / ln, dy / ln
        out.append(cam(a[0] - dx * 12 - dy * 3, a[1] - dy * 12 + dx * 3, a[2] + 1.7, a[0] + dx * 40, a[1] + dy * 40, a[2] + 4.0,
                       "tw_palm_street.png"))
if slabs:
    x, y, z, w, d, yaw = slabs[0][:6]
    fx, fy = local((x, y), yaw, -40.0, w * 0.3)
    out.append(cam(fx, fy, z + 1.7, x, y, z + 8.0, "tw_panel_yard.png"))
dst = os.path.join(ROOT, "Saved", "town_shots.txt")
open(dst, "w").write("\n".join(out) + "\n")
print("\n".join(out))
print(len(out), "shots ->", dst)
