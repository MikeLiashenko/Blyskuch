"""Parametric LA house generator.

plan (rooms that tile the footprint, links between them, stair) -> exterior walls with openings per level,
partitions with doors/arches, floors/ceilings/stair -> roof (gable / hip / flat) -> style trim (porch,
balcony, shutters, chimney, garage) -> rule-based furniture (furnish.py).

Styles: spanish (1 storey, tile gable, arcade porch), monterey (2 storeys, wooden balcony under a deep
front eave), ranch (long low hip with shingles, brick/siding, shutters, porch), modern (flat roof, parapet,
big glass, wood cladding, entry canopy).

Local frame: front faces -Y at y=0, x 0..W along the street, ground z=0. Garage attached at x >= W.
"""
import math

from mathutils import Matrix, Vector

import furnish
import roofs
from house_spanish import (FZ, T, TI, Op, entry_door, fbox, frame_back, frame_front, frame_left, frame_px,
                           frame_py, frame_right, gable_roof, interior_door, pent, wall, window)
from kit import MB, opening_contour, record_door, rng
import kit


def DOOR_REC_ON():
    return kit.DOOR_REC

H2 = 3.05    # floor to floor (two storeys)
CH1 = 2.85   # ceiling height, single storey
CH2 = 2.75   # ceiling height, two storeys
NR = 16      # stair risers

WARM = [(1.0, 0.97, 0.9), (1.0, 0.9, 0.76), (0.98, 0.95, 0.9), (1.0, 0.84, 0.72), (0.93, 0.95, 0.86), (1.0, 0.88, 0.84)]
WHITE = [(1.0, 0.99, 0.97), (0.98, 0.97, 0.95), (1.0, 0.97, 0.93)]
SIDING = [(0.86, 0.9, 0.92), (0.95, 0.93, 0.86), (0.78, 0.84, 0.8), (0.98, 0.98, 0.97), (0.92, 0.86, 0.78)]
SHUTTER = [(0.08, 0.2, 0.14), (0.1, 0.14, 0.24), (0.05, 0.05, 0.05), (0.32, 0.12, 0.08), (0.22, 0.3, 0.33)]
DOOR = [(0.55, 0.06, 0.05), (0.05, 0.22, 0.25), (0.05, 0.05, 0.06), (0.9, 0.62, 0.15), (0.1, 0.16, 0.3)]

FLOORS = {
    "spanish": dict(living="WoodFloor", dining="Saltillo", kitchen="Saltillo", hall="Saltillo", bed="WoodFloor", bath="BathTile", den="WoodFloor"),
    "monterey": dict(living="WoodFloor", dining="WoodFloor", kitchen="Saltillo", hall="WoodFloor", bed="WoodFloor", bath="BathTile", den="WoodFloor"),
    "ranch": dict(living="WoodFloor", dining="WoodFloor", kitchen="BathTile", hall="WoodFloor", bed="WoodFloor", bath="BathTile", den="WoodFloor"),
    "farm": dict(living="WoodFloor", dining="WoodFloor", kitchen="BathTile", hall="WoodFloor", bed="WoodFloor", bath="BathTile", den="WoodFloor"),
    "modern": dict(living="Granite", dining="Granite", kitchen="Granite", hall="Granite", bed="WoodFloor", bath="BathTile", den="WoodFloor"),
}


# ----------------------------------------------------------------------------------- plan
class Room:
    def __init__(self, x0, y0, x1, y1, kind, lvl=0):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        self.kind, self.lvl = kind, lvl
        self.ops = []        # (side, a, b, z0, z1, kind) in world coords along the side
        self.void = None     # (x0, y0, x1, y1) open to the level below (stairwell)
        self.fire = None     # fireplace centre y on the W wall
        self.name = kind

    def inner(self, W, D):
        return (self.x0 + (T if self.x0 < 1e-6 else TI * 0.5), self.y0 + (T if self.y0 < 1e-6 else TI * 0.5),
                self.x1 - (T if self.x1 > W - 1e-6 else TI * 0.5), self.y1 - (T if self.y1 > D - 1e-6 else TI * 0.5))

    def ext_sides(self, W, D):
        s = []
        if self.y0 < 1e-6:
            s.append("S")
        if self.y1 > D - 1e-6:
            s.append("N")
        if self.x0 < 1e-6:
            s.append("W")
        if self.x1 > W - 1e-6:
            s.append("E")
        return s


class Plan:
    def __init__(self, W, D, levels):
        self.W, self.D, self.levels = W, D, levels
        self.rooms = []
        self.links = []      # (a, b, kind, lo, hi)
        self.stair = None

    def add(self, *a, **k):
        r = Room(*a, **k)
        self.rooms.append(r)
        return r

    def link(self, a, b, kind, lo=-1e9, hi=1e9):
        self.links.append((a, b, kind, lo, hi))


def plan_single(W, D, R, open_plan=False):
    P = Plan(W, D, 1)
    hw = 1.25
    wr = min(5.0, max(3.9, R.uniform(0.33, 0.4) * W))
    xb = round(W - wr, 2)
    xa = round(xb - hw, 2)
    yl = round(R.uniform(0.47, 0.56) * D, 2)
    liv = P.add(0, 0, xa, yl, "living")
    if xa >= 7.4:
        xk = round(xa * R.uniform(0.5, 0.58), 2)
        kit = P.add(0, yl, xk, D, "kitchen")
        din = P.add(xk, yl, xa, D, "dining")
        P.link(kit, din, "open" if open_plan else "arch")
        P.link(liv, din, "open" if open_plan else "arch")
    else:
        kit = P.add(0, yl, xa, D, "kitchen")
        din = None
        P.link(liv, kit, "open" if open_plan else "arch")
    hall = P.add(xa, 0, xb, D, "hall")
    yb0 = round(min(R.uniform(0.42, 0.52) * D, D - 3.1 - 2.4), 2)
    yb1 = yb0 + 2.4
    b1 = P.add(xb, 0, W, yb0, "bed")
    ba = P.add(xb, yb0, W, yb1, "bath")
    b2 = P.add(xb, yb1, W, D, "bed")
    P.link(liv, hall, "open" if open_plan else "arch", hi=yl - 0.6)
    P.link(din or kit, hall, "arch")
    for r in (b1, ba, b2):
        P.link(r, hall, "door")
    P.entry_room = hall
    return P


def plan_two(W, D, R, open_plan=False):
    P = Plan(W, D, 2)
    hw = 1.35
    wr = min(5.0, max(4.0, R.uniform(0.36, 0.42) * W))
    xb = round(W - wr, 2)
    xa = round(xb - hw, 2)
    ys = T + 1.45
    run = 0.265
    ye = ys + (NR - 1) * run
    yl = round(max(ys + 2.0, R.uniform(0.5, 0.58) * D), 2)
    yd = round(min(R.uniform(0.42, 0.5) * D, D - 3.7), 2)
    liv = P.add(0, 0, xa, yl, "living")
    din = P.add(0, yl, xa, D, "dining")
    hall = P.add(xa, 0, xb, D, "hall")
    den = P.add(xb, 0, W, yd, "den")
    kit = P.add(xb, yd, W, D, "kitchen")
    P.link(liv, hall, "arch", hi=ys - 0.02)
    P.link(den, hall, "door", hi=ys)
    P.link(din, hall, "arch", lo=ye + 0.05)
    P.link(kit, hall, "arch", lo=ye + 0.05)
    P.link(liv, din, "open" if open_plan else "arch")
    y1 = round(max(ye + 1.25, R.uniform(0.55, 0.62) * D), 2)
    y2 = round(max(ye + 1.25, R.uniform(0.55, 0.62) * D), 2)
    h1 = P.add(xa, 0, xb, D, "hall", lvl=1)
    h1.void = (xa, 0.0, xb, ye)
    mb_ = P.add(0, 0, xa, y1, "bed", lvl=1)
    mba = P.add(0, y1, xa, D, "bath", lvl=1)
    b2 = P.add(xb, 0, W, y2, "bed", lvl=1)
    b3 = P.add(xb, y2, W, D, "bed", lvl=1)
    mb_.name = "master"
    for r in (mb_, mba, b2, b3):
        P.link(r, h1, "door", lo=ye + 0.05)
    P.stair = dict(x0=xa + TI * 0.5 - 0.01, x1=xb - TI * 0.5 + 0.01, y0=ys, run=run, ye=ye)
    P.entry_room = hall
    return P


