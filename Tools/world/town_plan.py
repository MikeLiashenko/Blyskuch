"""Organic town plans (no grids): street networks traced as streamlines of a blended direction field.

  python Tools/world/town_plan.py [town=substr]

Every town gets a direction field (tensor field) made of basis fields: radial-concentric around its
centres (spokes + rings), coast / river following (promenades, embankments), gently rotated local
"grain" areas and low-frequency noise. Main roads and streets are streamlines of both eigen-directions
with different separations, so streets branch off, curve with the shore, merge into each other and
form rings - like European towns grown over centuries. Lots are laid along every street (frontage),
Northfield's panel blocks stand inside its superblocks.

Writes RawAssets/World/town_plan.json and plan images Saved/AutoShots/plan_<town>.png (+ plan_overview.png).
Town positions come from layout.py (map.png); the street layouts are our own design.
"""
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import layout as L  # noqa: E402

OUT = os.path.join(ROOT, "RawAssets", "World")
SHOTS = os.path.join(ROOT, "Saved", "AutoShots")
T0 = time.time()
ARGS = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


def PM(x, y):
    """map.png px -> metres"""
    k = L.P(x, y)
    return (k[0] * 1000.0, k[1] * 1000.0)


# ------------------------------------------------------------------------------------ towns
# district styles: dsep = spacing of main roads / streets (m); lots = frontage rules
STYLES = {
    "sky":     dict(main=300, street=95, lot=(38, 60), depth=(34, 44), gap=(6, 14), setback=4.0),
    "modern":  dict(main=430, street=125, lot=(20, 26), depth=(20, 32), gap=(5, 12), setback=5.0),
    "euro_old": dict(main=230, street=72, lot=(18, 21), depth=(16, 22), gap=(0, 0.6), setback=0.0),
    "euro":    dict(main=380, street=110, lot=(19, 24), depth=(16, 26), gap=(4, 10), setback=4.0),
    "villa":   dict(main=460, street=140, lot=(17, 23), depth=(20, 24), gap=(9, 16), setback=6.0),
    "panel":   dict(main=520, street=0, lot=(80, 150), depth=(13, 13), gap=(30, 60), setback=24.0),
    # countryside villages: detached houses on big plots with gardens, wide gaps
    "village": dict(main=230, street=170, lot=(26, 36), depth=(32, 40), gap=(14, 34), setback=8.0),
}
ROADW = {"regional": 20.0, "main": 18.0, "street": 11.0}
# frontage x depth (m) of the hand-made public buildings (catalog bounds + margin)
SPECIAL_SIZE = dict(hospital=(98, 40), school=(186, 164), fire=(32, 38), police=(58, 40), gas=(40, 54), motel=(76, 35), diner=(37, 27), hero=(46, 52))

TOWNS = [
    dict(key="bliskuch", name="Блискуч", zones=[0, 1, 2, 3, 4, 5], pad=250.0,
         centre=PM(575, 530),
         # (kind, centre px, radius m, weight, angle deg for grain)
         basis=[("radial", (575, 530), 2600, 1.6, 0), ("radial", (548, 455), 1300, 0.6, 0),
                ("grain", (430, 500), 2600, 0.9, -28), ("grain", (640, 470), 1800, 0.8, 14),
                ("grain", (600, 625), 1800, 0.8, 34), ("radial", (460, 615), 900, 0.7, 0)],
         districts=[("sky", (575, 530), 700)], default="modern", fringe="villa",
         # compact districts; the land between them stays green (belts, hill parks)
         shrink=900.0,           # pull the outer edge in (m)
         # green wedges between districts: (polyline px, width m)
         belts=[([(517, 488), (511, 520), (504, 562)], 520),           # City Park down to the bay
                ([(385, 418), (378, 468), (370, 505)], 620),           # Beachfront | Old Town
                ([(468, 405), (482, 448), (474, 486)], 420),           # Old Town | Midtown
                ([(545, 590), (600, 590), (668, 572)], 460),           # BlyskCity | Southside (stadium)
                ([(600, 478), (632, 492), (672, 486)], 380),           # Midtown | East Side
                ([(500, 590), (505, 625), (515, 660)], 380)],          # Port | Southside
         pocket=0.8,
         sky=dict(centre=(575, 530), count=8, radius=520),
         parks=[("poly", [(495, 440), (540, 440), (540, 490), (495, 490)]),        # City Park
                ("circle", (632, 612), 220), ("river", "Эш-Крик", 190)],
         labels=[("БлискСити", (575, 530)), ("Мидтаун", (556, 448)), ("Олд-Таун", (430, 512)),
                 ("Бичфронт", (322, 455)), ("Портовый район", (458, 618)), ("Ист-Сайд", (650, 535)),
                 ("Саутсайд", (585, 628)), ("Сити-парк", (517, 465))]),
    dict(key="northfield", name="Нортфилд", zones=[6], pad=350.0, centre=PM(462, 195),
         basis=[("radial", (462, 195), 1500, 1.2, 0), ("grain", (462, 195), 4000, 0.9, 9)],
         districts=[("sky", (462, 195), 300)], default="panel", fringe="panel",
         sky=dict(centre=(462, 195), count=3, radius=300),
         parks=[("circle", (462, 195), 75)], labels=[("Площадь", (462, 195))]),
    dict(key="northshore", name="Норт-Шор", zones=[7, 8], pad=150.0, centre=PM(872, 480),
         basis=[("radial", (870, 482), 1100, 1.1, 0), ("grain", (870, 490), 4000, 0.5, 2)],
         districts=[("euro_old", (870, 482), 520)], default="euro", fringe="villa", parks=[]),
    dict(key="southbeach", name="Саут-Бич", zones=[9, 10], pad=150.0, centre=PM(860, 655),
         basis=[("radial", (858, 652), 1000, 1.1, 0), ("grain", (860, 655), 4000, 0.5, -4)],
         districts=[("euro_old", (858, 652), 480)], default="euro", fringe="villa", parks=[]),
    dict(key="riverton", name="Ривертон", zones=[11], pad=300.0, centre=PM(812, 825),
         basis=[("radial", (812, 825), 1400, 1.3, 0), ("grain", (812, 825), 3500, 0.5, 20)],
         districts=[("euro_old", (812, 825), 480)], default="euro", fringe="villa",
         parks=[("river", "Синяя река", 60)]),
    dict(key="southport", name="Саутпорт", zones=[12, 13], pad=250.0, centre=PM(755, 1045),
         basis=[("radial", (755, 1045), 1600, 1.3, 0), ("grain", (755, 1045), 3500, 0.5, -10)],
         districts=[("euro_old", (755, 1045), 560)], default="euro", fringe="villa", parks=[]),
    dict(key="bayview", name="Бэйвью", zones=[14], pad=200.0, centre=PM(350, 760),
         basis=[("radial", (350, 762), 1300, 1.0, 0), ("grain", (350, 760), 3500, 0.6, -40)],
         districts=[("euro_old", (350, 762), 380)], default="euro", fringe="villa", parks=[]),
] + [dict(key=k, name=n, zones=[z], pad=50.0, centre=PM(*c), village=True,
          basis=[("radial", c, 700, 0.8, 0), ("grain", c, 2500, 0.7, (sum(map(ord, k)) * 37) % 180)],
          districts=[], default="village", fringe="village", parks=[], pocket=0.0)
     for k, n, c, z in L.VILLAGES]


