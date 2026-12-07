"""Original 120 BPM track, synthesized with numpy only (no samples, no licence issues).

Structure: 0.37 s silence + 1 intro bar (kick + hats) + the 7-bar cycle three times.
The 7-bar cycle is rendered circularly (tails wrap around), so any 7-bar window
that starts on a cycle downbeat loops seamlessly.

Usage: python3 gen_music.py out.wav
"""
import sys
import wave

import numpy as np

SR = 48000
BPM = 120.0
BEAT = 60.0 / BPM
BARS = 7
CYCLE_BEATS = BARS * 4
CYCLE = int(round(CYCLE_BEATS * BEAT * SR))
LEAD = 0.37
rng = np.random.default_rng(7)


def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def lowpass(x, fc, order=2):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / (1 + (f / fc) ** (2 * order)) ** 0.5
    return np.fft.irfft(X, len(x))


def highpass(x, fc, order=2):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    r = (f / fc) ** (2 * order)
    X *= (r / (1 + r)) ** 0.5
    return np.fft.irfft(X, len(x))


def bandpass(x, lo, hi):
    return lowpass(highpass(x, lo), hi)


def add(buf, sig, t, circular=True):
    i = int(round(t * SR))
    n = len(sig)
    if circular:
        idx = (np.arange(n) + i) % len(buf)
        np.add.at(buf, idx, sig)
    else:
        a, b = max(i, 0), min(i + n, len(buf))
        if b > a:
            buf[a:b] += sig[a - i:b - i]


def env(n, attack, decay):
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-t / decay)


def kick():
    n = int(0.42 * SR)
    t = np.arange(n) / SR
    f = 46 + 95 * np.exp(-t / 0.032)
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t / 0.20)
    click = highpass(rng.standard_normal(n), 2500) * np.exp(-t / 0.0025) * 0.25
    return (body + click) * 0.95


def clap():
    n = int(0.30 * SR)
    t = np.arange(n) / SR
    noise = bandpass(rng.standard_normal(n), 900, 5200)
    e = np.zeros(n)
    for k, d in enumerate([0.0, 0.010, 0.021]):
        e += np.where(t >= d, np.exp(-(t - d) / (0.006 if k < 2 else 0.075)), 0)
    return noise * e * 0.30


def hat(open_=False):
    n = int((0.30 if open_ else 0.06) * SR)
    t = np.arange(n) / SR
    noise = highpass(rng.standard_normal(n), 7000)
    return noise * np.exp(-t / (0.09 if open_ else 0.012)) * (0.14 if open_ else 0.11)


def crash():
    n = int(1.6 * SR)
    t = np.arange(n) / SR
    noise = highpass(rng.standard_normal(n), 4500)
    return noise * np.exp(-t / 0.45) * 0.06


def tone(freq, dur, attack, decay, harm=(1.0, 0.3, 0.1), detune=0.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for k, a in enumerate(harm, start=1):
        for dt in ((-detune, detune) if detune else (0.0,)):
            s += a * np.sin(2 * np.pi * freq * k * (1 + dt) * t)
    return s * env(n, attack, decay)


CHORDS = [
    [57, 60, 64, 67, 71],  # Am9
    [53, 57, 60, 64],      # Fmaj7
    [60, 64, 67, 74],      # Cadd9
    [55, 59, 62, 64],      # G6
    [57, 60, 64, 67, 71],  # Am9
    [53, 57, 60, 64],      # Fmaj7
    [52, 57, 59, 62],      # E7sus4
]
ROOTS = [45, 41, 48, 43, 45, 41, 40]


def cycle():
    drums = np.zeros(CYCLE)
    music = np.zeros(CYCLE)
    pad = np.zeros(CYCLE)
    K, C, H, HO = kick(), clap(), hat(), hat(True)
    for b in range(CYCLE_BEATS):
        t = b * BEAT
        add(drums, K, t)
        if b % 4 in (1, 3):
            add(drums, C, t)
        add(drums, H * 0.6, t + 0.25 * BEAT)
        add(drums, HO if b % 4 == 3 else H, t + 0.5 * BEAT)
        add(drums, H * 0.5, t + 0.75 * BEAT)
    add(drums, crash(), 0.0)
    for bar in range(BARS):
        t0 = bar * 4 * BEAT
        ch = CHORDS[bar]
        for off, vel in ((0.0, 1.0), (1.5, 0.7), (2.5, 0.55)):
            for n in ch:
                add(music, tone(midi(n), 0.9, 0.004, 0.22, (1.0, 0.35, 0.12), 0.0015) * 0.055 * vel, t0 + off * BEAT)
        for n in ch:
            add(pad, tone(midi(n), 4 * BEAT + 0.6, 0.25, 1.6, (1.0, 0.2), 0.003) * 0.03, t0)
        root = midi(ROOTS[bar])
        for off in (0.5, 1.5, 2.5, 3.5, 3.75):
            add(music, tone(root, 0.3, 0.003, 0.11, (1.0, 0.45, 0.12)) * (0.30 if off != 3.75 else 0.18), t0 + off * BEAT)
    # sidechain pump on pad and chords
    tt = (np.arange(CYCLE) / SR) % BEAT
    pump = 1 - 0.55 * np.exp(-tt / 0.11)
    pad = lowpass(pad, 2400) * pump
    music = music * (0.75 + 0.25 * pump)
    return drums + music + pad


def intro_bar():
    buf = np.zeros(int(4 * BEAT * SR) + SR)
    K, H = kick(), hat()
    for b in range(4):
        add(buf, K * 0.8, b * BEAT, circular=False)
        add(buf, H * 0.6, (b + 0.5) * BEAT, circular=False)
    return buf


def main(out):
    cyc = cycle()
    lead = int(LEAD * SR)
    intro = intro_bar()
    bar = int(4 * BEAT * SR)
    total = lead + bar + 3 * CYCLE
    mix = np.zeros(total)
    mix[lead:lead + len(intro)] += intro[: total - lead]
    mix[lead + bar:] += np.tile(cyc, 3)
    # gentle fade at the very end of the file only
    f = int(0.5 * SR)
    mix[-f:] *= np.linspace(1, 0, f)
    mix /= np.max(np.abs(mix)) / 0.89
    pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(f"wrote {out}: {total / SR:.3f}s, cycle {CYCLE / SR:.3f}s, first cycle downbeat at {(lead + bar) / SR:.3f}s (ground truth)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "song.wav")
