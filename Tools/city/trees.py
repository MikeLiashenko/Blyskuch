"""Street / yard / park trees for the towns, grown procedurally (own geometry, no scanned assets).

Species: birch, linden, poplar (pyramidal), maple, spruce.  A tree is a branching skeleton of tapered tubes
(recursive, phyllotaxis azimuths, per-species gravity / angle / length ratios) with real leaf geometry on the
outer twigs (diamond leaves, two-sided material); the spruce gets drooping needle fronds on whorled branches.
Origin at the base of the trunk, z up.

build(coll, species, seed) -> (obs, [], info)
"""
import math

from mathutils import Matrix, Vector

import mats
from kit import MB, rng

SPECIES = ("birch", "linden", "poplar", "maple", "spruce")
GOLD = 2.39996

P = {
    #           height    trunk frac  n1      angle1  angle2 ratio  gravity leaf   leaves/m  crown_w
    "birch":  dict(h=(13, 17), trunk=0.32, n1=(11, 14), a1=30, a2=38, ratio=0.5, grav=-0.3, leaf=0.14, dens=90, bark="BirchBark",
                   leafm="LeafBirch", lev=2, crown=3.0, count=14000, reach=1.4),
    "linden": dict(h=(11, 15), trunk=0.22, n1=(8, 10), a1=40, a2=42, ratio=0.5, grav=-0.05, leaf=0.22, dens=75, bark="BarkDark",
                   leafm="LeafLinden", lev=2, crown=4.2, count=15000, reach=1.9),
    "poplar": dict(h=(18, 24), trunk=0.1, n1=(22, 28), a1=16, a2=22, ratio=0.5, grav=0.1, leaf=0.17, dens=80, bark="BarkGrey",
                   leafm="LeafPoplar", lev=2, crown=1.9, count=13000, reach=1.4),
    "maple":  dict(h=(10, 13), trunk=0.25, n1=(7, 9), a1=46, a2=44, ratio=0.52, grav=-0.06, leaf=0.24, dens=60, bark="BarkGrey",
                   leafm="LeafMaple", lev=2, crown=4.6, count=14000, reach=1.9),
}


def make_mats():
    if mats.bpy.data.materials.get("LeafBirch"):
        return
    mats.plain("BirchBark", (0.8, 0.79, 0.75), rough=0.7, bump=0.35, bump_scale=18.0)
    mats.plain("BarkDark", (0.12, 0.1, 0.085), rough=0.9, bump=1.2, bump_scale=9.0)
    mats.plain("BarkGrey", (0.24, 0.22, 0.2), rough=0.9, bump=1.0, bump_scale=11.0)
    mats.leaf("LeafBirch", (0.2, 0.36, 0.08), (0.42, 0.55, 0.12))
    mats.leaf("LeafLinden", (0.1, 0.24, 0.05), (0.28, 0.42, 0.08))
    mats.leaf("LeafPoplar", (0.13, 0.27, 0.07), (0.33, 0.47, 0.1))
    mats.leaf("LeafMaple", (0.15, 0.3, 0.05), (0.38, 0.48, 0.08))
    mats.leaf("Needles", (0.04, 0.11, 0.05), (0.1, 0.2, 0.07))


def _perp(d):
    p = d.cross(Vector((0.0, 0.0, 1.0)))
    if p.length < 1e-4:
        p = d.cross(Vector((1.0, 0.0, 0.0)))
    return p.normalized()


def _rot(d, axis, ang):
    return (Matrix.Rotation(ang, 3, axis) @ d).normalized()


def leaf(mb, c, n, size, mat, R):
    """Diamond leaf with a short tip, facing roughly n."""
    t = _perp(n)
    t = _rot(t, n, R.uniform(0, math.tau))
    b = n.cross(t).normalized()
    L, Wd = size, size * 0.55
    tip = c + t * L
    base = c - t * L * 0.35
    g = R.uniform(0.75, 1.2)
    mb.tint((g, g * R.uniform(0.95, 1.08), g * R.uniform(0.8, 1.0)))
    mb.face([base, c + b * Wd * 0.5 + t * L * 0.2, tip, c - b * Wd * 0.5 + t * L * 0.2], mat)


