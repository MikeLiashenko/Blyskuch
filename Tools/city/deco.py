"""Art deco hotel (Ocean Drive mood): pastel stucco, eyebrow sun shades over every window, a central fin with
the hotel name in vertical neon, stepped (ziggurat) parapet, racing-stripe bands, glass-block panels, a terrazzo
cafe terrace under a neon-edged canopy.

Inside: hotel lobby with reception desk, a cocktail bar and a restaurant on the ground floor, double-loaded
corridors of guest rooms (entry, bath, bedroom) above, switchback stair core.

Local frame like the blocks: street facade at y=0 facing -Y, x 0..W, ground z=0.
"""
import math

from mathutils import Vector

import furnish
import roofs
from block import (FZ0, NEON, ceil_of, roof_kit, rsub, sign_text, stair_core, storefront, zf_of)
from house import Plan, baseboards, build_partitions, side_frame
from house_spanish import T, TI, Op, fbox, wall, window
from kit import MB, rng

# (wall tint, accent tint, neon)
PALETTES = [
    ((0.42, 0.88, 0.7), (0.05, 0.5, 0.45), "NeonPink"),        # mint / teal
    ((1.0, 0.52, 0.62), (0.75, 0.15, 0.38), "NeonBlue"),      # flamingo pink
    ((0.68, 0.56, 1.0), (0.35, 0.2, 0.65), "NeonPink"),         # lavender
    ((1.0, 0.66, 0.42), (0.9, 0.32, 0.18), "NeonBlue"),       # peach / coral
    ((1.0, 1.0, 0.98), (0.1, 0.48, 0.75), "NeonBlue"),        # white / sky blue
    ((1.0, 0.86, 0.38), (0.1, 0.5, 0.5), "NeonGreen"),      # lemon / teal
]
NAMES = ["SOLANA", "MARLOWE", "AZURINE", "BELLAIRE", "CORALINA", "ESTRELLA", "LUMINA", "SEAGLOW", "MIRAMAR", "DELRAY"]
PORCH = 3.2        # terrace depth in front of the facade


# ----------------------------------------------------------------------------------- plan
def plan_hotel(W, D, floors, R):
    P = Plan(W, D, floors)
    P.hotel = True
    core_w = 2.9
    lw = 6.0
    lx0, lx1 = round(W / 2 - lw / 2, 2), round(W / 2 + lw / 2, 2)
    xs0, xs1 = round(W / 2 - core_w / 2, 2), round(W / 2 + core_w / 2, 2)
    yc0 = round(D * 0.47, 2)
    yc1 = round(yc0 + 1.6, 2)
    ysk = round(D - R.uniform(3.0, 3.5), 2)
    kinds = ["bar", "cafe"] if R.random() < 0.5 else ["cafe", "bar"]
    for k, (a, b) in enumerate(((0.0, lx0), (lx1, W))):
        sh = P.add(a, 0.0, b, ysk, "shop")
        st = P.add(a, ysk, b, D, "stock")
        sh.shop = kinds[k]
        sh.name = sh.shop
        P.link(sh, st, "door")
    lob = P.add(lx0, 0.0, lx1, D, "hall")
    lob.name = "lobby"
    P.entry_room = lob
    for k, sh in enumerate(r for r in P.rooms if r.kind == "shop"):
        P.link(sh, lob, "door", lo=0.8, hi=3.2)
    zi = 2.3
    for l in range(1, floors):
        cor = P.add(0.0, yc0, W, yc1, "hall", lvl=l)
        cor.name = "corridor"
        core = P.add(xs0, yc1, xs1, D, "hall", lvl=l)
        core.name = "stair"
        P.link(cor, core, "open")
        spans = [(0.0, W, 0.0, yc0, "S")] + [(a, b, yc1, D, "N") for a, b in ((0.0, xs0), (xs1, W))]
        for a, b, y0, y1, face in spans:
            n = max(1, int((b - a) / 4.0))
            for u in range(n):
                ux0, ux1 = round(a + (b - a) * u / n, 2), round(a + (b - a) * (u + 1) / n, 2)
                bw = 1.9
                left = (u % 2 == 0)
                if face == "S":
                    yo0, yo1, yi0, yi1 = 0.0, y1 - zi, y1 - zi, y1
                else:
                    yi0, yi1, yo0, yo1 = y0, y0 + zi, y0 + zi, D
                bed = P.add(ux0, yo0, ux1, yo1, "bed", lvl=l)
                bed.name = "guest"
                if left:
                    bat = P.add(ux0, yi0, ux0 + bw, yi1, "bath", lvl=l)
                    ent = P.add(ux0 + bw, yi0, ux1, yi1, "hall", lvl=l)
                else:
                    ent = P.add(ux0, yi0, ux1 - bw, yi1, "hall", lvl=l)
                    bat = P.add(ux1 - bw, yi0, ux1, yi1, "bath", lvl=l)
                ent.name = "entry"
                P.link(bed, ent, "open")
                P.link(ent, bat, "door")
                P.link(ent, cor, "door")
    P.core = (xs0, xs1, yc1)
    P.lob = (lx0, lx1)
    return P


