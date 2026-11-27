"""Signed distance field of Jack's base body (RawAssets/Jack/cache/base_mesh.npz from jack_base.py).

Dense surface samples with face normals in a KD-tree: distance to the nearest sample, sign from that face's
normal. Written as a 4 mm grid to cache/body_sdf.npz; jack_parts.body() samples it trilinearly.

    python Tools/character/jack_body_sdf.py
"""
import os
import time

import numpy as np
from scipy.spatial import cKDTree

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CACHE = os.path.join(ROOT, "RawAssets", "Jack", "cache")
VOX = 0.004
SPACING = 0.0012

z = np.load(os.path.join(CACHE, "base_mesh.npz"))
v, t = z["v"].astype(np.float64), z["t"]
a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
n = np.cross(b - a, c - a)
area = np.linalg.norm(n, axis=1) * 0.5
n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
rng = np.random.default_rng(1)
cnt = np.maximum(1, np.ceil(area / SPACING ** 2)).astype(int)
fi = np.repeat(np.arange(len(t)), cnt)
r1, r2 = rng.random(len(fi)), rng.random(len(fi))
s = np.sqrt(r1)
P = a[fi] * (1 - s)[:, None] + b[fi] * (s * (1 - r2))[:, None] + c[fi] * (s * r2)[:, None]
P = np.concatenate([P, v])
N = np.concatenate([n[fi], np.zeros_like(v)])
# vertex normals (area weighted) for the vertex samples
vn = np.zeros_like(v)
for k in range(3):
    np.add.at(vn, t[:, k], n * area[:, None])
vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
N[len(fi):] = vn
print("samples", len(P))
tree = cKDTree(P)

lo = np.array([-0.74, -0.27, -0.03])
hi = np.array([0.74, 0.24, 1.86])
shape = np.ceil((hi - lo) / VOX).astype(int) + 1
xs, ys, zs = [lo[i] + np.arange(shape[i]) * VOX for i in range(3)]
G = np.empty(shape, np.float32)
t0 = time.time()
for i in range(shape[0]):
    X, Y, Z = np.meshgrid(xs[i:i + 1], ys, zs, indexing="ij")
    q = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
    d, j = tree.query(q, k=4, workers=-1)
    # sign: vote of the 4 nearest samples' normals (robust in creases)
    dots = np.einsum("nkd,nkd->nk", q[:, None, :] - P[j], N[j])
    sgn = np.where(dots.sum(1) >= 0, 1.0, -1.0)
    G[i] = (d[:, 0] * sgn).reshape(shape[1], shape[2])
print("grid", shape, f"{time.time() - t0:.0f}s")
# a softened copy for loose garments: no shirt collar / pocket lumps showing through the jacket
from scipy import ndimage  # noqa: E402
soft = ndimage.gaussian_filter(G, 2.5).astype(np.float32)
np.savez_compressed(os.path.join(CACHE, "body_sdf.npz"), g=G, soft=soft, lo=lo.astype(np.float32), vox=np.float32(VOX))
