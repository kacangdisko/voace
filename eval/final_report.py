"""Every number for the report, recomputed from the recordings, references and result folders.

    python -m eval.final_report > results/final_report.md

Reads data/metadata.csv, data/refs.txt, data/refs_lang.txt, data/scripts/ and results/*/ (hyps.txt,
latency.json). Missing result folders are skipped with a note.
"""
import csv
import json
import statistics as st
from collections import Counter
from pathlib import Path

import jiwer
import numpy as np
import soundfile as sf

from coach.analyzers.pace import syllables
from eval.errors import analyse, classify, report as error_report, terms
from eval.lang_tags import tag
from eval.langsplit import read_tags, split
from eval.replay import script_hotwords
from eval.wer import FILLED_PAUSES, filler_scores, language, normalize, read, score

R = Path("results")
META = {r["file"]: r for r in csv.DictReader(open("data/metadata.csv"))}
REFS = read("data/refs.txt")
SCRIPTS = {p.stem: p.read_text() for p in Path("data/scripts").glob("*.txt")}
TAGS = read_tags("data/refs_lang.txt")
pct = lambda x: f"{x:.1%}"


def files(script=None, speed=None, speaker=None):
    return sorted(f for f, m in META.items() if (script is None or m["script"] in script)
                  and (speed is None or m["speed"] == speed) and (speaker is None or m["speaker"] == speaker))


BASE = files(("en-a", "en-b", "en-c"), "normal")
CONDITIONS = [("Baseline: EN-A/B/C normal", BASE)] + [
    (f"E1 speed: EN-A {s}", files(("en-a",), s)) for s in ("slow", "normal", "fast")] + [
    (f"E4 speaker {k}: baseline files", [f for f in BASE if f.startswith(k)]) for k in ("S01", "S02", "S03", "S04")] + [
    ("E5 fillers: EN-A-F", files(("en-af",))), ("Unscripted talks", files(("free",))),
    ("E7: ID-A (pure Indonesian)", files(("id-a",))), ("E7: MIX-A (mixed)", files(("mix-a",))),
    ("E7: MIX-A-F (mixed, fillers)", files(("mix-af",)))]


def hyps(run):
    p = R / run / "hyps.txt"
    return read(p) if p.exists() else None


def lat(run):
    p = R / run / "latency.json"
    return json.loads(p.read_text()) if p.exists() else None


def wer_row(fs, h, refs=REFS):
    fs = [f for f in fs if f in h]
    if not fs:
        return None
    s, out = score({f: refs[f] for f in fs}, h)
    d, _ = score({f: refs[f] for f in fs}, h, keep_fillers=False)
    return s, d, filler_scores(out), fs


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out) + "\n"


def script_ref(f):
    return SCRIPTS.get(META[f]["script"])


def dataset():
    print("## Dataset\n")
    rows, tot = [], [0, 0.0, 0, 0]
    for script in ("en-a", "en-af", "en-b", "en-c", "free", "id-a", "mix-a", "mix-af"):
        for speed in ("slow", "normal", "fast"):
            fs = files((script,), speed)
            if not fs:
                continue
            mins = sum(float(META[f]["duration_s"]) for f in fs) / 60
            words = sum(len(normalize(REFS[f], lang=language(f)).split()) for f in fs)
            fill = sum(w in FILLED_PAUSES for f in fs for w in normalize(REFS[f], lang=language(f)).split())
            rows.append([script.upper(), speed, len(fs), f"{mins:.1f}", words, fill])
            tot = [tot[0] + len(fs), tot[1] + mins, tot[2] + words, tot[3] + fill]
    rows.append(["Total", "", tot[0], f"{tot[1]:.1f}", tot[2], tot[3]])
    print(table(["Script", "Speed", "Files", "Minutes", "Reference words", "Filled pauses"], rows))
    spk = Counter()
    for f, m in META.items():
        spk[m["speaker"]] += float(m["duration_s"]) / 60
    print("Minutes per speaker: " + ", ".join(f"{k} {v:.1f}" for k, v in sorted(spk.items())) + "\n")
    clipped, gaps = [], []
    for f in sorted(META):
        a, sr = sf.read(f"data/raw/{f}", dtype="float32")
        c = int((np.abs(a) >= 0.999).sum())
        z = np.abs(a) < 1e-5
        edges = np.diff(np.r_[0, z.astype(np.int8), 0])
        runs = np.flatnonzero(edges == -1) - np.flatnonzero(edges == 1)
        starts = np.flatnonzero(edges == 1)
        inner = [r for r, s in zip(runs, starts) if s > sr * 0.5 and s + r < len(a) - sr * 0.5]
        clipped.append(c)
        gaps.append(max(inner, default=0) / sr * 1000)
    print(f"Audio checks over {len(META)} files: clipped samples total {sum(clipped)} (max {max(clipped)} in one file); "
          f"longest digital silence inside a recording {max(gaps):.0f} ms.\n")


