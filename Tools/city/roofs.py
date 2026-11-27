"""Roof builders beyond the gable in house_spanish: hip roofs (barrel tile or asphalt shingle), shed strips,
flat roofs with parapet coping. Local roof coords: x 0..L along the ridge, y 0..S across, eave line at z=ze;
G maps local -> world.
"""
import math

from mathutils import Matrix, Vector

from house_spanish import slope_frame, tile
from kit import rng


def _M(U, V, N, C):
    return Matrix(((U.x, V.x, N.x, C.x), (U.y, V.y, N.y, C.y), (U.z, V.z, N.z, C.z), (0, 0, 0, 1)))


def quad_slab(mb, P, uv, wb, wt, mat):
    """Thin slab over a quad given in slope coords uv=[(u,v)]*4; wb(v)/wt(v): bottom/top offsets."""
    b = [mb._vid(P(u, v, wb(v))) for u, v in uv]
    t = [mb._vid(P(u, v, wt(v))) for u, v in uv]
    mb.face_ids(t, mat)
    mb.face_ids(b[::-1], mat)
    for i in range(4):
        j = (i + 1) % 4
        mb.face_ids((b[i], b[j], t[j], t[i]), mat)


def _planes(G, L, S, ze, pitch, ov):
    tp, cp, sp = math.tan(pitch), math.cos(pitch), math.sin(pitch)
    z0 = ze - ov * tp
    defs = [(Vector((-ov, -ov, z0)), Vector((1, 0, 0)), Vector((0, cp, sp)), L + 2 * ov, True),
            (Vector((L + ov, S + ov, z0)), Vector((-1, 0, 0)), Vector((0, -cp, sp)), L + 2 * ov, True),
            (Vector((-ov, S + ov, z0)), Vector((0, -1, 0)), Vector((cp, 0, sp)), S + 2 * ov, False),
            (Vector((L + ov, -ov, z0)), Vector((0, 1, 0)), Vector((-cp, 0, sp)), S + 2 * ov, False)]
    out = []
    for O, U, V, lu, main in defs:
        Ow, Uw, Vw, Nw = slope_frame(G, O, U, V, U.cross(V))
        out.append((Ow, Uw, Vw, Nw, lu, main))
    return out, (S * 0.5 + ov) / cp


def _tiles_clipped(mb, P, lu, lv, cp, tr):
    r = 0.105
    pu = 2 * r + 0.035
    Lt, ex = 0.43, 0.33
    nrow = max(1, int((lv - Lt * 0.5) / ex) + 1)
    ncol = max(1, int((lu - 0.04) / pu))
    u0 = (lu - ncol * pu) * 0.5 + pu * 0.5
    for row in range(nrow):
        vv = -0.04 + row * ex
        if vv > lv - 0.12:
            break
        vm = min(lv, vv + Lt * 0.5)
        lo, hi = vm * cp, lu - vm * cp
        for col in range(ncol):
            uu = u0 + col * pu + tr.uniform(-0.006, 0.006)
            if uu - r > lo - 0.06 and uu + r < hi + 0.06:
                g = tr.uniform(0.78, 1.12)
                mb.tint((g, g * tr.uniform(0.9, 1.04), g * tr.uniform(0.85, 1.05)))
                tile(mb, P, uu, vv, min(Lt, lv - vv + 0.02), r, False, 0.016)
            uc = uu + pu * 0.5
            if col < ncol - 1 and uc - r > lo - 0.06 and uc + r < hi + 0.06:
                g = tr.uniform(0.75, 1.15)
                mb.tint((g, g * tr.uniform(0.88, 1.04), g * tr.uniform(0.85, 1.05)))
                tile(mb, P, uc, vv + 0.005, min(Lt, lv - vv + 0.02), r * 0.95, True, 0.016)
    mb.tint((1, 1, 1))


