"""Procedural, high-detail asset library for Bliskuch Island (Nanite-friendly, real geometry).

Run headless:
    blender -b --factory-startup -P Tools/assets/blender_assets.py -- <out_dir> [name_filter]
Writes one FBX per asset (pivot at base centre, metres; UE imports at correct scale).
Material slot names match UE material instances created by Tools/ue_island_import.py.
"""
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(ARGS[0] if ARGS else os.path.join(os.path.dirname(__file__), "..", "..", "RawAssets", "Meshes"))
FILTER = ARGS[1] if len(ARGS) > 1 else ""


# =============================================================================== mesh builder
class MB:
    def __init__(self):
        self.bm = bmesh.new()
        self.mats = []

    def m(self, name):
        if name not in self.mats:
            self.mats.append(name)
        return self.mats.index(name)

    def _tag(self, faces, mat):
        i = self.m(mat)
        for f in faces:
            f.material_index = i

    def box(self, c, s, mat, rot=0.0):
        """Axis box centred at c=(x,y,z) with size s, rotated about Z by rot (rad)."""
        res = bmesh.ops.create_cube(self.bm, size=1.0)
        vs = res["verts"]
        mat_ = Matrix.Translation(Vector(c)) @ Matrix.Rotation(rot, 4, "Z") @ Matrix.Diagonal((s[0], s[1], s[2], 1))
        bmesh.ops.transform(self.bm, matrix=mat_, verts=vs)
        faces = list({f for v in vs for f in v.link_faces})
        self._tag(faces, mat)
        return faces

    def prism(self, poly, z0, z1, mat, mat_top=None, cap_bottom=True):
        """Extrude a 2D polygon (CCW list of (x,y)) from z0 to z1."""
        bot = [self.bm.verts.new((x, y, z0)) for x, y in poly]
        top = [self.bm.verts.new((x, y, z1)) for x, y in poly]
        faces = []
        n = len(poly)
        for i in range(n):
            j = (i + 1) % n
            faces.append(self.bm.faces.new((bot[i], bot[j], top[j], top[i])))
        self._tag(faces, mat)
        ft = self.bm.faces.new(top)
        self._tag([ft], mat_top or mat)
        if cap_bottom:
            fb = self.bm.faces.new(list(reversed(bot)))
            self._tag([fb], mat)
        return faces

    def tube(self, path, radii, mat, sides=8, cap=True):
        """Tapered tube along a list of Vector points."""
        rings = []
        for i, p in enumerate(path):
            if i == 0:
                d = (path[1] - path[0]).normalized()
            elif i == len(path) - 1:
                d = (path[-1] - path[-2]).normalized()
            else:
                d = (path[i + 1] - path[i - 1]).normalized()
            up = Vector((0, 0, 1)) if abs(d.z) < 0.95 else Vector((1, 0, 0))
            a = d.cross(up).normalized()
            b = d.cross(a).normalized()
            r = radii[i]
            rings.append([self.bm.verts.new(p + (a * math.cos(t) + b * math.sin(t)) * r)
                          for t in (2 * math.pi * k / sides for k in range(sides))])
        faces = []
        for r0, r1 in zip(rings[:-1], rings[1:]):
            for k in range(sides):
                kk = (k + 1) % sides
                faces.append(self.bm.faces.new((r0[k], r0[kk], r1[kk], r1[k])))
        if cap:
            faces.append(self.bm.faces.new(list(reversed(rings[0]))))
            faces.append(self.bm.faces.new(rings[-1]))
        self._tag(faces, mat)
        return faces

    def quad(self, a, b, c, d, mat):
        f = self.bm.faces.new([self.bm.verts.new(p) for p in (a, b, c, d)])
        self._tag([f], mat)

    def tri(self, a, b, c, mat):
        f = self.bm.faces.new([self.bm.verts.new(p) for p in (a, b, c)])
        self._tag([f], mat)

    def cyl(self, c, r, z0, z1, mat, sides=24, mat_top=None):
        poly = [(c[0] + r * math.cos(2 * math.pi * i / sides), c[1] + r * math.sin(2 * math.pi * i / sides)) for i in range(sides)]
        return self.prism(poly, z0, z1, mat, mat_top)

    def finish(self, name):
        me = bpy.data.meshes.new(name)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        self.bm.free()
        for mname in self.mats:
            mat = bpy.data.materials.get(mname) or bpy.data.materials.new(mname)
            me.materials.append(mat)
        obj = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(obj)
        # simple box UV projection so tiling materials work
        bpy.context.view_layer.objects.active = obj
        for o in bpy.context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.cube_project(cube_size=4.0)
        bpy.ops.object.mode_set(mode="OBJECT")
        return obj


def export(obj, name):
    os.makedirs(OUT, exist_ok=True)
    for o in bpy.context.scene.objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    path = os.path.join(OUT, name + ".fbx")
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             mesh_smooth_type="FACE", use_mesh_modifiers=True, add_leaf_bones=False,
                             bake_anim=False, axis_forward="-Z", axis_up="Y")
    print("exported", name, len(obj.data.polygons), "faces")
    bpy.data.objects.remove(obj, do_unlink=True)


def rect(cx, cy, w, d):
    return [(cx - w / 2, cy - d / 2), (cx + w / 2, cy - d / 2), (cx + w / 2, cy + d / 2), (cx - w / 2, cy + d / 2)]


def rounded_rect(w, d, r, seg=6):
    pts = []
    for (cx, cy, a0) in ((w / 2 - r, d / 2 - r, 0), (-w / 2 + r, d / 2 - r, 90), (-w / 2 + r, -d / 2 + r, 180), (w / 2 - r, -d / 2 + r, 270)):
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def ellipse(w, d, seg=40):
    return [(w / 2 * math.cos(2 * math.pi * i / seg), d / 2 * math.sin(2 * math.pi * i / seg)) for i in range(seg)]


def offset_poly(poly, dist):
    """Outward offset of a CCW polygon (miter)."""
    n = len(poly)
    out = []
    for i in range(n):
        p0, p1, p2 = Vector(poly[i - 1]), Vector(poly[i]), Vector(poly[(i + 1) % n])
        e0 = (p1 - p0).normalized()
        e1 = (p2 - p1).normalized()
        n0 = Vector((e0.y, -e0.x))
        n1 = Vector((e1.y, -e1.x))
        nm = (n0 + n1).normalized()
        k = dist / max(0.3, nm.dot(n1))
        out.append(tuple(p1 + nm * k))
    return out


def poly_edges(poly):
    n = len(poly)
    for i in range(n):
        yield Vector(poly[i]), Vector(poly[(i + 1) % n])


# =============================================================================== facades
def glass_band(mb, poly, z0, z1, glass, frame, mull_step=1.5, inset=0.0):
    """Floor-to-ceiling glazing with vertical mullions along a polygon outline."""
    p = offset_poly(poly, -inset) if inset else poly
    mb.prism(p, z0, z1, glass, cap_bottom=False)
    for a, b in poly_edges(p):
        ln = (b - a).length
        if ln < 0.2:
            continue
        d = (b - a) / ln
        nrm = Vector((d.y, -d.x))
        rot = math.atan2(d.y, d.x)
        k = max(1, int(ln / mull_step))
        for i in range(k + 1):
            c = a + d * (ln * i / k) + nrm * 0.05
            mb.box((c.x, c.y, (z0 + z1) / 2), (0.08, 0.12, z1 - z0), frame, rot)


