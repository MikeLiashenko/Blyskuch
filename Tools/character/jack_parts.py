"""Jack, the player character: signed distance shapes of every part, fitted to the Rocketbox male skeleton.

World frame of the template armature: metres, Z up, the character faces -Y, his left is +X.
Every part function takes (N, 3) points and returns signed distances (negative inside).
"""
import json
import os

import numpy as np

import sdf as S
from sdf import smin, smax, sub, sphere, ellipsoid, box, plane, capsule, round_cone, chain, noise3

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
B = json.load(open(os.path.join(ROOT, "RawAssets", "Jack", "bones.json")))


def H(name):
    return np.array(B["Bip01 " + name]["head"], np.float32)


def mirror(p):
    return np.array([-p[0], p[1], p[2]], np.float32)


def side(name, s):
    """bone head of the left (s=+1) or right (s=-1) side"""
    return H(name.replace("#", "L" if s > 0 else "R"))


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


EYE = {1: H("LEye"), -1: H("REye")}
EYE_R = 0.0121


# ============================================================================================ head
def head_skin(p, detail=True):
    """Skull, face, jaw, ears and neck."""
    d = ellipsoid(p, (0, -0.008, 1.712), (0.0755, 0.104, 0.094))
    # flatter, slightly sloped forehead
    d = smax(d, plane(p, (0, -0.110, 1.74), (0, -0.97, 0.24)), 0.03)
    for s in (1, -1):
        d = sub(d, ellipsoid(p, (s * 0.086, -0.065, 1.70), (0.012, 0.03, 0.028)), 0.025)
    mid = ellipsoid(p, (0, -0.062, 1.648), (0.0565, 0.064, 0.072))
    d = smin(d, mid, 0.02)
    low = ellipsoid(p, (0, -0.058, 1.603), (0.05, 0.058, 0.046))
    d = smin(d, low, 0.022)
    for s in (1, -1):
        # mandible: ramus to the angle of the jaw to the chin
        jaw = chain(p, [(s * 0.0605, -0.016, 1.655), (s * 0.0525, -0.032, 1.592), (s * 0.03, -0.096, 1.562), (0, -0.106, 1.563)],
                    [0.009, 0.0115, 0.0115, 0.0135], 0.008)
        d = smin(d, jaw, 0.016)
        # cheekbones, and the soft hollow under them
        d = smin(d, ellipsoid(p, (s * 0.052, -0.087, 1.664), (0.013, 0.019, 0.010)), 0.02)
    # chin and the dent under the lower lip
    d = smin(d, ellipsoid(p, (0, -0.108, 1.573), (0.019, 0.018, 0.018)), 0.012)
    d = sub(d, ellipsoid(p, (0, -0.1295, 1.5925), (0.015, 0.005, 0.004)), 0.006)
    # muzzle (teeth arch) and lips
    d = smin(d, ellipsoid(p, (0, -0.103, 1.615), (0.031, 0.027, 0.026)), 0.012)
    d = smin(d, ellipsoid(p, (0, -0.1268, 1.6195), (0.0235, 0.0068, 0.0047)), 0.0035)
    d = smin(d, ellipsoid(p, (0, -0.1262, 1.6066), (0.0205, 0.0072, 0.0058)), 0.0035)
    d = sub(d, ellipsoid(p, (0, -0.1345, 1.6128), (0.0265, 0.0105, 0.0006)), 0.0008)
    # philtrum groove
    d = sub(d, capsule(p, (0, -0.1335, 1.6262), (0, -0.1322, 1.6355), 0.0014), 0.003)
    for s in (1, -1):
        # nasolabial folds from the nose wings past the mouth corners, mouth corners
        crease = capsule(p, (s * 0.0215, -0.1285, 1.638), (s * 0.033, -0.1185, 1.603), 0.0016)
        d = sub(d, crease, 0.0035)
        d = sub(d, sphere(p, (s * 0.0285, -0.1255, 1.6115), 0.002), 0.0025)
    # brow ridge
    for s in (1, -1):
        d = smin(d, chain(p, [(0, -0.1145, 1.6985), (s * 0.026, -0.1125, 1.7005), (s * 0.049, -0.1005, 1.6985)],
                          [0.0082, 0.0078, 0.0055], 0.004), 0.011)
    # eyes: an almond-shaped opening cut through the face in front of each eyeball, lids hugging the ball
    for s in (1, -1):
        E = EYE[s]
        op = eye_opening(p, s)
        lid = np.maximum(sphere(p, E, EYE_R + 0.0010), -op)
        lid = np.maximum(lid, (p[:, 1] - E[1]) - 0.004)
        d = sub(d, op, 0.0016)
        d = smin(d, lid, 0.0018)
        # upper lid crease and the soft dip under the brow
        d = sub(d, eye_crease(p, s), 0.003)
    # nose: bridge, tip, wings, nostrils
    d = smin(d, round_cone(p, (0, -0.1155, 1.693), (0, -0.1375, 1.6535), 0.0062, 0.0085), 0.007)
    d = smin(d, ellipsoid(p, (0, -0.1352, 1.6488), (0.0098, 0.0102, 0.0098)), 0.005)
    for s in (1, -1):
        d = smin(d, ellipsoid(p, (s * 0.0112, -0.1258, 1.6412), (0.0062, 0.0078, 0.0058)), 0.007)
        d = sub(d, ellipsoid(p, (s * 0.0066, -0.1335, 1.6372), (0.0036, 0.0058, 0.0021)), 0.0012)
    # ears
    for s in (1, -1):
        R = S.rot_frame((0, -0.97, -0.25), (s * 0.15, 0.2, 1.0))
        c = np.array([s * 0.0765, 0.004, 1.668], np.float32)
        ear = ellipsoid(p, c, (0.0062, 0.0195, 0.0300), R)
        ear = sub(ear, ellipsoid(p, c + np.array([s * 0.0052, -0.002, -0.003]), (0.0048, 0.0112, 0.0165), R), 0.002)
        ear = smin(ear, ellipsoid(p, c + np.array([-s * 0.002, -0.004, -0.025]), (0.005, 0.0085, 0.008)), 0.004)
        d = smin(d, ear, 0.005)
    # neck with the throat
    d = smin(d, round_cone(p, (0, 0.016, 1.43), (0, -0.002, 1.612), 0.058, 0.047), 0.018)
    d = smin(d, ellipsoid(p, (0, -0.040, 1.548), (0.011, 0.012, 0.015)), 0.01)
    d = smax(d, -(p[:, 2] - 1.44), 0.004)
    if detail:
        d = d + noise3(p, 220.0, seed=3, octaves=2) * 0.00012
    return d


