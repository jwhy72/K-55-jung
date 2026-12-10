"""120 BPM / 7 bar loop music + UI sound design + numpy beat analysis.

Outputs (out/):
  music.wav   - 14.000 s seamless loop, synthesized here (no third-party copyright)
  mix.wav     - music + UI sounds placed by measured peak
  beatgrid.json - analysis result (bpm, first downbeat, beat times)
"""
import json
import os
import numpy as np
from scipy.signal import butter, lfilter

SR = 48000
BPM = 120
BEAT = 60 / BPM
BARS = 7
T = BARS * 4 * BEAT  # 14.0 s
N = int(round(T * SR))
OUT = os.path.join(os.path.dirname(__file__), "out")
rng = np.random.default_rng(7)


def lp(x, fc, order=2):
    b, a = butter(order, fc / (SR / 2), "low")
    return lfilter(b, a, x)


def hp(x, fc, order=2):
    b, a = butter(order, fc / (SR / 2), "high")
    return lfilter(b, a, x)


def bp(x, lo, hi, order=2):
    b, a = butter(order, [lo / (SR / 2), hi / (SR / 2)], "band")
    return lfilter(b, a, x)


def env(n, a, d):
    """attack seconds, exponential decay time-constant d."""
    t = np.arange(n) / SR
    e = np.exp(-t / d)
    na = max(1, int(a * SR))
    e[:na] *= np.linspace(0, 1, na)
    return e


def midi(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def place(buf, sig, t0, gain=1.0):
    """circular placement so the loop tail wraps to the head."""
    i0 = int(round(t0 * SR)) % N
    n = len(sig)
    end = i0 + n
    if end <= N:
        buf[i0:end] += sig * gain
    else:
        k = N - i0
        buf[i0:] += sig[:k] * gain
        rest = sig[k:]
        while len(rest):
            m = min(N, len(rest))
            buf[:m] += rest[:m] * gain
            rest = rest[m:]


# ---------------------------------------------------------------- instruments
def kick():
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    f = 46 + 90 * np.exp(-t / 0.035)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) * env(n, 0.001, 0.16)
    click = hp(rng.standard_normal(n), 3000) * env(n, 0.0005, 0.004) * 0.15
    return np.tanh((s + click) * 1.4) * 0.9


def clap():
    n = int(0.3 * SR)
    noise = bp(rng.standard_normal(n), 900, 5200)
    e = np.zeros(n)
    for off in (0.0, 0.011, 0.022):
        i = int(off * SR)
        e[i:] += env(n - i, 0.0005, 0.012 if off < 0.02 else 0.09)
    return noise * e * 0.35


def hat(open_=False):
    n = int((0.18 if open_ else 0.06) * SR)
    s = hp(rng.standard_normal(n), 7000, 2)
    return s * env(n, 0.0005, 0.05 if open_ else 0.014) * 0.22


def epiano(freq, dur=1.2):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = (np.sin(2 * np.pi * freq * t)
         + 0.35 * np.sin(2 * np.pi * 2 * freq * t) * np.exp(-t / 0.25)
         + 0.12 * np.sin(2 * np.pi * 3.01 * freq * t) * np.exp(-t / 0.08))
    s *= env(n, 0.004, 0.55) * (1 + 0.15 * np.sin(2 * np.pi * 4.2 * t))
    return s


