"""Street furniture: power poles + wires, street lights, hydrants, bins, mailboxes."""
import math

from mathutils import Vector

from furniture import light
from kit import MB


def power_line(coll, xs, y, R, h=10.5):
    mb = MB("PowerLine")
    tops = []
    for k, x in enumerate(xs):
        mb.tube([Vector((x, y, -0.3)), Vector((x, y, h + 0.6))], [0.15, 0.11], "PalmBark", 10)
        for z, half in ((h, 1.2), (h - 1.1, 0.8)):
            mb.box(x - 0.05, y - half, z - 0.06, x + 0.05, y + half, z + 0.06, "WoodDark")
            for dy in ((-half + 0.1, 0.0, half - 0.1) if half > 1 else (-half + 0.1, half - 0.1)):
                mb.cyl(x, y + dy, 0.04, z + 0.06, z + 0.2, "Ceramic", 8)
        if k % 2 == 1:
            mb.cyl(x + 0.35, y, 0.25, h - 3.2, h - 2.2, "Steel", 16)
            mb.box(x + 0.05, y - 0.05, h - 2.7, x + 0.12, y + 0.05, h - 2.6, "Steel")
        mb.box(x - 0.05, y - 0.05, 3.0, x + 0.05, y + 0.05, 3.15, "Steel")
        tops.append(x)
    # catenary wires
    for z, half in ((h + 0.2, 1.1), (h - 0.9, 0.7)):
        for dy in ((-half, 0.0, half) if half > 1 else (-half, half)):
            for x0, x1 in zip(tops[:-1], tops[1:]):
                pts = []
                n = 16
                for i in range(n + 1):
                    s = i / n
                    pts.append(Vector((x0 + (x1 - x0) * s, y + dy, z - 0.55 * 4 * s * (1 - s))))
                mb.tube(pts, [0.012] * (n + 1), "Iron", 4, cap=False)
    # phone / cable line lower down
    for x0, x1 in zip(tops[:-1], tops[1:]):
        pts = [Vector((x0 + (x1 - x0) * i / 16, y + 0.1, 7.2 - 0.7 * 4 * (i / 16) * (1 - i / 16))) for i in range(17)]
        mb.tube(pts, [0.02] * 17, "Iron", 4, cap=False)
    return mb.build(coll)


def street_light(coll, x, y, toward=1.0, h=8.5, on=True):
    mb = MB("StreetLight")
    mb.tube([Vector((x, y, 0.0)), Vector((x, y, h))], [0.1, 0.07], "Steel", 10)
    arm = [Vector((x, y, h - 0.4)), Vector((x, y + toward * 0.8, h + 0.1)), Vector((x, y + toward * 2.2, h + 0.15))]
    mb.tube(arm, [0.045, 0.04, 0.035], "Steel", 8)
    hy = y + toward * 2.5
    mb.box(x - 0.2, hy - 0.4, h - 0.02, x + 0.2, hy + 0.4, h + 0.18, "Steel")
    mb.box(x - 0.16, hy - 0.34, h - 0.05, x + 0.16, hy + 0.34, h - 0.01, "LampSodium" if on else "Glass")
    ob = mb.build(coll, bevel=0.01)
    if on:
        light(coll, ob, (x, hy, h - 0.3), 350.0, color=(1.0, 0.62, 0.3), radius=0.2, name="StreetLamp")
    return ob


def hydrant(mb, x, y):
    mb.tint((0.85, 0.65, 0.1))
    mb.cyl(x, y, 0.12, 0.0, 0.08, "TrimWhite", 16)
    mb.cyl(x, y, 0.1, 0.08, 0.62, "TrimWhite", 16)
    mb.cyl(x, y, 0.12, 0.62, 0.66, "TrimWhite", 16)
    mb.cyl(x, y, 0.07, 0.66, 0.78, "TrimWhite", 12)
    for a in (0, math.pi / 2, math.pi):
        cx, cy = x + 0.13 * math.cos(a), y + 0.13 * math.sin(a)
        mb.cyl(cx, cy, 0.045, 0.38, 0.47, "TrimWhite", 10)
    mb.tint((1, 1, 1))


def trash_bin(mb, x, y, col, rot=0.0):
    mb.tint(col)
    c, s = math.cos(rot), math.sin(rot)
    def P(u, v, z):
        return (x + u * c - v * s, y + u * s + v * c, z)
    w, d, h = 0.36, 0.38, 1.05
    pts = [(-w, -d), (w, -d), (w + 0.02, d), (-w - 0.02, d)]
    mb.face([P(u, v, 0.05) for u, v in pts][::-1], "Plastic")
    for i in range(4):
        (u0, v0), (u1, v1) = pts[i], pts[(i + 1) % 4]
        mb.face([P(u0, v0, 0.05), P(u1, v1, 0.05), P(u1 * 1.06, v1 * 1.06, h), P(u0 * 1.06, v0 * 1.06, h)], "Plastic")
    mb.face([P(u * 1.08, v * 1.08, h + 0.03) for u, v in pts], "Plastic")
    for u, v in pts:
        pass
    mb.tint((1, 1, 1))
    for side in (-1, 1):
        cx, cy, _ = P(side * 0.3, d - 0.02, 0)
        mb.cyl(cx, cy, 0.09, 0.0, 0.05, "Iron", 12)


def mailbox(mb, x, y):
    mb.box(x - 0.05, y - 0.05, 0.0, x + 0.05, y + 0.05, 1.05, "WoodDark")
    mb.box(x - 0.12, y - 0.25, 1.05, x + 0.12, y + 0.25, 1.25, "Iron")
    mb.cyl(x, y + 0.0, 0.12, 1.2, 1.26, "Iron", 12)
