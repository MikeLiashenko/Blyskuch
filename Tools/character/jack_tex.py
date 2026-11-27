"""Jack's head colour map from the base avatar's (Delivery_Male_01, m112) photo texture.

The base wears a knitted beanie painted into the texture; Jack wears a cap, so the knit is replaced with hair
(the hair of m111 - same Rocketbox head UV layout - matched to m112's own hair colour). A light grade gives him
a weathered, sun-tanned look. Output: RawAssets/Jack/tex/T_Jack_Head_Color.png (2048).

    python Tools/character/jack_tex.py
"""
import os

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
AV = os.path.join(ROOT, "RawAssets", "NPC", "Avatars")
OUT = os.path.join(ROOT, "RawAssets", "Jack", "tex")
os.makedirs(OUT, exist_ok=True)


def load(path):
    return np.asarray(Image.open(path).convert("RGB"), np.float32) / 255.0


base = load(os.path.join(AV, "Delivery_Male_01", "Textures", "m112_head_color.tga"))
donor = load(os.path.join(AV, "Construction_Male_01", "Textures", "m111_head_color.tga"))
H, W, _ = base.shape
yy, xx = np.mgrid[0:H, 0:W] / np.array([H, W])[:, None, None]

mx, mn = base.max(2), base.min(2)
sat = (mx - mn) / (mx + 1e-6)
val = mx
# knit: grey, dark, in the upper half, outside the face oval
face = ((xx - 0.5) / 0.19) ** 2 + ((yy - 0.36) / 0.2) ** 2 < 1.0
knit = (sat < 0.42) & (val < 0.42) & (yy < 0.47) & ~face
knit = ndimage.binary_closing(knit, iterations=6)
knit = ndimage.binary_opening(knit, iterations=2)
# everything above the knit's lower edge counts too (the stitched pattern has bright and coloured threads)
cols = np.where(knit.any(0), H - 1 - np.argmax(knit[::-1], 0), -1)
fill = (np.arange(H)[:, None] <= cols[None, :]) & ~face
mask = ndimage.gaussian_filter((knit | fill).astype(np.float32), 5)

# donor hair: colour matched to the base's own hair (below the beanie, at the sides)
hair_ref = (yy > 0.38) & (yy < 0.46) & ((xx < 0.18) | (xx > 0.82)) & (sat > 0.35) & (val < 0.4)
donor_hair = (yy < 0.42) & ~face & (sat > 0.15) & (val < 0.5) & (val > 0.05)
mu_b, sd_b = base[hair_ref].mean(0), base[hair_ref].std(0)
mu_d, sd_d = donor[donor_hair].mean(0), donor[donor_hair].std(0)
hair = np.clip((donor - mu_d) / (sd_d + 1e-6) * sd_b + mu_b, 0, 1)
out = base * (1 - mask[..., None]) + hair * mask[..., None]
# the beanie's rolled edge across the forehead (inside the face oval): forehead skin from just below it
edge = face & (yy < 0.215) & (val < 0.3)
edge = ndimage.gaussian_filter(ndimage.binary_dilation(edge, iterations=8).astype(np.float32), 4)[..., None]
below = np.roll(base, -int(0.045 * H), axis=0)
out = out * (1 - edge) + below * edge

# wash the grime off the face: the base has dark smudges on the forehead and cheeks (same hue as the skin, so
# they're found by place, not colour). In those zones the low-frequency brightness is lifted to that of the
# surrounding clean skin; pores and fine detail stay.
lum = out.mean(2)
skinish = (out.max(2) > 0.45).astype(np.float32)
low = ndimage.gaussian_filter(lum, 10)
target = ndimage.gaussian_filter(lum * skinish, 60) / np.maximum(ndimage.gaussian_filter(skinish, 60), 1e-4)
gain = np.clip(target / np.maximum(low, 1e-4), 1.0, 1.55)
zones = np.zeros_like(lum)
for (cx, cy, rx, ry) in ((0.5, 0.195, 0.17, 0.05), (0.645, 0.33, 0.05, 0.055), (0.36, 0.31, 0.035, 0.05)):
    zones = np.maximum(zones, (((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 < 1.0).astype(np.float32))
zones *= (yy < 0.232) | (yy > 0.262)  # not the brows
zones = ndimage.gaussian_filter(zones, 14)
out = np.clip(out * (1 + (gain[..., None] - 1) * zones[..., None]), 0, 1)
Image.fromarray((zones * 255).astype(np.uint8)).resize((512, 512)).save(os.path.join(OUT, "_grime_mask.png"))

# grade: a touch of sun on the skin (warmer, slightly darker), keep the beard and hair as they are
skin = ndimage.gaussian_filter(((sat > 0.38) & (val > 0.45)).astype(np.float32), 3)[..., None]
out = out * (1 - skin) + np.clip(out * np.array([1.0, 0.95, 0.9]), 0, 1) * skin
Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).save(os.path.join(OUT, "T_Jack_Head_Color.png"))
Image.fromarray((mask * 255).astype(np.uint8)).resize((512, 512)).save(os.path.join(OUT, "_knit_mask.png"))
Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).resize((1024, 1024)).save(os.path.join(OUT, "_preview.jpg"))
print("wrote T_Jack_Head_Color", out.shape, "knit px", int(knit.sum()))
