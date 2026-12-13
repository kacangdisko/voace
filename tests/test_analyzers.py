from types import SimpleNamespace

from coach.analyzers import fillers, pace, pauses
from coach.engines.nemotron import to_words
from coach.events import Word, norm


def words(*items):
    return [Word(text, start, start + 0.3) for text, start in items]


def test_norm():
    assert norm("Hello,") == "hello"
    assert norm("don't") == "don't"
    assert norm("data-data.") == "data-data"


def test_syllables():
    assert [pace.syllables(w) for w in ["the", "make", "little", "presentation", "um"]] == [1, 1, 2, 4, 1]
    assert pace.syllables("mempresentasikan", "id") == 6
    assert pace.syllables("pantai", "id") == 2


def speech(text, gaps=None):
    """Words 0.25 s long, 0.1 s apart; gaps={index: seconds} adds a pause before that word."""
    out, t = [], 0.0
    for i, w in enumerate(text.split()):
        t += (gaps or {}).get(i, 0.0)
        out.append(Word(w, round(t, 2), round(t + 0.25, 2)))
        t += 0.35
    return out


def found(ws, end_is_boundary=True):
    return [h[2] for h in fillers.find(ws, fillers.EN, end_is_boundary)]


def test_fillers_counted_only_when_used_as_fillers():
    ws = speech("So, today we like this. It's actually faster, like, basically you know that um works")
    assert found(ws) == ["so", "like", "basically", "um"]
    assert fillers.summary(ws, fillers.EN, minutes=0.5)["total"] == 4


def test_fillers_normal_use_not_counted():
    assert found(speech("I like it so much and it is actually good")) == []
    assert found(speech("it is so good")) == []


def test_fillers_pause_marks_a_filler():
    assert found(speech("it is so good", gaps={3: 0.8})) == ["so"]    # "so ... good"
    assert found(speech("we actually need this", gaps={1: 0.8})) == ["actually"]


def test_fillers_live_edge_waits_for_context():
    ws = speech("it is actually")
    assert found(ws, end_is_boundary=False) == []   # next word not heard yet
    assert found(ws, end_is_boundary=True) == ["actually"]
    assert fillers.flags(speech("um I like it"), fillers.EN) == [True, False, False, False]


def test_pace_and_nudge():
    ws = words(*[(f"w{i}", i * 0.3) for i in range(100)])  # 200 wpm
    p = pace.Pace(window=20)
    m = p.measure(ws, now=30.0)
    assert 190 <= m["wpm"] <= 210
    assert p.nudge(m["wpm"], 10.0) is None
    assert p.nudge(m["wpm"], 20.5) == "Slow down a little"
    assert p.nudge(m["wpm"], 25.0) is None  # only once per fast stretch


def test_pauses():
    pa = pauses.Pauses()
    pa.add([(0.0, 2.0), (2.3, 4.0), (5.0, 6.0), (8.5, 9.0), (13.0, 14.0)])
    assert pa.counts() == {"good": 1, "long": 1, "freeze": 1}
    assert not pa.freeze_now(16.0, speaking=True)
    assert pa.freeze_now(17.5, speaking=False)
    assert not pa.freeze_now(18.0, speaking=False)  # flagged once


def test_pause_counted_when_speech_resumes():
    pa = pauses.Pauses()
    pa.add([(0.0, 2.0)])
    pa.add([], ongoing_start=6.0)          # speech resumed, segment not finished yet
    assert pa.counts()["freeze"] == 1
    pa.add([(6.0, 9.0)])                   # same segment finishes later: no double count
    assert pa.counts() == {"good": 0, "long": 0, "freeze": 1}


def test_token_merge():
    res = SimpleNamespace(tokens=[" A", "fter", " ear", "ly", ","], timestamps=[0.56, 0.56, 0.72, 0.72, 0.8],
                          ys_probs=[-0.1, 0.0, -0.5, -0.5, 0.0], start_time=7.0)
    ws = to_words(res)
    assert [w.text for w in ws] == ["After", "early,"]
    assert ws[1].start == 7.72 and ws[1].end == 7.88
    assert 0 < ws[1].conf < 1


def test_filler_spellings_are_one_filler():
    from coach.analyzers.fillers import canonical, summary
    assert [canonical(w) for w in ("em", "emmm", "hmm", "ehm", "eee", "umm", "uhh", "erm")] == \
        ["emm", "emm", "emm", "emm", "eh", "um", "uh", "um"]
    assert canonical("them") == "them" and canonical("meme") == "meme"
    words = [Word(t, i, i + 0.3) for i, t in enumerate(["Em,", "jadi", "eee", "token"])]
    assert summary(words, ["eh", "emm"], 1.0)["total"] == 2