def shared(a, b):
    """('v', x, y0, y1) for a vertical shared edge, ('h', y, x0, x1) for horizontal; None if not adjacent."""
    for c0, c1 in ((a.x1, b.x0), (a.x0, b.x1)):
        if abs(c0 - c1) < 1e-6:
            s0, s1 = max(a.y0, b.y0), min(a.y1, b.y1)
            if s1 - s0 > 0.05:
                return ("v", c0, s0, s1)
    for c0, c1 in ((a.y1, b.y0), (a.y0, b.y1)):
        if abs(c0 - c1) < 1e-6:
            s0, s1 = max(a.x0, b.x0), min(a.x1, b.x1)
            if s1 - s0 > 0.05:
                return ("h", c0, s0, s1)
    return None


# ----------------------------------------------------------------------------------- joinery helpers
def baseboards(mb, F, L, ops, zf, sides, n_in, n_out=0.0):
    gaps = sorted((o.a, o.b) for o in ops if o.z0 <= zf + 0.02)
    segs, c0 = [], 0.0
    for a, b in gaps:
        segs.append((c0, a))
        c0 = b
    segs.append((c0, L))
    for a, b in segs:
        if "in" in sides:
            fbox(mb, F, a, b, n_in, n_in + 0.015, zf, zf + 0.11, "TrimWhite")
        if "out" in sides:
            fbox(mb, F, a, b, n_out - 0.015, n_out, zf, zf + 0.11, "TrimWhite")


def shutters(mb, F, o, col):
    h = o.z1 - o.z0
    w = min(0.55, (o.b - o.a) * 0.5)
    mb.tint(col)
    for t0, t1 in ((o.a - w - 0.05, o.a - 0.05), (o.b + 0.05, o.b + w + 0.05)):
        fbox(mb, F, t0, t1, -0.03, -0.004, o.z0, o.z1, "Shutter")
        for a, b in ((t0, t0 + 0.055), (t1 - 0.055, t1)):
            fbox(mb, F, a, b, -0.05, -0.03, o.z0, o.z1, "Shutter")
        for z in (o.z0, o.z0 + h * 0.5 - 0.03, o.z1 - 0.07):
            fbox(mb, F, t0 + 0.055, t1 - 0.055, -0.05, -0.03, z, z + 0.07, "Shutter")
        n = int(h / 0.055)
        for i in range(n):
            z = o.z0 + 0.07 + i * (h - 0.14) / n
            fbox(mb, F, t0 + 0.055, t1 - 0.055, -0.045, -0.03, z, z + 0.028, "Shutter")
    mb.tint((1, 1, 1))


def panel_door(mb, F, o, ng, tint=(1, 1, 1), modern=False, glass=False, leaf_only=False):
    fw = 0.07
    if not leaf_only:
        outer = opening_contour(o.a, o.b, o.z0, o.z1, 0.0)
        inner = opening_contour(o.a, o.b, o.z0, o.z1, 0.0, inset=fw)
        mb.ring(outer, inner, F, ng - 0.05, ng + 0.07, "FrameBlack" if modern else "TrimWhite")
    a, b = o.a + fw + 0.003, o.b - fw - 0.003
    z0, z1 = o.z0 + 0.005, o.z1 - fw - 0.003
    if DOOR_REC_ON() and not leaf_only:
        record_door(mb, F, a, b, z0, z1, ng, dict(fn="panel", o=[o.a, o.b, o.z0, o.z1, o.arch], tint=list(tint), modern=modern))
        return
    if modern:
        fbox(mb, F, a, b, ng - 0.025, ng + 0.035, z0, z1, "WoodClad")
        for k in range(1, 6):
            t = a + (b - a) * k / 6
            fbox(mb, F, t - 0.004, t + 0.004, ng - 0.028, ng - 0.024, z0, z1, "FrameBlack")
        hx = b - 0.14
        fbox(mb, F, hx - 0.014, hx + 0.014, ng - 0.1, ng - 0.075, z0 + 0.45, z0 + 1.7, "Steel")
        for z in (z0 + 0.55, z0 + 1.6):
            fbox(mb, F, hx - 0.008, hx + 0.008, ng - 0.075, ng - 0.025, z - 0.008, z + 0.008, "Steel")
        return
    mb.tint(tint)
    fbox(mb, F, a, b, ng - 0.02, ng + 0.03, z0, z1, "Paint")
    w, h = b - a, z1 - z0
    rows = ((0.08, 0.36), (0.42, 0.7), (0.76, 0.94))
    for r0, r1 in rows:
        for c0, c1 in ((0.12, 0.47), (0.53, 0.88)):
            ta, tb = a + w * c0, a + w * c1
            za, zb = z0 + h * r0, z0 + h * r1
            if glass and r0 > 0.7:
                fbox(mb, F, ta, tb, ng - 0.024, ng - 0.018, za, zb, "Glass")
            else:
                fbox(mb, F, ta, tb, ng - 0.03, ng - 0.02, za, zb, "Paint")
                fbox(mb, F, ta + 0.03, tb - 0.03, ng - 0.036, ng - 0.03, za + 0.03, zb - 0.03, "Paint")
    mb.tint((1, 1, 1))
    hx = b - 0.09
    fbox(mb, F, hx - 0.025, hx + 0.025, ng - 0.04, ng - 0.02, z0 + 0.92, z0 + 1.12, "Chrome")
    fbox(mb, F, hx - 0.06, hx + 0.02, ng - 0.075, ng - 0.04, z0 + 1.0, z0 + 1.03, "Chrome")


def garage_door(mb, F, a, b, z0, z1, kind, R):
    w, h = b - a, z1 - z0
    fbox(mb, F, a - 0.08, b + 0.08, -0.025, 0.0, z1, z1 + 0.12, "FrameBlack" if kind == "modern" else "TrimWhite")
    if kind == "panel":
        nsec = 4
        hs = h / nsec
        for s in range(nsec):
            zs = z0 + s * hs
            fbox(mb, F, a, b, 0.12, 0.17, zs + 0.006, zs + hs - 0.006, "TrimWhite")
            npan = max(4, round(w / 0.82))
            pw = (w - 0.3) / npan
            for p in range(npan):
                t0 = a + 0.15 + p * pw
                fbox(mb, F, t0 + 0.04, t0 + pw - 0.04, 0.108, 0.12, zs + 0.09, zs + hs - 0.09, "TrimWhite")
    elif kind == "wood":
        fbox(mb, F, a, b, 0.12, 0.17, z0, z1, "WoodMid")
        n = int(w / 0.14)
        for i in range(1, n):
            t = a + w * i / n
            fbox(mb, F, t - 0.004, t + 0.004, 0.11, 0.12, z0 + 0.02, z1 - 0.02, "WoodDark")
        for z in (z0 + 0.35, z1 - 0.45):
            fbox(mb, F, a + 0.05, b - 0.05, 0.1, 0.12, z, z + 0.12, "WoodDark")
        tm = (a + b) * 0.5
        fbox(mb, F, tm - 0.01, tm + 0.01, 0.095, 0.12, z0, z1, "Iron")
        for p in range(4):
            t0 = a + 0.25 + p * (w - 0.5) / 4
            fbox(mb, F, t0 + 0.06, t0 + (w - 0.5) / 4 - 0.06, 0.1, 0.12, z1 - 0.38, z1 - 0.1, "Glass")
    else:
        n = int(h / 0.115)
        for i in range(n):
            zs = z0 + i * h / n
            fbox(mb, F, a, b, 0.12, 0.17, zs + 0.004, zs + h / n - 0.004, "WoodClad")
        fbox(mb, F, a, b, 0.17, 0.18, z0, z1, "FrameBlack")