def eye_opening(p, s):
    """Signed distance to the eye opening (an almond in the x-z plane, extruded forwards from the eyeball centre)."""
    E = EYE[s]
    q = p - E
    x = q[:, 0] * s                    # + towards the outer corner
    zc = 0.0012 + 0.0016 * x / 0.0145   # outer corner a little higher
    h = 0.0054 * np.clip(1 - (x / 0.0148) ** 2, 0, 1) ** 0.65 + 0.0004
    # upper lid arc peaks a little inside of centre, lower lid flatter
    up = (q[:, 2] - zc) - h * (1.0 + 0.12 * np.exp(-((x + 0.002) / 0.006) ** 2))
    lo = -(q[:, 2] - zc) - h * 0.78
    d = np.maximum.reduce([up, lo, np.abs(x + 0.0003) - 0.0148])
    return np.maximum(d, q[:, 1] + 0.004)


def eye_crease(p, s):
    E = EYE[s]
    q = p - E
    x = q[:, 0] * s
    zc = 0.0098 + 0.0012 * x / 0.0145 - 0.002 * (x / 0.016) ** 2
    d = np.sqrt((q[:, 2] - zc) ** 2 + ((q[:, 1] + 0.0118) * 0.7) ** 2) - 0.0009
    return np.maximum(d, np.abs(x) - 0.016)