def railing(mb, poly, z, glass, metal, h=1.05, post_step=1.6):
    for a, b in poly_edges(poly):
        ln = (b - a).length
        if ln < 0.2:
            continue
        d = (b - a) / ln
        rot = math.atan2(d.y, d.x)
        mid = (a + b) / 2
        mb.box((mid.x, mid.y, z + h / 2), (ln, 0.03, h * 0.92), glass, rot)
        mb.box((mid.x, mid.y, z + h), (ln, 0.08, 0.06), metal, rot)
        k = max(1, int(ln / post_step))
        for i in range(k + 1):
            c = a + d * (ln * i / k)
            mb.box((c.x, c.y, z + h / 2), (0.05, 0.05, h), metal, rot)


def punched_wall(mb, poly, z0, z1, wall, glass, frame, win_w=1.4, win_h=1.7, sill=0.9, step=3.0, ledge=None):
    """Solid wall storey with recessed punched windows and frames."""
    mb.prism(poly, z0, z1, glass, cap_bottom=False)  # glass behind (visible in openings)
    for a, b in poly_edges(poly):
        ln = (b - a).length
        if ln < 0.5:
            continue
        d = (b - a) / ln
        nrm = Vector((d.y, -d.x))
        rot = math.atan2(d.y, d.x)
        k = max(1, int(ln / step))
        seg = ln / k
        h = z1 - z0
        wt = 0.25
        for i in range(k):
            c0 = a + d * (seg * i)
            cm = c0 + d * (seg / 2) + nrm * (wt / 2)
            pier = (seg - win_w) / 2
            # piers
            for side in (-1, 1):
                pc = cm + d * side * (win_w / 2 + pier / 2)
                mb.box((pc.x, pc.y, z0 + h / 2), (pier, wt, h), wall, rot)
            # spandrel below and lintel above
            mb.box((cm.x, cm.y, z0 + sill / 2), (win_w, wt, sill), wall, rot)
            top = h - sill - win_h
            mb.box((cm.x, cm.y, z1 - top / 2), (win_w, wt, top), wall, rot)
            # frame
            fc = cm - nrm * 0.06
            mb.box((fc.x, fc.y, z0 + sill + win_h / 2), (0.06, 0.1, win_h), frame, rot)
            mb.box((fc.x, fc.y, z0 + sill + 0.03), (win_w, 0.14, 0.06), frame, rot)
            if ledge:
                lc = cm + nrm * 0.2
                mb.box((lc.x, lc.y, z0 + sill + win_h + 0.12), (win_w + 0.4, 0.45, 0.08), ledge, rot)


