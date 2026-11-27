"""Spanish Colonial Revival house (LA style): stucco walls, deep arched openings, wrought iron, barrel clay tile
roof with exposed rafter tails, attached front-gabled garage, full furnished interior.

Local frame: front of the house faces -Y at y=0, x runs 0..W along the street, ground z=0.
"""
import math

from mathutils import Matrix, Vector

import furniture as FU
from kit import MB, contour_top, opening_contour, rng
import kit

T = 0.30     # exterior wall
TI = 0.12    # interior partition
FZ = 0.45    # finished floor
CEIL = FZ + 2.85
ZE = FZ + 3.0  # wall plate / eave line


# ----------------------------------------------------------------------------------- wall frames
def frame_front(W, D):
    return lambda t, n, z: (t, n, z)


def frame_back(W, D):
    return lambda t, n, z: (W - t, D - n, z)


def frame_left(W, D):
    return lambda t, n, z: (n, D - t, z)


def frame_right(W, D):
    return lambda t, n, z: (W - n, t, z)


def frame_px(y):   # partition along X centred on y (t = x)
    return lambda t, n, z: (t, y - TI * 0.5 + n, z)


def frame_py(x):   # partition along Y centred on x (t = y)
    return lambda t, n, z: (x + TI * 0.5 - n, t, z)


def rect(t0, t1, z0, z1):
    return [(t0, z0), (t1, z0), (t1, z1), (t0, z1)]


def fbox(mb, F, t0, t1, n0, n1, z0, z1, mat, mat_back=None, mat_side=None):
    if t1 - t0 < 1e-4 or z1 - z0 < 1e-4:
        return
    mb.slab(rect(t0, t1, z0, z1), F, n0, n1, mat, mat_back, mat_side)


class Op:
    def __init__(self, a, b, z0, z1, arch=0.0, kind="window", **kw):
        self.a, self.b, self.z0, self.z1, self.arch, self.kind = a, b, z0, z1, arch, kind
        self.kw = kw


def wall(mb, F, L, z0, z1, n0, n1, ops, mo, mi, ms=None, base=None):
    """Solid wall t 0..L with openings. mo: outer (n0) material, mi: inner (n1) material, ms: reveals.
    base: list of sides ('in', 'out') that get a baseboard at floor level."""
    ms = ms or mo
    cur = 0.0
    for o in sorted(ops, key=lambda o: o.a):
        fbox(mb, F, cur, o.a, n0, n1, z0, z1, mo, mi, ms)
        fbox(mb, F, o.a, o.b, n0, n1, z0, o.z0, mo, mi, ms)
        if o.z1 < z1 - 1e-3:
            c = opening_contour(o.a, o.b, o.z0, o.z1, o.arch)
            top = c[2:][::-1]  # a -> b along the opening top
            poly = top + [(o.b, z1), (o.a, z1)]
            mb.slab(poly, F, n0, n1, mo, mi, ms)
        cur = o.b
    fbox(mb, F, cur, L, n0, n1, z0, z1, mo, mi, ms)
    # baseboards (skip floor-level openings)
    if base:
        gaps = sorted((o.a, o.b) for o in ops if o.z0 <= FZ + 0.02)
        segs, c0 = [], 0.0
        for a, b in gaps:
            segs.append((c0, a))
            c0 = b
        segs.append((c0, L))
        for a, b in segs:
            if "in" in base:
                fbox(mb, F, a, b, n1, n1 + 0.015, FZ, FZ + 0.11, "TrimWhite")
            if "out" in base:
                fbox(mb, F, a, b, n0 - 0.015, n0, FZ, FZ + 0.11, "TrimWhite")


