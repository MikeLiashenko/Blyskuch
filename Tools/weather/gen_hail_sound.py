"""Self-made hail loop: ice pellets hitting roofs, cars and the ground.

  python Tools/weather/gen_hail_sound.py   -> RawAssets/Weather/S_HailLoop.wav (8 s, 44.1 kHz mono, seamless)
Each impact is a short burst of filtered noise (bright clicks on hard surfaces, dull thuds on soft ground), arrival times
are a Poisson process; a hiss bed of distant impacts sits underneath.
"""
import os
import wave

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SR = 44100
LEN = 8.0


def bandpass(x, lo, hi):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1.0 / SR)
    X[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(X, len(x))


def main():
    rng = np.random.default_rng(5)
    n = int(SR * LEN)
    out = np.zeros(n + SR)
    t = 0.0
    while t < LEN:
        t += rng.exponential(1.0 / 140.0)
        i = int(t * SR)
        hard = rng.random() < 0.55
        dur = int(SR * (0.012 if hard else 0.035))
        burst = rng.normal(size=dur) * np.exp(-np.arange(dur) / (dur * (0.18 if hard else 0.3)))
        if hard:
            f0 = rng.uniform(2500, 7000)
            burst = bandpass(np.pad(burst, (0, 512)), f0 * 0.6, f0 * 1.4)[:dur] * 2.2
        else:
            burst = bandpass(np.pad(burst, (0, 512)), 150, 1400)[:dur] * 1.6
        amp = rng.lognormal(-1.0, 0.7)
        out[i:i + dur] += burst * amp
    # wrap the tail for a seamless loop
    out[:SR] += out[n:n + SR]
    out = out[:n]
    bed = bandpass(rng.normal(size=n), 1500, 9000) * 0.05
    out += bed
    out /= np.max(np.abs(out)) * 1.15
    pcm = (out * 32767).astype("<i2")
    dst = os.path.join(ROOT, "RawAssets", "Weather", "S_HailLoop.wav")
    with wave.open(dst, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print("hail loop", dst)


if __name__ == "__main__":
    main()
