"""Cinematic sound design for Blyskuch (replaces the old synth sounds of gen_audio.py).

Writes 48 kHz 16-bit stereo WAVs into RawAssets/Audio:
  S_IntroScore        the intro film soundtrack, locked to Content/Movies/Intro.mp4 (strike 5.0 s, title 11.0 s)
  S_MenuMusic         seamless cinematic ambient loop for the menus
  S_ThunderStrike     close lightning: crack, rip and long roll
  S_ThunderDistant_01/02  far thunder rolls
  S_LogoHit           braam + drum hit
  S_RainLoop          seamless rain bed
  S_Engine_Loop       seamless 4-cylinder engine loop (the car pitches it with rpm)

Thunder is built the way real thunder forms: every metre of the tortuous channel sends an N-shaped shock;
their arrivals spread out in time with distance, the short ones make the crack and the long ones the rumble,
air absorbs the highs with distance and the ground and hills echo it.

    python Tools/gen_audio_cine.py            (all)
    python Tools/gen_audio_cine.py intro menu (only some)
"""
import os
import sys
import wave

import numpy as np
from scipy import signal

SR = 48000
OUT = os.path.join(os.path.dirname(__file__), "..", "RawAssets", "Audio")


# ============================================================ helpers
def write_wav(name, data, peak=0.9):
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
    print("wrote", name, f"{len(data) / SR:.1f}s")


def secs(n):
    return np.arange(n) / SR


def ns(t):
    return int(round(t * SR))


def bandpass(x, lo=None, hi=None, order=4):
    if lo and hi:
        sos = signal.butter(order, [lo, hi], btype="band", fs=SR, output="sos")
    elif lo:
        sos = signal.butter(order, lo, btype="high", fs=SR, output="sos")
    else:
        sos = signal.butter(order, hi, btype="low", fs=SR, output="sos")
    return signal.sosfiltfilt(sos, x, axis=0)


def fft_shape(x, gain_fn):
    """zero-phase spectral shaping, circular (keeps loops seamless)"""
    X = np.fft.rfft(x, axis=0)
    f = np.fft.rfftfreq(x.shape[0], 1 / SR)
    g = gain_fn(np.maximum(f, 1.0))
    if x.ndim == 2:
        g = g[:, None]
    return np.fft.irfft(X * g, n=x.shape[0], axis=0)


def pink(n, rng):
    return fft_shape(rng.standard_normal(n), lambda f: 1 / np.sqrt(np.maximum(f, 20)))


def brown(n, rng):
    return fft_shape(rng.standard_normal(n), lambda f: 1 / np.maximum(f, 15))


def sweep_lowpass(x, cut, q=0.9, block=256):
    """time-varying resonant low pass (cutoff per sample, applied per block)"""
    y = np.zeros_like(x)
    zi = np.zeros((1, 2))
    for s in range(0, len(x), block):
        c = float(np.clip(cut[min(s, len(cut) - 1)], 30, SR * 0.45))
        b, a = signal.iirfilter(2, c, btype="low", fs=SR, ftype="butter")
        if q > 0.71:   # add resonance with a peaking boost at the cutoff
            pb, pa = peaking(c, (q - 0.7) * 9.0, q)
            b = np.convolve(b, pb)
            a = np.convolve(a, pa)
            if zi.shape[1] != len(a) - 1:
                zi = np.zeros((1, len(a) - 1))
        seg, zi_new = signal.lfilter(b, a, x[s:s + block], zi=zi[0])
        y[s:s + block] = seg
        zi = zi_new[None, :]
    return y


def peaking(f0, gain_db, q):
    A = 10 ** (gain_db / 40)
    w = 2 * np.pi * f0 / SR
    al = np.sin(w) / (2 * q)
    b = np.array([1 + al * A, -2 * np.cos(w), 1 - al * A])
    a = np.array([1 + al / A, -2 * np.cos(w), 1 - al / A])
    return b / a[0], a / a[0]


def to_stereo(x):
    return np.stack([x, x], axis=1) if x.ndim == 1 else x


def pan(x, p):
    """p -1 (left) .. 1 (right), equal power"""
    a = (p + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)], axis=1)


