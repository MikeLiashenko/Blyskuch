"""Northfield panel housing: 1970s prefab slabs ("линейка", 5/9/12 storeys, 2-6 entrance sections) and 16-storey
point towers ("точка").

Local frame like the other buildings: entrance facade at y=0 facing -Y, x 0..W, grade z=0.
Every storey of a section is built once (walls, slabs, stairs, a few fit-out variants of windows / loggias /
furniture) and instanced as linked duplicates up and along the building, so a 6-section 12-storey slab stays light.

build(coll, kind="slab"|"point", seed, floors, sections) -> (obs, lights, info)
"""
import math

import bpy
from mathutils import Matrix, Vector

import furnish
import mats
from block import rsub, sign_text
from house import Plan, build_partitions, side_frame
from house_spanish import T, TI, Op, fbox, wall, window
from kit import MB, rng

ZP = 1.2          # ground floor above grade (basement plinth)
HF = 2.8          # floor to floor
CL = 2.55         # ceiling height
HT = 1.9          # technical attic storey
PAR = 0.6         # roof parapet
LD = 1.2          # loggia depth
SW = 23.4         # slab section width
SD = 12.6         # slab depth
PW = 20.4         # point tower footprint
RISE, RUN, NR = 0.175, 0.28, 8

PALETTES = [("PanelTileWhite", "AccBlue", "DoorGreen"), ("PanelConcrete", "AccTerra", "DoorBrown"),
            ("PanelTileBeige", "AccOchre", "DoorBrown"), ("PanelTileWhite", "AccTerra", "DoorGreen"),
            ("PanelConcrete", "AccGreen", "DoorGreen"), ("PanelTileBeige", "AccWhite", "DoorBrown")]


def zf(l):
    return ZP + HF * l


def make_mats():
    if bpy.data.materials.get("PanelSeam"):
        return
    # light panels as plain paint over concrete (UE clamps texture tints, the tile sets came out near black)
    mats.plain("PanelTileWhite", (0.78, 0.78, 0.76), rough=0.75, bump=0.15, bump_scale=60.0)
    mats.plain("PanelTileBeige", (0.74, 0.63, 0.49), rough=0.75, bump=0.15, bump_scale=60.0)
    mats.textured("PanelConcrete", "brushed_concrete", 4.0, tint=(1.45, 1.44, 1.4, 1), normal=0.8)
    mats.textured("PanelPlinth", "brushed_concrete", 3.0, tint=(0.75, 0.74, 0.72, 1), normal=1.0)
    mats.plain("PanelSeam", (0.09, 0.09, 0.09), rough=0.85)
    mats.plain("AccBlue", (0.2, 0.36, 0.55), rough=0.6)
    mats.plain("AccTerra", (0.5, 0.2, 0.12), rough=0.65)
    mats.plain("AccOchre", (0.72, 0.5, 0.16), rough=0.65)
    mats.plain("AccGreen", (0.28, 0.42, 0.33), rough=0.6)
    mats.plain("AccWhite", (0.82, 0.82, 0.8), rough=0.6)
    mats.plain("DoorGreen", (0.05, 0.16, 0.09), rough=0.45, metal=0.4)
    mats.plain("DoorBrown", (0.2, 0.09, 0.05), rough=0.45, metal=0.4)
    mats.plain("Linoleum", (0.42, 0.3, 0.2), rough=0.35, bump=0.05, bump_scale=200.0)
    mats.plain("Galv", (0.66, 0.68, 0.69), rough=0.32, metal=1.0, bump=0.15, bump_scale=8.0)


# ----------------------------------------------------------------------------------------------- plans
def _mir(W, r):
    return (round(W - r[2], 3), r[1], round(W - r[0], 3), r[3])


def plan_slab():
    """One entrance section: stair in the middle, a three-room flat on each side, the child's room behind the stair."""
    W, D = SW, SD
    P = Plan(W, D, 1)
    left = dict(kitchen=(0, 0, 3.4, 4.4), bed2=(3.4, 0, 7.2, 4.4), bath=(7.2, 0, 10.2, 2.4), hallB=(7.2, 2.4, 10.2, 7.4),
                corr=(0, 4.4, 7.2, 7.4), living=(0, 7.4, 5.6, 12.6), bed=(5.6, 7.4, 10.2, 12.6))
    kinds = dict(kitchen="kitchen", bed2="bed", bath="bath", hallB="hall", corr="hall", living="living", bed="bed")
    st = P.add(10.2, 0.0, 13.2, 7.4, "hall")
    st.name = "stair"
    flats = []
    for side in (0, 1):
        R = {}
        for k, r in left.items():
            rr = r if side == 0 else _mir(W, r)
            R[k] = P.add(*rr, kinds[k])
            R[k].name = {"hallB": "hall", "corr": "hall", "bed2": "bed"}.get(k, k)
        P.link(R["kitchen"], R["corr"], "door")
        P.link(R["bed2"], R["corr"], "door")
        P.link(R["bath"], R["hallB"], "door")
        P.link(R["corr"], R["hallB"], "open")
        P.link(R["living"], R["corr"], "door")
        P.link(R["bed"], R["hallB"], "door")
        P.link(R["hallB"], st, "door")
        flats.append(R)
    kid = P.add(10.2, 7.4, 13.2, 12.6, "bed")
    kid.name = "kids"
    P.link(kid, flats[1]["bed"], "door")
    loggia = {flats[0]["living"]: "N", flats[1]["living"]: "N", flats[0]["bed"]: "N", flats[1]["bed"]: "N"}
    return P, (10.2, 13.2, 7.4), loggia, "SN"


