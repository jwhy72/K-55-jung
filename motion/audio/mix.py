"""Synthesize UI sounds, place each by its measured peak on the beat grid, mix with the song loop.

The song window is [t0, t0 + loop) from beats.json. Every UI sound is wrapped modulo the
loop length, so the WAV loops with no click.

Usage: python3 mix.py song.wav beats.json cues.json out.wav
"""
import json
import sys
import wave

import numpy as np

rng = np.random.default_rng(11)


def load(path):
    with wave.open(path) as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64) / 32768
    if ch > 1:
        x = x.reshape(-1, ch).mean(1)
    return x, sr


def hp(x, sr, fc):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / sr)
    r = (f / fc) ** 4
    return np.fft.irfft(X * (r / (1 + r)) ** 0.5, len(x))


def bp(x, sr, lo, hi):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / sr)
    r = (f / lo) ** 4
    g = (r / (1 + r)) ** 0.5 / (1 + (f / hi) ** 4) ** 0.5
    return np.fft.irfft(X * g, len(x))


def make_sfx(sr):
    def t_(d):
        return np.arange(int(d * sr)) / sr

    def blip(f, d, dec, amp):
        t = t_(d)
        return np.sin(2 * np.pi * f * t) * np.exp(-t / dec) * amp

    def noise_click(d, dec, lo, hi, amp):
        t = t_(d)
        return bp(rng.standard_normal(len(t)), sr, lo, hi) * np.exp(-t / dec) * amp

    def P(*sigs):
        n = max(len(z) for z in sigs)
        out = np.zeros(n)
        for z in sigs:
            out[: len(z)] += z
        return out

    s = {}
    s["press"] = P(noise_click(0.04, 0.003, 1500, 7000, 0.35), blip(1650, 0.05, 0.010, 0.22))
    s["grab"] = P(noise_click(0.04, 0.003, 1200, 6000, 0.30), blip(1250, 0.05, 0.012, 0.22))
    s["release"] = P(noise_click(0.035, 0.0025, 2500, 9000, 0.22), blip(2300, 0.04, 0.008, 0.14))
    s["tick"] = P(blip(3900, 0.03, 0.005, 0.16), noise_click(0.02, 0.0015, 5000, 12000, 0.10))
    a = blip(1318.5, 0.35, 0.10, 0.18)
    b = blip(1975.5, 0.35, 0.12, 0.16)
    succ = np.zeros(int(0.45 * sr))
    succ[: len(a)] += a
    off = int(0.07 * sr)
    succ[off:off + len(b)] += b
    s["success"] = succ

    def swoosh(d, amp, lo, hi):
        t = t_(d)
        e = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2.2
        e *= np.exp(-t / (d * 0.8))
        return bp(rng.standard_normal(len(t)), sr, lo, hi) * e * amp

    s["swoosh"] = swoosh(0.32, 0.20, 500, 4200)
    s["swoosh_s"] = swoosh(0.22, 0.13, 900, 5200)
    t = t_(0.16)
    f = 320 - 140 * (t / 0.16)
    s["rubber"] = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t / 0.05) * np.clip(t / 0.004, 0, 1) * 0.26
    tg = np.zeros(int(0.08 * sr))
    c1 = P(noise_click(0.03, 0.002, 1500, 8000, 0.30), blip(1400, 0.03, 0.006, 0.18))
    c2 = P(noise_click(0.03, 0.002, 2000, 9000, 0.24), blip(2100, 0.03, 0.006, 0.14))
    tg[: len(c1)] += c1
    o = int(0.028 * sr)
    tg[o:o + len(c2)] += c2
    s["toggle"] = tg
    s["key"] = P(noise_click(0.04, 0.004, 900, 6000, 0.26), blip(950, 0.04, 0.008, 0.10))
    s["enter"] = P(noise_click(0.06, 0.006, 500, 4500, 0.32), blip(620, 0.06, 0.014, 0.16))
    t = t_(0.12)
    f = 600 + 500 * (1 - np.exp(-t / 0.02))
    s["pop"] = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t / 0.035) * np.clip(t / 0.002, 0, 1) * 0.22
    return s


def peak_offset(x, sr):
    """Measured peak: max of a 1 ms RMS envelope, in samples."""
    w = max(sr // 1000, 1)
    e = np.sqrt(np.convolve(x ** 2, np.ones(w) / w, mode="same"))
    return int(np.argmax(e))


def main(song, beats_json, cues_json, out):
    x, sr = load(song)
    B = json.load(open(beats_json))
    cues = json.load(open(cues_json))["cues"]
    t0, period = B["t0"], B["period"]
    n = int(round(B["loop"] * sr))
    i0 = int(round(t0 * sr))
    music = x[i0:i0 + n].copy()
    sfx = make_sfx(sr)
    ui = np.zeros(n)
    report = []
    for c in cues:
        snd = sfx[c["sfx"]]
        pk = peak_offset(snd, sr)
        at = int(round(c["beat"] * period * sr)) - pk
        idx = (np.arange(len(snd)) + at) % n
        np.add.at(ui, idx, snd)
        report.append((c["beat"], c["sfx"], round(pk / sr * 1000, 1)))
    mix = music * 0.80 + ui * 0.95
    peak = np.max(np.abs(mix))
    if peak > 0.97:
        mix *= 0.97 / peak
    pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    # verify: measured peak of the UI bus lands on each cue
    worst = 0.0
    for c in cues:
        bt = int(round(c["beat"] * period * sr))
        a, b = bt - int(0.02 * sr), bt + int(0.02 * sr)
        seg = np.take(ui, np.arange(a, b) % n)
        w_ = sr // 1000
        e = np.sqrt(np.convolve(seg ** 2, np.ones(w_) / w_, mode="same"))
        err = (np.argmax(e) - (bt - a)) / sr * 1000
        worst = max(worst, abs(err))
    print(f"wrote {out}: {n / sr:.4f}s @ {sr} Hz, {len(cues)} cues, worst cue peak error {worst:.2f} ms")
    for r in report:
        print(f"  beat {r[0]:>5}: {r[1]:<9} peak at +{r[2]} ms in sample")


if __name__ == "__main__":
    main(*sys.argv[1:5])