# ----------------------------------------------------------------------------------- pieces
def umbrella(mb, x, y, z, r, col):
    """Market umbrella: pole, 8-panel canopy in two alternating tints."""
    mb.tint((1, 1, 1))
    mb.cyl(x, y, 0.025, z, z + 2.45, "Chrome", 8)
    mb.cyl(x, y, 0.22, z, z + 0.04, "Iron", 16)
    n = 8
    top = Vector((x, y, z + 2.55))
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        p0 = Vector((x + r * math.cos(a0), y + r * math.sin(a0), z + 2.1))
        p1 = Vector((x + r * math.cos(a1), y + r * math.sin(a1), z + 2.1))
        mb.tint(col if k % 2 else (0.97, 0.96, 0.92))
        mb.face([top, p0, p1], "Canvas")
        mb.face([p0, p1, p1 - Vector((0, 0, 0.18)), p0 - Vector((0, 0, 0.18))], "Canvas")
    mb.tint((1, 1, 1))


def terrace(mb, coll, W, lc, R, accent, neon, lights):
    """Raised terrazzo cafe terrace with a low wall, tables, umbrellas and potted palms."""
    z = FZ0
    mb.tint((1, 1, 1))
    mb.box(-0.1, -PORCH, 0.0, W + 0.1, 0.0, z, "Terrazzo")
    mb.tint(accent)
    # low front wall with a gap at the entrance and a coloured cap
    for (x0, x1) in ((-0.1, lc - 1.6), (lc + 1.6, W + 0.1)):
        mb.tint((1, 1, 1))
        mb.box(x0, -PORCH, z, x1, -PORCH + 0.25, z + 0.55, "DecoStucco")
        mb.tint(accent)
        mb.box(x0 - 0.03, -PORCH - 0.03, z + 0.55, x1 + 0.03, -PORCH + 0.28, z + 0.62, "Paint")
    for x in (-0.1, W - 0.15):
        mb.tint((1, 1, 1))
        mb.box(x, -PORCH, z, x + 0.25, 0.0, z + 0.55, "DecoStucco")
        mb.tint(accent)
        mb.box(x - 0.03, -PORCH, z + 0.55, x + 0.28, 0.0, z + 0.62, "Paint")
    mb.tint((1, 1, 1))
    # tables in pairs between the wall and the facade, skipping the entrance
    k = 0
    x = 1.4
    while x < W - 1.2:
        if abs(x - lc) > 2.4:
            y = -PORCH * 0.5 - 0.1
            mb.cyl(x, y, 0.4, z + 0.72, z + 0.75, "Granite", 20)
            mb.cyl(x, y, 0.03, z, z + 0.72, "Iron", 8)
            mb.cyl(x, y, 0.24, z, z + 0.02, "Iron", 16)
            for s in (-1, 1):
                cx = x + s * 0.62
                mb.tint(accent if k % 2 else (1, 1, 1))
                mb.box(cx - 0.21, y - 0.21, z + 0.44, cx + 0.21, y + 0.21, z + 0.48, "Paint")
                bx = cx + s * 0.19
                mb.box(min(bx, bx + s * 0.03), y - 0.21, z + 0.48, max(bx, bx + s * 0.03), y + 0.21, z + 0.9, "Paint")
                mb.tint((1, 1, 1))
                for (dx, dy) in ((-0.18, -0.18), (0.18, -0.18), (-0.18, 0.18), (0.18, 0.18)):
                    mb.cyl(cx + dx, y + dy, 0.012, z, z + 0.44, "Chrome", 6)
            mb.cyl(x + 0.1, y + 0.08, 0.04, z + 0.75, z + 0.85, "Glass", 10)
            if k % 2 == 0:
                umbrella(mb, x, y, z, 1.25, accent)
            k += 1
        x += 2.6
    # potted palms flanking the entrance
    for x in (lc - 2.0, lc + 2.0):
        mb.tint(accent)
        mb.cyl(x, -PORCH + 0.55, 0.32, z, z + 0.7, "Paint", 20)
        mb.tint((1, 1, 1))
        mb.cyl(x, -PORCH + 0.55, 0.28, z + 0.7, z + 0.72, "Soil", 16)


