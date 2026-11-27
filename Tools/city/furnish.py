"""Rule-based furniture layout for generated houses.

Each room knows its inner rectangle and every opening on its four sides (S front -y, N back +y, W -x, E +x).
Pieces are placed against walls (back to the wall) or relative to a focal wall, with an occupancy list so
nothing blocks a door, an arch or another piece. All furniture pieces face local -Y around their origin.
"""
import math

import furniture as FU
from kit import MB, place

ROT_AG = {"S": 180, "N": 0, "W": 90, "E": -90}     # piece's back against that wall
ROT_FACE = {"S": 0, "N": 180, "W": -90, "E": 90}   # piece looks toward that wall
OPP = {"S": "N", "N": "S", "W": "E", "E": "W"}
SIGN = {"N": 1, "S": -1, "W": 1, "E": -1}          # local x -> along-wall world coord


class Ctx:
    def __init__(self, coll, room, P, W, D, zf, ceil, R, style):
        self.coll, self.room, self.P, self.W, self.D = coll, room, P, W, D
        self.zf, self.ceil, self.R, self.S = zf, ceil, R, style
        self.ix0, self.iy0, self.ix1, self.iy1 = room.inner(W, D)
        if room.void:
            self.iy0 = max(self.iy0, room.void[3] + 0.05)
        self.occ = []
        self.obs = []
        self.n = 0
        for side, a, b, z0, z1, kind in room.ops:
            if z0 <= zf + 0.05:
                self.occ.append(self.zone(side, a - 0.1, b + 0.1, 1.0 if kind in ("door", "entry") else 0.85))

    # ---------------------------------------------------------------- geometry
    def nm(self, s):
        self.n += 1
        return f"{self.room.name}{self.room.lvl}_{s}{self.n}_{id(self) % 9973}"

    def span(self, side):
        return (self.ix0, self.ix1) if side in "SN" else (self.iy0, self.iy1)

    def depth(self, side):
        return (self.iy1 - self.iy0) if side in "SN" else (self.ix1 - self.ix0)

    def zone(self, side, a, b, d):
        if side == "S":
            return (a, self.iy0, b, self.iy0 + d)
        if side == "N":
            return (a, self.iy1 - d, b, self.iy1)
        if side == "W":
            return (self.ix0, a, self.ix0 + d, b)
        return (self.ix1 - d, a, self.ix1, b)

    def pos(self, side, along, dist):
        if side == "S":
            return along, self.iy0 + dist
        if side == "N":
            return along, self.iy1 - dist
        if side == "W":
            return self.ix0 + dist, along
        return self.ix1 - dist, along

    def free(self, side, h):
        s0, s1 = self.span(side)
        blk = []
        for sd, a, b, z0, z1, kind in self.room.ops:
            if sd != side:
                continue
            if z0 <= self.zf + 0.05:
                blk.append((a - 0.15, b + 0.15))
            elif z0 - self.zf < h:
                blk.append((a - 0.05, b + 0.05))
        segs = [(s0, s1)]
        for c, d in blk:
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
        return sorted([s for s in segs if s[1] - s[0] > 0.3], key=lambda s: -(s[1] - s[0]))

    def has_window(self, side):
        return any(sd == side and z0 > self.zf + 0.05 for sd, a, b, z0, z1, k in self.room.ops)

    def rect(self, x, y, rot, w, d):
        if abs(rot) % 180 == 90:
            w, d = d, w
        return (x - w / 2, y - d / 2, x + w / 2, y + d / 2)

    def fits(self, r):
        if r[0] < self.ix0 - 1e-3 or r[1] < self.iy0 - 1e-3 or r[2] > self.ix1 + 1e-3 or r[3] > self.iy1 + 1e-3:
            return False
        for o in self.occ:
            if r[0] < o[2] - 1e-3 and r[2] > o[0] + 1e-3 and r[1] < o[3] - 1e-3 and r[3] > o[1] + 1e-3:
                return False
        return True

    def put(self, ob, x, y, rot=0.0, w=None, d=None, z=None):
        place(ob, x, y, self.zf if z is None else z, rot)
        self.obs.append(ob)
        if w:
            self.occ.append(self.rect(x, y, rot, w, d))
        return ob

    def try_put(self, make, x, y, rot, w, d, z=None):
        r = self.rect(x, y, rot, w, d)
        if not self.fits(r):
            return None
        return self.put(make(), x, y, rot, w, d, z)

    def against(self, make, side, along, w, d, off=0.02, z=None, rot_add=0.0, origin=None):
        """Back to the wall at 'side', centred at 'along'. origin: distance of the piece origin from its back."""
        dist = off + (d / 2 if origin is None else origin)
        x, y = self.pos(side, along, off + d / 2)
        ox, oy = self.pos(side, along, dist)
        r = self.rect(x, y, ROT_AG[side], w, d)
        if not self.fits(r):
            return None
        ob = make()
        place(ob, ox, oy, self.zf if z is None else z, ROT_AG[side] + rot_add)
        self.obs.append(ob)
        self.occ.append(r)
        return ob

    def against_any(self, make, sides, w, d, h, **kw):
        """Try every free span of the given sides (centre, then both ends) until the piece fits."""
        for side in sides:
            for a, b in self.free(side, h):
                if b - a < w + 0.1:
                    continue
                for al in ((a + b) / 2, a + w / 2 + 0.05, b - w / 2 - 0.05):
                    if self.against(make, side, al, w, d, **kw):
                        return side, al
        return None

    def corners(self, s=0.5, inset=0.35):
        out = []
        for x in (self.ix0 + inset, self.ix1 - inset):
            for y in (self.iy0 + inset, self.iy1 - inset):
                if self.fits((x - s / 2, y - s / 2, x + s / 2, y + s / 2)):
                    out.append((x, y))
        return out

    def plant(self, k=1, h=(0.9, 1.6)):
        R = self.R
        cs = self.corners()
        R.shuffle(cs)
        for x, y in cs[:k]:
            self.put(FU.plant(self.coll, self.nm("Plant"), R, R.uniform(*h), R.uniform(0.17, 0.25), R.randint(10, 18),
                              R.uniform(0.06, 0.12)), x, y, R.uniform(0, 360), 0.5, 0.5)

    def ceiling_light(self, x, y, kind="flush", watts=50.0):
        if kind == "flush":
            ob = FU.flush_light(self.coll, self.nm("Light"), watts)
        elif kind == "chandelier":
            ob = FU.chandelier(self.coll, self.nm("Chand"), 0.9)
            place(ob, x, y, self.ceil - 0.2)
            self.obs.append(ob)
            return
        else:
            ob = FU.pendant(self.coll, self.nm("Pend"), 1.0, 0.2, watts)
        place(ob, x, y, self.ceil)
        self.obs.append(ob)

    def art(self, side, along, w=0.8, h=0.65, z=1.6):
        ob = FU.art(self.coll, self.nm("Art"), w, h, self.R)
        x, y = self.pos(side, along, 0.0)
        place(ob, x, y, self.zf + z, ROT_AG[side])
        self.obs.append(ob)

    def wall_ok(self, side, a, b, h):
        return any(s <= a and b <= e for s, e in self.free(side, h))