def references():
    print("## References: verbatim against script\n")
    rows = []
    for script in ("en-a", "en-af", "en-b", "en-c", "id-a", "mix-a", "mix-af"):
        fs = files((script,))
        edits = words = 0
        for f in fs:
            o = jiwer.process_words(normalize(SCRIPTS[script], lang=language(f)), normalize(REFS[f], lang=language(f)))
            edits += o.substitutions + o.deletions + o.insertions
            words += len(o.references[0])
        rows.append([script.upper(), len(fs), words, edits, pct(edits / words)])
    print(table(["Script", "Files", "Script words", "Words changed to match the recording", "Share"], rows))


def english_accuracy(run="final-nemotron"):
    h = hyps(run)
    print(f"## English model accuracy ({run})\n")
    rows = []
    for name, fs in CONDITIONS:
        r = wer_row(fs, h)
        if not r:
            continue
        s, d, fl, fs = r
        script_refs = {f: script_ref(f) for f in fs if script_ref(f)}
        vs_script = pct(score(script_refs, h)[0]["wer"]) if len(script_refs) == len(fs) else "-"
        fill = f"{fl['recall']:.0%} / {fl['precision']:.0%} (n={fl['ref_fillers']})" if fl["ref_fillers"] >= 10 else "-"
        rows.append([name, len(fs), s["ref_words"], pct(s["wer"]), vs_script, pct(d["wer"]), pct(s["cer"]),
                     f"{s['substitutions']}/{s['deletions']}/{s['insertions']}", fill])
    print(table(["Condition", "Files", "Words", "WER", "WER vs script", "WER, fillers dropped", "CER", "S/D/I",
                 "Filler recall / precision"], rows))
    L = lat(run)
    if L:
        print(f"Fast-replay RTF over {len(L['files'])} files: mean {st.mean(x['rtf'] for x in L['files']):.3f}.\n")


def ablation():
    print("## Engine fix: decoder reset at every pause\n")
    rows = []
    for run, label in (("asr-560ms-reset", "Reset at every pause (first version)"), ("final-nemotron", "One continuous stream (final)")):
        h = hyps(run)
        if h:
            s, *_ = wer_row(BASE, h)
            rows.append([label, pct(s["wer"]), f"{s['substitutions']}/{s['deletions']}/{s['insertions']}"])
    print(table(["Decoder", "Baseline WER", "S/D/I"], rows))


def noise():
    print("## E3 noise (baseline files)\n")
    rows = []
    for run, label in (("noise-clean", "Clean"), ("noise-snr20", "20 dB"), ("noise-snr10", "10 dB"), ("noise-snr5", "5 dB")):
        h, L = hyps(run), lat(run)
        if not h:
            continue
        s, d, fl, fs = wer_row(BASE, h)
        per = [pct(score({f: REFS[f] for f in fs if f.startswith(k)}, h)[0]["wer"]) for k in ("S01", "S02", "S03", "S04")]
        p = Counter()
        for x in L["files"]:
            p.update(x.get("pauses", {}))
        written = sum(w in FILLED_PAUSES for f in fs for w in normalize(h[f]).split())
        rows.append([label, pct(s["wer"]), pct(s["cer"]), f"{s['substitutions']}/{s['deletions']}/{s['insertions']}", *per,
                     f"{sum(p.values())} ({p['good']}/{p['long']}/{p['freeze']})", written])
    print(table(["Condition", "WER", "CER", "S/D/I", "S01", "S02", "S03", "S04", "Pauses found (good/long/freeze)",
                 "Fillers written"], rows))


