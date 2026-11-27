"""Lots for the runtime city streamer using the hand-made Blender buildings (Tools/city/export_ue.py).

  python Tools/city/city_lots.py   ->  Content/WorldData/Lots.bin

Record (little endian), preceded by int32 count:
  float32 x, y, z (m, UE axes), float32 w, d (m), float32 yaw (deg), int32 floors, int32 kind, int32 seed
Kind = index into KINDS (must match KindNames in Source/Blyskuch/Private/City/BlyskuchCity.cpp).
 * normal lots: x, y = lot centre, yaw = direction the street facade looks at.
 * lot specials (hospital, school, fire, police, gas, motel, diner): replace one lot, fitted like buildings.
 * site specials (airport, stadium, port, pier, weather, barn): x, y, z = the special's own origin, yaw = its +X.
"""
import json
import math
import os
import random
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "Tools", "world"))
import layout as L  # noqa: E402

KINDS = ["tower", "office", "hotel", "condo", "midrise", "apartment", "deco", "warehouse", "house",
         "airport", "stadium", "hospital", "school", "fire", "police", "weather", "pier", "port", "gas", "motel", "diner", "barn", "panel", "tree", "hero"]
WD = os.path.join(ROOT, "RawAssets", "World")
info = json.load(open(os.path.join(WD, "world_info.json")))
H = np.load(os.path.join(WD, "height1k.npy"))
STEP = info["spacing_m"] * 16


def ground(xm, ym):
    i = int(round((ym - info["origin_m"]) / STEP))
    j = int(round((xm - info["origin_m"]) / STEP))
    i = min(max(i, 0), H.shape[0] - 1)
    j = min(max(j, 0), H.shape[1] - 1)
    return max(float(H[max(0, i - 1):i + 2, max(0, j - 1):j + 2].max()), 0.0)


def sea_dir(x, y, r=600.0):
    vx = vy = 0.0
    for k in range(32):
        a = 2 * math.pi * k / 32
        if ground(x + r * math.cos(a), y + r * math.sin(a)) <= 0.3:
            vx += math.cos(a)
            vy += math.sin(a)
    n = math.hypot(vx, vy)
    return (vx / n, vy / n) if n > 1e-6 else (1.0, 0.0)


def shore(x, y, d):
    """Walk from (x, y) along d until the ground drops to the sea; returns the last land point."""
    px, py = x, y
    for _ in range(400):
        nx, ny = px + d[0] * 10.0, py + d[1] * 10.0
        if ground(nx, ny) <= 0.3:
            return px, py
        px, py = nx, ny
    return px, py


def place(name):
    for n, (x, y) in L.PLACES:
        if n == name:
            return x * 1000.0, y * 1000.0
    raise KeyError(name)


city = json.load(open(os.path.join(WD, "city.json"), encoding="utf-8"))
lots = [dict(l) for l in city["lots"]]
R = random.Random(77)
sites = []        # (x, y, z, w, d, yaw, kind, clear_radius)

# stadium
sx, sy, sr = city["stadium"]
sites.append((sx, sy, ground(sx, sy), 230.0, 190.0, 0.0, "stadium", sr + 60.0))
# airport: runway 0 sets the direction, terminal beside the middle of the runway
ap = city["airport"]
(r0, r1) = ap["runways"][0]
ax0, ay0, ax1, ay1 = r0[0] * 1000, r0[1] * 1000, r1[0] * 1000, r1[1] * 1000
phi = math.degrees(math.atan2(ay1 - ay0, ax1 - ax0))
mx, my = (ax0 + ax1) / 2, (ay0 + ay1) / 2
cx = sum(p[0] for p in ap["apron"]) / len(ap["apron"]) * 1000
cy = sum(p[1] for p in ap["apron"]) / len(ap["apron"]) * 1000
psi = phi - 90.0
# make the terminal side (local -X from the runway) face the apron centroid
rad = math.radians(psi)
fx, fy = math.cos(rad), math.sin(rad)
if (cx - mx) * -fx + (cy - my) * -fy < 0:
    psi += 180.0
    rad = math.radians(psi)
    fx, fy = math.cos(rad), math.sin(rad)
