"""Replay harness: stream WAV files through the exact live pipeline and log latency.

    python -m eval.replay data/raw/*.wav --out results/baseline --realtime
    python -m eval.replay data/raw/*_id-a_normal.wav --engine whisper --out results/whisper-small --realtime

--realtime feeds 100 ms chunks at real speed; latency numbers are only valid with it.
Without it, audio is fed as fast as possible (quick WER runs; RTF still valid).
Writes <out>/hyps.txt (for eval.wer), words.json and latency.json after every file; --resume skips
files already there, so an interrupted run can continue.
"""
import argparse
import json
import statistics
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf

from coach.config import ASR_MODEL_DIR, SAMPLE_RATE, WHISPER_MODEL_DIR
from coach.engines.nemotron import NemotronEngine
from coach.events import norm
from coach.session import Session
from coach.vad import VAD


def load_audio(path: Path) -> np.ndarray:
    audio, sr = sf.read(path, dtype="float32", always_2d=True)
    audio = audio.mean(axis=1)
    if sr != SAMPLE_RATE:
        t = np.arange(int(len(audio) * SAMPLE_RATE / sr)) / SAMPLE_RATE
        audio = np.interp(t, np.arange(len(audio)) / sr, audio).astype(np.float32)
    return audio


MATCH = 0.5  # s; a word re-transcribed in a later partial may move slightly (Whisper) and is still the same word


def replay(engine, path: Path, realtime: bool, lang: str = "en", hotwords: list[str] | None = None,
           chunk_s: float = 0.1) -> dict:
    """Latency definitions (all against the audio clock, t0 = stream start):
    word delay  = first time a word is shown - (t0 + word end)
    final delay = caption line finalised   - (t0 + its last word end)
    lag         = message ready            - chunk arrival (processing backlog)
    """
    audio = load_audio(path)
    stream = engine.stream(hotwords) if hotwords else engine.stream()
    session = Session(stream, VAD(), lang, hotwords=hotwords)
    n = int(SAMPLE_RATE * chunk_s)
    seen, final_delays, lags, report = defaultdict(list), [], [], None  # word -> [(start, first shown)]
    t0 = time.time()

    def collect(msgs, natural_end=True):
        nonlocal report
        for m in msgs:
            if m["type"] == "transcript":
                for w in m["words"]:
                    shown = seen[norm(w["text"])]
                    if not any(abs(s - w["start"]) <= MATCH for s, _ in shown):
                        shown.append((w["start"], m["emitted_at"]))
                if m["kind"] == "final" and natural_end:
                    final_delays.append(m["emitted_at"] - (t0 + m["words"][-1]["end"]))
            elif m["type"] == "metrics":
                lags.append(m["lag_ms"])
            elif m["type"] == "report":
                report = m

    for i in range(0, len(audio), n):
        chunk = audio[i:i + n]
        due = t0 + (i + len(chunk)) / SAMPLE_RATE  # when the chunk's last sample was "spoken"
        if realtime:
            time.sleep(max(0.0, due - time.time()))
        collect(session.feed(chunk, arrived_at=due if realtime else time.time()))
    collect(session.finish(), natural_end=False)  # end of file forces the last line

    result = {"file": path.name, "duration": report["duration"], "rtf": report["rtf"],
              "hyp": " ".join(w["text"] for w in report["transcript"]),
              "words": [[w["text"], w["start"]] for w in report["transcript"]],
              "pauses": report["pauses"]["counts"]}
    if realtime:
        delays = []
        for w in report["transcript"]:
            shown = [e for s, e in seen[norm(w["text"])] if abs(s - w["start"]) <= MATCH]
            if shown:
                delays.append(min(shown) - (t0 + w["end"]))
        result |= {"word_delay_ms": _stats(delays), "final_delay_ms": _stats(final_delays),
                   "lag_ms": _stats([x / 1000 for x in lags])}
    return result