def eyes():
    return EYE, EYE_R


def hairline(p):
    """Height of the hairline over (x, y): forehead and temples at the front, nape at the back."""
    ax = np.abs(p[:, 0])
    front = 1.752 - 0.042 * smoothstep(0.018, 0.062, ax)
    t = smoothstep(-0.07, 0.025, p[:, 1])
    return front * (1 - t) + 1.622 * t


def hair(p):
    hd = head_skin(p, detail=False)
    above = p[:, 2] - hairline(p)
    thick = 0.0008 + 0.0072 * smoothstep(0.0, 0.022, above) + 0.004 * smoothstep(1.74, 1.79, p[:, 2])
    thick = thick + noise3(p, 90.0, seed=11, octaves=2) * 0.0012
    d = hd - thick
    d = np.maximum(d, -above)
    for s in (1, -1):
        d = sub(d, ellipsoid(p, (s * 0.08, 0.004, 1.668), (0.03, 0.026, 0.038)), 0.006)
    return d


def beard(p):
    hd = head_skin(p, detail=False)
    y, z = p[:, 1], p[:, 2]
    ax = np.abs(p[:, 0])
    zline = 1.664 - 0.033 * smoothstep(-0.03, -0.118, y)
    # bottom edge: under the chin, rising along the jaw to the ear
    zbot = 1.548 + 0.05 * smoothstep(-0.05, -0.012, y) + 0.004 * smoothstep(0.02, 0.05, ax)
    back = y + 0.010 - 0.012 * smoothstep(1.62, 1.665, z)
    region = np.maximum.reduce([z - zline, back, zbot - z])
    region = np.maximum(region, -ellipsoid(p, (0, -0.131, 1.6125), (0.0225, 0.02, 0.0098)))
    t = 0.0010 + 0.0022 * smoothstep(0.0, 0.007, -region) + noise3(p, 420.0, seed=5, octaves=2) * 0.0003
    d = np.maximum(hd - t, region)
    return d


def cap(p):
    hd = head_skin(p, detail=False)
    crown = hd - (0.0135 + 0.002 * smoothstep(1.70, 1.80, p[:, 2]))
    band = plane(p, (0, -0.112, 1.737), (0, 0.225, 0.974))
    d = smax(crown, -band, 0.002)
    # panel seams and the button on top
    for ang in (-60, 0, 60):
        a = np.radians(ang)
        n = np.array([np.cos(a), np.sin(a) * 0.0, 0.0], np.float32)
        n = np.array([np.cos(a), -np.sin(a), 0], np.float32)
        seam = np.abs((p - np.array([0, -0.01, 0], np.float32)) @ n) - 0.0006
        carve = np.maximum(seam, -(d + 0.0009))
        d = np.maximum(d, -carve)
    d = smin(d, sphere(p, (0, -0.012, 1.833), 0.0055), 0.002)
    # brim: curved oval slab tilted down at the front
    q = p - np.array([0, -0.152, 1.738], np.float32)
    ca, sa = np.cos(np.radians(-14)), np.sin(np.radians(-14))
    qy = q[:, 1] * ca - q[:, 2] * sa
    qz = q[:, 1] * sa + q[:, 2] * ca
    qz = qz + 2.4 * q[:, 0] ** 2
    plan = np.sqrt((q[:, 0] / 0.088) ** 2 + (qy / 0.072) ** 2) - 1.0
    brim = np.maximum(plan * 0.07, np.abs(qz) - 0.0032)
    brim = np.maximum(brim, -(qy + 0.035))
    d = smin(d, brim, 0.004)
    return d


