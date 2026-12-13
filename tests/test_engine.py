import numpy as np
from types import SimpleNamespace

from coach.engines.nemotron import NemotronStream, to_words


def result(tokens):
    return SimpleNamespace(tokens=tokens, timestamps=[i * 0.4 for i in range(len(tokens))],
                           ys_probs=[0.0] * len(tokens), start_time=0.0)


class FakeRecognizer:
    """Scripted decoder output; has no reset(), so the test fails if the stream is ever reset."""

    def __init__(self):
        self.tokens, self.endpoint = [], False

    def create_stream(self):
        return SimpleNamespace(accept_waveform=lambda *a: None, input_finished=lambda: None)

    def is_ready(self, s):
        return False

    def get_result_all(self, s):
        return result(self.tokens)

    def is_endpoint(self, s):
        return self.endpoint


def texts(events):
    return [(e.kind, e.text) for e in events]


def test_to_words_from_offset():
    assert [w.text for w in to_words(result([" Hello", " wor", "ld", " again"]), start=1)] == ["world", "again"]


def test_final_when_pause_starts_without_reset():
    r = FakeRecognizer()
    s = NemotronStream(r)
    r.tokens = [" Hi", " there"]
    assert texts(s.accept(None)) == [("partial", "Hi there")]
    r.endpoint = True
    assert texts(s.accept(None)) == [("final", "Hi there")]
    assert texts(s.accept(None)) == []                       # still in the same pause
    r.tokens, r.endpoint = r.tokens + [" next"], False
    assert texts(s.accept(None)) == [("partial", "next")]    # earlier words are not repeated
    assert texts(s.finish()) == [("final", "next")]


class FakeWhisper:
    """One word per second of clip: word k spans [k, k + 0.5] s of the clip."""
    prompt = ""

    def pick_language(self, audio, current):
        return "id"

    def transcribe(self, clip, final, language, prompt="", hotwords=""):
        from coach.events import Word
        return [Word(f"w{k}", k, k + 0.5, 0.9) for k in range(int(len(clip) / 16000))]


class FakeVAD:
    def __init__(self):
        self.ongoing_start, self.segments = None, []

    def accept(self, samples):
        out, self.segments = self.segments, []
        return out

    def finish(self):
        return []


def _feed(stream, seconds):
    events = []
    for _ in range(int(seconds * 10)):
        events += stream.accept(np.zeros(1600, np.float32))
    return events


def test_whisper_partial_then_final_at_pause():
    import pytest
    from coach.engines.whisper import WhisperStream
    vad = FakeVAD()
    s = WhisperStream(FakeWhisper(), vad=vad)
    assert _feed(s, 1.0) == []                       # silence: nothing to transcribe
    vad.ongoing_start = 1.0                          # speech 1.0-2.5 s, then the VAD waits out the pause
    events = _feed(s, 2.3)
    assert events and {e.kind for e in events} == {"partial"}
    vad.ongoing_start, vad.segments = None, [(1.0, 2.5)]
    final = _feed(s, 0.1)
    assert [e.kind for e in final] == ["final"]
    assert [w.start for w in final[0].words] == [0.7, 1.7]   # clip starts 0.3 s before the speech: absolute times
    assert s.offset == pytest.approx(2.8, abs=1e-3)           # audio up to the end of the utterance (+0.3 s) is dropped


def test_whisper_long_utterance_is_cut():
    from coach.engines.whisper import MAX_UTTERANCE, STABLE, WhisperStream
    vad = FakeVAD()
    vad.ongoing_start = 0.0
    s = WhisperStream(FakeWhisper(), vad=vad)
    finals = [e for e in _feed(s, MAX_UTTERANCE + 0.5) if e.kind == "final"]
    assert len(finals) == 1
    cut_at = finals[0].words[-1].end
    assert cut_at < MAX_UTTERANCE + 0.1 - STABLE and s.offset == cut_at


def test_whisper_picks_indonesian_or_english():
    from coach.engines.whisper import WhisperEngine
    e = WhisperEngine.__new__(WhisperEngine)          # no model load: a fake detector instead
    e.language = "id+en"
    probs = {}
    e.model = SimpleNamespace(detect_language=lambda audio: ("", 0.0, list(probs.items())))
    second = np.zeros(16000, np.float32)
    probs.update(en=0.63, id=0.32)
    assert e.pick_language(second, None) == "en"
    probs.update(en=0.40, id=0.30, ms=0.15)                # Malay counts as Indonesian
    assert e.pick_language(second, None) == "id"
    assert e.pick_language(second[:8000], "en") == "en"    # too short to judge: keep the current language
    e.language = "id"
    assert e.pick_language(second, None) == "id"


def test_beam_mode_never_repeats_a_final_word():
    from coach.engines.nemotron import to_words
    res = SimpleNamespace(tokens=[" reason", "ing", " meta", "ing", " la"], timestamps=[0.0, 0.4, 1.0, 1.4, 2.0],
                          ys_probs=[0.0] * 5, start_time=0.0)
    # "reasoning" was final with its last piece at 0.4 s; beam search later moved "ing" to 1.4 s
    res.tokens, res.timestamps = [" reason", " meta", "ing", " la"], [0.0, 1.0, 1.4, 2.0]
    assert [w.text for w in to_words(res, after=0.4)] == ["metaing", "la"]
    res.tokens, res.timestamps = [" reason", "ing", " meta"], [0.0, 0.9, 1.0]
    assert [w.text for w in to_words(res, after=0.4)] == ["meta"]
