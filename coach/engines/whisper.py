"""Bahasa mode: Whisper (faster-whisper / CTranslate2, int8 on CPU), made live with VAD gating.

Whisper is not a streaming model: it transcribes a whole clip at once, and every call costs one pass
of its encoder over a 30 s window, however short the clip. Live captions therefore come from
re-transcribing the utterance in progress:
  partial  while the speaker talks (greedy, may still change): every PARTIAL_EVERY s on a fast machine,
           less often on a slow one, so that partials use at most PARTIAL_BUDGET of real time;
  final    once the VAD hears a PAUSE (full beam search, fixed).
An utterance longer than MAX_UTTERANCE is cut: words that ended more than STABLE s before the cut
become final and the rest is carried into the next utterance.

Language "id+en" (Bahasa campur): each utterance is written as Indonesian or English, whichever Whisper's
language detector rates higher, decided at its first partial and again at its final. Forcing "id" makes
Whisper translate whole English sentences into Indonesian instead of writing down what was said.
"""
import time
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

from ..config import NUM_THREADS, SAMPLE_RATE
from ..events import Transcript, Word
from ..vad import VAD

PARTIAL_EVERY = 1.0   # s of new speech between partial transcriptions, at most this often
PARTIAL_BUDGET = 0.5  # share of real time partials may use; slower machines get fewer partials
PAUSE = 0.8           # s of silence that ends an utterance (Nemotron finalises after 1.0 s)
MAX_UTTERANCE = 15.0  # s; longer clips make every partial slower
STABLE = 2.0          # s; at a forced cut, words that ended this long ago are final
LEAD_IN = 0.3         # s kept before the VAD's speech start
KEEP_SILENCE = 1.0    # s kept while silent: the VAD confirms speech only after it has started
TAIL = 0.3            # s kept after the VAD's speech end
CONTEXT_CHARS = 200   # last final text (same language) passed to Whisper as a prompt, for consistent spelling
MIN_DETECT = 1.0      # s; shorter clips keep the language already chosen
# Whisper leaves out "eh"/"emm"; a prompt that contains them makes it write them. On MIX-A-F (live, small):
# fillers caught 3% without it, 67% with it, at no accuracy cost on speech without fillers (E5). The app uses it.
FILLER_PROMPT = "Emm, jadi, eh, hari ini saya mau, emm, jelasin sesuatu, eh, gitu."
# Close relatives Whisper confuses with Indonesian count as Indonesian.
INDONESIAN = ("id", "ms", "jw", "su")


class WhisperEngine:
    """Load once; call .stream() per session. language: "id+en" (default), "id", "en", or "auto" (any)."""

    def __init__(self, model_dir: Path, language: str = "id+en", num_threads: int = NUM_THREADS,
                 beam_size: int = 5, prompt: str = ""):
        d = Path(model_dir)
        if not (d / "model.bin").exists():
            raise FileNotFoundError(f"No Whisper model in {d}. Run: hf download Systran/faster-whisper-small --local-dir {d}")
        self.model = WhisperModel(str(d), device="cpu", compute_type="int8", cpu_threads=num_threads)
        self.name = d.name
        self.language = language
        self.beam_size, self.prompt = beam_size, prompt   # prompt: added before Indonesian utterances

    def stream(self, hotwords: list[str] | None = None) -> "WhisperStream":
        return WhisperStream(self, hotwords)

    def pick_language(self, audio: np.ndarray, current: str | None) -> str | None:
        """ "id" or "en" in id+en mode; the fixed language otherwise (None = Whisper decides)."""
        if self.language != "id+en":
            return None if self.language == "auto" else self.language
        if len(audio) < MIN_DETECT * SAMPLE_RATE:
            return current or "id"
        p = dict(self.model.detect_language(audio)[2])
        return "en" if p.get("en", 0.0) > sum(p.get(k, 0.0) for k in INDONESIAN) else "id"

    def transcribe(self, audio: np.ndarray, final: bool, language: str | None, prompt: str = "",
                   hotwords: str = "") -> list[Word]:
        """Words with times relative to the clip start. Segments Whisper itself marks as non-speech are dropped."""
        segments, _ = self.model.transcribe(
            audio, language=language, beam_size=self.beam_size if final else 1,
            temperature=(0.0, 0.2, 0.4, 0.6) if final else 0.0, word_timestamps=True,
            condition_on_previous_text=False, initial_prompt=prompt or None, hotwords=hotwords or None)
        return [Word(w.word.strip(), round(w.start, 2), round(w.end, 2), round(w.probability, 3))
                for s in segments if not (s.no_speech_prob > 0.6 and s.avg_logprob < -1.0)
                for w in s.words if w.word.strip()]