# ============================================================================================ body base (under the clothes)
def arm_pts(s):
    return side("# UpperArm", s), side("# Forearm", s), side("# Hand", s)


def torso(p):
    d = ellipsoid(p, (0, 0.012, 0.93), (0.162, 0.112, 0.13))
    d = smin(d, ellipsoid(p, (0, 0.006, 1.065), (0.146, 0.098, 0.12)), 0.05)
    d = smin(d, ellipsoid(p, (0, 0.012, 1.26), (0.158, 0.112, 0.16)), 0.06)
    for s in (1, -1):
        d = smin(d, ellipsoid(p, (s * 0.072, -0.048, 1.34), (0.085, 0.058, 0.07)), 0.03)
        # shoulders: trapezius slope into the deltoid
        d = smin(d, round_cone(p, (s * 0.05, 0.03, 1.46), side("# UpperArm", s) + np.array([s * 0.004, 0, 0.0]), 0.054, 0.048), 0.035)
    d = smin(d, ellipsoid(p, (0, 0.05, 1.40), (0.15, 0.07, 0.09)), 0.04)
    return d


def arm(p, s, r_add=0.0):
    u, f, h = arm_pts(s)
    d = round_cone(p, u, f, 0.047 + r_add, 0.039 + r_add)
    d = smin(d, round_cone(p, f, h, 0.041 + r_add, 0.029 + r_add), 0.02)
    # biceps / forearm muscle bulk
    d = smin(d, ellipsoid(p, u + (f - u) * 0.45 + np.array([0, -0.012, 0]), (0.046 + r_add, 0.048 + r_add, 0.07)), 0.02)
    d = smin(d, ellipsoid(p, f + (h - f) * 0.3, (0.043 + r_add, 0.044 + r_add, 0.06)), 0.02)
    return d


def leg(p, s, r_add=0.0):
    t, c, f = side("# Thigh", s), side("# Calf", s), side("# Foot", s)
    d = round_cone(p, t + np.array([s * 0.01, 0, 0.0]), c, 0.088 + r_add, 0.056 + r_add)
    d = smin(d, round_cone(p, c, f + np.array([0, 0, 0.02]), 0.056 + r_add, 0.040 + r_add), 0.03)
    d = smin(d, ellipsoid(p, t + (c - t) * 0.3 + np.array([s * 0.02, -0.01, 0]), (0.07 + r_add, 0.075 + r_add, 0.15)), 0.04)
    d = smin(d, ellipsoid(p, c + (f - c) * 0.28 + np.array([0, 0.018, 0]), (0.048 + r_add, 0.05 + r_add, 0.1)), 0.03)
    return d


# ============================================================================================ jacket
def neck_core(p):
    return round_cone(p, (0, 0.016, 1.43), (0, -0.004, 1.615), 0.06, 0.051)


