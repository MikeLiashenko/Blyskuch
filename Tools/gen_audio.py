"""Procedural sound design for the Blyskuch intro and main menu.

Generates 48 kHz 16-bit WAV files into RawAssets/Audio. Run:
    python Tools/gen_audio.py
"""
import os
import wave
import numpy as np

SR = 48000
OUT = os.path.join(os.path.dirname(__file__), "..", "RawAssets", "Audio")
rng = np.random.default_rng(1337)


# ---------------------------------------------------------------- helpers
def write_wav(name, data):
    os.makedirs(OUT, exist_ok=True)
    if data.ndim == 1:
        data = np.stack([data, data], axis=1)
    peak = np.max(np.abs(data)) + 1e-9
    data = data / peak * 0.89
    pcm = (data * 32767).astype(np.int16)
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print("wrote", name, f"{len(data) / SR:.1f}s")


def t_axis(sec):
    return np.arange(int(sec * SR)) / SR


def white(n):
    return rng.standard_normal(n)


def onepole_lp(x, cutoff):
    """Simple one-pole low pass; cutoff may be scalar or per-sample array."""
    cutoff = np.broadcast_to(np.asarray(cutoff, dtype=np.float64), x.shape)
    a = np.exp(-2.0 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc = (1.0 - a[i]) * x[i] + a[i] * acc
        y[i] = acc
    return y


def fft_filter(x, lo=None, hi=None, slope=1.0):
    """Smooth spectral band filter (fast, zero-phase)."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.ones_like(f)
    if lo:
        g *= 1.0 / (1.0 + (lo / np.maximum(f, 1e-3)) ** (2 * slope))
    if hi:
        g *= 1.0 / (1.0 + (f / hi) ** (2 * slope))
    return np.fft.irfft(X * g, n=len(x))


def brown(n):
    b = np.cumsum(white(n))
    b -= fft_filter(b, hi=8)  # remove DC drift
    return b / (np.max(np.abs(b)) + 1e-9)


def pink(n):
    X = np.fft.rfft(white(n))
    f = np.fft.rfftfreq(n, 1 / SR)
    X /= np.sqrt(np.maximum(f, 20))
    p = np.fft.irfft(X, n=n)
    return p / (np.max(np.abs(p)) + 1e-9)


def env_adsr(n, a, d, s_level, r):
    e = np.ones(n) * s_level
    ai, di, ri = int(a * SR), int(d * SR), int(r * SR)
    e[:ai] = np.linspace(0, 1, ai)
    e[ai:ai + di] = np.linspace(1, s_level, di)
    if ri:
        e[-ri:] *= np.linspace(1, 0, ri)
    return e


def stereo_widen(mono, delay_ms=11, amount=0.35):
    d = int(delay_ms * SR / 1000)
    r = np.concatenate([np.zeros(d), mono[:-d]])
    l = mono
    return np.stack([l * (1 - amount) + r * amount, r * (1 - amount) + l * amount], axis=1)


def reverb(x, seconds=2.5, mix=0.35, damp=3000):
    """Convolution with a synthetic decaying noise tail (stereo)."""
    n = int(seconds * SR)
    tail_t = np.arange(n) / SR
    out = []
    mono = x if x.ndim == 1 else x.mean(axis=1)
    for ch in range(2):
        ir = white(n) * np.exp(-tail_t * 6.9 / seconds)
        ir = fft_filter(ir, hi=damp)
        ir /= np.sqrt(np.sum(ir ** 2))
        wet = np.fft.irfft(np.fft.rfft(mono, len(mono) + n) * np.fft.rfft(ir, len(mono) + n))
        out.append(wet)
    wet = np.stack(out, axis=1)
    dry = np.zeros_like(wet)
    src = x if x.ndim == 2 else np.stack([x, x], axis=1)
    dry[:len(src)] = src
    return dry * (1 - mix) + wet * mix


def make_loop(x, fade_sec=1.5):
    """Crossfade tail into head to make a seamless loop."""
    f = int(fade_sec * SR)
    head, body, tail = x[:f], x[f:-f] if x.ndim == 1 else x[f:-f], x[-f:]
    ramp = np.linspace(0, 1, f)
    if x.ndim == 2:
        ramp = ramp[:, None]
    blended = tail * (1 - ramp) + head * ramp
    return np.concatenate([body, blended])


# ---------------------------------------------------------------- thunder
def rumble(sec, base_cut=180, rolls=6, seed_shift=0):
    n = int(sec * SR)
    t = t_axis(sec)
    b = brown(n) * 0.7 + fft_filter(white(n), hi=base_cut) * 0.6
    b = fft_filter(b, lo=25, hi=base_cut * 1.6)
    # rolling envelope: several overlapping swells
    e = np.zeros(n)
    starts = np.sort(rng.uniform(0, sec * 0.55, rolls))
    for s in starts:
        a = rng.uniform(0.05, 0.4)
        dec = rng.uniform(0.6, 2.2)
        amp = rng.uniform(0.4, 1.0)
        tt = t - s
        e += np.where(tt > 0, amp * (1 - np.exp(-tt / a)) * np.exp(-tt / dec), 0)
    e /= e.max()
    # fast random amplitude flutter (the "crackling roll")
    flutter = fft_filter(np.abs(white(n)), hi=14)
    flutter = 0.65 + 0.7 * flutter / flutter.max()
    return b * e * flutter


def thunder_strike():
    sec = 8.5
    n = int(sec * SR)
    t = t_axis(sec)
    # initial crack: bright noise burst with micro-crackles
    crack = fft_filter(white(n), lo=900, hi=9000) * np.exp(-t / 0.045)
    crackles = np.zeros(n)
    for _ in range(90):
        p = int(rng.exponential(0.12) * SR)
        if p < n - 400:
            ln = rng.integers(60, 400)
            crackles[p:p + ln] += white(ln) * np.exp(-np.arange(ln) / (ln / 4)) * rng.uniform(0.2, 1.0)
    crackles = fft_filter(crackles, lo=1200)
    # body: big sub boom and rolling rumble
    boom = np.sin(2 * np.pi * (38 * t + 6 * np.exp(-t * 4))) * np.exp(-t / 0.7) * 0.9
    body = rumble(sec, base_cut=240, rolls=9)
    mid = fft_filter(white(n), lo=200, hi=1600) * np.exp(-t / 0.35) * 0.5
    x = crack * 1.4 + crackles * 0.6 + boom + body * 1.2 + mid
    x *= np.minimum(1, (sec - t) / 1.5)  # fade tail
    st = stereo_widen(x, 14, 0.4)
    return reverb(st, 3.2, 0.32, 2600)[:n + SR]


def thunder_distant(seed):
    global rng
    rng = np.random.default_rng(seed)
    sec = 7.0
    n = int(sec * SR)
    t = t_axis(sec)
    x = rumble(sec, base_cut=130, rolls=7) * 1.0
    x *= np.minimum(1, t / 0.6) * np.minimum(1, (sec - t) / 2.0)
    return reverb(stereo_widen(x, 20, 0.45), 3.5, 0.45, 1500)[:n]


# ---------------------------------------------------------------- rain
def rain_loop():
    sec = 24.0
    n = int(sec * SR)
    chans = []
    for _ in range(2):
        hiss = fft_filter(pink(n), lo=500, hi=7000) * 0.55
        bed = fft_filter(white(n), lo=2500, hi=11000) * 0.12
        drops = np.zeros(n)
        count = int(sec * 450)
        pos = rng.integers(0, n - 800, count)
        for p in pos:
            ln = rng.integers(80, 700)
            f = rng.uniform(1800, 6500)
            k = np.arange(ln)
            drops[p:p + ln] += np.sin(2 * np.pi * f * k / SR) * np.exp(-k / (ln / 5)) * rng.uniform(0.05, 0.6)
        drops = fft_filter(drops, lo=900)
        low = fft_filter(brown(n), lo=40, hi=300) * 0.18  # distant wind
        sway = 0.85 + 0.15 * np.sin(2 * np.pi * t_axis(sec) / 8.0 + rng.uniform(0, 6))
        chans.append((hiss + bed + drops * 0.35 + low) * sway)
    return make_loop(np.stack(chans, axis=1), 2.0)


# ---------------------------------------------------------------- music
def saw(phase):
    return 2.0 * (phase % 1.0) - 1.0


def menu_music():
    """Dark, slowly breathing storm-synth pad in D minor with a pulse."""
    bpm = 84
    beat = 60 / bpm
    bars = 16
    sec = bars * 4 * beat
    n = int(sec * SR)
    t = t_axis(sec)
    chords = [  # D minor - Bb - F - C (roots in Hz, minor/major triads)
        [73.42, 146.83, 174.61, 220.00, 293.66],
        [58.27, 116.54, 146.83, 174.61, 233.08],
        [87.31, 130.81, 174.61, 220.00, 261.63],
        [65.41, 130.81, 164.81, 196.00, 261.63],
    ]
    bar_len = 4 * beat
    pad = np.zeros((n, 2))
    for bi in range(bars):
        ch = chords[(bi // 2) % 4]
        s = int(bi * bar_len * SR)
        e = min(n, int((bi + 1) * bar_len * SR) + int(1.2 * SR))
        seg_t = np.arange(e - s) / SR
        seg = np.zeros((e - s, 2))
        for k, f in enumerate(ch):
            for side, det in ((0, -0.18), (1, 0.21)):
                for dd in (-1, 1):
                    ph = (f * (1 + dd * 0.0035) + det) * seg_t + rng.uniform()
                    seg[:, side] += saw(ph) * (0.32 if k == 0 else 0.18)
        env = np.minimum(1, seg_t / 0.9) * np.minimum(1, np.maximum(0, (e - s) / SR - seg_t) / 1.2)
        seg *= env[:, None]
        pad[s:e] += seg
    cutoff = 700 + 500 * (0.5 + 0.5 * np.sin(2 * np.pi * t / (bar_len * 4)))
    pad[:, 0] = onepole_lp(onepole_lp(pad[:, 0], cutoff), cutoff)
    pad[:, 1] = onepole_lp(onepole_lp(pad[:, 1], cutoff), cutoff)

    # sub bass pulse on 8ths with sidechain feel
    bass = np.zeros(n)
    pump = np.ones(n)
    eighth = beat / 2
    for i in range(int(sec / eighth)):
        bi = int(i * eighth / bar_len)
        f = chords[(bi // 2) % 4][0]
        s = int(i * eighth * SR)
        ln = int(eighth * 0.9 * SR)
        k = np.arange(min(ln, n - s)) / SR
        bass[s:s + len(k)] += np.sin(2 * np.pi * f * k) * np.exp(-k / 0.18) * (1.0 if i % 2 == 0 else 0.6)
    for i in range(int(sec / beat)):
        s = int(i * beat * SR)
        k = np.arange(min(int(beat * SR), n - s)) / SR
        pump[s:s + len(k)] = 0.55 + 0.45 * (1 - np.exp(-k / 0.12))
    # soft kick on beats 1 and 3 from bar 4 on
    kick = np.zeros(n)
    for i in range(int(sec / beat)):
        if i < 16 or i % 2:
            continue
        s = int(i * beat * SR)
        k = np.arange(min(int(0.5 * SR), n - s)) / SR
        kick[s:s + len(k)] += np.sin(2 * np.pi * (48 * k + 90 * (1 - np.exp(-k * 30)) / 30)) * np.exp(-k / 0.22)
    # high shimmer arpeggio
    arp = np.zeros(n)
    sixteenth = beat / 4
    pattern = [0, 2, 1, 3, 2, 4, 3, 1]
    for i in range(int(sec / sixteenth)):
        if i < 32:
            continue
        bi = int(i * sixteenth / bar_len)
        ch = chords[(bi // 2) % 4]
        f = ch[1 + pattern[i % 8] % 4] * 4
        s = int(i * sixteenth * SR)
        k = np.arange(min(int(0.4 * SR), n - s)) / SR
        arp[s:s + len(k)] += np.sin(2 * np.pi * f * k) * np.exp(-k / 0.09) * 0.25
    arp = stereo_widen(arp, 180, 0.5)

    mix = pad * 0.55 * pump[:, None]
    mix += np.stack([bass, bass], axis=1) * 0.55
    mix += np.stack([kick, kick], axis=1) * 0.5
    mix += arp * 0.5
    # a bit of storm air in the bed
    air = fft_filter(pink(n), lo=300, hi=3000) * 0.05
    mix += np.stack([air, air[::-1]], axis=1)
    mix = reverb(mix, 3.0, 0.3, 4000)[:n + int(2 * SR)]
    return make_loop(mix, 2.0)


# ---------------------------------------------------------------- UI
def ui_hover():
    sec = 0.09
    t = t_axis(sec)
    x = np.sin(2 * np.pi * 2400 * t) * np.exp(-t / 0.012) * 0.6
    x += fft_filter(white(len(t)), lo=3000) * np.exp(-t / 0.005) * 0.3
    return reverb(x, 0.3, 0.15, 6000)


def ui_tab():
    sec = 0.22
    t = t_axis(sec)
    sweep = np.sin(2 * np.pi * (500 * t + 3000 * t * t)) * np.exp(-t / 0.04)
    noise = fft_filter(white(len(t)), lo=1500, hi=8000) * np.exp(-t / 0.03) * 0.5
    return reverb(sweep * 0.6 + noise, 0.5, 0.2, 5000)


def ui_select():
    sec = 0.6
    t = t_axis(sec)
    zap = np.sign(np.sin(2 * np.pi * (180 * t + 900 * t * t))) * np.exp(-t / 0.06) * 0.25
    zap = fft_filter(zap, hi=5000)
    tone = (np.sin(2 * np.pi * 880 * t) + 0.5 * np.sin(2 * np.pi * 1320 * t)) * np.exp(-t / 0.18) * 0.5
    crack = fft_filter(white(len(t)), lo=2000) * np.exp(-t / 0.02) * 0.6
    return reverb(zap + tone + crack, 0.9, 0.25, 6000)


def ui_back():
    sec = 0.3
    t = t_axis(sec)
    x = np.sin(2 * np.pi * (900 * t - 1200 * t * t)) * np.exp(-t / 0.06) * 0.6
    return reverb(x, 0.4, 0.2, 5000)


def electric_crackle():
    sec = 2.2
    n = int(sec * SR)
    t = t_axis(sec)
    x = np.zeros(n)
    p = 0
    while p < n - 2000:
        ln = int(rng.uniform(0.004, 0.05) * SR)
        burst = np.sign(white(ln)) * rng.uniform(0.2, 1.0)
        x[p:p + ln] += burst * np.exp(-np.arange(ln) / (ln / 3))
        p += int(rng.exponential(0.035) * SR) + ln
    hum = np.sin(2 * np.pi * 100 * t) * 0.15 + np.sin(2 * np.pi * 200 * t) * 0.08
    x = fft_filter(x, lo=600, hi=9000) * 0.8 + hum
    x *= np.minimum(1, t / 0.05) * np.minimum(1, (sec - t) / 0.8)
    return reverb(stereo_widen(x, 7, 0.3), 1.2, 0.2, 7000)


def logo_whoosh_hit():
    """Riser into an impact, used when the logo appears."""
    sec = 4.0
    n = int(sec * SR)
    t = t_axis(sec)
    hit = 0.7
    sub = np.sin(2 * np.pi * (30 * t + 40 * np.exp(-np.maximum(t - hit, 0) * 6))) * \
        np.where(t > hit, np.exp(-(t - hit) / 1.2), 0)
    shimmer = np.zeros(n)
    for f in (587.33, 880.0, 1174.66, 1760.0):
        shimmer += np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) * np.where(t > hit, np.exp(-(t - hit) / 1.6), 0)
    riser = fft_filter(white(n), lo=800, hi=6000) * np.clip(t / hit, 0, 1) ** 3 * (t < hit)
    x = sub * 0.9 + shimmer * 0.12 + riser * 0.4
    return reverb(stereo_widen(x, 12, 0.35), 3.0, 0.35, 5000)[:n + SR]


if __name__ == "__main__":
    write_wav("S_ThunderStrike", thunder_strike())
    write_wav("S_ThunderDistant_01", thunder_distant(11))
    write_wav("S_ThunderDistant_02", thunder_distant(22))
    rng = np.random.default_rng(99)
    write_wav("S_RainLoop", rain_loop())
    write_wav("S_MenuMusic", menu_music())
    write_wav("S_UI_Hover", ui_hover())
    write_wav("S_UI_Tab", ui_tab())
    write_wav("S_UI_Select", ui_select())
    write_wav("S_UI_Back", ui_back())
    write_wav("S_ElectricCrackle", electric_crackle())
    write_wav("S_LogoHit", logo_whoosh_hit())
