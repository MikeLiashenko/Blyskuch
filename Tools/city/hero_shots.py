"""Shot file for the hero's house: finds the 'hero' lot in Content/WorldData/Lots.bin and places cameras
in hero.py builder metres (x along the facade, y back from the street, z up) -> UE world cm.

  python Tools/city/hero_shots.py [out=Saved/hero_shots.txt]
Mirrors the BlyskuchCity.cpp building fit: Pivot = Lot + Fwd*(D/2 - 4) - Fwd*Bounds.Max.X - Right*Bounds.Center.Y,
builder (bx, by) -> UE local (-by, -bx).
"""
import json, math, os, struct, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
KIND_HERO = 24
DOOR = 7.525

recs = open(os.path.join(ROOT, "Content", "WorldData", "Lots.bin"), "rb").read()
n = struct.unpack_from("<i", recs, 0)[0]
lot = None
for i in range(n):
    x, y, z, w, d, yaw, fl, kind, seed = struct.unpack_from("<6f3i", recs, 4 + i * 36)
    if kind == KIND_HERO:
        lot = (x, y, z, w, d, yaw)
assert lot, "no hero lot"
cat = json.load(open(os.path.join(ROOT, "Content", "WorldData", "CityCatalog.json"), encoding="utf-8"))
vs = cat["buildings"]
b = next(v for v in vs if v.get("name", "").startswith("SM_HeroHouse"))["bounds"]
x, y, z, w, d, yaw = lot
a = math.radians(yaw)
F = (math.cos(a), math.sin(a))
R = (-math.sin(a), math.cos(a))
k = (d * 0.5 - 4.0) * 100 - b[3]
cy = (b[1] + b[4]) * 0.5
px, py = x * 100 + F[0] * k - R[0] * cy, y * 100 + F[1] * k - R[1] * cy
gz = z * 100


def world(bx, by, bz):
    lx, ly = -by * 100, -bx * 100
    return px + F[0] * lx + R[0] * ly, py + F[1] * lx + R[1] * ly, gz + bz * 100


def shot(name, eye, at):
    e, t = world(*eye), world(*at)
    dx, dy, dz = t[0] - e[0], t[1] - e[1], t[2] - e[2]
    yw = math.degrees(math.atan2(dy, dx))
    pt = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
    return f"{e[0]:.0f} {e[1]:.0f} {e[2]:.0f} {pt:.1f} {yw:.1f} {name}.png"


lines = [
    shot("hero_front", (DOOR + 6.0, -20.0, 1.7), (DOOR + 2.0, 2.0, 3.6)),
    shot("hero_corner", (-13.0, -17.0, 2.2), (9.0, 4.0, 3.0)),
    shot("hero_drive", (29.0, -14.0, 1.7), (14.0, 3.0, 2.6)),
    shot("hero_air", (-30.0, -40.0, 32.0), (8.0, 12.0, 0.0)),
    shot("hero_back", (14.0, 36.0, 2.0), (5.0, 8.0, 2.5)),
    shot("hero_village", (-60.0, -95.0, 55.0), (8.0, 10.0, 0.0)),
]
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "Saved", "hero_shots.txt")
open(out, "w").write("\n".join(lines) + "\n")
print("hero lot", lot, "pivot", round(px), round(py), round(gz))
print("\n".join(lines))
