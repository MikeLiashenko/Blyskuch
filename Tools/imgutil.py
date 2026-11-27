"""Small numpy image helpers shared by the art generators (no scipy needed)."""
import numpy as np
from PIL import Image


def gaussian_blur(arr, sigma):
    """Gaussian blur of an HxW or HxWxC float array via FFT, with edge padding."""
    arr = np.asarray(arr, dtype=np.float32)
    squeeze = arr.ndim == 2
    if squeeze:
        arr = arr[..., None]
    pad = int(min(3 * sigma, max(arr.shape[:2])))
    a = np.pad(arr, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
    h, w = a.shape[:2]
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    g = np.exp(-2 * (np.pi ** 2) * (sigma ** 2) * (fy ** 2 + fx ** 2)).astype(np.float32)
    out = np.empty_like(a)
    for c in range(a.shape[2]):
        out[..., c] = np.fft.irfft2(np.fft.rfft2(a[..., c]) * g, s=(h, w))
    out = out[pad:pad + arr.shape[0], pad:pad + arr.shape[1]]
    return out[..., 0] if squeeze else out


def resize_f(arr, w, h):
    """Bicubic resize of a 2D float array."""
    return np.asarray(Image.fromarray(np.ascontiguousarray(arr, dtype=np.float32), mode="F")
                      .resize((w, h), Image.BICUBIC))


def fbm(h, w, base_cells, octaves, rng, persistence=0.55, lacunarity=2.0, aspect=1.0):
    """Fractal value noise in [0,1]; base_cells = noise cells across the width."""
    total = np.zeros((h, w), np.float32)
    amp, norm = 1.0, 0.0
    cells = base_cells
    for _ in range(octaves):
        cw = max(2, int(cells))
        ch = max(2, int(cells * h / w * aspect))
        grid = rng.random((ch + 3, cw + 3)).astype(np.float32)
        up = resize_f(grid, int(w * (cw + 3) / cw), int(h * (ch + 3) / ch))
        ox, oy = rng.integers(0, max(1, up.shape[1] - w)), rng.integers(0, max(1, up.shape[0] - h))
        total += up[oy:oy + h, ox:ox + w] * amp
        norm += amp
        amp *= persistence
        cells *= lacunarity
    return total / norm


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def to_png(rgb, path, alpha=None):
    rgb = np.clip(rgb, 0, 1)
    if alpha is not None:
        out = np.dstack([rgb, np.clip(alpha, 0, 1)])
    else:
        out = rgb
    Image.fromarray((out * 255 + 0.5).astype(np.uint8)).save(path)