# ------------------------------------------------------------------------------------- rooms
def living(c):
    R, S = c.R, c.S
    room = c.room
    focal, fc = None, None
    if room.fire is not None:
        c.obs.append(FU.fireplace(c.coll, c.nm("Fireplace"), c.ix0, room.fire, c.zf, c.ceil, (1.0, 0.95, 0.88)))
        c.occ.append((c.ix0, room.fire - 0.95, c.ix0 + 0.85, room.fire + 0.95))
        tvo = FU.tv(c.coll, c.nm("TV"), 1.3)
        place(tvo, c.ix0 + 0.31, room.fire, c.zf + 1.42, 90)
        c.obs.append(tvo)
        focal, fc = "W", room.fire
    else:
        best = None
        for side in ("W", "E", "N", "S"):
            for s0, s1 in c.free(side, 1.2)[:1]:
                score = (s1 - s0) + (1.5 if not c.has_window(side) else 0.0) - (1.0 if side == "S" else 0.0)
                if s1 - s0 >= 2.2 and c.depth(side) >= 3.2 and (best is None or score > best[0]):
                    best = (score, side, (s0 + s1) * 0.5, s1 - s0)
        if best:
            _, focal, fc, ln = best
            cw = min(2.0, ln - 0.4)
            c.against(lambda: FU.sideboard(c.coll, c.nm("Console"), R, cw, 0.45, 0.55, "WoodDark" if S != "modern" else "WoodClad", decor=False),
                      focal, fc, cw, 0.45)
            tvo = FU.tv(c.coll, c.nm("TV"), 1.4 if S != "modern" else 1.65)
            x, y = c.pos(focal, fc, 0.0)
            place(tvo, x, y, c.zf + 0.95, ROT_AG[focal])
            c.obs.append(tvo)
    if focal is None:
        c.plant(2)
        c.ceiling_light((c.ix0 + c.ix1) / 2, (c.iy0 + c.iy1) / 2)
        return
    dep = c.depth(focal)
    s0, s1 = c.span(focal)
    Ls = max(1.7, min(2.5, (s1 - s0) - 1.9))
    sd = min(3.5, dep - 0.55)
    fabric = R.choice(["Fabric", "Linen", "FabricDark"]) if S == "modern" else "Fabric"
    stint = R.choice([(0.95, 0.93, 0.88), (0.6, 0.65, 0.7), (0.85, 0.75, 0.6), (0.5, 0.55, 0.45)])
    placed = None
    for dd in (0.0, -0.3, -0.6):
        for da in (0.0, 0.4, -0.4, 0.8, -0.8):
            x, y = c.pos(focal, fc + da, sd + dd)
            if c.fits(c.rect(x, y, ROT_FACE[focal], Ls, 0.98)):
                placed = (x, y, sd + dd, fc + da)
                break
        if placed:
            break
    if not placed:
        c.plant(2)
        return
    x, y, sd, fa = placed
    c.put(FU.sofa(c.coll, c.nm("Sofa"), Ls, 0.98, fabric, stint), x, y, ROT_FACE[focal], Ls, 0.98)
    rot_al = 0 if focal in "SN" else 90
    ct = sd - 0.49 - 0.45 - 0.33
    mid = (sd - 0.49) * 0.5 + 0.15
    x, y = c.pos(focal, fa, mid)
    rug_d = max(1.6, sd - 0.35)
    rob = FU.rug(c.coll, c.nm("Rug"), Ls + 0.9, rug_d, R.choice([(0.75, 0.42, 0.28), (0.4, 0.42, 0.5), (0.8, 0.75, 0.65), (0.5, 0.3, 0.25)]))
    place(rob, x, y, c.zf, rot_al)
    c.obs.append(rob)
    x, y = c.pos(focal, fa, ct)
    c.try_put(lambda: FU.coffee_table(c.coll, c.nm("Coffee")), x, y, rot_al, 1.25, 0.65)
    mat = R.choice(["Leather", "Fabric", "Linen"])
    for sg in (-1, 1):
        al = fa + sg * (Ls / 2 + 0.5)
        x, y = c.pos(focal, al, ct + 0.1)
        if focal in "SN":
            rot = 90 if sg < 0 else -90
        else:
            rot = 180 if sg < 0 else 0
        c.try_put(lambda: FU.armchair(c.coll, c.nm("Arm"), mat), x, y, rot + R.uniform(-8, 8), 0.85, 0.85)
    x, y = c.pos(focal, fa + Ls / 2 + 0.35, sd + 0.15)
    c.try_put(lambda: FU.floor_lamp(c.coll, c.nm("FLamp")), x, y, 0, 0.4, 0.4)
    x, y = c.pos(focal, fa, mid)
    c.ceiling_light(x, y, "chandelier" if S in ("spanish", "monterey") else ("pendant" if S == "ranch" else "flush"), 70.0)
    # art behind the sofa if it stands near the opposite wall
    if dep - sd < 0.9 and c.wall_ok(OPP[focal], fa - 0.6, fa + 0.6, 2.6):
        c.art(OPP[focal], fa, 1.0, 0.7, 1.55)
    # bookcase on a side wall
    c.against_any(lambda: FU.bookcase(c.coll, c.nm("Books"), R),
                  [s for s in ("W", "E", "N", "S") if s not in (focal, OPP[focal])] + [OPP[focal]], 1.0, 0.36, 2.1)
    c.plant(2)


