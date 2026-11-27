"""Crash sounds for the car (procedural, numpy): RawAssets/Audio/S_CarCrash.wav, S_GlassBreak.wav, S_BodyThud.wav.

  python Tools/gen_audio_crash.py      then import with Tools/intro/ue_import_audio.py

  * S_CarCrash: a low body thump, a burst of crunching metal (filtered noise with resonant panel modes and random
    crackle grains) and a few ringing sheet-metal partials dying away.
  * S_GlassBreak: a sharp crack, then dozens of tiny high glass "tinks" scattering and settling.
  * S_BodyThud: a dull, heavy, muffled hit (a person against the bonnet).
"""
import os
import wave

import numpy as np

SR = 48000
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "RawAssets", "Audio")
rng = np.random.default_rng(11)


def write_wav(name, data, peak=0.92):
    os.makedirs(OUT, exist_ok=True)
    if data.ndim == 1:
        data = np.stack([data, data], axis=1)
    data = data / (np.max(np.abs(data)) + 1e-9) * peak
    pcm = (np.clip(data, -1, 1) * 32767).astype(np.int16)
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print("wrote", name, f"{len(data) / SR:.2f}s")


def t_axis(sec):
    return np.arange(int(sec * SR)) / SR


def bandpass(x, lo, hi):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    m = np.clip((f - lo) / (lo * 0.3 + 1), 0, 1) * np.clip((hi - f) / (hi * 0.3 + 1), 0, 1)
    return np.fft.irfft(X * m, len(x))


def resonate(x, freqs, q=40.0):
    """sum of resonant modes excited by x (two-pole filters)"""
    out = np.zeros_like(x)
    for f0 in freqs:
        r = np.exp(-np.pi * f0 / (q * SR))
        c = 2 * r * np.cos(2 * np.pi * f0 / SR)
        y1 = y2 = 0.0
        y = np.empty_like(x)
        for i, v in enumerate(x):
            yy = v + c * y1 - r * r * y2
            y[i] = yy
            y2, y1 = y1, yy
        out += y / (np.max(np.abs(y)) + 1e-9)
    return out


def car_crash():
    t = t_axis(1.6)
    n = len(t)
    thump = np.sin(2 * np.pi * (55 + 40 * np.exp(-t * 18)) * t) * np.exp(-t * 9) * 1.2
    noise = rng.standard_normal(n)
    crunch_env = np.exp(-t * 5.5) * (1 + 0.6 * np.sin(2 * np.pi * 13 * t) * np.exp(-t * 3))
    crunch = bandpass(noise, 250, 5500) * crunch_env
    # crackle grains: short clicks of bending / tearing metal
    grains = np.zeros(n)
    for _ in range(140):
        at = int(abs(rng.normal(0.0, 0.18)) * SR)
        if at >= n - 600:
            continue
        L = rng.integers(80, 600)
        g = rng.standard_normal(L) * np.exp(-np.arange(L) / (L * 0.25))
        grains[at:at + L] += g * rng.uniform(0.3, 1.0) * np.exp(-at / SR * 4)
    grains = bandpass(grains, 900, 9000)
    exc = np.zeros(n)
    exc[:2400] = rng.standard_normal(2400) * np.exp(-np.arange(2400) / 500)
    ring = resonate(exc, [212.0, 347.0, 513.0, 788.0, 1311.0, 1876.0], q=60.0) * np.exp(-t * 3.2) * 0.25
    tink = resonate(exc, [2650.0, 3910.0], q=120.0) * np.exp(-t * 6) * 0.12
    x = thump + crunch * 0.9 + grains * 0.7 + ring + tink
    L = x + bandpass(rng.standard_normal(n), 300, 4000) * crunch_env * 0.15
    R = np.roll(x, 37) + bandpass(rng.standard_normal(n), 300, 4000) * crunch_env * 0.15
    return np.stack([L, R], 1)


def glass_break():
    t = t_axis(1.8)
    n = len(t)
    crack = bandpass(rng.standard_normal(n), 1500, 14000) * np.exp(-t * 40) * 1.4
    out = np.stack([crack, crack], 1)
    for _ in range(110):
        at = int((rng.exponential(0.22)) * SR)
        if at >= n - 4000:
            continue
        f = rng.uniform(2800, 9500)
        L = int(rng.uniform(0.02, 0.09) * SR)
        tt = np.arange(L) / SR
        s = np.sin(2 * np.pi * f * tt + rng.uniform(0, 6)) * np.exp(-tt * rng.uniform(40, 120))
        s += 0.4 * np.sin(2 * np.pi * f * 1.73 * tt) * np.exp(-tt * 150)
        a = rng.uniform(0.15, 0.7) * np.exp(-at / SR * 1.8)
        pan = rng.uniform(0.2, 0.8)
        out[at:at + L, 0] += s * a * (1 - pan) * 2
        out[at:at + L, 1] += s * a * pan * 2
    return out


def body_thud():
    t = t_axis(0.7)
    n = len(t)
    low = np.sin(2 * np.pi * (70 + 50 * np.exp(-t * 25)) * t) * np.exp(-t * 14)
    body = bandpass(rng.standard_normal(n), 80, 900) * np.exp(-t * 22) * 0.9
    panel = resonate(np.r_[rng.standard_normal(600) * np.exp(-np.arange(600) / 150), np.zeros(n - 600)], [160.0, 290.0, 455.0], q=25.0)
    return low * 1.3 + body + panel * np.exp(-t * 10) * 0.35


if __name__ == "__main__":
    write_wav("S_CarCrash", car_crash())
    write_wav("S_GlassBreak", glass_break())
    write_wav("S_BodyThud", body_thud())