# ----------------------------------------------------------------------------------- build
def build(coll, seed=1, W=None, D=None, floors=None, palette=None, name=None):
    R = rng(seed * 92821 + 7)
    W = W or round(R.uniform(17.0, 24.0), 1)
    D = D or round(R.uniform(14.0, 15.5), 1)
    floors = floors or R.choice([3, 3, 4, 4, 5])
    tint, accent, neon = R.choice(PALETTES) if palette is None else PALETTES[palette % len(PALETTES)]
    hname = R.choice(NAMES) if name is None else name
    P = plan_hotel(W, D, floors, R)
    ZE = zf_of(floors)
    parapet = 1.1
    S = "modern"
    shell, trim, roof = MB("DShell"), MB("DTrim"), MB("DRoof")
    deco = MB("DDeco")
    shell.tint(tint)
    lights = []
    frame = "Aluminum"
    lites = (0.8, 0.42)
    ng = 0.09
    lx0, lx1 = P.lob
    lc = W / 2

    # ---- exterior openings
    ops = {}

    def add(r, side, a, b, z0, z1, kind, **kw):
        o = Op(a, b, z0, z1, 0.0, kind, **kw)
        ops.setdefault((r.lvl, side), []).append(o)
        r.ops.append((side, a, b, z0, z1, kind))
        return o

    for r in P.rooms:
        zf = zf_of(r.lvl)
        ix0, iy0, ix1, iy1 = r.inner(W, D)
        for side in r.ext_sides(W, D):
            a0, a1 = (ix0, ix1) if side in "SN" else (iy0, iy1)
            L = a1 - a0
            c = (a0 + a1) * 0.5
            k = r.kind
            if r.lvl == 0:
                if k == "shop" and side == "S":
                    add(r, side, a0 + 0.35, a1 - 0.35, zf, zf + 3.4, "store", door_left=(r.x0 > 1e-6))
                elif r.name == "lobby" and side == "S":
                    add(r, side, c - 1.2, c + 1.2, zf, zf + 2.9, "lobbydoor")
                elif k in ("stock", "hall") and side == "N":
                    add(r, side, c - 0.5, c + 0.5, zf, zf + 2.2, "backdoor")
                elif k == "shop" and side in "EW" and L > 4:
                    add(r, side, c - 0.9, c + 0.9, zf + 1.0, zf + 2.8, "window")
                continue
            if k == "bed" and side in "SN":
                w = min(L - 1.0, 2.0)
                add(r, side, c - w / 2, c + w / 2, zf + 0.75, zf + 2.4, "window")
            elif k == "bed" and L > 2.0:
                add(r, side, c - 0.6, c + 0.6, zf + 0.75, zf + 2.4, "window")
            elif k == "bath" and L > 1.4:
                add(r, side, c - 0.35, c + 0.35, zf + 1.5, zf + 2.3, "window")
            elif r.name == "corridor":
                add(r, side, c - 0.45, c + 0.45, zf + 0.8, zf + 2.4, "window")

    # ---- exterior walls in level bands
    bands = []
    for side in ("S", "N", "W", "E"):
        F, L, conv = side_frame(side, W, D)
        for l in range(floors):
            z0 = 0.0 if l == 0 else zf_of(l)
            z1 = zf_of(l + 1) if l < floors - 1 else ZE + parapet
            os_ = []
            for o in ops.get((l, side), []):
                a, b = conv(o.a, o.b)
                os_.append(Op(a, b, o.z0, o.z1, 0.0, o.kind, **o.kw))
            wall(shell, F, L, z0, z1, 0.0, T, os_, "DecoStucco", "Paint")
            baseboards(trim, F, L, os_, zf_of(l), ["in"], T)
            bands.append((side, l, F, L, os_))
        # base course in the accent colour, racing stripes under the parapet
        ext = (-0.04, L + 0.04) if side in "SN" else (-T - 0.04, L + T + 0.04)
        deco.tint(accent)
        fbox(deco, F, ext[0], ext[1], -0.04, 0.0, 0.0, 0.35, "Paint")
        for k in range(3):
            z = ZE + 0.15 + k * 0.24
            fbox(deco, F, ext[0], ext[1], -0.03, 0.0, z, z + 0.08, "Paint")
        deco.tint(tint)
        fbox(deco, F, ext[0] - 0.06, ext[1] + 0.06, -0.1, 0.0, ZE - 0.2, ZE - 0.02, "DecoStucco")

    # ---- joinery + eyebrows over every upper window
    for side, l, F, L, os_ in bands:
        for o in os_:
            if o.kind == "store":
                storefront(trim, F, o, 0.12, frame, o.kw.get("door_left", True))
            elif o.kind == "lobbydoor":
                storefront(trim, F, Op(o.a, o.b, o.z0, o.z1 + 0.5, 0.0, "x"), 0.12, frame, True)
                storefront(trim, F, Op(o.a, o.b, o.z0, o.z1 + 0.5, 0.0, "x"), 0.12, frame, False)
            elif o.kind == "backdoor":
                fbox(trim, F, o.a, o.b, 0.12, 0.17, o.z0, o.z1, "Steel")
            else:
                window(trim, F, o, ng, frame, lites)
                if l > 0 or side != "S":
                    dpt = 0.55 if o.b - o.a > 1.0 else 0.4
                    deco.tint(tint)
                    fbox(deco, F, o.a - 0.3, o.b + 0.3, -dpt, 0.0, o.z1 + 0.12, o.z1 + 0.2, "DecoStucco")
                    deco.tint(accent)
                    fbox(deco, F, o.a - 0.3, o.b + 0.3, -dpt - 0.02, -dpt, o.z1 + 0.12, o.z1 + 0.2, "Paint")
                    deco.tint(tint)

    # ---- front composition
    zc = zf_of(1)
    # corner pilasters with flutes rising above the parapet
    for x0, x1 in ((-0.12, 0.7), (W - 0.7, W + 0.12)):
        deco.tint(tint)
        deco.box(x0, -0.18, 0.0, x1, 0.0, ZE + parapet + 0.7, "DecoStucco")
        deco.box(x0 - 0.05, -0.23, ZE + parapet + 0.7, x1 + 0.05, 0.05, ZE + parapet + 0.85, "DecoStucco")
        deco.tint(accent)
        for k in range(3):
            xf = x0 + 0.17 + k * 0.24
            deco.box(xf - 0.03, -0.2, zc, xf + 0.03, -0.18, ZE + parapet + 0.6, "Paint")
    # stepped ziggurat parapet around the fin
    deco.tint(tint)
    steps = [(3.6, 0.9), (2.4, 1.8), (1.3, 2.7)]
    for hw, dz in steps:
        deco.box(lc - hw, -0.02, ZE + parapet, lc + hw, T, ZE + parapet + dz, "DecoStucco")
        deco.tint(accent)
        deco.box(lc - hw - 0.04, -0.06, ZE + parapet + dz - 0.12, lc + hw + 0.04, T + 0.04, ZE + parapet + dz, "Paint")
        deco.tint(tint)
    # glass-block panels beside the lobby doors and a band over them
    for x in (lc - 2.5, lc + 1.55):
        deco.box(x, -0.04, 0.5, x + 0.95, 0.0, 3.3, "GlassBlock")
        deco.box(x - 0.05, -0.07, 0.45, x + 1.0, 0.0, 0.5, "DecoStucco")
        deco.box(x - 0.05, -0.07, 3.3, x + 1.0, 0.0, 3.35, "DecoStucco")
    # central fin carrying the name in vertical neon
    fd, fw = 1.35, 0.36
    zf0, zf1 = zc + 0.4, ZE + parapet + 3.9
    deco.tint(tint)
    deco.box(lc - fw / 2, -fd, zf0, lc + fw / 2, -0.02, zf1, "DecoStucco")
    deco.tint(accent)
    deco.box(lc - fw / 2 - 0.03, -fd - 0.03, zf1, lc + fw / 2 + 0.03, 0.0, zf1 + 0.18, "Paint")
    deco.box(lc - fw / 2 - 0.02, -fd - 0.02, zf0 - 0.15, lc + fw / 2 + 0.02, 0.0, zf0, "Paint")
    for hw, z in ((0.3, zf1 + 0.18), (0.18, zf1 + 0.5), (0.08, zf1 + 0.8)):
        deco.box(lc - hw, -fd * 0.5 - hw, z, lc + hw, -fd * 0.5 + hw, z + 0.32, "Paint")
    deco.tint((1, 1, 1))
    deco.box(lc - 0.02, -fd - 0.06, zf0 + 0.1, lc + 0.02, -fd, zf1 - 0.1, neon)
    signs = []
    n = len(hname)
    pitch = min(1.05, (zf1 - zf0 - 0.6) / n)
    for i, ch in enumerate(hname):
        z = zf1 - 0.45 - i * pitch
        for s in (-1, 1):
            signs.append(sign_text(coll, ch, (lc + s * (fw / 2 + 0.005), -fd * 0.5, z), pitch * 0.82, neon,
                                   f"Fin_{hname}_{i}_{s}_{seed}", rot_z=s * math.pi / 2, extrude=0.03))
    lights.append(((lc - 1.0, -fd * 0.5, (zf0 + zf1) / 2), 80.0, neon))
    lights.append(((lc + 1.0, -fd * 0.5, (zf0 + zf1) / 2), 80.0, neon))
    # ground canopy across the whole front with neon on its edge and the name on the fascia
    cz0, cz1 = 3.75, 4.2
    cd = 2.0
    deco.tint(tint)
    deco.box(-0.12, -cd, cz0, W + 0.12, 0.0, cz1, "DecoStucco", mats={"z-": "Paint"})
    deco.tint(accent)
    deco.box(-0.14, -cd - 0.03, cz1 - 0.12, W + 0.14, -cd + 0.1, cz1 + 0.02, "Paint")
    deco.tint((1, 1, 1))
    deco.box(0.0, -cd + 0.02, cz0 - 0.04, W, -cd + 0.06, cz0, neon)
    signs.append(sign_text(coll, f"HOTEL {hname}", (lc, -cd - 0.02, (cz0 + cz1) / 2 - 0.03), 0.3, neon,
                           f"Canopy_{hname}_{seed}", extrude=0.02))
    for k in range(max(2, int(W / 3.5))):
        x = (k + 0.5) * W / max(2, int(W / 3.5))
        deco.cyl(x, -cd * 0.5, 0.16, cz0 - 0.03, cz0, "LampWarm", 16)
        lights.append(((x, -cd * 0.5, cz0 - 0.15), 35.0, None))
    lights.append(((lc, -cd - 0.4, cz0), 40.0, neon))
    terrace(deco, coll, W, lc, R, accent, neon, lights)
    # street number
    signs.append(sign_text(coll, str(1000 + seed * 12), (lc + 1.75, -0.05, 3.55), 0.2, "Chrome", f"Num_{seed}", extrude=0.01))

    # ---- partitions
    build_partitions(shell, trim, P, zf_of, ceil_of, R, S)
    shell.tint((1, 1, 1))

    # ---- floors, slabs, stair
    xs0, xs1, yc1 = P.core
    cx0, cx1 = xs0 + TI * 0.5, xs1 - TI * 0.5
    y0 = yc1 + TI * 0.5 + 1.3
    shell.box(-0.05, -0.05, 0.0, W + 0.05, D + 0.05, FZ0 - 0.03, "Concrete")
    floor_mat = {"shop": "Terrazzo", "stock": "Concrete", "hall": "Carpet", "bed": "Carpet", "bath": "BathTile"}
    for r in P.rooms:
        zf = zf_of(r.lvl)
        x0 = T if r.x0 < 1e-6 else r.x0
        y0r = T if r.y0 < 1e-6 else r.y0
        x1 = W - T if r.x1 > W - 1e-6 else r.x1
        y1 = D - T if r.y1 > D - 1e-6 else r.y1
        if r.name == "stair":
            y1 = y0
        m = "Terrazzo" if r.name in ("lobby", "stair") else floor_mat.get(r.kind, "Carpet")
        shell.box(x0, y0r, zf - 0.03, x1, y1, zf, m)
    for l in range(floors - 1):
        z0, z1 = ceil_of(l), zf_of(l + 1) - 0.03
        rects = rsub([(T - 0.02, T - 0.02, W - T + 0.02, D - T + 0.02)], (cx0, y0, cx1, D))
        for a in rects:
            shell.box(a[0], a[1], z0, a[2], a[3], z1, "Concrete", mats={"z-": "DecoStucco", "x-": "Paint", "x+": "Paint", "y+": "Paint"})
    ztop = ceil_of(floors - 1)
    shell.box(T - 0.02, T - 0.02, ztop, W - T + 0.02, D - T + 0.02, ZE - 0.08, "Concrete", mats={"z-": "DecoStucco"})
    stair_core(trim, cx0, cx1, y0, D - T, floors)
    roofs.flat_roof(roof, 0.0, 0.0, W, D, ZE, T, parapet, R=R, coping="DecoStucco", hvac=False)
    roof_kit(roof, W, D, ZE, (cx0, cx1, y0), R, S, tint)

    obs = [shell.build(coll, bevel=0.012), trim.build(coll, bevel=0.004), roof.build(coll), deco.build(coll, bevel=0.006)]
    obs += signs
    obs += furnish.furnish(coll, P, S, R, zf_of, ceil_of, W, D)
    info = dict(W=W, D=D, floors=floors, ZE=ZE, style="deco", width=W, lobby_x=lc, name=hname, tint=tint, accent=accent,
                neon=neon, fin=(lc, -fd, zf0, zf1), porch=PORCH, canopy=(cd, cz0, cz1), core=(cx0, cx1, y0),
                rooms=[dict(kind=r.kind, name=r.name, lvl=r.lvl, inner=r.inner(W, D), zf=zf_of(r.lvl), ceil=ceil_of(r.lvl),
                            shop=getattr(r, "shop", None), ops=list(r.ops)) for r in P.rooms])
    return obs, lights, info
