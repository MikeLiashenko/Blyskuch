"""Generic cars built from lofted cross-sections: sedan, suv, hatch, van, sports, plus taxi / police liveries.
Front toward -y, origin at the ground centre. All original shapes (no real makes).
"""
import math

from mathutils import Vector

from kit import MB, rng

# kind: length, half width, body bottom, belt, roof, hood length, trunk length, nose drop, wheel r
KINDS = {
    "sedan": dict(L=4.8, hw=0.92, zb=0.28, belt=0.95, roof=1.45, hood=1.25, trunk=1.0, nose=0.25, r=0.33),
    "suv": dict(L=4.85, hw=0.97, zb=0.38, belt=1.12, roof=1.8, hood=1.15, trunk=0.35, nose=0.18, r=0.38),
    "hatch": dict(L=4.1, hw=0.89, zb=0.28, belt=0.95, roof=1.5, hood=1.0, trunk=0.25, nose=0.25, r=0.31),
    "van": dict(L=5.3, hw=1.0, zb=0.35, belt=1.05, roof=2.1, hood=0.65, trunk=0.1, nose=0.15, r=0.35),
    "sports": dict(L=4.5, hw=0.95, zb=0.22, belt=0.78, roof=1.22, hood=1.5, trunk=0.85, nose=0.22, r=0.33),
}
COLORS = [(0.02, 0.02, 0.025), (0.9, 0.9, 0.88), (0.55, 0.56, 0.58), (0.25, 0.26, 0.28), (0.5, 0.04, 0.04),
          (0.05, 0.12, 0.35), (0.12, 0.22, 0.15), (0.75, 0.68, 0.55), (0.85, 0.35, 0.05), (0.2, 0.45, 0.7), (0.95, 0.75, 0.1)]


def wheel(mb, x, y, r, w, s):
    """Tyre along x with a rim and a few spokes; s = +1 right side, -1 left side."""
    mb.tube([Vector((x - w / 2, y, r)), Vector((x + w / 2, y, r))], [r, r], "Rubber", 20)
    xo = x + s * (w / 2 + 0.005)
    mb.tube([Vector((x + s * w * 0.3, y, r)), Vector((xo, y, r))], [r * 0.66, r * 0.66], "Aluminum", 16)
    for k in range(5):
        a = 2 * math.pi * k / 5
        p = Vector((xo + s * 0.003, y + r * 0.55 * math.cos(a), r + r * 0.55 * math.sin(a)))
        mb.tube([Vector((xo + s * 0.003, y, r)), p], [0.03, 0.025], "Chrome", 4, cap=False)
    mb.tube([Vector((xo, y, r)), Vector((xo + s * 0.01, y, r))], [0.07, 0.07], "Chrome", 10)


def _ring(y, hw, z0, z1, rnd=0.07):
    return [Vector(p) for p in ((-hw, y, z0 + rnd), (-hw, y, z1 - rnd * 0.6), (-hw + rnd, y, z1), (hw - rnd, y, z1), (hw, y, z1 - rnd * 0.6),
                                 (hw, y, z0 + rnd), (hw - rnd, y, z0), (-hw + rnd, y, z0))]


def _loft(mb, rings, mat, cap=True):
    for r0, r1 in zip(rings, rings[1:]):
        n = len(r0)
        for k in range(n):
            mb.face([r0[k], r0[(k + 1) % n], r1[(k + 1) % n], r1[k]], mat)
    if cap:
        mb.face(rings[0], mat)
        mb.face(list(reversed(rings[-1])), mat)


