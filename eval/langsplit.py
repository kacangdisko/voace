"""E7: WER split by word language for the Indonesian (ID-A) and mixed (MIX-A) recordings.

    python -m eval.langsplit data/refs.txt data/refs_lang.txt results/whisper-small-stream results/asr-560ms

A reference word is wrong when it is substituted or deleted in the alignment with the recognised text.
English-word survival = share of EN words recognised exactly, in English spelling. Insertions belong to
no reference word and are counted apart; (errors + insertions) / words = the usual WER.
"""
import argparse
from collections import Counter
from pathlib import Path

import jiwer

from eval.wer import language, normalize, read

TAGS = ("ID", "EN", "NAME", "FILLER")


def read_tags(path: str) -> dict[str, list[tuple[str, str]]]:
    out = {}
    for line in open(path, encoding="utf-8"):
        if line.strip():
            fid, *pairs = line.split()
            out[fid] = [tuple(p.rsplit("/", 1)) for p in pairs]
    return out


def split(refs: dict, tags: dict, hyps: dict, files: list[str]):
    words, errors, inserted, missed = Counter(), Counter(), 0, Counter()
    for f in files:
        ref_words = [w for w, _ in tags[f]]
        if ref_words != normalize(refs[f], lang="id").split():
            raise ValueError(f"{f}: refs.txt changed since data/refs_lang.txt was made; re-run eval.lang_tags")
        out = jiwer.process_words(" ".join(ref_words), normalize(hyps[f], lang=language(f)))
        hyp = out.hypotheses[0]
        words.update(t for _, t in tags[f])
        for c in out.alignments[0]:
            if c.type == "insert":
                inserted += c.hyp_end_idx - c.hyp_start_idx
                continue
            if c.type == "equal":
                continue
            for k, i in enumerate(range(c.ref_start_idx, c.ref_end_idx)):
                w, t = tags[f][i]
                errors[t] += 1
                if t == "EN":
                    missed[(w, hyp[c.hyp_start_idx + k] if c.type == "substitute" else "-")] += 1
    return words, errors, inserted, missed


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("refs")
    ap.add_argument("tags")
    ap.add_argument("runs", nargs="+", type=Path)
    a = ap.parse_args()
    refs, tags = read(a.refs), read_tags(a.tags)

    print("| Run | Script | Words | WER | ID words wrong | EN words wrong (survival) | Names wrong | Insertions |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    worst = {}
    for run in a.runs:
        hyps = read(run / "hyps.txt")
        for script in ("id-a", "mix-a", "mix-af"):
            files = sorted(f for f in tags if f"_{script}_" in f and f in hyps)
            if not files:
                continue
            n, e, ins, missed = split(refs, tags, hyps, files)
            total = sum(n.values())
            rate = lambda t: f"{e[t] / n[t]:.1%}" if n[t] else "-"
            surv = f" ({1 - e['EN'] / n['EN']:.0%})" if n["EN"] else ""
            print(f"| {run.name} | {script.upper()} | {total} | {(sum(e.values()) + ins) / total:.1%} | {rate('ID')} "
                  f"| {rate('EN')}{surv} | {rate('NAME')} | {ins} |")
            if script == "mix-a":
                worst[run.name] = missed
    for name, missed in worst.items():
        print(f"\n{name}, English words most often lost (said → written): "
              + ", ".join(f"{w} → {h} ×{c}" for (w, h), c in missed.most_common(8)))