def plan_point():
    """16-storey point block: stair + lobby spine from the entrance, four flats around it."""
    W = D = PW
    P = Plan(W, D, 1)
    st = P.add(8.7, 0.0, 11.7, 12.2, "hall")
    st.name = "stair"
    sw = dict(kitchen=(0, 0, 3.6, 4.6), bed2=(3.6, 0, 8.7, 4.6), living=(0, 4.6, 3.6, 10.2), hall=(3.6, 4.6, 8.7, 7.0),
              bath=(3.6, 7.0, 8.7, 10.2))
    nw = dict(kitchen=(0, 10.2, 4.2, 14.6), bath=(4.2, 10.2, 6.6, 12.6), hall=(6.6, 10.2, 8.7, 14.6), hall3=(4.2, 12.6, 6.6, 14.6),
              hall2=(8.7, 12.2, 10.2, 14.6), living=(0, 14.6, 5.4, 20.4), bed=(5.4, 14.6, 10.2, 20.4))
    kinds = dict(kitchen="kitchen", bed2="bed", living="living", hall="hall", hall2="hall", hall3="hall", bath="bath", bed="bed")
    loggia = {}
    for side in (0, 1):
        A = {k: P.add(*(r if side == 0 else _mir(W, r)), kinds[k]) for k, r in sw.items()}
        for k, r in A.items():
            r.name = "hall" if k.startswith("hall") else ("bed" if k == "bed2" else k)
        P.link(A["kitchen"], A["living"], "door")
        P.link(A["bed2"], A["hall"], "door")
        P.link(A["living"], A["hall"], "door")
        P.link(A["bath"], A["hall"], "door")
        P.link(A["hall"], st, "door")
        loggia[A["living"]] = "W" if side == 0 else "E"
        B = {k: P.add(*(r if side == 0 else _mir(W, r)), kinds[k]) for k, r in nw.items()}
        for k, r in B.items():
            r.name = "hall" if k.startswith("hall") else k
        P.link(B["hall"], B["hall3"], "open")
        P.link(B["hall"], B["hall2"], "open")
        P.link(B["bath"], B["hall"], "door")
        P.link(B["kitchen"], B["hall3"], "door")
        P.link(B["living"], B["hall3"], "door")
        P.link(B["bed"], B["hall"], "door")
        P.link(B["hall"], st, "door")
        loggia[B["living"]] = "N"
    return P, (8.7, 11.7, 12.2), loggia, "SNWE"


def side_span(r, side):
    return (r.x0, r.x1) if side in "SN" else (r.y0, r.y1)


def ext_ops(P, loggia, allowed, ground=False):
    """Exterior openings per side in world-along-side coords: {side: [Op]} (and records them on the rooms)."""
    W, D = P.W, P.D
    out = {s: [] for s in "SNWE"}
    for r in P.rooms:
        ix0, iy0, ix1, iy1 = r.inner(W, D)
        for side in r.ext_sides(W, D):
            if side not in allowed:
                continue
            a0, a1 = (ix0, ix1) if side in "SN" else (iy0, iy1)
            L = a1 - a0
            c = (a0 + a1) * 0.5
            ops = []
            if r.name == "stair":
                if side == "S":
                    ops.append(Op(c - 0.65, c + 0.65, -ZP + 0.15, 1.15, 0.0, "entry") if ground else Op(c - 0.6, c + 0.6, 1.55, 2.6, 0.0, "stairwin"))
            elif loggia.get(r) == side:
                w = min(1.5, L - 1.6)
                s0 = c - (0.8 + 0.1 + w) / 2
                ops.append(Op(s0, s0 + 0.8, 0.0, 2.3, 0.0, "balcdoor"))
                ops.append(Op(s0 + 0.9, s0 + 0.9 + w, 0.85, 2.3, 0.0, "window"))
            elif r.kind in ("living", "bed", "kitchen") and L > 1.8:
                w = min({"living": 1.8, "bed": 1.5, "kitchen": 1.35}[r.kind], L - 0.8)
                ops.append(Op(c - w / 2, c + w / 2, 0.85, 2.3, 0.0, "window"))
            for o in ops:
                out[side].append(o)
                if not ground:
                    r.ops.append((side, o.a, o.b, o.z0, o.z1, "door" if o.kind == "balcdoor" else "window"))
    return out