def lantern(mb, x, y, z, modern=False):
    if modern:
        mb.box(x - 0.06, y - 0.12, z - 0.25, x + 0.06, y, z + 0.25, "FrameBlack")
        mb.box(x - 0.045, y - 0.125, z - 0.2, x + 0.045, y - 0.115, z + 0.2, "LampWarm")
        return ((x, y - 0.3, z), 15.0)
    mb.box(x - 0.1, y - 0.2, z - 0.2, x + 0.1, y, z + 0.2, "Iron", skip="")
    mb.box(x - 0.075, y - 0.18, z - 0.15, x + 0.075, y - 0.02, z + 0.12, "LampWarm")
    mb.box(x - 0.13, y - 0.23, z + 0.2, x + 0.13, y + 0.0, z + 0.25, "Iron")
    return ((x, y - 0.3, z), 25.0)


def stair(mb, st, zf, H):
    x0, x1, y0, run, ye = st["x0"], st["x1"], st["y0"], st["run"], st["ye"]
    rise = H / NR
    for i in range(NR - 1):
        ya = y0 + i * run
        zt = zf + (i + 1) * rise
        mb.box(x0, ya, zf, x1, ya + run, zt - 0.03, "Paint", mats={"y-": "TrimWhite"})
        mb.box(x0, ya - 0.025, zt - 0.03, x1, ya + run, zt, "WoodMid")
    # wall-mounted handrail on the right wall
    xr = x1 - 0.06
    a = Vector((xr, y0 - 0.25, zf + 0.9))
    b = Vector((xr, ye + 0.2, zf + H + 0.9))
    mb.tube([a, b], [0.022, 0.022], "WoodDark", 10)
    n = int((b - a).length / 1.1)
    for k in range(n + 1):
        p = a.lerp(b, (k + 0.3) / (n + 0.6))
        mb.tube([p + Vector((0, 0, -0.02)), p + Vector((0.055, 0, -0.08))], [0.007, 0.007], "Iron", 6)


def build_partitions(shell, trim, P, zf_of, ceil_of, R, S, levels=None):
    """Interior walls from shared room edges, with doors / arches / open links; records openings on rooms."""
    W, D = P.W, P.D
    levels = range(P.levels) if levels is None else levels
    for l in levels:
        rooms = [r for r in P.rooms if r.lvl == l]
        segs = {}
        for i, a in enumerate(rooms):
            for b in rooms[i + 1:]:
                sh = shared(a, b)
                if sh:
                    segs.setdefault((sh[0], round(sh[1], 4)), []).append((sh[2], sh[3]))
        lines = []
        for (o_, c), iv in segs.items():
            iv.sort()
            cur = list(iv[0])
            for s0, s1 in iv[1:]:
                if s0 <= cur[1] + 1e-6:
                    cur[1] = max(cur[1], s1)
                else:
                    lines.append((o_, c, cur[0], cur[1]))
                    cur = [s0, s1]
            lines.append((o_, c, cur[0], cur[1]))
        zf, zc = zf_of(l), ceil_of(l)
        for o_, c, s0, s1 in lines:
            Lmax = W if o_ == "h" else D
            t0 = T if s0 < 1e-6 else s0 - TI * 0.5
            t1 = Lmax - T if s1 > Lmax - 1e-6 else s1 + TI * 0.5
            Fb = frame_px(c) if o_ == "h" else frame_py(c)
            F2 = (lambda Fb, t0: (lambda t, n, z: Fb(t + t0, n, z)))(Fb, t0)
            os_ = []
            for (a, b, kind, lo, hi) in P.links:
                if a.lvl != l or kind == "none":
                    continue
                sh = shared(a, b)
                if not sh or sh[0] != o_ or abs(sh[1] - c) > 1e-4 or sh[2] < s0 - 1e-6 or sh[3] > s1 + 1e-6:
                    continue
                i0 = sh[2] + (T if sh[2] < 1e-6 else TI * 0.5)
                i1 = sh[3] - (T if sh[3] > Lmax - 1e-6 else TI * 0.5)
                i0, i1 = max(i0, lo), min(i1, hi)
                if i1 - i0 < 0.8:
                    continue
                priv = a if a.kind != "hall" else b
                if kind == "door":
                    toward_mid = (priv.y0 + priv.y1) * 0.5 < D * 0.5 if o_ == "v" else (priv.x0 + priv.x1) * 0.5 < W * 0.5
                    if toward_mid:
                        oa, ob = i1 - 0.12 - 0.9, i1 - 0.12
                    else:
                        oa, ob = i0 + 0.12, i0 + 0.12 + 0.9
                    oa = max(oa, i0 + 0.05)
                    ob = min(ob, i1 - 0.05)
                    z1, arch = zf + 2.1, 0.0
                elif kind == "arch":
                    w = max(0.9, min(2.4, i1 - i0 - 0.5))
                    cm = (i0 + i1) * 0.5
                    oa, ob = cm - w / 2, cm + w / 2
                    z1, arch = (zf + 2.45, 0.45) if S == "spanish" else ((zf + 2.4, 0.3) if S == "monterey" else (zf + 2.25, 0.0))
                else:  # open
                    oa, ob = i0 - 0.06, i1 + 0.06
                    z1, arch = zc + 0.01, 0.0
                o = Op(oa - t0, ob - t0, zf, z1, arch, kind)
                if kind == "door":
                    # swing into the private room: +n is +y for 'h' lines, -x for 'v' lines
                    if o_ == "h":
                        sw = 1 if priv.y0 >= c - 1e-6 else -1
                    else:
                        sw = 1 if priv.x1 <= c + 1e-6 else -1
                    o.kw["swing"] = sw
                    o.kw["deg"] = R.uniform(25, 95)
                os_.append(o)
                # record on both rooms
                for rm in (a, b):
                    if o_ == "h":
                        sd = "N" if abs(rm.y1 - c) < 1e-6 else "S"
                    else:
                        sd = "E" if abs(rm.x1 - c) < 1e-6 else "W"
                    rm.ops.append((sd, oa, ob, zf, z1, kind))
            wall(shell, F2, t1 - t0, zf - 0.03, zc, 0.0, TI, os_, "Paint", "Paint")
            baseboards(trim, F2, t1 - t0, os_, zf, ["in", "out"], TI)
            for o in os_:
                if o.kind == "door":
                    interior_door(trim, F2, o, o.kw["deg"], o.kw["swing"])


# ----------------------------------------------------------------------------------- exterior openings
def _free(span, blocked, margin=0.35):
    a, b = span[0] + margin, span[1] - margin
    segs = [(a, b)]
    for c, d in blocked:
        out = []
        for s, e in segs:
            if d <= s or c >= e:
                out.append((s, e))
            else:
                if c > s:
                    out.append((s, c))
                if d < e:
                    out.append((d, e))
        segs = out
    return [s for s in segs if s[1] - s[0] > 0.3]


def _distribute(free, n, w, gap=0.5):
    """Positions (a, b) for up to n openings of width w in the free spans."""
    free = sorted(free, key=lambda s: -(s[1] - s[0]))
    for k in range(n, 0, -1):
        if free and free[0][1] - free[0][0] >= k * w + (k - 1) * gap:
            s, e = free[0]
            out = []
            for i in range(k):
                c = s + (e - s) * (i + 0.5) / k
                out.append((c - w / 2, c + w / 2))
            return out
    out = []
    for s, e in free:
        if len(out) >= n:
            break
        if e - s >= w:
            c = (s + e) * 0.5
            out.append((c - w / 2, c + w / 2))
        elif e - s >= w * 0.7:
            out.append((s, e))
    return out