def room_ir(seconds, rng, damp=4000, pre=0.012, early=None, decay_db=60):
    """stereo diffuse reverb impulse with early reflections"""
    n = ns(seconds)
    t = secs(n)
    out = []
    for ch in range(2):
        tail = rng.standard_normal(n) * 10 ** (-decay_db / 20 * t / seconds)
        # high frequencies die faster
        tail = bandpass(tail, hi=damp, order=2) * 0.7 + bandpass(tail, hi=damp * 0.25, order=2) * 0.6
        tail[:ns(pre)] = 0
        ir = tail
        for (dt, g) in (early or []):
            k = ns(dt * (1 + 0.04 * ch))
            if k < n:
                ir[k] += g
        out.append(ir / np.sqrt(np.sum(ir ** 2)))
    return np.stack(out, axis=1)


def convolve(x, ir, mix):
    x = to_stereo(x)
    n = len(x) + len(ir)
    wet = np.stack([signal.fftconvolve(x[:, c], ir[:, c])[:n] for c in range(2)], axis=1)
    dry = np.zeros_like(wet)
    dry[:len(x)] = x
    return dry * (1 - mix) + wet * mix


def compress(x, thr_db=-20.0, ratio=3.0, attack=0.01, release=0.35):
    """feed-forward RMS compressor (stereo linked), output normalised"""
    x = to_stereo(x)
    p = np.mean(x ** 2, axis=1)
    a_at = np.exp(-1 / (attack * SR))
    a_rl = np.exp(-1 / (release * SR))
    # envelope via a fast attack / slow release follower (vectorised in blocks of 64)
    blk = 64
    pb = p[:len(p) // blk * blk].reshape(-1, blk).mean(axis=1)
    env = np.zeros_like(pb)
    e = 0.0
    aa, ar = a_at ** blk, a_rl ** blk
    for i, v in enumerate(pb):
        e = aa * e + (1 - aa) * v if v > e else ar * e + (1 - ar) * v
        env[i] = e
    env = np.repeat(env, blk)
    env = np.concatenate([env, np.full(len(p) - len(env), env[-1] if len(env) else 0)])
    ref = np.max(np.abs(x)) ** 2
    lvl = 10 * np.log10(env / (ref + 1e-12) + 1e-12)
    over = np.maximum(lvl - thr_db, 0)
    g = 10 ** (-over * (1 - 1 / ratio) / 20)
    y = x * g[:, None]
    return y / (np.max(np.abs(y)) + 1e-9)


def soft_limit(x, drive=1.6):
    return np.tanh(x * drive) / np.tanh(drive)


def place(buf, x, t, gain=1.0):
    """mix stereo x into buf at time t (s)"""
    x = to_stereo(x)
    s = ns(t)
    e = min(len(buf), s + len(x))
    if e > s:
        buf[s:e] += x[:e - s] * gain


# ============================================================ thunder
def nwave_train(n, times, durations, amps):
    """sum of N-shaped shocks (linear pressure ramp + to -) at the given arrival times"""
    out = np.zeros(n)
    # bucket by duration so each bucket is one FFT convolution
    edges = np.geomspace(max(durations.min(), 1e-4), durations.max() * 1.0001, 14)
    for i in range(len(edges) - 1):
        m = (durations >= edges[i]) & (durations < edges[i + 1])
        if not np.any(m):
            continue
        d = np.sqrt(edges[i] * edges[i + 1])
        k = max(3, ns(d))
        kern = np.linspace(1, -1, k) * np.hanning(k + 2)[1:-1] ** 0.25
        imp = np.zeros(n)
        idx = np.clip((times[m] * SR).astype(int), 0, n - 1)
        np.add.at(imp, idx, amps[m])
        out += signal.fftconvolve(imp, kern)[:n]
    return out


def thunder(sec, dist_km, rng, crack=1.0, rolls=6, length_km=6.0, pan_w=0.5):
    """dist_km: nearest point of the channel; the channel extends length_km further away"""
    n = ns(sec)
    t = secs(n)
    # channel segments: distance of each from the listener -> arrival time (speed of sound, relative to first)
    segs = 9000
    d = dist_km + rng.gamma(1.3, length_km / 3.0, segs)
    arr = (d - dist_km) * 1000 / 343.0
    # rolls: the channel's long horizontal runs arrive together
    for _ in range(rolls):
        c = rng.uniform(0.2, 0.8) * arr.max()
        k = rng.integers(500, 1400)
        arr = np.concatenate([arr, c + rng.normal(0, rng.uniform(0.08, 0.35), k)])
        d = np.concatenate([d, dist_km + c * 0.343 + np.zeros(k)])
    keep = (arr >= 0) & (arr < sec - 0.5)
    arr, d = arr[keep], d[keep]
    # shock length grows with the channel's tortuosity and distance (longer = lower pitch)
    dur = np.clip(rng.lognormal(np.log(0.0025 + 0.0016 * d), 0.6), 0.0003, 0.06)
    amp = rng.uniform(0.3, 1.0, len(arr)) / np.maximum(d, 0.3) * (1 + 0.6 * rng.standard_normal(len(arr)) ** 2)
    x = nwave_train(n, arr, dur, amp)
    # air absorption: highs fade with distance (and over the roll, which comes from further away)
    near = bandpass(x, hi=min(9000, 14000 / (1 + dist_km)), order=2)
    far = bandpass(x, hi=max(140, 900 / (1 + dist_km * 0.6)), order=2)
    mixw = np.clip(t / (0.25 + dist_km * 0.15), 0, 1) ** 0.6
    x = near * (1 - mixw) * crack + far * (0.6 + 0.6 * mixw) * 3.5
    # the first ripping crack for close strikes
    if crack > 0 and dist_km < 2.5:
        k = ns(0.6)
        rip_t = np.sort(rng.exponential(0.06, 1400))
        rip = nwave_train(k, rip_t, np.clip(rng.lognormal(np.log(0.0006), 0.5, 1400), 0.0002, 0.004),
                          rng.uniform(0.4, 1, 1400) * np.exp(-rip_t / 0.15))
        rip = bandpass(rip, lo=300, hi=12000, order=2)
        x[:k] += rip / (np.max(np.abs(rip)) + 1e-9) * np.max(np.abs(x)) * 1.2 * crack
        # pressure thump
        boom = np.sin(2 * np.pi * (34 * t + 9 * (1 - np.exp(-t * 6)) / 6)) * np.exp(-t / 0.5) * (t < 3)
        x += boom * np.max(np.abs(x)) * 0.5 * crack
    x *= np.clip((sec - t) / 1.2, 0, 1)
    x = bandpass(x, lo=22, order=2)
    st = pan(x, rng.uniform(-pan_w, pan_w)) + pan(np.roll(x, ns(0.017)), rng.uniform(-pan_w, pan_w)) * 0.5
    # the land and the hills echo it
    ir = room_ir(4.5, rng, damp=1800, pre=0.05,
                 early=[(rng.uniform(0.25, 1.6), rng.uniform(0.2, 0.5)) for _ in range(6)], decay_db=55)
    return convolve(st, ir, 0.38)[:n]


# ============================================================ cinematic instruments
def braam(sec, notes_hz, rng, attack=0.08, cut_peak=1800, cut_hold=380, q=1.4, voices=7):
    n = ns(sec)
    t = secs(n)
    x = np.zeros(n)
    for f0 in notes_hz:
        for v in range(voices):
            det = 1 + rng.uniform(-0.009, 0.009)
            ph = np.cumsum(np.full(n, f0 * det / SR)) + rng.uniform()
            x += (2 * (ph % 1) - 1) / voices
    # brass growl: the filter opens hard then settles
    cut = cut_hold + (cut_peak - cut_hold) * np.exp(-np.maximum(t - attack, 0) / 0.5) * np.minimum(t / attack, 1)
    y = sweep_lowpass(x, cut, q=q)
    y = soft_limit(y * 2.2, 2.0)
    env = np.minimum(t / attack, 1) ** 1.5 * np.exp(-t / (sec * 0.45))
    env *= np.clip((sec - t) / 0.8, 0, 1)
    sub = np.sin(2 * np.pi * min(notes_hz) * t) * 0.6 * env
    return y * env + sub


def drum_hit(rng, f_hi=110, f_lo=42, sec=3.0):
    """big cinematic drum: pitched body + skin noise + room"""
    n = ns(sec)
    t = secs(n)
    f = f_lo + (f_hi - f_lo) * np.exp(-t / 0.07)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.55)
    skin = bandpass(rng.standard_normal(n), lo=180, hi=2500) * np.exp(-t / 0.05) * 0.5
    click = bandpass(rng.standard_normal(n), lo=2000) * np.exp(-t / 0.006) * 0.3
    x = soft_limit(body + skin + click, 1.3)
    return convolve(x, room_ir(2.6, rng, damp=3500, pre=0.02), 0.3)[:n]