def seams_of(P, side):
    W, D = P.W, P.D
    xs = set()
    for r in P.rooms:
        if side == "S" and r.y0 < 1e-6:
            xs |= {r.x0, r.x1}
        elif side == "N" and r.y1 > D - 1e-6:
            xs |= {r.x0, r.x1}
        elif side == "W" and r.x0 < 1e-6:
            xs |= {r.y0, r.y1}
        elif side == "E" and r.x1 > W - 1e-6:
            xs |= {r.y0, r.y1}
    Lm = W if side in "SN" else D
    return sorted(v for v in xs if 0.5 < v < Lm - 0.5)


def loggia_runs(P, loggia, side):
    """Merged along-side spans of the loggias on one side: [(a, b, [inner boundaries])]."""
    sp = sorted(side_span(r, side) for r, s in loggia.items() if s == side)
    runs = []
    for a, b in sp:
        if runs and abs(runs[-1][1] - a) < 1e-6:
            runs[-1][1] = b
            runs[-1][2].append(a)
        else:
            runs.append([a, b, []])
    return runs


# ----------------------------------------------------------------------------------------------- pieces
def ext_walls(mb, P, ops, pal, ground, loggia, core):
    """Envelope of one storey (z 0..HF, ground: from below the plinth), panel seams, loggia structure."""
    W, D = P.W, P.D
    wmat, acc = pal[0], pal[1]
    z0 = -ZP - 1.5 if ground else 0.0
    for side in "SNWE":
        F, L, conv = side_frame(side, W, D)
        os_ = [Op(*conv(o.a, o.b), o.z0, o.z1, 0.0, o.kind) for o in ops[side]]
        wall(mb, F, L, z0, HF, 0.0, T, os_, wmat, "Paint")
        ext = 0.0 if side in "SN" else T
        # panel seams: storey line + vertical joints
        fbox(mb, F, -ext - 0.012, L + ext + 0.012, -0.014, 0.0, -0.025, 0.025, "PanelSeam")
        for v in seams_of(P, side):
            t = conv(v, v)[0]
            if any(o.a - 0.05 < t < o.b + 0.05 for o in os_):
                continue
            fbox(mb, F, t - 0.022, t + 0.022, -0.014, 0.0, 0.025, HF - 0.025, "PanelSeam")
        for t in (-ext, L + ext):       # corner joints
            fbox(mb, F, t - 0.03 if t > 0 else t, t if t > 0 else t + 0.03, -0.014, 0.0, 0.025, HF - 0.025, "PanelSeam")
        if ground:
            # plinth cladding with basement vents, apron at grade
            gaps = sorted((o.a, o.b) for o in os_ if o.z0 < 0.0)
            c0 = -ext
            for a, b in gaps + [(L + ext, L + ext)]:
                fbox(mb, F, c0, a, -0.03, 0.0, z0, -0.06, "PanelPlinth")
                c0 = b
            fbox(mb, F, -ext - 0.03, L + ext + 0.03, -0.06, 0.0, -0.1, -0.04, "Galv")
            k = 2.5
            while k < L - 1.0:
                if not any(o.a - 0.6 < k < o.b + 0.6 for o in os_ if o.z0 < 0.0):
                    fbox(mb, F, k - 0.2, k + 0.2, -0.035, 0.05, -ZP + 0.3, -ZP + 0.55, "Iron")
                k += 6.0
            fbox(mb, F, -ext - 0.6, L + ext + 0.6, -0.6, 0.0, -ZP - 0.3, -ZP + 0.04, "Concrete")
        # loggias: floor slab, side fins, coloured parapet panel
        for a, b, mids in loggia_runs(P, loggia, side):
            ta, tb = sorted(conv(a, b))
            fbox(mb, F, ta, tb, -LD, 0.0, -0.2, -0.04, wmat)
            fbox(mb, F, ta + 0.06, tb - 0.06, -LD + 0.08, 0.0, -0.04, -0.02, "Concrete")
            for t in [ta, tb] + [conv(m, m)[0] for m in mids]:
                fbox(mb, F, t - 0.07, t + 0.07, -LD, 0.0, -0.2, HF - 0.2, wmat)
                fbox(mb, F, t - 0.012, t + 0.012, -LD - 0.002, -LD, -0.2, HF - 0.2, "PanelSeam")
            fbox(mb, F, ta + 0.07, tb - 0.07, -LD, -LD + 0.09, -0.04, 1.0, acc)
            fbox(mb, F, ta + 0.07, tb - 0.07, -LD - 0.02, -LD + 0.11, 1.0, 1.05, "Galv")
    if ground:
        for a in rsub([(T, T, W - T, D - T)], (core[0], 0.0, core[1], core[2])):
            mb.box(a[0], a[1], -0.28, a[2], a[3], -0.03, "Concrete")