def window(mb, F, o, ng, frame_mat="WoodDark", lites=(0.42, 0.5), grille=False, sill_out=True, T_=T):
    """Frame + glass + muntins in opening o, glass plane at depth ng (from the outer face)."""
    fw = 0.065
    outer = opening_contour(o.a, o.b, o.z0, o.z1, o.arch)
    inner = opening_contour(o.a, o.b, o.z0, o.z1, o.arch, inset=fw)
    mb.ring(outer, inner, F, ng - 0.04, ng + 0.04, frame_mat)
    glass = opening_contour(o.a, o.b, o.z0, o.z1, o.arch, inset=fw - 0.01)
    mb.slab(glass, F, ng - 0.003, ng + 0.003, "Glass")
    # muntins (divided lites)
    w = o.b - o.a - 2 * fw
    nv = max(0, round(w / lites[0]) - 1)
    jamb = inner[2][1]
    for i in range(1, nv + 1):
        t = o.a + fw + w * i / (nv + 1)
        zt = contour_top(inner, t)
        fbox(mb, F, t - 0.012, t + 0.012, ng - 0.018, ng + 0.018, o.z0 + fw, zt, frame_mat)
    h = jamb - (o.z0 + fw)
    nh = max(0, round(h / lites[1]) - 1)
    for i in range(1, nh + 1):
        z = o.z0 + fw + h * i / (nh + 1)
        fbox(mb, F, o.a + fw, o.b - fw, ng - 0.018, ng + 0.018, z - 0.012, z + 0.012, frame_mat)
    if o.arch > 0:
        fbox(mb, F, o.a + fw, o.b - fw, ng - 0.02, ng + 0.02, jamb - 0.02, jamb + 0.02, frame_mat)
    if sill_out and o.z0 > FZ + 0.1:
        # clay tile sill outside, wood board inside
        fbox(mb, F, o.a - 0.06, o.b + 0.06, -0.05, ng - 0.04, o.z0 - 0.05, o.z0 + 0.005, "Clay")
        fbox(mb, F, o.a - 0.05, o.b + 0.05, ng + 0.04, T_ + 0.035, o.z0 - 0.03, o.z0 + 0.005, "WoodMid")
    if grille:
        top_c = opening_contour(o.a - 0.05, o.b + 0.05, o.z0 - 0.04, o.z1 + 0.05, o.arch)
        n = max(3, round((o.b - o.a + 0.1) / 0.12))
        for i in range(n + 1):
            t = o.a - 0.05 + (o.b - o.a + 0.1) * i / n
            zt = contour_top(top_c, t)
            fbox(mb, F, t - 0.008, t + 0.008, -0.05, -0.034, o.z0 - 0.04, zt, "Iron")
        for z in (o.z0 + 0.1, (o.z0 + jamb) * 0.5, jamb - 0.05):
            fbox(mb, F, o.a - 0.06, o.b + 0.06, -0.055, -0.03, z - 0.012, z + 0.012, "Iron")


def entry_door(mb, F, o, ng, leaf_only=False):
    fw = 0.08
    if not leaf_only:
        outer = opening_contour(o.a, o.b, o.z0, o.z1, o.arch)
        inner = opening_contour(o.a, o.b, o.z0, o.z1, o.arch, inset=fw)
        mb.ring(outer, inner, F, ng - 0.05, ng + 0.07, "WoodDark")
    if kit.DOOR_REC and not leaf_only:
        kit.record_door(mb, F, o.a + fw + 0.004, o.b - fw - 0.004, o.z0 + fw + 0.004, o.z1, ng,
                        dict(fn="entry", o=[o.a, o.b, o.z0, o.z1, o.arch]))
        return
    leaf = opening_contour(o.a, o.b, o.z0, o.z1, o.arch, inset=fw + 0.004)
    mb.slab(leaf, F, ng - 0.02, ng + 0.035, "WoodDark")
    # plank battens, iron straps and studs, ring pull
    w = o.b - o.a - 2 * fw
    for i in range(1, 7):
        t = o.a + fw + w * i / 7
        fbox(mb, F, t - 0.006, t + 0.006, ng - 0.026, ng - 0.02, o.z0 + fw, contour_top(leaf, t), "Iron")
    for z in (o.z0 + 0.35, o.z0 + 1.55):
        fbox(mb, F, o.a + fw + 0.02, o.b - fw - 0.02, ng - 0.03, ng - 0.02, z - 0.03, z + 0.03, "Iron")
        for i in range(7):
            t = o.a + fw + 0.06 + (w - 0.12) * i / 6
            fbox(mb, F, t - 0.015, t + 0.015, ng - 0.04, ng - 0.03, z - 0.015, z + 0.015, "Iron")
    hx = o.b - fw - 0.14
    fbox(mb, F, hx - 0.04, hx + 0.04, ng - 0.04, ng - 0.02, o.z0 + 1.0, o.z0 + 1.1, "Iron")
    for j in range(12):
        a0, a1 = 2 * math.pi * j / 12, 2 * math.pi * (j + 1) / 12
        p = [(hx + 0.07 * math.cos(a), o.z0 + 0.97 + 0.07 * math.sin(a)) for a in (a0, a1)]
        mb.slab([(p[0][0], p[0][1]), (p[1][0], p[1][1]), (p[1][0] * 0.9 + hx * 0.1, p[1][1] * 0.9 + (o.z0 + 0.97) * 0.1),
                 (p[0][0] * 0.9 + hx * 0.1, p[0][1] * 0.9 + (o.z0 + 0.97) * 0.1)], F, ng - 0.06, ng - 0.045, "Iron")