# ------------------------------------------------------------------------------------ world data
class World:
    def __init__(self):
        self.h = np.load(os.path.join(OUT, "terrain4k.npy"))
        self.res = self.h.shape[0]
        self.px = L.WORLD_KM * 1000 / self.res
        m = np.load(os.path.join(OUT, "masks4k.npz"))
        self.land = m["land"] & (self.h > 0.4)
        city = json.load(open(os.path.join(OUT, "city.json"), encoding="utf-8"))
        self.regional = [r for r in city["roads"] if r["name"]]

    def ij(self, x, y):
        return (np.asarray(y) + L.HALF * 1000) / self.px, (np.asarray(x) + L.HALF * 1000) / self.px


def poly_mask(polys_m, x0, y0, res, nx, ny, fill=255, lines=None):
    img = Image.new("L", (nx, ny), 0)
    d = ImageDraw.Draw(img)
    for p in polys_m:
        d.polygon([((x - x0) / res, (y - y0) / res) for x, y in p], fill=fill)
    for p, w in (lines or []):
        d.line([((x - x0) / res, (y - y0) / res) for x, y in p], fill=fill, width=max(1, int(w / res)))
    return np.asarray(img) > 0


def river_line(name):
    for n, pts, w, _d in L.RIVERS:
        if n == name:
            return [(x * 1000, y * 1000) for x, y in pts], w
    raise KeyError(name)