def ext_openings(P, st, R, zf_of, blocked, balcony):
    """Fill room.ops with exterior windows/doors following the style. Returns {(lvl, side): [Op...]} in
    world coordinates along the side."""
    W, D = P.W, P.D
    S = st["name"]
    out = {}
    entry_done = False
    for r in P.rooms:
        zf = zf_of(r.lvl)
        ix0, iy0, ix1, iy1 = r.inner(W, D)
        sides = r.ext_sides(W, D)
        bath_done = False
        for side in sides:
            span = (ix0, ix1) if side in "SN" else (iy0, iy1)
            blk = blocked.get((r.lvl, side), [])
            free = _free(span, blk)
            L = span[1] - span[0]
            specs = []
            std = (zf + 0.75, zf + 2.35)
            front = side == "S"
            arch_f = 0.4 if (S == "spanish" and front) else (0.5 if S == "spanish" and R.random() < 0.4 else 0.0)
            k = r.kind
            if k == "hall":
                if side == "S" and r.lvl == 0 and not entry_done:
                    ew = 1.1 if S == "modern" else 1.05
                    c = (span[0] + span[1]) * 0.5
                    specs.append(([(c - ew / 2, c + ew / 2)], zf, zf + (2.45 if S == "spanish" else 2.3),
                                  0.52 if S == "spanish" else 0.0, "entry"))
                    entry_done = True
                elif side == "S" and r.lvl == 1:
                    specs.append((_distribute(free, 1, 0.85), zf + 0.5, zf + 2.4, 0.0, "window"))
                elif side == "N":
                    specs.append((_distribute(free, 1, 0.8), *std, 0.0, "window"))
            elif k == "living":
                if S == "modern":
                    specs.append((_distribute(free, 1, min(4.5, L - 0.8)), zf, zf + 2.6, 0.0, "glass"))
                elif S == "ranch" and front:
                    specs.append((_distribute(free, 1, min(2.6, L - 1.0)), zf + 0.55, zf + 2.25, 0.0, "window"))
                elif front:
                    specs.append((_distribute(free, 2, 1.3 if S == "spanish" else 1.15), *std, arch_f, "window"))
                else:
                    specs.append((_distribute(free, 1, 1.1), *std, arch_f, "window"))
            elif k == "dining":
                if side == "N":
                    wd = 2.4 if S == "modern" else (1.8 if S == "ranch" else 1.3)
                    specs.append((_distribute(free, 1, wd), zf, zf + (2.6 if S == "modern" else 2.3), 0.0,
                                  "glass" if S == "modern" else "french"))
                else:
                    specs.append((_distribute(free, 1, 1.2), *std, arch_f, "window"))
            elif k == "kitchen":
                if side == "N":
                    ww = 2.0 if S == "modern" else 1.4
                    if L >= 4.2 and r.lvl == 0:
                        f2 = sorted(free, key=lambda s: -(s[1] - s[0]))
                        s0, s1 = f2[0] if f2 else span
                        specs.append(([(s0 + 0.15, s0 + 0.15 + ww)], zf + 1.05, zf + 2.35, 0.0, "window"))
                        fw = 1.3 if S != "modern" else 1.6
                        if s1 - (s0 + 0.15 + ww) > fw + 0.9:
                            specs.append(([(s1 - 0.25 - fw, s1 - 0.25)], zf, zf + 2.3, 0.0, "glass" if S == "modern" else "french"))
                    else:
                        specs.append((_distribute(free, 1, ww), zf + 1.05, zf + 2.35, 0.0, "window"))
                else:
                    specs.append((_distribute(free, 1, 1.0), *std, 0.0, "window"))
            elif k == "bed":
                if r.lvl == 1 and front and balcony:
                    specs.append((_distribute(free, 1, 1.25), zf, zf + 2.3, 0.0, "french"))
                elif S == "modern":
                    specs.append((_distribute(free, 1, min(2.4, L - 1.0)), zf + 0.6, zf + 2.5, 0.0, "glass"))
                elif S == "ranch" and front:
                    specs.append((_distribute(free, 1, 1.7), zf + 0.9, zf + 2.25, 0.0, "window"))
                else:
                    specs.append((_distribute(free, 1, 1.3 if front else 1.15), *std, arch_f, "window"))
            elif k == "bath":
                if bath_done:
                    continue
                bw = 1.3 if S == "modern" else 0.75
                specs.append((_distribute(free, 1, bw), zf + (1.6 if S == "modern" else 1.3), zf + 2.25, 0.0, "window"))
                bath_done = True
            elif k == "den":
                specs.append((_distribute(free, 1, 1.4 if front else 1.1), *std, arch_f, "window"))
            for pos, z0, z1, arch, kind in specs:
                for a, b in pos:
                    o = Op(a, b, z0, z1, arch, kind, grille=(S == "spanish" and front and kind == "window" and r.lvl == 0))
                    out.setdefault((r.lvl, side), []).append(o)
                    r.ops.append((side, a, b, z0, z1, kind))
    return out


def side_frame(side, W, D):
    """Wall frame + converter from world-along-side coordinate to wall t. Side walls are shortened by T."""
    if side == "S":
        return frame_front(W, D), W, (lambda a, b: (a, b))
    if side == "N":
        return frame_back(W, D), W, (lambda a, b: (W - b, W - a))
    F = frame_left(W, D) if side == "W" else frame_right(W, D)
    F2 = (lambda F: (lambda t, n, z: F(t + T, n, z)))(F)
    if side == "W":
        return F2, D - 2 * T, (lambda a, b: (D - b - T, D - a - T))
    return F2, D - 2 * T, (lambda a, b: (a - T, b - T))


