"""Tileable detail textures for island materials + the UI map image.

Writes to RawAssets/Island:
  T_DetailNoise.png   RGB tileable noise (R fine, G medium, B large blotches)
  T_WaterNormal.png   tileable wave normal map
  T_IslandMap.png     2048 UI copy of the final macro colour (for minimap / map screen)
"""
import os
import numpy as np
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "RawAssets", "Island")
rng = np.random.default_rng(42)


def spectral(n, beta, lo=1.0, hi=None, aniso=(1.0, 1.0)):
    """Tileable noise by shaping white noise in the frequency domain."""
    fx = np.fft.fftfreq(n)[None, :] * n * aniso[0]
    fy = np.fft.fftfreq(n)[:, None] * n * aniso[1]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    amp = 1.0 / f ** beta
    amp[f < lo] = 0.0
    if hi:
        amp[f > hi] = 0.0
    ph = np.exp(2j * np.pi * rng.random((n, n)))
    img = np.real(np.fft.ifft2(amp * ph))
    img -= img.min()
    return img / img.max()


def detail():
    n = 1024
    r = spectral(n, 1.0, 8)
    g = spectral(n, 1.4, 3)
    b = spectral(n, 2.0, 1, 12)
    img = np.dstack([r, g, b])
    Image.fromarray((img * 255).astype(np.uint8)).save(os.path.join(OUT, "T_DetailNoise.png"))


def water():
    n = 1024
    h = spectral(n, 1.6, 4, 140, aniso=(1.0, 0.55)) * 0.7 + spectral(n, 1.2, 20, 260) * 0.3
    gy, gx = np.gradient(h * 18.0)
    # wrap-correct gradient at the borders (tileable)
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 9.0
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 9.0
    nz = np.ones_like(h)
    ln = np.sqrt(gx * gx + gy * gy + nz)
    nrm = np.dstack([-gx / ln, -gy / ln, nz / ln]) * 0.5 + 0.5
    Image.fromarray((nrm * 255).astype(np.uint8)).save(os.path.join(OUT, "T_WaterNormal.png"))


def ui_map():
    img = Image.open(os.path.join(OUT, "T_IslandColor_Final.png")).convert("RGB").resize((2048, 2048), Image.LANCZOS)
    img.save(os.path.join(OUT, "T_IslandMap.png"))


if __name__ == "__main__":
    detail()
    water()
    ui_map()
    print("textures done")
