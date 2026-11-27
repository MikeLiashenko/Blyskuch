"""Palms: queen palm (pinnate fronds) and Mexican fan palm (tall, fan leaves, dry skirt). Real geometry."""
import math

from mathutils import Vector

from kit import MB, rng


def _trunk(mb, R, h, r0, r1, lean):
    pts, radii = [], []
    n = int(h / 0.08)
    ax, ay = lean
    for i in range(n + 1):
        s = i / n
        z = h * s
        off = Vector((ax * (s ** 1.6) * h, ay * (s ** 1.6) * h, 0.0))
        pts.append(Vector((0, 0, z)) + off)
        rr = r0 + (r1 - r0) * s ** 0.7
        if s < 0.04:
            rr *= 1.0 + (0.04 - s) * 12.0  # flared base
        rr *= 1.0 + 0.045 * (1 if i % 2 else -1) * (0.4 + 0.6 * s)  # leaf scar rings
        radii.append(rr)
    mb.tube(pts, radii, "PalmBark", 14, cap=True)
    return pts[-1], (pts[-1] - pts[-2]).normalized()


def queen(name, coll, seed=1, h=8.0):
    R = rng(seed)
    mb = MB(name)
    top, up = _trunk(mb, R, h, 0.21, 0.15, (R.uniform(-0.04, 0.04), R.uniform(-0.04, 0.04)))
    # crownshaft
    mb.tube([top - up * 0.2, top + up * 0.5, top + up * 0.9], [0.17, 0.16, 0.08], "PalmLeaf", 12)
    nf = R.randint(15, 19)
    for k in range(nf):
        az = k * 2.39996 + R.uniform(-0.15, 0.15)
        age = k / nf
        el = math.radians(65 - 95 * age + R.uniform(-8, 8))
        L = R.uniform(3.2, 4.2) * (0.75 if age < 0.15 else 1.0)
        d0 = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
        base = top + up * 0.75 + Vector((math.cos(az), math.sin(az), 0)) * 0.08
        g = 1.0 - 0.25 * age
        yellow = max(0.0, age - 0.75) * 2.5
        mb.tint((g * (1 + yellow * 1.2), g * (1 + yellow * 0.6), g * (1 - yellow * 0.3)))
        spine = []
        n = 14
        for i in range(n + 1):
            s = i / n
            spine.append(base + d0 * (L * s) + Vector((0, 0, -0.55 * (L * s) ** 2 / L)))
        mb.tube(spine, [0.035 * (1 - 0.8 * i / n) + 0.004 for i in range(n + 1)], "PalmLeaf", 5, cap=False)
        nl = 70
        for j in range(nl):
            s = 0.1 + 0.88 * j / nl
            fi = s * n
            i0 = min(n - 1, int(fi))
            p = spine[i0].lerp(spine[i0 + 1], fi - i0)
            t = (spine[i0 + 1] - spine[i0]).normalized()
            sd = t.cross(Vector((0, 0, 1)))
            if sd.length < 1e-3:
                sd = Vector((1, 0, 0))
            sd.normalize()
            ll = 0.8 * math.sin(math.pi * min(1.0, (s - 0.05) / 0.95)) ** 0.6 * R.uniform(0.85, 1.1)
            for side in (-1, 1):
                droop = math.radians(R.uniform(25, 50))
                ld = (sd * side * math.cos(droop) + Vector((0, 0, -math.sin(droop))) + t * 0.45).normalized()
                w = 0.022
                prev = None
                m = 4
                for q in range(m + 1):
                    u = q / m
                    c = p + ld * (ll * u) + Vector((0, 0, -0.18 * (ll * u) ** 2))
                    ww = w * (1.0 - 0.85 * u)
                    a, b = c - t * ww, c + t * ww
                    if prev:
                        mb.face([prev[0], prev[1], b, a], "PalmLeaf")
                    prev = (a, b)
    mb.tint((1, 1, 1))
    return mb.build(coll, recalc=False)


def fan(name, coll, seed=1, h=16.0):
    """Mexican fan palm: very tall, thin, small round crown, dry frond skirt."""
    R = rng(seed)
    mb = MB(name)
    top, up = _trunk(mb, R, h, 0.3, 0.19, (R.uniform(-0.03, 0.03), R.uniform(-0.03, 0.03)))
    # dry skirt
    for k in range(55):
        az = R.uniform(0, 2 * math.pi)
        z0 = R.uniform(-1.6, -0.1)
        c = top + Vector((0, 0, z0))
        rad = Vector((math.cos(az), math.sin(az), 0))
        L = R.uniform(0.8, 1.3)
        g = R.uniform(0.7, 1.15)
        mb.tint((g, g * 0.95, g * 0.9))
        side = Vector((-math.sin(az), math.cos(az), 0)) * R.uniform(0.1, 0.16)
        a0 = c + rad * 0.22
        a1 = c + rad * 0.45 + Vector((0, 0, -L))
        mb.face([a0 - side * 0.5, a0 + side * 0.5, a1 + side, a1 - side], "PalmDry")
    nf = R.randint(26, 32)
    for k in range(nf):
        az = k * 2.39996 + R.uniform(-0.2, 0.2)
        age = k / nf
        el = math.radians(75 - 100 * age + R.uniform(-8, 8))
        d0 = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
        base = top + up * 0.2
        g = 1.0 - 0.2 * age
        mb.tint((g, g, g))
        pl = R.uniform(1.3, 1.8)
        pet = [base + d0 * (pl * i / 4) + Vector((0, 0, -0.08 * (pl * i / 4) ** 2)) for i in range(5)]
        mb.tube(pet, [0.03, 0.026, 0.022, 0.018, 0.015], "PalmLeaf", 5, cap=False)
        C = pet[-1]
        f = (pet[-1] - pet[-2]).normalized()
        s = f.cross(Vector((0, 0, 1)))
        if s.length < 1e-3:
            s = Vector((1, 0, 0))
        s.normalize()
        nrm = s.cross(f).normalized()
        nseg = 34
        for j in range(nseg + 1):
            phi = math.radians(-130 + 260 * j / nseg)
            dirv = (f * math.cos(phi) + s * math.sin(phi)).normalized()
            L = R.uniform(0.95, 1.2)
            prev = None
            m = 5
            pleat = 0.03 * (1 if j % 2 else -1)
            for q in range(m + 1):
                u = q / m
                drop = 0.0 if u < 0.55 else (u - 0.55) ** 2 * 1.6
                cpt = C + dirv * (L * u) + nrm * (pleat * u) + Vector((0, 0, -drop * L))
                ww = 0.06 * (1.0 - 0.7 * u) * min(1.0, u * 6 + 0.15)
                tv = dirv.cross(nrm).normalized() * ww
                a, b = cpt - tv, cpt + tv
                if prev:
                    mb.face([prev[0], prev[1], b, a], "PalmLeaf")
                prev = (a, b)
    mb.tint((1, 1, 1))
    return mb.build(coll, recalc=False)