def kitchen(c, has_dining):
    R, S = c.R, c.S
    best = None
    for side in ("N", "W", "E", "S"):
        for a, b in c.free(side, 0.9)[:1]:
            score = (b - a) / 3 + (2.0 if c.has_window(side) else 0.0) + (0.5 if side == "N" else 0.0)
            if b - a >= 2.4 and (best is None or score > best[0]):
                best = (score, side, a, b)
    if not best:
        c.plant(1)
        return
    _, side, r0, r1 = best
    r1 = min(r1, r0 + 5.6)
    win = [(a, b) for sd, a, b, z0, z1, k in c.room.ops if sd == side and z0 > c.zf + 0.05 and a < r1 and b > r0]
    sink = (win[0][0] + win[0][1]) / 2 if win else r0 + (r1 - r0) * 0.4
    sink = min(max(sink, r0 + 0.5), r1 - 0.5)
    if sink - r0 > r1 - sink:
        fr, b0, b1 = (r0, r0 + 0.9), r0 + 0.92, r1
    else:
        fr, b0, b1 = (r1 - 0.9, r1), r0, r1 - 0.92
    ck = None
    for cand in sorted((b0 + 0.5, b1 - 0.5), key=lambda v: -abs(v - sink)):
        if abs(cand - sink) >= 0.95:
            ck = cand
            break
    cr = (r0 + r1) / 2
    sg = SIGN[side]
    loc = lambda w: (w - cr) * sg
    km = MB(c.nm("Kitchen"))
    lo, hi = sorted((loc(b0), loc(b1)))
    gap = tuple(sorted((loc(win[0][0] - 0.05), loc(win[0][1] + 0.05)))) if win else None
    door = R.choice(["Cabinet", "TrimWhite", "WoodMid"]) if S != "modern" else R.choice(["WoodClad", "BlackGloss", "TrimWhite"])
    if S == "spanish":
        door = R.choice(["Cabinet", "WoodMid"])
    FU.base_cabinets(km, lo, hi, 0.0, sink=loc(sink), cooktop=loc(ck) if ck else None, door_mat=door, splash_gap=gap)
    # uppers outside the window and the hood
    cuts = []
    if win:
        cuts.append((win[0][0] - 0.08, win[0][1] + 0.08))
    if ck:
        cuts.append((ck - 0.45, ck + 0.45))
    segs = [(b0, b1)]
    for a, b in cuts:
        out = []
        for s, e in segs:
            if b <= s or a >= e:
                out.append((s, e))
            else:
                if a > s:
                    out.append((s, a))
                if b < e:
                    out.append((b, e))
        segs = out
    for s, e in segs:
        if e - s >= 0.35:
            u0, u1 = sorted((loc(s), loc(e)))
            FU.upper_cabinets(km, u0, u1, 0.0, door_mat=door)
    f0, f1 = sorted((loc(fr[0]), loc(fr[1])))
    FU.fridge(km, f0, f1, 0.0)
    ko = km.build(c.coll, bevel=0.004)
    x, y = c.pos(side, cr, 0.0)
    place(ko, x, y, c.zf, ROT_AG[side])
    c.obs.append(ko)
    c.occ.append(c.zone(side, r0, r1, 0.75))
    perp = c.depth(side)
    ln = r1 - r0
    if perp >= 3.75 and ln >= 2.6:
        iw = min(2.4, ln - 0.8)
        dist = 0.62 + 1.1 + 0.475
        x, y = c.pos(side, cr, dist)
        if c.try_put(lambda: FU.island(c.coll, c.nm("Island"), iw), x, y, ROT_AG[side], iw, 0.95 + 0.5):
            n = max(2, int(iw / 0.65))
            for k in range(n):
                al = cr + (k - (n - 1) / 2) * 0.65
                x, y = c.pos(side, al, dist + 0.475 + 0.38)
                c.put(FU.stool(c.coll, c.nm("Stool")), x, y, R.uniform(0, 90))
            for k in (-1, 1):
                x, y = c.pos(side, cr + k * iw * 0.25, dist)
                pend = FU.pendant(c.coll, c.nm("PendK"), 0.95, 0.15, 35.0)
                place(pend, x, y, c.ceil)
                c.obs.append(pend)
        else:
            x, y = c.pos(side, cr, perp * 0.5)
            c.ceiling_light(x, y)
    elif not has_dining and perp >= 3.1:
        dist = 0.75 + (perp - 0.75) * 0.5
        x, y = c.pos(side, cr, dist)
        if table_set(c, x, y, 0 if side in "SN" else 90, 1.4, 0.85):
            c.ceiling_light(x, y, "pendant", 40.0)
        else:
            c.ceiling_light(x, y)
    else:
        x, y = c.pos(side, cr, perp * 0.5)
        c.ceiling_light(x, y)
    c.plant(1, (0.6, 1.0))