def riser(sec, rng, f0=200, f1=2400):
    """reverse-swell: filtered noise and a rising tone cluster, cut at the end"""
    n = ns(sec)
    t = secs(n)
    a = (t / sec) ** 3
    noise = rng.standard_normal(n)
    cut = f0 + (f1 * 4 - f0) * a
    nz = sweep_lowpass(noise, cut, q=1.2) * a
    tone = np.zeros(n)
    for k, m in enumerate((1, 1.5, 2, 3)):
        fr = (f0 * 0.25 + (f1 * 0.25 - f0 * 0.25) * a) * m
        tone += np.sin(2 * np.pi * np.cumsum(fr) / SR + k) / (k + 1)
    x = nz * 0.7 + tone * 0.25 * a
    st = np.stack([x, np.roll(x, ns(0.011))], axis=1)
    rev = convolve(st[::-1], room_ir(2.0, rng, damp=6000), 0.5)[:n][::-1]   # reversed reverb = swell
    return rev * np.clip((sec - t) / 0.02, 0, 1)[:, None]


def pad(sec, chord_hz, rng, cut=900, attack=1.5, release=2.0, voices=5, vib=0.004):
    """warm string-like pad: detuned saws, soft low pass, slow vibrato"""
    n = ns(sec)
    t = secs(n)
    x = np.zeros((n, 2))
    for i, f0 in enumerate(chord_hz):
        for v in range(voices):
            det = 1 + rng.uniform(-0.006, 0.006)
            lfo = 1 + vib * np.sin(2 * np.pi * rng.uniform(4.5, 5.8) * t + rng.uniform(0, 6))
            ph = np.cumsum(f0 * det * lfo / SR) + rng.uniform()
            s = 2 * (ph % 1) - 1
            x += pan(s, rng.uniform(-0.7, 0.7)) / voices
    x = bandpass(x, hi=cut, order=2)
    x = bandpass(x, lo=40, order=2)
    env = np.minimum(t / attack, 1) * np.clip((sec - t) / release, 0, 1)
    return x * env[:, None]


