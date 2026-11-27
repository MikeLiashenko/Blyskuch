"""Road graph for the in-game navigator and the pedestrians: Content/WorldData/Roads.bin from RawAssets/World/city.json.

Every road polyline is thinned to nodes about 20 m apart, consecutive nodes are linked, and roads are joined where an
end of one road meets another road (T and four-way junctions) or where two roads touch at grade (bridges and tunnels
only join at their ends).

  python Tools/world/gen_roadgraph.py

Roads.bin (little endian):
  "BRDG" u32 version=1, u32 nodes, u32 edges
  nodes: f32 x, f32 y, f32 z (m, world), u8 width m, u8 sidewalk dm, u8 type (0 street 1 arterial 2 rural 3 highway),
         u8 flags (1 town, 2 bridge, 4 tunnel)
  edges: u32 a, u32 b
"""
import json
import os
import struct

import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
STEP = 20.0
TYPES = {"street": 0, "arterial": 1, "rural": 2, "highway": 3}


def main():
    city = json.load(open(os.path.join(ROOT, "RawAssets", "World", "city.json"), encoding="utf-8"))
    X, Y, Z, W, SW, TY, FL, ROAD = [], [], [], [], [], [], [], []
    edges = []
    ends = []        # node index of each road end
    for ri, r in enumerate(city["roads"]):
        x, y, z = np.array(r["x"]), np.array(r["y"]), np.array(r["z"])
        br, tu = np.array(r["bridge"], bool), np.array(r["tunnel"], bool)
        if len(x) < 2:
            continue
        s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
        n = max(1, int(round(s[-1] / STEP)))
        keep = np.unique(np.searchsorted(s, np.linspace(0, s[-1], n + 1)).clip(0, len(x) - 1))
        # keep the ends of bridges and tunnels so structures stay flagged right
        chg = np.nonzero(np.diff(br.astype(int)) | np.diff(tu.astype(int)))[0]
        keep = np.unique(np.concatenate([keep, chg, chg + 1, [0, len(x) - 1]]))
        base = len(X)
        for k in keep:
            X.append(x[k]); Y.append(y[k]); Z.append(z[k])
            W.append(min(255, int(round(r["width"]))))
            # town streets get their sidewalks from the block rings (town_mesh.SIDEWALK = 3.5 m)
            sw = r.get("sidewalk", 0.0) or (3.5 if r.get("town") and r["type"] in ("street", "arterial") else 0.0)
            SW.append(min(255, int(round(sw * 10))))
            TY.append(TYPES.get(r["type"], 0))
            FL.append((1 if r.get("town") else 0) | (2 if br[k] else 0) | (4 if tu[k] else 0))
            ROAD.append(ri)
        for k in range(len(keep) - 1):
            edges.append((base + k, base + k + 1))
        ends += [base, base + len(keep) - 1]
    P = np.c_[X, Y]
    Zs, FL, ROAD = np.array(Z), np.array(FL), np.array(ROAD)
    tree = cKDTree(P)
    # junctions: each road end to the nearest node of another road (within half the wider road + a margin)
    joined = 0
    for e in ends:
        cand = tree.query_ball_point(P[e], 22.0)
        best, bd = -1, 1e9
        for c in cand:
            if ROAD[c] == ROAD[e] or abs(Zs[c] - Zs[e]) > 4.0:
                continue
            d = np.hypot(*(P[c] - P[e]))
            if d < bd:
                best, bd = c, d
        if best >= 0:
            edges.append((e, best))
            joined += 1
    # at-grade crossings in the middle of roads
    flat = (FL & 6) == 0
    for a, b in tree.query_pairs(6.0):
        if ROAD[a] != ROAD[b] and flat[a] and flat[b] and abs(Zs[a] - Zs[b]) < 2.0:
            edges.append((a, b))
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    nn = len(P)
    # pieces left over (a road whose end stops short of the next road, a town joined only by a bridge): link each
    # one to the nearest node outside it, if that is close
    for _it in range(4):
        E = np.unique(np.sort(np.array(edges, np.uint32), axis=1), axis=0)
        nc, lab = connected_components(coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(nn, nn)), directed=False)
        cnt = np.bincount(lab)
        main = int(np.argmax(cnt))
        added = 0
        for c in np.nonzero(cnt < cnt[main])[0]:
            inside = np.nonzero(lab == c)[0]
            outside = lab != c
            # nearest outside node to any of the component's nodes
            d, j = tree.query(P[inside], k=12, distance_upper_bound=160.0)
            best = None
            for row in range(len(inside)):
                for dd, jj in zip(d[row], j[row]):
                    if np.isfinite(dd) and outside[jj] and (best is None or dd < best[0]):
                        best = (dd, inside[row], jj)
            if best:
                edges.append((best[1], best[2]))
                added += 1
        if not added:
            break
    E = np.unique(np.sort(np.array(edges, np.uint32), axis=1), axis=0)
    nc, lab = connected_components(coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(nn, nn)), directed=False)
    big = np.bincount(lab).max()
    print(f"nodes {nn}, edges {len(E)}, end joins {joined}/{len(ends)}, components {nc}, largest {big / nn:.1%}")
    out = os.path.join(ROOT, "Content", "WorldData", "Roads.bin")
    with open(out, "wb") as f:
        f.write(b"BRDG" + struct.pack("<III", 1, nn, len(E)))
        rec = np.zeros(nn, dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("w", "u1"), ("sw", "u1"), ("t", "u1"), ("f", "u1")])
        rec["x"], rec["y"], rec["z"] = X, Y, Z
        rec["w"], rec["sw"], rec["t"], rec["f"] = W, SW, TY, FL
        f.write(rec.tobytes())
        f.write(E.astype("<u4").tobytes())
    print("wrote", out, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()