def pad(freqs, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for f in freqs:
        for det in (-0.12, 0.12):
            ff = f * 2 ** (det / 12)
            # band-limited soft saw (6 partials)
            for k in range(1, 7):
                s += np.sin(2 * np.pi * ff * k * t + k) / k ** 1.3
    s = lp(s, 1400)
    a = np.minimum(1, t / 0.35) * np.minimum(1, (dur - t) / 0.4).clip(0, 1)
    return s * a / (len(freqs) * 6)


def bass(freq, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(2 * np.pi * 2 * freq * t)
    e = np.minimum(1, t / 0.006) * np.exp(-t / 0.9) * np.minimum(1, (dur - t) / 0.03).clip(0, 1)
    return np.tanh(s * e * 1.3) * 0.5


def bell(freq):
    n = int(0.9 * SR)
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(2 * np.pi * freq * 3.98 * t) * np.exp(-t / 0.06)
    return s * env(n, 0.002, 0.28)


# F major, 7 bars, last bar turns back to bar 1
CHORDS = [
    [53, 57, 60, 64, 67],  # Fmaj9
    [52, 55, 59, 62],      # Em7
    [50, 53, 57, 60, 64],  # Dm9
    [48, 52, 55, 59],      # Cmaj7
    [46, 50, 53, 57],      # Bbmaj7
    [45, 48, 52, 55],      # Am7
    [43, 46, 50, 53],      # Gm7 (-> C on beat 3)
]
ROOTS = [41, 40, 38, 36, 34, 33, 31]


def music():
    drums = np.zeros(N)
    keys = np.zeros(N)
    pads = np.zeros(N)
    low = np.zeros(N)
    arp = np.zeros(N)
    K, C = kick(), clap()
    for b in range(BARS * 4):
        t = b * BEAT
        place(drums, K, t, 1.0 if b % 2 == 0 else 0.72)
        if b % 4 in (1, 3):
            place(drums, C, t)
        place(drums, hat(), t, 0.5)
        place(drums, hat(b % 4 == 3), t + BEAT / 2, 1.0)
    for bar in range(BARS):
        t0 = bar * 4 * BEAT
        ch = CHORDS[bar]
        root = ROOTS[bar]
        if bar == BARS - 1:
            segs = [(0, 2, ch, root), (2, 2, [48, 53, 55, 58], 36)]  # C7sus4
        else:
            segs = [(0, 4, ch, root)]
        for (sb, nb, notes, r) in segs:
            ts = t0 + sb * BEAT
            place(pads, pad([midi(m) for m in notes], nb * BEAT + 0.3), ts)
            # bass: 1, &2, 3 (+ ghost on &4)
            pattern = [(0, 1.4), (1.5, 0.4), (2, 1.4), (3.5, 0.4)] if nb == 4 else [(0, 1.0), (1.5, 0.4)]
            for (bo, du) in pattern:
                place(low, bass(midi(r), du * BEAT), ts + bo * BEAT)
            # e-piano stabs: 1 and &2
            for (bo, g) in ((0, 1.0), (1.5, 0.7)) if nb == 4 else ((0, 1.0), (1.5, 0.6)):
                if bo < nb:
                    for m in notes[1:]:
                        place(keys, epiano(midi(m + 12)), ts + bo * BEAT, g / len(notes))
            # bell arpeggio on 8ths, quiet
            tones = [m + 24 for m in notes[1:]]
            for k in range(nb * 2):
                place(arp, bell(midi(tones[(k * 2 + bar) % len(tones)])), ts + k * BEAT / 2,
                      0.08 if k % 2 else 0.11)
    keys = lp(keys, 3500)
    mix = drums * 0.9 + keys * 0.55 + pads * 0.5 + low * 0.6 + arp
    # sidechain-ish duck on beats (pure function of time)
    tt = (np.arange(N) / SR) % BEAT
    duck = 1 - 0.28 * np.exp(-tt / 0.09)
    mix = drums * 0.9 + (mix - drums * 0.9) * duck
    return mix


# ---------------------------------------------------------------- UI sounds
def s_click(bright=1.0):
    n = int(0.05 * SR)
    t = np.arange(n) / SR
    nz = bp(rng.standard_normal(n), 2500 * bright, 7000) * env(n, 0.0003, 0.003)
    tone = np.sin(2 * np.pi * 1900 * bright * t) * env(n, 0.0005, 0.008) * 0.5
    return (nz + tone) * 0.5


def s_pop():
    n = int(0.16 * SR)
    t = np.arange(n) / SR
    f = 420 + 420 * np.exp(-t / 0.02)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.003, 0.04) * 0.35


def s_key(deep=False):
    n = int(0.08 * SR)
    t = np.arange(n) / SR
    nz = lp(rng.standard_normal(n), 3800 if not deep else 2200) * env(n, 0.0004, 0.006)
    body = np.sin(2 * np.pi * (230 if not deep else 150) * t) * env(n, 0.001, 0.02) * 0.6
    return (nz * 0.6 + body) * 0.45


def s_chime(a=88, b=95):
    n = int(1.0 * SR)
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * midi(a) * t) * env(n, 0.002, 0.25)
    s2 = np.zeros(n)
    i = int(0.06 * SR)
    s2[i:] = np.sin(2 * np.pi * midi(b) * t[: n - i]) * env(n - i, 0.002, 0.3)
    return (s + s2) * 0.18