def jacket(p):
    # straight-sided below the waist so the hem hangs flat instead of following the hips
    t = smin(torso(p), ellipsoid(p, (0, 0.012, 0.95), (0.162, 0.114, 0.24)), 0.04)
    base = t - 0.032
    for s in (1, -1):
        base = smin(base, arm(p, s, 0.019), 0.04)
    # loose fabric folds, stronger at the elbows and the waist
    w = 0.0012
    for s in (1, -1):
        e = side("# Forearm", s)
        w = w + 0.0035 * np.exp(-np.sum((p - e) ** 2, 1) / 0.006)
    w = w + 0.0018 * np.exp(-((p[:, 2] - 0.98) ** 2) / 0.004)
    d = base + noise3(p, 16.0, seed=7, octaves=3) * w
    # hem with a draw cord
    d = smax(d, -(p[:, 2] - 0.805), 0.006)
    d = smin(d, smax(t - 0.037, np.abs(p[:, 2] - 0.82) - 0.012, 0.004), 0.004)
    # sleeve ends just above the wrist, hollow so the hand goes in
    for s in (1, -1):
        u, f, h = arm_pts(s)
        ax = (h - f) / np.linalg.norm(h - f)
        cut = (p - (h - ax * 0.018)) @ ax
        d = smax(d, cut, 0.004)
        cuff = smax(round_cone(p, h - ax * 0.07, h - ax * 0.016, 0.040, 0.037), cut, 0.003)
        d = smin(d, cuff, 0.006)
        d = sub(d, smax(round_cone(p, h - ax * 0.09, h + ax * 0.03, 0.026, 0.025), -cut - 0.05, 0.0), 0.002)
    # stand-up collar round the neck (a tube, so the neck shows inside)
    nk = neck_core(p)
    collar = smax(nk - 0.019, -(nk - 0.013), 0.002)
    top = plane(p, (0, -0.06, 1.56), (0, 0.33, 0.94))
    collar = smax(collar, top, 0.003)
    collar = smax(collar, -(p[:, 2] - 1.43), 0.0)
    d = smin(d, collar, 0.012)
    d = sub(d, smax(nk - 0.013, -(p[:, 2] - 1.46), 0.0), 0.004)
    # front zip: a shallow groove down the middle; chest pockets with flaps
    groove = np.maximum(np.abs(p[:, 0]) - 0.0016, p[:, 1] + 0.03)
    d = np.maximum(d, -np.maximum(groove, -(d + 0.0016)))
    for s in (1, -1):
        c = np.array([s * 0.088, -0.14, 1.315], np.float32)
        pk = box(p, c, (0.042, 0.06, 0.05), 0.008)
        pk = np.maximum(pk, -(base + 0.006 - 0.0) * 1.0) if False else pk
        surf = base - 0.0055
        pocket = np.maximum(surf, pk)
        d = smin(d, pocket, 0.002)
        flap = np.maximum(base - 0.0085, box(p, c + np.array([0, 0, 0.042]), (0.046, 0.065, 0.012), 0.004))
        d = smin(d, flap, 0.0015)
    # yoke seam across the chest and back
    seam = np.abs(p[:, 2] - (1.385 + 0.02 * (p[:, 1] > 0))) - 0.0009
    d = np.maximum(d, -np.maximum(seam, -(d + 0.0012)))
    return d


# ============================================================================================ trousers
def pants(p):
    base = ellipsoid(p, (0, 0.012, 0.93), (0.168, 0.118, 0.14))
    base = smin(base, ellipsoid(p, (0, 0.006, 1.02), (0.152, 0.104, 0.08)), 0.03)
    for s in (1, -1):
        base = smin(base, leg(p, s, 0.016), 0.05)
        # wider hem over the boot shaft
        f = side("# Foot", s)
        base = smin(base, round_cone(p, side("# Calf", s) + np.array([0, 0, -0.18]), f + np.array([0, 0.004, 0.03]), 0.058, 0.068), 0.04)
    w = 0.0012
    for s in (1, -1):
        w = w + 0.003 * np.exp(-np.sum((p - side("# Calf", s)) ** 2, 1) / 0.004)
        w = w + 0.0035 * np.exp(-((p[:, 2] - 0.17) ** 2) / 0.0025) * (np.abs(p[:, 0] - s * 0.11) < 0.12)
    d = base + noise3(p, 14.0, seed=9, octaves=3) * w
    d = smax(d, p[:, 2] - 1.06, 0.004)
    d = smax(d, -(p[:, 2] - 0.105), 0.004)
    # cargo pockets on the thighs
    for s in (1, -1):
        t, c = side("# Thigh", s), side("# Calf", s)
        mid = t + (c - t) * 0.55
        cpos = mid + np.array([s * 0.083, -0.004, 0], np.float32)
        R = S.rot_frame((0, -1, 0), (c - t) * -1.0)
        pk = box(p, cpos, (0.03, 0.068, 0.085), 0.01, R)
        pocket = np.maximum(base - 0.006, pk)
        d = smin(d, pocket, 0.002)
        flap = np.maximum(base - 0.009, box(p, cpos + np.array([0, 0, 0.07]), (0.035, 0.073, 0.016), 0.005))
        d = smin(d, flap, 0.0015)
    # belt loops band
    d = smin(d, smax(base - 0.004, np.abs(p[:, 2] - 1.04) - 0.016, 0.003), 0.002)
    return d