def table_set(c, x, y, rot, tw, td):
    R = c.R
    if not c.fits(c.rect(x, y, rot, tw + 1.0, td + 1.0)):
        return False
    c.put(FU.dining_table(c.coll, c.nm("Table"), tw, td), x, y, rot, tw + 1.0, td + 1.0)
    n = 3 if tw >= 2.0 else 2
    pts = []
    for k in range(n):
        lx = (k - (n - 1) / 2) * (tw / n)
        pts += [(lx, -(td / 2 + 0.22), 180), (lx, td / 2 + 0.22, 0)]
    if tw >= 1.7:
        pts += [(-(tw / 2 + 0.3), 0.0, 90), (tw / 2 + 0.3, 0.0, -90)]
    a = math.radians(rot)
    for lx, ly, lr in pts:
        wx = x + lx * math.cos(a) - ly * math.sin(a)
        wy = y + lx * math.sin(a) + ly * math.cos(a)
        c.put(FU.chair(c.coll, c.nm("Chair")), wx, wy, lr + rot + R.uniform(-6, 6))
    return True


def dining(c):
    R, S = c.R, c.S
    wx, wy = c.ix1 - c.ix0, c.iy1 - c.iy0
    rot = 0 if wx >= wy else 90
    Lg, Sh = max(wx, wy), min(wx, wy)
    tw = max(1.3, min(2.2, Lg - 1.9))
    td = 0.95 if Sh >= 2.9 else 0.85
    cx, cy = (c.ix0 + c.ix1) / 2, (c.iy0 + c.iy1) / 2
    ok = False
    for d in (0.0, 0.3, -0.3, 0.6, -0.6):
        x, y = (cx + d, cy) if rot == 0 else (cx, cy + d)
        if table_set(c, x, y, rot, tw, td):
            ok = True
            break
    if ok:
        if S in ("spanish", "monterey"):
            c.ceiling_light(x, y, "chandelier")
        else:
            for k in (-1, 1):
                px, py = (x + k * tw * 0.25, y) if rot == 0 else (x, y + k * tw * 0.25)
                pend = FU.pendant(c.coll, c.nm("PendD"), 1.05, 0.2)
                place(pend, px, py, c.ceil)
                c.obs.append(pend)
    for side in sorted(("N", "S", "W", "E"), key=lambda s: -max([b - a for a, b in c.free(s, 0.9)] + [0])):
        done = False
        for a, b in c.free(side, 0.9):
            if b - a >= 1.7:
                al = (a + b) / 2
                if c.against(lambda: FU.sideboard(c.coll, c.nm("Side"), R, 1.6, 0.45), side, al, 1.6, 0.48):
                    if c.wall_ok(side, al - 0.5, al + 0.5, 2.3):
                        c.art(side, al, 0.9, 0.7, 1.55)
                    done = True
                    break
        if done:
            break
    c.plant(1)