def gable_art(mb, P, pal, floors, sides):
    """Accent panels on the blank end walls (vertical chequer column)."""
    W, D = P.W, P.D
    for side in sides:
        F, L, conv = side_frame(side, W, D)
        c = L * 0.5
        for l in range(floors):
            if l % 2:
                continue
            z = zf(l)
            fbox(mb, F, c - 1.7, c - 0.05, -0.02, 0.0, z + 0.05, z + HF - 0.05, pal[1])
            if l + 1 < floors:
                fbox(mb, F, c + 0.05, c + 1.7, -0.02, 0.0, z + HF + 0.05, z + 2 * HF - 0.05, pal[1])


def outfit(mb, P, ops, loggia, R, ground, pal):
    """Windows, sills, curtains, radiators, air-conditioners, loggia glazing and clutter for one storey."""
    W, D = P.W, P.D
    for side in "SNWE":
        F, L, conv = side_frame(side, W, D)
        for o0 in ops[side]:
            a, b = conv(o0.a, o0.b)
            o = Op(a, b, o0.z0, o0.z1, 0.0, o0.kind)
            w = b - a
            frame = "TrimWhite" if R.random() < 0.7 else R.choice(("WoodMid", "Aluminum"))
            if o.kind == "entry":
                for t0, t1 in ((a - 0.08, a + 0.02), (b - 0.02, b + 0.08)):
                    fbox(mb, F, t0, t1, -0.02, 0.12, o.z0, o.z1 + 0.08, "Steel")
                fbox(mb, F, a - 0.08, b + 0.08, -0.02, 0.12, o.z1 - 0.02, o.z1 + 0.08, "Steel")
                fbox(mb, F, a + 0.02, b - 0.02, 0.06, 0.12, o.z0 + 0.02, o.z1 - 0.02, pal[2])
                fbox(mb, F, a + 0.15, a + 0.55, 0.04, 0.06, o.z0 + 1.3, o.z0 + 1.75, "Glass")
                fbox(mb, F, b - 0.2, b - 0.12, 0.02, 0.06, o.z0 + 0.95, o.z0 + 1.15, "Chrome")
                fbox(mb, F, b + 0.15, b + 0.38, -0.04, 0.0, o.z0 + 1.2, o.z0 + 1.55, "Steel")       # intercom
                fbox(mb, F, b + 0.19, b + 0.34, -0.05, -0.04, o.z0 + 1.25, o.z0 + 1.48, "FrameBlack")
                continue
            if o.kind == "stairwin":
                window(mb, F, o, 0.12, "WoodMid" if R.random() < 0.5 else "TrimWhite", (w / 2, 9.0), sill_out=False)
                fbox(mb, F, a - 0.04, b + 0.04, -0.07, 0.1, o.z0 - 0.03, o.z0 + 0.005, "Galv")
                continue
            if o.kind == "balcdoor":
                window(mb, F, o, 0.12, frame, (9.0, 0.95), sill_out=False)
                fbox(mb, F, a + 0.07, b - 0.07, 0.1, 0.14, 0.03, 0.95, frame)
                continue
            nl = 2 if w < 1.6 else 3
            window(mb, F, o, 0.12, frame, ((w - 0.13) / nl, 0.62), grille=ground and side in "SN", sill_out=False)
            fbox(mb, F, a - 0.04, b + 0.04, -0.07, 0.1, o.z0 - 0.03, o.z0 + 0.005, "Galv")
            fbox(mb, F, a - 0.05, b + 0.05, 0.16, T + 0.06, o.z0 - 0.03, o.z0 + 0.01, "TrimWhite")
            # radiator under the sill
            fbox(mb, F, a + w * 0.15, b - w * 0.15, T + 0.04, T + 0.13, 0.15, 0.7, "TrimWhite")
            # curtains: tulle + side drapes
            cm = R.choice(("Linen", "Fabric", "Plush", "FabricDark", "Linen", "Rug"))
            if R.random() < 0.85:
                cl = R.uniform(0.25, 0.55)
                fbox(mb, F, a - 0.15, a - 0.15 + cl, T + 0.07, T + 0.1, 0.1, 2.42, cm)
                if R.random() < 0.7:
                    cr = R.uniform(0.25, 0.55)
                    fbox(mb, F, b + 0.15 - cr, b + 0.15, T + 0.07, T + 0.1, 0.1, 2.42, cm)
                if R.random() < 0.4:
                    fbox(mb, F, a, b, T + 0.11, T + 0.115, 0.4, 2.4, "Linen")
            fbox(mb, F, a - 0.25, b + 0.25, T + 0.05, T + 0.08, 2.43, 2.47, "Aluminum")
            if not ground and side in "SN" and R.random() < 0.22:
                c = (a + b) / 2 + R.uniform(-0.2, 0.2)
                fbox(mb, F, c - 0.42, c + 0.42, -0.34, -0.04, 0.05, 0.62, "TrimWhite")
                fbox(mb, F, c - 0.3, c + 0.12, -0.35, -0.34, 0.12, 0.55, "Iron")
                fbox(mb, F, c - 0.44, c + 0.44, -0.38, 0.0, 0.0, 0.04, "Steel")
        # loggia glazing and clutter
        for r, s in loggia.items():
            if s != side:
                continue
            a, b = sorted(conv(*side_span(r, side)))
            ga, gb = a + 0.07, b - 0.07
            g = R.random()
            if g < 0.62:
                fm = "TrimWhite" if g < 0.4 else ("Aluminum" if g < 0.52 else "WoodMid")
                o = Op(ga, gb, 1.05, HF - 0.22, 0.0, "x")
                window(mb, F, o, -LD + 0.05, fm, ((gb - ga - 0.13) / max(2, round((gb - ga) / 0.8)), 0.55), sill_out=False)
            else:
                if R.random() < 0.5:     # laundry line
                    for k in range(3):
                        n = -LD + 0.3 + k * 0.3
                        fbox(mb, F, ga + 0.1, gb - 0.1, n - 0.005, n + 0.005, 2.3, 2.31, "Iron")
                        x = ga + 0.3
                        while x < gb - 0.6:
                            ww = R.uniform(0.25, 0.6)
                            if R.random() < 0.6:
                                mb.tint(R.choice(((1, 1, 1), (0.7, 0.2, 0.2), (0.2, 0.3, 0.7), (0.9, 0.8, 0.3), (0.3, 0.6, 0.4))))
                                fbox(mb, F, x, x + ww, n - 0.01, n + 0.01, 2.3 - R.uniform(0.4, 0.9), 2.3, "Canvas")
                                mb.tint((1, 1, 1))
                            x += ww + R.uniform(0.1, 0.4)
                if R.random() < 0.5:     # flower box on the parapet
                    fbox(mb, F, ga + 0.3, gb - 0.3, -LD - 0.25, -LD - 0.02, 0.85, 1.05, "Clay")
                    fbox(mb, F, ga + 0.35, gb - 0.35, -LD - 0.22, -LD - 0.05, 1.05, 1.25, "PlantLeaf")
            if R.random() < 0.5:         # boxes / old furniture stored on the loggia
                x = R.uniform(ga + 0.2, gb - 1.2)
                fbox(mb, F, x, x + R.uniform(0.4, 0.9), -LD + 0.15, -LD + R.uniform(0.5, 0.8), 0.0, R.uniform(0.3, 0.9), "Cardboard")
            if R.random() < 0.12:        # satellite dish on the parapet
                x = R.uniform(ga + 0.4, gb - 0.4)
                fbox(mb, F, x - 0.02, x + 0.02, -LD - 0.12, -LD, 0.9, 1.3, "Iron")
                fbox(mb, F, x - 0.3, x + 0.3, -LD - 0.18, -LD - 0.14, 1.05, 1.6, "TrimWhite")