# ============================================================================================ boots
def boot(p, s):
    ank = side("# Foot", s)
    toe = side("# Toe0", s)
    fwd = np.array([toe[0] - ank[0], toe[1] - ank[1], 0], np.float32)
    fwd /= np.linalg.norm(fwd)
    R = S.rot_frame(fwd, (0, 0, 1))
    mid = np.array([ank[0], ank[1], 0], np.float32) + fwd * 0.062
    d = ellipsoid(p, mid + np.array([0, 0, 0.052]), (0.056, 0.152, 0.058), R)
    d = smin(d, ellipsoid(p, mid + fwd * 0.098 + np.array([0, 0, 0.044]), (0.052, 0.064, 0.047), R), 0.02)
    d = smin(d, round_cone(p, ank + np.array([0, 0.008, -0.03]), ank + np.array([0, 0.012, 0.09]), 0.056, 0.054), 0.03)
    # collar padding at the top of the shaft
    d = smin(d, round_cone(p, ank + np.array([0, 0.012, 0.075]), ank + np.array([0, 0.014, 0.095]), 0.058, 0.058), 0.006)
    d = smax(d, p[:, 2] - (ank[2] + 0.095), 0.004)
    # chunky lug sole
    sole = box(p, mid + np.array([0, 0, 0.016]), (0.06, 0.158, 0.016), 0.008, R)
    q = (p - mid) @ R.T
    lugs = np.sin(q[:, 1] * 260.0) * 0.5 + 0.5
    sole = sole + (p[:, 2] < 0.006) * lugs * 0.002
    d = smin(d, sole, 0.004)
    d = smax(d, -p[:, 2] + 0.0, 0.001)
    return d


# ============================================================================================ hands
def finger_chain(s, i):
    a, b, c = side(f"# Finger{i}", s), side(f"# Finger{i}1", s), side(f"# Finger{i}2", s)
    tip = c + (c - b) * (0.85 if i else 0.95)
    return [a, b, c, tip]


def hand(p, s):
    w = side("# Hand", s)
    f, h = side("# Forearm", s), w
    ax = (h - f) / np.linalg.norm(h - f)
    knuck = np.mean([side(f"# Finger{i}", s) for i in (1, 2, 3, 4)], 0)
    L = knuck - w
    across = side("# Finger1", s) - side("# Finger4", s)
    R = S.rot_frame(L, np.cross(L, across) * s)
    c = w + L * 0.52
    d = box(p, c, (0.036, np.linalg.norm(L) * 0.55, 0.0125), 0.011, R)
    # wrist going into the sleeve
    d = smin(d, round_cone(p, h - ax * 0.07, h + ax * 0.005, 0.027, 0.024), 0.012)
    # thenar (thumb ball)
    th = side("# Finger0", s)
    d = smin(d, ellipsoid(p, w + (th - w) * 0.55, (0.017, 0.022, 0.014)), 0.01)
    radii = {0: [0.0118, 0.0105, 0.0092, 0.0082], 1: [0.0098, 0.0088, 0.0078, 0.0068], 2: [0.0101, 0.009, 0.008, 0.007],
             3: [0.0097, 0.0087, 0.0077, 0.0067], 4: [0.0088, 0.0078, 0.007, 0.0062]}
    for i in range(5):
        pts = finger_chain(s, i)
        d = smin(d, chain(p, pts, radii[i], 0.003), 0.008 if i else 0.01)
    return d