def latency():
    print("## Latency (real-time replay, all normal-speed files of each run)\n")
    rows = []
    for run, label in (("latency-560ms", "MacBook M4, 560 ms"), ("latency-160ms", "MacBook M4, 160 ms"),
                       ("latency-560ms-windows-dell", "Dell Inspiron 7460, 560 ms"),
                       ("latency-560ms-windows", "ASUS TUF F15, 560 ms (not valid)")):
        L, h = lat(run), hyps(run)
        if not L:
            continue
        F = [x for x in L["files"] if x.get("word_delay_ms")]
        m = lambda k, q: round(st.mean(x[k][q] for x in F))
        s, *_ = wer_row(BASE, h)
        rows.append([label, len(F), m("word_delay_ms", "p50"), m("word_delay_ms", "p90"), m("final_delay_ms", "p50"),
                     m("lag_ms", "p50"), f"{st.mean(x['rtf'] for x in F):.3f} ({min(x['rtf'] for x in F)}-{max(x['rtf'] for x in F)})",
                     pct(s["wer"])])
    print(table(["Laptop, chunk", "Files", "Word delay p50 (ms)", "Word delay p90 (ms)", "Line final p50 (ms)",
                 "Lag p50 (ms)", "RTF mean (range)", "Baseline WER"], rows))
    print("Each latency figure is the mean over files of that file's median or 90th percentile.\n")
    print("Indo-English (Bahasa) mode, Whisper small, real-time replay\n")
    rows = []
    for run, label in (("latency-whisper-final-mac", "MacBook M4, macOS, final engine"),
                       ("latency-whisper-final-dell", "Dell Inspiron 7460 (2016), final engine"),
                       ("latency-whisper-final", "Linux VM on the MacBook M4, 4 threads, final engine"),
                       ("whisper-small-stream-rt", "Linux VM on the MacBook M4, 4 threads, earlier engine (forced id)")):
        L, h = lat(run), hyps(run)
        if not L:
            continue
        for tag, name in (("_mix-a_", "mixed"), ("_id-a_", "pure Indonesian")):
            F = [x for x in L["files"] if tag in x["file"] and x.get("word_delay_ms")]
            if not F:
                continue
            m = lambda k, q: round(st.mean(x[k][q] for x in F))
            w = wer_row([x["file"] for x in F], h)
            rows.append([label, name, len(F), m("word_delay_ms", "p50"), m("word_delay_ms", "p90"), m("final_delay_ms", "p50"),
                         m("lag_ms", "p50"), f"{st.mean(x['rtf'] for x in F):.3f} ({min(x['rtf'] for x in F)}-{max(x['rtf'] for x in F)})",
                         pct(w[0]["wer"]) if w else "-"])
    print(table(["Machine, engine", "Speech", "Files", "Word delay p50 (ms)", "Word delay p90 (ms)", "Line final p50 (ms)",
                 "Lag p50 (ms)", "RTF mean (range)", "WER"], rows))


def hotword_counts(fs, h):
    n = wrong = extra = 0
    for f in fs:
        hw = {t for w in script_hotwords(Path(f)) for t in normalize(w).split()}
        o = jiwer.process_words(normalize(REFS[f]), normalize(h[f]))
        ref, hyp = o.references[0], o.hypotheses[0]
        n += sum(w in hw for w in ref)
        for c in o.alignments[0]:
            if c.type in ("substitute", "delete"):
                wrong += sum(w in hw for w in ref[c.ref_start_idx:c.ref_end_idx])
            if c.type in ("substitute", "insert"):
                extra += sum(w in hw for w in hyp[c.hyp_start_idx:c.hyp_end_idx])
    return n, wrong, extra


