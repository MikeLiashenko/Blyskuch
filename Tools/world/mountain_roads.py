"""Mountain road routing: least-cost paths over the terrain with a grade limit.

Roads in the mountains are authored as a few waypoints (layout.MOUNTAIN_ROADS, layout.ROUTED); between two waypoints
the course is the cheapest path on a 32 m grid with 16 move directions, where the cost of a move grows with its
grade (hard above ~12 %) and with the steepness of the slope it crosses. On slopes steeper than the limit the cheapest
way up is a zig-zag, so serpentines and hairpins appear by themselves. The path is then simplified so build_road
(chaikin + 8 m resample) turns it into smooth curves.

    route(T, pts_m, max_grade=0.09) -> [(x, y), ...] in metres
"""
import math

import numpy as np
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

import layout as L

CELL = 60.0
MOVES = [(0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1),
         (1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)]


def _grid(T, x0, y0, x1, y1):
    """Heights (smoothed a little: the road follows the landform, not every rock) on a CELL grid over the box."""
    xs = np.arange(x0, x1 + CELL, CELL)
    ys = np.arange(y0, y1 + CELL, CELL)
    yy, xx = np.meshgrid(ys, xs, indexing="ij")
    h = T.height(xx.ravel(), yy.ravel()).reshape(yy.shape).astype(np.float64)
    return xs, ys, ndi.gaussian_filter(h, 0.6)


def _dp(P, tol):
    """Douglas-Peucker simplification."""
    if len(P) < 3:
        return P
    a, b = P[0], P[-1]
    ab = b - a
    n = np.hypot(*ab)
    if n < 1e-9:
        d = np.hypot(*(P - a).T)
    else:
        d = np.abs(ab[0] * (P[:, 1] - a[1]) - ab[1] * (P[:, 0] - a[0])) / n
    i = int(np.argmax(d))
    if d[i] <= tol:
        return np.array([a, b])
    return np.concatenate([_dp(P[:i + 1], tol)[:-1], _dp(P[i:], tol)])


def route_leg(T, a, b, max_grade=0.10, margin=1800.0):
    """Cheapest course from a to b. The search state is (cell, heading): a move may turn at most 90 degrees and
    every turn costs (sharp turns a lot), so the road runs in long legs and only zig-zags with real hairpins
    where the slope is too steep for the grade limit."""
    x0, x1 = min(a[0], b[0]) - margin, max(a[0], b[0]) + margin
    y0, y1 = min(a[1], b[1]) - margin, max(a[1], b[1]) + margin
    xs, ys, h = _grid(T, x0, y0, x1, y1)
    ny, nx = h.shape
    nd = len(MOVES)
    gy, gx = np.gradient(h, CELL)
    slope = np.hypot(gx, gy)
    sea = h < 0.6
    idx = np.arange(ny * nx).reshape(ny, nx)
    heading = [math.atan2(di, dj) for di, dj in MOVES]
    # cost of each move direction from every cell (inf where it leaves the grid)
    move_cost = np.full((nd, ny, nx), np.inf)
    for k, (di, dj) in enumerate(MOVES):
        i0, i1 = max(0, -di), ny - max(0, di)
        j0, j1 = max(0, -dj), nx - max(0, dj)
        length = CELL * math.hypot(di, dj)
        dz = h[i0 + di:i1 + di, j0 + dj:j1 + dj] - h[i0:i1, j0:j1]
        g = np.abs(dz) / length
        cross = 0.5 * (slope[i0:i1, j0:j1] + slope[i0 + di:i1 + di, j0 + dj:j1 + dj])
        c = length * (1.0 + 2.5 * g + 500.0 * np.maximum(0.0, g - max_grade) ** 2
                      + 1.2 * np.maximum(0.0, cross - 0.35))
        c = np.where(g > max_grade + 0.06, c * 25.0, c)
        c = np.where(sea[i0:i1, j0:j1] | sea[i0 + di:i1 + di, j0 + dj:j1 + dj], c * 200.0, c)
        move_cost[k, i0:i1, j0:j1] = c
    rows, cols, costs = [], [], []
    for kin in range(nd):
        for kout, (di, dj) in enumerate(MOVES):
            turn = abs((heading[kout] - heading[kin] + math.pi) % (2 * math.pi) - math.pi)
            if turn > math.radians(91):
                continue
            tc = 90.0 * (turn / math.radians(45)) ** 2
            c = move_cost[kout]
            ok = np.isfinite(c)
            src = idx[ok]
            ii, jj = np.nonzero(ok)
            dst = idx[ii + di, jj + dj]
            rows.append(src * nd + kin)
            cols.append(dst * nd + kout)
            costs.append(c[ok] + tc)
    n = ny * nx * nd
    G = coo_matrix((np.concatenate(costs), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()
    del rows, cols, costs, move_cost

    def cell(p):
        j = int(round((p[0] - xs[0]) / CELL))
        i = int(round((p[1] - ys[0]) / CELL))
        return int(idx[min(max(i, 0), ny - 1), min(max(j, 0), nx - 1)])

    s, t = cell(a), cell(b)
    dist, pred, _src = dijkstra(G, directed=True, indices=[s * nd + k for k in range(nd)], return_predecessors=True,
                                min_only=True)
    ends = [t * nd + k for k in range(nd)]
    e = min(ends, key=lambda q: dist[q])
    if not np.isfinite(dist[e]):
        return np.array([a, b])
    path = [e]
    while pred[path[-1]] >= 0:
        path.append(int(pred[path[-1]]))
    path.reverse()
    cells = []
    for q in path:
        c = q // nd
        if not cells or cells[-1] != c:
            cells.append(c)
    P = np.array([(xs[c % nx], ys[c // nx]) for c in cells], np.float64)
    P[0], P[-1] = a, b
    return _dp(P, 14.0)


def route(T, pts_m, max_grade=0.10):
    pts = np.asarray(pts_m, np.float64)
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        leg = route_leg(T, a, b, max_grade)
        out.extend(leg[1:])
    return np.array(out)


def grade_stats(T, P):
    """(length m, max grade over 200 m windows) of a routed polyline, for the log."""
    seg = np.hypot(*np.diff(P, axis=0).T)
    s = np.concatenate([[0], np.cumsum(seg)])
    n = max(2, int(s[-1] / 20.0))
    ss = np.linspace(0, s[-1], n)
    x, y = np.interp(ss, s, P[:, 0]), np.interp(ss, s, P[:, 1])
    z = T.height(x, y)
    k = 10
    g = np.abs(z[k:] - z[:-k]) / (ss[k:] - ss[:-k]) if n > k else np.zeros(1)
    return float(s[-1]), float(g.max()) if len(g) else 0.0


def routed_roads(T):
    """(name, pts_km, type) for the mountain roads and the routed parts of authored roads."""
    out = []
    for name, pts, rt in L.MOUNTAIN_ROADS:
        P = route(T, np.array(pts) * 1000.0)
        out.append((name, P / 1000.0, rt))
    return out


def reroute_authored(T, name, pts_km):
    """Authored road with its ROUTED waypoint spans replaced by terrain-routed courses (pts in km)."""
    spans = L.ROUTED.get(name)
    if not spans:
        return pts_km
    pts = np.array(pts_km) * 1000.0
    out, i = [pts[0]], 0
    for a, b in spans:
        out.extend(pts[i + 1:a + 1])
        leg = route(T, [pts[a], pts[b]])
        out.extend(leg[1:])
        i = b
    out.extend(pts[i + 1:])
    return [tuple(p) for p in np.array(out) / 1000.0]
