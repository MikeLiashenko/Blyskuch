"""Terrain erosion kernels (numba).

stream_power   - uplift + fluvial incision (Braun & Willett 2013 implicit scheme) with hillslope diffusion.
                 Produces dendritic valleys and realistic mountain ranges of similar peak heights.
droplets       - particle hydraulic erosion (gullies, sediment fans) for the medium scale.
thermal        - talus-angle relaxation (scree slopes, sharp ridges).
All work on float32 height grids in metres; `dx` is the cell size in metres.
"""
import math

import numpy as np
from numba import njit

D8X = np.array([1, 1, 0, -1, -1, -1, 0, 1], np.int64)
D8Y = np.array([0, 1, 1, 1, 0, -1, -1, -1], np.int64)
D8L = np.array([1.0, 1.4142135, 1.0, 1.4142135, 1.0, 1.4142135, 1.0, 1.4142135])


@njit(cache=True)
def _heap_push(hk, hi, n, key, idx):
    i = n
    hk[i] = key
    hi[i] = idx
    while i > 0:
        p = (i - 1) >> 1
        if hk[p] <= hk[i]:
            break
        hk[p], hk[i] = hk[i], hk[p]
        hi[p], hi[i] = hi[i], hi[p]
        i = p
    return n + 1


@njit(cache=True)
def _heap_pop(hk, hi, n):
    key, idx = hk[0], hi[0]
    n -= 1
    hk[0] = hk[n]
    hi[0] = hi[n]
    i = 0
    while True:
        l = 2 * i + 1
        if l >= n:
            break
        c = l
        if l + 1 < n and hk[l + 1] < hk[l]:
            c = l + 1
        if hk[i] <= hk[c]:
            break
        hk[c], hk[i] = hk[i], hk[c]
        hi[c], hi[i] = hi[i], hi[c]
        i = c
    return key, idx, n


@njit(cache=True)
def fill_and_route(h, base, eps):
    """Priority-flood from base-level cells (base==True, e.g. sea). Raises pits by eps per step so
    everything drains. Returns (receiver index, stack order from base outward)."""
    H, W = h.shape
    N = H * W
    hf = h.ravel()
    bf = base.ravel()
    rec = np.full(N, -1, np.int64)
    stack = np.empty(N, np.int64)
    done = np.zeros(N, np.bool_)
    hk = np.empty(N, np.float64)
    hi = np.empty(N, np.int64)
    n = 0
    for i in range(N):
        y = i // W
        x = i - y * W
        if bf[i] or x == 0 or y == 0 or x == W - 1 or y == H - 1:
            n = _heap_push(hk, hi, n, hf[i], i)
            done[i] = True
            rec[i] = i
    s = 0
    while n > 0:
        key, i, n = _heap_pop(hk, hi, n)
        stack[s] = i
        s += 1
        y = i // W
        x = i - y * W
        for k in range(8):
            nx = x + D8X[k]
            ny = y + D8Y[k]
            if nx < 0 or ny < 0 or nx >= W or ny >= H:
                continue
            j = ny * W + nx
            if done[j]:
                continue
            done[j] = True
            if hf[j] <= hf[i] + eps:
                hf[j] = hf[i] + eps
            n = _heap_push(hk, hi, n, hf[j], j)
    # steepest-descent receivers on the filled surface
    for i in range(N):
        if rec[i] == i:
            continue
        y = i // W
        x = i - y * W
        best = 0.0
        r = -1
        for k in range(8):
            nx = x + D8X[k]
            ny = y + D8Y[k]
            if nx < 0 or ny < 0 or nx >= W or ny >= H:
                continue
            j = ny * W + nx
            sl = (hf[i] - hf[j]) / D8L[k]
            if sl > best:
                best = sl
                r = j
        if r < 0:
            # flat after filling: pick any lower-or-equal neighbour that is earlier in the flood
            for k in range(8):
                nx = x + D8X[k]
                ny = y + D8Y[k]
                if nx < 0 or ny < 0 or nx >= W or ny >= H:
                    continue
                j = ny * W + nx
                if hf[j] < hf[i] or (hf[j] == hf[i] and j != i):
                    r = j
                    break
        rec[i] = r if r >= 0 else i
    # stack must list receivers before donors: rebuild via donor lists
    ndon = np.zeros(N, np.int64)
    for i in range(N):
        if rec[i] != i:
            ndon[rec[i]] += 1
    off = np.zeros(N + 1, np.int64)
    for i in range(N):
        off[i + 1] = off[i] + ndon[i]
    don = np.empty(off[N], np.int64)
    fillc = np.zeros(N, np.int64)
    for i in range(N):
        r = rec[i]
        if r != i:
            don[off[r] + fillc[r]] = i
            fillc[r] += 1
    s = 0
    q = np.empty(N, np.int64)
    for i in range(N):
        if rec[i] == i:
            q[s] = i
            s += 1
    head = 0
    while head < s:
        i = q[head]
        head += 1
        for t in range(off[i], off[i + 1]):
            q[s] = don[t]
            s += 1
    return rec, q[:s]


