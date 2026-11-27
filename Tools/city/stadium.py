"""Stadium: superellipse bowl with lower tier, suite ring, upper tier, cantilever roof with light bars,
finned facade, pitch with markings and goals, hanging scoreboards, entrance plaza.

Local frame: pitch centre at the origin, long axis along x.
"""
import math

import bpy
from mathutils import Vector

import mats
from block import sign_text
from kit import MB

A0, B0 = 62.0, 41.0       # pitch + run-off half sizes
NSE = 3.0                 # superellipse exponent
N = 192                   # ring segments


def make_mats():
    mats.plain("Turf", (0.16, 0.36, 0.09), rough=0.85, bump=0.25, bump_scale=300.0)
    mats.plain("Net", (0.95, 0.95, 0.95), rough=0.6)


def ring_pt(t, d, z):
    c, s = math.cos(t), math.sin(t)
    e = 2.0 / NSE
    x = math.copysign(abs(c) ** e, c) * (A0 + d)
    y = math.copysign(abs(s) ** e, s) * (B0 + d)
    return Vector((x, y, z))


def ts():
    return [2 * math.pi * k / N for k in range(N)]


def band(mb, d0, z0, d1, z1, mat, skip=None, tint_fn=None):
    """Ring surface from (d0, z0) to (d1, z1); faces CCW outward/up."""
    T = ts()
    for k in range(N):
        if skip and skip(k):
            continue
        t0, t1 = T[k], T[(k + 1) % N]
        if tint_fn:
            mb.tint(tint_fn(k))
        mb.face([ring_pt(t0, d0, z0), ring_pt(t1, d0, z0), ring_pt(t1, d1, z1), ring_pt(t0, d1, z1)], mat)
    mb.tint((1, 1, 1))