# ----------------------------------------------------------------------------------- house
def build(coll, style="spanish", seed=1, W=None, D=None, opts=None):
    """opts (optional overrides): tint, door, shutter, roof (colours), wrap (farm porch around the east side)."""
    opts = opts or {}
    R = rng(seed * 7919 + sum(map(ord, style)))
    S = style
    st = dict(name=S)
    two = S in ("monterey", "farm") or (S == "modern" and R.random() < 0.5)
    if S == "farm":
        W = W or round(R.uniform(10.6, 12.4), 1)
        D = D or round(R.uniform(9.8, 11.0), 1)
    elif S == "ranch":
        W = W or round(R.uniform(12.5, 14.0), 1)
        D = D or round(R.uniform(9.6, 10.6), 1)
    else:
        W = W or round(R.uniform(11.0, 13.0), 1)
        D = D or round(R.uniform(10.4, 11.8), 1)
    levels = 2 if two else 1
    CH = CH2 if two else CH1
    zf_of = lambda l: FZ + l * H2
    ceil_of = lambda l: zf_of(l) + CH
    ZE = (FZ + H2 + 2.9) if two else (FZ + 3.0)
    roof_kind = {"spanish": "gable", "monterey": "gable", "ranch": "hip", "modern": "flat", "farm": "gable"}[S]
    parapet = 0.65 if roof_kind == "flat" else 0.0
    pitch = math.radians({"monterey": R.uniform(17, 21), "farm": R.uniform(33, 38)}.get(S, R.uniform(19, 24)))
    open_plan = S == "modern"
    P = plan_two(W, D, R, open_plan) if two else plan_single(W, D, R, open_plan)

    # palette
    if S == "spanish":
        tint, mo, mo_up = R.choice(WARM), "Stucco", "Stucco"
    elif S == "monterey":
        tint, mo = R.choice(WHITE + WARM[:2]), "Stucco"
        mo_up = R.choice(["Stucco", "Siding"])
    elif S == "ranch":
        tint, mo = R.choice(SIDING), "Siding"
        mo_up = mo
    elif S == "farm":
        tint, mo = R.choice(WHITE + SIDING[:2] + [(0.95, 0.88, 0.7), (0.75, 0.82, 0.86)]), "Siding"
        mo_up = mo
    else:
        tint, mo, mo_up = R.choice(WHITE), "Plaster", "Plaster"
    front_mat = "Brick" if (S == "ranch" and R.random() < 0.6) else None
    shut_col = R.choice(SHUTTER)
    door_col = R.choice(DOOR)
    frame = {"spanish": "WoodDark", "monterey": R.choice(["WoodDark", "TrimWhite"]), "ranch": "TrimWhite", "modern": "FrameBlack",
             "farm": "TrimWhite"}[S]
    lites = {"spanish": (0.42, 0.5), "monterey": (0.36, 0.42), "ranch": (0.55, 0.62), "modern": (2.0, 9.0), "farm": (0.4, 0.5)}[S]
    ng = {"spanish": 0.13, "monterey": 0.12, "ranch": 0.1, "modern": 0.07, "farm": 0.1}[S]
    use_shutters = S in ("monterey", "ranch", "farm")
    tint = opts.get("tint", tint)
    door_col = opts.get("door", door_col)
    shut_col = opts.get("shutter", shut_col)

    # garage
    if S == "farm":
        GW, GD, gy0, gkind, gdoor = 0.0, 0.0, 0.0, None, None
    elif S == "ranch":
        GW, GD, gy0, gkind, gdoor = 6.4, D, 0.0, "shared", "panel"
    elif S == "modern":
        GW, GD, gy0, gkind, gdoor = 6.2, 6.6, 0.0, "flat", "modern"
    else:
        GW, GD, gy0, gkind, gdoor = 6.2, 6.5, 0.6, "gable", ("wood" if S == "spanish" else R.choice(["wood", "panel"]))
    gx0 = W

    shell = MB("Shell")
    trim = MB("Trim")
    roof = MB("Roof")
    shell.tint(tint)

    # fireplace / chimney on the W wall of the living room
    liv = [r for r in P.rooms if r.kind == "living"][0]
    blocked = {}
    chim = None
    if S != "modern" and liv.x0 < 1e-6:
        ix0, iy0, ix1, iy1 = liv.inner(W, D)
        yc = round((iy0 + iy1) * 0.5, 2)
        liv.fire = yc
        chim = (yc - 0.6, yc + 0.6)
        for l in range(levels):
            blocked[(l, "W")] = [(chim[0] - 0.2, chim[1] + 0.2)]
    if GW > 0:
        blocked.setdefault((0, "E"), []).append((gy0 - 0.15, gy0 + GD + 0.15))
    balcony = S == "monterey"
    ops = ext_openings(P, st, R, zf_of, blocked, balcony)

    # ---- exterior walls, per level band
    wall_list = []
    for side in ("S", "N", "W", "E"):
        F, L, conv = side_frame(side, W, D)
        for l in range(levels):
            z0 = 0.0 if l == 0 else zf_of(l)
            z1 = (zf_of(l + 1) if l < levels - 1 else ZE + parapet)
            os_ = []
            for o in ops.get((l, side), []):
                a, b = conv(o.a, o.b)
                os_.append(Op(a, b, o.z0, o.z1, o.arch, o.kind, **o.kw))
            m_out = mo_up if l > 0 else mo
            if front_mat and side == "S":
                m_out = front_mat
            if m_out == "Brick":
                shell.tint((1, 1, 1))
            wall(shell, F, L, z0, z1, 0.0, T, os_, m_out, "Paint")
            shell.tint(tint)
            baseboards(trim, F, L, os_, zf_of(l), ["in"], T)
            wall_list.append((side, l, F, L, os_))
        # plinth band
        if mo in ("Stucco", "Plaster"):
            shell.tint((tint[0] * 0.8, tint[1] * 0.78, tint[2] * 0.74))
            fbox(shell, F, 0.0, L, -0.02, 0.0, 0.0, FZ - 0.05, mo)
            shell.tint(tint)
        else:
            fbox(shell, F, 0.0, L, -0.025, 0.0, 0.0, FZ - 0.05, "Concrete")
        if levels == 2:
            fbox(trim, F, -0.04 if side in "SN" else -T - 0.05, L + (0.04 if side in "SN" else T + 0.05), -0.05, 0.0,
                 zf_of(1) - 0.1, zf_of(1) + 0.04, "WoodDark" if S == "monterey" else "Plaster")
    # joinery
    for side, l, F, L, os_ in wall_list:
        for o in os_:
            if o.kind == "entry":
                if S == "spanish":
                    entry_door(trim, F, o, 0.16)
                else:
                    panel_door(trim, F, o, 0.14, door_col if S != "monterey" else (0.16, 0.08, 0.04), modern=(S == "modern"), glass=(S == "ranch"))
            elif o.kind == "french":
                fm = frame if S != "spanish" else "TrimWhite"
                window(trim, F, Op(o.a, (o.a + o.b) * 0.5 + 0.02, o.z0 + 0.01, o.z1), ng + 0.03, fm, (0.3, 0.55), sill_out=False)
                window(trim, F, Op((o.a + o.b) * 0.5 - 0.02, o.b, o.z0 + 0.01, o.z1), ng + 0.03, fm, (0.3, 0.55), sill_out=False)
            elif o.kind == "glass":
                n = max(1, round((o.b - o.a) / 1.5))
                for k in range(n):
                    a = o.a + (o.b - o.a) * k / n - (0.02 if k else 0.0)
                    b = o.a + (o.b - o.a) * (k + 1) / n + (0.02 if k < n - 1 else 0.0)
                    window(trim, F, Op(a, b, o.z0 + 0.01, o.z1), ng, frame, (9, 9), sill_out=False)
            else:
                window(trim, F, o, ng, frame, lites, grille=o.kw.get("grille", False))
                if use_shutters and o.arch == 0 and (side == "S" or S == "monterey") and o.b - o.a < 1.9:
                    shutters(trim, F, o, shut_col)

    # gable triangles (sides) or parapet handled by wall height
    if roof_kind == "gable":
        tp = math.tan(pitch)
        for side in ("W", "E"):
            F, L, conv = side_frame(side, W, D)
            tri = [(-T, ZE), (L + T, ZE), (L * 0.5, ZE + (L + 2 * T) * 0.5 * tp)]
            if mo_up == "Brick":
                shell.tint((1, 1, 1))
            shell.slab(tri, F, 0.0, T, mo_up, "Paint", mo_up)
            shell.tint(tint)
            for k in (-1, 0, 1):
                cx = L * 0.5 + k * 0.16
                zc = ZE + (L * 0.5) * tp * 0.55
                pts = [(cx + 0.06 * math.cos(2 * math.pi * j / 10), zc + 0.06 * math.sin(2 * math.pi * j / 10)) for j in range(10)]
                trim.slab(pts, F, -0.03, 0.05, "Clay" if S != "farm" else "TrimWhite")

    # ---- partitions per level
    build_partitions(shell, trim, P, zf_of, ceil_of, R, S)
    shell.tint((1, 1, 1))

    # ---- floors, slabs, ceilings, stair
    shell.box(-0.05, -0.05, 0.0, W + 0.05, D + 0.05, FZ - 0.03, "Concrete")
    fl = FLOORS[S]
    for r in P.rooms:
        zf = zf_of(r.lvl)
        x0 = T if r.x0 < 1e-6 else r.x0
        y0 = T if r.y0 < 1e-6 else r.y0
        x1 = W - T if r.x1 > W - 1e-6 else r.x1
        y1 = D - T if r.y1 > D - 1e-6 else r.y1
        if r.void:
            y0 = max(y0, r.void[3])
        shell.box(x0, y0, zf - 0.03, x1, y1, zf, fl.get(r.kind, "WoodFloor"))
    if levels == 2:
        z0, z1 = ceil_of(0), zf_of(1) - 0.03
        vx0, vy0, vx1, vy1 = P.rooms[[r.void is not None for r in P.rooms].index(True)].void
        pm = {"z-": "Plaster", "y-": "TrimWhite", "x-": "Paint", "x+": "Paint"}
        for a in ((T - 0.02, T - 0.02, vx0 + TI * 0.5, D - T + 0.02), (vx1 - TI * 0.5, T - 0.02, W - T + 0.02, D - T + 0.02),
                  (vx0 + TI * 0.5, vy1, vx1 - TI * 0.5, D - T + 0.02)):
            shell.box(a[0], a[1], z0, a[2], a[3], z1, "Concrete", mats=pm)
        stair(trim, P.stair, zf_of(0), H2)
    ztop = ceil_of(levels - 1)
    shell.box(T - 0.02, T - 0.02, ztop, W - T + 0.02, D - T + 0.02, ztop + (0.08 if roof_kind != "flat" else ZE - ztop - 0.08),
              "Plaster" if roof_kind != "flat" else "Concrete", mats={"z-": "Plaster"})
    if S == "spanish":
        ix0, iy0, ix1, iy1 = liv.inner(W, D)
        zc = ceil_of(0)
        along_x = (ix1 - ix0) < (iy1 - iy0)
        n = int(((iy1 - iy0) if not along_x else (ix1 - ix0)) / 1.15)
        for k in range(n):
            if not along_x:
                x = ix0 + 0.6 + k * (ix1 - ix0 - 1.2) / max(1, n - 1)
                trim.box(x - 0.08, iy0, zc - 0.2, x + 0.08, iy1, zc, "WoodDark")
            else:
                y = iy0 + 0.6 + k * (iy1 - iy0 - 1.2) / max(1, n - 1)
                trim.box(ix0, y - 0.08, zc - 0.2, ix1, y + 0.08, zc, "WoodDark")

    # ---- entry, porch / balcony / canopy
    hall0 = P.entry_room
    e = [o for o in hall0.ops if o[5] == "entry"][0]
    dc = (e[1] + e[2]) * 0.5
    lights = []
    path_y = -0.2
    porch = []
    if S == "spanish":
        roof_extra = []
        path_y = porch_arcade(shell, trim, MB("PorchRoof"), dc, W, tint, R, lights, roof_extra)
        px0 = max(0.0, dc - 2.95)
        porch = [(px0, -2.1, min(W, px0 + 5.9), 0.0), (dc - 0.85, -2.78, dc + 0.85, -2.1)]
    else:
        roof_extra = []
        for x in (dc - 0.85, dc + 0.85):
            lights.append(lantern(trim, x, -0.02, FZ + 1.9, S == "modern"))
    if S == "monterey":
        stoop(shell, dc, 1.4)
        path_y = -1.45
        porch = [(dc - 1.4, -1.1, dc + 1.4, 0.0), (dc - 0.84, -1.45, dc + 0.84, -1.1)]
        bd = 1.25
        balcony_build(trim, 0.25, W - 0.25, zf_of(1), bd, ZE, pitch, R)
    elif S == "farm":
        path_y, porch = porch_farm(shell, trim, roof, dc, W, D, R, lights, wrap=opts.get("wrap"))
    elif S == "ranch":
        path_y = porch_pent(shell, trim, roof, dc, W, R, lights)
        porch = [(max(0.25, dc - 2.8), -1.9, min(W - 0.25, dc + 2.8), 0.0), (dc - 0.8, -2.25, dc + 0.8, -1.9)]
    elif S == "modern":
        path_y = canopy(shell, trim, dc, W, lights, R)
        porch = [(dc - 1.3, -1.9, dc + 1.3, 0.0)]
        # wood cladding on the hall strip, full height
        xa, xb = hall0.x0, hall0.x1
        Fc = (lambda t, n, z: (xa - 0.15 + t, n, z))
        cops = []
        for side, l, F, L, os_ in wall_list:
            if side == "S":
                for o in os_:
                    if o.a < xb + 0.15 and o.b > xa - 0.15:
                        cops.append(Op(o.a - (xa - 0.15), o.b - (xa - 0.15), o.z0, o.z1, 0.0, o.kind))
        wall(trim, Fc, xb - xa + 0.3, 0.0, ZE + parapet, -0.05, 0.0, cops, "WoodClad", "WoodClad")

    # ---- chimney + fireplace
    if chim:
        cy0, cy1 = chim
        if roof_kind == "gable":
            zr = ZE + D * 0.5 * math.tan(pitch)
            ztop_c = zr + 0.9
        else:
            ztop_c = ZE + D * 0.5 * math.tan(pitch) + 0.6
        cm = "Brick" if S in ("ranch", "farm") else mo
        if cm == "Brick":
            shell.tint((1, 1, 1))
        else:
            shell.tint(tint)
        shell.box(-0.66, cy0, 0.0, 0.0, cy1, ztop_c, cm)
        shell.box(-0.72, cy0 - 0.06, ztop_c, 0.06, cy1 + 0.06, ztop_c + 0.1, cm)
        shell.tint((1, 1, 1))
        if S in ("ranch", "farm"):
            trim.box(-0.55, cy0 + 0.2, ztop_c + 0.1, -0.15, cy1 - 0.2, ztop_c + 0.45, "Iron")
        else:
            trim.box(-0.52, cy0 + 0.15, ztop_c + 0.1, -0.14, cy1 - 0.15, ztop_c + 0.35, "Clay")
            trim.box(-0.64, cy0 + 0.05, ztop_c + 0.35, -0.02, cy1 - 0.05, ztop_c + 0.43, "Clay")

    # ---- garage
    if GW > 0:
        garage(shell, trim, roof, gkind, gdoor, R, W, D, gx0, gy0, GW, GD, mo if mo != "Siding" else "Siding", tint, ZE, parapet, S)
        lights.append(lantern(trim, gx0 + 0.35, gy0 - 0.02, 2.3, S == "modern"))

    # ---- main roof
    if S == "farm":
        col = R.choice([(1, 1, 1), (0.7, 0.72, 0.75), (0.75, 0.55, 0.45), (0.55, 0.6, 0.55)])
        col = opts.get("roof", col)
        roofs.gable(roof, 0.0, 0.0, W, D, ZE, pitch, ov_e=0.45, ov_g=0.35, R=R, cover="shingle", col=col)
    elif roof_kind == "gable":
        ovf = 1.25 + 0.4 if S == "monterey" else 0.5
        gable_roof(roof, Matrix.Identity(4), W, D, ZE, pitch, ov_e=(ovf, 0.5), ov_g=0.35, R=R)
    elif roof_kind == "hip":
        col = R.choice([(1, 1, 1), (0.85, 0.75, 0.65), (0.7, 0.72, 0.75), (1.1, 0.95, 0.8)])
        roofs.hip_roof(roof, Matrix.Identity(4), W + GW, D, ZE, pitch, ov=0.65, R=R, cover="shingle", col=col)
    else:
        roofs.flat_roof(roof, 0.0, 0.0, W, D, ZE, T, parapet, R=R)

    obs = [shell.build(coll, bevel=0.012), trim.build(coll, bevel=0.004), roof.build(coll)]
    obs += [m.build(coll) for m in roof_extra]
    # ---- furniture
    obs += furnish.furnish(coll, P, S, R, zf_of, ceil_of, W, D)
    info = dict(W=W, D=D, GW=GW, GD=GD, gx0=gx0, gy0=gy0, FZ=FZ, door_x=dc, path_y=path_y, style=S, levels=levels,
                width=W + GW, liv=liv.inner(W, D), ZE=ZE, porch=porch,
                rooms=[dict(kind=r.kind, name=r.name, lvl=r.lvl, inner=r.inner(W, D), zf=zf_of(r.lvl), ceil=ceil_of(r.lvl), ops=list(r.ops))
                       for r in P.rooms])
    return obs, lights, info