@njit(cache=True)
def drainage_area(rec, stack, N, cell_area, rain):
    A = np.empty(N, np.float64)
    for i in range(N):
        A[i] = cell_area * rain[i]
    for t in range(stack.shape[0] - 1, -1, -1):
        i = stack[t]
        r = rec[i]
        if r != i:
            A[r] += A[i]
    return A


@njit(cache=True)
def stream_power_step(h, rec, stack, A, uplift, K, m, dt, dx, W, fixed):
    hf = h.ravel()
    uf = uplift.ravel()
    ff = fixed.ravel()
    for t in range(stack.shape[0]):
        i = stack[t]
        if ff[i]:
            continue
        hf[i] += uf[i] * dt
        r = rec[i]
        if r == i:
            continue
        yi = i // W
        yr = r // W
        d = dx * (1.4142135 if (yi != yr and (i - yi * W) != (r - yr * W)) else 1.0)
        F = K * dt * A[i] ** m / d
        hf[i] = (hf[i] + F * hf[r]) / (1.0 + F)


@njit(cache=True)
def diffuse(h, kappa, dt, dx, fixed):
    H, W = h.shape
    out = h.copy()
    c = kappa * dt / (dx * dx)
    if c > 0.24:
        c = 0.24
    for y in range(1, H - 1):
        for x in range(1, W - 1):
            if fixed[y, x]:
                continue
            out[y, x] = h[y, x] + c * (h[y - 1, x] + h[y + 1, x] + h[y, x - 1] + h[y, x + 1] - 4 * h[y, x])
    return out


def stream_power(h, uplift, sea, iters, K, m, dt, dx, kappa, rain=None, log=None):
    """Run uplift + fluvial erosion. sea: bool mask of base-level cells (kept fixed)."""
    h = h.astype(np.float64).copy()
    H, W = h.shape
    rain = np.ones(H * W) if rain is None else rain.astype(np.float64).ravel()
    fixed = sea.astype(np.bool_)
    for it in range(iters):
        hw = h.copy()
        rec, stack = fill_and_route(hw, fixed, 1e-3)
        A = drainage_area(rec, stack, H * W, dx * dx, rain)
        stream_power_step(h, rec, stack, A, uplift, K, m, dt, dx, W, fixed)
        if kappa > 0:
            h = diffuse(h, kappa, dt, dx, fixed)
        if log and (it % 20 == 0 or it == iters - 1):
            log(f"  stream power {it + 1}/{iters} max {h.max():.1f}")
    return h.astype(np.float32), A.reshape(H, W).astype(np.float32)


@njit(cache=True)
def _bilinear(h, x, y):
    H, W = h.shape
    xi = int(x)
    yi = int(y)
    if xi < 0:
        xi = 0
    if yi < 0:
        yi = 0
    if xi > W - 2:
        xi = W - 2
    if yi > H - 2:
        yi = H - 2
    fx = x - xi
    fy = y - yi
    a = h[yi, xi]
    b = h[yi, xi + 1]
    c = h[yi + 1, xi]
    d = h[yi + 1, xi + 1]
    hgt = a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy
    gx = (b - a) * (1 - fy) + (d - c) * fy
    gy = (c - a) * (1 - fx) + (d - b) * fx
    return hgt, gx, gy