def interior_door(mb, F, o, open_deg, swing=1):
    """Casing on both faces and a panel door leaf hinged at o.a."""
    cw = 0.075
    for n0, n1 in ((-0.015, 0.0), (TI, TI + 0.015)):
        fbox(mb, F, o.a - cw, o.a, n0, n1, o.z0, o.z1 + cw, "TrimWhite")
        fbox(mb, F, o.b, o.b + cw, n0, n1, o.z0, o.z1 + cw, "TrimWhite")
        fbox(mb, F, o.a - cw, o.b + cw, n0, n1, o.z1, o.z1 + cw, "TrimWhite")
    # leaf in world space
    p0 = Vector(F(o.a + 0.01, TI * 0.5, o.z0 + 0.01))
    d = (Vector(F(1, 0, 0)) - Vector(F(0, 0, 0))).normalized()
    nrm = (Vector(F(0, 1, 0)) - Vector(F(0, 0, 0))).normalized()
    ang = math.radians(open_deg) * swing
    dd = d * math.cos(ang) + nrm * math.sin(ang)
    w, h = o.b - o.a - 0.02, o.z1 - o.z0 - 0.02
    c = p0 + dd * (w * 0.5) + Vector((0, 0, h * 0.5))
    yaw = math.atan2(dd.y, dd.x)
    M = Matrix.Translation(c) @ Matrix.Rotation(yaw, 4, "Z")
    mb.obox(M, w * 0.5, 0.02, h * 0.5, "TrimWhite")
    # raised panels both faces
    for side in (-1, 1):
        for (zc, hh) in ((h * 0.27, h * 0.2), (h * 0.7, h * 0.22)):
            Mp = M @ Matrix.Translation((0, side * 0.022, zc - h * 0.5))
            mb.obox(Mp, w * 0.32, 0.004, hh, "TrimWhite")
    kn = M @ Vector((w * 0.5 - 0.07, 0, -h * 0.5 + 1.0))
    for side in (-1, 1):
        mb.obox(Matrix.Translation(kn + (M.to_3x3() @ Vector((0, side * 0.045, 0)))), 0.025, 0.025, 0.025, "Chrome")


# ----------------------------------------------------------------------------------- roof
def slope_frame(G, O, U, V, N):
    R = G.to_3x3()
    return G @ O, (R @ U).normalized(), (R @ V).normalized(), (R @ N).normalized()


def tile(mb, P, u, v, L, r, cap, lift):
    """One barrel tile in a slope frame. P(u, v, w) -> world. Pan: concave up; cap: convex up."""
    th = 0.014
    n = 6
    prof_o, prof_i = [], []
    for i in range(n + 1):
        a = (math.pi + math.pi * i / n) if not cap else (math.pi * i / n)
        cz = r if not cap else r * 0.82
        prof_o.append((u + r * math.cos(a), cz + r * math.sin(a)))
        rr = r - th if not cap else r - th
        prof_i.append((u + rr * math.cos(a) * (1.0 if not cap else 1.0), cz + rr * math.sin(a)))
    if not cap:
        prof_o, prof_i = prof_i, prof_o  # outer surface of a pan is the lower arc
    rings = []
    for vv, ll in ((v, lift), (v + L, 0.0)):
        rings.append(([P(pu, vv, pw + ll) for pu, pw in prof_o], [P(pu, vv, pw + ll) for pu, pw in prof_i]))
    (o0, i0), (o1, i1) = rings
    ids = lambda pts: [mb._vid(p) for p in pts]
    O0, I0, O1, I1 = ids(o0), ids(i0), ids(o1), ids(i1)
    for k in range(n):
        mb.face_ids((O0[k], O0[k + 1], O1[k + 1], O1[k]), "Clay", True)
        mb.face_ids((I0[k + 1], I0[k], I1[k], I1[k + 1]), "Clay", True)
        mb.face_ids((O0[k + 1], O0[k], I0[k], I0[k + 1]), "Clay")
        mb.face_ids((O1[k], O1[k + 1], I1[k + 1], I1[k]), "Clay")
    mb.face_ids((O0[0], I0[0], I1[0], O1[0]), "Clay")
    mb.face_ids((I0[n], O0[n], O1[n], I1[n]), "Clay")


