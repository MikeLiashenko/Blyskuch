"""Static inputs of the storm simulation (ABlyskuchWeather):

  Content/WorldData/WeatherBase.bin   128 x 128 columns of 500 m over the 64 km map:
      header  int32 N, float cell_m, float origin_m
      float32 elevation [N*N]   mean ground height (m, 0 over the sea)
      float32 land      [N*N]   land fraction 0..1
      float32 barrier   [N*N]   highest ground upwind (east, the prevailing low-level wind) above this column (m):
                                air that crossed the ridge has rained out and sinks warm and dry on the lee (foehn)
  RawAssets/Weather/T_CloudNoise.png  tileable 128^3 cloud noise as a 16 x 8 atlas of z slices (RGBA8):
      R  Perlin-Worley (billowy base shape), G/B/A  Worley fBm at 4 / 8 / 16 cells (erosion detail)

  python Tools/weather/gen_weather.py
"""
import json
import os
import struct

import numpy as np
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WD = os.path.join(ROOT, "RawAssets", "World")
N = 128
CELL = 500.0
ORIGIN = -32000.0


def base_fields():
    info = json.load(open(os.path.join(WD, "world_info.json")))
    H = np.load(os.path.join(WD, "height1k.npy")).astype(np.float64)       # rows = y (south), cols = x (east)
    step = info["spacing_m"] * 16
    # cell centres -> nearest samples of the 64 m grid, averaged over the 500 m cell
    elev = np.zeros((N, N))
    land = np.zeros((N, N))
    k = int(round(CELL / step))
    for i in range(N):
        y0 = ORIGIN + i * CELL
        r0 = int(round((y0 - info["origin_m"]) / step))
        for j in range(N):
            x0 = ORIGIN + j * CELL
            c0 = int(round((x0 - info["origin_m"]) / step))
            blk = H[max(r0, 0):r0 + k, max(c0, 0):c0 + k]
            if blk.size == 0:
                continue
            elev[i, j] = max(float(blk.mean()), 0.0)
            land[i, j] = float((blk > 0.5).mean())
    # foehn barrier: the highest ground within 30 km upwind (to the east) above this column
    barrier = np.zeros((N, N))
    reach = int(30000 / CELL)
    for j in range(N):
        up = elev[:, j + 1:j + 1 + reach]
        if up.shape[1]:
            barrier[:, j] = np.maximum(up.max(axis=1) - elev[:, j], 0.0)
    return elev.astype(np.float32), land.astype(np.float32), barrier.astype(np.float32)


def worley(res, cells, rng):
    """tileable 3D Worley (F1, normalised 0..1, 1 = at a feature point)"""
    pts = rng.random((cells, cells, cells, 3))
    g = (np.arange(res) + 0.5) / res * cells
    out = np.empty((res, res, res), np.float32)
    for zi in range(res):
        z = g[zi]
        Y, X = np.meshgrid(g, g, indexing="ij")
        cx, cy, cz = np.floor(X).astype(int), np.floor(Y).astype(int), int(np.floor(z))
        best = np.full(X.shape, 9.0)
        for dz in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    nx, ny, nz = cx + dx, cy + dy, cz + dz
                    p = pts[nz % cells][ny % cells, nx % cells]
                    d = (nx + p[..., 0] - X) ** 2 + (ny + p[..., 1] - Y) ** 2 + (nz + p[..., 2] - z) ** 2
                    best = np.minimum(best, d)
        out[zi] = 1.0 - np.clip(np.sqrt(best), 0, 1)
    return out


def perlin(res, cells, rng):
    """tileable 3D gradient noise, 0..1"""
    grad = rng.normal(size=(cells, cells, cells, 3))
    grad /= np.linalg.norm(grad, axis=-1, keepdims=True)
    g = (np.arange(res) + 0.5) / res * cells
    out = np.empty((res, res, res), np.float32)
    fade = lambda t: t * t * t * (t * (t * 6 - 15) + 10)  # noqa: E731
    for zi in range(res):
        z = g[zi]
        Y, X = np.meshgrid(g, g, indexing="ij")
        x0, y0, z0 = np.floor(X).astype(int), np.floor(Y).astype(int), int(np.floor(z))
        fx, fy, fz = X - x0, Y - y0, z - z0
        acc = 0.0
        for dz in (0, 1):
            for dy in (0, 1):
                for dx in (0, 1):
                    gv = grad[(z0 + dz) % cells][(y0 + dy) % cells, (x0 + dx) % cells]
                    dot = gv[..., 0] * (fx - dx) + gv[..., 1] * (fy - dy) + gv[..., 2] * (fz - dz)
                    w = (fade(fx) if dx else 1 - fade(fx)) * (fade(fy) if dy else 1 - fade(fy)) * (fade(fz) if dz else 1 - fade(fz))
                    acc = acc + w * dot
        out[zi] = acc
    return np.clip(out * 0.9 + 0.5, 0, 1)


def remap(v, a, b, c, d):
    return c + (v - a) / (b - a) * (d - c)


def cloud_noise(res=128):
    rng = np.random.default_rng(1913)
    w4, w8, w16, w32 = (worley(res, c, rng) for c in (4, 8, 16, 32))
    p = 0.6 * perlin(res, 4, rng) + 0.28 * perlin(res, 8, rng) + 0.12 * perlin(res, 16, rng)
    wf = w4 * 0.625 + w8 * 0.25 + w16 * 0.125
    pw = np.clip(remap(p, wf - 1.0, 1.0, 0.0, 1.0), 0, 1)             # Perlin-Worley (Schneider)
    g = w8 * 0.625 + w16 * 0.25 + w32 * 0.125
    b = w16 * 0.625 + w32 * 0.25 + w8 * 0.125
    a = w32 * 0.75 + w16 * 0.25
    vol = np.stack([pw, g, b, a], -1)                                 # z, y, x, c
    cols = 16
    rows = res // cols
    atlas = np.zeros((rows * res, cols * res, 4), np.uint8)
    for z in range(res):
        r, c = divmod(z, cols)
        atlas[r * res:(r + 1) * res, c * res:(c + 1) * res] = (np.clip(vol[z], 0, 1) * 255 + 0.5).astype(np.uint8)
    return atlas


def main():
    elev, land, barrier = base_fields()
    dst = os.path.join(ROOT, "Content", "WorldData", "WeatherBase.bin")
    with open(dst, "wb") as f:
        f.write(struct.pack("<iff", N, CELL, ORIGIN))
        for a in (elev, land, barrier):
            f.write(a.astype("<f4").tobytes())
    print("weather base", dst, "elev max", elev.max(), "land", land.mean(), "barrier max", barrier.max())
    od = os.path.join(ROOT, "RawAssets", "Weather")
    os.makedirs(od, exist_ok=True)
    prev = np.zeros((N, N, 3), np.uint8)
    prev[..., 0] = np.clip(barrier / 10, 0, 255)
    prev[..., 1] = np.clip(elev / 12, 0, 255)
    prev[..., 2] = land * 255
    Image.fromarray(prev).resize((512, 512), Image.NEAREST).save(os.path.join(od, "weather_base_preview.png"))
    atlas = cloud_noise()
    Image.fromarray(atlas, "RGBA").save(os.path.join(od, "T_CloudNoise.png"))
    print("noise atlas", atlas.shape)


if __name__ == "__main__":
    main()