class WhisperStream:
    def __init__(self, engine: WhisperEngine, hotwords: list[str] | None = None, vad: VAD | None = None):
        self.e = engine
        self.hotwords = " ".join(hotwords or [])
        self.vad = vad or VAD(min_silence=PAUSE)
        self.audio = np.zeros(0, np.float32)  # audio not yet final
        self.offset = 0.0                     # session time of self.audio[0]
        self.context: dict = {}               # language -> recent final text, given to Whisper as a prompt
        self.lang: str | None = None          # language of the utterance in progress, once detected
        self.next_partial = 0.0
        self.partial_cost = 0.0               # seconds the last partial took
        self.last_partial: list[str] = []

    @property
    def now(self) -> float:
        return self.offset + len(self.audio) / SAMPLE_RATE

    def accept(self, samples: np.ndarray) -> list[Transcript]:
        self.audio = np.concatenate([self.audio, samples.astype(np.float32)])
        out = []
        for _, end in self.vad.accept(samples):          # a pause closed an utterance
            out += self._final(until=end + TAIL)
        start = self.vad.ongoing_start
        if start is None:                                 # silence: keep only the last second
            self._cut(self.now - KEEP_SILENCE)
            return out
        self._cut(start - LEAD_IN)
        if self.now - self.offset > MAX_UTTERANCE:
            out += self._forced_cut()
        elif self.now >= max(self.next_partial, start + PARTIAL_EVERY):
            out += self._partial()
        return out

    def finish(self) -> list[Transcript]:
        self.vad.finish()
        return self._final(until=self.now)

    def _partial(self) -> list[Transcript]:
        t0 = time.perf_counter()
        if self.lang is None:
            self.lang = self.e.pick_language(self.audio, None)
        words = self._transcribe(self.audio, final=False, lang=self.lang)
        self.partial_cost = time.perf_counter() - t0
        self.next_partial = self.now + max(PARTIAL_EVERY, self.partial_cost / PARTIAL_BUDGET)
        if [w.text for w in words] == self.last_partial:
            return []
        self.last_partial = [w.text for w in words]
        return [Transcript("partial", words, time.time())]

    def _final(self, until: float) -> list[Transcript]:
        clip = self.audio[: max(0, int((until - self.offset) * SAMPLE_RATE))]
        words, lang = [], self.lang
        if len(clip) > 0.3 * SAMPLE_RATE:
            lang = self.e.pick_language(clip, self.lang)
            words = self._transcribe(clip, final=True, lang=lang)
        self._cut(until)
        self.lang = None
        return self._emit_final(words, lang)

    def _forced_cut(self) -> list[Transcript]:
        self.lang = self.e.pick_language(self.audio, self.lang)
        words = self._transcribe(self.audio, final=True, lang=self.lang)
        stable = [w for w in words if w.end < self.now - STABLE]
        self._cut(stable[-1].end if stable else self.now - STABLE)
        return self._emit_final(stable, self.lang)

    def _emit_final(self, words: list[Word], lang: str | None) -> list[Transcript]:
        self.last_partial = []
        if not words:
            return []
        self.context[lang] = (self.context.get(lang, "") + " " + " ".join(w.text for w in words))[-CONTEXT_CHARS:]
        return [Transcript("final", words, time.time())]

    def _transcribe(self, clip: np.ndarray, final: bool, lang: str | None) -> list[Word]:
        base = self.e.prompt if lang != "en" else ""     # the filler prompt is Indonesian
        prompt = f"{base} {self.context.get(lang, '')}".strip()
        return [Word(w.text, round(w.start + self.offset, 2), round(w.end + self.offset, 2), w.conf)
                for w in self.e.transcribe(clip, final, lang, prompt, self.hotwords)]

    def _cut(self, t: float) -> None:
        """Drop audio before session time t (never past the end)."""
        n = int((min(t, self.now) - self.offset) * SAMPLE_RATE)
        if n > 0:
            self.audio = self.audio[n:]
            self.offset += n / SAMPLE_RATE