def stairs(mb, P, core, ground):
    """Switchback stair of one storey: floor landing at the back, half landing at the front window."""
    W, D = P.W, P.D
    cx0, cx1, cy1 = core
    ix0, ix1 = cx0 + TI * 0.5, cx1 - TI * 0.5
    iy0, iy1 = T, cy1 - TI * 0.5
    xm = (ix0 + ix1) * 0.5
    yF = iy0 + 2.06
    yL = yF + NR * RUN
    hh = NR * RISE
    ax0, ax1, bx0, bx1 = ix0, xm - 0.06, xm + 0.06, ix1
    mb.box(ix0, yL, -0.2, ix1, iy1, 0.0, "Concrete", mats={"z+": "Terrazzo"})
    mb.box(ix0, iy0, hh - 0.2, ix1, yF, hh, "Concrete", mats={"z+": "Terrazzo"})
    for i in range(NR):
        za = (i + 1) * RISE
        mb.box(ax0, yL - (i + 1) * RUN, za - 0.3, ax1, yL - i * RUN, za, "Concrete", mats={"z+": "Terrazzo", "y-": "Paint"})
        zb = hh + (i + 1) * RISE
        mb.box(bx0, yF + i * RUN, zb - 0.3, bx1, yF + (i + 1) * RUN, zb, "Concrete", mats={"z+": "Terrazzo", "y+": "Paint"})
    # balustrade on the well side and wooden handrail
    for (x, ya, za, yb, zb) in ((xm - 0.04, yL, 0.0, yF, hh), (xm + 0.04, yF, hh, yL, 2 * hh)):
        n = NR
        for i in range(n + 1):
            y = ya + (yb - ya) * i / n
            z = za + (zb - za) * i / n
            mb.box(x - 0.008, y - 0.008, z, x + 0.008, y + 0.008, z + 0.9, "Iron")
        mb.tube([Vector((x, ya, za + 0.92)), Vector((x, yb, zb + 0.92))], [0.03, 0.03], "WoodMid", 8)
    # wall paint dado
    if ground:
        mb.box(ix0, iy0, -ZP - 0.05, ix1, yE0(yL), -ZP + 0.15, "Concrete", mats={"z+": "Granite"})
        mb.box(ax0, yF, -ZP + 0.15, ax1, yL, 0.0, "Concrete", mats={"x+": "Paint"})
        for i in range(6):
            y = yE0(yL) + i * RUN
            z = -ZP + 0.15 + (i + 1) * (ZP - 0.15) / 6
            mb.box(bx0, y, -ZP, bx1, y + RUN, z, "Concrete", mats={"z+": "Terrazzo"})
        mb.box(ix0, yL, -ZP, ix1, iy1, -0.2, "Concrete")
        # vestibule side walls down to the entrance level
        mb.box(cx0 - TI * 0.5, iy0, -ZP - 0.05, ix0, iy1, 0.0, "Concrete", mats={"x+": "Paint"})
        mb.box(ix1, iy0, -ZP - 0.05, cx1 + TI * 0.5, iy1, 0.0, "Concrete", mats={"x-": "Paint"})
        # mailboxes on the vestibule wall
        mb.box(ix0, iy0 + 0.4, -ZP + 1.0, ix0 + 0.18, iy0 + 1.6, -ZP + 1.7, "Steel")
        for k in range(4):
            mb.box(ix0 + 0.18, iy0 + 0.45 + k * 0.29, -ZP + 1.05, ix0 + 0.19, iy0 + 0.7 + k * 0.29, -ZP + 1.65, "Galv")