def _shingles(mb, P, lu, lv, cp, tr, col, hips=True):
    ex, Ls, th, tab = 0.143, 0.3, 0.011, 0.333
    row = 0
    while True:
        vb = -0.03 + row * ex
        if vb >= lv - 0.04:
            break
        vt = min(vb + Ls, lv + 0.01)
        if hips:
            lob, hib, lot, hit = vb * cp, lu - vb * cp, vt * cp, lu - vt * cp
        else:
            lob, hib, lot, hit = 0.0, lu, 0.0, lu
        u = min(lob, lot) - tr.uniform(0.0, tab) - (row % 2) * tab * 0.5
        wb = (lambda vb, vt: (lambda v: th * 2.0 * (1.0 - (v - vb) / (vt - vb))))(vb, vt)
        wt = (lambda wb: (lambda v: wb(v) + th))(wb)
        while u < max(hib, hit):
            u1 = u + tab - 0.006
            b0, b1 = max(u, lob), min(u1, hib)
            t0, t1 = max(u, lot), min(u1, hit)
            if b1 - b0 > 0.01 or t1 - t0 > 0.01:
                b1, t1 = max(b1, b0), max(t1, t0)
                g = tr.uniform(0.72, 1.18)
                mb.tint((col[0] * g, col[1] * g * tr.uniform(0.95, 1.05), col[2] * g))
                quad_slab(mb, P, [(b0, vb), (b1, vb), (t1, vt), (t0, vt)], wb, wt, "Shingle")
            u += tab
        row += 1
    mb.tint((1, 1, 1))


def _shingle_caps(mb, P, lu, lv, cp, tr, col, main):
    """Cap shingles folded over the hips (both edges of each plane) and the ridge (main planes)."""
    w = 0.17
    wb = lambda v: 0.026
    wt = lambda v: 0.04
    n = int(lv / 0.2)
    for k in range(n):
        v0, v1 = k * lv / n, min(lv, (k + 1) * lv / n + 0.04)
        g = tr.uniform(0.75, 1.1)
        mb.tint((col[0] * g, col[1] * g, col[2] * g))
        quad_slab(mb, P, [(v0 * cp, v0), (v0 * cp + w, v0), (v1 * cp + w, v1), (v1 * cp, v1)], wb, wt, "Shingle")
        quad_slab(mb, P, [(lu - v0 * cp - w, v0), (lu - v0 * cp, v0), (lu - v1 * cp, v1), (lu - v1 * cp - w, v1)], wb, wt, "Shingle")
    if main:
        a, b = lv * cp, lu - lv * cp
        m = max(1, int((b - a) / 0.25))
        for k in range(m):
            u0, u1 = a + (b - a) * k / m, a + (b - a) * (k + 1) / m + 0.03
            g = tr.uniform(0.75, 1.1)
            mb.tint((col[0] * g, col[1] * g, col[2] * g))
            quad_slab(mb, P, [(u0, lv - 0.19), (u1, lv - 0.19), (u1, lv + 0.01), (u0, lv + 0.01)], wb, wt, "Shingle")
    mb.tint((1, 1, 1))


def _cap_line(mb, A, B, tr, lift=0.1):
    """Barrel caps + mortar bed along a world line A->B (hip or ridge)."""
    Vh = (B - A)
    ln = Vh.length
    if ln < 0.05:
        return
    Vh.normalize()
    up = Vector((0, 0, 1))
    Nh = (up - Vh * up.dot(Vh)).normalized()
    Uh = Vh.cross(Nh).normalized()
    A2 = A + Nh * lift
    P = lambda uu, vv, ww: A2 + Uh * uu + Vh * vv + Nh * ww
    C = A + Nh * (lift * 0.6) + Vh * (ln * 0.5)
    mb.tint((0.95, 0.92, 0.86))
    mb.obox(_M(Uh, Vh, Nh, C), 0.1, ln * 0.5, 0.07, "Stucco")
    n = max(1, int(ln / 0.36))
    for k in range(n):
        g = tr.uniform(0.8, 1.1)
        mb.tint((g, g * 0.95, g * 0.92))
        tile(mb, P, 0.0, k * ln / n, ln / n + 0.06, 0.14, True, 0.02)
    mb.tint((1, 1, 1))