def s_tick():
    n = int(0.03 * SR)
    t = np.arange(n) / SR
    return np.sin(2 * np.pi * 3200 * t) * env(n, 0.0003, 0.004) * 0.18


def s_swish():
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    s = bp(rng.standard_normal(n), 1500, 6000)
    e = np.sin(np.pi * np.minimum(1, t / 0.3)) ** 2
    return s * e * 0.06


def peak_index(sig):
    e = np.abs(sig)
    w = int(0.002 * SR)
    e = np.convolve(e, np.ones(w) / w, mode="same")
    return int(np.argmax(e))


# event time (s) -> sound. Times must match index.html timeline.
B = lambda n: n * BEAT
SFX = [
    (B(1), "click"), (B(1) + 0.11, "clickup"),
    (B(3), "chime_lo"),
    (B(4), "pop"),
    (B(5), "click"),
    (B(6), "click"),
    (B(7), "click"), (B(9), "clickup"),
    (B(10), "pop"),
    (B(11), "click"), (B(12), "clickup"),
    (B(13), "pop"),
    (B(14), "click"),
    (B(15), "pop"),
    (B(16), "click"), (B(17), "click"),
    (B(18), "swish"),
    (B(19), "tick"), (B(20), "tick"),
    (B(21), "pop"),
    (B(21) + 0.25, "key"),
    (B(22), "pop"),
    (B(22) + 0.25, "key"), (B(23), "key"), (B(24), "key"),
    (B(25), "enter"),
    (B(26), "chime"),
    (B(27), "pop"),
]
BANK = {
    "click": s_click(), "clickup": s_click(1.3) * 0.6, "pop": s_pop(), "key": s_key(),
    "enter": s_key(True) * 1.2, "chime": s_chime(), "chime_lo": s_chime(84, 91),
    "tick": s_tick(), "swish": s_swish(),
}