# =============================================================================== buildings
def condo_tower(name, plan, floors, crown="flat", glass="MI_Glass_Teal", body="MI_Concrete_White", seed=1):
    rnd = random.Random(seed)
    mb = MB()
    fh = 3.2
    lobby = 5.5
    # podium / lobby
    mb.prism(offset_poly(plan, 1.5), 0, 0.4, "MI_Concrete_Grey")
    glass_band(mb, offset_poly(plan, -1.0), 0.4, lobby, "MI_Glass_Dark", "MI_Metal_Dark", 2.0)
    mb.prism(offset_poly(plan, 2.5), lobby, lobby + 0.6, body)  # canopy slab
    z = lobby + 0.6
    balcony = offset_poly(plan, 1.9)
    for f in range(floors):
        mb.prism(balcony, z, z + 0.28, body)                      # slab + balcony
        glass_band(mb, offset_poly(plan, -0.2), z + 0.28, z + fh, glass, "MI_Window_Frame", 1.6)
        railing(mb, balcony, z + 0.28, "MI_Glass_Railing", "MI_Metal_White")
        # balcony dividers (privacy fins) at corners of every edge
        for a, b in poly_edges(balcony):
            mid = (a + b) / 2
            d = (b - a).normalized()
            rot = math.atan2(d.y, d.x)
            if (b - a).length > 8:
                mb.box((mid.x, mid.y, z + 0.28 + 1.4), (0.15, 1.8, 2.8), body, rot + math.pi / 2)
        z += fh
    # structural corner columns
    for (x, y) in plan[:: max(1, len(plan) // 4)]:
        mb.box((x, y, (lobby + z) / 2), (0.9, 0.9, z - lobby), body)
    mb.prism(offset_poly(plan, 0.6), z, z + 1.2, body)            # parapet roof slab
    rw = max(p[0] for p in plan) - min(p[0] for p in plan)
    rd = max(p[1] for p in plan) - min(p[1] for p in plan)
    if crown == "flat":
        mb.prism(rect(0, 0, rw * 0.45, rd * 0.4), z + 1.2, z + 5.5, "MI_Concrete_Cream")
        for i in range(4):
            mb.box((rnd.uniform(-rw / 4, rw / 4), rnd.uniform(-rd / 4, rd / 4), z + 2.0), (2.5, 2.5, 1.6), "MI_Metal_Dark")
        railing(mb, offset_poly(plan, 0.4), z + 1.2, "MI_Glass_Railing", "MI_Metal_White")
    elif crown == "spire":
        # pointed glass pyramid crown (Miami twin-tower look)
        top = z + 1.2
        base = offset_poly(plan, 0.2)
        apex = (0, 0, top + max(rw, rd) * 0.9)
        for a, b in poly_edges(base):
            mb.tri((a.x, a.y, top), (b.x, b.y, top), apex, glass)
        mb.tube([Vector(apex), Vector((0, 0, apex[2] + 8))], [0.35, 0.05], "MI_Metal_White", 8)
    elif crown == "curve":
        mb.prism(offset_poly(plan, -1.5), z + 1.2, z + 7.0, glass)
        mb.prism(offset_poly(plan, -1.3), z + 7.0, z + 7.4, body)
    return mb.finish(name)


def hotel_midrise(name, w, d, floors, wall="MI_Concrete_White", accent="MI_Pastel_Blue", seed=2):
    mb = MB()
    plan = rect(0, 0, w, d)
    fh = 3.1
    glass_band(mb, offset_poly(plan, -0.5), 0, 4.5, "MI_Glass_Dark", "MI_Metal_Dark", 2.2)
    mb.prism(offset_poly(plan, 3.0), 4.5, 4.9, wall)  # porte-cochere canopy
    z = 4.9
    for f in range(floors):
        punched_wall(mb, plan, z, z + fh, wall, "MI_Glass_Blue", "MI_Window_Frame", 1.6, 1.8, 0.8, 3.2, ledge=wall)
        # vertical accent bands
        for x in (-w / 2 + 0.3, w / 2 - 0.3):
            mb.box((x, -d / 2 - 0.15, z + fh / 2), (0.7, 0.3, fh), accent)
        z += fh
    mb.prism(offset_poly(plan, 0.3), z, z + 1.0, wall)
    railing(mb, offset_poly(plan, 0.1), z + 1.0, "MI_Glass_Railing", "MI_Metal_White")
    # rooftop pool deck
    mb.prism(rect(0, 0, w * 0.5, d * 0.45), z + 1.0, z + 1.3, "MI_Wood")
    mb.prism(rect(0, 0, w * 0.4, d * 0.3), z + 1.3, z + 1.35, "MI_Pool_Water")
    mb.prism(rect(w * 0.32, 0, w * 0.2, d * 0.6), z + 1.0, z + 4.0, wall)
    return mb.finish(name)


def art_deco(name, w, d, floors, wall, trim, neon, seed=3):
    """Ocean-Drive style low-rise: eyebrows, rounded corner, central fin, porch with awnings."""
    rnd = random.Random(seed)
    mb = MB()
    fh = 3.4
    plan = rounded_rect(w, d, 2.0, 5)
    # ground floor: porch / cafe glazing
    glass_band(mb, offset_poly(plan, -1.2), 0, 3.8, "MI_Glass_Dark", "MI_Metal_Dark", 1.8)
    mb.prism(offset_poly(plan, 0.2), 3.8, 4.3, trim)
    z = 4.3
    for f in range(floors - 1):
        punched_wall(mb, plan, z, z + fh, wall, "MI_Glass_Blue", "MI_Window_Frame", 1.5, 1.6, 0.9, 2.8)
        # eyebrows: thin horizontal shades wrapping the facade
        mb.prism(offset_poly(plan, 0.55), z + fh - 0.5, z + fh - 0.38, trim, cap_bottom=True)
        z += fh
    mb.prism(offset_poly(plan, 0.15), z, z + 1.6, wall)                  # parapet
    mb.prism(offset_poly(plan, 0.3), z + 1.6, z + 1.8, trim)
    # stepped central fin/tower with neon stripes
    fx = 0
    fy = -d / 2 - 0.4
    for i, (fw, fz) in enumerate(((3.2, z + 3.5), (2.2, z + 5.5), (1.2, z + 7.0))):
        mb.box((fx, fy, fz / 2), (fw, 0.9, fz), wall if i != 1 else trim)
    for k in range(3):
        mb.box((fx - 0.6 + k * 0.6, fy - 0.47, z * 0.6), (0.12, 0.05, z * 1.1), neon)
    # porch: terrace with awnings and tables
    for i in range(int(w / 3.5)):
        x = -w / 2 + 2 + i * 3.5
        mb.box((x, -d / 2 - 2.0, 2.9), (3.0, 3.6, 0.06), "MI_Awning_Red" if i % 2 else "MI_Awning_White", 0)
        mb.box((x, -d / 2 - 3.7, 2.4), (3.0, 0.05, 1.0), "MI_Awning_Red" if i % 2 else "MI_Awning_White")
        mb.cyl((x, -d / 2 - 2.4), 0.45, 0.72, 0.76, "MI_Metal_White", 12)
        mb.cyl((x, -d / 2 - 2.4), 0.04, 0, 0.72, "MI_Metal_Dark", 6)
    mb.prism(rect(0, -d / 2 - 2.0, w, 4.2), 0, 0.25, "MI_Sidewalk")
    return mb.finish(name)


def office_tower(name, w, d, floors, setbacks=2, glass="MI_Glass_Blue", seed=4):
    rnd = random.Random(seed)
    mb = MB()
    fh = 3.9
    plan = rect(0, 0, w, d)
    glass_band(mb, offset_poly(plan, -1.5), 0, 7.0, "MI_Glass_Dark", "MI_Metal_Dark", 3.0)
    mb.prism(offset_poly(plan, 0.5), 7.0, 8.0, "MI_Concrete_Grey")
    z = 8.0
    per = max(1, floors // (setbacks + 1))
    cur = plan
    for f in range(floors):
        if f and f % per == 0 and setbacks:
            cur = offset_poly(cur, -2.5)
            mb.prism(offset_poly(cur, 2.5), z, z + 0.6, "MI_Concrete_Grey")
            z += 0.6
        glass_band(mb, cur, z, z + fh - 0.9, glass, "MI_Metal_Dark", 1.5)
        mb.prism(offset_poly(cur, 0.05), z + fh - 0.9, z + fh, "MI_Spandrel")  # spandrel band
        z += fh
    mb.prism(cur, z, z + 4.0, "MI_Spandrel")
    cw = max(p[0] for p in cur) - min(p[0] for p in cur)
    mb.prism(rect(0, 0, cw * 0.5, cw * 0.5), z + 4.0, z + 9.0, "MI_Metal_Dark")
    mb.tube([Vector((0, 0, z + 9.0)), Vector((0, 0, z + 9.0 + rnd.uniform(15, 35)))], [0.6, 0.12], "MI_Metal_White", 10)
    return mb.finish(name)


def house(name, w, d, two_storey, wall="MI_Stucco_White", seed=5):
    rnd = random.Random(seed)
    mb = MB()
    fh = 3.0
    plan = rect(0, 0, w, d)
    mb.prism(offset_poly(plan, 0.3), 0, 0.45, "MI_Concrete_Grey")
    floors = 2 if two_storey else 1
    z = 0.45
    for f in range(floors):
        punched_wall(mb, plan, z, z + fh, wall, "MI_Glass_Blue", "MI_Window_Frame", 1.2, 1.5, 0.9, 3.0)
        z += fh
    # hip roof with terracotta tiles (overhang + ridge)
    ov = 0.7
    x0, x1, y0, y1 = -w / 2 - ov, w / 2 + ov, -d / 2 - ov, d / 2 + ov
    rh = min(w, d) * 0.32
    ridge = max(0.0, (w - d) / 2)
    top = z + rh
    zr = z - 0.15
    a, b, c, e = (x0, y0, zr), (x1, y0, zr), (x1, y1, zr), (x0, y1, zr)
    r0, r1 = (-ridge, 0, top), (ridge, 0, top)
    mb.quad(a, b, r1, r0, "MI_Roof_Terracotta")
    mb.quad(c, e, r0, r1, "MI_Roof_Terracotta")
    mb.tri(b, c, r1, "MI_Roof_Terracotta")
    mb.tri(e, a, r0, "MI_Roof_Terracotta")
    # tile courses: thin ridges along the slopes for real geometric detail
    for t in [i / 10 for i in range(1, 10)]:
        for (p, q, rr) in ((a, b, r0), (c, e, r1)):
            p1 = Vector(p).lerp(Vector(rr), t)
            q1 = Vector(q).lerp(Vector(r1 if rr == r0 else r0), t)
            mid = (p1 + q1) / 2
            ln = (q1 - p1).length
            mb.box((mid.x, mid.y, mid.z + 0.04), (ln, 0.1, 0.06), "MI_Roof_Terracotta", math.atan2(q1.y - p1.y, q1.x - p1.x))
    mb.tube([Vector(r0), Vector(r1)], [0.14, 0.14], "MI_Roof_Terracotta", 6) if ridge > 0.1 else None
    # door, chimney, garage, garden wall
    mb.box((w * 0.2, -d / 2 - 0.05, 0.45 + 1.1), (1.1, 0.12, 2.2), "MI_Wood")
    mb.box((-w / 2 + 1.0, 0, top - 0.5), (0.8, 0.8, 2.0), wall)
    if rnd.random() < 0.6:
        gx = w / 2 + 3.2
        mb.prism(rect(gx, -d / 4, 6, 6), 0, 2.8, wall)
        mb.prism(rect(gx, -d / 4, 6.6, 6.6), 2.8, 3.0, "MI_Concrete_Cream")
        mb.box((gx, -d / 4 - 3.02, 1.2), (2.6, 0.05, 2.2), "MI_Metal_White")
    if rnd.random() < 0.5:
        px = -w / 2 - 5.5
        mb.prism(rect(px, 0, 5, 8), 0, 0.3, "MI_Sidewalk")
        mb.prism(rect(px, 0, 4, 7), 0.0, 0.25, "MI_Pool_Water")
    return mb.finish(name)


def warehouse(name, w, d, h, wall="MI_Ribbed_Metal_Grey"):
    mb = MB()
    plan = rect(0, 0, w, d)
    mb.prism(plan, 0, h, wall)
    # ribs
    for a, b in poly_edges(plan):
        ln = (b - a).length
        dd = (b - a).normalized()
        nrm = Vector((dd.y, -dd.x))
        rot = math.atan2(dd.y, dd.x)
        for i in range(int(ln / 0.6)):
            c = a + dd * (i * 0.6 + 0.3) + nrm * 0.04
            mb.box((c.x, c.y, h / 2), (0.08, 0.08, h), wall, rot)
    # pitched roof
    mb.quad((-w / 2 - 0.4, -d / 2 - 0.4, h), (w / 2 + 0.4, -d / 2 - 0.4, h), (w / 2 + 0.4, 0, h + 2.5), (-w / 2 - 0.4, 0, h + 2.5), "MI_Ribbed_Metal_Blue")
    mb.quad((w / 2 + 0.4, d / 2 + 0.4, h), (-w / 2 - 0.4, d / 2 + 0.4, h), (-w / 2 - 0.4, 0, h + 2.5), (w / 2 + 0.4, 0, h + 2.5), "MI_Ribbed_Metal_Blue")
    for i in range(int(w / 8)):
        x = -w / 2 + 4 + i * 8
        mb.box((x, -d / 2 - 0.1, 2.6), (5, 0.12, 5.2), "MI_Metal_White")
    return mb.finish(name)


def container_stack(name, cols, rows, layers, seed=6):
    rnd = random.Random(seed)
    mb = MB()
    L, W, H = 12.2, 2.44, 2.6
    colors = ["MI_Container_Red", "MI_Container_Blue", "MI_Container_Orange", "MI_Container_Green", "MI_Ribbed_Metal_Grey"]
    for c in range(cols):
        for r in range(rows):
            for l in range(layers if rnd.random() > 0.2 else layers - 1):
                x, y, z = c * (L + 0.4), r * (W + 0.2), l * H
                col = rnd.choice(colors)
                mb.box((x, y, z + H / 2), (L, W, H), col)
                for i in range(24):  # corrugation
                    mb.box((x - L / 2 + 0.25 + i * 0.5, y - W / 2 - 0.03, z + H / 2), (0.18, 0.06, H * 0.92), col)
                    mb.box((x - L / 2 + 0.25 + i * 0.5, y + W / 2 + 0.03, z + H / 2), (0.18, 0.06, H * 0.92), col)
    return mb.finish(name)


def gantry_crane(name):
    mb = MB()
    for x in (-12, 12):
        for y in (-8, 8):
            mb.box((x, y, 22), (1.4, 1.4, 44), "MI_Crane_Red")
        mb.box((x, 0, 44), (1.6, 18, 2), "MI_Crane_Red")
    mb.box((0, -20, 46), (3, 70, 3), "MI_Crane_Red")
    for i in range(18):
        mb.box((0, -52 + i * 4, 46), (2.6, 0.3, 3.4), "MI_Metal_Dark", 0)
    mb.box((0, 2, 42), (5, 6, 4), "MI_Metal_White")
    return mb.finish(name)


def weather_station(name):
    mb = MB()
    mb.prism(rect(0, 0, 30, 16), 0, 4.2, "MI_Concrete_White")
    punched_wall(mb, rect(0, 0, 30, 16), 0.3, 4.2, "MI_Concrete_White", "MI_Glass_Blue", "MI_Window_Frame", 1.6, 1.6, 1.0, 3.0)
    mb.prism(rect(0, 0, 31, 17), 4.2, 4.6, "MI_Concrete_Grey")
    # radar dome on a drum
    mb.cyl((18, 0), 6.0, 0, 6.0, "MI_Concrete_White", 32)
    bm_rings = 10
    prev = None
    for i in range(bm_rings + 1):
        phi = (math.pi / 2) * i / bm_rings
        r = 6.2 * math.cos(phi)
        zz = 6.0 + 6.2 * math.sin(phi)
        ring = [(18 + r * math.cos(2 * math.pi * k / 32), r * math.sin(2 * math.pi * k / 32), zz) for k in range(32)]
        if prev:
            for k in range(32):
                kk = (k + 1) % 32
                mb.quad(prev[k], prev[kk], ring[kk], ring[k], "MI_Dome_White")
        prev = ring
    # lattice mast
    for (x, y) in ((-10, -3), (-10, 3), (-16, -3), (-16, 3)):
        mb.tube([Vector((x, y, 0)), Vector((-13 + (x + 13) * 0.15, y * 0.15, 45))], [0.15, 0.08], "MI_Metal_White", 6)
    for k in range(15):
        z = 3 + k * 2.8
        f = 1 - z / 50
        s = 6 * f * 0.5
        for (a, b) in (((-13 - s, -s), (-13 + s, -s)), ((-13 + s, -s), (-13 + s, s)), ((-13 + s, s), (-13 - s, s)), ((-13 - s, s), (-13 - s, -s))):
            mb.tube([Vector((a[0], a[1], z)), Vector((b[0], b[1], z + 1.4))], [0.05, 0.05], "MI_Metal_White", 4, False)
    mb.box((-13, 0, 46), (0.4, 0.4, 2), "MI_Neon_Red")
    # anemometer and instrument boxes
    for i in range(4):
        mb.box((-2 + i * 3, 10, 0.7), (1.2, 0.8, 1.4), "MI_Metal_White")
    return mb.finish(name)


def stadium(name):
    """Oval bowl stadium: tiered stands, white roof ring on masts, pitch."""
    mb = MB()
    seg = 64
    ax, ay = 95.0, 75.0
    def ring(sx, sy, z):
        return [(sx * math.cos(2 * math.pi * k / seg), sy * math.sin(2 * math.pi * k / seg), z) for k in range(seg)]
    # pitch + track
    mb.prism(ellipse(ax * 2 - 30, ay * 2 - 30, seg), 0, 0.15, "MI_Pool_Water" if False else "MI_Grass")
    mb.prism(ellipse(ax * 2 - 20, ay * 2 - 20, seg), 0, 0.1, "MI_Awning_Red")
    # tiers: stepped rings
    tiers = 18
    for t in range(tiers):
        s0 = 1 + t * 0.022
        z0 = t * 1.1
        inner = ring((ax - 10) * s0, (ay - 10) * s0, z0 + 1.1)
        outer = ring((ax - 10) * (s0 + 0.022), (ay - 10) * (s0 + 0.022), z0 + 1.1)
        low = ring((ax - 10) * s0, (ay - 10) * s0, z0)
        mat = "MI_Container_Blue" if (t // 3) % 2 else "MI_Concrete_White"
        for k in range(seg):
            kk = (k + 1) % seg
            mb.quad(low[k], low[kk], inner[kk], inner[k], "MI_Concrete_Grey")
            mb.quad(inner[k], inner[kk], outer[kk], outer[k], mat)
    top = tiers * 1.1
    so = 1 + tiers * 0.022
    # outer facade wall with vertical fins
    outer_poly = [((ax - 10) * so * math.cos(2 * math.pi * k / seg), (ay - 10) * so * math.sin(2 * math.pi * k / seg)) for k in range(seg)]
    mb.prism(outer_poly, 0, top + 1.5, "MI_Concrete_White", cap_bottom=False)
    for k in range(0, seg, 2):
        a = 2 * math.pi * k / seg
        x, y = (ax - 10) * so * 1.02 * math.cos(a), (ay - 10) * so * 1.02 * math.sin(a)
        mb.box((x, y, (top + 1.5) / 2), (0.6, 0.6, top + 1.5), "MI_Metal_White", a)
    # roof ring on masts
    for k in range(seg):
        kk = (k + 1) % seg
        r0 = ring((ax - 10) * so * 1.04, (ay - 10) * so * 1.04, top + 9)
        r1 = ring((ax - 10) * so * 0.78, (ay - 10) * so * 0.78, top + 12)
        mb.quad(r0[k], r0[kk], r1[kk], r1[k], "MI_Dome_White")
        mb.quad(r1[k], r1[kk], r0[kk], r0[k], "MI_Dome_White")
    for k in range(0, seg, 8):
        a = 2 * math.pi * k / seg
        p = Vector(((ax - 10) * so * 1.06 * math.cos(a), (ay - 10) * so * 1.06 * math.sin(a), 0))
        mb.tube([p, p + Vector((0, 0, top + 26))], [0.8, 0.5], "MI_Metal_White", 10)
        # floodlight bank
        mb.box((p.x, p.y, top + 26), (5, 1.2, 3), "MI_Lamp_Glow", a + math.pi / 2)
    return mb.finish(name)


def control_tower(name):
    mb = MB()
    mb.cyl((0, 0), 3.2, 0, 32, "MI_Concrete_White", 24)
    mb.cyl((0, 0), 6.5, 32, 33, "MI_Concrete_Grey", 24)
    poly = [(6.2 * math.cos(2 * math.pi * k / 12), 6.2 * math.sin(2 * math.pi * k / 12)) for k in range(12)]
    glass_band(mb, poly, 33, 37.5, "MI_Glass_Teal", "MI_Metal_Dark", 1.2)
    mb.cyl((0, 0), 7.0, 37.5, 38.5, "MI_Concrete_White", 24)
    mb.tube([Vector((0, 0, 38.5)), Vector((0, 0, 46))], [0.3, 0.08], "MI_Metal_White", 8)
    mb.box((0, 0, 46.2), (0.5, 0.5, 0.5), "MI_Neon_Red")
    for k in range(int(32 / 3.5)):
        mb.box((0, -3.25, 2 + k * 3.5), (1.2, 0.1, 1.6), "MI_Glass_Blue")
    return mb.finish(name)


def terminal(name):
    mb = MB()
    w, d = 160.0, 45.0
    glass_band(mb, rect(0, 0, w, d), 0, 14, "MI_Glass_Teal", "MI_Metal_White", 3.0)
    # wavy roof
    n = 40
    for i in range(n):
        x0 = -w / 2 - 4 + (w + 8) * i / n
        x1 = -w / 2 - 4 + (w + 8) * (i + 1) / n
        z0 = 15 + 2.5 * math.sin(i / n * math.pi * 3)
        z1 = 15 + 2.5 * math.sin((i + 1) / n * math.pi * 3)
        mb.quad((x0, -d / 2 - 6, z0 - 1), (x1, -d / 2 - 6, z1 - 1), (x1, d / 2 + 4, z1 + 1), (x0, d / 2 + 4, z0 + 1), "MI_Dome_White")
        mb.quad((x0, d / 2 + 4, z0 + 1), (x1, d / 2 + 4, z1 + 1), (x1, -d / 2 - 6, z1 - 1), (x0, -d / 2 - 6, z0 - 1), "MI_Metal_White")
    for i in range(12):
        x = -w / 2 + 8 + i * (w - 16) / 11
        mb.box((x, -d / 2 - 5, 7), (0.8, 0.8, 14), "MI_Metal_White")
    # jet bridges
    for i in range(5):
        x = -w / 2 + 20 + i * 30
        mb.box((x, d / 2 + 14, 5), (3.2, 24, 3.2), "MI_Metal_White")
        mb.box((x, d / 2 + 26, 2.4), (1.0, 1.0, 4.8), "MI_Metal_Dark")
    return mb.finish(name)


# =============================================================================== props
def lifeguard_tower(name, color="MI_Pastel_Yellow"):
    mb = MB()
    for (x, y) in ((-1.4, -1.4), (1.4, -1.4), (1.4, 1.4), (-1.4, 1.4)):
        mb.box((x, y, 1.2), (0.2, 0.2, 2.4), "MI_Wood")
    mb.prism(rect(0, 0, 4.4, 4.4), 2.4, 2.6, "MI_Wood")
    mb.prism(rounded_rect(3.6, 3.0, 1.0, 6), 2.6, 4.8, color)
    mb.prism(rounded_rect(3.0, 2.0, 0.6, 6), 3.4, 4.4, "MI_Glass_Blue")
    mb.prism(rounded_rect(4.0, 3.4, 1.2, 6), 4.8, 5.1, "MI_Concrete_White")
    for i in range(8):
        mb.box((0, -2.6 - i * 0.35, 2.4 - i * 0.3), (1.2, 0.3, 0.05), "MI_Wood")
    return mb.finish(name)


def umbrella_set(name, color, seed=7):
    rnd = random.Random(seed)
    mb = MB()
    for k in range(6):
        cx, cy = (k % 3) * 4.5, (k // 3) * 5.0
        mb.cyl((cx, cy), 0.03, 0, 2.3, "MI_Metal_White", 6)
        ribs = 10
        for i in range(ribs):
            a0 = 2 * math.pi * i / ribs
            a1 = 2 * math.pi * (i + 1) / ribs
            mb.tri((cx, cy, 2.55), (cx + 1.4 * math.cos(a0), cy + 1.4 * math.sin(a0), 2.1),
                   (cx + 1.4 * math.cos(a1), cy + 1.4 * math.sin(a1), 2.1), color if i % 2 else "MI_Awning_White")
        for s in (-0.7, 0.7):  # sun loungers
            mb.box((cx + s, cy + 1.3, 0.35), (0.65, 1.9, 0.08), "MI_Lounger_White", 0)
            mb.box((cx + s, cy + 0.45, 0.65), (0.65, 0.6, 0.08), "MI_Lounger_White", 0)
    return mb.finish(name)


def street_lamp(name):
    mb = MB()
    mb.cyl((0, 0), 0.25, 0, 0.6, "MI_Concrete_Grey", 12)
    mb.tube([Vector((0, 0, 0.6)), Vector((0, 0, 8.0)), Vector((0.4, 0, 8.8)), Vector((2.0, 0, 9.0))], [0.12, 0.09, 0.07, 0.06], "MI_Metal_Dark", 10)
    mb.box((2.2, 0, 8.9), (0.9, 0.35, 0.18), "MI_Metal_Dark")
    mb.box((2.2, 0, 8.8), (0.7, 0.25, 0.04), "MI_Lamp_Glow")
    return mb.finish(name)


# =============================================================================== vegetation
def palm(name, height, lean, fronds=16, seed=8, royal=False):
    rnd = random.Random(seed)
    mb = MB()
    # curved trunk
    pts, radii = [], []
    segs = 28
    bend_dir = Vector((math.cos(lean[1]), math.sin(lean[1]), 0))
    for i in range(segs + 1):
        t = i / segs
        off = bend_dir * (lean[0] * t * t * height)
        p = Vector((0, 0, t * height)) + off
        pts.append(p)
        base = 0.42 if not royal else 0.38
        r = base * (1.25 - 0.45 * t) if not royal else base * (1.15 - 0.25 * t)
        if royal and t > 0.82:
            r = 0.3  # smooth green crownshaft
        radii.append(r)
    mb.tube(pts, radii, "MI_Palm_Trunk", 14)
    # leaf-scar rings (geometry bumps)
    if not royal:
        for i in range(2, segs * 3):
            t = i / (segs * 3)
            idx = int(t * segs)
            p = pts[idx].lerp(pts[min(idx + 1, segs)], t * segs - idx)
            r = radii[idx] * 1.08
            ring = [p + Vector((math.cos(a), math.sin(a), 0)) * r for a in (2 * math.pi * k / 14 for k in range(15))]
            mb.tube(ring, [0.03] * len(ring), "MI_Palm_Trunk", 4, False)
    else:
        mb.tube([pts[int(segs * 0.82)], pts[-1]], [0.33, 0.3], "MI_Palm_Crownshaft", 14)
    top = pts[-1]
    # coconuts
    if not royal:
        for k in range(rnd.randint(3, 7)):
            a = rnd.uniform(0, 2 * math.pi)
            c = top + Vector((math.cos(a) * 0.35, math.sin(a) * 0.35, -0.35))
            mb.cyl((c.x, c.y), 0.13, c.z - 0.13, c.z + 0.13, "MI_Coconut", 8)
    # fronds: arching rachis with real leaflet geometry
    for f in range(fronds):
        az = 2 * math.pi * f / fronds + rnd.uniform(-0.15, 0.15)
        layer = f % 3
        elev = math.radians([40, 15, -15][layer] + rnd.uniform(-10, 10))
        length = rnd.uniform(4.2, 5.2) * (height / 12) ** 0.3
        d0 = Vector((math.cos(az) * math.cos(elev), math.sin(az) * math.cos(elev), math.sin(elev)))
        side = Vector((-math.sin(az), math.cos(az), 0))
        rach = []
        n = 22
        for i in range(n + 1):
            t = i / n
            droop = Vector((0, 0, -1.6 * t * t * length / 4.5))
            rach.append(top + d0 * (length * t) + droop)
        mb.tube(rach, [0.06 * (1 - 0.8 * i / n) + 0.01 for i in range(n + 1)], "MI_Palm_Leaf", 4, False)
        for i in range(2, n):
            t = i / n
            p = rach[i]
            dirv = (rach[i + 1] - rach[i - 1]).normalized()
            ll = 1.15 * math.sin(math.pi * min(1, t * 1.15)) + 0.15
            for s in (-1, 1):
                tip = p + (side * s * 0.85 + dirv * 0.45 + Vector((0, 0, -0.55))).normalized() * ll
                w = 0.07
                mb.quad(p - dirv * w, p + dirv * w, tip + dirv * w * 0.3, tip - dirv * w * 0.3, "MI_Palm_Leaf")
    return mb.finish(name)


def blob(mb, c, r, mat, rnd, squash=0.75, subdiv=2):
    """Noisy foliage mass (icosphere) giving crowns solid volume from distance."""
    res = bmesh.ops.create_icosphere(mb.bm, subdivisions=subdiv, radius=1.0)
    off = Vector((rnd.uniform(0, 99), rnd.uniform(0, 99), rnd.uniform(0, 99)))
    for v in res["verts"]:
        d = v.co.copy()
        k = 1 + noise.fractal(d * 1.7 + off, 0.7, 2.0, 3) * 0.32 + rnd.uniform(-0.06, 0.06)
        v.co = c + Vector((d.x * r * k, d.y * r * k, d.z * r * k * squash))
    mb._tag(list({f for v in res["verts"] for f in v.link_faces}), mat)


def leaf_cards(mb, c, r, mat, rnd, count, size, squash=0.75):
    for _ in range(count):
        d = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized()
        p = c + Vector((d.x, d.y, d.z * squash)) * r * rnd.uniform(0.85, 1.12)
        nrm = (d + Vector((0, 0, 0.6))).normalized()
        a = nrm.cross(Vector((0, 0, 1)) if abs(nrm.z) < 0.9 else Vector((1, 0, 0))).normalized()
        b = nrm.cross(a)
        s = size * rnd.uniform(0.7, 1.3)
        mb.quad(p - a * s, p - b * s * 0.55, p + a * s, p + b * s * 0.55, mat)


def broadleaf_tree(name, height, seed=9, leaf_mat="MI_Leaf_Broad", crown=1.0):
    rnd = random.Random(seed)
    mb = MB()
    leaves = []

    def grow(p, d, length, radius, depth):
        pts = [p]
        rad = [radius]
        segs = 5
        cur = p.copy()
        dd = d.copy()
        for i in range(segs):
            dd = (dd + Vector((rnd.uniform(-0.25, 0.25), rnd.uniform(-0.25, 0.25), rnd.uniform(-0.05, 0.2)))).normalized()
            cur = cur + dd * (length / segs)
            pts.append(cur.copy())
            rad.append(radius * (1 - 0.6 * (i + 1) / segs))
        mb.tube(pts, rad, "MI_Bark", 7 if depth < 2 else 5, False)
        if depth >= 3 or length < 0.8:
            leaves.append((cur, length))
            return
        kids = rnd.randint(2, 4)
        for k in range(kids):
            t = rnd.uniform(0.45, 1.0)
            idx = min(segs, int(t * segs))
            nd = (dd + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0.0, 0.8))) * 0.9).normalized()
            grow(pts[idx], nd, length * rnd.uniform(0.55, 0.75), rad[idx] * 0.75, depth + 1)
        if depth >= 1:
            leaves.append((cur, length))

    trunk_h = height * 0.38
    grow(Vector((0, 0, 0)), Vector((0, 0, 1)), trunk_h, height * 0.03, 0)
    # leaf clusters: solid noisy foliage masses + leaf cards breaking up the silhouette
    for (c, ln) in leaves:
        rr = (1.0 * crown + ln * 0.35) * height / 12
        blob(mb, c, rr, leaf_mat, rnd, 0.72, 3)
        leaf_cards(mb, c, rr, leaf_mat, rnd, 110, 0.24, 0.72)
    return mb.finish(name)


def conifer(name, height, seed=10):
    rnd = random.Random(seed)
    mb = MB()
    mb.tube([Vector((0, 0, 0)), Vector((0, 0, height * 0.5)), Vector((0, 0, height))], [height * 0.022, height * 0.012, 0.02], "MI_Bark", 9)
    whorls = int(height / 0.55)
    for w in range(whorls):
        t = w / whorls
        z = height * (0.12 + 0.86 * t)
        blen = (1 - t) ** 0.9 * height * 0.24 + 0.25
        nb = rnd.randint(5, 8)
        for b in range(nb):
            az = 2 * math.pi * (b + rnd.random() * 0.6) / nb + w * 0.7
            d = Vector((math.cos(az), math.sin(az), 0))
            pts = [Vector((0, 0, z)) + d * (blen * s) + Vector((0, 0, -0.35 * blen * s * s + 0.1 * s)) for s in (0, 0.33, 0.66, 1.0)]
            mb.tube(pts, [0.04, 0.03, 0.02, 0.01], "MI_Bark", 4, False)
            side = Vector((-d.y, d.x, 0))
            # drooping needle plate (top + bottom) gives the dense layered spruce look
            hw = blen * 0.42
            tipp = pts[-1] + Vector((0, 0, -0.1))
            for zz, flip in ((0.0, False), (-0.12, True)):
                a0 = Vector((0, 0, z + zz)) + side * 0.05
                b0 = Vector((0, 0, z + zz)) - side * 0.05
                m1 = pts[2] + side * hw + Vector((0, 0, zz - 0.1))
                m2 = pts[2] - side * hw + Vector((0, 0, zz - 0.1))
                t2 = tipp + Vector((0, 0, zz))
                if not flip:
                    mb.quad(a0, b0, m2, m1, "MI_Conifer_Needle")
                    mb.quad(m1, m2, t2 - side * 0.1, t2 + side * 0.1, "MI_Conifer_Needle")
                else:
                    mb.quad(m1, m2, b0, a0, "MI_Conifer_Needle")
                    mb.quad(t2 + side * 0.1, t2 - side * 0.1, m2, m1, "MI_Conifer_Needle")
            # needle sprays: fishbone of narrow quads
            for k in range(1, 6):
                s = k / 6
                p = pts[0].lerp(pts[-1], s) + Vector((0, 0, -0.35 * blen * s * s + 0.1 * s - (pts[0].lerp(pts[-1], s).z - z)))
                ln = 0.35 * (1 - s * 0.5)
                for sd in (-1, 1):
                    tip = p + (side * sd + d * 0.6 + Vector((0, 0, -0.25))).normalized() * ln
                    mb.quad(p - d * 0.05, p + d * 0.05, tip + d * 0.02, tip - d * 0.02, "MI_Conifer_Needle")
    return mb.finish(name)


def bush(name, radius, seed=11, mat="MI_Bush_Leaf"):
    rnd = random.Random(seed)
    mb = MB()
    for _ in range(9):
        a = rnd.uniform(0, 2 * math.pi)
        mb.tube([Vector((0, 0, 0)), Vector((math.cos(a) * radius * 0.5, math.sin(a) * radius * 0.5, radius * 0.7))], [0.04, 0.015], "MI_Bark", 4, False)
    for k in range(4):
        a = 2 * math.pi * k / 4 + rnd.uniform(-0.4, 0.4)
        blob(mb, Vector((math.cos(a) * radius * 0.35, math.sin(a) * radius * 0.35, radius * 0.55)), radius * 0.6, mat, rnd, 0.8, 2)
    for _ in range(500):
        p = Vector((rnd.gauss(0, radius * 0.55), rnd.gauss(0, radius * 0.55), abs(rnd.gauss(radius * 0.55, radius * 0.3))))
        nrm = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0.2, 1))).normalized()
        a = nrm.cross(Vector((0, 0, 1)) if abs(nrm.z) < 0.9 else Vector((1, 0, 0))).normalized()
        b = nrm.cross(a)
        s = rnd.uniform(0.06, 0.11)
        mb.quad(p - a * s, p - b * s * 0.5, p + a * s, p + b * s * 0.5, mat)
    return mb.finish(name)