rx, ry = -math.sin(rad), math.cos(rad)       # local +Y in world
ox = mx - (fx * 217.0 + rx * -200.0)
oy = my - (fy * 217.0 + ry * -200.0)
sites.append((ox, oy, ap["z"], 400.0, 300.0, psi, "airport", 0.0))
# coast sites
for pname, kind, clear in (("Harbor District", "port", 320.0), ("The Pier", "pier", 50.0)):
    px, py = place(pname)
    d = sea_dir(px, py, 1500.0)
    sx_, sy_ = shore(px, py, d)
    yaw = math.degrees(math.atan2(d[1], d[0]))
    z = 0.0 if kind == "port" else ground(sx_, sy_)
    if kind == "port":
        # quay origin: shift back so the quay (local +X up to 0) sits on the shoreline, centred along the coast
        tx, ty = -d[1], d[0]
        sx_, sy_ = sx_ + tx * 210.0, sy_ + ty * 210.0
    sites.append((sx_, sy_, z, 300.0, 200.0, yaw, kind, clear))
# storm center: on its own graded shoulder of the mountainside, chosen by gen_city.weather_site
ws = city.get("weather")
if ws:
    sites.append((ws["x"], ws["y"], ws["z"], 140.0, 120.0, ws["yaw"], "weather", 120.0))
else:
    wx, wy = place("Weather Station")
    sites.append((wx, wy, ground(wx, wy), 140.0, 120.0, 0.0, "weather", 120.0))
for pname in ("Northfield", "Green Valley"):
    bx, by = place(pname)
    for k in range(3):
        a = R.uniform(0, 2 * math.pi)
        x, y = bx + math.cos(a) * R.uniform(700, 1600), by + math.sin(a) * R.uniform(700, 1600)
        if ground(x, y) > 0.5:
            sites.append((x, y, ground(x, y), 60.0, 40.0, R.uniform(0, 360), "barn", 60.0))


def cleared(l):
    for s in sites:
        if s[7] > 0 and math.hypot(l["x"] - s[0], l["y"] - s[1]) < s[7]:
            return True
    # airport: everything within its footprint (runway side is handled by the world itself)
    a = next(s for s in sites if s[6] == "airport")
    rad_ = math.radians(a[5])
    dx, dy = l["x"] - a[0], l["y"] - a[1]
    u = dx * math.cos(rad_) + dy * math.sin(rad_)
    v = -dx * math.sin(rad_) + dy * math.cos(rad_)
    return -170.0 < u < 260.0 and -360.0 < v < 60.0


lots = [l for l in lots if not cleared(l)]

# towns: centroids of their blocks
towns = {}
for b in city["blocks"]:
    t = b.get("town")
    if not t:
        continue
    cxb = sum(p[0] for p in b["poly"]) / len(b["poly"])
    cyb = sum(p[1] for p in b["poly"]) / len(b["poly"])
    towns.setdefault(t, []).append((cxb, cyb))
town_c = {t: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v), len(v)) for t, v in towns.items()}


def nearest_town(l):
    return min(town_c, key=lambda t: (l["x"] - town_c[t][0]) ** 2 + (l["y"] - town_c[t][1]) ** 2)


used = set()


