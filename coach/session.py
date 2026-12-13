import time
from dataclasses import asdict

import numpy as np

from .analyzers import fillers, pace, pauses
from .analyzers.teleprompter import Teleprompter
from .config import BAHASA_PACE_FACTOR, PACE_BAND, SAMPLE_RATE, UNCLEAR_CONF
from .engines.base import ASRStream
from .events import Transcript, Word, norm
from .report import build_report
from .vad import VAD


class Session:
    """One rehearsal: audio in, JSON-ready messages out (transcripts, metrics, teleprompter, nudges, report)."""

    def __init__(
        self,
        stream: ASRStream,
        vad: VAD,
        lang: str = "en",
        filler_list: list[str] | None = None,
        *,
        pace_band: tuple[int, int] | list[int] = PACE_BAND,
        target_duration_s: int = 420,
        hotwords: list[str] | None = None,
        slides: list[dict] | None = None,
        script_text: str = "",
        teleprompter_mode: str = "off",
        feedback_level: str = "full",
        talk_title: str = "Rehearsal",
        run_number: int = 1,
        engine_label: str = "Nemotron EN on CPU",
    ):
        self.stream, self.vad, self.lang = stream, vad, lang
        self.fillers = filler_list or fillers.DEFAULT_FILLERS[lang]
        scale = BAHASA_PACE_FACTOR if lang == "id" else 1.0  # the band is set in English WPM
        self.pace_band = (round(pace_band[0] * scale), round(pace_band[1] * scale))
        self.target_duration_s = int(target_duration_s)
        self.hotwords = [h.strip() for h in (hotwords or []) if h.strip()]
        self._hotword_phrases = sorted(
            {tuple(norm(tok) for tok in h.split() if norm(tok)) for h in self.hotwords},
            key=len,
            reverse=True,
        )
        self.slides = slides or []
        self.script_text = script_text
        self.teleprompter_mode = teleprompter_mode
        self.feedback_level = feedback_level
        self.talk_title = talk_title
        self.run_number = run_number
        self.engine_label = engine_label

        self.pace = pace.Pace(lang, band=self.pace_band)
        self.pauses = pauses.Pauses()
        self.teleprompter = Teleprompter(teleprompter_mode, slides=self.slides, script_text=script_text)

        self.finals: list[Word] = []
        self.partial: list[Word] = []
        self.audio_t = 0.0     # seconds of audio received
        self.compute_s = 0.0   # seconds spent in ASR + VAD
        self.paused = False

        self.current_slide: int = self.slides[0]["slide_index"] if self.slides else 1
        self.slide_started_t: float = 0.0
        self.slide_events: list[dict] = (
            [{"slide_index": self.current_slide, "t": 0.0}] if self.slides else []
        )

    @property
    def words(self) -> list[Word]:
        return self.finals + self.partial

    def set_paused(self, paused: bool) -> dict:
        self.paused = bool(paused)
        return {"type": "paused", "paused": self.paused, "elapsed": round(self.audio_t, 2)}

    def set_slide(self, slide_index: int) -> list[dict]:
        idx = int(slide_index)
        if idx != self.current_slide:
            self.current_slide = idx
            self.slide_started_t = self.audio_t
            self.slide_events.append({"slide_index": idx, "t": round(self.audio_t, 2)})
            self.teleprompter.set_slide(idx)
        msgs: list[dict] = [{"type": "slide", "slide_index": self.current_slide, "t": round(self.audio_t, 2)}]
        if self.teleprompter.enabled:
            msgs.append(self.teleprompter.state())
        return msgs

    def feed(self, samples: np.ndarray, arrived_at: float | None = None) -> list[dict]:
        if self.paused:
            return []
        arrived_at = arrived_at or time.time()
        rms = float(np.sqrt(np.mean(np.square(samples)))) if len(samples) else 0.0
        t0 = time.perf_counter()
        events = self.stream.accept(samples)
        segments = self.vad.accept(samples)
        self.compute_s += time.perf_counter() - t0
        self.audio_t += len(samples) / SAMPLE_RATE
        return self._messages(events, segments, arrived_at, rms=rms)

    def finish(self) -> list[dict]:
        self.paused = False
        msgs = self._messages(self.stream.finish(), self.vad.finish(), time.time(), rms=0.0)
        msgs.append({"type": "report", **build_report(self)})
        return msgs

    def hotword_flags(self, words: list[Word]) -> list[bool]:
        if not self._hotword_phrases or not words:
            return [False] * len(words)
        tokens = [norm(w.text) for w in words]
        marked = [False] * len(words)
        i = 0
        while i < len(tokens):
            matched = False
            for phrase in self._hotword_phrases:
                n = len(phrase)
                if n > 0 and tuple(tokens[i:i + n]) == phrase:
                    for k in range(n):
                        marked[i + k] = True
                    i += n
                    matched = True
                    break
            if not matched:
                i += 1
        return marked

    def _messages(self, events: list[Transcript], segments: list, arrived_at: float, rms: float = 0.0) -> list[dict]:
        msgs = []
        for ev in events:
            context = self.finals[-2:]  # previous words decide whether "so"/"like" is a filler
            is_filler = fillers.flags(context + ev.words, self.fillers, ev.kind == "final")[len(context):]
            is_hw = self.hotword_flags(ev.words)
            msgs.append({
                "type": "transcript",
                "kind": ev.kind,
                "emitted_at": ev.emitted_at,
                "words": [
                    {
                        **asdict(w),
                        "filler": f,
                        "hotword": hw,
                        "unclear": bool(w.conf is not None and w.conf < UNCLEAR_CONF),
                    }
                    for w, f, hw in zip(ev.words, is_filler, is_hw)
                ],
            })
            if ev.kind == "final":
                self.finals += ev.words
                self.partial = []
            else:
                self.partial = ev.words

        if events and self.teleprompter.enabled:
            if t_state := self.teleprompter.update(self.words):
                msgs.append(t_state)

        self.pauses.add(segments, self.vad.ongoing_start)
        now, words = self.audio_t, self.words
        p = self.pace.measure(words, now)
        if nudge := self.pace.nudge(p["wpm"], now):
            wpm_txt = f" ({p['wpm']} WPM for {int(self.pace.nudge_after)} s)" if p["wpm"] else ""
            msgs.append({"type": "nudge", "kind": "pace", "message": f"{nudge}{wpm_txt}"})
        if self.pauses.freeze_now(now, self.vad.speaking):
            msgs.append({"type": "nudge", "kind": "freeze", "message": "Long pause detected. Pick up right where you left off."})

        msgs.append({
            "type": "metrics",
            "elapsed": round(now, 2),
            "slide_index": self.current_slide,
            "slide_elapsed": round(max(0.0, now - self.slide_started_t), 2),
            **p,
            "fillers": fillers.summary(words, self.fillers, now / 60, end_is_boundary=not self.partial),
            "pauses": self.pauses.counts(),
            "recent_pauses": self.pauses.items[-6:],
            "speaking": self.vad.speaking,
            "rms": round(rms, 4),
            "lag_ms": round((time.time() - arrived_at) * 1000),   # chunk arrival -> message ready
            "rtf": round(self.compute_s / now, 3) if now else None,
        })
        return msgs