def rain_bed(n, rng, heavy=1.0):
    chans = []
    for _ in range(2):
        hiss = fft_shape(pink(n, rng), lambda f: np.exp(-((np.log(f) - np.log(3500)) / 1.0) ** 2)) * 0.9
        wash = fft_shape(rng.standard_normal(n), lambda f: np.exp(-((np.log(f) - np.log(7000)) / 0.7) ** 2)) * 0.25
        imp = np.zeros(n)
        cnt = int(n / SR * 2200 * heavy)
        idx = rng.integers(0, n, cnt)
        np.add.at(imp, idx, rng.uniform(-1, 1, cnt) * np.minimum(rng.pareto(3.0, cnt) + 0.2, 2.5))
        # each drop: a tiny click plus (sometimes) the bubble's ping
        click = fft_shape(imp, lambda f: (f / 4000) ** 0.5 / (1 + (f / 9000) ** 2))
        k = np.arange(ns(0.012))
        pings = np.zeros(n)
        pidx = rng.choice(idx, cnt // 6)
        for fr in (1300, 1900, 2600, 3400):
            sub = pidx[rng.uniform(size=len(pidx)) < 0.25]
            imp2 = np.zeros(n)
            np.add.at(imp2, sub, rng.uniform(0.2, 1, len(sub)))
            kern = np.sin(2 * np.pi * fr * k / SR) * np.exp(-k / (SR * 0.0025))
            pings += signal.fftconvolve(imp2, kern)[:n]
        low = fft_shape(brown(n, rng), lambda f: 1 / (1 + (f / 250) ** 4)) * 0.35
        x = hiss / np.std(hiss) * 0.18 + wash / np.std(wash) * 0.05 + click / (np.std(click) + 1e-9) * 0.05 \
            + pings / (np.std(pings) + 1e-9) * 0.015 + low / np.std(low) * 0.06
        chans.append(x)
    return np.stack(chans, axis=1)


def wind(n, rng, strength=1.0):
    t = secs(n)
    out = []
    for c in range(2):
        b = rng.standard_normal(n)
        gust = fft_shape(rng.standard_normal(n), lambda f: 1 / (1 + (f / 0.25) ** 2))
        gust = 0.5 + 0.5 * gust / np.max(np.abs(gust))
        cut = 220 + 600 * gust
        x = sweep_lowpass(b, cut, q=1.6, block=1024)
        out.append(x * (0.4 + 0.8 * gust))
    w = np.stack(out, axis=1)
    return w / np.max(np.abs(w)) * strength


# ============================================================ pieces
NOTE = lambda name: {"C": -9, "C#": -8, "D": -7, "D#": -6, "E": -5, "F": -4, "F#": -3, "G": -2, "G#": -1,
                     "A": 0, "A#": 1, "B": 2}[name[:-1]] + (int(name[-1]) - 4) * 12
HZ = lambda name: 440.0 * 2 ** (NOTE(name) / 12)


def intro_score():
    """locked to Intro.mp4: distant bolts 1.3 / 3.2, strike 5.0, 7.1, 9.4, title 11.0, 13.7, 15.4, end 16.5"""
    rng = np.random.default_rng(7)
    total = 19.0
    n = ns(total)
    t = secs(n)
    mix = np.zeros((n, 2))

    # bed: rain and wind breathing in, a low drone underneath
    bed = rain_bed(n, rng, 0.8) * 0.55 + wind(n, rng, 0.25)
    bed *= (np.clip(t / 2.5, 0, 1) * np.clip((17.8 - t) / 1.6, 0, 1))[:, None]
    mix += bed * 3.0
    drone = pad(total, [HZ("D1"), HZ("A1"), HZ("D2")], rng, cut=260, attack=3.0, release=2.0, voices=6)
    drone *= (0.35 + 0.65 * np.clip((t - 5.0) / 0.3, 0, 1))[:, None]
    mix += drone * 0.55

    # thunder, synced to the bolts in the film (sound a little after the flash: they are kilometres away)
    place(mix, thunder(8.0, 9.0, rng, crack=0.0, rolls=5), 1.3 + 0.55, 2.2)
    place(mix, thunder(8.0, 6.5, rng, crack=0.2, rolls=5), 3.2 + 0.45, 2.0)
    place(mix, thunder(9.0, 0.6, rng, crack=1.0, rolls=8, length_km=4), 5.0, 1.25)
    place(mix, thunder(7.0, 2.0, rng, crack=0.6, rolls=6), 7.1 + 0.18, 0.75)
    place(mix, thunder(7.0, 3.0, rng, crack=0.4, rolls=6), 9.4 + 0.3, 0.6)
    place(mix, thunder(8.0, 1.2, rng, crack=0.9, rolls=7), 11.0, 1.0)
    place(mix, thunder(6.0, 7.0, rng, crack=0.0, rolls=5), 13.7 + 0.5, 0.9)
    place(mix, thunder(4.5, 8.0, rng, crack=0.0, rolls=4), 15.4 + 0.5, 0.8)

    # risers into the two hits
    place(mix, riser(1.6, rng, 150, 1600), 5.0 - 1.6, 0.55)
    place(mix, riser(2.2, rng, 120, 2200), 11.0 - 2.2, 0.75)

    # strike 5.0: braam + drum ("XCollider presents")
    b1 = braam(4.5, [HZ("D1"), HZ("D2"), HZ("A2")], rng, cut_peak=2200, cut_hold=420)
    place(mix, convolve(pan(b1, 0), room_ir(3.5, rng, damp=3000, pre=0.03), 0.35), 5.0, 0.9)
    place(mix, drum_hit(rng, 120, 40), 5.0, 1.0)

    # the chase 5.0-11.0: a low pulsing ostinato that grows
    bpm = 126
    beat = 60 / bpm / 2
    seq = ["D2", "D2", "D3", "D2", "F2", "D2", "E2", "C2"]
    k = 0
    tt = 5.0 + beat * 2
    while tt < 10.85:
        f = HZ(seq[k % len(seq)])
        m = ns(beat * 0.95)
        tm = secs(m)
        ph = np.cumsum(np.full(m, f / SR))
        s = (2 * (ph % 1) - 1) + 0.6 * (2 * ((ph * 1.003) % 1) - 1)
        grow = 0.35 + 0.65 * (tt - 5.0) / 6.0
        s = sweep_lowpass(s, 200 + 1400 * grow * np.exp(-tm / 0.09), q=1.3) * np.exp(-tm / 0.2)
        place(mix, pan(s, 0.15 if k % 2 else -0.15), tt, 0.32 * grow)
        if k % 4 == 0:
            place(mix, drum_hit(rng, 90, 45, 1.2), tt, 0.28 * grow)
        tt += beat
        k += 1
    strings = pad(6.0, [HZ("D3"), HZ("F3"), HZ("A3")], rng, cut=1600, attack=4.5, release=0.2, voices=6, vib=0.006)
    place(mix, strings, 5.0, 0.35)

    # title 11.0: double braam, big drum, full chord that rings out
    b2 = braam(5.5, [HZ("D1"), HZ("A1"), HZ("D2"), HZ("F2")], rng, cut_peak=2600, cut_hold=520, voices=8)
    place(mix, convolve(pan(b2, 0), room_ir(4.5, rng, damp=2800, pre=0.03), 0.4), 11.0, 1.0)
    place(mix, drum_hit(rng, 130, 38, 3.5), 11.0, 1.1)
    place(mix, drum_hit(rng, 100, 40, 2.5), 11.0 + 60 / 70, 0.45)
    chord = pad(7.5, [HZ("D2"), HZ("A2"), HZ("D3"), HZ("F3"), HZ("A3"), HZ("D4")], rng, cut=2200, attack=0.25,
                release=3.5, voices=5, vib=0.005)
    place(mix, convolve(chord, room_ir(4.0, rng, damp=5000), 0.45), 11.0, 0.5)
    shimmer = pad(7.0, [HZ("A4"), HZ("D5"), HZ("F5")], rng, cut=6000, attack=1.5, release=3.0, voices=3, vib=0.008)
    place(mix, convolve(shimmer, room_ir(5.0, rng, damp=7000), 0.7), 11.4, 0.12)

    mix = bandpass(mix, lo=20, order=2)
    mix = compress(mix, -22.0, 3.5)
    mix = soft_limit(mix * 1.1, 1.4)
    mix *= np.clip((total - t) / 1.0, 0, 1)[:, None]
    return mix


def menu_music():
    """slow cinematic ambient loop in D minor: i - VI - III - VII, strings, sub, shimmer, soft piano"""
    rng = np.random.default_rng(84)
    bar = 6.0
    chords = [["D2", "A2", "D3", "F3", "A3"], ["A#1", "F2", "A#2", "D3", "F3"],
              ["F2", "C3", "F3", "A3", "C4"], ["C2", "G2", "C3", "E3", "G3"]]
    loop = bar * 8
    n = ns(loop)
    tail = ns(6.0)
    mix = np.zeros((n + tail, 2))
    for i in range(8):
        ch = chords[i % 4]
        p = pad(bar + 2.5, [HZ(c) for c in ch], rng, cut=1100 if i < 4 else 1500, attack=2.2, release=2.5,
                voices=5, vib=0.004)
        place(mix, p, i * bar - 0.3 if i else 0.0, 0.5)
        sub = np.sin(2 * np.pi * HZ(ch[0]) / 2 * secs(ns(bar + 1))) * np.minimum(secs(ns(bar + 1)) / 1.5, 1) \
            * np.clip((bar + 1 - secs(ns(bar + 1))) / 1.5, 0, 1)
        place(mix, sub, i * bar, 0.25)
        # soft piano notes from the chord, a few per bar
        for k in range(3 if i >= 2 else 1):
            f = HZ(ch[rng.integers(2, len(ch))]) * 2
            m = ns(4.0)
            tm = secs(m)
            s = sum(np.sin(2 * np.pi * f * h * tm) * np.exp(-tm * (1.2 + h * 0.9)) / h ** 1.3 for h in range(1, 6))
            s *= np.minimum(tm / 0.004, 1)
            place(mix, pan(s, rng.uniform(-0.5, 0.5)), i * bar + 0.8 + k * rng.uniform(1.4, 1.9), 0.1)
    # high shimmer in the second half
    sh = pad(loop / 2 + 2, [HZ("A4"), HZ("D5")], rng, cut=6000, attack=4.0, release=4.0, voices=3, vib=0.008)
    place(mix, sh, loop / 2 - 1, 0.07)
    # wrap the tail round so the loop is seamless, then a long hall
    mix[:tail] += mix[n:]
    mix = mix[:n]
    ir = room_ir(5.0, rng, damp=4500, pre=0.03)
    wet = np.stack([np.fft.irfft(np.fft.rfft(mix[:, c]) * np.fft.rfft(ir[:, c], n), n) for c in range(2)], axis=1)
    mix = mix * 0.55 + wet * 0.75
    mix = bandpass(mix, lo=28, order=2)
    return soft_limit(mix / np.max(np.abs(mix)) * 1.05, 1.2)


def thunder_strike_sfx():
    rng = np.random.default_rng(31)
    return thunder(10.0, 0.5, rng, crack=1.0, rolls=8, length_km=4)


def thunder_distant_sfx(seed):
    rng = np.random.default_rng(seed)
    return thunder(9.0, rng.uniform(6, 10), rng, crack=0.0, rolls=6)


def logo_hit():
    rng = np.random.default_rng(5)
    b = braam(4.0, [HZ("D1"), HZ("D2"), HZ("A2")], rng)
    x = convolve(pan(b, 0), room_ir(3.0, rng, damp=3000), 0.35)[:ns(4.0)]
    place(x, drum_hit(rng), 0.0, 1.0)
    return x


def rain_loop():
    rng = np.random.default_rng(12)
    n = ns(20.0)   # circular filters -> seamless
    x = rain_bed(n, rng, 1.0)
    t = secs(n)
    x *= (0.9 + 0.1 * np.sin(2 * np.pi * t / 10.0))[:, None]
    return x


def engine_loop():
    """4-cylinder around 1800 rpm: 60 firing pulses a second, built circular so it loops"""
    rng = np.random.default_rng(3)
    f0 = 60.0
    cycles = 120
    n = ns(cycles / f0)
    t = secs(n)
    period = SR / f0
    imp = np.zeros(n)
    for c in range(cycles):
        # uneven firing: each cylinder a little different, plus combustion jitter
        cyl = c % 4
        a = (1.0, 0.86, 0.95, 0.8)[cyl] * rng.uniform(0.85, 1.15)
        p = int(c * period + rng.normal(0, 6)) % n
        imp[p] += a
    # exhaust: resonant pulse response (pipe ~110 Hz and ~340 Hz), circular convolution
    k = secs(ns(0.03))
    kern = (np.sin(2 * np.pi * 110 * k) * np.exp(-k / 0.008) + 0.5 * np.sin(2 * np.pi * 340 * k) * np.exp(-k / 0.004)
            + 0.25 * np.sin(2 * np.pi * 760 * k) * np.exp(-k / 0.002))
    ex = np.fft.irfft(np.fft.rfft(imp) * np.fft.rfft(kern, n), n)
    # firing-locked mechanical rumble and intake hiss (noise modulated by the firing pulses)
    env = np.fft.irfft(np.fft.rfft(imp) * np.fft.rfft(np.exp(-k / 0.006), n), n)
    mech = fft_shape(rng.standard_normal(n), lambda f: np.exp(-((np.log(f) - np.log(1800)) / 0.8) ** 2)) * env
    low = fft_shape(rng.standard_normal(n), lambda f: 1 / (1 + (f / 90) ** 4)) * 0.6
    x = ex / np.std(ex) + mech / np.std(mech) * 0.12 + low / np.std(low) * 0.25
    x = fft_shape(x, lambda f: 1 / (1 + (f / 3500) ** 2) * (f / (f + 25)))
    st = np.stack([x, np.roll(x, ns(0.0007))], axis=1)
    return soft_limit(st / np.max(np.abs(st)) * 1.2, 1.5)


JOBS = {
    "intro": lambda: write_wav("S_IntroScore", intro_score(), 0.95),
    "menu": lambda: write_wav("S_MenuMusic", menu_music(), 0.8),
    "thunder": lambda: (write_wav("S_ThunderStrike", thunder_strike_sfx()),
                        write_wav("S_ThunderDistant_01", thunder_distant_sfx(11)),
                        write_wav("S_ThunderDistant_02", thunder_distant_sfx(22))),
    "logo": lambda: write_wav("S_LogoHit", logo_hit()),
    "rain": lambda: write_wav("S_RainLoop", rain_loop(), 0.8),
    "engine": lambda: write_wav("S_Engine_Loop", engine_loop(), 0.8),
}

if __name__ == "__main__":
    for j in (sys.argv[1:] or JOBS.keys()):
        JOBS[j]()