def e5_english():
    print("## E5 English: hotwords from the script (Nemotron)\n")
    rows = []
    for run, label in (("final-nemotron", "Greedy, no hotwords (app default)"), ("e5-en-beam", "Beam, no hotwords"),
                       ("e5-en-hotwords-s1.5", "Beam + hotwords, bonus 1.5"), ("e5-en-hotwords-s2", "Beam + hotwords, bonus 2.0 (app)"),
                       ("e5-en-hotwords-s3", "Beam + hotwords, bonus 3.0")):
        h, L = hyps(run), lat(run)
        if not h:
            continue
        s, *_ = wer_row(BASE, h)
        n, wrong, extra = hotword_counts(BASE, h)
        rtf = st.mean(x["rtf"] for x in L["files"] if x["file"] in BASE) if L else float("nan")
        rows.append([label, pct(s["wer"]), f"{wrong}/{n} = {wrong / n:.0%}", extra, f"{rtf:.3f}"])
    print("12 baseline files\n")
    print(table(["Decoding", "WER", "Hotword words wrong", "Hotwords written but not said", "RTF (fast)"], rows))
    other = files(("en-a",), "slow") + files(("en-a",), "fast") + files(("en-af",))
    rows = []
    for run, label in (("final-nemotron", "Greedy, no hotwords"), ("e5-en-hotwords-s2-more", "Beam + hotwords, bonus 2.0")):
        h = hyps(run)
        if not h:
            continue
        s, d, fl, fs = wer_row(other, h)
        n, wrong, extra = hotword_counts(other, h)
        af = filler_scores(score({f: REFS[f] for f in files(("en-af",))}, h)[1])
        rows.append([label, pct(s["wer"]), f"{wrong}/{n} = {wrong / n:.0%}", extra, f"{af['recall']:.0%} / {af['precision']:.0%}"])
    print("12 other scripted files (EN-A slow and fast, EN-A-F)\n")
    print(table(["Decoding", "WER", "Hotword words wrong", "Hotwords written but not said", "EN-A-F filler recall / precision"], rows))
    print("Hotwords per script: " + "; ".join(f"{s.upper()}: {', '.join(script_hotwords(Path(f'S01_{s}_normal.wav')))}"
                                             for s in ("en-a", "en-b", "en-c")) + "\n")


def lang_split(h, fs):
    n, e, ins, missed = split(REFS, TAGS, h, fs)
    rate = lambda t: f"{e[t] / n[t]:.1%}" if n[t] else "-"
    return n, e, ins, missed, rate


def e5_bahasa():
    print("## E5 Bahasa: hotwords and filler prompt (Whisper small, live pipeline)\n")
    rows = []
    for run, label in (("whisper-small-stream", "Plain, language forced to id"), ("e5-whisper-hotwords", "+ hotwords (forced id)"),
                       ("e5-whisper-fillerprompt", "+ filler prompt (forced id)"), ("whisper-small-stream-iden", "Plain, id+en"),
                       ("final-whisper", "Final app setting: id+en + filler prompt")):
        h = hyps(run)
        if not h:
            continue
        idw = wer_row(files(("id-a",)), h)[0]["wer"]
        mxw = wer_row(files(("mix-a",)), h)[0]["wer"]
        _, _, _, _, ri = lang_split(h, files(("id-a",)))
        n, e, ins, missed, rm = lang_split(h, files(("mix-a",)))
        inv = sum(w in FILLED_PAUSES for f in files(("id-a", "mix-a")) for w in normalize(h[f], lang="id").split())
        rows.append([label, pct(idw), pct(mxw), f"{ri('NAME')} / {rm('NAME')}", f"{1 - e['EN'] / n['EN']:.0%}", inv])
    print(table(["Setting", "WER ID-A", "WER MIX-A", "Names wrong (ID-A / MIX-A)", "English words kept (MIX-A)",
                 "Fillers written (none said)"], rows))
    print("Filler detection on MIX-A-F (MIX-A read with fillers)\n")
    rows = []
    for run, label in (("e5-mixaf-plain", "Whisper small live, id+en, no prompt"), ("e5-mixaf-fillerprompt", "Whisper small live, id+en + filler prompt (app)"),
                       ("whisper-turbo-offline-fp", "Whisper turbo offline + filler prompt")):
        h = hyps(run)
        if not h:
            continue
        s, d, fl, fs = wer_row(files(("mix-af",)), h)
        per = [f"{filler_scores(score({f: REFS[f]}, h)[1])['recall']:.0%}" for f in fs]
        rows.append([label, pct(s["wer"]), f"{fl['recall']:.0%}", f"{fl['precision']:.0%}", f"{fl['f1']:.2f}", " ".join(per)])
    print(table(["Setting", "WER", "Filler recall", "Filler precision", "F1", "Recall per speaker S01-S04"], rows))


