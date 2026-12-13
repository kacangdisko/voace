# Voace: developer guide

How to set up a development copy, run the evaluation and experiments, and how the system works inside.
For installing and using Voace, see [README.md](README.md).

## Set up a development copy

```bash
git clone https://github.com/kacangdisko/voace.git && cd voace
uv venv --python 3.12 .venv && uv pip install --python .venv -r requirements.txt
.venv/bin/python scripts/download_models.py --whisper   # Nemotron 560 ms + VAD + Whisper small
npm --prefix web ci && npm --prefix web run build       # the web page the server serves (web/out)
.venv/bin/uvicorn app.server:app --port 8000            # or scripts/dev.sh: backend + Next.js dev server
```

Without uv: `python3.12 -m venv .venv` and `pip install -r requirements.txt`. `requirements-mac.txt` /
`requirements-windows.txt` add the notebook and chart packages used for the report.

**Release:** push a version tag (`git tag v0.1.0 && git push origin v0.1.0`). GitHub Actions
(`.github/workflows/release.yml`) builds the web page and publishes `voace.zip`, which the installers
download. The repository must be public for the one-line install to work.

## Evaluate

```bash
# 1. Recordings in data/original/<Speaker>/ -> data/raw/S01_en-a_slow.wav, metadata.csv, refs.txt
python scripts/prepare_data.py

# 2. Transcribe every file once, then score each condition (baseline, E1, E4, E5, E7)
python -m eval.replay data/raw/*.wav --out results/asr-560ms
python -m eval.summary data/refs.txt results/asr-560ms          # -> results/asr-560ms/summary.md

# 3. Where recognition differs from the reference, with times to listen at
python -m eval.review data/refs.txt results/asr-560ms > results/asr-560ms/review.md

# Latency: same pipeline, fed at real speed (run on the test laptop)
python -m eval.replay data/raw/*_normal.wav --out results/latency-560ms --realtime

# E6 chunk size: download a variant, point the pipeline at it
python scripts/download_models.py --chunk 160 1120
COACH_ASR_MODEL=models/nemotron-en-160ms python -m eval.replay data/raw/*_normal.wav --out results/latency-160ms --realtime

# 4. Final tables: WER per condition + latency per condition, then the error analysis
python -m eval.summary data/refs.txt results/asr-560ms --latency results/latency-560ms results/latency-160ms
python -m eval.errors data/refs.txt results/asr-560ms           # -> results/asr-560ms/errors.md

# E3 noise: mix data/noise/Noise.mp3 into the baseline files at 20/10/5 dB SNR, then replay each level
python -m scripts.mix_noise                                     # -> data/noisy/snr20/, snr10/, snr5/
python -m eval.replay data/noisy/snr10/*.wav --out results/noise-snr10
python -m eval.summary data/refs.txt results/noise-snr10

# E5 in English mode: hotwords (beam search) taken from each file's script, as the app takes them from slides
python -m eval.replay data/raw/*_en-[abc]_normal.wav --out results/e5-en-hotwords-s2 --beam --hotwords-from-script

# Bahasa (Phase 3): the live Whisper engine through the same pipeline (--resume continues an interrupted run)
python -m eval.replay data/raw/*_id-a_normal.wav data/raw/*_mix-a_normal.wav --engine whisper --out results/whisper-small-stream
python -m eval.summary data/refs.txt results/whisper-small-stream

# E7 by word language: tag reference words ID / EN / NAME (check the file), then split each run's errors
python -m eval.lang_tags data/refs.txt > data/refs_lang.txt
python -m eval.langsplit data/refs.txt data/refs_lang.txt results/whisper-small-stream results/asr-560ms

# E5 in Bahasa mode: the live engine with hotwords, or with a filler prompt
python -m eval.replay data/raw/*_id-a_normal.wav data/raw/*_mix-a_normal.wav --engine whisper --out results/e5-whisper-hotwords --hotwords "Claude, Llama, Ashish Vaswani"
python -m eval.replay data/raw/*_mix-af_normal.wav --engine whisper --out results/e5-mixaf-plain
python -m eval.replay data/raw/*_mix-af_normal.wav --engine whisper --out results/e5-mixaf-fillerprompt --filler-prompt

# Offline Whisper = upper bound for the live engine + a draft to check ID/MIX references
python -m eval.transcribe data/raw/*_id-a_normal.wav data/raw/*_mix-a_normal.wav --model models/faster-whisper-large-v3-turbo --out results/whisper-turbo-offline
python -m eval.summary data/refs.txt results/whisper-turbo-offline
python -m eval.review data/refs.txt results/whisper-turbo-offline > results/whisper-turbo-offline/review.md
```

References are verbatim: correct a line in `data/refs.txt` when the speaker really said something
else (skipped, repeated or changed words, or dropped a word ending). Spelling variants ("Chat GPT" / "ChatGPT") are mapped
in `eval/wer.py` and never count as errors.