def yE0(yL):
    return yL - 6 * RUN


def slabs(mb, P, core):
    W, D = P.W, P.D
    fm = {"living": "WoodFloor", "bed": "WoodFloor", "kitchen": "Linoleum", "hall": "Linoleum", "bath": "BathTile"}
    for r in P.rooms:
        if r.name == "stair":
            continue
        x0 = T if r.x0 < 1e-6 else r.x0
        y0 = T if r.y0 < 1e-6 else r.y0
        x1 = W - T if r.x1 > W - 1e-6 else r.x1
        y1 = D - T if r.y1 > D - 1e-6 else r.y1
        mb.box(x0, y0, -0.03, x1, y1, 0.0, fm.get(r.kind, "Linoleum"))
    cx0, cx1, cy1 = core
    for a in rsub([(T - 0.02, T - 0.02, W - T + 0.02, D - T + 0.02)], (cx0 + TI * 0.5, T, cx1 - TI * 0.5, cy1 - TI * 0.5)):
        mb.box(a[0], a[1], CL, a[2], a[3], HF - 0.03, "Concrete", mats={"z-": "Plaster", "x-": "Paint", "x+": "Paint", "y+": "Paint", "y-": "Paint"})


def attic(mb, P, core, pal, loggia, R):
    """Technical attic storey with vent slots, roof, parapet, lift machine room, antennas, vent shafts; loggia caps."""
    W, D = P.W, P.D
    wmat = pal[0]
    for side in "SNWE":
        F, L, conv = side_frame(side, W, D)
        ext = 0.0 if side in "SN" else T
        os_ = []
        n = max(1, int(L / 3.6))
        for k in range(n):
            c = L * (k + 0.5) / n
            os_.append(Op(c - 0.4, c + 0.4, 0.85, 1.3, 0.0, "vent"))
        wall(mb, F, L, 0.0, HT + PAR, 0.0, T, os_, wmat, "Concrete")
        for o in os_:
            for j in range(4):
                z = o.z0 + 0.05 + j * 0.1
                fbox(mb, F, o.a, o.b, 0.08, 0.12, z, z + 0.04, "Iron")
            fbox(mb, F, o.a, o.b, 0.2, 0.22, o.z0, o.z1, "FrameBlack")
        fbox(mb, F, -ext - 0.012, L + ext + 0.012, -0.014, 0.0, -0.025, 0.025, "PanelSeam")
        fbox(mb, F, -ext - 0.012, L + ext + 0.012, -0.014, 0.0, HT - 0.025, HT + 0.025, "PanelSeam")
        fbox(mb, F, -ext - 0.06, L + ext + 0.06, -0.06, T + 0.03, HT + PAR, HT + PAR + 0.05, "Galv")
        for a, b, mids in loggia_runs(P, loggia, side):
            ta, tb = sorted(conv(a, b))
            fbox(mb, F, ta - 0.07, tb + 0.07, -LD, 0.0, -0.2, -0.0, wmat)
            fbox(mb, F, ta - 0.07, tb + 0.07, -LD - 0.03, 0.0, 0.0, 0.03, "Galv")
    mb.box(T - 0.02, T - 0.02, HT - 0.25, W - T + 0.02, D - T + 0.02, HT, "Concrete", mats={"z+": "Bitumen"})
    mb.box(T, T, -0.03, W - T, D - T, 0.0, "Concrete")
    cx0, cx1, cy1 = core
    # lift machine room above the stair
    mx0, mx1, my0, my1 = cx0 - 0.4, cx1 + 0.4, max(T + 0.5, cy1 - 5.0), min(cy1 + 0.8, D - T - 0.5)
    mb.box(mx0, my0, HT, mx1, my1, HT + 2.6, wmat)
    mb.box(mx0 - 0.08, my0 - 0.08, HT + 2.6, mx1 + 0.08, my1 + 0.08, HT + 2.72, "Concrete", mats={"z+": "Bitumen"})
    mb.box((mx0 + mx1) / 2 - 0.45, my1, HT, (mx0 + mx1) / 2 + 0.45, my1 + 0.04, HT + 2.0, "Steel")
    mb.box(mx0 - 0.03, my0 + 0.6, HT + 1.4, mx0, my0 + 1.6, HT + 2.0, "Iron")
    # vent shafts and antennas
    for k in range(R.randint(3, 6)):
        x, y = R.uniform(T + 1.0, W - T - 1.6), R.uniform(T + 1.0, D - T - 1.2)
        if mx0 - 0.8 < x < mx1 + 0.8 and my0 - 0.8 < y < my1 + 0.8:
            continue
        mb.box(x, y, HT, x + 1.0, y + 0.55, HT + 1.1, "Concrete")
        mb.box(x - 0.05, y - 0.05, HT + 1.1, x + 1.05, y + 0.6, HT + 1.16, "Concrete")
    for k in range(R.randint(2, 4)):
        x, y = R.uniform(T + 1.0, W - T - 1.0), R.uniform(T + 1.0, D - T - 1.0)
        h = R.uniform(2.5, 4.5)
        mb.cyl(x, y, 0.025, HT, HT + h, "Iron", 8)
        for j in range(3):
            zz = HT + h - 0.3 - j * 0.35
            w = 0.9 - j * 0.2
            mb.box(x - w / 2, y - 0.01, zz, x + w / 2, y + 0.01, zz + 0.02, "Aluminum")