class Grower:
    def __init__(self, mb, sp, R, H):
        self.mb, self.sp, self.R, self.H = mb, sp, R, H
        self.twigs = []
        self.allpts = []

    def branch(self, p0, d, length, r0, level, up_bias):
        R, sp = self.R, self.sp
        n = max(3, int(length / 0.6) + 2) if level == 0 else max(3, int(length / 0.45) + 2)
        pts, rad = [p0.copy()], [r0]
        p, dd = p0.copy(), d.copy()
        seg = length / (n - 1)
        for k in range(1, n):
            jit = Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-1, 1))) * (0.06 if level == 0 else 0.22)
            g = Vector((0.0, 0.0, (sp["grav"] if level else 0.0) * (k / n) + up_bias))
            dd = (dd + jit + g * 0.25).normalized()
            p = p + dd * seg
            pts.append(p.copy())
            rad.append(max(0.008, r0 * (1.0 - 0.75 * k / (n - 1))))
        sides = (10, 7, 5, 4)[min(level, 3)]
        bark = "BarkGrey" if (sp["bark"] == "BirchBark" and level >= 2) else sp["bark"]
        self.mb.tube(pts, rad, bark, sides, cap=True, smooth=True)
        if level:
            for a, b in zip(pts[:-1], pts[1:]):
                for t in (0.0, 0.5):
                    self.allpts.append(a.lerp(b, t))
        return pts, rad

    def grow(self, pts, rad, level, length):
        """children along a parent path"""
        R, sp = self.R, self.sp
        if level >= sp["lev"]:
            self.twigs.append(pts)
            return
        L = len(pts)
        nk = max(2, int(length * (2.2 if level == 1 else 3.0)))
        az = R.uniform(0, math.tau)
        for k in range(nk):
            t = R.uniform(0.35, 0.98) if level else 0.0
            i = min(L - 2, int(t * (L - 1)))
            p = pts[i]
            d = (pts[i + 1] - pts[i]).normalized()
            az += GOLD
            ax = _rot(_perp(d), d, az)
            cd = _rot(d, ax, math.radians(sp["a2"] + R.uniform(-12, 12)))
            cl = length * sp["ratio"] * (1.0 - 0.45 * t) * R.uniform(0.7, 1.15)
            if cl < 0.25:
                continue
            cp, cr = self.branch(p, cd, cl, max(0.01, rad[i] * 0.55), level + 1, 0.02)
            self.grow(cp, cr, level + 1, cl)
        self.twigs.append(pts[len(pts) // 2:])

    def crown(self, center, rx, rz, count, reach):
        """Leaves filling the crown envelope (denser at the shell), each pulled towards the nearest branch."""
        from mathutils.kdtree import KDTree
        R, sp, mb = self.R, self.sp, self.mb
        kd = KDTree(len(self.allpts))
        for i, p in enumerate(self.allpts):
            kd.insert(p, i)
        kd.balance()
        n = tries = 0
        while n < count and tries < count * 8:
            tries += 1
            v = Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-1, 1)))
            r = v.length
            if r > 1.0 or r < 0.05:
                continue
            d = v / r
            rr = r ** 0.45
            p = center + Vector((d.x * rx * rr, d.y * rx * rr, d.z * rz * rr))
            co, _i, dist = kd.find(p)
            if co is None or dist > reach:
                continue
            p = p.lerp(co, 0.2)
            nrm = (d + Vector((R.uniform(-0.5, 0.5), R.uniform(-0.5, 0.5), 0.8))).normalized()
            leaf(mb, p, nrm, sp["leaf"] * R.uniform(0.75, 1.3), sp["leafm"], R)
            n += 1
        mb.tint((1, 1, 1))
        return n

    def leaves(self):
        R, sp, mb = self.R, self.sp, self.mb
        n_all = 0
        for tw in self.twigs:
            for a, b in zip(tw[:-1], tw[1:]):
                seg = (b - a).length
                k = int(seg * sp["dens"] * R.uniform(0.6, 1.2))
                for _ in range(k):
                    c = a.lerp(b, R.random()) + Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-0.6, 1))) * 0.28
                    n = (c - Vector((0, 0, self.H * 0.6))).normalized() + Vector((R.uniform(-0.6, 0.6), R.uniform(-0.6, 0.6), 0.9))
                    leaf(mb, c, n.normalized(), sp["leaf"] * R.uniform(0.75, 1.25), sp["leafm"], R)
                    n_all += 1
        mb.tint((1, 1, 1))
        return n_all


