"""List every spot where recognition differs from the reference, with its time.

    python -m eval.review data/refs.txt results/asr-560ms > results/asr-560ms/review.md

Listen only at those times. If the speaker really said something else (skipped, repeated or
changed words), correct that line in refs.txt; if they read it right, it is a recognition error: leave it.
"""
import argparse
import json
from pathlib import Path

import jiwer

from eval.wer import ID_VARIANTS, VARIANTS, language, normalize, read


def clock(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


def timed_tokens(words: list, lang: str = "en") -> list[tuple[str, float]]:
    """Recognised words -> normalised tokens with start times, multi-word variants merged as in eval.wer."""
    variants = VARIANTS | ID_VARIANTS if lang == "id" else VARIANTS
    toks = [(tok, start) for text, start in words for tok in normalize(text, lang=lang).split()]
    merged, i = [], 0
    while i < len(toks):
        for n in (3, 2):
            key = " ".join(t for t, _ in toks[i:i + n])
            if i + n <= len(toks) and key in variants:
                merged.append((variants[key], toks[i][1]))
                i += n
                break
        else:
            merged.append(toks[i])
            i += 1
    return merged


def review(ref_text: str, words: list, lang: str = "en") -> tuple[float, list[str]]:
    tokens = timed_tokens(words, lang)
    out = jiwer.process_words(normalize(ref_text, lang=lang), " ".join(t for t, _ in tokens))
    ref, hyp = out.references[0], out.hypotheses[0]
    rows = []
    for c in out.alignments[0]:
        if c.type == "equal":
            continue
        t = tokens[min(c.hyp_start_idx, len(tokens) - 1)][1] if tokens else 0.0
        said = " ".join(ref[c.ref_start_idx:c.ref_end_idx]) or "-"
        heard = " ".join(hyp[c.hyp_start_idx:c.hyp_end_idx]) or "-"
        rows.append(f"| {clock(t)} | {said} | {heard} |")
    return out.wer, rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("refs")
    ap.add_argument("run", type=Path, help="replay output folder with words.json")
    a = ap.parse_args()
    refs, words = read(a.refs), json.loads((a.run / "words.json").read_text())

    print("# Reference review\n\nEach row: refs.txt and the model disagree. Listen at the time.\n"
          "Speaker said what refs.txt says -> model error, change nothing.\n"
          "Speaker said something else (skipped, repeated, changed words) -> correct that line in refs.txt.\n")
    for fid in sorted(f for f in refs if f in words):
        wer, rows = review(refs[fid], words[fid], language(fid))
        print(f"## {fid} - WER {wer:.1%}, {len(rows)} spots\n\n| Time | refs.txt says | Model wrote |\n| --- | --- | --- |")
        print("\n".join(rows) + "\n")
