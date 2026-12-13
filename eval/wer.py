"""WER / CER with one fixed set of normalisation rules, used for every experiment.

Rules: lowercase; hyphens become spaces; punctuation removed (apostrophes kept);
whitespace collapsed; spelling variants in VARIANTS mapped to one form ("Chat GPT" =
"ChatGPT", "organised" = "organized"). Indonesian and mixed files (named *_id-*, *_mix-*) also get
digits written out in Indonesian ("2017" = "dua ribu tujuh belas") and ID_VARIANTS. With --drop-fillers, filled pauses (um, uh, ...)
are removed from both sides, so each run can be scored with and without fillers. Filled pauses are
first reduced to one spelling per family, as the app counts them ("em"/"hmm" = "emm", "eee" = "eh").
References are verbatim: false starts, repeats and dropped word endings are written as spoken.

    python -m eval.wer refs.txt results/run1/hyps.txt [--drop-fillers] [--show]

Both files: one utterance per line, "<id> <text>" (tab or space after the id).
"""
import argparse
import re

import jiwer

from coach.analyzers.fillers import canonical

FILLED_PAUSES = {"um", "uh", "eh", "emm"}  # after canonical(): every other spelling maps to one of these

# Same word, different spelling: not a recognition error. Applied to reference and hypothesis alike.
VARIANTS = {
    "chat gpt": "chatgpt", "pre training": "pretraining", "open ai": "openai", "alex net": "alexnet",
    "image net": "imagenet", "alpha go": "alphago", "alpha fold": "alphafold", "deep mind": "deepmind",
    "fast conformer": "fastconformer", "libri speech": "librispeech",
    "organised": "organized", "popularised": "popularized", "recognisers": "recognizers", "unlabelled": "unlabeled",
}


# Indonesian spellings that differ only by spacing ("dibalik" is a common misspelling of "di balik").
ID_VARIANTS = {"dibalik": "di balik", "didalam": "di dalam", "seringkali": "sering kali", "ditrain": "di train",
               "ketidak bertanggung jawaban": "ketidakbertanggungjawaban"}
ID_UNITS = "nol satu dua tiga empat lima enam tujuh delapan sembilan".split()
ID_SCALES = [(10**12, "triliun"), (10**9, "miliar"), (10**6, "juta"), (1000, "ribu"), (100, "ratus")]


def language(file_id: str) -> str:
    return "id" if re.search(r"_(id|mix)-", file_id) else "en"


def id_number(n: int) -> str:
    """Integer -> Indonesian words: 2017 -> "dua ribu tujuh belas", 1100 -> "seribu seratus"."""
    if n < 10:
        return ID_UNITS[n]
    if n < 20:
        return {10: "sepuluh", 11: "sebelas"}.get(n) or f"{ID_UNITS[n - 10]} belas"
    if n < 100:
        return f"{ID_UNITS[n // 10]} puluh" + (f" {ID_UNITS[n % 10]}" if n % 10 else "")
    for size, name in ID_SCALES:
        if n >= size:
            head, rest = divmod(n, size)
            words = f"se{name}" if head == 1 and size in (100, 1000) else f"{id_number(head)} {name}"
            return words + (f" {id_number(rest)}" if rest else "")


def normalize(text: str, keep_fillers: bool = True, lang: str = "en") -> str:
    if lang == "id":
        text = re.sub(r"\d+", lambda m: id_number(int(m.group())), text)
    t = re.sub(r"[^\w\s']", " ", text.lower().replace("-", " "))
    words = [canonical(w) for w in t.split()]
    if not keep_fillers:
        words = [w for w in words if w not in FILLED_PAUSES]
    t = " ".join(words)
    for variant, spelling in (VARIANTS | ID_VARIANTS if lang == "id" else VARIANTS).items():
        t = re.sub(rf"\b{variant}\b", spelling, t)
    return t


def read(path: str) -> dict[str, str]:
    pairs = (line.split(maxsplit=1) for line in open(path, encoding="utf-8") if line.strip())
    return {p[0]: (p[1].strip() if len(p) > 1 else "") for p in pairs}


def score(refs: dict[str, str], hyps: dict[str, str], keep_fillers: bool = True):
    ids = sorted(refs)
    missing = [i for i in ids if i not in hyps]
    if missing:
        raise KeyError(f"No hypothesis for: {missing}")
    r = [normalize(refs[i], keep_fillers, language(i)) for i in ids]
    h = [normalize(hyps[i], keep_fillers, language(i)) for i in ids]
    out = jiwer.process_words(r, h)
    summary = {
        "files": len(ids),
        "ref_words": sum(len(x.split()) for x in r),
        "wer": round(out.wer, 4),
        "cer": round(jiwer.cer(r, h), 4),
        "substitutions": out.substitutions,
        "deletions": out.deletions,
        "insertions": out.insertions,
    }
    return summary, out


def filler_scores(out) -> dict:
    """Filled-pause detection from a fillers-kept alignment. Any filler heard where the
    speaker said one counts as a hit ("uh" for "um" too): the app counts fillers, not their type."""
    tp = fp = fn = 0
    for ref, hyp, chunks in zip(out.references, out.hypotheses, out.alignments):
        for c in chunks:
            r, h = ref[c.ref_start_idx:c.ref_end_idx], hyp[c.hyp_start_idx:c.hyp_end_idx]
            if c.type in ("equal", "substitute"):
                for rw, hw in zip(r, h):
                    tp += rw in FILLED_PAUSES and hw in FILLED_PAUSES
                    fn += rw in FILLED_PAUSES and hw not in FILLED_PAUSES
                    fp += hw in FILLED_PAUSES and rw not in FILLED_PAUSES
            else:
                fn += sum(w in FILLED_PAUSES for w in r)
                fp += sum(w in FILLED_PAUSES for w in h)
    precision, recall = tp / (tp + fp) if tp + fp else 0.0, tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"ref_fillers": tp + fn, "precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("refs")
    ap.add_argument("hyps")
    ap.add_argument("--drop-fillers", action="store_true")
    ap.add_argument("--show", action="store_true", help="print word alignments for error analysis")
    a = ap.parse_args()
    summary, out = score(read(a.refs), read(a.hyps), keep_fillers=not a.drop_fillers)
    for k, v in summary.items():
        print(f"{k:>14}: {v}")
    if a.show:
        print(jiwer.visualize_alignment(out))