def entrance(mb, coll, P, core, x_off, pal, num, lights):
    """Porch, canopy with side walls, lamp, benches, flat-number sign (absolute z, grade 0)."""
    cx0, cx1, cy1 = core
    c = x_off + (cx0 + cx1) * 0.5
    mb.box(c - 1.6, -1.9, -0.5, c + 1.6, 0.0, 0.15, "Concrete")
    mb.box(c - 1.75, -2.1, ZP + 1.3, c + 1.75, 0.0, ZP + 1.46, "Concrete", mats={"z+": "Bitumen"})
    mb.box(c - 1.8, -2.15, ZP + 1.46, c + 1.8, -2.05, ZP + 1.55, "Galv")
    for s in (-1, 1):
        mb.box(c + s * 1.6 - 0.12, -1.9, 0.15, c + s * 1.6 + 0.12, -0.0, ZP + 1.3, "Brick")
    mb.box(c - 0.2, -0.3, ZP + 1.15, c + 0.2, -0.12, ZP + 1.3, "Steel")
    mb.box(c - 0.15, -0.28, ZP + 1.1, c + 0.15, -0.14, ZP + 1.15, "LampWarm")
    lights.append(((c, -0.8, ZP + 1.05), 25.0, None))
    # house / entrance number plate above the canopy
    mb.box(c - 0.45, -0.04, ZP + 1.65, c + 0.45, 0.0, ZP + 2.0, pal[1])
    sign_text(coll, f"{num}", (c, -0.05, ZP + 1.82), 0.28, "SignWhite", f"PanelNum_{num}_{id(mb) % 9973}", extrude=0.008)
    # benches either side
    for s in (-1, 1):
        bx = c + s * 3.1
        for k in (-0.6, 0.6):
            mb.box(bx + k - 0.08, -0.85, 0.0, bx + k + 0.08, -0.35, 0.42, "Concrete")
        for j in range(3):
            mb.box(bx - 0.9, -0.85 + j * 0.17, 0.42, bx + 0.9, -0.85 + j * 0.17 + 0.13, 0.46, "WoodMid")
        mb.box(bx - 0.9, -0.12, 0.6, bx + 0.9, -0.06, 0.95, "WoodMid")
    mb.box(c - 2.5 - 0.25, -1.2, 0.0, c - 2.5 + 0.25, -0.7, 0.55, "Galv")      # bin


# ----------------------------------------------------------------------------------------------- assembly
def _join(objs, name, coll):
    """Apply modifiers and join the meshes into one object (furniture of a storey); other objects are dropped."""
    names = [o.name for o in objs]
    for n in names:
        o = bpy.data.objects.get(n)
        if o is not None and o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    meshes = [bpy.data.objects[n] for n in names if n in bpy.data.objects]
    if not meshes:
        return None
    dg = bpy.context.evaluated_depsgraph_get()
    for o in meshes:
        if o.modifiers:
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
            o.modifiers.clear()
            o.data = me
    a = meshes[0]
    with bpy.context.temp_override(active_object=a, object=a, selected_objects=meshes, selected_editable_objects=meshes):
        bpy.ops.object.join()
    bpy.context.view_layer.update()
    mw = a.matrix_world.copy()
    a.parent = None
    a.data.transform(mw)
    a.matrix_world = Matrix.Identity(4)
    a.name = name
    a.data.name = name
    return a