def car(coll, name, kind="sedan", col=None, R=None, livery=None):
    R = R or rng(len(name))
    P = KINDS[kind]
    L, hw, zb, belt, roof = P["L"], P["hw"], P["zb"], P["belt"], P["roof"]
    y0, y1 = -L / 2, L / 2
    col = col or R.choice(COLORS)
    mb = MB(name)
    if livery == "taxi":
        col = (0.95, 0.72, 0.05)
    if livery == "police":
        col = (0.02, 0.02, 0.025)
    mb.tint(col)
    # lower body: stations with a dropping nose and a slightly raised tail
    ys = [y0, y0 + 0.12, y0 + 0.45, y0 + P["hood"] * 0.6, y0 + P["hood"], 0.0, y1 - P["trunk"] - 0.2, y1 - 0.4, y1 - 0.1, y1]
    rings = []
    for y in ys:
        t_front = max(0.0, 1.0 - (y - y0) / max(0.3, P["hood"]))
        zt = belt - P["nose"] * t_front ** 1.6
        t_rear = max(0.0, (y - (y1 - 0.5)) / 0.5)
        zt -= 0.06 * t_rear
        z0 = zb + 0.12 * max(t_front, t_rear) ** 2
        w = hw - 0.08 * max(t_front, t_rear) ** 2
        rings.append(_ring(y, w, z0, zt))
    _loft(mb, rings, "CarPaint")
    # cabin / greenhouse
    ya = y0 + P["hood"]
    yd = y1 - P["trunk"] - (0.05 if kind in ("suv", "hatch", "van") else 0.25)
    rake_f = 0.85 if kind != "van" else 0.35
    rake_r = 0.55 if kind == "sedan" else (0.25 if kind in ("suv", "hatch", "van") else 0.75)
    yb, yc = ya + rake_f, yd - rake_r
    wb, wt = hw - 0.04, hw - 0.17
    B = [Vector((-wb, ya, belt)), Vector((wb, ya, belt)), Vector((wb, yd, belt)), Vector((-wb, yd, belt))]
    Tp = [Vector((-wt, yb, roof)), Vector((wt, yb, roof)), Vector((wt, yc, roof)), Vector((-wt, yc, roof))]
    mb.face([B[0], B[1], Tp[1], Tp[0]], "Glass")                   # windscreen
    mb.face([B[2], B[3], Tp[3], Tp[2]], "Glass")                   # rear window
    mb.face([B[1], B[2], Tp[2], Tp[1]], "Glass")                   # right side glass
    mb.face([B[3], B[0], Tp[0], Tp[3]], "Glass")                   # left side glass
    mb.face(Tp, "CarPaint")
    # pillars and roof rails in body colour, slightly proud of the glass
    def pillar(a, b, w=0.06):
        off = Vector((0.012 if a.x > 0 else -0.012, 0, 0))
        ab, bb = a + off, b + off
        mb.face([ab - Vector((0, w, 0)), ab + Vector((0, w, 0)), bb + Vector((0, w, 0)), bb - Vector((0, w, 0))], "CarPaint")
    for s in (-1, 1):
        i0, i1 = (1, 2) if s > 0 else (0, 3)
        pillar(B[i0], Tp[i0], 0.05)                                 # A
        pillar(B[i1], Tp[i1], 0.09 if kind != "van" else 0.06)     # C / D
        mid_b = (B[i0] + B[i1]) * 0.5
        mid_t = (Tp[i0] + Tp[i1]) * 0.5
        pillar(mid_b, mid_t, 0.06)                                  # B
    mb.tint((1, 1, 1))
    # wheels + arches
    wy = (y0 + 0.85 + (0.1 if kind == "van" else 0.0), y1 - 0.9)
    r = P["r"]
    for y in wy:
        for s in (-1, 1):
            wheel(mb, s * (hw - 0.12), y, r, 0.24, s)
            ax0, ax1 = (hw - 0.02, hw + 0.04) if s > 0 else (-hw - 0.04, -hw + 0.02)
            mb.box(ax0, y - r - 0.06, zb + 0.05, ax1, y + r + 0.06, zb + 0.12, "BlackGloss")
    # lights, grille, bumpers, mirrors, handles, plates
    zl = belt - P["nose"] - 0.08
    for s in (-1, 1):
        mb.box(s * (hw - 0.32) - 0.16, y0 + 0.08, zl - 0.08, s * (hw - 0.32) + 0.16, y0 + 0.13, zl + 0.03, "LampWarm")
        mb.box(s * (hw - 0.22) - 0.16, y1 - 0.12, belt - 0.2, s * (hw - 0.22) + 0.16, y1 - 0.06, belt - 0.08, "NeonRed")
        mx = s * (wb + 0.12)
        mb.box(min(mx, s * wb), ya + 0.15, belt + 0.05, max(mx, s * wb), ya + 0.3, belt + 0.18, "BlackGloss")
        for yy in (ya + 0.55, (ya + yd) / 2 + 0.35):
            hx0, hx1 = (hw - 0.01, hw + 0.015) if s > 0 else (-hw - 0.015, -hw + 0.01)
            mb.box(hx0, yy, belt - 0.15, hx1, yy + 0.14, belt - 0.12, "Chrome")
        # door seams
        for yy in (ya + 0.05, (ya + yd) / 2 + 0.05, yd - 0.05):
            mb.box(s * hw - 0.004, yy, zb + 0.15, s * hw + 0.004, yy + 0.01, belt - 0.02, "BlackGloss")
    mb.box(-0.4, y0 + 0.02, zl - 0.15, 0.4, y0 + 0.06, zl + 0.05, "BlackGloss")
    mb.box(-hw + 0.05, y0 - 0.04, zb + 0.05, hw - 0.05, y0 + 0.1, zb + 0.2, "BlackGloss")
    mb.box(-hw + 0.05, y1 - 0.1, zb + 0.05, hw - 0.05, y1 + 0.04, zb + 0.22, "BlackGloss")
    mb.box(-0.26, y1 + 0.0, belt - 0.42, 0.26, y1 + 0.02, belt - 0.3, "TrimWhite")
    mb.box(-0.26, y0 - 0.05, zb + 0.22, 0.26, y0 - 0.03, zb + 0.34, "TrimWhite")
    if livery == "taxi":
        mb.box(-0.35, (yb + yc) / 2 - 0.12, roof, 0.35, (yb + yc) / 2 + 0.12, roof + 0.22, "LampWarm")
        mb.tint((0.05, 0.05, 0.05))
        for s in (-1, 1):
            for k in range(10):
                mb.box(s * hw - (0.0 if s > 0 else 0.004), ya + 0.3 + k * 0.18, belt - 0.32,
                       s * hw + (0.004 if s > 0 else 0.0), ya + 0.39 + k * 0.18, belt - 0.24, "CarPaint")
        mb.tint((1, 1, 1))
    if livery == "police":
        mb.tint((0.95, 0.95, 0.95))
        for s in (-1, 1):
            mb.box(s * hw - (0.0 if s > 0 else 0.006), ya + 0.1, zb + 0.18, s * hw + (0.006 if s > 0 else 0.0), yd - 0.1, belt - 0.03, "CarPaint")
        mb.tint((1, 1, 1))
        zc = roof
        ym = (yb + yc) / 2
        mb.box(-wt + 0.05, ym - 0.15, zc, wt - 0.05, ym + 0.15, zc + 0.12, "BlackGloss")
        mb.box(-wt + 0.08, ym - 0.13, zc + 0.02, -0.02, ym + 0.13, zc + 0.11, "NeonRed")
        mb.box(0.02, ym - 0.13, zc + 0.02, wt - 0.08, ym + 0.13, zc + 0.11, "NeonBlue")
    return mb.build(coll, bevel=0.006)


def random_car(coll, name, R):
    kind = R.choice(["sedan", "sedan", "suv", "suv", "hatch", "van", "sports"])
    return car(coll, name, kind, R.choice(COLORS), R)


def parking_row(coll, x0, y, n, pitch, R, rot=0.0, fill=0.75, prefix="Car"):
    """Cars nose-in along x, every 'pitch' metres, with gaps."""
    from kit import place
    out = []
    for k in range(n):
        if R.random() > fill:
            continue
        ob = random_car(coll, f"{prefix}{k}", R)
        place(ob, x0 + k * pitch + R.uniform(-0.1, 0.1), y + R.uniform(-0.15, 0.15), 0.0, rot + R.uniform(-3, 3))
        out.append(ob)
    return out