def grass_clump(name, seed=12, tall=False, mat="MI_Grass"):
    rnd = random.Random(seed)
    mb = MB()
    for _ in range(70 if not tall else 50):
        a = rnd.uniform(0, 2 * math.pi)
        r = rnd.uniform(0, 0.35)
        base = Vector((math.cos(a) * r, math.sin(a) * r, 0))
        h = rnd.uniform(0.25, 0.55) * (1.9 if tall else 1)
        lean = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), 0)) * 0.25
        w = 0.012
        side = Vector((-math.sin(a), math.cos(a), 0))
        prev = None
        for i in range(5):
            t = i / 4
            p = base + Vector((0, 0, h * t)) + lean * t * t * h
            ww = w * (1 - t)
            pair = (p - side * ww, p + side * ww)
            if prev:
                mb.quad(prev[0], prev[1], pair[1], pair[0], mat)
            prev = pair
    return mb.finish(name)


def rock(name, size, seed=13, flat=0.6):
    rnd = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=5, radius=1.0)
    off = Vector((rnd.uniform(0, 100), rnd.uniform(0, 100), rnd.uniform(0, 100)))
    for v in bm.verts:
        p = v.co
        n = noise.fractal(p * 1.3 + off, 0.6, 2.0, 5) * 0.35 + noise.ridged_multi_fractal(p * 3 + off, 0.8, 2.0, 4, 0.5, 2.0) * 0.08
        p *= 1 + n
        p.z *= flat
        p.x *= 1.25
        if p.z < -0.2 * flat:
            p.z = -0.2 * flat + (p.z + 0.2 * flat) * 0.2
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((size, size, size, 1)), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector((0, 0, 0.15 * size * flat)), verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(bpy.data.materials.get("MI_Rock") or bpy.data.materials.new("MI_Rock"))
    for p in me.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