# ------------------------------------------------------------------------------------ the field
class Field:
    RES = 20.0

    def __init__(self, W, town, rng):
        self.town = town
        polys = [[PM(*p) for p in L.ZONES[i][1]] for i in town["zones"]]
        allp = np.concatenate([np.array(p) for p in polys])
        pad = town["pad"] + 400
        self.x0, self.y0 = allp[:, 0].min() - pad, allp[:, 1].min() - pad
        self.nx = int((allp[:, 0].max() + pad - self.x0) / self.RES) + 1
        self.ny = int((allp[:, 1].max() + pad - self.y0) / self.RES) + 1
        X = self.x0 + np.arange(self.nx) * self.RES
        Y = self.y0 + np.arange(self.ny) * self.RES
        XX, YY = np.meshgrid(X, Y)
        # terrain: height, land, slope
        i, j = W.ij(XX, YY)
        self.z = ndi.map_coordinates(W.h, [i, j], order=1, mode="nearest")
        land = ndi.map_coordinates(W.land.astype(np.float32), [i, j], order=1, mode="nearest") > 0.5
        gy, gx = np.gradient(ndi.gaussian_filter(self.z, 1.5), self.RES)
        slope = np.hypot(gx, gy)
        # rivers (as water + their own alignment)
        riv = np.zeros_like(land)
        for n, pts, w, _d in L.RIVERS:
            pm = [(x * 1000, y * 1000) for x, y in pts]
            riv |= poly_mask([], self.x0, self.y0, self.RES, self.nx, self.ny, lines=[(pm, w + 16)])
        land &= ~riv
        # town area: zones grown by pad, softly
        zone = poly_mask(polys, self.x0, self.y0, self.RES, self.nx, self.ny)
        dz = ndi.distance_transform_edt(~zone) * self.RES
        ph = rng.uniform(0, 6.3, 3)
        wob = 330 * (np.sin(XX / 700 + ph[0]) * np.sin(YY / 610 + ph[1]) + 0.5 * np.sin((XX + YY) / 380 + ph[2]))
        area = zone | (dz <= town["pad"] + np.maximum(wob, -town["pad"] * 0.8))
        self.belt = np.zeros_like(area)
        if town.get("shrink"):
            # distance to the zone edge on LAND only: the waterfront is never pulled back
            din = ndi.distance_transform_edt(~(~zone & land)) * self.RES
            keep = din > town["shrink"] + 0.7 * wob
            self.belt |= area & land & ~keep
            area &= keep
        for pts, wd in town.get("belts", []):
            bm = poly_mask([], self.x0, self.y0, self.RES, self.nx, self.ny, lines=[([PM(*q) for q in pts], wd)])
            self.belt |= bm & area & land
            area &= ~bm
        self.inside = area & land & (slope < 0.16)
        # steep ground inside the town stays green (hill parks between districts)
        self.hills = (area & land & ~self.inside) | self.belt
        self.dist_edge = ndi.distance_transform_edt(self.inside) * self.RES   # distance to town edge (m)
        # parks
        park = np.zeros_like(land)
        hard = np.zeros_like(land)
        for p in town.get("parks", []):
            if p[0] == "poly":
                hard |= poly_mask([[PM(*q) for q in p[1]]], self.x0, self.y0, self.RES, self.nx, self.ny)
            elif p[0] == "circle":
                c = PM(*p[1])
                hard |= np.hypot(XX - c[0], YY - c[1]) < p[2]
            elif p[0] == "river":
                pm, w = river_line(p[1])
                park |= poly_mask([], self.x0, self.y0, self.RES, self.nx, self.ny, lines=[(pm, w + 2 * p[2])])
        # pocket parks and squares: blobs of 70-220 m, ~pocket per km2, not in the skyscraper core
        area_km2 = self.inside.sum() * self.RES ** 2 / 1e6
        cand = np.argwhere(self.inside & ~park & ~hard)
        sk = town.get("sky")
        skc = PM(*sk["centre"]) if sk else None
        for k in range(int(area_km2 * town.get("pocket", 0.7))):
            if not len(cand):
                break
            i, j = cand[rng.integers(len(cand))]
            cx_, cy_ = self.x0 + j * self.RES, self.y0 + i * self.RES
            if skc and math.hypot(cx_ - skc[0], cy_ - skc[1]) < 450:
                continue
            r = rng.uniform(70, 220)
            ang = np.arctan2(YY - cy_, XX - cx_)
            rr = r * (1 + 0.25 * np.sin(3 * ang + rng.uniform(0, 6)) + 0.12 * np.sin(5 * ang + rng.uniform(0, 6)))
            hard |= np.hypot(XX - cx_, YY - cy_) < rr
        self.park = (park | hard) & self.inside
        self.hard = hard & self.inside      # squares / parks: even main roads go around
        # water distance (coast + rivers) for promenades
        wet = ~land
        dw = ndi.distance_transform_edt(~wet) * self.RES
        dws = ndi.gaussian_filter(dw, 3.0)
        wy, wx = np.gradient(dws)
        # --- tensor field: sum of w * (cos 2a, sin 2a)
        C = np.zeros_like(XX)
        S = np.zeros_like(XX)

        def add(a, w):
            nonlocal C, S
            C = C + w * np.cos(2 * a)
            S = S + w * np.sin(2 * a)

        for kind, cpx, rad, wt, ang in town["basis"]:
            c = PM(*cpx)
            dx, dy = XX - c[0], YY - c[1]
            r = np.hypot(dx, dy)
            w = wt * np.exp(-(r / rad) ** 2)
            if kind == "radial":
                add(np.arctan2(dy, dx), w * 0.6)          # softened: a full spider web looks planned
            else:
                add(np.full_like(XX, math.radians(ang)), w)
        # random neighbourhood grains: each patch of town grew on its own axis
        cand = np.argwhere(self.inside)
        area_km2 = self.inside.sum() * self.RES ** 2 / 1e6
        for k in range(int(4 + area_km2 * 2.5)):
            if not len(cand):
                break
            i, j = cand[rng.integers(len(cand))]
            cx_, cy_ = self.x0 + j * self.RES, self.y0 + i * self.RES
            r = np.hypot(XX - cx_, YY - cy_)
            add(np.full_like(XX, rng.uniform(0, math.pi)), rng.uniform(0.6, 1.3) * np.exp(-(r / rng.uniform(250, 650)) ** 2))
        add(np.arctan2(wy, wx), 2.2 * np.exp(-dw / 260.0))     # follow shores / river banks
        add(np.zeros_like(XX), 0.02)                            # never degenerate
        ph = rng.uniform(0, 6.3, 4)
        ph2 = rng.uniform(0, 6.3, 4)
        noise = (0.32 * np.sin(XX / 1150 + ph[0]) * np.sin(YY / 980 + ph[1]) + 0.16 * np.sin((XX - YY) / 640 + ph[2])
                 + 0.13 * np.sin(XX / 270 + ph2[0]) * np.sin(YY / 235 + ph2[1]) + 0.07 * np.sin((XX + 0.6 * YY) / 120 + ph2[2]))
        self.C, self.S, self.noise = C, S, noise
        # street spacing varies across town (denser and looser neighbourhoods)
        self.spacing = 1.0 + 0.22 * np.sin(XX / 520 + ph2[3]) * np.sin(YY / 470 + ph2[0]) + 0.12 * np.sin((XX - YY) / 300 + ph2[1])
        self.XX, self.YY = XX, YY
        # districts
        self.style = np.full(XX.shape, town["default"], object)
        fr = town.get("fringe")
        if fr:
            self.style[(self.dist_edge < 380) & self.inside] = fr
        for st, cpx, rad in town["districts"]:
            c = PM(*cpx)
            self.style[np.hypot(XX - c[0], YY - c[1]) < rad] = st

    def cell(self, x, y):
        j = int((x - self.x0) / self.RES)
        i = int((y - self.y0) / self.RES)
        if 0 <= i < self.ny and 0 <= j < self.nx:
            return i, j
        return None

    def ok(self, x, y, allow_park=False):
        c = self.cell(x, y)
        if c is None or not self.inside[c] or self.hard[c]:
            return False
        return allow_park or not self.park[c]

    def angle(self, x, y):
        fx, fy = (x - self.x0) / self.RES, (y - self.y0) / self.RES
        j, i = int(fx), int(fy)
        if not (0 <= i < self.ny - 1 and 0 <= j < self.nx - 1):
            return 0.0
        tx, ty = fx - j, fy - i

        def bl(A):
            return (A[i, j] * (1 - tx) * (1 - ty) + A[i, j + 1] * tx * (1 - ty) + A[i + 1, j] * (1 - tx) * ty + A[i + 1, j + 1] * tx * ty)
        return 0.5 * math.atan2(bl(self.S), bl(self.C)) + bl(self.noise)

    def dir(self, x, y, fam):
        a = self.angle(x, y) + (math.pi / 2 if fam else 0.0)
        return math.cos(a), math.sin(a)

    def style_at(self, x, y):
        c = self.cell(x, y)
        return self.style[c] if c else self.town["default"]