def deciduous(mb, species, R):
    sp = P[species]
    H = R.uniform(*sp["h"])
    G = Grower(mb, sp, R, H)
    th = H * sp["trunk"]
    lean = Vector((R.uniform(-0.05, 0.05), R.uniform(-0.05, 0.05), 1.0)).normalized()
    r0 = 0.012 * H + 0.06
    if species == "poplar":
        # pyramidal poplar: one leader to the top, many short steep branches all the way up
        pts, rad = G.branch(Vector((0, 0, -0.3)), lean, H * 0.97, r0, 0, 0.0)
        n1 = R.randint(*sp["n1"])
        az = R.uniform(0, math.tau)
        for k in range(n1):
            t = sp["trunk"] + (0.95 - sp["trunk"]) * k / n1
            i = min(len(pts) - 2, int(t * (len(pts) - 1)))
            az += GOLD
            d = _rot(lean, _rot(_perp(lean), lean, az), math.radians(sp["a1"] + R.uniform(-5, 8)))
            cl = (1.0 - t) * 0.55 * H * R.uniform(0.35, 0.6) + 0.8
            cp, cr = G.branch(pts[i], d, cl, rad[i] * 0.4, 1, 0.08)
            G.grow(cp, cr, 1, cl)
        G.twigs.append(pts[int(len(pts) * 0.3):])
    else:
        pts, rad = G.branch(Vector((0, 0, -0.3)), lean, th + 0.3, r0, 0, 0.0)
        if species == "birch":
            # dark fissured base of the white trunk
            mb.tube([Vector((0, 0, -0.3)), Vector((0, 0, 0.9))], [r0 * 1.06, r0 * 0.98], "BarkDark", 10)
        top = pts[-1]
        n1 = R.randint(*sp["n1"])
        az = R.uniform(0, math.tau)
        lead = lean
        for k in range(n1):
            az += GOLD
            h = top.z + (H - th) * 0.62 * k / n1
            p = Vector((top.x + lead.x * (h - top.z), top.y + lead.y * (h - top.z), h))
            ang = sp["a1"] * (1.0 - 0.5 * k / n1) + R.uniform(-8, 8)
            d = _rot(lead, _rot(_perp(lead), lead, az), math.radians(ang))
            cl = (H - h) * R.uniform(0.55, 0.75)
            cr = r0 * (0.75 - 0.4 * k / n1)
            cp, crr = G.branch(p, d, cl, cr, 1, 0.05)
            G.grow(cp, crr, 1, cl)
        # leader through the crown
        lp, lr = G.branch(top, lead, (H - th) * 0.7, r0 * 0.7, 1, 0.0)
        G.grow(lp, lr, 1, (H - th) * 0.5)
    th0 = H * sp["trunk"]
    rz = (H - th0) * 0.5
    cz = th0 + rz
    rx = sp["crown"] * R.uniform(0.85, 1.15)
    n = G.crown(Vector((0, 0, cz)), rx, rz * 1.05, sp["count"], sp["reach"])
    return H, n


def spruce(mb, R):
    H = R.uniform(14, 20)
    r0 = 0.014 * H + 0.08
    mb.tube([Vector((0, 0, -0.3)), Vector((0, 0, H))], [r0, 0.02], "BarkDark", 10)
    z = 1.2 + R.uniform(0, 0.4)
    az = R.uniform(0, math.tau)
    n = 0
    while z < H - 0.3:
        frac = (H - z) / H
        nw = R.randint(5, 7)
        for k in range(nw):
            a = az + k * math.tau / nw + R.uniform(-0.25, 0.25)
            L = (0.35 + 3.6 * frac ** 1.05) * R.uniform(0.85, 1.1)
            d = Vector((math.cos(a), math.sin(a), 0.0))
            pts = []
            for i in range(6):
                t = i / 5
                pts.append(Vector((0, 0, z)) + d * (L * t) + Vector((0, 0, 0.35 * L * t - 0.55 * L * t * t)))
            r_ = 0.035 * frac + 0.012
            mb.tube(pts, [r_ + (0.008 - r_) * i / 5 for i in range(6)], "BarkGrey", 4, cap=False)
            # drooping needle fronds along the branch, both sides
            for i in range(1, 6):
                p = pts[i]
                fw = 0.35 + 0.35 * (1 - i / 5) * frac
                for s in (-1, 1):
                    side = Vector((-d.y * s, d.x * s, 0.0))
                    c = p + side * fw * 0.5 + Vector((0, 0, -0.08))
                    t = (pts[min(5, i + 1)] - pts[i - 1]).normalized()
                    h = L / 5 * 0.75
                    g = R.uniform(0.8, 1.15)
                    mb.tint((g, g, g))
                    mb.face([p - t * h, p + t * h, c + t * h * 0.6 + Vector((0, 0, -0.12)), c - t * h * 0.6 + Vector((0, 0, -0.12))], "Needles")
                    mb.face([p - t * h, p + t * h, p + t * h * 0.5 + Vector((0, 0, 0.12)), p - t * h * 0.5 + Vector((0, 0, 0.12))], "Needles")
                    n += 2
        z += R.uniform(0.38, 0.55) * (0.6 + 0.4 * frac)
        az += 0.7
    # top
    for k in range(10):
        a = k * math.tau / 10
        d = Vector((math.cos(a), math.sin(a), 0))
        mb.face([Vector((0, 0, H + 0.4)), Vector((0, 0, H - 0.8)) + d * 0.3, Vector((0, 0, H - 0.8)) + d * 0.32 + Vector((0, 0, 0.1))], "Needles")
    mb.tint((1, 1, 1))
    return H, n


def build(coll, species="linden", seed=1):
    make_mats()
    R = rng(seed * 7919 + SPECIES.index(species) * 104729)
    mb = MB(f"Tree_{species}_{seed}")
    if species == "spruce":
        H, n = spruce(mb, R)
    else:
        H, n = deciduous(mb, species, R)
    ob = mb.build(coll, recalc=False)
    return [ob], [], dict(species=species, H=H, leaves=n, W=0.0)
