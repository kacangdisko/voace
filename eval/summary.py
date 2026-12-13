"""WER per experiment condition from one replay of every file.

    python -m eval.summary data/refs.txt results/asr-560ms [--latency results/latency-560ms ...]

Groups files using data/metadata.csv and writes <run>/summary.md. Each --latency folder (a --realtime
replay) adds a table of per-condition latency: the mean over files of each file's median and p90.
"""
import argparse
import csv
import json
import statistics
from pathlib import Path

from eval.wer import filler_scores, read, score


def conditions(meta: list[dict]):
    """(name, files) per condition. Baseline = scripted English at normal speed."""
    def pick(**want):
        return [r["file"] for r in meta if all(r[k] in (v if isinstance(v, tuple) else (v,)) for k, v in want.items())]

    base = {"script": ("en-a", "en-b", "en-c"), "speed": "normal"}
    yield "Baseline: EN-A/B/C, normal speed", pick(**base)
    for speed in ("slow", "normal", "fast"):
        yield f"E1 speed: EN-A {speed}", pick(script="en-a", speed=speed)
    for spk in sorted({r["speaker"] for r in meta}):
        yield f"E4 speaker {spk}: baseline files", pick(**base, speaker=spk)
    yield "E5 fillers: EN-A read with fillers", pick(script="en-af")
    yield "E5 fillers: MIX-A read with fillers", pick(script="mix-af")
    yield "E7 language: pure Indonesian", pick(script="id-a")
    yield "E7 language: mixed Indonesian-English", pick(script="mix-a")
    yield "Unscripted talks", pick(script="free")


def table(refs: dict, hyps: dict, meta: list[dict]) -> str:
    lines = ["| Condition | Files | Ref words | WER | WER, fillers dropped | CER | Filler recall | Filler precision |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, files in conditions(meta):
        ids = {f: refs[f] for f in files if f in refs and f in hyps}
        if not ids:
            continue
        kept, out = score(ids, hyps)
        dropped, _ = score(ids, hyps, keep_fillers=False)
        f = filler_scores(out)
        fill = (f"{f['recall']:.0%} | {f['precision']:.0%}") if f["ref_fillers"] else "- | -"
        lines.append(f"| {name} | {kept['files']} | {kept['ref_words']} | {kept['wer']:.1%} | "
                     f"{dropped['wer']:.1%} | {kept['cer']:.1%} | {fill} |")
    return "\n".join(lines)


def latency_table(run: Path, meta: list[dict]) -> str:
    stats = {x["file"]: x for x in json.loads((run / "latency.json").read_text())["files"]}
    lines = [f"Latency, {run.name}", "",
             "| Condition | Files | Word delay p50 | Word delay p90 | Line final p50 | RTF |",
             "| --- | --- | --- | --- | --- | --- |"]
    for name, files in conditions(meta):
        xs = [stats[f] for f in files if f in stats and stats[f].get("word_delay_ms")]
        if xs:
            mean = lambda key, q: round(statistics.mean(x[key][q] for x in xs))
            lines.append(f"| {name} | {len(xs)} | {mean('word_delay_ms', 'p50')} ms | {mean('word_delay_ms', 'p90')} ms | "
                         f"{mean('final_delay_ms', 'p50')} ms | {statistics.mean(x['rtf'] for x in xs):.3f} |")
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("refs")
    ap.add_argument("run", type=Path, help="replay output folder with hyps.txt")
    ap.add_argument("--metadata", default="data/metadata.csv")
    ap.add_argument("--latency", type=Path, nargs="*", default=[], help="realtime replay folders with latency.json")
    a = ap.parse_args()
    meta = list(csv.DictReader(open(a.metadata)))
    md = "\n\n".join([table(read(a.refs), read(a.run / "hyps.txt"), meta)] + [latency_table(r, meta) for r in a.latency])
    (a.run / "summary.md").write_text(md + "\n")
    print(md)