@njit(cache=True)
def droplets(h, seeds_x, seeds_y, dx, inertia=0.05, capacity=4.0, deposit=0.3, erode=0.3,
             evaporate=0.015, gravity=9.81, min_slope=0.01, max_steps=96, radius=2, sea_level=0.0):
    """Particle hydraulic erosion. Heights in metres, horizontal distance in cells scaled by dx."""
    H, W = h.shape
    # brush weights
    R = radius
    bw = np.zeros((2 * R + 1, 2 * R + 1))
    tot = 0.0
    for j in range(-R, R + 1):
        for i in range(-R, R + 1):
            d = math.sqrt(i * i + j * j)
            if d <= R:
                bw[j + R, i + R] = R - d + 1e-6
                tot += R - d + 1e-6
    bw /= tot
    for n in range(seeds_x.shape[0]):
        x = seeds_x[n]
        y = seeds_y[n]
        dirx = 0.0
        diry = 0.0
        speed = 1.0
        water = 1.0
        sed = 0.0
        for step in range(max_steps):
            xi = int(x)
            yi = int(y)
            if xi < R + 1 or yi < R + 1 or xi >= W - R - 2 or yi >= H - R - 2:
                break
            hgt, gx, gy = _bilinear(h, x, y)
            if hgt < sea_level:
                # deposit everything into the sea
                h[yi, xi] += sed * 0.5
                break
            dirx = dirx * inertia - gx * (1 - inertia)
            diry = diry * inertia - gy * (1 - inertia)
            ln = math.sqrt(dirx * dirx + diry * diry)
            if ln < 1e-9:
                break
            dirx /= ln
            diry /= ln
            nx = x + dirx
            ny = y + diry
            nh, _, _ = _bilinear(h, nx, ny)
            dh = nh - hgt
            slope = -dh / dx
            cap = max(slope, min_slope) * speed * water * capacity
            if sed > cap or dh > 0:
                amt = min(dh, sed) if dh > 0 else (sed - cap) * deposit
                sed -= amt
                fx = x - xi
                fy = y - yi
                h[yi, xi] += amt * (1 - fx) * (1 - fy)
                h[yi, xi + 1] += amt * fx * (1 - fy)
                h[yi + 1, xi] += amt * (1 - fx) * fy
                h[yi + 1, xi + 1] += amt * fx * fy
            else:
                amt = min((cap - sed) * erode, -dh)
                for j in range(-R, R + 1):
                    for i in range(-R, R + 1):
                        w = bw[j + R, i + R]
                        if w > 0:
                            h[yi + j, xi + i] -= amt * w
                sed += amt
            v2 = speed * speed + dh * gravity / dx * -1.0
            speed = math.sqrt(v2) if v2 > 0 else 0.0
            water *= 1 - evaporate
            x = nx
            y = ny
    return h


@njit(cache=True)
def thermal(h, talus_dh, rate, iters, fixed):
    """Move material down where the height difference to a neighbour exceeds talus_dh (per cell)."""
    H, W = h.shape
    for it in range(iters):
        for y in range(1, H - 1):
            for x in range(1, W - 1):
                if fixed[y, x]:
                    continue
                hc = h[y, x]
                dmax = 0.0
                tx = 0
                ty = 0
                for k in range(8):
                    nx = x + D8X[k]
                    ny = y + D8Y[k]
                    d = (hc - h[ny, nx]) / D8L[k]
                    if d > dmax:
                        dmax = d
                        tx = nx
                        ty = ny
                if dmax > talus_dh[y, x]:
                    mv = (dmax - talus_dh[y, x]) * rate * 0.5
                    h[y, x] -= mv
                    h[ty, tx] += mv
    return h