def bedroom(c, master=False):
    R = c.R
    md = min(c.ix1 - c.ix0, c.iy1 - c.iy0)
    if master and md >= 3.8:
        bw, bl = 1.9, 2.1
    elif md >= 3.2:
        bw, bl = 1.6, 2.1
    else:
        bw, bl = 1.4, 2.0
    order = sorted(("N", "S", "W", "E"), key=lambda s: -((2.0 if not c.has_window(s) else 0.0)
                                                         + (0.6 if s not in c.room.ext_sides(c.W, c.D) else 0.0)
                                                         + max([b - a for a, b in c.free(s, 1.05)] + [0]) / 5))
    placed = None
    for side in order:
        if c.depth(side) < bl + 0.75:
            continue
        for a, b in c.free(side, 1.05):
            need = bw + 0.15 + (1.2 if b - a >= bw + 1.3 else 0.0)
            if b - a < bw + 0.15:
                continue
            for al in ((a + b) / 2, a + need / 2, b - need / 2):
                x, y = c.pos(side, al, 0.02 + (bl + 0.08) / 2)
                r = c.rect(x, y, ROT_AG[side], bw + 0.12, bl + 0.08)
                if c.fits(r):
                    placed = (side, al, need > bw + 0.5)
                    break
            if placed:
                break
        if placed:
            break
    if placed:
        side, al, ns = placed
        x, y = c.pos(side, al, 0.02 + 0.08 + bl / 2)
        bo = FU.bed(c.coll, c.nm("Bed"), bw, bl)
        place(bo, x, y, c.zf, ROT_AG[side])
        c.obs.append(bo)
        c.occ.append(c.rect(*c.pos(side, al, 0.02 + (bl + 0.08) / 2), ROT_AG[side], bw + 0.12, bl + 0.08))
        if ns:
            for sg in (-1, 1):
                c.against(lambda: FU.nightstand(c.coll, c.nm("NS")), side, al + sg * (bw / 2 + 0.33), 0.5, 0.42)
        rx, ry = c.pos(side, al, 0.1 + bl * 0.62)
        rob = FU.rug(c.coll, c.nm("Rug"), bw + 1.1, bl * 0.75, R.choice([(0.7, 0.65, 0.55), (0.45, 0.5, 0.6), (0.8, 0.7, 0.6)]))
        place(rob, rx, ry, c.zf, ROT_AG[side])
        c.obs.append(rob)
        if c.wall_ok(side, al - 0.5, al + 0.5, 2.3):
            c.art(side, al, 1.0, 0.6, 1.62)
        others = [OPP[side]] + [s for s in ("N", "S", "W", "E") if s not in (side, OPP[side])]
        got = c.against_any(lambda: FU.dresser(c.coll, c.nm("Dresser"), 1.3), others, 1.3, 0.55, 0.95)
        if got and c.wall_ok(got[0], got[1] - 0.45, got[1] + 0.45, 2.3):
            c.art(got[0], got[1], 0.8, 0.6, 1.55)
        c.against_any(lambda: FU.bookcase(c.coll, c.nm("Books"), R, 0.8, 1.8, 0.32),
                      [s for s in others if not got or s != got[0]], 0.8, 0.32, 1.9)
    if (c.ix1 - c.ix0) * (c.iy1 - c.iy0) > 15.0:
        for x, y in c.corners(0.9, 0.5)[:1]:
            c.put(FU.armchair(c.coll, c.nm("Arm"), R.choice(["Fabric", "Linen", "Leather"])), x, y, R.uniform(0, 360), 0.9, 0.9)
    c.ceiling_light((c.ix0 + c.ix1) / 2, (c.iy0 + c.iy1) / 2, "flush", 85.0)
    c.plant(2)