# ---------------------------------------------------------------- analysis
def beat_grid(x):
    hop = 512
    win = 2048
    frames = 1 + (len(x) - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(frames)[:, None]
    spec = np.abs(np.fft.rfft(x[idx] * np.hanning(win), axis=1))
    freqs = np.fft.rfftfreq(win, 1 / SR)
    spec = np.log1p(spec * 10)
    spec_low = spec[:, freqs < 200]
    flux_low = np.maximum(0, np.diff(spec_low, axis=0)).sum(axis=1)
    flux_low = np.concatenate([[0], flux_low])
    flux = np.maximum(0, np.diff(spec, axis=0)).sum(axis=1)
    flux = np.concatenate([[0], flux])
    flux -= np.convolve(flux, np.ones(16) / 16, mode="same")
    flux = np.maximum(flux, 0)
    fps = SR / hop
    # tempo by autocorrelation, 70-180 BPM
    ac = np.correlate(flux, flux, mode="full")[len(flux) - 1:]
    lags = np.arange(len(ac))
    bpms = 60 * fps / np.maximum(lags, 1)
    mask = (bpms > 70) & (bpms < 180)
    lag = lags[mask][np.argmax(ac[mask])]
    # refine with parabolic interpolation
    if 1 <= lag < len(ac) - 1:
        a, b_, c = ac[lag - 1], ac[lag], ac[lag + 1]
        lag = lag + 0.5 * (a - c) / (a - 2 * b_ + c)
    bpm = 60 * fps / lag
    period = lag
    # phase: comb sum over candidate offsets
    best, best_off = -1, 0
    for off in np.linspace(0, period, 200, endpoint=False):
        pos = np.arange(off, len(flux) - 1, period)
        sc = np.interp(pos, np.arange(len(flux)), flux_low).sum()
        if sc > best:
            best, best_off = sc, off
    beat0 = (best_off * hop + win) / SR - 0.5 * win / SR - 0.75 * hop / SR
    beat0 = beat0 % (60 / bpm)
    beats = np.arange(beat0, len(x) / SR, 60 / bpm)
    # refine: least-squares fit of grid to local low-band onset peaks
    tf = np.arange(len(flux_low)) * hop / SR + (win / 2 - 0.75 * hop) / SR
    from scipy.signal import hilbert
    lowenv = np.abs(hilbert(lp(x, 120, 4)))
    lowenv = np.convolve(lowenv, np.ones(96) / 96, mode="same")
    peaks_t = []
    for bt in beats:
        a, b_ = int((bt - 0.06) * SR), int((bt + 0.06) * SR)
        a = max(a, 0)
        seg = lowenv[a:b_]
        if len(seg) < 10:
            continue
        on = np.argmax(np.diff(seg))
        peaks_t.append((a + on) / SR)
    k = np.arange(len(peaks_t))
    pt = np.array(peaks_t)
    slope, icpt = np.polyfit(k, pt, 1)
    keep = np.abs(pt - (icpt + slope * k)) < 0.004
    slope, icpt = np.polyfit(k[keep], pt[keep], 1)
    lag_ms = 0.0037  # envelope-detector latency measured on isolated kick
    icpt -= lag_ms
    bpm = 60 / slope
    icpt -= np.round(icpt / slope) * slope  # extend grid back to t~0
    beats = icpt + slope * np.arange(int(round(len(x) / SR / slope)))
    # downbeat: harmony novelty between consecutive beats (chords change on bar lines)
    spec_mid = spec[:, (freqs > 200) & (freqs < 700)]
    prof = []
    for bt in beats:
        m_ = (tf >= bt + 0.05) & (tf < bt + 0.45)
        v = spec_mid[m_].mean(axis=0) if m_.any() else np.zeros(spec_mid.shape[1])
        prof.append(v / (np.linalg.norm(v) + 1e-9))
    strength = np.zeros(4)
    for i in range(len(prof)):
        strength[i % 4] += np.linalg.norm(prof[i] - prof[i - 1])
    down = int(np.argmax(strength))
    return float(bpm), float(beats[down]), beats


def main():
    os.makedirs(OUT, exist_ok=True)
    m = music()
    m = m / np.max(np.abs(m)) * 0.8
    ui = np.zeros(N)
    peaks = {}
    for (t, name) in SFX:
        s = BANK[name]
        pk = peak_index(s)
        peaks[name] = pk / SR
        place(ui, s, t - pk / SR)
    mix = np.tanh((m * 0.85 + ui * 1.0) * 1.1)
    mix = mix / np.max(np.abs(mix)) * 0.89
    bpm, down, beats = beat_grid(m)
    import wave
    for name, sig in (("music.wav", m), ("mix.wav", mix)):
        st = np.stack([sig, sig], axis=1)
        data = (np.clip(st, -1, 1) * 32767).astype("<i2").tobytes()
        with wave.open(os.path.join(OUT, name), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(data)
    # loop seam check: RMS jump across wrap boundary
    seam = float(np.abs(mix[-1] - mix[0]))
    res = {"bpm": round(bpm, 3), "first_downbeat_s": round(down, 4),
           "n_beats": int(len(beats)), "beat_err_ms_max": round(float(
               np.max(np.abs(beats - np.round(beats / BEAT) * BEAT))) * 1000, 2),
           "sfx_peak_offsets_ms": {k: round(v * 1000, 2) for k, v in peaks.items()},
           "seam_sample_jump": round(seam, 4), "duration_s": T}
    with open(os.path.join(OUT, "beatgrid.json"), "w") as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