def take(kind, cand_kinds, min_w, per_town, near=True, min_d=0.0):
    by_town = {}
    for i, l in enumerate(lots):
        if i in used or l["kind"] not in cand_kinds or l["w"] < min_w or l["d"] < min_d:
            continue
        by_town.setdefault(nearest_town(l), []).append(i)
    n = 0
    for t, idx in by_town.items():
        cx_, cy_, nb = town_c[t]
        want = per_town if nb > 400 else (1 if nb > 60 else 0)
        idx.sort(key=lambda i: (lots[i]["x"] - cx_) ** 2 + (lots[i]["y"] - cy_) ** 2, reverse=not near)
        picked = []
        for i in idx:
            if len(picked) >= want:
                break
            if any(math.hypot(lots[i]["x"] - lots[j]["x"], lots[i]["y"] - lots[j]["y"]) < 600.0 for j in picked):
                continue
            picked.append(i)
        for i in picked:
            used.add(i)
            lots[i]["kind"] = kind
            n += 1
    print(kind, n)


PLANNED = any(l["kind"] in ("hospital", "school", "fire", "police", "gas", "motel", "diner") for l in lots)
if PLANNED:     # the organic town plans (Tools/world/town_plan.py) already reserve public-building lots
    take = lambda *a, **k: None  # noqa: E731
take("hospital", ("hotel", "condo"), 80.0, 2)
take("school", ("warehouse", "hotel", "condo"), 80.0, 2, min_d=80.0)
take("fire", ("office", "apartment", "midrise"), 34.0, 2)
take("police", ("office", "apartment", "midrise"), 34.0, 2)
take("gas", ("apartment", "midrise"), 34.0, 2, near=False)
take("motel", ("apartment", "midrise"), 40.0, 1, near=False)
take("diner", ("apartment", "midrise", "deco"), 24.0, 1, near=False)

# Northfield panel housing: the plan yaw runs along the slab, the entrance facade looks across it.
split = []
for l in lots:
    if l.get("style") != "panel" or l["kind"] in ("tower", "hospital", "school", "fire", "police", "gas", "motel", "diner"):
        split.append(l)
        continue
    point = l["w"] < 40.0 and l["d"] > 20.0
    split.append(dict(l, yaw=l["yaw"] + 90.0, w=27.0 if point else l["w"] + 3.0, d=27.0 if point else 18.0, kind="panel",
                      floors=16 if point else int(l["floors"])))
lots = split
# Only the planned skyscrapers (kind "tower": 5-10 in BliskCity, 2-3 in central Northfield) stand tall; the rest of the
# downtown districts are modern mid-rise blocks (an 8-14 storey "office" lot would otherwise pick a catalog tower).
for l in lots:
    if l["kind"] == "office":
        l["kind"] = "midrise"
        l["floors"] = 4 + int(l["seed"]) % 3
rows = [(l["x"], l["y"], l["z"], l["w"], l["d"], l["yaw"], int(l["floors"]), KINDS.index(l["kind"]), int(l["seed"]) & 0x7FFFFFFF)
        for l in lots if l["kind"] in KINDS]
for s in sites:
    rows.append((s[0], s[1], s[2], s[3], s[4], s[5], 1, KINDS.index(s[6]), R.randint(0, 1 << 30)))
# town trees (Tools/world/town_mesh.py): w = scale, floors = species index, seed picks the variant
TR = np.load(os.path.join(WD, "trees.npy"))
nt = 0
for x, y, z, sc, yaw, sp in TR:
    l = dict(x=float(x), y=float(y))
    if any(s[7] > 0 and math.hypot(l["x"] - s[0], l["y"] - s[1]) < s[7] for s in sites):
        continue
    rows.append((l["x"], l["y"], float(z), float(sc), 0.0, float(yaw), int(sp), KINDS.index("tree"), R.randint(0, 1 << 30)))
    nt += 1
print("trees", nt, "of", len(TR))
out = os.path.join(ROOT, "Content", "WorldData", "Lots.bin")
with open(out, "wb") as f:
    f.write(struct.pack("<i", len(rows)))
    for r in rows:
        f.write(struct.pack("<6f3i", *r))
print("lots", len(rows), "sites", len(sites), "->", out)
for s in sites:
    print("site", s[6], round(s[0]), round(s[1]), round(s[2], 1), "yaw", round(s[5], 1))
