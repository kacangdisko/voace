import math
import time
from pathlib import Path

import numpy as np
import sherpa_onnx

from ..config import NUM_THREADS, PROVIDER, SAMPLE_RATE
from ..events import Transcript, Word

FRAME = 0.08         # one encoder frame: 10 ms features x 8 subsampling
TAIL_PADDING = 1.5   # seconds; covers the largest (1120 ms) chunk variant
HOTWORD_SCORE = 2.0  # bonus per hotword token (E5, 12 baseline files: 3.0 wrote names never said, WER 11.1%)


class NemotronEngine:
    """Nemotron Speech Streaming (cache-aware FastConformer RNN-T) via sherpa-onnx.

    Load once; call .stream(hotwords) per session. Works with any sherpa-onnx streaming
    transducer folder (encoder/decoder/joiner .onnx + tokens.txt). Hotwords need beam search
    (decoding="modified_beam_search"); greedy search ignores them.
    """

    def __init__(self, model_dir: Path, num_threads: int = NUM_THREADS, provider: str = PROVIDER,
                 decoding: str = "greedy_search", hotword_score: float = HOTWORD_SCORE):
        d = Path(model_dir)
        if not (d / "tokens.txt").exists():
            raise FileNotFoundError(f"No ASR model in {d}. Run: python scripts/download_models.py")
        self.recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(d / "tokens.txt"),
            encoder=str(_pick(d, "encoder")),
            decoder=str(_pick(d, "decoder")),
            joiner=str(_pick(d, "joiner")),
            num_threads=num_threads,
            provider=provider,
            sample_rate=SAMPLE_RATE,
            feature_dim=80,
            enable_endpoint_detection=True,
            rule2_min_trailing_silence=1.0,  # finalise a caption line after 1 s of silence
            rule3_min_utterance_length=1e9,  # the stream is never reset, so no per-utterance limit
            decoding_method=decoding,
            max_active_paths=4,
            hotwords_score=hotword_score,
        )
        self.decoding = decoding
        self.vocab = {line.split()[0] for line in open(d / "tokens.txt", encoding="utf-8") if line.split()}

    def stream(self, hotwords: list[str] | None = None) -> "NemotronStream":
        phrases = [p for p in (self.pieces(h) for h in hotwords or []) if p]
        if phrases and self.decoding == "modified_beam_search":
            return NemotronStream(self.recognizer, "/".join(phrases), beam=True)
        return NemotronStream(self.recognizer, beam=self.decoding == "modified_beam_search")

    def pieces(self, phrase: str) -> str:
        """Hotword -> the model's own word pieces ("Claude" -> "▁C l a ud e"), fewest pieces first.
        Case is kept: the model writes capitals. "" if a character has no piece."""
        out = []
        for word in phrase.split():
            s = "▁" + word
            best: list = [[]] + [None] * len(s)
            for i in range(len(s)):
                if best[i] is not None:
                    for j in range(i + 1, len(s) + 1):
                        if s[i:j] in self.vocab and (best[j] is None or len(best[i]) + 1 < len(best[j])):
                            best[j] = best[i] + [s[i:j]]
            if best[-1] is None:
                return ""
            out += best[-1]
        return " ".join(out)


class NemotronStream:
    """One continuous stream for the whole session. A caption line is final when a pause starts.

    The stream is never reset: resetting at each pause dropped the first words of the next
    sentence (S02 EN-A: WER 9.1% with resets, 3.4% without). Greedy RNN-T output never revises
    emitted tokens, so everything before the pause is safe to call final.
    """

    def __init__(self, recognizer, hotwords: str | None = None, beam: bool = False):
        self.r = recognizer
        self.s = recognizer.create_stream(hotwords) if hotwords else recognizer.create_stream()
        self.beam = beam
        self._done_t = -1.0     # beam search: time of the last token sent as final
        self._done = 0          # tokens already sent as final
        self._in_pause = False
        self._last = ""

    def accept(self, samples: np.ndarray) -> list[Transcript]:
        self.s.accept_waveform(SAMPLE_RATE, samples)
        return self._decode(final=False)

    def finish(self) -> list[Transcript]:
        # The encoder needs right context to commit the last word; pad with silence first.
        self.s.accept_waveform(SAMPLE_RATE, np.zeros(int(TAIL_PADDING * SAMPLE_RATE), np.float32))
        self.s.input_finished()
        return self._decode(final=True)

    def _decode(self, final: bool) -> list[Transcript]:
        while self.r.is_ready(self.s):
            self.r.decode_stream(self.s)
        res = self.r.get_result_all(self.s)
        endpoint = self.r.is_endpoint(self.s)
        pause_started, self._in_pause = endpoint and not self._in_pause, endpoint
        # Greedy output never changes, so position marks what is final. Beam search can still re-spell the
        # best path before that point ("winters" -> "win ters"); there, time does.
        words = to_words(res, after=self._done_t) if self.beam else to_words(res, start=self._done)

        if (final or pause_started) and words:
            self._done, self._done_t, self._last = len(res.tokens), words[-1].end - FRAME, ""
            return [Transcript("final", words, time.time())]
        text = " ".join(w.text for w in words)
        if text != self._last:
            self._last = text
            return [Transcript("partial", words, time.time())]
        return []


def to_words(res, start: int = 0, after: float | None = None) -> list[Word]:
    """Merge BPE tokens from index `start` (and later than time `after`) into words.
    A leading space marks a new word."""
    probs = list(res.ys_probs)
    if len(probs) != len(res.tokens):
        probs = [None] * len(res.tokens)

    words: list[list] = []
    for tok, ts, lp in zip(res.tokens[start:], res.timestamps[start:], probs[start:]):
        t = res.start_time + ts
        if after is not None and (t <= after or (not words and not tok.startswith(" "))):
            continue  # before the cut, or the tail of a word already final ("reasoning" -> "ing")
        if tok.startswith(" ") or not words:
            words.append([tok.strip(), t, t + FRAME, [lp]])
        else:
            words[-1][0] += tok
            words[-1][2] = t + FRAME
            words[-1][3].append(lp)
    return [Word(text, round(s, 2), round(e, 2), _conf(lps)) for text, s, e, lps in words if text]


def _conf(logprobs: list) -> float | None:
    if None in logprobs:
        return None
    return round(math.exp(sum(logprobs) / len(logprobs)), 3)


def _pick(d: Path, part: str) -> Path:
    files = sorted(d.glob(f"{part}*.onnx"), key=lambda p: "int8" not in p.name)
    if not files:
        raise FileNotFoundError(f"No {part}*.onnx in {d}")
    return files[0]