def _inst(src, coll, x, z):
    ob = src.copy()
    coll.objects.link(ob)
    ob.location = (x, 0.0, z)
    ob.hide_render = False
    ob.hide_viewport = False
    return ob


def build(coll, kind="slab", seed=1, floors=9, sections=4):
    make_mats()
    R = rng(seed * 92821 + floors * 31 + sections)
    pal = PALETTES[seed % len(PALETTES)]
    if kind == "point":
        P, core, loggia, allowed = plan_point()
        sections = 1
    else:
        P, core, loggia, allowed = plan_slab()
        if seed % 3 == 1:     # some series only have living-room loggias
            loggia = {r: s for r, s in loggia.items() if r.kind == "living"}
    W, D = P.W, P.D
    tag = f"P{kind[0]}{seed}"
    ops_t = ext_ops(P, loggia, allowed, ground=False)
    ops_g = ext_ops(P, loggia, allowed, ground=True)
    srcs = {}

    def src(name, fn, bevel=0.0):
        mb = MB(f"{tag}_{name}")
        fn(mb)
        ob = mb.build(coll, bevel=bevel)
        ob.hide_render = True
        ob.hide_viewport = True
        srcs[name] = ob
        return ob

    src("ExtT", lambda mb: ext_walls(mb, P, ops_t, pal, False, loggia, core), 0.01)
    src("ExtG", lambda mb: ext_walls(mb, P, ops_g, pal, True, loggia, core), 0.01)
    src("Slab", lambda mb: slabs(mb, P, core))
    src("StairT", lambda mb: stairs(mb, P, core, False))
    src("StairG", lambda mb: stairs(mb, P, core, True))
    pm = MB(f"{tag}_Part")
    build_partitions(pm, pm, P, lambda l: 0.0, lambda l: CL, R, "modern")
    po = pm.build(coll, bevel=0.004)
    po.hide_render = po.hide_viewport = True
    srcs["Part"] = po
    nv = 3
    for k in range(nv):
        src(f"Out{k}", lambda mb, k=k: outfit(mb, P, ops_t, loggia, rng(seed * 13 + k * 101), False, pal), 0.003)
    src("OutG", lambda mb: outfit(mb, P, ops_g, loggia, rng(seed * 17 + 5), True, pal), 0.003)
    src("Attic", lambda mb: attic(mb, P, core, pal, loggia, R), 0.01)
    # furniture variants (interiors), joined per storey
    furn = []
    for k in range(2):
        before = set(bpy.data.objects.keys())
        furnish.furnish(coll, P, "modern", rng(seed * 7 + k * 37), lambda l: 0.0, lambda l: CL, W, D)
        names = [n for n in bpy.data.objects.keys() if n not in before]
        for n in names:
            if bpy.data.objects[n].type == "LIGHT":
                bpy.data.objects.remove(bpy.data.objects[n], do_unlink=True)
        new = [bpy.data.objects[n] for n in names if n in bpy.data.objects]
        j = _join(new, f"{tag}_Furn{k}", coll)
        if j:
            j.hide_render = j.hide_viewport = True
            furn.append(j)
    obs, lights = [], []
    em = MB(f"{tag}_Entr")
    for s in range(sections):
        x = s * W
        for l in range(floors):
            z = zf(l)
            g = l == 0
            for nm in ("Part", "Slab"):
                obs.append(_inst(srcs[nm], coll, x, z))
            obs.append(_inst(srcs["ExtG" if g else "ExtT"], coll, x, z))
            obs.append(_inst(srcs["StairG" if g else "StairT"], coll, x, z))
            obs.append(_inst(srcs["OutG" if g else f"Out{R.randint(0, nv - 1)}"], coll, x, z))
            if furn:
                obs.append(_inst(furn[R.randint(0, len(furn) - 1)], coll, x, z))
        obs.append(_inst(srcs["Attic"], coll, x, zf(floors)))
        entrance(em, coll, P, core, x, pal, s + 1 if kind == "slab" else 1, lights)
    if kind == "slab":
        gm = MB(f"{tag}_Gable")
        P0 = P
        Wtot = W * sections
        gable_art(gm, P0, pal, floors, ["W"])
        go = gm.build(coll)
        obs.append(go)
        gm2 = MB(f"{tag}_GableE")
        gable_art(gm2, P0, pal, floors, ["E"])
        ge = gm2.build(coll)
        ge.location.x = Wtot - W
        obs.append(ge)
    obs.append(em.build(coll, bevel=0.005))
    Wt = W * sections
    info = dict(W=Wt, D=D, floors=floors, kind=kind, sections=sections, ZE=zf(floors) + HT + PAR, palette=pal, core=core,
                section_w=W, width=Wt,
                rooms=[dict(kind=r.kind, name=r.name, inner=r.inner(W, D), ops=list(r.ops)) for r in P.rooms])
    return obs, lights, info