def bath(c):
    R = c.R
    dside = next((sd for sd, a, b, z0, z1, k in c.room.ops if k == "door"), "S")
    order = [OPP[dside]] + [s for s in ("N", "S", "W", "E") if s not in (dside, OPP[dside])] + [dside]
    tub = None
    for side in order:
        for a, b in c.free(side, 0.7):
            if b - a >= 1.72:
                for al in (a + 0.86, b - 0.86):
                    if c.against(lambda: FU.bathtub(c.coll, c.nm("Tub")), side, al, 1.7, 0.75, rot_add=90):
                        tub = side
                        break
            if tub:
                break
        if tub:
            break
    van = None
    for side in [s for s in order if s != tub] + ([tub] if tub else []):
        for a, b in c.free(side, 2.0):
            if b - a >= 1.0:
                al = a + 0.55 if b - a < 1.9 else (a + b) / 2 - 0.4
                if c.against(lambda: FU.vanity(c.coll, c.nm("Vanity"), 0.9), side, al, 0.95, 0.53, origin=0.28):
                    van = (side, al)
                    break
        if van:
            break
    for side in ([van[0]] if van else []) + order:
        done = False
        for a, b in c.free(side, 0.85):
            for al in (a + 0.45, b - 0.45, (a + b) / 2):
                if b - a >= 0.85 and c.against(lambda: FU.toilet(c.coll, c.nm("WC")), side, al, 0.6, 0.66, origin=0.33):
                    done = True
                    break
            if done:
                break
        if done:
            break
    c.ceiling_light((c.ix0 + c.ix1) / 2, (c.iy0 + c.iy1) / 2, "flush", 40.0)
    c.plant(1, (0.5, 0.8))


