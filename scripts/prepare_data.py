"""Convert recordings in data/original/<Speaker>/ to 16 kHz mono WAV in data/raw/.

    python scripts/prepare_data.py

Output names: S01_en-a_slow.wav = speaker ID, script, speed.
Scripts: en-a, en-af (EN-A read with fillers), en-b, en-c, mix-a (Indonesian-English), mix-af (MIX-A read
with fillers), id-a (EN-A in pure Indonesian), free (unscripted).
Also writes data/metadata.csv (one row per file), data/speakers.csv (name -> ID, keep private)
and adds reference transcripts from data/scripts/<script>.txt to data/refs.txt.
"""
import csv
from pathlib import Path

import av
import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
ORIGINAL, RAW, DATA = ROOT / "data" / "original", ROOT / "data" / "raw", ROOT / "data"
SR = 16000
AUDIO = {".wav", ".m4a", ".mp3", ".flac", ".aac", ".ogg"}
SPEEDS = {"slow": "slow", "medium": "normal", "normal": "normal", "fast": "fast"}
MIC = "laptop built-in"  # recording protocol: every speaker used their own laptop's built-in mic


def classify(name: str) -> tuple[str, str]:
    """Map a free-form recording name ("Fast EN-A", "EN-A-F with filters") to (script, speed)."""
    n = name.lower()
    if "unscripted" in n:
        return "free", "normal"
    if "mix" in n:
        with_fillers = any(k in n for k in ("filler", "filter", "mix-a-f", "mix-af"))
        return ("mix-af" if with_fillers else "mix-a"), "normal"
    if "id-a" in n or "indonesia" in n:
        return "id-a", "normal"
    if "en-a-f" in n or "filler" in n:
        return "en-af", "normal"
    for script in ("en-b", "en-c"):
        if script in n:
            return script, "normal"
    if "en-a" in n and (speed := next((v for k, v in SPEEDS.items() if k in n), None)):
        return "en-a", speed
    raise ValueError(f"Cannot classify recording {name!r}; rename it")


def decode(path: Path) -> tuple[np.ndarray, str]:
    """Any audio file -> float32 mono 16 kHz, plus the recording app's tag if present."""
    with av.open(str(path)) as f:
        tag = f.metadata.get("encoder", "")
        expected = (f.duration or 0) / 1e6
        rs = av.AudioResampler(format="flt", layout="mono", rate=SR)
        frames = []
        for packet in f.demux(audio=0):
            try:
                frames += [r for frame in packet.decode() for r in rs.resample(frame)]
            except av.error.InvalidDataError:
                pass  # Apple Voice Memos ALAC files often end with an empty, undecodable frame
        frames += rs.resample(None)
    audio = np.concatenate([fr.to_ndarray().reshape(-1) for fr in frames]).astype(np.float32)
    if expected - len(audio) / SR > 0.1:
        print(f"  warning: {path.name} decoded {len(audio) / SR:.1f}s of {expected:.1f}s")
    return audio, "" if tag.startswith("Lavf") else tag


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    speakers = sorted(d.name for d in ORIGINAL.iterdir() if d.is_dir())
    rows, seen = [], set()
    for i, name in enumerate(speakers, 1):
        sid = f"S{i:02d}"
        for src in sorted((ORIGINAL / name).iterdir()):
            if src.suffix.lower() not in AUDIO:
                continue
            script, speed = classify(src.stem)
            out = f"{sid}_{script}_{speed}.wav"
            if out in seen:
                raise ValueError(f"Two recordings map to {out}: check {src}")
            seen.add(out)
            audio, app = decode(src)
            sf.write(RAW / out, audio, SR, subtype="PCM_16")
            peak = float(np.abs(audio).max())
            rows.append({"file": out, "speaker": sid, "script": script, "speed": speed,
                         "language": {"mix-a": "mix", "mix-af": "mix", "id-a": "id"}.get(script, "en"), "mic": MIC, "app": app,
                         "duration_s": round(len(audio) / SR, 1), "peak_dbfs": round(20 * np.log10(peak + 1e-9), 1),
                         "source": str(src.relative_to(ORIGINAL))})
            print(f"{out:<26} <- {rows[-1]['source']}")

    with open(DATA / "metadata.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with open(DATA / "speakers.csv", "w", newline="") as f:
        csv.writer(f).writerows([("speaker", "name"), *[(f"S{i:02d}", n) for i, n in enumerate(speakers, 1)]])
    print(f"{len(rows)} files -> {RAW}, {sum(r['duration_s'] for r in rows) / 60:.1f} min total")
    update_refs(rows)


def update_refs(rows: list[dict]) -> None:
    """Add the script text as reference for files not yet in refs.txt.
    Existing lines (possibly corrected by hand to what was really said) are never touched."""
    refs = DATA / "refs.txt"
    have = {line.split(maxsplit=1)[0] for line in refs.read_text().splitlines() if line.strip()} if refs.exists() else set()
    scripts = {p.stem: " ".join(p.read_text().split()) for p in (DATA / "scripts").glob("*.txt")}
    new = [r for r in rows if r["file"] not in have and r["script"] in scripts]
    with open(refs, "a") as f:
        f.writelines(f"{r['file']} {scripts[r['script']]}\n" for r in new)
    by_hand = [r["file"] for r in rows if r["file"] not in have and r["script"] not in scripts]
    print(f"refs.txt: {len(new)} added, {len(have)} kept. Transcribe by hand: {', '.join(by_hand) or 'none'}")


if __name__ == "__main__":
    main()
