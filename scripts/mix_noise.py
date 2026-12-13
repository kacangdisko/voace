"""Experiment E3: mix the recorded room noise into the baseline recordings at fixed SNRs.

    python -m scripts.mix_noise                          # -> data/noisy/snr20/, snr10/, snr5/ (same file names)
    python -m eval.replay data/noisy/snr10/*.wav --out results/noise-snr10

SNR is measured against active speech (Silero VAD segments), so pauses do not lower the speech level.
Each file gets its own stretch of the noise recording, chosen from its name, the same at every SNR.
"""
import argparse
import hashlib
from pathlib import Path

import numpy as np
import soundfile as sf

from coach.config import SAMPLE_RATE
from coach.vad import VAD
from scripts.prepare_data import DATA, RAW, decode

BASELINE = "*_en-[abc]_normal.wav"


def speech_power(x: np.ndarray) -> float:
    vad, segments = VAD(), []
    for i in range(0, len(x), 1600):
        segments += vad.accept(x[i:i + 1600])
    segments += vad.finish()
    speech = np.concatenate([x[int(s * SAMPLE_RATE):int(e * SAMPLE_RATE)] for s, e in segments])
    return float(np.mean(speech ** 2))


def mix(x: np.ndarray, noise: np.ndarray, snr_db: float, name: str) -> tuple[np.ndarray, bool]:
    start = int(hashlib.md5(name.encode()).hexdigest(), 16) % (len(noise) - len(x))
    n = noise[start:start + len(x)]
    gain = np.sqrt(speech_power(x) / (np.mean(n ** 2) * 10 ** (snr_db / 10)))
    y = x + gain * n
    peak = np.abs(y).max()
    return (y * 0.99 / peak if peak > 0.99 else y), bool(peak > 0.99)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--noise", type=Path, default=DATA / "noise" / "Noise.mp3")
    ap.add_argument("--snr", type=float, nargs="+", default=[20, 10, 5])
    ap.add_argument("--files", default=BASELINE, help=f"glob in data/raw (default {BASELINE})")
    a = ap.parse_args()

    noise, _ = decode(a.noise)
    files = sorted(RAW.glob(a.files))
    print(f"Noise: {len(noise) / SAMPLE_RATE / 60:.1f} min. {len(files)} files.")
    for snr in a.snr:
        out = DATA / "noisy" / f"snr{snr:g}"
        out.mkdir(parents=True, exist_ok=True)
        rescaled = 0
        for f in files:
            x, _ = sf.read(f, dtype="float32")
            y, scaled = mix(x, noise, snr, f.name)
            rescaled += scaled
            sf.write(out / f.name, y, SAMPLE_RATE, subtype="PCM_16")
        print(f"{out.relative_to(DATA.parent)}: {len(files)} files ({rescaled} scaled down to avoid clipping)")
