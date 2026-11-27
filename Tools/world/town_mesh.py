"""Turns the organic town plans (town_plan.json) into world data: street polylines with heights,
sidewalk / curb / junction triangles (town_mesh.npz, built by blender_roads.py), block outlines and
building lots for city.json, the town ground surface for grading and the urban splat mask.

Used by gen_city.py (not run on its own).
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

import layout as L

SIDEWALK = 3.5          # m, ring along every block edge
KERB = 0.18             # sidewalk top above the road surface base (m)
ROAD_LIFT = 0.05        # street surface above the graded ground
PATCH_LIFT = 0.065      # junction patch: just above the streets / regional roads it covers
PATH_LIFT = 0.10        # yard paths / driveways above the lawn
MATS = ["MI_Sidewalk", "MI_Curb", "MI_Road_Patch", "MI_Shoulder"]

# town trees: species index order must match KindTree species in BlyskuchCity.cpp and SM_Tree_<species>_<n> variants
SPECIES = ["birch", "linden", "poplar", "maple", "spruce", "palmfan", "palmqueen"]
PANEL_EXCLUDE = ("tower", "hospital", "school", "fire", "police", "gas", "motel", "diner")
# block style -> (yard trees per m2, species weights)
YARD = {
    "panel": (1 / 130, {"birch": .38, "poplar": .2, "linden": .18, "maple": .14, "spruce": .1}),
    "modern": (1 / 260, {"maple": .38, "linden": .36, "birch": .14, "poplar": .07, "spruce": .05}),
    "sky": (1 / 450, {"maple": .45, "linden": .45, "birch": .1}),
    "euro": (1 / 220, {"linden": .4, "maple": .3, "birch": .1, "poplar": .1, "spruce": .1}),
    "euro_old": (1 / 600, {"linden": .6, "maple": .4}),
    "villa": (1 / 200, {"maple": .3, "linden": .22, "birch": .2, "spruce": .22, "poplar": .06}),
    "village": (1 / 140, {"spruce": .3, "maple": .25, "birch": .25, "linden": .2}),
    "park": (1 / 95, {"linden": .3, "maple": .3, "birch": .2, "spruce": .12, "poplar": .08}),
}
STREET = {"panel": {"poplar": .45, "birch": .3, "linden": .25}, "default": {"linden": .55, "maple": .45}}
PALM_TOWNS = {"southbeach"}      # Саут-Бич: palm-lined streets, palms in the yards


def _rect(cx, cy, ux, uy, hu, hv):
    """rectangle centred at (cx, cy), half-size hu along (ux, uy) and hv across it"""
    from shapely.geometry import Polygon
    vx, vy = -uy, ux
    return Polygon([(cx + ux * su * hu + vx * sv * hv, cy + uy * su * hu + vy * sv * hv)
                    for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def _pick(R, weights):
    k = list(weights)
    p = np.array([weights[s] for s in k], np.float64)
    return SPECIES.index(k[R.choice(len(k), p=p / p.sum())])


def greenery(town, S, T):
    """yard paths / driveways / park paths (into T) and tree records (x, y, z, scale, yaw, species) for one town"""
    import shapely
    from shapely.geometry import LineString, Point, Polygon
    from shapely.geometry.polygon import orient
    from shapely.ops import nearest_points, unary_union
    R = np.random.default_rng(sum(map(ord, town["key"])) * 7919)
    palms = town["key"] in PALM_TOWNS
    # blocks and the lots standing in them
    polys, park = [], []
    for b in town["blocks"]:
        p = Polygon(b["ext"], b["holes"]).buffer(0)
        if p.is_empty or p.geom_type != "Polygon":
            continue
        polys.append(p)
        park.append(b["park"])
    if not polys:
        return []
    tree_idx = shapely.STRtree(polys)
    lots = town["lots"]
    lx = np.array([l["x"] for l in lots]) if lots else np.zeros(0)
    ly = np.array([l["y"] for l in lots]) if lots else np.zeros(0)
    owner = np.full(len(lots), -1)
    if lots:
        pi, bi = tree_idx.query(shapely.points(lx, ly), predicate="within")
        owner[pi] = bi
    by_block = [[] for _ in polys]
    for i, b in enumerate(owner):
        if b >= 0:
            by_block[b].append(i)
    styles = [l.get("style", "modern") for l in lots]
    town_style = max(set(styles), key=styles.count) if styles else "modern"
    out = []
    for bi, poly in enumerate(polys):
        inner = poly.buffer(-SIDEWALK, join_style="mitre", mitre_limit=2.0)
        if inner.is_empty:
            continue
        idx = by_block[bi]
        if park[bi]:
            style = "park"
        elif idx:
            st = [styles[i] for i in idx]
            style = max(set(st), key=st.count)
        else:
            style = town_style
        # building footprints (hard) and yard paths
        hard, pav, drv = [], [], []
        for i in idx:
            l = lots[i]
            a = math.radians(l["yaw"])
            ux, uy = math.cos(a), math.sin(a)
            if l.get("style") == "panel" and l["kind"] not in PANEL_EXCLUDE:
                # slab: runs along the plan yaw; point tower: square. Pavers round it, a driveway on the street side.
                point = l["w"] < 40.0 and l["d"] > 20.0
                hl, hd = (11.2, 11.2) if point else ((l["w"] + 2.0) / 2, 6.3)
                ph, dh = (14.0, 19.0) if point else (11.0, 16.5)
                hard.append(_rect(l["x"], l["y"], ux, uy, hl + 0.3, hd + 0.3))
                pav.append(_rect(l["x"], l["y"], ux, uy, hl + (3.0 if point else 3.5), ph))
                nx, ny = -uy, ux
                ext = poly.exterior
                sg = 1.0 if ext.distance(Point(l["x"] + nx * 14, l["y"] + ny * 14)) <= ext.distance(Point(l["x"] - nx * 14, l["y"] - ny * 14)) else -1.0
                cv = sg * (ph + dh) / 2
                dl = hl + (4.0 if point else 6.0)
                drv.append(_rect(l["x"] + nx * cv, l["y"] + ny * cv, ux, uy, dl, (dh - ph) / 2))
                for e in ((-1.0, 1.0) if not point else (0.0,)):
                    p0 = Point(l["x"] + nx * cv + ux * e * (dl - 2.75), l["y"] + ny * cv + uy * e * (dl - 2.75))
                    # straight lane to the nearest street: along the slab or across it, whichever reaches it first
                    best = None
                    for dx_, dy_ in ((ux * (e or 1.0), uy * (e or 1.0)), (nx * sg, ny * sg), (-ux, -uy) if not e else (0.0, 0.0)):
                        if dx_ == 0.0 and dy_ == 0.0:
                            continue
                        ray = LineString([p0, (p0.x + dx_ * 50.0, p0.y + dy_ * 50.0)])
                        hit = ray.intersection(inner.boundary)
                        if hit.is_empty:
                            continue
                        dd = p0.distance(hit)
                        if dd > 1.0 and (best is None or dd < best[0]):
                            q = nearest_points(p0, hit)[1]
                            best = (dd, (q.x + dx_ * 0.5, q.y + dy_ * 0.5))
                    if best:
                        drv.append(LineString([p0, best[1]]).buffer(2.75, cap_style="flat"))
            elif l["kind"] == "house":
                # the house stands at the street side (+Fwd), the back garden stays free for trees
                f = 0.62 * l["d"]
                hard.append(_rect(l["x"] + ux * (l["d"] / 2 - f / 2), l["y"] + uy * (l["d"] / 2 - f / 2), ux, uy, f / 2, l["w"] / 2))
            else:
                hard.append(_rect(l["x"], l["y"], ux, uy, l["d"] / 2, l["w"] / 2))
        hardu = unary_union(hard) if hard else Polygon()
        paths = []
        if drv or pav:
            du_ = unary_union(drv).intersection(inner).difference(hardu) if drv else Polygon()
            pu = unary_union(pav).intersection(inner).difference(hardu).difference(du_) if pav else Polygon()
            for g, mat, lift in ((du_, "MI_Road_Patch", PATH_LIFT - 0.01), (pu, "MI_Sidewalk", PATH_LIFT)):
                for q in (getattr(g, "geoms", None) or [g]):
                    if q.geom_type == "Polygon" and q.area > 4.0:
                        T.flat(q.simplify(0.05), S, lift, mat)
            paths += [du_, pu]
        if style == "park" and inner.area > 2500.0:
            # gravel walks: curved paths between random points of the park edge, a small round plaza
            ring = inner.exterior if inner.geom_type == "Polygon" else max(inner.geoms, key=lambda g: g.area).exterior
            per = ring.length
            cen = inner.centroid
            rad = math.sqrt(inner.area)
            walks = []
            for k in range(2 + int(inner.area > 12000.0) + int(inner.area > 40000.0)):
                t0 = R.uniform(0, per)
                a_ = ring.interpolate(t0)
                b_ = ring.interpolate((t0 + per * R.uniform(0.3, 0.7)) % per)
                c_ = (cen.x + R.uniform(-0.25, 0.25) * rad, cen.y + R.uniform(-0.25, 0.25) * rad)
                tt = np.linspace(0, 1, 28)[:, None]
                pts = (1 - tt) ** 2 * np.array([a_.x, a_.y]) + 2 * (1 - tt) * tt * np.array(c_) + tt ** 2 * np.array([b_.x, b_.y])
                walks.append(LineString(pts).buffer(1.4, cap_style="flat", quad_segs=3))
            if inner.area > 8000.0:
                walks.append(cen.buffer(7.0, quad_segs=6))
            wu = unary_union(walks).intersection(inner)
            for q in (getattr(wu, "geoms", None) or [wu]):
                if q.geom_type == "Polygon" and q.area > 4.0:
                    T.flat(q.simplify(0.05), S, PATH_LIFT, "MI_Shoulder")
            paths.append(wu)
        no_tree = unary_union([hardu.buffer(2.5)] + [p.buffer(1.3) for p in paths if not p.is_empty])
        # yard / park trees: jittered grid, density from the block style, clumps and clearings from noise
        dens, wts = YARD.get(style, YARD["modern"])
        if palms and style != "park":
            wts = dict(wts, palmfan=0.35, palmqueen=0.35)
        free = inner.difference(no_tree)
        if not free.is_empty and free.area > 30.0:
            cell = 1.0 / math.sqrt(dens)
            x0, y0, x1, y1 = free.bounds
            gx, gy = np.meshgrid(np.arange(x0, x1, cell), np.arange(y0, y1, cell))
            xs = gx.ravel() + R.uniform(-0.35, 0.35, gx.size) * cell
            ys = gy.ravel() + R.uniform(-0.35, 0.35, gy.size) * cell
            nz = 0.5 + 0.3 * np.sin(xs / 37.0 + 1.3) * np.sin(ys / 29.0) + 0.2 * np.sin((xs + ys) / 17.0)
            keep = (R.uniform(0, 1, xs.size) < np.clip(nz * 1.5 - 0.15, 0.0, 1.0)) & shapely.contains_xy(free, xs, ys)
            for x, y in zip(xs[keep], ys[keep]):
                out.append((x, y, R.uniform(0.8, 1.15), _pick(R, wts)))
        # street trees: 1.3 m in from the kerb, every 9-13 m, clear of junction corners and buildings
        if style in ("euro_old", "sky") and not palms:
            continue
        swts = {"palmfan": .7, "palmqueen": .3} if palms else STREET.get(style, STREET["default"])
        pe = orient(poly, 1.0)
        line = pe.exterior
        cs = np.array(line.coords)
        corners = []
        for k in range(len(cs) - 1):
            a0, a1, a2 = cs[k - 1] if k else cs[-2], cs[k], cs[k + 1]
            d0, d1 = a1 - a0, a2 - a1
            n0, n1 = np.hypot(*d0), np.hypot(*d1)
            if n0 > 1e-6 and n1 > 1e-6 and np.dot(d0, d1) / (n0 * n1) < math.cos(math.radians(30)):
                corners.append(a1)
        corners = np.array(corners).reshape(-1, 2)
        sline = poly.buffer(-1.3, join_style="mitre", mitre_limit=2.0)
        if sline.is_empty or sline.geom_type != "Polygon":
            continue
        sline = sline.exterior
        t = R.uniform(2.0, 8.0)
        pts = []
        while t < sline.length:
            p = sline.interpolate(t)
            pts.append((p.x, p.y))
            t += R.uniform(9.0, 13.0)
        if not pts:
            continue
        pts = np.array(pts)
        ok = np.ones(len(pts), bool)
        if len(corners):
            dc = np.min(np.hypot(pts[:, None, 0] - corners[None, :, 0], pts[:, None, 1] - corners[None, :, 1]), axis=1)
            ok &= dc > 10.0
        if not hardu.is_empty:
            ok &= shapely.distance(hardu, shapely.points(pts[:, 0], pts[:, 1])) > 3.2
        for x, y in pts[ok]:
            out.append((x, y, R.uniform(0.72, 0.9), _pick(R, swts)))
    if not out:
        return []
    a = np.array(out, np.float64)
    z = S.at(a[:, 0], a[:, 1])
    yaw = np.random.default_rng(len(a)).uniform(0, 360, len(a))
    return [(a[i, 0], a[i, 1], z[i], a[i, 2], yaw[i], a[i, 3]) for i in range(len(a))]


class Surface:
    """Town ground height: smoothed terrain, pinned to the regional roads where they run."""

    def __init__(self, h8, px8, reg_t, reg_w):
        g = ndi.gaussian_filter(np.maximum(h8, 0.8), 5.0)
        z = np.where(reg_w > 0.55, reg_t, g)
        self.z = ndi.gaussian_filter(z, 1.2).astype(np.float32)
        self.px = px8
        self.res = h8.shape[0]

    def at(self, x, y):
        x = np.asarray(x, np.float64)
        y = np.asarray(y, np.float64)
        i = (y + L.HALF * 1000) / self.px - 0.5
        j = (x + L.HALF * 1000) / self.px - 0.5
        return ndi.map_coordinates(self.z, [np.atleast_1d(i), np.atleast_1d(j)], order=1, mode="nearest")


class Tris:
    def __init__(self):
        self.t, self.n, self.m = [], [], []

    def add(self, tri, nrm, mat):
        self.t.append(tri)
        self.n.append(nrm)
        self.m.append(MATS.index(mat))

    def flat(self, poly, S, lift, mat):
        """triangulated polygon (shapely), each vertex on the surface + lift, facing up."""
        import shapely
        if poly.is_empty:
            return
        tris = shapely.constrained_delaunay_triangles(poly)
        for t in getattr(tris, "geoms", []):
            c = np.array(t.exterior.coords)[:3]
            z = S.at(c[:, 0], c[:, 1]) + lift
            self.add(np.c_[c, z], (0.0, 0.0, 1.0), mat)

    def wall(self, ring, S, top, bottom, mat, outward_sign):
        """vertical faces along a closed ring from surface+top down to surface+bottom.
        outward_sign: +1 = normal to the right of the ring direction."""
        c = np.array(ring)
        z = S.at(c[:, 0], c[:, 1])
        for k in range(len(c) - 1):
            a, b = c[k], c[k + 1]
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy)
            if ln < 0.05:
                continue
            nrm = (dy / ln * outward_sign, -dx / ln * outward_sign, 0.0)
            A = (a[0], a[1], z[k] + top)
            B = (b[0], b[1], z[k + 1] + top)
            C = (b[0], b[1], z[k + 1] + bottom)
            D = (a[0], a[1], z[k] + bottom)
            self.add((A, B, C), nrm, mat)
            self.add((A, C, D), nrm, mat)

    def save(self, path):
        np.savez_compressed(path, tris=np.array(self.t, np.float32).reshape(-1, 3, 3),
                            nrm=np.array(self.n, np.float32).reshape(-1, 3), mat=np.array(self.m, np.int8),
                            mats=np.array(MATS))


def build(plan, S, out_dir, res4=4096):
    """-> roads (city.json format), blocks, lots, (target height, weight) on the 8 m grid, urban mask 4k"""
    from shapely.geometry import Polygon
    from shapely.geometry.polygon import orient
    T = Tris()
    roads, blocks, lots, trees = [], [], [], []
    px8 = S.px
    res8 = S.res
    tmask = Image.new("L", (res8, res8), 0)
    dm = ImageDraw.Draw(tmask)
    umask = Image.new("L", (res4, res4), 0)
    du = ImageDraw.Draw(umask)
    px4 = L.WORLD_KM * 1000 / res4

    def p8(x, y):
        return ((x + L.HALF * 1000) / px8, (y + L.HALF * 1000) / px8)

    def p4(x, y):
        return ((x + L.HALF * 1000) / px4, (y + L.HALF * 1000) / px4)

    for town in plan["towns"]:
        name = town["name"]
        for e in town["edges"]:
            P = np.array(e["pts"], np.float64)
            # resample to <= 8 m so the street follows the surface
            seg = np.hypot(*np.diff(P, axis=0).T)
            cum = np.concatenate([[0], np.cumsum(seg)])
            n = max(2, int(cum[-1] / 8.0) + 1)
            s = np.linspace(0, cum[-1], n)
            x, y = np.interp(s, cum, P[:, 0]), np.interp(s, cum, P[:, 1])
            z = S.at(x, y) + ROAD_LIFT
            main = e["cls"] == "main"
            roads.append({"name": "", "type": "arterial" if main else "street", "width": e["width"], "lanes": 4 if main else 2,
                          "sidewalk": 0.0, "x": x, "y": y, "z": z, "bridge": np.zeros(n, bool), "tunnel": np.zeros(n, bool),
                          "town": True, "jn": e["jn"]})
            dm.line([p8(a, b) for a, b in zip(x, y)], fill=255, width=max(2, int((e["width"] + 8) / px8)))
            du.line([p4(a, b) for a, b in zip(x, y)], fill=255, width=max(1, int(e["width"] / px4)))
        for j in town["junctions"]:
            poly = Polygon(j["poly"]).buffer(0)
            if poly.geom_type == "Polygon":
                T.flat(poly, S, PATCH_LIFT, "MI_Road_Patch")
            dm.polygon([p8(*c) for c in j["poly"]], fill=255)
        for b in town["blocks"]:
            poly = Polygon(b["ext"], b["holes"]).buffer(0)
            if poly.is_empty or poly.geom_type != "Polygon":
                continue
            poly = orient(poly, 1.0)
            inner = poly.buffer(-SIDEWALK, join_style="mitre", mitre_limit=2.0)
            ring = poly.difference(inner)
            for q in (getattr(ring, "geoms", None) or [ring]):
                if q.geom_type == "Polygon":
                    T.flat(q, S, ROAD_LIFT + KERB, "MI_Sidewalk")
            # kerb faces: outer edge (to the street, normal to the right of a CCW ring) and holes
            T.wall(poly.exterior.coords, S, ROAD_LIFT + KERB, ROAD_LIFT - 0.3, "MI_Curb", +1)
            for h in poly.interiors:
                T.wall(h.coords, S, ROAD_LIFT + KERB, ROAD_LIFT - 0.3, "MI_Curb", +1)
            # inner edge of the sidewalk ring, facing into the block
            for q in (getattr(inner, "geoms", None) or [inner]):
                if q.geom_type != "Polygon" or q.is_empty:
                    continue
                q = orient(q, 1.0)
                T.wall(q.exterior.coords, S, ROAD_LIFT + KERB, -0.3, "MI_Curb", -1)
            c = poly.representative_point()
            blocks.append({"poly": [[round(v[0], 2), round(v[1], 2)] for v in poly.exterior.coords][:-1], "z": float(S.at(c.x, c.y)[0]),
                           "kind": "park" if b["park"] else "town", "ring": SIDEWALK, "yaw": 0.0, "park": b["park"],
                           "town": name, "mesh": "npz"})
            dm.polygon([p8(*v) for v in b["ext"]], fill=255)
            du.polygon([p4(*v) for v in b["ext"]], fill=255)      # lawn: yards and parks alike
        for lt in town["lots"]:
            z = float(S.at(lt["x"], lt["y"])[0])
            lots.append(dict(lt, z=round(z + 0.02, 2)))
        trees.extend(greenery(town, S, T))
    T.save(os.path.join(out_dir, "town_mesh.npz"))
    tr = np.array(trees, np.float32).reshape(-1, 6)
    np.save(os.path.join(out_dir, "trees.npy"), tr)
    print("town trees", len(tr), "species", np.bincount(tr[:, 5].astype(int), minlength=len(SPECIES)).tolist(), flush=True)
    # grading: the whole built-up area follows the town surface
    m = np.asarray(tmask, np.float32) / 255
    m = ndi.binary_dilation(m > 0, iterations=3).astype(np.float32)
    w = np.clip(ndi.gaussian_filter(m, 2.0) * 1.6, 0, 1)
    urban = ndi.gaussian_filter(np.asarray(umask, np.float32) / 255, 1.0)
    return roads, blocks, lots, (S.z, w), urban, len(T.t)
