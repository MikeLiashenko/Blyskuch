"""Signed distance primitives (numpy, vectorised over (N, 3) point arrays) and helpers to mesh them with OpenVDB.

Runs inside Blender (numpy + openvdb are bundled there).
"""
import numpy as np

F = np.float32


def _v(a):
    return np.asarray(a, F)


def length(p):
    return np.sqrt(np.einsum("ij,ij->i", p, p))


def smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b * (1 - h) + a * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def sub(a, b, k=0.0):
    """a minus b"""
    return smax(a, -b, k) if k > 0 else np.maximum(a, -b)


def sphere(p, c, r):
    return length(p - _v(c)) - r


def rot_frame(fwd, up):
    """3x3 rows = local x, y, z axes from a forward (local y) and an up hint (local z)."""
    y = _v(fwd) / np.linalg.norm(fwd)
    z = _v(up) - y * np.dot(up, y)
    z /= np.linalg.norm(z)
    x = np.cross(y, z)
    return np.stack([x, y, z])


def to_local(p, c, R=None):
    q = p - _v(c)
    return q if R is None else q @ R.T


def ellipsoid(p, c, r, R=None):
    q = to_local(p, c, R)
    r = _v(r)
    k0 = length(q / r)
    k1 = length(q / (r * r))
    return (k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)).astype(F)


def box(p, c, b, rad=0.0, R=None):
    q = np.abs(to_local(p, c, R)) - (_v(b) - rad)
    return length(np.maximum(q, 0)) + np.minimum(q.max(1), 0) - rad


def plane(p, p0, n):
    n = _v(n) / np.linalg.norm(n)
    return (p - _v(p0)) @ n


def capsule(p, a, b, r):
    a, b = _v(a), _v(b)
    pa, ba = p - a, b - a
    h = np.clip((pa @ ba) / np.dot(ba, ba), 0, 1)
    return length(pa - h[:, None] * ba) - r


def round_cone(p, a, b, r1, r2):
    """Capsule with different end radii (iq's sdRoundCone)."""
    a, b = _v(a), _v(b)
    ba = b - a
    l2 = float(np.dot(ba, ba))
    rr = r1 - r2
    a2 = l2 - rr * rr
    il2 = 1.0 / l2
    pa = p - a
    y = pa @ ba
    z = y - l2
    w = pa * l2 - y[:, None] * ba
    x2 = np.einsum("ij,ij->i", w, w)
    y2 = y * y * l2
    z2 = z * z * l2
    k = np.sign(rr) * rr * rr * x2
    d3 = (np.sqrt(np.maximum(x2 * a2 * il2, 0)) + y * rr) * il2 - r1
    d1 = np.sqrt(x2 + z2) * il2 - r2
    d2 = np.sqrt(x2 + y2) * il2 - r1
    out = np.where(np.sign(z) * a2 * z2 > k, d1, np.where(np.sign(y) * a2 * y2 < k, d2, d3))
    return out.astype(F)


def chain(p, pts, radii, k=0.0):
    """Smooth union of round cones along a polyline."""
    d = None
    for i in range(len(pts) - 1):
        e = round_cone(p, pts[i], pts[i + 1], radii[i], radii[i + 1])
        d = e if d is None else smin(d, e, k)
    return d


def noise3(p, freq, seed=0, octaves=3):
    """Cheap smooth 3D noise in [-1, 1] from random plane waves (no lattice artefacts at these scales)."""
    rng = np.random.default_rng(seed)
    out = np.zeros(len(p), F)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        for _ in range(4):
            d = rng.normal(size=3)
            d /= np.linalg.norm(d)
            out += amp * np.sin((p @ d) * freq * (2.0 ** o) * 6.2831 + rng.uniform(0, 6.2831)).astype(F)
            tot += amp
        amp *= 0.5
    return out / tot * 1.6


def grid_points(lo, hi, vox):
    lo, hi = _v(lo), _v(hi)
    n = np.ceil((hi - lo) / vox).astype(int) + 1
    return lo, n


def mesh_sdf(fn, lo, hi, vox, chunk=1_500_000):
    """Evaluates fn over a voxel grid and extracts the zero level set as quads -> (verts (V,3), quads (Q,4))."""
    import openvdb as vdb
    lo, n = grid_points(lo, hi, vox)
    xs = lo[0] + np.arange(n[0], dtype=F) * vox
    ys = lo[1] + np.arange(n[1], dtype=F) * vox
    zs = lo[2] + np.arange(n[2], dtype=F) * vox
    vol = np.empty((n[0], n[1], n[2]), F)
    # slabs along x keep the temporaries small
    per = max(1, chunk // (n[1] * n[2]))
    for i0 in range(0, n[0], per):
        i1 = min(n[0], i0 + per)
        X, Y, Z = np.meshgrid(xs[i0:i1], ys, zs, indexing="ij")
        P = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
        vol[i0:i1] = fn(P).reshape(X.shape)
    g = vdb.FloatGrid(float(vox * 3))
    g.copyFromArray(vol)
    v, q = g.convertToQuads(0.0)
    v = v.astype(np.float64) * vox + lo
    return v, q