def tile_plane(mb, P, lu, lv, tr):
    """Barrel tiles (pans + caps) over a slope frame P(u, v, w), u 0..lu across, v 0..lv up-slope."""
    r = 0.105
    pitch_u = 2 * r + 0.035
    Lt, ex = 0.43, 0.33
    nrow = max(1, int((lv - 0.05) / ex))
    ncol = max(1, int((lu - 0.04) / pitch_u))
    u0 = (lu - ncol * pitch_u) * 0.5 + pitch_u * 0.5
    for row in range(nrow):
        vv = -0.04 + row * ex
        for col in range(ncol):
            uu = u0 + col * pitch_u + tr.uniform(-0.006, 0.006)
            g = tr.uniform(0.78, 1.12)
            mb.tint((g, g * tr.uniform(0.9, 1.04), g * tr.uniform(0.85, 1.05)))
            tile(mb, P, uu, vv, Lt, r, False, 0.016)
            if col < ncol - 1:
                uc = uu + pitch_u * 0.5
                g = tr.uniform(0.75, 1.15)
                mb.tint((g, g * tr.uniform(0.88, 1.04), g * tr.uniform(0.85, 1.05)))
                tile(mb, P, uc, vv + 0.005, Lt, r * 0.95, True, 0.016)
    mb.tint((1, 1, 1))


def pent(mb, O, U, V, lu, lv, tr, deck_mat="WoodDark"):
    """A short tiled shed strip: O = lower front corner (world), U along, V up-slope (unit vectors)."""
    N = U.cross(V).normalized()
    if N.z < 0:
        N = -N
    P = lambda uu, vv, ww: O + U * uu + V * vv + N * ww
    C = P(lu * 0.5, lv * 0.5, -0.05)
    M = Matrix(((U.x, V.x, N.x, C.x), (U.y, V.y, N.y, C.y), (U.z, V.z, N.z, C.z), (0, 0, 0, 1)))
    mb.obox(M, lu * 0.5, lv * 0.5, 0.05, deck_mat)
    tile_plane(mb, P, lu, lv, tr)


def gable_roof(mb, G, L, S, ze, pitch, ov_e=(0.45, 0.45), ov_g=0.3, R=None, rafters=True, ridge=True):
    """Gable roof in local coords: ridge along X, length L (x 0..L), span S (y 0..S), eave line at z=ze.
    G maps local -> world. ov_e = (front, back) eave overhangs, ov_g = gable overhang."""
    tp = math.tan(pitch)
    cp, sp = math.cos(pitch), math.sin(pitch)
    deck = 0.12
    zr = ze + S * 0.5 * tp
    tr = R or rng(7)
    for side in (0, 1):
        ov = ov_e[side]
        if side == 0:
            O = Vector((-ov_g, -ov, ze - ov * tp))
            U, V, N = Vector((1, 0, 0)), Vector((0, cp, sp)), Vector((0, -sp, cp))
        else:
            O = Vector((L + ov_g, S + ov, ze - ov * tp))
            U, V, N = Vector((-1, 0, 0)), Vector((0, -cp, sp)), Vector((0, sp, cp))
        Ow, Uw, Vw, Nw = slope_frame(G, O, U, V, N)
        lu = L + 2 * ov_g
        lv = (S * 0.5 + ov) / cp
        P = lambda uu, vv, ww, Ow=Ow, Uw=Uw, Vw=Vw, Nw=Nw: Ow + Uw * uu + Vw * vv + Nw * ww
        # deck (wood sheathing, visible as soffit)
        C = P(lu * 0.5, lv * 0.5, -deck * 0.5)
        M = Matrix(((Uw.x, Vw.x, Nw.x, C.x), (Uw.y, Vw.y, Nw.y, C.y), (Uw.z, Vw.z, Nw.z, C.z), (0, 0, 0, 1)))
        mb.obox(M, lu * 0.5, lv * 0.5, deck * 0.5, "WoodDark")
        # rafter tails under the overhang
        if rafters and ov > 0.05:
            nraf = int(lu / 0.6)
            for k in range(nraf + 1):
                uu = 0.15 + (lu - 0.3) * k / max(1, nraf)
                vlen = ov / cp + 0.22
                C = P(uu, vlen * 0.5 - 0.02, -deck - 0.08)
                M = Matrix(((Uw.x, Vw.x, Nw.x, C.x), (Uw.y, Vw.y, Nw.y, C.y), (Uw.z, Vw.z, Nw.z, C.z), (0, 0, 0, 1)))
                mb.obox(M, 0.04, vlen * 0.5, 0.08, "WoodDark")
        tile_plane(mb, P, lu, lv, tr)
        mb.tint((1, 1, 1))
    # ridge caps
    if ridge:
        Ow = G @ Vector((-ov_g, S * 0.5, zr + 0.03))
        Uw = (G.to_3x3() @ Vector((0, 1, 0))).normalized()
        Vw = (G.to_3x3() @ Vector((1, 0, 0))).normalized()
        Nw = (G.to_3x3() @ Vector((0, 0, 1))).normalized()
        P = lambda uu, vv, ww: Ow + Uw * uu + Vw * vv + Nw * ww
        n = int((L + 2 * ov_g) / 0.36)
        for k in range(n):
            g = tr.uniform(0.8, 1.1)
            mb.tint((g, g * 0.95, g * 0.92))
            tile(mb, P, 0.0, k * 0.36, 0.42, 0.14, True, 0.02)
        mb.tint((1, 1, 1))
        # mortar bed under the ridge
        C = G @ Vector((L * 0.5, S * 0.5, zr + 0.06))
        mb.obox(Matrix.Translation(C) @ Matrix(G.to_3x3()).to_4x4(), L * 0.5 + ov_g, 0.12, 0.07, "Stucco")
    return zr


