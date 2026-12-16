"""E7: tag every reference word of the Indonesian and mixed recordings as ID, EN, NAME or FILLER.

    python -m eval.lang_tags data/refs.txt > data/refs_lang.txt

One line per file: "<file> word/TAG word/TAG ...", words as eval.wer normalises them. Tags come from the
word lists below, written for the ID-A and MIX-A scripts; every other word is ID. EN and NAME words are
listed on stderr: check them, and fix the file by hand where a word was tagged wrongly. eval.langsplit
refuses tags whose words no longer match refs.txt, so re-run this after correcting a reference.
"""
import argparse
import sys

from eval.wer import FILLED_PAUSES, language, normalize, read

# People, products, companies and acronyms: neither language.
NAME = set("chatgpt claude gemini llama google ashish vaswani meta nvidia anthropic lstm gpu rlhf ai".split())
# English words spoken inside Indonesian sentences (MIX-A), including the English paper title and
# "transformer", kept in English in ID-A too. Loanwords Indonesian spells the same way (model, token,
# parameter) count as Indonesian.
EN = set("""all attention author by chatbot co code constitutional embedding encoding explain feedback fine
architecture from generate grammar human inference is language large learning need network neural next paper positional
predict pretraining prompt random reasoning recurrent reinforcement self sequence setting simple so source
step supervised task temperature the train transformer tune tuning unbelievable vector website you pre tra""".split())


def tag(word: str) -> str:
    return "FILLER" if word in FILLED_PAUSES else "NAME" if word in NAME else "EN" if word in EN else "ID"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("refs")
    for fid, text in sorted(read(ap.parse_args().refs).items()):
        if language(fid) != "id":
            continue
        tagged = [(w, tag(w)) for w in normalize(text, lang="id").split()]
        print(fid, " ".join(f"{w}/{t}" for w, t in tagged))
        for t in ("EN", "NAME", "FILLER"):
            words = [w for w, tt in tagged if tt == t]
            print(f"{fid} {t} ({len(words)}): {' '.join(words)}", file=sys.stderr)