# =============================================================================== catalogue
def catalogue():
    C = {}
    # Miami-style condo towers (white, balconies, glass railings)
    C["SM_Condo_A"] = lambda: condo_tower("SM_Condo_A", rect(0, 0, 34, 20), 30, "flat")
    C["SM_Condo_B"] = lambda: condo_tower("SM_Condo_B", rounded_rect(28, 22, 7, 6), 38, "curve", "MI_Glass_Blue")
    C["SM_Condo_C"] = lambda: condo_tower("SM_Condo_C", rect(0, 0, 22, 22), 44, "spire", "MI_Glass_Teal")
    C["SM_Condo_D"] = lambda: condo_tower("SM_Condo_D", ellipse(36, 18, 32), 24, "flat", "MI_Glass_Blue")
    C["SM_Condo_E"] = lambda: condo_tower("SM_Condo_E", rect(0, 0, 46, 16), 18, "flat", "MI_Glass_Teal", "MI_Concrete_Cream")
    # hotels
    C["SM_Hotel_A"] = lambda: hotel_midrise("SM_Hotel_A", 40, 16, 12, "MI_Concrete_White", "MI_Pastel_Blue")
    C["SM_Hotel_B"] = lambda: hotel_midrise("SM_Hotel_B", 30, 18, 9, "MI_Concrete_Cream", "MI_Pastel_Peach")
    C["SM_Hotel_C"] = lambda: hotel_midrise("SM_Hotel_C", 24, 24, 15, "MI_Concrete_White", "MI_Pastel_Mint")
    # art deco (Ocean Drive)
    C["SM_Deco_Pink"] = lambda: art_deco("SM_Deco_Pink", 22, 14, 3, "MI_Pastel_Pink", "MI_Concrete_White", "MI_Neon_Cyan")
    C["SM_Deco_Mint"] = lambda: art_deco("SM_Deco_Mint", 26, 15, 4, "MI_Pastel_Mint", "MI_Concrete_White", "MI_Neon_Pink")
    C["SM_Deco_Yellow"] = lambda: art_deco("SM_Deco_Yellow", 20, 13, 3, "MI_Pastel_Yellow", "MI_Concrete_White", "MI_Neon_Pink")
    C["SM_Deco_Blue"] = lambda: art_deco("SM_Deco_Blue", 24, 14, 4, "MI_Pastel_Blue", "MI_Concrete_White", "MI_Neon_Cyan")
    C["SM_Deco_Peach"] = lambda: art_deco("SM_Deco_Peach", 18, 13, 3, "MI_Pastel_Peach", "MI_Concrete_White", "MI_Neon_Cyan")
    # downtown glass
    C["SM_Office_A"] = lambda: office_tower("SM_Office_A", 36, 36, 42, 2, "MI_Glass_Blue")
    C["SM_Office_B"] = lambda: office_tower("SM_Office_B", 30, 44, 55, 3, "MI_Glass_Teal", 41)
    C["SM_Office_C"] = lambda: office_tower("SM_Office_C", 40, 30, 30, 1, "MI_Glass_Dark", 42)
    C["SM_Office_D"] = lambda: office_tower("SM_Office_D", 26, 26, 64, 3, "MI_Glass_Blue", 43)
    # houses
    C["SM_House_A"] = lambda: house("SM_House_A", 14, 10, False, "MI_Stucco_White", 51)
    C["SM_House_B"] = lambda: house("SM_House_B", 12, 9, True, "MI_Stucco_Cream", 52)
    C["SM_House_C"] = lambda: house("SM_House_C", 16, 11, True, "MI_Pastel_Peach", 53)
    C["SM_House_D"] = lambda: house("SM_House_D", 11, 11, False, "MI_Pastel_Yellow", 54)
    # port / industry
    C["SM_Warehouse_A"] = lambda: warehouse("SM_Warehouse_A", 60, 30, 10)
    C["SM_Warehouse_B"] = lambda: warehouse("SM_Warehouse_B", 40, 24, 8, "MI_Ribbed_Metal_Blue")
    C["SM_Containers"] = lambda: container_stack("SM_Containers", 3, 6, 4)
    C["SM_Crane"] = lambda: gantry_crane("SM_Crane")
    C["SM_WeatherStation"] = lambda: weather_station("SM_WeatherStation")
    C["SM_Stadium"] = lambda: stadium("SM_Stadium")
    C["SM_ControlTower"] = lambda: control_tower("SM_ControlTower")
    C["SM_Terminal"] = lambda: terminal("SM_Terminal")
    # props
    C["SM_Lifeguard"] = lambda: lifeguard_tower("SM_Lifeguard")
    C["SM_Umbrellas_Blue"] = lambda: umbrella_set("SM_Umbrellas_Blue", "MI_Awning_Blue")
    C["SM_Umbrellas_Yellow"] = lambda: umbrella_set("SM_Umbrellas_Yellow", "MI_Pastel_Yellow", 71)
    C["SM_StreetLamp"] = lambda: street_lamp("SM_StreetLamp")
    # vegetation
    C["SM_Palm_A"] = lambda: palm("SM_Palm_A", 12.0, (0.18, 0.4), 16, 81)
    C["SM_Palm_B"] = lambda: palm("SM_Palm_B", 15.0, (0.28, 2.2), 18, 82)
    C["SM_Palm_C"] = lambda: palm("SM_Palm_C", 9.0, (0.35, 4.0), 14, 83)
    C["SM_Palm_Royal"] = lambda: palm("SM_Palm_Royal", 17.0, (0.02, 0), 15, 84, royal=True)
    C["SM_Tree_Broad_A"] = lambda: broadleaf_tree("SM_Tree_Broad_A", 13, 91)
    C["SM_Tree_Broad_B"] = lambda: broadleaf_tree("SM_Tree_Broad_B", 10, 92, "MI_Leaf_Broad2", 0.8)
    C["SM_Tree_Broad_C"] = lambda: broadleaf_tree("SM_Tree_Broad_C", 16, 93, "MI_Leaf_Broad", 1.2)
    C["SM_Conifer_A"] = lambda: conifer("SM_Conifer_A", 18, 101)
    C["SM_Conifer_B"] = lambda: conifer("SM_Conifer_B", 24, 102)
    C["SM_Conifer_C"] = lambda: conifer("SM_Conifer_C", 12, 103)
    C["SM_Bush_A"] = lambda: bush("SM_Bush_A", 1.2, 111)
    C["SM_Bush_B"] = lambda: bush("SM_Bush_B", 0.8, 112, "MI_Leaf_Broad2")
    C["SM_Grass_A"] = lambda: grass_clump("SM_Grass_A", 121)
    C["SM_Grass_Tall"] = lambda: grass_clump("SM_Grass_Tall", 122, True, "MI_Grass_Dry")
    C["SM_Rock_A"] = lambda: rock("SM_Rock_A", 2.5, 131)
    C["SM_Rock_B"] = lambda: rock("SM_Rock_B", 6.0, 132, 0.45)
    C["SM_Rock_C"] = lambda: rock("SM_Rock_C", 14.0, 133, 0.7)
    return C


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name, fn in catalogue().items():
        if FILTER and FILTER not in name:
            continue
        obj = fn()
        export(obj, name)
