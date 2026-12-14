"""Analyse du rythme de la musique : tempo, grille des temps et attaques fortes.

Usage : python src/beats.py assets/music/ancient-war.mp3
Écrit le fichier .beats.json à côté de la musique (mis en cache, recalculé si absent).
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

SR = 22050
HOP = 256
NFFT = 1024


def _decode(path: Path) -> np.ndarray:
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
        check=True, capture_output=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768


def analyse(path: Path) -> dict:
    x = _decode(path)
    frames = np.lib.stride_tricks.sliding_window_view(x, NFFT)[::HOP] * np.hanning(NFFT)
    spec = np.log1p(10 * np.abs(np.fft.rfft(frames, axis=1)))
    flux = np.concatenate([[0.0], np.maximum(0, np.diff(spec, axis=0)).sum(1)])
    flux = (flux - np.convolve(flux, np.ones(16) / 16, "same")).clip(0)
    fps = SR / HOP

    # Tempo par autocorrélation (70-180 BPM)
    ac = np.correlate(flux, flux, "full")[len(flux) - 1:]
    lags = np.arange(len(ac))
    bpm = 60 * fps / np.maximum(lags, 1)
    ok = (bpm > 70) & (bpm < 180)
    period = int(lags[ok][np.argmax(ac[ok])])
    phase = int(np.argmax([flux[p::period].sum() for p in range(period)]))

    beats, t = [], phase
    while t < len(flux):
        a, b = max(0, t - 3), min(len(flux), t + 4)
        beats.append((a + int(np.argmax(flux[a:b]))) / fps)
        t += period

    thr = np.percentile(flux, 97)
    strong = [i / fps for i in range(1, len(flux) - 1)
              if flux[i] > thr and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]]
    return {
        "tempo": 60 * fps / period,
        "duration": len(x) / SR,
        "beats": beats,
        "strong": strong,
    }


def load(path: Path) -> dict:
    cache = path.with_suffix(".beats.json")
    if cache.exists():
        return json.loads(cache.read_text())
    data = analyse(path)
    cache.write_text(json.dumps(data))
    return data


if __name__ == "__main__":
    d = load(Path(sys.argv[1]))
    print(f"Tempo ≈ {d['tempo']:.1f} BPM, {len(d['beats'])} temps, durée {d['duration']:.1f} s")
