"""Jack's clothes as signed distance shells round a real body.

The base body is the Rocketbox Delivery_Male_01 avatar (jack_base.py); its signed distance field
(jack_body_sdf.py, 4 mm grid) drives every garment, so they follow real anatomy instead of primitives.
Same frame as jack_parts.py: metres, Z up, facing -Y, left = +X. Functions take (N, 3) points.
"""
import os

import numpy as np

import sdf as S
from sdf import smin, smax, sub, sphere, ellipsoid, box, plane, round_cone, noise3
from jack_parts import H, side, smoothstep, arm_pts, ROOT

_BODY = {}


def body(p, soft=False):
    """signed distance to the base body (trilinear in the cached grid; outside the grid >= +0.3).
    soft: the field blurred by ~1 cm - shirt collar, buttons and pockets of the base don't show through"""
    if not _BODY:
        z = np.load(os.path.join(ROOT, "RawAssets", "Jack", "cache", "body_sdf.npz"))
        _BODY.update(g=z["g"], soft=z["soft"], lo=z["lo"].astype(np.float32), vox=float(z["vox"]))
    g, lo, vox = _BODY["soft" if soft else "g"], _BODY["lo"], _BODY["vox"]
    p = np.asarray(p, np.float32)
    f = (p - lo) / vox
    n = np.array(g.shape) - 1
    i = np.clip(np.floor(f).astype(np.int64), 0, n - 1)
    t = np.clip(f - i, 0.0, 1.0).astype(np.float32)
    out = np.zeros(len(p), np.float32)
    for dx in (0, 1):
        wx = t[:, 0] if dx else 1 - t[:, 0]
        for dy in (0, 1):
            wy = t[:, 1] if dy else 1 - t[:, 1]
            for dz in (0, 1):
                wz = t[:, 2] if dz else 1 - t[:, 2]
                out += wx * wy * wz * g[i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz]
    outside = np.any((f < 0) | (f > n), axis=1)
    out[outside] = np.maximum(out[outside], 0.3)
    return out


def probe(start, direction, lo=0.0, hi=0.4, steps=800):
    """first point along a ray where it enters the body"""
    start, direction = np.asarray(start, np.float32), np.asarray(direction, np.float32)
    ts = np.linspace(lo, hi, steps).astype(np.float32)
    pts = start[None] + ts[:, None] * direction[None]
    k = int(np.argmax(body(pts) < 0))
    return pts[k]


def wrist_cut(p, s, back=0.018):
    """> 0 past the sleeve end (towards the hand)"""
    u, f, h = arm_pts(s)
    ax = (h - f) / np.linalg.norm(h - f)
    return (p - (h - ax * back)) @ ax


def carve(d, groove, depth):
    """cut a groove (a thin region) into the surface of d"""
    return np.maximum(d, -np.maximum(groove, -(d + depth)))


