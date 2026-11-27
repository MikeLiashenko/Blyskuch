"""Mesh building kit for the hand-made city (Blender, metres, Z up).

MB collects faces with material slots, per-face colour (for per-piece tint variation) and a smooth flag.
build() turns it into a Blender object with world-metre box UVs (1 UV unit = 1 m) and a "Col" colour
attribute. Everything is real geometry so it reads well up close (Nanite in UE).
"""
import math
import random

import bpy
from mathutils import Matrix, Vector


# export_ue.py sets this to True: exterior door leaves are not built into the building mesh but recorded on the
# builder (MB.doors -> object property "doors"); the game hangs a swinging door leaf in each opening
DOOR_REC = False


def record_door(mb, F, t0, t1, z0, z1, ng, leaf):
    """an exterior door leaf spanning t0..t1, z0..z1 in the plane n = ng of frame F (hinge at t0, +n = inside).
    leaf: how to rebuild the leaf on its own (export_ue.door_leaf)"""
    mb.doors.append(dict(p0=list(F(t0, ng, z0)), p1=list(F(t1, ng, z0)), pn=list(F(t0, ng + 1.0, z0)),
                         t0=t0, z0=z0, ng=ng, leaf=leaf))


class MB:
    def __init__(self, name):
        self.name = name
        self.doors = []
        self.v = []
        self.f = []
        self.fm = []
        self.fc = []
        self.fs = []
        self.mats = []
        self.col = (1.0, 1.0, 1.0, 1.0)

    # ------------------------------------------------------------------ basics
    def mi(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def _vid(self, p):
        self.v.append((float(p[0]), float(p[1]), float(p[2])))
        return len(self.v) - 1

    def face_ids(self, ids, mat, smooth=False):
        self.f.append(tuple(ids))
        self.fm.append(self.mi(mat))
        self.fc.append(self.col)
        self.fs.append(smooth)

    def face(self, pts, mat, smooth=False):
        self.face_ids([self._vid(p) for p in pts], mat, smooth)

    def tint(self, col):
        self.col = (col[0], col[1], col[2], 1.0)

    # ------------------------------------------------------------------ primitives
    def box(self, x0, y0, z0, x1, y1, z1, mat, mats=None, skip=""):
        """Axis box. mats: optional dict side->material with sides x- x+ y- y+ z- z+. skip: sides to omit."""
        if x1 - x0 < 1e-4 or y1 - y0 < 1e-4 or z1 - z0 < 1e-4:
            return
        c = [self._vid(p) for p in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                                     (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))]
        sides = {"z-": (0, 3, 2, 1), "z+": (4, 5, 6, 7), "y-": (0, 1, 5, 4), "y+": (2, 3, 7, 6),
                 "x-": (3, 0, 4, 7), "x+": (1, 2, 6, 5)}
        for k, q in sides.items():
            if k in skip.split():
                continue
            m = (mats or {}).get(k, mat)
            self.face_ids([c[i] for i in q], m)

    def obox(self, M, sx, sy, sz, mat, smooth=False):
        """Oriented box: M = 4x4 matrix of the box centre, half sizes sx sy sz."""
        c = [self._vid(M @ Vector((a * sx, b * sy, d * sz))) for d in (-1, 1) for b in (-1, 1) for a in (-1, 1)]
        # order: 0(-,-,-) 1(+,-,-) 2(-,+,-) 3(+,+,-) 4.. same with +z
        for q in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (3, 2, 6, 7), (2, 0, 4, 6), (1, 3, 7, 5)):
            self.face_ids([c[i] for i in q], mat, smooth)

    def prism(self, poly, z0, z1, mat, top=True, bottom=True, mat_top=None, smooth=False):
        n = len(poly)
        b = [self._vid((x, y, z0)) for x, y in poly]
        t = [self._vid((x, y, z1)) for x, y in poly]
        ccw = sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1] for i in range(n)) > 0
        for i in range(n):
            j = (i + 1) % n
            q = (b[i], b[j], t[j], t[i]) if ccw else (b[j], b[i], t[i], t[j])
            self.face_ids(q, mat, smooth)
        if top:
            self.face_ids(t if ccw else t[::-1], mat_top or mat)
        if bottom:
            self.face_ids(b[::-1] if ccw else b, mat)

    def cyl(self, cx, cy, r, z0, z1, mat, sides=16, top=True, bottom=True, mat_top=None):
        poly = [(cx + r * math.cos(2 * math.pi * i / sides), cy + r * math.sin(2 * math.pi * i / sides)) for i in range(sides)]
        self.prism(poly, z0, z1, mat, top, bottom, mat_top, smooth=True)

    def tube(self, path, radii, mat, sides=8, cap=True, smooth=True):
        rings = []
        for i, p in enumerate(path):
            if i == 0:
                d = (path[1] - path[0])
            elif i == len(path) - 1:
                d = (path[-1] - path[-2])
            else:
                d = (path[i + 1] - path[i - 1])
            d = d.normalized()
            up = Vector((0, 0, 1)) if abs(d.z) < 0.95 else Vector((1, 0, 0))
            a = d.cross(up).normalized()
            b = d.cross(a).normalized()
            r = radii[i]
            rings.append([self._vid(p + (a * math.cos(t) + b * math.sin(t)) * r)
                          for t in (2 * math.pi * k / sides for k in range(sides))])
        for r0, r1 in zip(rings[:-1], rings[1:]):
            for k in range(sides):
                kk = (k + 1) % sides
                self.face_ids((r0[k], r0[kk], r1[kk], r1[k]), mat, smooth)
        if cap:
            self.face_ids(rings[0][::-1], mat)
            self.face_ids(rings[-1], mat)

    def slab(self, poly, frame, n0, n1, mat_front, mat_back=None, mat_side=None):
        """Extrude a polygon given in a plane frame. frame(t, n, z) -> point; poly = [(t, z)] CCW seen from -n.
        Faces at n0 get mat_front, at n1 mat_back, the rim mat_side."""
        mat_back = mat_back or mat_front
        mat_side = mat_side or mat_front
        n = len(poly)
        a = [self._vid(frame(t, n0, z)) for t, z in poly]
        b = [self._vid(frame(t, n1, z)) for t, z in poly]
        self.face_ids(a, mat_front)
        self.face_ids(b[::-1], mat_back)
        for i in range(n):
            j = (i + 1) % n
            self.face_ids((a[j], a[i], b[i], b[j]), mat_side)

    def ring(self, outer, inner, frame, n0, n1, mat, mat_inner=None, mat_outer=None):
        """A frame between two contours with equal point counts (both CCW in (t, z)), extruded n0..n1."""
        n = len(outer)
        oa = [self._vid(frame(t, n0, z)) for t, z in outer]
        ob = [self._vid(frame(t, n1, z)) for t, z in outer]
        ia = [self._vid(frame(t, n0, z)) for t, z in inner]
        ib = [self._vid(frame(t, n1, z)) for t, z in inner]
        for i in range(n):
            j = (i + 1) % n
            self.face_ids((oa[i], oa[j], ia[j], ia[i]), mat)          # front
            self.face_ids((ob[i], ib[i], ib[j], ob[j]), mat)          # back
            self.face_ids((ia[i], ia[j], ib[j], ib[i]), mat_inner or mat)  # reveal inside
            self.face_ids((oa[j], oa[i], ob[i], ob[j]), mat_outer or mat)  # outer rim

    # ------------------------------------------------------------------ output
    def build(self, collection=None, bevel=0.0, segments=2, uv_scale=1.0, recalc=True):
        me = bpy.data.meshes.new(self.name)
        me.from_pydata(self.v, [], self.f)
        for m in self.mats:
            me.materials.append(bpy.data.materials.get(m) or bpy.data.materials.new(m))
        me.polygons.foreach_set("material_index", self.fm)
        me.polygons.foreach_set("use_smooth", self.fs)
        if recalc:
            import bmesh
            bm = bmesh.new()
            bm.from_mesh(me)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            bm.to_mesh(me)
            bm.free()
        # world-metre box UVs per face, colour per face corner
        uv = me.uv_layers.new(name="UVMap")
        ca = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
        uvd = [0.0] * (len(me.loops) * 2)
        cold = [0.0] * (len(me.loops) * 4)
        verts = me.vertices
        for p in me.polygons:
            n = p.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            c = self.fc[p.index]
            for li in p.loop_indices:
                co = verts[me.loops[li].vertex_index].co
                if az >= ax and az >= ay:
                    u, v = co.x, co.y * (1 if n.z >= 0 else -1)
                elif ax >= ay:
                    u, v = co.y * (1 if n.x >= 0 else -1), co.z
                else:
                    u, v = -co.x * (1 if n.y >= 0 else -1), co.z
                uvd[li * 2] = u * uv_scale
                uvd[li * 2 + 1] = v * uv_scale
                cold[li * 4:li * 4 + 4] = c
        uv.data.foreach_set("uv", uvd)
        ca.data.foreach_set("color", cold)
        me.update()
        ob = bpy.data.objects.new(self.name, me)
        (collection or bpy.context.scene.collection).objects.link(ob)
        if self.doors:
            import json
            ob["doors"] = json.dumps(self.doors)
        if bevel > 0:
            md = ob.modifiers.new("Bevel", "BEVEL")
            md.width = bevel
            md.segments = segments
            md.limit_method = "ANGLE"
            md.angle_limit = math.radians(35)
            md.use_clamp_overlap = True
        return ob


