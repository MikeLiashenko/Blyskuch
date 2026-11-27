"""Road, sidewalk, bridge, pier, runway and river meshes from RawAssets/Island/roads.json.

blender -b --factory-startup -P Tools/island/blender_roads.py -- <roads.json> <out_dir>
Meshes are authored in world space (pivot at world origin) and split into 1 km tiles, so the
level places each one at the origin. Writes <out_dir>/../Island/road_placements.csv as well.
Input is in UE axes (metres): Blender Y = -UE Y.
"""
import bpy, sys, os, json, math

args = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = args[0], args[1]
TILE = 1024.0
data = json.load(open(SRC))


class Chunk:
    def __init__(self):
        self.v, self.f, self.m = [], [], []
        self.mats = []

    def mat(self, name):
        if name not in self.mats:
            self.mats.append(name)
        return self.mats.index(name)

    def quad(self, a, b, c, d, mat):
        i = len(self.v)
        self.v += [a, b, c, d]
        self.f.append((i, i + 1, i + 2, i + 3))
        self.m.append(self.mat(mat))

    def box(self, c, hx, hy, hz, ang, mat):
        ca, sa = math.cos(ang), math.sin(ang)
        def P(x, y, z):
            return (c[0] + x * ca - y * sa, c[1] + x * sa + y * ca, c[2] + z)
        p = [P(-hx, -hy, -hz), P(hx, -hy, -hz), P(hx, hy, -hz), P(-hx, hy, -hz),
             P(-hx, -hy, hz), P(hx, -hy, hz), P(hx, hy, hz), P(-hx, hy, hz)]
        for a, b, cc, d in ((4, 5, 6, 7), (0, 3, 2, 1), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            self.quad(p[a], p[b], p[cc], p[d], mat)


CHUNKS = {}


def chunk_for(x, y, prefix):
    key = (prefix, int(math.floor(x / TILE)), int(math.floor(y / TILE)))
    if key not in CHUNKS:
        CHUNKS[key] = Chunk()
    return CHUNKS[key]


def to_b(p):
    return (p[0], -p[1])


def frames(pts):
    """Per-point (dir, left normal) in Blender coords."""
    out = []
    n = len(pts)
    for i in range(n):
        a = pts[max(0, i - 1)]
        b = pts[min(n - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy) or 1.0
        dx, dy = dx / ln, dy / ln
        out.append(((dx, dy), (-dy, dx)))
    return out


def ribbon(ch, p0, p1, f0, f1, z0, z1, off_a, off_b, mat):
    """Strip between lateral offsets off_a..off_b (left positive), normal up."""
    (d0, n0), (d1, n1) = f0, f1
    r0 = (p0[0] + n0[0] * off_a, p0[1] + n0[1] * off_a, z0)
    r1 = (p1[0] + n1[0] * off_a, p1[1] + n1[1] * off_a, z1)
    l1 = (p1[0] + n1[0] * off_b, p1[1] + n1[1] * off_b, z1)
    l0 = (p0[0] + n0[0] * off_b, p0[1] + n0[1] * off_b, z0)
    ch.quad(r0, r1, l1, l0, mat)


def side_wall(ch, p0, p1, f0, f1, z0, z1, off, drop, mat, outward):
    (d0, n0), (d1, n1) = f0, f1
    a = (p0[0] + n0[0] * off, p0[1] + n0[1] * off)
    b = (p1[0] + n1[0] * off, p1[1] + n1[1] * off)
    if outward > 0:  # left wall faces left
        ch.quad((b[0], b[1], z1), (a[0], a[1], z0), (a[0], a[1], z0 - drop), (b[0], b[1], z1 - drop), mat)
    else:
        ch.quad((a[0], a[1], z0), (b[0], b[1], z1), (b[0], b[1], z1 - drop), (a[0], a[1], z0 - drop), mat)


def build_road(r, idx):
    kind = r["kind"]
    pts = [to_b(p) for p in r["pts"]]
    zs = r["z"]
    br = r["bridge"]
    hw = r["width"] / 2
    fr = frames(pts)
    lift = 0.12
    dash_acc = 0.0
    pillar_acc = 0.0
    surf = "MI_Asphalt" if kind != "pier" else "MI_Wood"
    for i in range(len(pts) - 1):
        p0, p1 = pts[i], pts[i + 1]
        mx, my = (p0[0] + p1[0]) / 2, -(p0[1] + p1[1]) / 2
        ch = chunk_for(mx, my, "SM_Road")
        z0, z1 = zs[i] + lift, zs[i + 1] + lift
        seg = math.dist(p0, p1)
        bridge = br[i] or br[i + 1] or kind == "pier"
        ribbon(ch, p0, p1, fr[i], fr[i + 1], z0, z1, -hw, hw, surf)
        if bridge:
            # deck slab, underside, railings
            ribbon(ch, p1, p0, fr[i + 1], fr[i], z1 - 1.3, z0 - 1.3, -hw - 0.5, hw + 0.5, "MI_Concrete_Grey")
            side_wall(ch, p0, p1, fr[i], fr[i + 1], z0 + 0.25, z1 + 0.25, hw + 0.5, 1.55, "MI_Concrete_Grey", 1)
            side_wall(ch, p0, p1, fr[i], fr[i + 1], z0 + 0.25, z1 + 0.25, -hw - 0.5, 1.55, "MI_Concrete_Grey", -1)
            for s in (-1, 1):
                ribbon(ch, p0, p1, fr[i], fr[i + 1], z0 + 0.25, z1 + 0.25, s * hw if s < 0 else hw, s * (hw + 0.5) if s < 0 else hw + 0.5, "MI_Concrete_White")
                # top rail
                o = s * (hw + 0.25)
                (d0, n0), (d1, n1) = fr[i], fr[i + 1]
                a = (p0[0] + n0[0] * o, p0[1] + n0[1] * o, z0 + 1.2)
                b = (p1[0] + n1[0] * o, p1[1] + n1[1] * o, z1 + 1.2)
                ang = math.atan2(b[1] - a[1], b[0] - a[0])
                ch.box(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2), seg / 2 + 0.05, 0.06, 0.06, ang, "MI_Metal_White")
            pillar_acc += seg
            if pillar_acc > (34.0 if kind != "pier" else 12.0):
                pillar_acc = 0.0
                (d0, n0) = fr[i]
                ang = math.atan2(d0[1], d0[0])
                depth = 60.0 if kind != "pier" else 12.0
                if kind == "pier":
                    for s in (-1, 1):
                        c = (p0[0] + n0[0] * s * (hw - 0.6), p0[1] + n0[1] * s * (hw - 0.6), z0 - depth / 2)
                        ch.box(c, 0.25, 0.25, depth / 2, ang, "MI_Wood")
                else:
                    c = (p0[0], p0[1], z0 - 1.3 - depth / 2)
                    ch.box(c, 1.6, hw * 0.55, depth / 2, ang, "MI_Concrete_Grey")
                    ch.box((p0[0], p0[1], z0 - 1.9), 1.9, hw + 0.4, 0.6, ang, "MI_Concrete_Grey")
        else:
            # skirt so ribbon edges never float on cross-slopes
            side_wall(ch, p0, p1, fr[i], fr[i + 1], z0, z1, hw, 1.2, "MI_Asphalt", 1)
            side_wall(ch, p0, p1, fr[i], fr[i + 1], z0, z1, -hw, 1.2, "MI_Asphalt", -1)
        # markings
        if kind == "pier":
            continue
        mz0, mz1 = z0 + 0.02, z1 + 0.02
        dash_acc += seg
        if kind == "main":
            for o in (-0.25, 0.25):
                ribbon(ch, p0, p1, fr[i], fr[i + 1], mz0, mz1, o - 0.08, o + 0.08, "MI_Line_Yellow")
            for o in (-hw + 0.5, hw - 0.5):
                ribbon(ch, p0, p1, fr[i], fr[i + 1], mz0, mz1, o - 0.1, o + 0.1, "MI_Line_White")
            if (dash_acc % 12.0) < 6.0:
                for o in (-hw / 2, hw / 2):
                    ribbon(ch, p0, p1, fr[i], fr[i + 1], mz0, mz1, o - 0.08, o + 0.08, "MI_Line_White")
        elif kind == "street":
            if (dash_acc % 10.0) < 4.0:
                ribbon(ch, p0, p1, fr[i], fr[i + 1], mz0, mz1, -0.08, 0.08, "MI_Line_White")
        elif kind == "runway":
            if (dash_acc % 50.0) < 30.0:
                ribbon(ch, p0, p1, fr[i], fr[i + 1], mz0, mz1, -0.45, 0.45, "MI_Line_White")
            for o in (-hw + 1.0, hw - 1.0):
                ribbon(ch, p0, p1, fr[i], fr[i + 1], mz0, mz1, o - 0.45, o + 0.45, "MI_Line_White")
    if kind == "runway":
        # threshold piano keys at both ends
        for end, sgn in ((0, 1), (len(pts) - 1, -1)):
            p = pts[end]
            (d, n) = fr[end]
            ch = chunk_for(p[0], -p[1], "SM_Road")
            z = zs[end] + lift + 0.03
            for k in range(-7, 8):
                if k == 0:
                    continue
                o = k * 2.6
                c = (p[0] + d[0] * sgn * 30 + n[0] * o, p[1] + d[1] * sgn * 30 + n[1] * o, z)
                ch.box(c, 15, 0.7, 0.01, math.atan2(d[1], d[0]), "MI_Line_White")


def build_block(b):
    poly = [to_b(p) for p in b["poly"]]
    zs = b["z"]
    ztop = [z + 0.22 for z in zs]
    zbot = min(zs) - 1.0
    cx = sum(p[0] for p in poly) / 4
    cy = sum(p[1] for p in poly) / 4
    ch = chunk_for(cx, -cy, "SM_Road")
    # ensure CCW in Blender coords
    area = sum(poly[i][0] * poly[(i + 1) % 4][1] - poly[(i + 1) % 4][0] * poly[i][1] for i in range(4))
    order = [0, 1, 2, 3] if area > 0 else [3, 2, 1, 0]
    P = [poly[i] for i in order]
    Z = [ztop[i] for i in order]
    ring = b["ring"]
    if b["full"]:
        ch.quad(*[(P[i][0], P[i][1], Z[i]) for i in range(4)], "MI_Sidewalk")
    else:
        # sidewalk ring: inner polygon offset towards the centre
        inner = []
        for i in range(4):
            vx, vy = cx - P[i][0], cy - P[i][1]
            ln = math.hypot(vx, vy)
            k = ring * 1.414 / ln
            inner.append((P[i][0] + vx * k, P[i][1] + vy * k))
        for i in range(4):
            j = (i + 1) % 4
            ch.quad((P[i][0], P[i][1], Z[i]), (P[j][0], P[j][1], Z[j]), (inner[j][0], inner[j][1], Z[j]), (inner[i][0], inner[i][1], Z[i]), "MI_Sidewalk")
            # inner curb face down to the lawn
            ch.quad((inner[i][0], inner[i][1], Z[i]), (inner[j][0], inner[j][1], Z[j]), (inner[j][0], inner[j][1], Z[j] - 0.6), (inner[i][0], inner[i][1], Z[i] - 0.6), "MI_Concrete_Grey")
    # outer curb
    for i in range(4):
        j = (i + 1) % 4
        ch.quad((P[j][0], P[j][1], Z[j]), (P[i][0], P[i][1], Z[i]), (P[i][0], P[i][1], zbot), (P[j][0], P[j][1], zbot), "MI_Concrete_Grey")


def build_river(r, idx):
    pts = [to_b(p) for p in r["pts"]]
    zs = r["z"]
    hw = r["width"] / 2
    fr = frames(pts)
    for i in range(len(pts) - 1):
        p0, p1 = pts[i], pts[i + 1]
        ch = chunk_for((p0[0] + p1[0]) / 2, -(p0[1] + p1[1]) / 2, "SM_River")
        ribbon(ch, p0, p1, fr[i], fr[i + 1], zs[i], zs[i + 1], -hw, hw, "MI_River_Water")


for i, r in enumerate(data["roads"]):
    build_road(r, i)
for b in data["blocks"]:
    build_block(b)
for i, r in enumerate(data["rivers"]):
    build_river(r, i)

os.makedirs(OUT, exist_ok=True)
rows = []
for (prefix, tx, ty), ch in sorted(CHUNKS.items()):
    name = "%s_%d_%d" % (prefix, tx + 8, ty + 8)
    me = bpy.data.meshes.new(name)
    me.from_pydata(ch.v, [], ch.f)
    me.update()
    for mname in ch.mats:
        me.materials.append(bpy.data.materials.get(mname) or bpy.data.materials.new(mname))
    for poly, mi in zip(me.polygons, ch.m):
        poly.material_index = mi
    uv = me.uv_layers.new(name="UVMap")
    for loop in me.loops:
        co = me.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = (co.x / 4.0, co.y / 4.0)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    for o in bpy.context.scene.objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, name + ".fbx"), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             mesh_smooth_type="FACE", add_leaf_bones=False, bake_anim=False, axis_forward="-Z", axis_up="Y")
    print("exported", name, len(ch.f))
    bpy.data.objects.remove(obj, do_unlink=True)
    rows.append("%s,0,0,0,0,1" % name)
with open(os.path.join(os.path.dirname(os.path.abspath(SRC)), "road_placements.csv"), "w") as f:
    f.write("\n".join(rows))
print("chunks", len(rows))