# ============================================================================================ jacket
def jacket(p):
    b = body(p, soft=True)
    x = np.abs(p[:, 0])
    nk = H("Neck")
    # loose on the torso, closer on the arms; straight-sided below the chest so the hem hangs
    off = 0.02 - 0.004 * smoothstep(0.2, 0.32, x)
    hull = ellipsoid(p, (0, 0.0, 0.97), (0.2, 0.152, 0.26))
    hull = smax(hull, -(p[:, 2] - 0.78), 0.0)
    t = smin(b - off, hull, 0.05)
    # fabric: soft folds, stronger at the elbows, the waist and the armpits
    wav = 0.0011 + 0.0016 * np.exp(-((p[:, 2] - 0.98) ** 2) / 0.004)
    for s in (1, -1):
        wav = wav + 0.003 * np.exp(-np.sum((p - side("# Forearm", s)) ** 2, 1) / 0.006)
        pit = side("# UpperArm", s) + np.array([-s * 0.04, 0, -0.06], np.float32)
        wav = wav + 0.002 * np.exp(-np.sum((p - pit) ** 2, 1) / 0.003)
    d = t + noise3(p, 15.0, seed=7, octaves=3) * wav
    # hem with a draw cord
    d = smax(d, -(p[:, 2] - 0.80), 0.006)
    d = smin(d, smax(t - 0.004, np.abs(p[:, 2] - 0.816) - 0.012, 0.004), 0.004)
    # sleeves end above the wrist with a cuff, hollow so the hand goes in
    for s in (1, -1):
        cut = wrist_cut(p, s)
        d = smax(d, cut, 0.004)
        cuff = smax(smax(b - 0.021, -(cut + 0.05), 0.0), cut, 0.003)
        d = smin(d, cuff, 0.006)
        hole = smax(smax(b - 0.006, -(cut + 0.08), 0.0), -(p[:, 0] * s - 0.35), 0.0)
        d = sub(d, hole, 0.002)
    # stand-up collar: the shell round the neck cut by a plane (higher at the back), hollow inside
    # (higher at the back), 1 cm thick, hollow inside; never round the chin
    top = plane(p, (0, nk[1] - 0.07, nk[2] + 0.028), (0, -0.3, 0.954))
    above = p[:, 2] - (nk[2] - 0.06)
    d = smax(d, top, 0.003)
    cav = smax(b - 0.009, -above, 0.0)
    d = sub(d, cav, 0.002)
    d = smax(d, -ellipsoid(p, (0, -0.035, 1.645), (0.1, 0.13, 0.12)), 0.004)
    # front zip groove
    groove = np.maximum(np.abs(p[:, 0]) - 0.0016, p[:, 1] + 0.02)
    d = carve(d, groove, 0.0018)
    # chest pockets with flaps, on the chest surface
    for s in (1, -1):
        c = probe((s * 0.09, -0.3, 1.30), (0, 1, 0), 0.0, 0.3) + np.array([0, -0.024, 0], np.float32)
        pk = box(p, c, (0.044, 0.05, 0.052), 0.008)
        d = smin(d, np.maximum(t - 0.005, pk), 0.002)
        flap = np.maximum(t - 0.0085, box(p, c + np.array([0, 0, 0.044]), (0.048, 0.055, 0.012), 0.004))
        d = smin(d, flap, 0.0015)
    # yoke seam across chest and back; shoulder seams round the arm holes
    seam = np.abs(p[:, 2] - (1.395 + 0.02 * (p[:, 1] > 0))) - 0.0009
    d = carve(d, seam, 0.0012)
    for s in (1, -1):
        u = side("# UpperArm", s)
        r = np.linalg.norm(p - (u + np.array([-s * 0.02, 0, 0.0], np.float32)), axis=1)
        sl = np.maximum(np.abs(r - 0.085) - 0.0009, -(p[:, 0] * s - 0.12))
        d = carve(d, sl, 0.0012)
    return d


# ============================================================================================ trousers
def pants(p):
    b = body(p)
    x = np.abs(p[:, 0])
    off = 0.013 + 0.012 * smoothstep(0.45, 0.2, p[:, 2])  # looser towards the hem, over the boots
    hips = ellipsoid(p, (0, 0.0, 0.96), (0.19, 0.14, 0.12))
    base = smin(b - off, hips, 0.03)
    base = smax(base, x - 0.3, 0.0)
    w = 0.0012
    for s in (1, -1):
        w = w + 0.003 * np.exp(-np.sum((p - side("# Calf", s)) ** 2, 1) / 0.004)
        w = w + 0.0035 * np.exp(-((p[:, 2] - 0.18) ** 2) / 0.0025) * (np.abs(p[:, 0] - s * 0.11) < 0.12)
    d = base + noise3(p, 14.0, seed=9, octaves=3) * w
    d = smax(d, p[:, 2] - 1.06, 0.004)
    d = smax(d, -(p[:, 2] - 0.15), 0.004)
    for s in (1, -1):
        t, c = side("# Thigh", s), side("# Calf", s)
        mid = t + (c - t) * 0.55
        surf = probe(mid + np.array([s * 0.3, 0, 0], np.float32), (-s, 0, 0), 0.0, 0.3)
        cpos = surf + np.array([-s * 0.006, -0.004, 0], np.float32)
        R = S.rot_frame((0, -1, 0), (c - t) * -1.0)
        pk = box(p, cpos, (0.03, 0.068, 0.085), 0.01, R)
        d = smin(d, np.maximum(base - 0.006, pk), 0.002)
        flap = np.maximum(base - 0.009, box(p, cpos + np.array([0, 0, 0.07]), (0.035, 0.073, 0.016), 0.005))
        d = smin(d, flap, 0.0015)
    # waistband
    d = smin(d, smax(base - 0.004, np.abs(p[:, 2] - 1.04) - 0.016, 0.003), 0.002)
    return d