def bush(name, coll, seed=1, rx=0.7, ry=0.6, rz=0.6, n=2600, leaf=0.055, mat="PlantLeaf"):
    """Dense clipped shrub: leaf cards spread through an ellipsoid shell (denser near the surface)."""
    R = rng(seed)
    mb = MB(name)
    for _ in range(n):
        while True:
            v = Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-1, 1)))
            if 0.05 < v.length <= 1.0:
                break
        r = v.length ** 0.35
        d = v.normalized()
        c = Vector((d.x * rx * r, d.y * ry * r, rz + d.z * rz * r))
        if c.z < 0.03:
            continue
        nrm = (d + Vector((R.uniform(-0.6, 0.6), R.uniform(-0.6, 0.6), R.uniform(-0.3, 0.8)))).normalized()
        t = nrm.cross(Vector((0.3, 0.2, 1.0)).normalized())
        if t.length < 1e-3:
            t = Vector((1, 0, 0))
        t.normalize()
        b = nrm.cross(t).normalized()
        s = leaf * R.uniform(0.7, 1.3)
        g = R.uniform(0.7, 1.25) * (0.75 + 0.35 * r)
        mb.tint((g, g * R.uniform(0.95, 1.1), g * 0.9))
        mb.face([c - t * s - b * s * 0.45, c + t * s - b * s * 0.45, c + t * s + b * s * 0.45, c - t * s + b * s * 0.45], mat)
    mb.tint((1, 1, 1))
    return mb.build(coll, recalc=False)


def agave(name, coll, seed=1, size=0.8, leaves=26):
    R = rng(seed)
    mb = MB(name)
    for k in range(leaves):
        az = k * 2.39996 + R.uniform(-0.1, 0.1)
        age = k / leaves
        el = math.radians(80 - 70 * age + R.uniform(-6, 6))
        L = size * (0.55 + 0.6 * age) * R.uniform(0.85, 1.1)
        d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
        side = Vector((-math.sin(az), math.cos(az), 0.0))
        up = d.cross(side).normalized()
        g = R.uniform(0.85, 1.1)
        mb.tint((g, g, g))
        rings = []
        m = 7
        for i in range(m + 1):
            s = i / m
            c = Vector((0, 0, 0.05)) + d * (L * s) + Vector((0, 0, -0.25 * (L * s) ** 2 * (1 - math.sin(el))))
            w = 0.09 * size * (1 - s) ** 0.8 + 0.002
            th = 0.035 * size * (1 - s) + 0.002
            rings.append([c - side * w, c + up * th, c + side * w, c - up * th * 0.4])
        ids = [[mb._vid(p) for p in r] for r in rings]
        for a, b in zip(ids[:-1], ids[1:]):
            for q in range(4):
                mb.face_ids((a[q], a[(q + 1) % 4], b[(q + 1) % 4], b[q]), "Agave", True)
    mb.tint((1, 1, 1))
    return mb.build(coll)


def turf(name, coll, seed=1, size=0.5, blades=420, h=(0.045, 0.1)):
    """A square patch of short mowed grass blades (instanced over lawns)."""
    R = rng(seed)
    mb = MB(name)
    for _ in range(blades):
        x, y = R.uniform(0, size), R.uniform(0, size)
        hh = R.uniform(*h)
        a = R.uniform(0, 2 * math.pi)
        lean = Vector((math.cos(a), math.sin(a), 0)) * hh * R.uniform(0.1, 0.5)
        side = Vector((-math.sin(a + 1.2), math.cos(a + 1.2), 0)) * R.uniform(0.0018, 0.0032)
        b = Vector((x, y, 0.0))
        m = b + lean * 0.4 + Vector((0, 0, hh * 0.55))
        t = b + lean + Vector((0, 0, hh))
        g = R.uniform(0.7, 1.25)
        mb.tint((g * R.uniform(0.9, 1.15), g, g * 0.8))
        mb.face([b - side, b + side, m + side * 0.7, m - side * 0.7], "Grass")
        mb.face([m - side * 0.7, m + side * 0.7, t], "Grass")
    mb.tint((1, 1, 1))
    return mb.build(coll, recalc=False)
