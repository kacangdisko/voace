"""Error analysis: which kinds of words the recogniser gets wrong.

    python -m eval.errors data/refs.txt results/asr-560ms     # -> results/asr-560ms/errors.md

Uses every English file that the run transcribed (Indonesian and mixed files are left out). Each substitution or deletion goes
in the first class that fits: filler; name or technical term (listed in eval/terms.txt); word ending
(same word, different ending); function word; other. Insertions are counted apart.
"""
import argparse
from collections import Counter
from pathlib import Path

import jiwer

from eval.wer import FILLED_PAUSES, language, normalize, read

FUNCTION = set("""a an the and or but if so of to in on at by for from with as into than then that this these
those it its it's is are was were be been am do does did have has had will would can could should may might
must i you he she we they me him her us them my your our their not no there here what which who when where how""".split())
SUFFIXES = ("'s", "ing", "ed", "es", "s", "d")
CLASSES = ["Name or technical term", "Word ending", "Function word", "Filler", "Other"]


def terms(path: Path = Path(__file__).with_name("terms.txt")) -> set[str]:
    return {w.strip() for w in path.read_text(encoding="utf-8").splitlines() if w.strip() and not w.startswith("#")}


def stem(w: str) -> str:
    for s in SUFFIXES:
        if w.endswith(s) and len(w) - len(s) >= 3:
            return w[: -len(s)]
    return w


def classify(ref: str, hyp: str, term_set: set[str]) -> str:
    if ref in FILLED_PAUSES or hyp in FILLED_PAUSES:
        return "Filler"
    if ref.removesuffix("'s") in term_set:
        return "Name or technical term"
    if hyp and stem(ref) == stem(hyp):
        return "Word ending"
    return "Function word" if ref in FUNCTION else "Other"


def analyse(refs: dict, hyps: dict, term_set: set[str]):
    errors, inserted, spoken = [], Counter(), Counter()
    for fid in sorted(f for f in refs if f in hyps and language(f) == "en"):
        out = jiwer.process_words(normalize(refs[fid]), normalize(hyps[fid]))
        ref, hyp = out.references[0], out.hypotheses[0]
        spoken.update("term" if w.removesuffix("'s") in term_set else "other" for w in ref)
        for c in out.alignments[0]:
            rs, hs = ref[c.ref_start_idx:c.ref_end_idx], hyp[c.hyp_start_idx:c.hyp_end_idx]
            if c.type == "substitute":
                errors += list(zip(rs, hs))
            elif c.type == "delete":
                errors += [(r, "") for r in rs]
            elif c.type == "insert":
                inserted.update(hs)
    return errors, inserted, spoken


def report(errors, inserted, spoken, term_set) -> str:
    by_class = {k: Counter() for k in CLASSES}
    for r, h in errors:
        by_class[classify(r, h, term_set)][(r, h or "-")] += 1
    total = len(errors)
    lines = [f"Spoken words: {sum(spoken.values())}. Errors: {total} substitutions and deletions, "
             f"{sum(inserted.values())} insertions.\n",
             "| Error class | Errors | Share | Most frequent (said → written) |", "| --- | --- | --- | --- |"]
    for k in CLASSES:
        n = sum(by_class[k].values())
        top = ", ".join(f"{r} → {h} ×{c}" for (r, h), c in by_class[k].most_common(4))
        lines.append(f"| {k} | {n} | {n / total:.0%} | {top} |")
    term_err = sum(by_class["Name or technical term"].values())
    lines.append(f"\nNames and technical terms are {spoken['term'] / sum(spoken.values()):.0%} of the spoken words "
                 f"and {term_err / total:.0%} of the errors: {term_err / spoken['term']:.0%} of them are misrecognised, "
                 f"against {(total - term_err) / spoken['other']:.0%} of other words.")
    lines.append("Most frequent insertions: " + ", ".join(f"{w} ×{c}" for w, c in inserted.most_common(6)) + ".")
    pairs = Counter((r, h or "-") for r, h in errors)
    lines += ["\n## Recurring errors (3 or more times)\n", "| Said | Written | Times |", "| --- | --- | --- |"]
    lines += [f"| {r} | {h} | {c} |" for (r, h), c in pairs.most_common() if c >= 3]
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("refs")
    ap.add_argument("run", type=Path, help="replay output folder with hyps.txt")
    a = ap.parse_args()
    term_set = terms()
    md = "# Error analysis\n\n" + report(*analyse(read(a.refs), read(a.run / "hyps.txt"), term_set), term_set)
    (a.run / "errors.md").write_text(md + "\n", encoding="utf-8")
    print(md)