# ------------------------------------------------------------------------------------ streamlines
class Hash:
    def __init__(self, cs=60.0):
        self.cs = cs
        self.d = {}

    def add(self, x, y, lid, i=0):
        self.d.setdefault((int(x // self.cs), int(y // self.cs)), []).append((x, y, lid, i))

    def near(self, x, y, r, skip=-99):
        cs = self.cs
        best, bp = r * r, None
        for a in range(int((x - r) // cs), int((x + r) // cs) + 1):
            for b in range(int((y - r) // cs), int((y + r) // cs) + 1):
                for px, py, lid, i in self.d.get((a, b), ()):
                    if lid == skip:
                        continue
                    d2 = (px - x) ** 2 + (py - y) ** 2
                    if d2 < best:
                        best, bp = d2, (px, py, lid, i)
        return bp


class Planner:
    STEP = 18.0

    def __init__(self, F, rng):
        self.F, self.rng = F, rng
        self.lines = []           # dict(pts, cls, fam)
        self.H = [Hash(), Hash()]  # per family (same-family separation)
        self.A = Hash()            # all roads (for lots / snapping)

    def dsep(self, x, y, cls):
        st = STYLES[self.F.style_at(x, y)]
        d = st["main"] if cls == "main" else st["street"]
        c = self.F.cell(x, y)
        if c is not None:
            d *= self.F.spacing[c]
        # thinner towards the town edge
        if c is not None and self.F.dist_edge[c] < 300:
            d *= 1.0 + (300 - self.F.dist_edge[c]) / 300 * 0.5
        return d

    def add_line(self, pts, cls, fam):
        lid = len(self.lines)
        self.lines.append(dict(pts=pts, cls=cls, fam=fam))
        hs = (self.H[0], self.H[1]) if fam < 0 else (self.H[fam],)
        for i, (x, y) in enumerate(pts):
            for h in hs:
                h.add(x, y, lid, i)
            self.A.add(x, y, lid, i)
        return lid

    def trace(self, sx, sy, fam, cls, maxlen):
        F = self.F
        allow_park = cls == "main"
        halves = []
        stop_ok = True
        for sgn in (1, -1):
            dx, dy = F.dir(sx, sy, fam)
            vx, vy = dx * sgn, dy * sgn
            x, y = sx, sy
            pts = []
            length = 0.0
            while length < maxlen / 2:
                h = self.STEP
                ax, ay = F.dir(x, y, fam)
                if ax * vx + ay * vy < 0:
                    ax, ay = -ax, -ay
                mx, my = x + ax * h / 2, y + ay * h / 2
                bx, by = F.dir(mx, my, fam)
                if bx * vx + by * vy < 0:
                    bx, by = -bx, -by
                nx_, ny_ = x + bx * h, y + by * h
                if not F.ok(nx_, ny_, allow_park):
                    break
                ds = self.dsep(nx_, ny_, cls)
                if ds <= 0:            # no streets in this district (panel superblocks)
                    break
                q = self.H[fam].near(nx_, ny_, ds * 0.5)
                if q is not None:
                    # merge into the neighbour (a branch / Y-junction) when it lies ahead
                    if (q[0] - x) * bx + (q[1] - y) * by > 0:
                        pts.append((q[0], q[1]))
                    break
                pts.append((nx_, ny_))
                x, y, vx, vy = nx_, ny_, bx, by
                length += h
                # some streets just end (cul-de-sacs, lanes that stop at a yard)
                if cls == "street" and length > 140 and self.rng.random() < 0.006:
                    break
                # closed ring
                if length > 400 and halves == [] and math.hypot(x - sx, y - sy) < h * 1.2:
                    break
            halves.append(pts)
        line = halves[1][::-1] + [(sx, sy)] + halves[0]
        return line

    def length(self, pts):
        return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts[:-1], pts[1:]))

    def grow(self, cls, seeds, maxlen, minlen):
        from collections import deque
        q = deque(seeds)
        n = 0
        while q:
            sx, sy, fam = q.popleft()
            if not self.F.ok(sx, sy, cls == "main"):
                continue
            ds = self.dsep(sx, sy, cls)
            if ds <= 0 or self.H[fam].near(sx, sy, ds * 0.9) is not None:
                continue
            pts = self.trace(sx, sy, fam, cls, maxlen)
            if len(pts) < 3 or self.length(pts) < minlen:
                continue
            self.add_line(pts, cls, fam)
            n += 1
            # seeds: the other family on this line, the same family beside it
            acc = 0.0
            for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
                acc += math.hypot(bx - ax, by - ay)
                d = self.dsep(bx, by, cls)
                if d > 0 and acc >= d * self.rng.uniform(0.8, 1.25):
                    acc = 0.0
                    if self.rng.random() < 0.85:
                        q.append((bx, by, 1 - fam))
                    tx, ty = bx - ax, by - ay
                    tl = math.hypot(tx, ty) or 1
                    for s in (1, -1):
                        j = d * self.rng.uniform(0.9, 1.2)
                        q.append((bx - ty / tl * j * s, by + tx / tl * j * s, fam))
        return n


# ------------------------------------------------------------------------------------ lots
def lay_lots(P, F, rng, specials=()):
    """Frontage lots along every street; footprints must not hit roads, parks or each other."""
    R = 2.0
    nx, ny = int(F.nx * F.RES / R), int(F.ny * F.RES / R)
    occ = Image.new("L", (nx, ny), 0)
    d = ImageDraw.Draw(occ)

    def pp(x, y):
        return ((x - F.x0) / R, (y - F.y0) / R)
    for ln in P.lines:
        w = ROADW[ln["cls"]] + 3.0
        d.line([pp(*p) for p in ln["pts"]], fill=255, width=int(w / R))
    big = ndi.zoom(F.park | ~F.inside, F.RES / R, order=0)[:ny, :nx]
    occ_np = np.asarray(occ).copy()
    occ_np[:big.shape[0], :big.shape[1]] |= (big * 255).astype(np.uint8)
    lots = []

    def try_place(ln, s, side, w, dep, setback):
        pts = ln["_np"]
        cum = ln["_cum"]
        half = ROADW[ln["cls"]] / 2 + 2.5
        x, y = np.interp(s, cum, pts[:, 0]), np.interp(s, cum, pts[:, 1])
        s1 = min(s + w, cum[-1])
        x1, y1 = np.interp(s1, cum, pts[:, 0]), np.interp(s1, cum, pts[:, 1])
        tx, ty = x1 - x, y1 - y
        tl = math.hypot(tx, ty)
        if tl < w * 0.8:
            return None
        tx, ty = tx / tl, ty / tl
        nxv, nyv = -ty * side, tx * side
        off = half + setback
        q = [(x + nxv * off, y + nyv * off), (x1 + nxv * off, y1 + nyv * off),
             (x1 + nxv * (off + dep), y1 + nyv * (off + dep)), (x + nxv * (off + dep), y + nyv * (off + dep))]
        qp = [pp(*c) for c in q]
        bx0, by0 = int(min(c[0] for c in qp)) - 1, int(min(c[1] for c in qp)) - 1
        bx1, by1 = int(max(c[0] for c in qp)) + 2, int(max(c[1] for c in qp)) + 2
        if bx0 < 0 or by0 < 0 or bx1 >= nx or by1 >= ny:
            return None
        m = Image.new("L", (bx1 - bx0, by1 - by0), 0)
        ImageDraw.Draw(m).polygon([(c[0] - bx0, c[1] - by0) for c in qp], fill=255)
        mm = np.asarray(m) > 0
        if (occ_np[by0:by1, bx0:bx1][mm] > 0).any():
            return False
        occ_np[by0:by1, bx0:bx1][mm] = 200
        cx, cy = sum(c[0] for c in q) / 4, sum(c[1] for c in q) / 4
        return dict(x=cx, y=cy, w=tl, d=dep, yaw=math.degrees(math.atan2(-nyv, -nxv)), style=F.style_at(cx, cy), poly=q)

    for ln in P.lines:
        ln["_np"] = np.array(ln["pts"])
        ln["_cum"] = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(ln["_np"], axis=0).T))]) if len(ln["pts"]) > 1 else np.zeros(1)
    # public buildings first: along main roads, spread over the town
    mains = [ln for ln in P.lines if ln["cls"] in ("main", "regional") and ln.get("rtype") != "highway" and len(ln["pts"]) > 3]
    for kind, w, dep in specials:
        done = False
        if kind == "hero":
            # the hero's home: the free frontage closest to the village centre (the spot marked on the map)
            c = F.town["centre"]
            cand = []
            for ln in mains + [l_ for l_ in P.lines if l_["cls"] == "street" and len(l_["pts"]) > 3]:
                cum = ln["_cum"]
                for s_ in np.arange(10.0, max(11.0, cum[-1] - w - 10), 6.0):
                    px_, py_ = np.interp(s_ + w / 2, cum, ln["_np"][:, 0]), np.interp(s_ + w / 2, cum, ln["_np"][:, 1])
                    cand.append((math.hypot(px_ - c[0], py_ - c[1]), id(ln), s_, ln))
            cand.sort(key=lambda t: t[0])
            for _d, _i, s_, ln in cand:
                for side in (1, -1):
                    r = try_place(ln, s_, side, w, dep, 6.0)
                    if r:
                        r["kind"] = kind
                        lots.append(r)
                        done = True
                        break
                if done:
                    break
            continue
        for k in rng.permutation(len(mains)):
            ln = mains[k]
            cum = ln["_cum"]
            for s in rng.permutation(np.arange(10.0, max(11.0, cum[-1] - w - 10), 25.0)):
                px_, py_ = np.interp(s, cum, ln["_np"][:, 0]), np.interp(s, cum, ln["_np"][:, 1])
                if any(math.hypot(px_ - o["x"], py_ - o["y"]) < 500 for o in lots if o.get("kind") == kind):
                    continue
                r = try_place(ln, s, 1 if rng.random() < 0.5 else -1, w, dep, 6.0)
                if r:
                    r["kind"] = kind
                    lots.append(r)
                    done = True
                    break
            if done:
                break
    order = sorted(range(len(P.lines)), key=lambda k: {"main": 0, "regional": 1, "street": 2}[P.lines[k]["cls"]])
    for k in order:
        ln = P.lines[k]
        pts = np.array(ln["pts"])
        if len(pts) < 2:
            continue
        seg = np.hypot(*np.diff(pts, axis=0).T)
        cum = np.concatenate([[0], np.cumsum(seg)])
        half = ROADW[ln["cls"]] / 2 + 2.5
        for side in (1, -1):
            s = rng.uniform(0, 8)
            while s < cum[-1] - 6:
                x, y = np.interp(s, cum, pts[:, 0]), np.interp(s, cum, pts[:, 1])
                st = STYLES[F.style_at(x, y)]
                if not st["lot"][1]:
                    s += 25
                    continue
                w = rng.uniform(*st["lot"])
                dep = rng.uniform(*st["depth"])
                s1 = min(s + w, cum[-1])
                x1, y1 = np.interp(s1, cum, pts[:, 0]), np.interp(s1, cum, pts[:, 1])
                tx, ty = x1 - x, y1 - y
                tl = math.hypot(tx, ty)
                if tl < w * 0.8:          # tight bend
                    s += 6
                    continue
                tx, ty = tx / tl, ty / tl
                nxv, nyv = -ty * side, tx * side
                off = half + st["setback"]
                q = [(x + nxv * off, y + nyv * off), (x1 + nxv * off, y1 + nyv * off),
                     (x1 + nxv * (off + dep), y1 + nyv * (off + dep)), (x + nxv * (off + dep), y + nyv * (off + dep))]
                qp = [pp(*c) for c in q]
                bx0, by0 = int(min(c[0] for c in qp)) - 1, int(min(c[1] for c in qp)) - 1
                bx1, by1 = int(max(c[0] for c in qp)) + 2, int(max(c[1] for c in qp)) + 2
                if bx0 < 0 or by0 < 0 or bx1 >= nx or by1 >= ny:
                    s += w
                    continue
                m = Image.new("L", (bx1 - bx0, by1 - by0), 0)
                ImageDraw.Draw(m).polygon([(c[0] - bx0, c[1] - by0) for c in qp], fill=255)
                mm = np.asarray(m) > 0
                if (occ_np[by0:by1, bx0:bx1][mm] > 0).any():
                    s += 4
                    continue
                occ_np[by0:by1, bx0:bx1][mm] = 200
                cx, cy = sum(c[0] for c in q) / 4, sum(c[1] for c in q) / 4
                lots.append(dict(x=cx, y=cy, w=tl, d=dep, yaw=math.degrees(math.atan2(-nyv, -nxv)),
                                 style=F.style_at(cx, cy), poly=q))
                s += tl + rng.uniform(*st["gap"])
    return lots, occ_np


def panel_blocks(P, F, rng, occ_np):
    """Northfield microdistricts: panel slabs parallel to the nearest avenue, in layers from the avenues
    inwards, with wide green courtyards; some courtyards stay empty (schools, playgrounds)."""
    R = 2.0
    out = []
    cells = np.argwhere(F.inside & ~F.park & (F.style == "panel"))
    if not len(cells):
        return out
    xs = F.x0 + cells[:, 1] * F.RES
    ys = F.y0 + cells[:, 0] * F.RES
    info = []
    for x, y in zip(xs, ys):
        q = P.A.near(x, y, 400)
        if q is None:
            continue
        info.append((math.hypot(q[0] - x, q[1] - y), x, y, q))
    info.sort(key=lambda t: t[0] + rng.uniform(0, 12))
    for dist, x, y, q in info:
        if dist < 40:
            continue
        ln = P.lines[q[2]]["pts"]
        i = q[3]
        a_, b_ = ln[max(0, i - 2)], ln[min(len(ln) - 1, i + 2)]
        a = math.atan2(b_[1] - a_[1], b_[0] - a_[0])
        if rng.random() < 0.18:
            a += math.pi / 2            # a cross slab closes the courtyard
        r = rng.random()
        if r < 0.62:
            L_, W_ = float(rng.choice([96.0, 120.0, 144.0])), 13.0
        elif r < 0.85:
            L_, W_ = 26.0, 26.0          # 16-storey point block
        else:
            L_, W_ = 60.0, 13.0
        ca, sa = math.cos(a), math.sin(a)

        def rect(hu, hv):
            return [(x + ca * u - sa * v, y + sa * u + ca * v) for u, v in ((-hu, -hv), (hu, -hv), (hu, hv), (-hu, hv))]
        q4 = rect(L_ / 2, W_ / 2)
        qq = rect(L_ / 2 + 14, W_ / 2 + 26)       # courtyard clearance
        qp = [((c[0] - F.x0) / R, (c[1] - F.y0) / R) for c in qq]
        bx0, by0 = int(min(c[0] for c in qp)) - 1, int(min(c[1] for c in qp)) - 1
        bx1, by1 = int(max(c[0] for c in qp)) + 2, int(max(c[1] for c in qp)) + 2
        if bx0 < 0 or by0 < 0 or bx1 >= occ_np.shape[1] or by1 >= occ_np.shape[0]:
            continue
        m = Image.new("L", (bx1 - bx0, by1 - by0), 0)
        ImageDraw.Draw(m).polygon([(c[0] - bx0, c[1] - by0) for c in qp], fill=255)
        mm = np.asarray(m) > 0
        if (occ_np[by0:by1, bx0:bx1][mm] > 0).any():
            continue
        if rng.random() < 0.12:          # leave a school / playground courtyard
            occ_np[by0:by1, bx0:bx1][mm] = 90
            continue
        m2 = Image.new("L", (bx1 - bx0, by1 - by0), 0)
        ImageDraw.Draw(m2).polygon([((c[0] - F.x0) / R - bx0, (c[1] - F.y0) / R - by0) for c in q4], fill=255)
        occ_np[by0:by1, bx0:bx1][np.asarray(m2) > 0] = 150
        out.append(dict(x=x, y=y, w=L_, d=W_, yaw=math.degrees(a), style="panel", poly=q4,
                        floors=16 if W_ > 20 else int(rng.choice([9, 9, 12, 5]))))
    return out


# ------------------------------------------------------------------------------------ plan
def plan_town(W, town, seed):
    rng = np.random.default_rng(seed)
    F = Field(W, town, rng)
    P = Planner(F, rng)
    # regional roads that pass through the town are fixed trunks
    seeds_main = []
    for r in W.regional:
        pts = [(x, y) for x, y in zip(r["x"][::2], r["y"][::2]) if F.cell(x, y) and F.inside[F.cell(x, y)]]
        if len(pts) > 5:
            P.add_line(pts, "regional", -1)
            P.lines[-1]["rtype"], P.lines[-1]["width"] = r["type"], r["width"]
            for x, y in pts[::30]:
                seeds_main += [(x, y, 0), (x, y, 1)]
    c = town["centre"]
    # seeds: around the centre first (the plaza itself is not drivable), then anywhere in town
    ok = np.argwhere(F.inside & ~F.hard)
    xs, ys = F.x0 + ok[:, 1] * F.RES, F.y0 + ok[:, 0] * F.RES
    dc = np.hypot(xs - c[0], ys - c[1])
    near = np.argsort(dc)[:1]
    extra = [(xs[i], ys[i]) for i in near]
    pick = rng.choice(len(xs), size=min(80, len(xs)), replace=False)
    extra += [(xs[i], ys[i]) for i in pick[np.argsort(dc[pick])]]
    seeds_main = [(x, y, f) for x, y in extra[:1] for f in (0, 1)] + seeds_main + [(x, y, f) for x, y in extra[1:] for f in (0, 1)]
    n_main = P.grow("main", seeds_main, maxlen=7000, minlen=350)
    seeds = []
    for ln in P.lines:
        for x, y in ln["pts"][::6]:
            seeds += [(x, y, 0), (x, y, 1)]
    has_streets = any(STYLES[s]["street"] for s in set(F.style.ravel()))
    n_st = P.grow("street", seeds, maxlen=1400, minlen=70) if has_streets else 0
    # fill holes the growth did not reach: seed where the nearest road is far away
    for it in range(3):
        img = Image.new("L", (F.nx, F.ny), 0)
        dr = ImageDraw.Draw(img)
        for ln in P.lines:
            dr.line([((x - F.x0) / F.RES, (y - F.y0) / F.RES) for x, y in ln["pts"]], fill=255, width=1)
        dist = ndi.distance_transform_edt(np.asarray(img) == 0) * F.RES
        sp = np.vectorize(lambda st: STYLES[st]["street"] or STYLES[st]["main"] * 0.6)(F.style)
        holes = np.argwhere(F.inside & ~F.park & (dist > sp * 0.9))
        if not len(holes):
            break
        sel = holes[rng.permutation(len(holes))[:1500]]
        hs = [(F.x0 + j * F.RES, F.y0 + i * F.RES, f) for i, j in sel for f in (rng.integers(0, 2),)]
        cls = "street" if has_streets else "main"
        n_st += P.grow(cls, [(x, y, int(f)) for x, y, f in hs], maxlen=1400, minlen=70)
    log(f"{town['name']}: main {n_main}, streets {n_st}")
    big = town["key"] == "bliskuch"
    n = dict(hospital=2 if big else 1, school=3 if big else (2 if town["key"] == "northfield" else 1), fire=3 if big else 1,
             police=3 if big else 1, gas=4 if big else 2, motel=1, diner=3 if big else 1)
    if town.get("village"):
        # a village: a diner on the through road, the hero's home in Pine Cove
        n = dict(hero=1, diner=1) if town["key"] == "pinecove" else dict(diner=1)
    specials = []
    for kind, cnt in n.items():
        w, dep = SPECIAL_SIZE[kind]
        specials += [(kind, w, dep)] * cnt
    lots, occ = lay_lots(P, F, rng, specials)
    panels = panel_blocks(P, F, rng, occ)
    # skyscrapers: the biggest lots nearest the centre of the sky district
    sky = []
    sk = town.get("sky")
    if sk:
        c = PM(*sk["centre"])
        cand = sorted((lt for lt in lots + panels if math.hypot(lt["x"] - c[0], lt["y"] - c[1]) < sk["radius"] and lt["w"] > 24),
                      key=lambda lt: -lt["w"] * lt["d"])
        for lt in cand:
            if len(sky) >= sk["count"]:
                break
            if all(math.hypot(lt["x"] - s["x"], lt["y"] - s["y"]) > 130 for s in sky):
                sky.append(lt)
        for i, lt in enumerate(sky):
            lt["sky"] = True
            lt["floors"] = int([70, 56, 44, 34, 62, 26, 48, 40][i % 8])
    log(f"{town['name']}: lots {len(lots)}, panel blocks {len(panels)}, skyscrapers {len(sky)}")
    return F, P, lots + panels


# ------------------------------------------------------------------------------------ graph
def lot_kind(lt, rng):
    """plan lot -> catalog kind + floors (see Tools/city/city_lots.py KINDS)"""
    if lt.get("kind"):
        return lt["kind"], 1
    st = lt["style"]
    if lt.get("sky"):
        return "tower", lt["floors"]
    if st == "sky":
        return "office", int(rng.integers(8, 15))
    if st == "panel":
        return "midrise", int(lt.get("floors", 9))
    if st == "euro_old":
        return "deco", int(rng.integers(2, 5))
    if st == "villa":
        return "house", 1 + int(rng.random() < 0.4)
    if st == "village":
        return "house", 1 + int(rng.random() < 0.35)
    return "apartment", int(rng.integers(3, 7))


def _degrees(edges):
    deg = {}
    for i, e in enumerate(edges):
        c = list(e["g"].coords)
        for end, p in ((0, c[0]), (1, c[-1])):
            deg.setdefault((round(p[0], 1), round(p[1], 1)), []).append((i, end))
    return deg


def finalize(F, P, lots, town, rng):
    """Planar street graph (junctions, edges trimmed at junctions), block polygons, catalog lots."""
    from shapely import STRtree
    from shapely.geometry import LineString, Point
    from shapely.ops import polygonize, substring, unary_union
    hw_lines = [LineString(ln["pts"]) for ln in P.lines
                if ln["cls"] == "regional" and ln.get("rtype") == "highway" and len(ln["pts"]) > 1]
    hw_buf = unary_union([g.buffer(16.0) for g in hw_lines]) if hw_lines else None
    src, geoms = [], []
    for ln in P.lines:
        if len(ln["pts"]) < 2 or (ln["cls"] == "regional" and ln.get("rtype") == "highway"):
            continue
        g = LineString(ln["pts"])
        if ln["cls"] != "regional" and hw_buf is not None:
            g = g.difference(hw_buf)
        if g.is_empty:
            continue
        w = ln.get("width", ROADW["regional"]) if ln["cls"] == "regional" else ROADW[ln["cls"]]
        src.append((ln["cls"], w, g))
        geoms.append(g)
    noded = unary_union(geoms)
    pieces = list(noded.geoms) if hasattr(noded, "geoms") else [noded]
    tree = STRtree([g.buffer(0.5) for _c, _w, g in src])
    edges = []
    for g in pieces:
        if g.length < 0.5:
            continue
        mid = g.interpolate(0.5, normalized=True)
        hit = [int(i) for i in tree.query(mid) if tree.geometries[int(i)].contains(mid)]
        if not hit:
            continue
        cls, w, _ = src[max(hit, key=lambda i: src[i][1])]
        edges.append(dict(g=g, cls=cls, w=w))
    # drop short dead-end stubs (twice: removing one can create another)
    for _ in range(3):
        deg = _degrees(edges)
        drop = set()
        for i, e in enumerate(edges):
            if e["cls"] == "regional":
                continue
            c = list(e["g"].coords)
            k0, k1 = (round(c[0][0], 1), round(c[0][1], 1)), (round(c[-1][0], 1), round(c[-1][1], 1))
            if e["g"].length < 30 and (len(deg[k0]) == 1 or len(deg[k1]) == 1):
                drop.add(i)
        if not drop:
            break
        edges = [e for i, e in enumerate(edges) if i not in drop]
    deg = _degrees(edges)
    junctions = []
    trim = {}
    surf = unary_union([e["g"].buffer(e["w"] / 2, cap_style="flat") for e in edges])
    for k, members in deg.items():
        if len(members) < 3 and not (len(members) == 2 and edges[members[0][0]]["w"] != edges[members[1][0]]["w"]):
            continue
        r = max(edges[i]["w"] for i, _e in members) / 2 + 1.5
        near_e = [edges[i]["g"].buffer(edges[i]["w"] / 2, 16) for i, _e in members]
        patch = unary_union(near_e).intersection(Point(k).buffer(r + 0.3, 24)).buffer(0)
        polys = list(patch.geoms) if hasattr(patch, "geoms") else [patch]
        polys = [q for q in polys if q.geom_type == "Polygon" and q.area > 1]
        if not polys:
            continue
        pmain = max(polys, key=lambda q: q.area).simplify(0.05)
        junctions.append(dict(x=k[0], y=k[1], poly=[[round(c[0], 2), round(c[1], 2)] for c in pmain.exterior.coords]))
        for i, end in members:
            trim[(i, end)] = r
    out_edges = []
    for i, e in enumerate(edges):
        if e["cls"] == "regional":
            continue
        g = e["g"]
        a = trim.get((i, 0), 0.0)
        b = trim.get((i, 1), 0.0)
        if g.length - a - b < 2.0:
            continue
        c = list(substring(g, a, g.length - b).coords)
        if len(c) < 2:
            continue
        out_edges.append(dict(cls=e["cls"], width=e["w"], jn=[a > 0, b > 0],
                              pts=[[round(x, 2), round(y, 2)] for x, y in c]))
    # blocks: faces of the network (incl. highways) minus the road surfaces
    face_lines = unary_union([e["g"] for e in edges] + hw_lines)
    road_surf = unary_union([surf] + [g.buffer(15.0) for g in hw_lines])
    blocks = []
    for face in polygonize(face_lines):
        if face.area < 150 or face.area > 400000:
            continue
        c = face.representative_point()
        cell = F.cell(c.x, c.y)
        if cell is None or not (F.inside[cell] or F.park[cell]):
            continue
        b = face.difference(road_surf)
        for q in (list(b.geoms) if hasattr(b, "geoms") else [b]):
            if q.geom_type != "Polygon" or q.area < 120:
                continue
            q = q.simplify(0.3)
            if q.is_empty or q.geom_type != "Polygon":
                continue
            pc = q.representative_point()
            pcell = F.cell(pc.x, pc.y)
            blocks.append(dict(ext=[[round(x, 2), round(y, 2)] for x, y in q.exterior.coords],
                               holes=[[[round(x, 2), round(y, 2)] for x, y in h.coords] for h in q.interiors],
                               park=bool(pcell is not None and F.park[pcell])))
    out_lots = []
    for lt in lots:
        kind, floors = lot_kind(lt, rng)
        out_lots.append(dict(x=round(lt["x"], 2), y=round(lt["y"], 2), w=round(lt["w"], 2), d=round(lt["d"], 2),
                             yaw=round(lt["yaw"] % 360, 2), kind=kind, floors=int(floors), style=lt["style"],
                             seed=int(rng.integers(0, 1 << 30))))
    log(f"{town['name']}: graph edges {len(out_edges)}, junctions {len(junctions)}, blocks {len(blocks)}")
    return dict(edges=out_edges, junctions=junctions, blocks=blocks, lots=out_lots)


# ------------------------------------------------------------------------------------ drawing
COL = dict(sea=(152, 190, 214), land=(238, 233, 222), park=(178, 210, 160), road=(255, 255, 255),
           edge=(150, 146, 140), main=(255, 236, 170), regional=(250, 200, 110),
           sky=(52, 60, 78), modern=(150, 160, 176), euro_old=(196, 128, 104), euro=(214, 170, 140),
           villa=(205, 190, 165), panel=(160, 152, 140), village=(190, 205, 150))
FONT = "C:/Windows/Fonts/arialbd.ttf"


def draw_town(W, town, F, P, lots, path, mpp=3.0, label=True):
    x0, y0 = F.x0, F.y0
    w, h = int(F.nx * F.RES / mpp), int(F.ny * F.RES / mpp)
    # base: sea / land from the field grid
    base = np.zeros((F.ny, F.nx, 3), np.uint8)
    land = F.z > 0.4
    base[:] = COL["sea"]
    base[land] = COL["land"]
    base[F.park | F.hills] = COL["park"]
    img = Image.fromarray(base).resize((w, h), Image.BILINEAR)
    d = ImageDraw.Draw(img)

    def pp(x, y):
        return ((x - x0) / mpp, (y - y0) / mpp)
    order = {"street": 0, "main": 1, "regional": 2}
    for ln in sorted(P.lines, key=lambda l_: order[l_["cls"]]):
        wd = ROADW[ln["cls"]] / mpp
        d.line([pp(*p) for p in ln["pts"]], fill=COL["edge"], width=max(1, int(wd + 2)), joint="curve")
    for ln in sorted(P.lines, key=lambda l_: order[l_["cls"]]):
        wd = ROADW[ln["cls"]] / mpp
        col = COL["road"] if ln["cls"] == "street" else COL[ln["cls"]]
        d.line([pp(*p) for p in ln["pts"]], fill=col, width=max(1, int(wd)), joint="curve")
    for lt in lots:
        col = COL["sky"] if lt.get("sky") else COL["modern" if lt["style"] == "sky" else lt["style"]]
        d.polygon([pp(*c) for c in lt["poly"]], fill=col, outline=tuple(int(v * 0.7) for v in col))
    for lt in lots:
        if lt.get("sky"):
            cx, cy = pp(lt["x"], lt["y"])
            r = max(5, 9 * 3 / mpp)
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(240, 70, 50), width=3)
    if label:
        fnt = ImageFont.truetype(FONT, max(16, int(70 / mpp * 1.2)))
        big = ImageFont.truetype(FONT, max(26, int(140 / mpp * 1.2)))
        c = pp(*town["centre"])
        for txt, pxy in town.get("labels", []):
            q = pp(*PM(*pxy))
            d.text(q, txt, font=fnt, fill=(30, 30, 30), anchor="mm", stroke_width=3, stroke_fill=(255, 255, 255))
        d.text((24, 18), town["name"], font=big, fill=(20, 20, 20), stroke_width=4, stroke_fill=(255, 255, 255))
        # scale bar 500 m
        sb = 500 / mpp
        d.rectangle([24, h - 40, 24 + sb, h - 30], fill=(20, 20, 20))
        d.text((24 + sb + 10, h - 35), "500 м", font=fnt, fill=(20, 20, 20), anchor="lm")
        # legend
        lg = [("Небоскрёб", COL["sky"]), ("Модерн", COL["modern"]), ("Старый центр", COL["euro_old"]),
              ("Европейский модерн", COL["euro"]), ("Виллы / окраина", COL["villa"]), ("Панельные дома", COL["panel"]),
              ("Парк", COL["park"])]
        yy = 18 + int(140 / mpp * 1.2) + 20
        for txt, col in lg:
            d.rectangle([24, yy, 44, yy + 16], fill=col, outline=(60, 60, 60))
            d.text((52, yy + 8), txt, font=ImageFont.truetype(FONT, 16), fill=(30, 30, 30), anchor="lm",
                   stroke_width=2, stroke_fill=(255, 255, 255))
            yy += 24
    img.save(path)
    return img


def main():
    W = World()
    os.makedirs(SHOTS, exist_ok=True)
    only = ARGS.get("town", "")
    result = {"towns": []}
    for k, town in enumerate(TOWNS):
        if only and only not in town["key"]:
            continue
        F, P, lots = plan_town(W, town, 100 + k)
        draw_town(W, town, F, P, lots, os.path.join(SHOTS, f"plan_{town['key']}.png"),
                  mpp=4.0 if town["key"] == "bliskuch" else 2.5)
        g = finalize(F, P, lots, town, np.random.default_rng(500 + k))
        g.update(key=town["key"], name=town["name"])
        result["towns"].append(g)
    json.dump(result, open(os.path.join(OUT, "town_plan.json" if not only else f"town_plan_{only}.json"), "w"))
    log("done")


if __name__ == "__main__":
    main()
