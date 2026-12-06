"""Beat grid + downbeat analysis with numpy only.

1. Spectral-flux onset envelope (STFT, log magnitude).
2. Tempo from the onset autocorrelation (90-160 BPM), parabolic refinement.
3. Beat phase from a comb over the envelope, each beat snapped to the local
   onset peak (+-35 ms), then a least-squares line through the snapped beats.
4. Downbeat = beat position (mod 4) with the largest harmonic novelty
   (chord changes happen on bar lines).
5. Start = first downbeat that has harmonic content (skips drum-only intros).

Usage: python3 analyze_beats.py song.wav beats.json [n_beats=28]
"""
import json
import sys
import wave

import numpy as np

HOP = 256
NFFT = 2048


def load(path):
    with wave.open(path) as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64) / 32768
    if ch > 1:
        x = x.reshape(-1, ch).mean(1)
    return x, sr


def stft_mag(x):
    win = np.hanning(NFFT)
    n = 1 + (len(x) - NFFT) // HOP
    frames = np.lib.stride_tricks.as_strided(x, (n, NFFT), (x.strides[0] * HOP, x.strides[0]))
    return np.abs(np.fft.rfft(frames * win, axis=1))


def main(path, out, n_beats=28):
    x, sr = load(path)
    S = stft_mag(x)
    freqs = np.fft.rfftfreq(NFFT, 1 / sr)
    fps = sr / HOP
    L = np.log1p(100 * S)
    flux = np.maximum(np.diff(L, axis=0), 0)
    onset = np.concatenate([[0], flux.sum(1)])
    onset -= np.convolve(onset, np.ones(16) / 16, mode="same")
    onset = np.maximum(onset, 0)
    tframe = (np.arange(len(onset)) * HOP + NFFT / 2) / sr

    # tempo
    ac = np.correlate(onset - onset.mean(), onset - onset.mean(), mode="full")[len(onset) - 1:]
    lo, hi = int(fps * 60 / 160), int(fps * 60 / 90)
    k = lo + int(np.argmax(ac[lo:hi]))
    a, b, c = ac[k - 1], ac[k], ac[k + 1]
    k_ref = k + 0.5 * (a - c) / (a - 2 * b + c)
    period = k_ref / fps

    # phase via comb
    n_ph = int(period * fps)
    scores = []
    for ph in range(n_ph):
        idx = np.arange(ph, len(onset), period * fps).astype(int)
        scores.append(onset[idx].sum())
    phase = int(np.argmax(scores)) / fps

    # snap every beat to its local onset peak
    beats = []
    t = phase
    win = int(0.035 * fps)
    while t < tframe[-1] - period:
        i = int(round(t * fps))
        a_, b_ = max(i - win, 0), min(i + win + 1, len(onset))
        j = a_ + int(np.argmax(onset[a_:b_]))
        if onset[j] > 0.15 * onset.max():
            beats.append(tframe[j])
        t += period
    beats = np.array(beats)
    # time-domain refinement: steepest rise of a 1 ms RMS envelope within +-30 ms
    hop1 = sr // 1000
    nb = len(x) // hop1
    rms = np.sqrt((x[: nb * hop1].reshape(nb, hop1) ** 2).mean(1))
    rise = np.diff(np.log(rms + 1e-5), prepend=np.log(rms[0] + 1e-5))
    rise = np.convolve(rise, np.ones(3) / 3, mode="same")
    ref = []
    for bt in beats:
        i = int(round(bt * 1000))
        a_, b_ = max(i - 30, 0), min(i + 31, nb)
        ref.append((a_ + int(np.argmax(rise[a_:b_]))) / 1000.0)
    beats = np.array(ref)
    # least-squares grid
    idx = np.round((beats - beats[0]) / period)
    A = np.vstack([idx, np.ones_like(idx)]).T
    (per_fit, off_fit), *_ = np.linalg.lstsq(A, beats, rcond=None)
    resid = beats - (idx * per_fit + off_fit)

    # downbeat via harmonic novelty per beat (200-2000 Hz)
    band = (freqs > 200) & (freqs < 2000)
    H = S[:, band]
    grid = off_fit + per_fit * np.arange(int((tframe[-1] - off_fit) / per_fit))
    prof = []
    for g in grid:
        i0, i1 = int(g * fps), int((g + per_fit) * fps)
        prof.append(H[i0:max(i1, i0 + 1)].mean(0))
    prof = np.array(prof)
    prof_n = prof / (np.linalg.norm(prof, axis=1, keepdims=True) + 1e-9)
    nov = np.concatenate([[0], 1 - (prof_n[1:] * prof_n[:-1]).sum(1)])
    energy = prof.sum(1)
    harmonic = energy > 0.25 * np.median(energy[energy > 0])
    nov = nov * harmonic
    pos = np.array([nov[m::4].mean() for m in range(4)])
    down = int(np.argmax(pos))
    start_i = next(i for i in range(down, len(grid), 4) if harmonic[i] and (i == 0 or harmonic[i - 1] or nov[i] > 0))
    # skip a downbeat that only *starts* the harmony if the previous bar had none (that IS the start)
    t0 = grid[start_i]
    rel = [float(per_fit * k) for k in range(n_beats + 1)]
    res = {
        "source": path,
        "bpm": round(60 / per_fit, 4),
        "period": per_fit,
        "t0": float(t0),
        "loop": per_fit * n_beats,
        "beats": rel,
        "downbeat_phase_scores": pos.round(4).tolist(),
        "max_abs_beat_residual_ms": float(np.abs(resid).max() * 1000),
        "n_detected_beats": int(len(beats)),
    }
    with open(out, "w") as f:
        json.dump(res, f, indent=2)
    print(json.dumps({k: v for k, v in res.items() if k != "beats"}, indent=2))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 28)