# ----------------------------------------------------------------------------------- house
def build(coll, seed=1, W=12.0, D=11.0, GW=6.2, GD=6.5, pitch_deg=22.0):
    R = rng(seed)
    obs = []
    shell = MB("House_Shell")
    trim = MB("House_Trim")
    pitch = math.radians(pitch_deg)
    wall_tint = R.choice([(1.0, 0.97, 0.9), (1.0, 0.9, 0.76), (0.98, 0.95, 0.9), (1.0, 0.84, 0.72), (0.93, 0.95, 0.86), (1.0, 0.88, 0.84)])
    shell.tint(wall_tint)

    zA = FZ + 2.35  # window head
    # ---- exterior walls
    front_ops = [Op(1.0, 2.3, FZ + 0.75, zA, 0.4, grille=True), Op(3.2, 4.5, FZ + 0.75, zA, 0.4, grille=True),
                 Op(7.5, 8.55, FZ, FZ + 2.45, 0.52, "entry"), Op(9.6, 10.9, FZ + 0.75, zA, 0.4, grille=True)]
    back_ops = [Op(W - 3.45, W - 2.05, FZ + 1.0, zA, 0.0), Op(W - 7.15, W - 5.95, FZ, FZ + 2.3, 0.0, "french"),
                Op(W - 10.8, W - 9.5, FZ + 0.75, zA, 0.0)]  # back wall t runs from x=W to 0
    # left wall: t = D - y. Living window y 4.0..5.0, dining window y 6.3..7.5
    left_ops = [Op(D - 5.0, D - 4.0, FZ + 0.75, zA, 0.5), Op(D - 7.5, D - 6.3, FZ + 0.75, zA, 0.6)]
    right_ops = [Op(8.2, 9.5, FZ + 0.75, zA, 0.0)]
    walls = [(frame_front(W, D), W, front_ops), (frame_back(W, D), W, back_ops),
             (frame_left(W, D), D, left_ops), (frame_right(W, D), D, right_ops)]
    for i, (F, L, ops) in enumerate(walls):
        if i < 2:
            wall(shell, F, L, 0.0, ZE, 0.0, T, ops, "Stucco", "Paint", base=["in"])
        else:
            # side walls fit between front and back
            F2 = (lambda F: (lambda t, n, z: F(t + T, n, z)))(F)
            ops2 = [Op(o.a - T, o.b - T, o.z0, o.z1, o.arch, o.kind, **o.kw) for o in ops]
            wall(shell, F2, L - 2 * T, 0.0, ZE, 0.0, T, ops2, "Stucco", "Paint", base=["in"])
            ops[:] = ops2
            walls[i] = (F2, L - 2 * T, ops2)
    # plinth band and window/door joinery
    for F, L, ops in walls:
        shell.tint((wall_tint[0] * 0.8, wall_tint[1] * 0.78, wall_tint[2] * 0.74))
        fbox(shell, F, 0.0, L, -0.02, 0.0, 0.0, FZ - 0.05, "Stucco")
        shell.tint(wall_tint)
        for o in ops:
            if o.kind == "entry":
                entry_door(trim, F, o, 0.16)
            elif o.kind == "french":
                window(trim, F, Op(o.a, (o.a + o.b) * 0.5 + 0.02, o.z0 + 0.01, o.z1), 0.16, "TrimWhite", (0.3, 0.55), sill_out=False)
                window(trim, F, Op((o.a + o.b) * 0.5 - 0.02, o.b, o.z0 + 0.01, o.z1), 0.16, "TrimWhite", (0.3, 0.55), sill_out=False)
            else:
                window(trim, F, o, 0.13, "WoodDark", grille=o.kw.get("grille", False))
    # gable triangles on the side walls
    tp = math.tan(pitch)
    for F, L, ops in walls[2:]:
        tri = [(-T, ZE), (L + T, ZE), (L * 0.5, ZE + (L + 2 * T) * 0.5 * tp)]
        shell.slab(tri, F, 0.0, T, "Stucco", "Paint", "Stucco")
        # small attic vent: three clay pipes
        for k in (-1, 0, 1):
            cx = L * 0.5 + k * 0.16
            zc = ZE + (L * 0.5) * tp * 0.55
            pts = [(cx + 0.06 * math.cos(2 * math.pi * j / 10), zc + 0.06 * math.sin(2 * math.pi * j / 10)) for j in range(10)]
            trim.slab(pts, F, -0.03, 0.05, "Clay")

    # ---- interior partitions
    zt = CEIL
    parts = [
        (frame_px(5.4), T, 7.4, [Op(2.0, 5.6, FZ, FZ + 2.5, 0.5, "arch")]),
        (frame_py(7.4), T, D - T, [Op(1.0, 3.2, FZ, FZ + 2.45, 0.4, "arch"), Op(6.2, 8.4, FZ, FZ + 2.45, 0.4, "arch")]),
        (frame_py(8.6), T, D - T, [Op(3.6, 4.5, FZ, FZ + 2.1, 0, "door", deg=70), Op(5.6, 6.5, FZ, FZ + 2.1, 0, "door", deg=25),
                                   Op(7.8, 8.7, FZ, FZ + 2.1, 0, "door", deg=95)]),
        (frame_px(5.0), 8.6, W - T, []),
        (frame_px(7.2), 8.6, W - T, []),
    ]
    for F, t0, t1, ops in parts:
        F2 = (lambda F, t0: (lambda t, n, z: F(t + t0, n, z)))(F, t0)
        ops2 = [Op(o.a - t0, o.b - t0, o.z0, o.z1, o.arch, o.kind, **o.kw) for o in ops]
        wall(shell, F2, t1 - t0, FZ, zt, 0.0, TI, ops2, "Paint", "Paint", base=["in", "out"])
        for o in ops2:
            if o.kind == "door":
                interior_door(trim, F2, o, o.kw.get("deg", 60))
    # ---- floors, ceiling, beams
    shell.tint((1, 1, 1))
    shell.box(-0.05, -0.05, 0.0, W + 0.05, D + 0.05, FZ - 0.03, "Concrete")
    floors = [((T, T, 7.4, 5.4), "WoodFloor"), ((T, 5.4, 7.4, D - T), "Saltillo"), ((7.4, T, 8.6, D - T), "Saltillo"),
              ((8.6, T, W - T, 5.0), "WoodFloor"), ((8.6, 5.0, W - T, 7.2), "BathTile"), ((8.6, 7.2, W - T, D - T), "WoodFloor")]
    for (x0, y0, x1, y1), m in floors:
        shell.box(x0, y0, FZ - 0.03, x1, y1, FZ, m)
    shell.box(0.0, 0.0, CEIL, W, D, CEIL + 0.08, "Plaster")
    for k in range(6):
        x = 0.9 + k * 1.15
        trim.box(x - 0.08, T, CEIL - 0.2, x + 0.08, 5.4 - TI * 0.5, CEIL, "WoodDark")
    trim.box(T, 5.4 - TI * 0.5 - 0.16, CEIL - 0.22, 7.4, 5.4 - TI * 0.5, CEIL, "WoodDark")
    # ---- arcaded front porch centred on the entry door
    dc = 8.025
    px0, px1, PD, PT = dc - 2.95, dc + 2.95, 2.1, 0.35
    PZ = FZ + 2.5
    PW = px1 - px0
    o = (PW - 4 * 0.45) / 3
    arc_ops = [Op(0.45 + k * (o + 0.45), 0.45 + k * (o + 0.45) + o, FZ, FZ + 2.2, 0.55, "arch") for k in range(3)]
    Fp = lambda t, n, z: (px0 + t, -PD + n, z)
    shell.tint(wall_tint)
    wall(shell, Fp, PW, 0.0, PZ, 0.0, PT, arc_ops, "Stucco", "Stucco")
    side_ops = [Op(0.3, PD - PT - 0.25, FZ, FZ + 2.2, 0.55, "arch")]
    Fl = lambda t, n, z: (px0 + n, -t, z)
    Fr = lambda t, n, z: (px1 - n, -(PD - PT) + t, z)
    wall(shell, Fl, PD - PT, 0.0, PZ, 0.0, PT, side_ops, "Stucco", "Stucco")
    wall(shell, Fr, PD - PT, 0.0, PZ, 0.0, PT, side_ops, "Stucco", "Stucco")
    shell.box(px0, -PD, 0.0, px1, 0.0, FZ, "Saltillo", mats={"x-": "Stucco", "x+": "Stucco", "y-": "Stucco"})
    trim.box(px0 + PT, -PD + PT, PZ - 0.12, px1 - PT, 0.0, PZ, "WoodDark")
    for k in range(4):
        x = px0 + PT + 0.3 + k * (PW - 2 * PT - 0.6) / 3
        trim.box(x - 0.07, -PD + PT, PZ - 0.3, x + 0.07, 0.0, PZ - 0.12, "WoodDark")
    trim.box(px0, -PD, PZ, px1, 0.0, PZ + 0.06, "Concrete")
    a20 = math.radians(20)
    pent(roof_porch := MB("House_PorchRoof"), Vector((px0 - 0.35, -PD - 0.4, PZ - 0.02)), Vector((1, 0, 0)),
         Vector((0, math.cos(a20), math.sin(a20))), PW + 0.7, 0.95, R)
    for xs, sgn in ((px0 - 0.4, 1), (px1 + 0.4, -1)):
        pent(roof_porch, Vector((xs, -PD + 0.45, PZ - 0.02)), Vector((0, 1, 0)),
             Vector((sgn * math.cos(a20), 0, math.sin(a20))), PD - 1.0, 0.95, R)
    # steps in front of the centre arch
    sx0, sx1 = dc - 0.85, dc + 0.85
    shell.box(sx0, -PD - 0.34, 0.0, sx1, -PD, FZ - 0.15, "Saltillo", mats={"x-": "Stucco", "x+": "Stucco", "y-": "Stucco"})
    shell.box(sx0, -PD - 0.68, 0.0, sx1, -PD - 0.34, FZ - 0.3, "Saltillo", mats={"x-": "Stucco", "x+": "Stucco", "y-": "Stucco"})
    # hanging lantern in the porch
    lx, ly, lz = dc, -PD * 0.5, PZ - 0.95
    trim.cyl(lx, ly, 0.008, lz + 0.35, PZ - 0.12, "Iron", 6)
    trim.box(lx - 0.14, ly - 0.14, lz - 0.2, lx + 0.14, ly + 0.14, lz + 0.22, "Iron")
    trim.box(lx - 0.12, ly - 0.12, lz - 0.17, lx + 0.12, ly + 0.12, lz + 0.18, "LampWarm")
    trim.box(lx - 0.18, ly - 0.18, lz + 0.22, lx + 0.18, ly + 0.18, lz + 0.27, "Iron")
    trim.cyl(lx, ly, 0.05, lz + 0.27, lz + 0.36, "Iron", 8)
    porch_light = ((lx, ly, lz - 0.3), 40.0)
    # chimney on the left wall with fireplace inside
    cy0, cy1 = 2.2, 3.4
    zr = ZE + D * 0.5 * tp
    shell.tint(wall_tint)
    shell.box(-0.62, cy0, 0.0, 0.0, cy1, zr + 0.9, "Stucco")
    shell.box(-0.68, cy0 - 0.06, zr + 0.9, 0.06, cy1 + 0.06, zr + 1.0, "Stucco")
    trim.box(-0.5, cy0 + 0.15, zr + 1.0, -0.12, cy1 - 0.15, zr + 1.25, "Clay")
    trim.box(-0.62, cy0 + 0.05, zr + 1.25, 0.0, cy1 - 0.05, zr + 1.33, "Clay")

    # ---- garage (front gable to the street)
    gx0, gy0 = W, 0.6
    gz = 0.15
    gze = 2.95
    gshell = shell
    Fg_front = lambda t, n, z: (gx0 + t, gy0 + n, z)
    Fg_back = lambda t, n, z: (gx0 + GW - t, gy0 + GD - n, z)
    Fg_right = lambda t, n, z: (gx0 + GW - n, gy0 + T + t, z)
    gdoor = Op(0.6, GW - 0.6, gz, 2.4, 0.0, "garage")
    wall(gshell, Fg_front, GW, 0.0, gze, 0.0, T, [gdoor], "Stucco", "Paint")
    wall(gshell, Fg_back, GW, 0.0, gze, 0.0, T, [], "Stucco", "Paint")
    wall(gshell, Fg_right, GD - 2 * T, 0.0, gze, 0.0, T, [Op(2.0, 3.0, gz, 2.2, 0.0, "door")], "Stucco", "Paint")
    gtp = math.tan(math.radians(24))
    for F in (Fg_front, Fg_back):
        gshell.slab([(-0.0, gze), (GW, gze), (GW * 0.5, gze + GW * 0.5 * gtp)], F, 0.0, T, "Stucco", "Paint", "Stucco")
    gshell.box(gx0, gy0, 0.0, gx0 + GW, gy0 + GD, gz, "Concrete")
    # sectional garage door
    nsec = 4
    hsec = (2.4 - gz) / nsec
    for s in range(nsec):
        z0 = gz + s * hsec
        fbox(trim, Fg_front, 0.6, GW - 0.6, 0.12, 0.17, z0 + 0.006, z0 + hsec - 0.006, "TrimWhite")
        for p in range(6):
            pw = (GW - 1.2 - 0.3) / 6
            t0 = 0.75 + p * pw
            fbox(trim, Fg_front, t0 + 0.04, t0 + pw - 0.04, 0.108, 0.12, z0 + 0.09, z0 + hsec - 0.09, "TrimWhite")
    # side door of the garage
    fbox(trim, Fg_right, 2.02, 2.98, 0.12, 0.17, gz, 2.18, "WoodDark")
    # garage roof: ridge along Y (front gable), left eave tucked against the house wall
    Gg = Matrix.Translation((gx0 + GW, gy0, 0.0)) @ Matrix.Rotation(math.radians(90), 4, "Z")
    roof = MB("House_Roof")
    gable_roof(roof, Gg, GD, GW, gze, math.radians(24), ov_e=(0.4, 0.0), ov_g=0.35, R=R)

    # ---- main roof
    gable_roof(roof, Matrix.Identity(4), W, D, ZE, pitch, ov_e=(0.5, 0.5), ov_g=0.35, R=R)

    # ---- lanterns
    lights = []
    for (x, y, z) in ((7.25, -0.02, FZ + 1.9), (8.8, -0.02, FZ + 1.9), (gx0 + 0.35, gy0 - 0.02, 2.3)):
        trim.box(x - 0.1, y - 0.2, z - 0.2, x + 0.1, y, z + 0.2, "Iron", skip="")
        trim.box(x - 0.075, y - 0.18, z - 0.15, x + 0.075, y - 0.02, z + 0.12, "LampWarm")
        trim.box(x - 0.13, y - 0.23, z + 0.2, x + 0.13, y + 0.0, z + 0.25, "Iron")
        lights.append(((x, y - 0.3, z), 25.0))
    lights.append(porch_light)

    obs.append(shell.build(coll, bevel=0.012))
    obs.append(trim.build(coll, bevel=0.004))
    obs.append(roof.build(coll))
    obs.append(roof_porch.build(coll))
    # ---- furniture
    obs += FU.furnish_spanish(coll, R, W, D, FZ, CEIL, T, TI)
    return obs, lights, dict(W=W, D=D, GW=GW, GD=GD, gx0=gx0, gy0=gy0, FZ=FZ)