def tier(mb, d_start, z_start, rows, tread, riser, seat_col, aisle_every=12):
    """Stepped seating: per row a riser, a tread and a seat-back strip; aisles get no seat strip."""
    def col(k):
        sec = (k // aisle_every) % 8
        return (0.85, 0.6, 0.05) if sec == 3 else seat_col
    for i in range(rows):
        d0 = d_start + i * tread
        z0 = z_start + i * riser
        band(mb, d0, z0, d0, z0 + riser, "Concrete")                          # riser
        band(mb, d0, z0 + riser, d0 + tread, z0 + riser, "Concrete")         # tread
        # seat pans + backs as continuous strips with aisle gaps
        aisle = (lambda k: k % aisle_every == 0)
        band(mb, d0 + 0.3, z0 + riser + 0.42, d0 + 0.62, z0 + riser + 0.45, "Plastic", skip=aisle, tint_fn=col)
        band(mb, d0 + 0.62, z0 + riser + 0.42, d0 + 0.7, z0 + riser + 0.85, "Plastic", skip=aisle, tint_fn=col)
    return d_start + rows * tread, z_start + rows * riser


def pitch(mb):
    L, W = 105.0, 68.0
    # mowing stripes
    for k in range(18):
        x0 = -A0 + k * (2 * A0 / 18)
        mb.tint((1.0, 1.0, 1.0) if k % 2 else (0.8, 0.86, 0.78))
        mb.box(x0, -B0, -0.05, x0 + 2 * A0 / 18, B0, 0.0, "Turf")
    mb.tint((1, 1, 1))
    lw, z = 0.12, 0.004

    def line(x0, y0, x1, y1):
        mb.box(min(x0, x1) - lw / 2, min(y0, y1) - lw / 2, 0.0, max(x0, x1) + lw / 2, max(y0, y1) + lw / 2, z, "Paint")

    def arc(cx, cy, r, a0, a1, n=48):
        for k in range(n):
            u0, u1 = a0 + (a1 - a0) * k / n, a0 + (a1 - a0) * (k + 1) / n
            p = [Vector((cx + (r - lw / 2) * math.cos(u0), cy + (r - lw / 2) * math.sin(u0), z)),
                 Vector((cx + (r + lw / 2) * math.cos(u0), cy + (r + lw / 2) * math.sin(u0), z)),
                 Vector((cx + (r + lw / 2) * math.cos(u1), cy + (r + lw / 2) * math.sin(u1), z)),
                 Vector((cx + (r - lw / 2) * math.cos(u1), cy + (r - lw / 2) * math.sin(u1), z))]
            mb.face(p[::-1], "Paint")
    hl, hw = L / 2, W / 2
    line(-hl, -hw, hl, -hw)
    line(-hl, hw, hl, hw)
    line(-hl, -hw, -hl, hw)
    line(hl, -hw, hl, hw)
    line(0, -hw, 0, hw)
    arc(0, 0, 9.15, 0, 2 * math.pi, 64)
    mb.cyl(0, 0, 0.2, 0.0, z, "Paint", 12)
    for s in (-1, 1):
        xb = s * hl
        line(xb, -20.16, xb - s * 16.5, -20.16)
        line(xb, 20.16, xb - s * 16.5, 20.16)
        line(xb - s * 16.5, -20.16, xb - s * 16.5, 20.16)
        line(xb, -9.16, xb - s * 5.5, -9.16)
        line(xb, 9.16, xb - s * 5.5, 9.16)
        line(xb - s * 5.5, -9.16, xb - s * 5.5, 9.16)
        mb.cyl(xb - s * 11.0, 0, 0.15, 0.0, z, "Paint", 12)
        a = math.acos(5.5 / 9.15)
        if s > 0:
            arc(xb - 11.0, 0, 9.15, math.pi - a, math.pi + a, 24)
        else:
            arc(xb + 11.0, 0, 9.15, -a, a, 24)
        # goal: posts, crossbar, net frame + mesh panels
        for y in (-3.66, 3.66):
            mb.tube([Vector((xb, y, 0.0)), Vector((xb, y, 2.44))], [0.06, 0.06], "PanelWhite", 10)
            mb.tube([Vector((xb + s * 2.0, y, 0.0)), Vector((xb + s * 1.2, y, 2.3))], [0.02, 0.02], "Steel", 6)
        mb.tube([Vector((xb, -3.72, 2.44)), Vector((xb, 3.72, 2.44))], [0.06, 0.06], "PanelWhite", 10)
        mb.tube([Vector((xb + s * 1.2, -3.66, 2.3)), Vector((xb + s * 1.2, 3.66, 2.3))], [0.02, 0.02], "Steel", 6)
        for k in range(13):
            y = -3.66 + k * 7.32 / 12
            mb.tube([Vector((xb, y, 2.44)), Vector((xb + s * 1.2, y, 2.3)), Vector((xb + s * 2.0, y, 0.0))], [0.008] * 3, "Net", 3, cap=False)
        for k in range(8):
            zz = 0.3 * k
            xx = xb + s * (2.0 - 0.8 * zz / 2.3)
            mb.tube([Vector((xx, -3.66, zz)), Vector((xx, 3.66, zz))], [0.008, 0.008], "Net", 3, cap=False)
        # corner flags
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.tube([Vector((sx * hl, sy * hw, 0)), Vector((sx * hl, sy * hw, 1.5))], [0.015, 0.015], "PanelWhite", 6)
            mb.tint((0.95, 0.6, 0.05))
            mb.box(sx * hl - 0.005, sy * hw, 1.2, sx * hl + 0.005, sy * hw + 0.35 * sy, 1.48, "Paint")
            mb.tint((1, 1, 1))
    # benches + ad boards along the touchline
    for s in (-1, 1):
        mb.tint((0.05, 0.12, 0.35))
        for k in range(int(2 * A0 / 6.0)):
            x = -A0 + 1.0 + k * 6.0
            mb.box(x, s * (hw + 4.0), 0.0, x + 5.8, s * (hw + 4.0) + s * 0.12, 0.9, "Screen" if k % 2 else "LightPanel")
        mb.tint((1, 1, 1))
        for bx in (-12.0, 12.0):
            mb.box(bx - 4.0, s * (hw + 6.0), 0.0, bx + 4.0, s * (hw + 7.6), 0.06, "Concrete")
            mb.box(bx - 4.0, s * (hw + 7.4), 0.0, bx + 4.0, s * (hw + 7.6), 2.2, "Glass")
            mb.box(bx - 4.0, s * (hw + 6.0), 2.2, bx + 4.0, s * (hw + 7.6), 2.3, "Glass")
            mb.tint((0.05, 0.12, 0.35))
            for k in range(10):
                mb.box(bx - 3.8 + k * 0.78, s * (hw + 6.9), 0.4, bx - 3.2 + k * 0.78, s * (hw + 7.35), 1.2, "Leather")
            mb.tint((1, 1, 1))


def build(coll, seed=1):
    make_mats()
    obs, lights = [], []
    navy = (0.04, 0.1, 0.32)
    bw = MB("Bowl")
    # pitch-side wall + perimeter track
    band(bw, 0.0, 0.0, 4.0, 0.0, "Concrete")
    band(bw, 4.0, 0.0, 4.0, 1.5, "PanelWhite")
    d1, z1 = tier(bw, 4.0, 1.5, 26, 0.85, 0.42, navy)
    # suite ring: glass front, slab, fascia band with LED ribbon
    band(bw, d1, z1, d1 + 2.0, z1, "Concrete")
    band(bw, d1 + 2.0, z1, d1 + 2.0, z1 + 1.1, "Glass")
    band(bw, d1 + 2.0, z1 + 1.1, d1 + 2.0, z1 + 4.0, "Glass")
    band(bw, d1 + 1.4, z1 + 4.0, d1 + 1.4, z1 + 5.6, "Screen", tint_fn=lambda k: (1, 1, 1))
    band(bw, d1 + 1.4, z1 + 5.6, d1 + 3.0, z1 + 5.6, "Concrete")
    band(bw, d1 + 1.4, z1 + 5.2, d1 + 1.4, z1 + 5.25, "LightPanel")
    d2, z2 = tier(bw, d1 + 3.0, z1 + 5.6, 24, 0.8, 0.5, navy)
    # top back wall
    band(bw, d2, z2, d2, z2 + 3.0, "Concrete")
    # upper tier underside (seen from the concourse) + suite back wall
    band(bw, d2 + 0.2, z2 + 3.0, d1 + 3.0, z1 + 4.6, "Concrete")
    band(bw, d1 + 3.0, z1 + 4.6, d1 + 3.0, 0.0, "Concrete")
    # lower tier underside
    band(bw, d1, z1, d1 + 3.0, 0.0, "Concrete")
    obs.append(bw.build(coll, recalc=False))
    # facade: dark glazing ring + white fins, concourse colonnade, entrance letters
    fc = MB("Facade")
    dF = d2 + 1.6
    band(fc, dF, 0.0, dF, z2 + 3.0, "Spandrel")
    T = ts()
    for k in range(0, N, 2):
        t = T[k]
        p0 = ring_pt(t, dF + 0.1, 0.0)
        dirn = (ring_pt(t, dF + 1.0, 0.0) - ring_pt(t, dF, 0.0)).normalized()
        side = Vector((-dirn.y, dirn.x, 0.0)) * 0.25
        base_o = ring_pt(t, dF + 1.2, 0.0)
        top_o = ring_pt(t, dF + 2.6, z2 + 6.0)
        q = [p0 - side, p0 + side, base_o + side, base_o - side]
        r = [ring_pt(t, dF + 0.1, z2 + 6.0) - side, ring_pt(t, dF + 0.1, z2 + 6.0) + side, top_o + side, top_o - side]
        for i in range(4):
            j = (i + 1) % 4
            fc.face([q[i], q[j], r[j], r[i]], "PanelWhite")
        fc.face(r, "PanelWhite")
    # roof: cantilever ring from the facade over the upper tier, light bar on the inner edge
    rf = MB("Roof")
    dR0, dR1 = d1 - 2.0, dF + 3.0
    zR0, zR1 = z2 + 10.0, z2 + 7.0
    band(rf, dR0, zR0, dR1, zR1, "PanelWhite")
    band(rf, dR1, zR1 - 1.4, dR0, zR0 - 1.4, "Galv")
    band(rf, dR0, zR0 - 1.4, dR0, zR0, "PanelWhite")
    band(rf, dR1, zR1, dR1, zR1 - 1.4, "PanelWhite")
    band(rf, dR0 + 0.3, zR0 - 1.45, dR0 + 1.4, zR0 - 1.5, "LightPanel", skip=lambda k: k % 3 == 0)
    # roof trusses
    for k in range(0, N, 6):
        t = T[k]
        a, b = ring_pt(t, dR0 + 0.5, zR0 - 1.4), ring_pt(t, dR1 - 0.5, zR1 - 1.4)
        rf.tube([a, b], [0.25, 0.25], "Steel", 6)
        rf.tube([ring_pt(t, dR0 + 8.0, zR0 - 1.4 - 0.3), ring_pt(t, d2 + 0.5, z2 + 3.0)], [0.35, 0.35], "Steel", 8)
    obs.append(fc.build(coll, recalc=False))
    obs.append(rf.build(coll, recalc=False))
    pm = MB("Pitch")
    pitch(pm)
    obs.append(pm.build(coll, recalc=False))
    # hanging scoreboards at both ends under the roof
    sb = MB("Scoreboards")
    texts = []
    for s in (-1, 1):
        x = s * (A0 + d1)
        z0 = z2 - 4.0
        sb.box(x - 0.6 if s > 0 else x, -13.0, z0, x if s > 0 else x + 0.6, 13.0, z0 + 9.0, "BlackGloss")
        sb.box(x - 0.62 if s > 0 else x + 0.6, -12.6, z0 + 0.4, x - 0.6 if s > 0 else x + 0.62, 12.6, z0 + 8.6, "Screen")
        for yy in (-8.0, 8.0):
            sb.box(x - 0.1, yy - 0.1, z0 + 9.0, x + 0.1, yy + 0.1, zR0 - 1.4, "Steel")
        xt = x - 0.64 if s > 0 else x + 0.64
        rz = -math.pi / 2 if s > 0 else math.pi / 2
        texts.append(sign_text(coll, "STORMCREST  2 : 1  VISITORS", (xt, 0.0, z0 + 6.2), 1.5, "LampWarm", f"Score{s}a", rot_z=rz, extrude=0.01))
        texts.append(sign_text(coll, "2ND HALF   67:12", (xt, 0.0, z0 + 3.4), 1.4, "NeonGreen", f"Score{s}b", rot_z=rz, extrude=0.01))
        texts.append(sign_text(coll, "WELCOME STORM CHASERS", (xt, 0.0, z0 + 1.3), 0.9, "NeonYellow", f"Score{s}c", rot_z=rz, extrude=0.01))
    obs.append(sb.build(coll))
    obs += texts
    # big letters on the front facade
    obs.append(sign_text(coll, "STORMCREST STADIUM", (0.0, -(B0 + dF + 0.35), z2 - 2.0), 4.2, "SignWhite", "StadiumName", extrude=0.25))
    # concourse lights + pitch-side warm fill (golden hour)
    for k in range(0, N, 16):
        p = ring_pt(T[k], d1 + 2.0, 4.0)
        lights.append(((p.x, p.y, p.z), 600.0))
    info = dict(d1=d1, z1=z1, d2=d2, z2=z2, dF=dF, roof=(dR0, zR0, dR1, zR1))
    return obs, lights, info