# ----------------------------------------------------------------------------------- style pieces
def porch_arcade(shell, trim, roof_porch, dc, W, tint, R, lights, roof_out):
    PD, PT = 2.1, 0.35
    px0 = max(0.0, dc - 2.95)
    px1 = min(W, px0 + 5.9)
    PZ = FZ + 2.5
    PW = px1 - px0
    o = (PW - 4 * 0.45) / 3
    arc_ops = [Op(0.45 + k * (o + 0.45), 0.45 + k * (o + 0.45) + o, FZ, FZ + 2.2, 0.55, "arch") for k in range(3)]
    Fp = lambda t, n, z: (px0 + t, -PD + n, z)
    shell.tint(tint)
    wall(shell, Fp, PW, 0.0, PZ, 0.0, PT, arc_ops, "Stucco", "Stucco")
    side_ops = [Op(0.3, PD - PT - 0.25, FZ, FZ + 2.2, 0.55, "arch")]
    Fl = lambda t, n, z: (px0 + n, -t, z)
    Fr = lambda t, n, z: (px1 - n, -(PD - PT) + t, z)
    wall(shell, Fl, PD - PT, 0.0, PZ, 0.0, PT, side_ops, "Stucco", "Stucco")
    wall(shell, Fr, PD - PT, 0.0, PZ, 0.0, PT, side_ops, "Stucco", "Stucco")
    shell.tint((1, 1, 1))
    shell.box(px0, -PD, 0.0, px1, 0.0, FZ, "Saltillo", mats={"x-": "Stucco", "x+": "Stucco", "y-": "Stucco"})
    trim.box(px0 + PT, -PD + PT, PZ - 0.12, px1 - PT, 0.0, PZ, "WoodDark")
    for k in range(4):
        x = px0 + PT + 0.3 + k * (PW - 2 * PT - 0.6) / 3
        trim.box(x - 0.07, -PD + PT, PZ - 0.3, x + 0.07, 0.0, PZ - 0.12, "WoodDark")
    trim.box(px0, -PD, PZ, px1, 0.0, PZ + 0.06, "Concrete")
    a20 = math.radians(20)
    pent(roof_porch, Vector((px0 - 0.35, -PD - 0.4, PZ - 0.02)), Vector((1, 0, 0)),
         Vector((0, math.cos(a20), math.sin(a20))), PW + 0.7, 0.95, R)
    for xs, sgn in ((px0 - 0.4, 1), (px1 + 0.4, -1)):
        pent(roof_porch, Vector((xs, -PD + 0.45, PZ - 0.02)), Vector((0, 1, 0)),
             Vector((sgn * math.cos(a20), 0, math.sin(a20))), PD - 1.0, 0.95, R)
    roof_out.append(roof_porch)
    sx0, sx1 = dc - 0.85, dc + 0.85
    shell.box(sx0, -PD - 0.34, 0.0, sx1, -PD, FZ - 0.15, "Saltillo", mats={"x-": "Stucco", "x+": "Stucco", "y-": "Stucco"})
    shell.box(sx0, -PD - 0.68, 0.0, sx1, -PD - 0.34, FZ - 0.3, "Saltillo", mats={"x-": "Stucco", "x+": "Stucco", "y-": "Stucco"})
    lx, ly, lz = dc, -PD * 0.5, PZ - 0.95
    trim.cyl(lx, ly, 0.008, lz + 0.35, PZ - 0.12, "Iron", 6)
    trim.box(lx - 0.14, ly - 0.14, lz - 0.2, lx + 0.14, ly + 0.14, lz + 0.22, "Iron")
    trim.box(lx - 0.12, ly - 0.12, lz - 0.17, lx + 0.12, ly + 0.12, lz + 0.18, "LampWarm")
    trim.box(lx - 0.18, ly - 0.18, lz + 0.22, lx + 0.18, ly + 0.18, lz + 0.27, "Iron")
    trim.cyl(lx, ly, 0.05, lz + 0.27, lz + 0.36, "Iron", 8)
    lights.append(((lx, ly, lz - 0.3), 40.0))
    for x in (dc - 0.75, dc + 0.75):
        lights.append(lantern(trim, x, -0.02, FZ + 1.9))
    return -PD - 0.68