def hip_roof(mb, G, L, S, ze, pitch, ov=0.6, R=None, cover="tile", col=(1, 1, 1), deck_mat="WoodDark",
             fascia="TrimWhite"):
    """Four-sided hip roof over L x S (L >= S), equal pitch, uniform overhang ov."""
    tr = R or rng(5)
    cp = math.cos(pitch)
    planes, lv = _planes(G, L, S, ze, pitch, ov)
    deck = 0.12
    for Ow, Uw, Vw, Nw, lu, main in planes:
        P = lambda uu, vv, ww, Ow=Ow, Uw=Uw, Vw=Vw, Nw=Nw: Ow + Uw * uu + Vw * vv + Nw * ww
        top = lu - 2 * lv * cp
        poly = [(0, 0), (lu, 0), (lu - lv * cp, lv), (lv * cp, lv)] if top > 1e-3 else [(0, 0), (lu, 0), (lu * 0.5, lv)]
        F = lambda t, n, z, P=P: P(t, z, -n)
        mb.slab(poly, F, 0.0, deck, deck_mat)
        # fascia board along the eave, mitred at the corners
        if fascia:
            e = 0.035
            quad_slab(mb, P, [(-e * cp, -e), (lu + e * cp, -e), (lu, 0.0), (0.0, 0.0)],
                      lambda v: -0.24, lambda v: 0.015, fascia)
        if cover == "tile":
            _tiles_clipped(mb, P, lu, lv, cp, tr)
        else:
            _shingles(mb, P, lu, lv, cp, tr, col)
            _shingle_caps(mb, P, lu, lv, cp, tr, col, main and top > 1e-3)
        if cover == "tile" and main:
            # hips from both ends of this plane
            for A, B in ((P(0, 0, 0), P(lv * cp, lv, 0)), (P(lu, 0, 0), P(lu - lv * cp, lv, 0))):
                _cap_line(mb, A, B, tr)
    if cover == "tile":
        Ow, Uw, Vw, Nw, lu, main = planes[0]
        P = lambda uu, vv, ww: Ow + Uw * uu + Vw * vv + Nw * ww
        _cap_line(mb, P(lv * cp - 0.1, lv, 0), P(lu - lv * cp + 0.1, lv, 0), tr, lift=0.04)
    return ze + S * 0.5 * math.tan(pitch)


def shed(mb, O, U, V, lu, lv, tr, cover="tile", col=(1, 1, 1), deck_mat="WoodDark", fascia=None):
    """Single sloped strip (porch roof): O lower front corner, U along, V up-slope (unit, world)."""
    N = U.cross(V).normalized()
    if N.z < 0:
        N = -N
    P = lambda uu, vv, ww: O + U * uu + V * vv + N * ww
    mb.obox(_M(U, V, N, P(lu * 0.5, lv * 0.5, -0.05)), lu * 0.5, lv * 0.5, 0.05, deck_mat)
    if fascia:
        quad_slab(mb, P, [(0, -0.03), (lu, -0.03), (lu, 0.0), (0, 0.0)], lambda v: -0.2, lambda v: 0.012, fascia)
    if cover == "tile":
        from house_spanish import tile_plane
        tile_plane(mb, P, lu, lv, tr)
    else:
        _shingles(mb, P, lu, lv, 1.0, tr, col, hips=False)
        wb, wt = (lambda v: 0.026), (lambda v: 0.04)
        mb.tint(col)
        quad_slab(mb, P, [(0, lv - 0.18), (lu, lv - 0.18), (lu, lv + 0.01), (0, lv + 0.01)], wb, wt, "Shingle")
        mb.tint((1, 1, 1))


def flat_roof(mb, x0, y0, x1, y1, z, T, parapet, R=None, coping="FrameBlack", hvac=True):
    """Roof membrane inside parapet walls (walls themselves rise to z + parapet), metal coping, rooftop kit."""
    tr = R or rng(3)
    mb.box(x0 + T - 0.02, y0 + T - 0.02, z - 0.08, x1 - T + 0.02, y1 - T + 0.02, z, "Gravel")
    zt = z + parapet
    e = 0.035
    for a in ((x0 - e, y0 - e, x1 + e, y0 + T + e), (x0 - e, y1 - T - e, x1 + e, y1 + e),
              (x0 - e, y0 + T + e, x0 + T + e, y1 - T - e), (x1 - T - e, y0 + T + e, x1 + e, y1 - T - e)):
        mb.box(a[0], a[1], zt, a[2], a[3], zt + 0.04, coping)
    if hvac and (x1 - x0) > 6:
        cx = x0 + (x1 - x0) * tr.uniform(0.55, 0.75)
        cy = y0 + (y1 - y0) * tr.uniform(0.55, 0.75)
        mb.box(cx - 0.6, cy - 0.45, z, cx + 0.6, cy + 0.45, z + 0.12, "Concrete")
        mb.box(cx - 0.5, cy - 0.38, z + 0.12, cx + 0.5, cy + 0.38, z + 0.92, "Steel")
        mb.cyl(cx, cy, 0.3, z + 0.92, z + 0.94, "Iron", 24)
        for k in range(8):
            mb.box(cx - 0.3, cy - 0.3 + k * 0.08, z + 0.93, cx + 0.3, cy - 0.29 + k * 0.08, z + 0.95, "Steel")
        for k in range(3):
            px, py = x0 + T + 0.8 + k * 1.7, y1 - T - 1.0 - k * 0.6
            mb.cyl(px, py, 0.05, z, z + 0.45, "Iron", 10)