def den(c):
    R = c.R
    ws = [s for s in ("S", "N", "W", "E") if c.has_window(s)]
    desk_side = None
    for side in ws + ["N", "W", "E", "S"]:
        win = [(a, b) for sd, a, b, z0, z1, k in c.room.ops if sd == side and z0 > c.zf + 0.05]
        al = (win[0][0] + win[0][1]) / 2 if win else sum(c.span(side)) / 2
        if c.against(lambda: FU.desk(c.coll, c.nm("Desk")), side, al, 1.4, 0.7):
            x, y = c.pos(side, al, 0.02 + 0.7 + 0.32)
            c.put(FU.office_chair(c.coll, c.nm("OChair")), x, y, ROT_FACE[side] + R.uniform(-20, 20), 0.6, 0.6)
            desk_side = side
            break
    c.against_any(lambda: FU.bookcase(c.coll, c.nm("Books"), R), [s for s in ("W", "E", "N", "S") if s != desk_side], 1.0, 0.36, 2.1)
    for x, y in c.corners(0.9, 0.55)[:1]:
        c.put(FU.armchair(c.coll, c.nm("Arm"), "Leather"), x, y, R.uniform(0, 360), 0.9, 0.9)
    x, y = (c.ix0 + c.ix1) / 2, (c.iy0 + c.iy1) / 2
    rob = FU.rug(c.coll, c.nm("Rug"), min(2.4, c.ix1 - c.ix0 - 0.8), min(1.8, c.iy1 - c.iy0 - 0.8), (0.5, 0.35, 0.3))
    place(rob, x, y, c.zf)
    c.obs.append(rob)
    c.ceiling_light(x, y, "flush", 45.0)
    c.plant(1)


def hall(c):
    P = c.P
    segs = [(c.iy0, c.iy1)]
    if P.stair and c.room.lvl == 0:
        st = P.stair
        segs = [(c.iy0, st["y0"] - 0.05), (st["ye"] + 0.05, c.iy1)]
        # pendant through the double-height foyer
        pend = FU.pendant(c.coll, c.nm("PendF"), 2.0, 0.28, 60.0)
        place(pend, (c.ix0 + c.ix1) / 2, (c.iy0 + st["y0"]) / 2, P.ceil_top)
        c.obs.append(pend)
    w = c.ix1 - c.ix0
    for a, b in segs:
        L = b - a
        if L < 1.0:
            continue
        x, y = (c.ix0 + c.ix1) / 2, (a + b) / 2
        rob = FU.rug(c.coll, c.nm("Runner"), max(0.6, w - 0.4), L - 0.5, (0.3, 0.32, 0.45))
        place(rob, x, y, c.zf)
        c.obs.append(rob)
        n = max(1, int(L / 3.0))
        for k in range(n):
            c.ceiling_light(x, a + L * (k + 0.5) / n, "flush", 30.0)


def furnish(coll, P, style, R, zf_of, ceil_of, W, D):
    obs = []
    P.ceil_top = ceil_of(P.levels - 1)
    for room in P.rooms:
        c = Ctx(coll, room, P, W, D, zf_of(room.lvl), ceil_of(room.lvl), R, style)
        k = room.kind
        if room.name in ("corridor", "lobby", "stair") or k in ("shop", "stock"):
            import shops
            shops.furnish_special(c)
        elif k == "living":
            living(c)
        elif k == "kitchen":
            kitchen(c, any(r.kind == "dining" and r.lvl == room.lvl for r in P.rooms))
        elif k == "dining":
            dining(c)
        elif k == "bed":
            bedroom(c, room.name == "master")
        elif k == "bath":
            bath(c)
        elif k == "den":
            den(c)
        elif k == "hall":
            hall(c)
        obs += c.obs
    return obs