def stoop(shell, dc, w):
    shell.box(dc - w, -1.1, 0.0, dc + w, 0.0, FZ - 0.04, "Saltillo", mats={"x-": "Concrete", "x+": "Concrete", "y-": "Concrete"})
    shell.box(dc - w * 0.6, -1.45, 0.0, dc + w * 0.6, -1.1, (FZ - 0.04) * 0.5, "Saltillo", mats={"x-": "Concrete", "x+": "Concrete", "y-": "Concrete"})


def balcony_build(trim, x0, x1, zf1, bd, ZE, pitch, R):
    """Monterey cantilevered wooden balcony across the upper front, roofed by the deep main eave."""
    zt = zf1 - 0.02
    trim.box(x0, -bd, zt - 0.08, x1, 0.0, zt, "WoodMid")
    trim.box(x0, -bd, zt - 0.16, x1, -bd + 0.05, zt - 0.08, "WoodDark")
    n = int((x1 - x0) / 0.6)
    for k in range(n + 1):
        x = x0 + 0.08 + k * (x1 - x0 - 0.16) / n
        trim.box(x - 0.06, -bd - 0.18, zt - 0.36, x + 0.06, 0.0, zt - 0.08, "WoodDark")
        trim.box(x - 0.06, -bd - 0.18, zt - 0.36, x + 0.06, -bd + 0.05, zt - 0.3, "WoodDark")
    # posts up to a beam under the rafters
    tp = math.tan(pitch)
    zb = ZE - (bd - 0.08) * tp - 0.12 / math.cos(pitch) - 0.17
    npst = max(2, round((x1 - x0) / 2.6))
    posts = [x0 + 0.1 + k * (x1 - x0 - 0.2) / npst for k in range(npst + 1)]
    for x in posts:
        trim.box(x - 0.08, -bd + 0.02, zt, x + 0.08, -bd + 0.18, zb - 0.2, "WoodDark")
        trim.box(x - 0.11, -bd - 0.01, zb - 0.32, x + 0.11, -bd + 0.21, zb - 0.2, "WoodDark")
    trim.box(x0, -bd + 0.01, zb - 0.2, x1, -bd + 0.19, zb, "WoodDark")
    # railing
    zr = zt + 0.95
    trim.box(x0, -bd + 0.03, zr - 0.07, x1, -bd + 0.17, zr, "WoodDark")
    trim.box(x0, -bd + 0.05, zt + 0.06, x1, -bd + 0.15, zt + 0.12, "WoodDark")
    for xx in (x0, x1):
        trim.box(xx - 0.07 if xx > x0 else xx, -bd, zt, xx if xx > x0 else xx + 0.07, 0.0, zr, "WoodDark")
        trim.box(xx - 0.07 if xx > x0 else xx, -bd, zr - 0.07, xx if xx > x0 else xx + 0.07, 0.0, zr, "WoodDark")
    nb = int((x1 - x0) / 0.13)
    for k in range(nb):
        x = x0 + 0.1 + k * (x1 - x0 - 0.2) / nb
        if any(abs(x - p) < 0.12 for p in posts):
            continue
        trim.box(x - 0.022, -bd + 0.08, zt + 0.12, x + 0.022, -bd + 0.12, zr - 0.07, "WoodDark")
    for xx, sgn in ((x0 + 0.03, 1), (x1 - 0.03, -1)):
        for k in range(8):
            y = -bd + 0.15 + k * (bd - 0.3) / 7
            trim.box(xx - 0.022, y - 0.02, zt + 0.12, xx + 0.022, y + 0.02, zr - 0.07, "WoodDark")


def porch_farm(shell, trim, roof, dc, W, D, R, lights, wrap=None):
    """Wrap-around farmhouse porch: full front plus the east side, square posts, baluster railing, shingle shed roof."""
    PD = 2.4
    wrap = (R.random() < 0.7) if wrap is None else wrap
    PZ = FZ + 2.45
    a = math.radians(14)
    x1 = W + (PD if wrap else 0.0)
    shell.box(-0.3, -PD, 0.0, x1, 0.0, FZ - 0.08, "Concrete")
    trim.box(-0.3, -PD, FZ - 0.08, x1, 0.0, FZ - 0.03, "WoodMid")
    if wrap:
        shell.box(W, 0.0, 0.0, x1, D * 0.65, FZ - 0.08, "Concrete")
        trim.box(W, 0.0, FZ - 0.08, x1, D * 0.65, FZ - 0.03, "WoodMid")
    for k in range(3):
        trim.box(dc - 0.9, -PD - 0.3 * (k + 1), 0.0, dc + 0.9, -PD - 0.3 * k, (FZ - 0.03) * (3 - k) / 3.0, "WoodMid")
    n = max(2, round((x1 + 0.2) / 2.6))
    posts = [(-0.18 + k * (x1 - 0.12 + 0.18) / n, -PD + 0.12) for k in range(n + 1)]
    if wrap:
        posts += [(x1 - 0.12, D * 0.3), (x1 - 0.12, D * 0.65 - 0.12)]
    for (x, y) in posts:
        trim.box(x - 0.07, y - 0.07, FZ - 0.03, x + 0.07, y + 0.07, PZ, "TrimWhite")
        trim.box(x - 0.1, y - 0.1, FZ - 0.03, x + 0.1, y + 0.1, FZ + 0.2, "TrimWhite")
        trim.box(x - 0.1, y - 0.1, PZ - 0.3, x + 0.1, y + 0.1, PZ - 0.22, "TrimWhite")

    def rail(ax, ay, bx, by):
        L = math.hypot(bx - ax, by - ay)
        m = int(L / 0.12)
        for k in range(1, m):
            t = k / m
            x, y = ax + (bx - ax) * t, ay + (by - ay) * t
            trim.box(x - 0.02, y - 0.02, FZ + 0.05, x + 0.02, y + 0.02, FZ + 0.9, "TrimWhite")
        trim.box(min(ax, bx) - 0.04, min(ay, by) - 0.04, FZ + 0.88, max(ax, bx) + 0.04, max(ay, by) + 0.04, FZ + 0.95, "TrimWhite")
        trim.box(min(ax, bx) - 0.03, min(ay, by) - 0.03, FZ + 0.03, max(ax, bx) + 0.03, max(ay, by) + 0.03, FZ + 0.08, "TrimWhite")

    xs = sorted(p[0] for p in posts if p[1] < 0)
    for xa, xb in zip(xs, xs[1:]):
        if xa < dc + 0.9 and xb > dc - 0.9:
            if xa < dc - 1.0:
                rail(xa + 0.1, -PD + 0.12, dc - 0.95, -PD + 0.12)
            if xb > dc + 1.0:
                rail(dc + 0.95, -PD + 0.12, xb - 0.1, -PD + 0.12)
        else:
            rail(xa + 0.1, -PD + 0.12, xb - 0.1, -PD + 0.12)
    if wrap:
        rail(x1 - 0.12, -PD + 0.22, x1 - 0.12, D * 0.3 - 0.1)
        rail(x1 - 0.12, D * 0.3 + 0.1, x1 - 0.12, D * 0.65 - 0.22)
    trim.box(-0.3, -PD + 0.03, PZ - 0.22, x1, -PD + 0.21, PZ, "TrimWhite")
    roofs.shed(roof, Vector((-0.5, -PD - 0.35, PZ - 0.35 * math.tan(a))), Vector((1, 0, 0)),
               Vector((0, math.cos(a), math.sin(a))), x1 + 0.7, (PD + 0.35) / math.cos(a), R, "shingle",
               deck_mat="TrimWhite", fascia="TrimWhite")
    if wrap:
        trim.box(x1 - 0.21, 0.0, PZ - 0.22, x1 - 0.03, D * 0.65, PZ, "TrimWhite")
        roofs.shed(roof, Vector((x1 + 0.35, 0.0, PZ - 0.35 * math.tan(a))), Vector((0, 1, 0)),
                   Vector((-math.cos(a), 0, math.sin(a))), D * 0.65 + 0.3, (PD + 0.35) / math.cos(a), R, "shingle",
                   deck_mat="TrimWhite", fascia="TrimWhite")
    for x in (dc - 2.0, dc + 2.0):
        if 0.3 < x < W - 0.3:
            trim.box(x - 0.3, -1.4, FZ, x + 0.3, -0.9, FZ + 0.45, "WoodMid")
            trim.box(x - 0.3, -0.95, FZ + 0.45, x + 0.3, -0.9, FZ + 1.05, "WoodMid")
    lights.append(((dc, -PD * 0.5, PZ - 0.15), 30.0))
    trim.cyl(dc, -PD * 0.5, 0.16, PZ - 0.08, PZ, "Shade", 16)
    porch = [(-0.3, -PD, x1, 0.0), (dc - 0.9, -PD - 0.9, dc + 0.9, -PD)]
    if wrap:
        porch.append((W, 0.0, x1, D * 0.65))
    return -PD - 0.9, porch