def gable(mb, x0, y0, L, S, ze, pitch, ov_e=0.45, ov_g=0.35, R=None, cover="shingle", col=(1, 1, 1), axis="x",
          fascia="TrimWhite", deck_mat="WoodDark"):
    """Axis-aligned gable: ridge along `axis` over a footprint starting at (x0, y0); L along the ridge, S across.
    cover: 'shingle' (asphalt) or 'metal' (ribbed sheet)."""
    tr = R or rng(9)
    tp, cp, sp = math.tan(pitch), math.cos(pitch), math.sin(pitch)
    zr = ze + S * 0.5 * tp
    if axis == "x":
        E = lambda u, v: Vector((x0 + u, y0 + v, 0.0))
        Ua, Va = Vector((1, 0, 0)), Vector((0, 1, 0))
    else:
        E = lambda u, v: Vector((x0 + v, y0 + u, 0.0))
        Ua, Va = Vector((0, 1, 0)), Vector((1, 0, 0))
    lu = L + 2 * ov_g
    lv = (S * 0.5 + ov_e) / cp
    for side in (0, 1):
        if side == 0:
            O = E(-ov_g, -ov_e) + Vector((0, 0, ze - ov_e * tp))
            U, V = Ua, Va * cp + Vector((0, 0, sp))
        else:
            O = E(L + ov_g, S + ov_e) + Vector((0, 0, ze - ov_e * tp))
            U, V = -Ua, -Va * cp + Vector((0, 0, sp))
        if cover == "metal":
            N = U.cross(V).normalized()
            if N.z < 0:
                N = -N
            P = lambda uu, vv, ww, O=O, U=U, V=V, N=N: O + U * uu + V * vv + N * ww
            mb.obox(_M(U, V, N, P(lu * 0.5, lv * 0.5, -0.04)), lu * 0.5, lv * 0.5, 0.04, deck_mat)
            mb.tint(col)
            mb.obox(_M(U, V, N, P(lu * 0.5, lv * 0.5, 0.004)), lu * 0.5, lv * 0.5, 0.004, "Aluminum")
            n = int(lu / 0.23)
            for k in range(n + 1):
                uu = k * lu / max(1, n)
                mb.obox(_M(U, V, N, P(uu, lv * 0.5, 0.022)), 0.018, lv * 0.5, 0.018, "Aluminum")
            mb.tint((1, 1, 1))
            if fascia:
                quad_slab(mb, P, [(0, -0.03), (lu, -0.03), (lu, 0.0), (0, 0.0)], lambda v: -0.2, lambda v: 0.012, fascia)
        else:
            shed(mb, O, U, V, lu, lv, tr, "shingle", col, deck_mat=deck_mat, fascia=fascia)
    # ridge cap
    A = E(-ov_g, S * 0.5) + Vector((0, 0, zr + 0.02))
    B = E(L + ov_g, S * 0.5) + Vector((0, 0, zr + 0.02))
    if axis == "x":
        mb.box(A.x, A.y - 0.14, A.z - 0.04, B.x, A.y + 0.14, A.z + 0.05, "Aluminum" if cover == "metal" else "Shingle")
    else:
        mb.box(A.x - 0.14, A.y, A.z - 0.04, A.x + 0.14, B.y, A.z + 0.05, "Aluminum" if cover == "metal" else "Shingle")
    return zr
