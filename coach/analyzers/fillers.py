import re
from collections import Counter

from ..events import Word, norm

EN = ["um", "uh", "like", "you know", "basically", "actually", "so"]
ID = ["eh", "emm", "jadi", "terus", "kayak", "apa ya", "gitu", "nah", "sebenernya"]
DEFAULT_FILLERS = {"en": EN, "id": ID + EN}  # Bahasa speakers mix English fillers in

# These are also normal words ("I like it", "so that", "jadi lebih baik"). They count as a
# filler only at a boundary: opening a sentence, or next to a comma or a pause.
CONTEXTUAL = {"like", "so", "actually", "basically", "you know", "jadi", "terus", "kayak", "sebenernya"}
NOT_AFTER = {"like": {"i", "you", "we", "they", "would", "i'd", "we'd", "you'd", "look", "looks", "looked",
                      "feel", "feels", "felt", "seem", "seems", "sound", "sounds", "something"}}
NOT_BEFORE = {"so": {"that", "much", "many", "far", "long"},
              "you know": {"that", "what", "how", "why", "where", "who", "if", "the"}}
PAUSE = 0.5       # seconds of silence that marks a boundary
# ASR engines spell filled pauses many ways (Whisper: "em", "emmm", "hmm", "eee"); each family is one filler.
FAMILIES = [(re.compile(r"u+m+|e+r+m+"), "um"), (re.compile(r"u+h+|e+r+|a+h+"), "uh"),
            (re.compile(r"e+h*m+|h+m+|m{2,}"), "emm"), (re.compile(r"e+h*"), "eh")]


def canonical(token: str) -> str:
    """'emmm' -> 'emm', 'eee' -> 'eh', 'umm' -> 'um'; any other word unchanged."""
    return next((word for pattern, word in FAMILIES if pattern.fullmatch(token)), token)

PUNCT = ",.?!"


def find(words: list[Word], fillers: list[str], end_is_boundary: bool = True) -> list[tuple[int, int, str]]:
    """Return (first word index, word count, filler) hits; longest phrase wins.
    end_is_boundary: False while the last word is still live (its next word unknown)."""
    phrases = sorted({tuple(canonical(t) for t in f.lower().split()) for f in fillers if f.strip()}, key=len, reverse=True)
    tokens = [canonical(norm(w.text)) for w in words]
    hits, i = [], 0
    while i < len(tokens):
        for p in phrases:
            if tuple(tokens[i:i + len(p)]) == p:
                phrase = " ".join(p)
                if _used_as_filler(words, tokens, i, len(p), phrase, end_is_boundary):
                    hits.append((i, len(p), phrase))
                i += len(p)
                break
        else:
            i += 1
    return hits


def _used_as_filler(words, tokens, i, n, phrase, end_is_boundary) -> bool:
    if phrase not in CONTEXTUAL:
        return True
    prev, last = (words[i - 1] if i else None), words[i + n - 1]
    nxt = words[i + n] if i + n < len(words) else None
    if prev and tokens[i - 1] in NOT_AFTER.get(phrase, ()):
        return False
    if nxt and tokens[i + n] in NOT_BEFORE.get(phrase, ()):
        return False
    opens = prev is None or prev.text[-1] in PUNCT or words[i].start - prev.end >= PAUSE
    closes = last.text[-1] in PUNCT or (nxt.start - last.end >= PAUSE if nxt else end_is_boundary)
    return opens or closes


def flags(words: list[Word], fillers: list[str], end_is_boundary: bool = True) -> list[bool]:
    marked = {i + k for i, n, _ in find(words, fillers, end_is_boundary) for k in range(n)}
    return [i in marked for i in range(len(words))]


def summary(words: list[Word], fillers: list[str], minutes: float, end_is_boundary: bool = True) -> dict:
    counts = Counter(f for _, _, f in find(words, fillers, end_is_boundary))
    total = sum(counts.values())
    return {
        "total": total,
        "per_min": round(total / minutes, 1) if minutes > 0 else 0.0,
        "by_word": dict(counts.most_common()),
    }