# ============================================================================================ boots
def boot(p, s):
    b = body(p)
    ank = side("# Foot", s)
    top = ank[2] + 0.115
    d = b - 0.008
    shaft = round_cone(p, ank + np.array([0, 0.01, -0.04]), ank + np.array([0, 0.012, 0.11]), 0.058, 0.056)
    d = smin(d, shaft, 0.03)
    d = smax(d, p[:, 2] - top, 0.004)
    # padded collar
    pad = round_cone(p, ank + np.array([0, 0.012, 0.09]), ank + np.array([0, 0.014, 0.115]), 0.061, 0.061)
    d = smin(d, smax(pad, p[:, 2] - top, 0.0), 0.006)
    # lug sole following the foot outline, welt line above it
    sole = smax(b - 0.013, p[:, 2] - 0.028, 0.004)
    lugs = np.sin(p[:, 1] * 260.0) * 0.5 + 0.5
    sole = sole + (p[:, 2] < 0.008) * lugs * 0.002
    d = smin(d, sole, 0.003)
    d = carve(d, np.abs(p[:, 2] - 0.03) - 0.0012, 0.0015)
    d = smax(d, 0.02 - p[:, 0] * s, 0.0)  # this foot only
    d = smax(d, -p[:, 2], 0.001)
    return d


# ============================================================================================ cap
CAP_C = np.array([0.0, -0.013, 1.703], np.float32)
CAP_R = np.array([0.097, 0.117, 0.1], np.float32)
CAP_IN = 0.006  # crown thickness + clearance: the head is pressed inside CAP_R - CAP_IN


def cap_band(p):
    """> 0 above the cap's lower edge"""
    eye = 0.5 * (H("LEye") + H("REye"))
    front = probe((0, -0.3, eye[2] + 0.05), (0, 1, 0), 0.0, 0.35)
    return plane(p, (0, front[1], eye[2] + 0.04), (0, 0.33, 0.944))


def cap(p):
    eye = 0.5 * (H("LEye") + H("REye"))
    front = probe((0, -0.3, eye[2] + 0.05), (0, 1, 0), 0.0, 0.35)
    crown = ellipsoid(p, CAP_C, CAP_R)
    # band: just above the brows at the front, over the ears, down towards the nape at the back
    d = smax(crown, -cap_band(p), 0.002)
    d = smax(d, -(p[:, 2] - (eye[2] - 0.03)), 0.0)
    for ang in (-60, 0, 60):
        a = np.radians(ang)
        n = np.array([np.cos(a), -np.sin(a), 0], np.float32)
        seam = np.abs((p - np.array([0, eye[1] + 0.08, 0], np.float32)) @ n) - 0.0006
        d = carve(d, seam, 0.0009)
    d = smin(d, sphere(p, CAP_C + np.array([0, 0, CAP_R[2]], np.float32), 0.0055), 0.002)
    # brim: curved oval slab tilted down a little at the front
    q = p - np.array([0, front[1] - 0.035, eye[2] + 0.044], np.float32)
    ca, sa = np.cos(np.radians(-12)), np.sin(np.radians(-12))
    qy = q[:, 1] * ca - q[:, 2] * sa
    qz = q[:, 1] * sa + q[:, 2] * ca
    qz = qz + 2.4 * q[:, 0] ** 2
    plan = np.sqrt((q[:, 0] / 0.09) ** 2 + (qy / 0.07) ** 2) - 1.0
    brim = np.maximum(plan * 0.07, np.abs(qz) - 0.0032)
    brim = np.maximum(brim, -(qy + 0.03))
    d = smin(d, brim, 0.004)
    return d