def porch_pent(shell, trim, roof, dc, W, R, lights):
    PD = 1.9
    px0 = max(0.25, dc - 2.8)
    px1 = min(W - 0.25, dc + 2.8)
    shell.box(px0, -PD, 0.0, px1, 0.0, FZ - 0.05, "Concrete")
    shell.box(dc - 0.8, -PD - 0.35, 0.0, dc + 0.8, -PD, (FZ - 0.05) * 0.5, "Concrete")
    PZ = FZ + 2.3
    a = math.radians(14)
    n = max(2, round((px1 - px0) / 2.5))
    for k in range(n + 1):
        x = px0 + 0.1 + k * (px1 - px0 - 0.2) / n
        trim.box(x - 0.07, -PD + 0.06, FZ - 0.05, x + 0.07, -PD + 0.2, PZ, "TrimWhite")
        trim.box(x - 0.1, -PD + 0.03, FZ - 0.05, x + 0.1, -PD + 0.23, FZ + 0.15, "TrimWhite")
    trim.box(px0, -PD + 0.04, PZ - 0.22, px1, -PD + 0.22, PZ, "TrimWhite")
    roofs.shed(roof, Vector((px0 - 0.2, -PD - 0.3, PZ - 0.3 * math.tan(a))), Vector((1, 0, 0)),
               Vector((0, math.cos(a), math.sin(a))), px1 - px0 + 0.4, (PD + 0.3) / math.cos(a), R, "shingle",
               deck_mat="TrimWhite", fascia="TrimWhite")
    lights.append(((dc, -PD * 0.5, PZ - 0.1), 30.0))
    trim.cyl(dc, -PD * 0.5, 0.16, PZ - 0.05, PZ + 0.02, "Shade", 16)
    return -PD - 0.35


def canopy(shell, trim, dc, W, lights, R):
    cx0, cx1 = max(0.0, dc - 1.9), min(W, dc + 1.9)
    zc = FZ + 2.6
    shell.tint((1, 1, 1))
    shell.box(cx0, -1.7, zc, cx1, 0.0, zc + 0.22, "Plaster")
    for x in (dc - 0.8, dc + 0.8):
        trim.cyl(x, -0.8, 0.06, zc - 0.005, zc + 0.001, "LampWarm", 16)
        lights.append(((x, -0.8, zc - 0.15), 25.0))
    shell.box(dc - 1.3, -1.9, 0.0, dc + 1.3, 0.0, FZ - 0.04, "Concrete")
    # vertical slat screen beside the entry
    for k in range(9):
        x = dc + 1.05 + k * 0.09
        trim.box(x - 0.02, -0.65, FZ - 0.04, x + 0.02, -0.6, zc, "WoodClad")
    return -1.9


def garage(shell, trim, roof, gkind, gdoor, R, W, D, gx0, gy0, GW, GD, mo, tint, ZE, parapet, S):
    gz = 0.15
    gze = ZE if gkind == "shared" else (3.25 if gkind == "flat" else 2.95)
    top = gze + (0.5 if gkind == "flat" else 0.0)
    Ff = lambda t, n, z: (gx0 + t, gy0 + n, z)
    Fb = lambda t, n, z: (gx0 + GW - t, gy0 + GD - n, z)
    Fr = lambda t, n, z: (gx0 + GW - n, gy0 + T + t, z)
    dw = 0.6
    gd = Op(dw, GW - dw, gz, 2.4, 0.0, "garage")
    m = "WoodClad" if S == "modern" else mo
    if m in ("Brick", "WoodClad"):
        shell.tint((1, 1, 1))
    else:
        shell.tint(tint)
    wall(shell, Ff, GW, 0.0, top, 0.0, T, [gd], m, "Paint")
    shell.tint(tint)
    wall(shell, Fb, GW, 0.0, top, 0.0, T, [], mo if S != "modern" else "Plaster", "Paint")
    wall(shell, Fr, GD - 2 * T, 0.0, top, 0.0, T, [Op(2.0, 2.95, gz, 2.2, 0.0, "door")], mo if S != "modern" else "Plaster", "Paint")
    shell.tint((1, 1, 1))
    shell.box(gx0, gy0, 0.0, gx0 + GW, gy0 + GD, gz, "Concrete")
    fbox(trim, Fr, 2.02, 2.93, 0.12, 0.17, gz, 2.18, "WoodDark")
    garage_door(trim, Ff, dw, GW - dw, gz, 2.4, gdoor, R)
    if gkind == "gable":
        gtp = math.tan(math.radians(24))
        shell.tint(tint)
        for F in (Ff, Fb):
            shell.slab([(0.0, gze), (GW, gze), (GW * 0.5, gze + GW * 0.5 * gtp)], F, 0.0, T, mo, "Paint", mo)
        shell.tint((1, 1, 1))
        Gg = Matrix.Translation((gx0 + GW, gy0, 0.0)) @ Matrix.Rotation(math.radians(90), 4, "Z")
        gable_roof(roof, Gg, GD, GW, gze, math.radians(24), ov_e=(0.4, 0.0), ov_g=0.35, R=R)
    elif gkind == "flat":
        shell.box(gx0 + T - 0.02, gy0 + T - 0.02, gze - 0.3, gx0 + GW - T + 0.02, gy0 + GD - T + 0.02, gze - 0.06,
                  "Concrete", mats={"z-": "Paint"})
        roofs.flat_roof(roof, gx0 - T, gy0, gx0 + GW, gy0 + GD, gze, T, 0.5, R=R, hvac=False)
    else:  # shared: ceiling only, roof comes from the main hip
        shell.box(gx0 - 0.02, gy0 + T - 0.02, gze - 0.1, gx0 + GW - T + 0.02, gy0 + GD - T + 0.02, gze, "Paint")