def place(ob, x, y, z=0.0, rot_deg=0.0):
    ob.location = (x, y, z)
    ob.rotation_euler = (0.0, 0.0, math.radians(rot_deg))
    return ob


def arc_points(cx, cz, r, a0, a1, n):
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cz + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def opening_contour(a, b, z0, z1, arch, inset=0.0, seg=12):
    """CCW contour (t, z) of a wall opening a..b, z0..z1; arch > 0 makes a segmental/round arch whose rise is
    'arch' (the straight jambs end at z1 - arch). Same point count for every inset, so rings line up."""
    a2, b2, z02 = a + inset, b - inset, z0 + inset
    if arch <= 0:
        pts = [(a2, z02), (b2, z02)]
        top = z1 - inset
        pts += [(b2 - (b2 - a2) * i / seg, top) for i in range(seg + 1)]
        return pts
    w = (b - a) * 0.5
    rise = min(arch, w)
    R = (w * w + rise * rise) / (2 * rise)  # circle through the jamb tops and the crown
    cx, cz = (a + b) * 0.5, z1 - R
    half = math.asin(min(1.0, w / R))
    r = R - inset
    pts = [(a2, z02), (b2, z02)]
    for i in range(seg + 1):
        ang = math.pi * 0.5 - half + 2 * half * i / seg
        pts.append((cx + r * math.cos(ang), cz + r * math.sin(ang)))
    # make sure the jamb starts are at the inset columns
    pts[2] = (b2, max(z02, cz + r * math.sin(math.pi * 0.5 - half)))
    pts[-1] = (a2, max(z02, cz + r * math.sin(math.pi * 0.5 - half)))
    return pts


def contour_top(c, t):
    """z of the top edge of an opening contour at position t (for clipping mullions)."""
    top = c[2:]
    best = None
    for (t0, z0), (t1, z1) in zip(top[:-1], top[1:]):
        lo, hi = min(t0, t1), max(t0, t1)
        if lo - 1e-6 <= t <= hi + 1e-6:
            z = z0 if abs(t1 - t0) < 1e-6 else z0 + (z1 - z0) * (t - t0) / (t1 - t0)
            best = z if best is None else max(best, z)
    return best if best is not None else max(z for _, z in top)


def rng(seed):
    return random.Random(seed)