def _stats(xs: list[float]) -> dict | None:
    if not xs:
        return None
    xs = sorted(xs)
    return {"mean": round(statistics.mean(xs) * 1000), "p50": round(xs[len(xs) // 2] * 1000),
            "p90": round(xs[int(len(xs) * 0.9)] * 1000), "n": len(xs)}


def script_hotwords(wav: Path) -> list[str]:
    """What the app would extract from slides, taken from the file's script (S01_en-a_normal.wav -> en-a)."""
    from coach.slides import extract_hotwords
    script = Path("data/scripts") / f"{wav.stem.split('_')[1]}.txt"
    return extract_hotwords([{"title": "", "extracted_text": script.read_text(), "speaker_notes": ""}]) if script.exists() else []


def load(out: Path) -> tuple[list, dict]:
    if not (out / "latency.json").exists():
        return [], {}
    return json.loads((out / "latency.json").read_text())["files"], json.loads((out / "words.json").read_text(encoding="utf-8"))


def save(out: Path, settings: dict, results: list, words: dict) -> None:
    (out / "hyps.txt").write_text("".join(f"{r['file']}\t{r['hyp']}\n" for r in results), encoding="utf-8")
    (out / "words.json").write_text(json.dumps(words), encoding="utf-8")  # word start times, for eval.review
    (out / "latency.json").write_text(json.dumps({**settings, "files": results}, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wavs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--realtime", action="store_true")
    ap.add_argument("--engine", choices=["nemotron", "whisper"], default="nemotron")
    ap.add_argument("--model", type=Path, help="default: COACH_ASR_MODEL (nemotron) or COACH_WHISPER_MODEL (whisper)")
    ap.add_argument("--language", default="id+en", help='whisper only: "id+en" (Bahasa campur), "id", "en" or "auto"')
    ap.add_argument("--resume", action="store_true", help="skip files already in --out (results are saved after each file)")
    ap.add_argument("--hotwords", default="", help='comma-separated: "Claude, Llama, Vaswani" (nemotron needs --beam)')
    ap.add_argument("--hotwords-from-script", action="store_true",
                    help="per file, the terms coach.slides would extract from its script in data/scripts/")
    ap.add_argument("--beam", action="store_true", help="nemotron: modified beam search (needed for hotwords)")
    ap.add_argument("--hotword-score", type=float, default=None, help="nemotron: bonus per hotword token")
    ap.add_argument("--filler-prompt", action="store_true", help="whisper only: prompt with fillers (E5)")
    a = ap.parse_args()

    if a.engine == "whisper":
        from coach.engines.whisper import FILLER_PROMPT, WhisperEngine  # only Bahasa mode needs faster-whisper
        model = a.model or WHISPER_MODEL_DIR
        prompt = FILLER_PROMPT if a.filler_prompt else ""
        engine, lang = WhisperEngine(model, language=a.language, prompt=prompt), "en" if a.language == "en" else "id"
    else:
        model = a.model or ASR_MODEL_DIR
        extra = {"hotword_score": a.hotword_score} if a.hotword_score is not None else {}
        engine, lang = NemotronEngine(model, decoding="modified_beam_search" if a.beam else "greedy_search", **extra), "en"
    hotwords = [h.strip() for h in a.hotwords.split(",") if h.strip()]
    settings = {"engine": a.engine, "model": str(model), "language": a.language if a.engine == "whisper" else "en",
                "realtime": a.realtime, "hotwords": hotwords,
                "filler_prompt": a.filler_prompt, "beam": a.beam, "hotwords_from_script": a.hotwords_from_script,
                "hotword_score": a.hotword_score}
    a.out.mkdir(parents=True, exist_ok=True)
    results, words = load(a.out) if a.resume else ([], {})
    for wav in (w for w in a.wavs if w.name not in words):
        r = replay(engine, wav, a.realtime, lang, script_hotwords(wav) if a.hotwords_from_script else hotwords)
        words[r["file"]] = r.pop("words")
        results.append(r)
        save(a.out, settings, results, words)
        extra = f" | word delay p50 {r['word_delay_ms']['p50']} ms" if r.get("word_delay_ms") else ""
        print(f"{wav.name}: {r['duration']}s, RTF {r['rtf']}{extra}\n  {r['hyp']}")
    print(f"Wrote {a.out}/hyps.txt, words.json and latency.json")