def e7():
    print("## E7 language: errors by word language\n")
    rows = []
    for run, label in (("final-nemotron", "Nemotron (English model)"), ("whisper-small-stream", "Whisper small live, forced id"),
                       ("final-whisper", "Whisper small live, final setting"), ("whisper-small-offline", "Whisper small offline"),
                       ("whisper-turbo-offline", "Whisper turbo offline")):
        h = hyps(run)
        if not h:
            continue
        for script in ("id-a", "mix-a"):
            fs = [f for f in files((script,)) if f in h]
            if not fs:
                continue
            n, e, ins, missed, rate = lang_split(h, fs)
            total = sum(n.values())
            surv = f"{rate('EN')} ({1 - e['EN'] / n['EN']:.0%})" if n["EN"] else "-"
            rows.append([label, script.upper(), total, pct((sum(e.values()) + ins) / total), rate("ID"), surv, rate("NAME"), ins])
    print(table(["Model", "Script", "Words", "WER", "ID words wrong", "EN words wrong (kept)", "Names wrong", "Insertions"], rows))
    n = Counter(t for f in files(("mix-a",)) for _, t in TAGS[f])
    print(f"Tags per MIX-A file (mean): {', '.join(f'{k} {v / 4:.0f}' for k, v in n.items())}.\n")
    h = hyps("final-whisper")
    if h:
        _, _, _, missed, _ = lang_split(h, files(("mix-a",)))
        print("English words most often lost, final setting: " + ", ".join(f"{w} -> {x} x{c}" for (w, x), c in missed.most_common(8)) + "\n")
    rows = []
    for run, label in (("bahasa-mode-english-forced-id", "Language forced to id"), ("bahasa-mode-english-iden", "id+en (app)")):
        h = hyps(run)
        if h:
            f = sorted(h)[0]
            rows.append([label, f, pct(score({f: REFS[f]}, h)[0]["wer"])])
    print("English speech in Bahasa mode (Whisper small, live)\n")
    print(table(["Setting", "File", "WER"], rows))


def errors():
    print("## Error analysis (English model, all English files)\n")
    h = hyps("final-nemotron")
    T = terms()
    print(error_report(*analyse(REFS, h, T), T).split("\n## Recurring")[0] + "\n")


def pace():
    print("## Speaking rate by language (same 4 speakers, same talk, normal speed)\n")
    rows = []
    for script, lang in (("en-a", "en"), ("id-a", "id"), ("mix-a", "id")):
        wpm, sps, spw = [], [], []
        for f in files((script,), "normal"):
            w = normalize(REFS[f], lang=lang).split()
            t = float(META[f]["duration_s"])
            syl = sum(syllables(x, lang) for x in w)
            wpm.append(len(w) / t * 60); sps.append(syl / t); spw.append(syl / len(w))
        rows.append([script.upper(), round(st.mean(wpm)), f"{min(wpm):.0f}-{max(wpm):.0f}", f"{st.mean(sps):.2f}", f"{st.mean(spw):.2f}"])
    print(table(["Script", "WPM (mean)", "WPM range", "Syllables/s", "Syllables per word"], rows))


if __name__ == "__main__":
    print("# Voace final report numbers\n")
    for part in (dataset, references, english_accuracy, ablation, noise, latency, e5_english, e5_bahasa, e7, errors, pace):
        part()
