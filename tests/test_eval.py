from eval.review import review
from eval.wer import filler_scores, normalize, score


def test_normalize_hyphens_and_false_starts():
    assert normalize("Next comes pre-train... next comes pre-training.") == "next comes pre train next comes pretraining"
    assert normalize("Um, the LSTM", keep_fillers=False) == "the lstm"


def test_normalize_spelling_variants():
    assert normalize("Chat GPT was organised") == normalize("ChatGPT was organized") == "chatgpt was organized"


def test_filler_scores_any_filler_counts():
    refs = {"a": "um today I want uh to explain emm this"}
    hyps = {"a": "uh today I want to explain this um"}
    _, out = score(refs, hyps)
    # um->uh is a hit; "uh" and "emm" missed; trailing "um" is a false alarm
    assert filler_scores(out) == {"ref_fillers": 3, "precision": 0.5, "recall": 0.333, "f1": 0.4}


def test_review_lists_mismatches_with_time():
    words = [["Good", 0.5], ["morning", 0.9], ["Chat", 2.0], ["GPT,", 2.3], ["Gemini", 3.1]]
    wer, rows = review("Good morning everyone Claude Gemini", words)
    assert rows == ["| 0:02 | everyone | chatgpt |", "| 0:03 | claude | - |"]
    assert round(wer, 2) == 0.4


def test_error_classes():
    from eval.errors import classify
    terms = {"claude", "meta"}
    assert classify("claude", "cloud", terms) == "Name or technical term"
    assert classify("meta's", "meta", terms) == "Name or technical term"
    assert classify("called", "call", terms) == "Word ending"
    assert classify("a", "", terms) == "Function word"
    assert classify("eh", "uh", terms) == "Filler"
    assert classify("three", "tree", terms) == "Other"


def test_indonesian_normalisation():
    from eval.wer import id_number, language, normalize
    assert [id_number(n) for n in (11, 100, 1100, 2017)] == ["sebelas", "seratus", "seribu seratus", "dua ribu tujuh belas"]
    assert language("S01_id-a_normal.wav") == language("S01_mix-a_normal.wav") == "id"
    assert language("S01_en-a_normal.wav") == "en"
    assert normalize("Tahun 2017, dibalik ChatGPT", lang="id") == "tahun dua ribu tujuh belas di balik chatgpt"
    assert normalize("Tahun 2017", lang="en") == "tahun 2017"


def test_language_split():
    from eval.lang_tags import tag
    from eval.langsplit import split
    assert [tag(w) for w in ("saya", "explain", "claude", "eh")] == ["ID", "EN", "NAME", "FILLER"]
    refs = {"S01_mix-a_normal.wav": "Saya mau explain Claude"}
    tags = {"S01_mix-a_normal.wav": [("saya", "ID"), ("mau", "ID"), ("explain", "EN"), ("claude", "NAME")]}
    hyps = {"S01_mix-a_normal.wav": "saya ya mau eksplain cloud"}
    words, errors, inserted, missed = split(refs, tags, hyps, list(refs))
    assert (words["EN"], errors["EN"], errors["NAME"], errors["ID"], inserted) == (1, 1, 1, 0, 1)
    assert missed[("explain", "eksplain")] == 1
