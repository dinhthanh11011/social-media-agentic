"""A soft music bed made on this machine: warm pads, a slow plucked pattern, a low pulse. No licence, no download.

Used when a track cannot be fetched. Everything is derived from the seed, so one topic always gets the same bed."""
import wave
from pathlib import Path

import numpy as np

SR = 48000
# Chord loops as semitones from the key note: gentle, unresolved, no strong drama.
LOOPS = [[(0, 4, 7, 11), (9, 12, 16, 19), (5, 9, 12, 16), (7, 11, 14, 17)],
         [(0, 3, 7, 10), (8, 12, 15, 19), (3, 7, 10, 14), (10, 14, 17, 20)],
         [(0, 4, 7, 14), (4, 7, 11, 14), (5, 9, 12, 16), (5, 8, 12, 14)]]


def _hz(note: float) -> float:
    return 440.0 * 2 ** ((note - 69) / 12)


def _lowpass(x: np.ndarray, cut: float) -> np.ndarray:
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(np.fft.rfft(x) / np.sqrt(1 + (f / cut) ** 4), len(x))


def _reverb(x: np.ndarray, rng: np.random.Generator, seconds: float = 2.2) -> np.ndarray:
    n = int(seconds * SR)
    tail = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 3.0)
    tail = _lowpass(tail, 3500)
    tail /= np.sqrt((tail ** 2).sum())
    size = len(x) + n
    return np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(tail, size), size)[:len(x)]


def make(seconds: float, seed: int) -> np.ndarray:
    """Stereo float array, peak about 0.5."""
    rng = np.random.default_rng(seed)
    key, bpm = int(rng.integers(50, 57)), float(rng.integers(76, 93))
    loop, beat = LOOPS[int(rng.integers(len(LOOPS)))], 60 / bpm
    bar, n = 4 * beat, int(seconds * SR)
    dry, pads = np.zeros((2, n + SR * 8)), np.zeros((2, n + SR * 8))
    order = rng.permutation([0, 1, 2, 3, 2, 1, 3, 1])

    def add(buf, at, sig, pan):
        a = int(at * SR)
        if a < n:
            buf[0, a:a + len(sig)] += sig * np.cos(pan * np.pi / 2)
            buf[1, a:a + len(sig)] += sig * np.sin(pan * np.pi / 2)

    for b in range(int(seconds / bar) + 1):
        chord, t0 = loop[b % 4], b * bar
        t = np.arange(int((bar + 1.6) * SR)) / SR
        env = np.minimum(1, t / 0.9) * np.minimum(1, np.maximum(0, (bar + 1.6 - t) / 1.6))
        for k, s in enumerate(chord):
            f = _hz(key + s)
            for det, pan in ((0.9985, 0.25), (1.0015, 0.75)):
                ph = 2 * np.pi * f * det * t + rng.uniform(0, 6.28)
                add(pads, t0, 0.05 * env * (np.sin(ph) + 0.28 * np.sin(2 * ph) + 0.10 * np.sin(3 * ph)), pan)
        # Low root on beats one and three, felt more than heard.
        for half in (0, 2):
            tb = np.arange(int(beat * 1.9 * SR)) / SR
            add(dry, t0 + half * beat, 0.16 * np.sin(2 * np.pi * _hz(key - 12 + chord[0] % 12) * tb)
                * np.minimum(1, tb / 0.02) * np.exp(-tb * 1.6), 0.5)
        # The pattern enters after two bars and rests in every eighth one, so the ear never tires of it.
        if b >= 2 and b % 8 != 7:
            for j in range(8):
                if rng.random() < 0.22:
                    continue
                f = _hz(key + 12 + chord[order[j]])
                tp = np.arange(int(1.6 * SR)) / SR
                pluck = (np.sin(2 * np.pi * f * tp + 0.9 * np.exp(-tp * 9) * np.sin(4 * np.pi * f * tp))
                         * np.minimum(1, tp / 0.004) * np.exp(-tp * 4.2))
                add(dry, t0 + j * beat / 2 + rng.normal(0, 0.006) + 0.02, 0.07 * rng.uniform(0.6, 1.0) * pluck, 0.3 + 0.4 * (j % 2))
    out = []
    for ch in range(2):
        d, p = dry[ch, :n], _lowpass(pads[ch, :n], 1500)
        out.append(_lowpass(d + p + 0.55 * _reverb(d + 0.5 * p, rng), 7000))
    x = np.stack(out)
    return 0.5 * x / np.abs(x).max()


def write(path: Path, seconds: float, seed: int) -> None:
    pcm = (make(seconds, seed).T * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