Unit tests: `pytest`

## Layout

```
app/        FastAPI server (WebSocket /ws) + browser UI (AudioWorklet mic capture)
coach/      events.py (shared format) · engines/ · vad.py · analyzers/ · session.py · report.py · store.py
eval/       replay.py (replay harness) · wer.py (WER/CER)
scripts/    download_models.py
```

## Critical design notes

**One event format for every engine.** Engines emit `Transcript(kind="partial"|"final", words=[Word(text, start, end, conf)])`.
Partials may still change; a final is fixed. Analysers and evaluation only see this format,
so the Whisper engine for Bahasa mode plugs in without touching them.

**Partial vs final.** Nemotron emits a partial whenever its hypothesis changes and a final
when a pause of 1 s starts (sherpa-onnx endpointing). The stream is never reset: resetting at each pause dropped the first words of the next sentence (baseline WER 15.3% with resets, 8.2% without). On stop, 1.5 s of silence is fed
before flushing — without it the last word is cut off.

**Hotwords in English mode.** A talk's hotwords (typed, or extracted from its slides) switch Nemotron to
beam search with a bonus per word piece (`HOTWORD_SCORE` in `coach/engines/nemotron.py`). The app loads a
second, beam-search copy of the model for those sessions; without hotwords greedy search is more accurate.
Beam search may re-spell words after they were shown, so in that mode what is final is tracked by time.

**The VAD does not gate Nemotron.** The cache-aware model needs the continuous stream for
correct word timestamps and endpointing, and it does not hallucinate on silence. Silero VAD
runs alongside it for pause detection. Gating silence away from the model is for the Whisper
engine, which does invent text during silence.

**Whisper is made live by re-transcribing** (`coach/engines/whisper.py`). It is not a streaming model:
every call encodes a 30 s window, however short the clip. While the speaker talks, the utterance so far
is transcribed again for a partial, as often as the machine allows (at most every 1 s, using at most half
of real time). When the VAD hears a 0.8 s pause, the utterance is transcribed once more with beam search
and becomes final. Utterances longer than 15 s are cut, keeping words that ended 2 s before the cut.
Each utterance is written as Indonesian or English, whichever Whisper's language detector rates higher
(`id+en`): forced to Indonesian, Whisper translates whole English sentences instead of writing them down.
The last final text is passed to Whisper as a prompt, and the talk's hotwords bias recognition.
The prompt also starts with a short Indonesian sentence full of "eh"/"emm": without it Whisper leaves
almost every filler out (E5: 3% caught without, 67% with). Filler spellings ("em", "hmm", "eee") are
reduced to one per family before counting (`coach/analyzers/fillers.py`).
Bahasa mode scales the pace band by 0.8: Indonesian words are longer (see `coach/config.py`).

**Fillers are detected automatically** from the transcript against a default list (editable under
"Customize filler words"). "um"/"uh" always count. Words that are also normal words ("like", "so",
"actually", "basically", "you know", "jadi", "terus", "kayak") count only at a boundary: opening a
sentence or next to a comma or a ≥0.5 s pause, and not in fixed phrases like "I like" or "so that".
The server makes this decision, so live captions and the report always agree.

**Pauses** are gaps between VAD speech segments: 0.5–2 s good, 2–3 s long, over 3 s freeze.
A pause is counted the moment speech resumes; a freeze alert fires live after 3 s.

**Latency definitions** (`eval/replay.py`, measured against the audio clock):

| Metric | Meaning |
| --- | --- |
| word delay | first time a word is shown − when it was spoken (word end) |
| final delay | caption line finalised − end of its last word |
| lag | message ready − audio chunk arrival (processing backlog) |
| RTF | compute time / audio duration |

Reference run (Linux VM, 4 CPU threads, 560 ms model, sherpa-onnx test clips): WER 0.0% on
77 words, RTF 0.08 (fast) to 0.13 (real time), word delay p50 ≈ 590 ms, lag p50 ≈ 11 ms.

## Configuration

| Variable | Default |
| --- | --- |
| `COACH_ASR_MODEL` | `models/nemotron-en-560ms` |
| `COACH_VAD_MODEL` | `models/silero_vad.onnx` |
| `COACH_THREADS` | half the CPU cores |
| `COACH_PROVIDER` | `cpu` (`coreml` optional on Mac) |
| `COACH_DB` | `data/sessions.db` |
| `COACH_WHISPER_MODEL` | `models/faster-whisper-small` (Bahasa mode) |

## Not built yet

Accurate tier (larger Whisper on a GPU), clarity heatmap, repetition / false-start flags, volume warnings. Known limit: ASR models tend to
drop "um"/"uh" — measured in experiment E5.
