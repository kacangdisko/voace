"""Offline (whole-file) Whisper transcription: an upper bound for the streaming Bahasa engine and a
draft to check references against. Same output format as eval.replay, so eval.summary/review/errors work.
Results are saved after every file; --resume skips files already in --out.

    python -m eval.transcribe data/raw/*_id-a_normal.wav --model models/faster-whisper-small --out results/whisper-small-offline
"""
import argparse
import json
import time
from pathlib import Path

from faster_whisper import WhisperModel

from coach.config import NUM_THREADS
from coach.engines.whisper import FILLER_PROMPT


def load(out: Path):
    if not (out / "hyps.txt").exists():
        return {}, {}, []
    hyps = dict(line.rstrip("\n").split("\t", 1) for line in open(out / "hyps.txt", encoding="utf-8"))
    return hyps, json.loads((out / "words.json").read_text(encoding="utf-8")), json.loads((out / "latency.json").read_text())["files"]


def save(out: Path, model: str, hyps: dict, words: dict, stats: list) -> None:
    (out / "hyps.txt").write_text("".join(f"{f}\t{h}\n" for f, h in hyps.items()), encoding="utf-8")
    (out / "words.json").write_text(json.dumps(words), encoding="utf-8")
    (out / "latency.json").write_text(json.dumps({"model": model, "realtime": False, "files": stats}, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wavs", nargs="+", type=Path)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--language", default="id", help='"id", "en", or "auto" to let Whisper detect it')
    ap.add_argument("--resume", action="store_true", help="skip files already in --out")
    ap.add_argument("--filler-prompt", action="store_true", help="prompt with fillers, so Whisper writes the ones it hears")
    a = ap.parse_args()

    model = WhisperModel(a.model, device="cpu", compute_type="int8", cpu_threads=NUM_THREADS)
    a.out.mkdir(parents=True, exist_ok=True)
    hyps, words, stats = load(a.out) if a.resume else ({}, {}, [])
    for wav in (w for w in a.wavs if w.name not in hyps):
        t0 = time.time()
        segments, info = model.transcribe(str(wav), language=None if a.language == "auto" else a.language,
                                          beam_size=5, word_timestamps=True,
                                          initial_prompt=FILLER_PROMPT if a.filler_prompt else None)
        ws = [w for s in segments for w in s.words]
        hyps[wav.name] = "".join(w.word for w in ws).strip()
        words[wav.name] = [[w.word.strip(), round(w.start, 2)] for w in ws]
        stats.append({"file": wav.name, "duration": round(info.duration, 1), "language": info.language,
                      "rtf": round((time.time() - t0) / info.duration, 3)})
        save(a.out, a.model, hyps, words, stats)
        print(f"{wav.name}: {info.duration:.1f}s, RTF {stats[-1]['rtf']}, language {info.language}\n  {hyps[wav.name][:300]}")
