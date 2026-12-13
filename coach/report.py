from datetime import datetime
from typing import TYPE_CHECKING

from .analyzers import fillers, pace
from .analyzers.scoring import build_focus_tips, compute_score, compute_slide_breakdown
from .config import UNCLEAR_CONF

if TYPE_CHECKING:
    from .session import Session

HESITATION_GAP = 0.6  # a filler ending this close to a pause start counts as a hesitation


def build_report(s: "Session") -> dict:
    words, duration = s.finals, s.audio_t
    hits = fillers.find(words, s.fillers)
    filler_idx = {i + k for i, n, _ in hits for k in range(n)}
    hw_flags = s.hotword_flags(words)
    filler_ends = [words[i + n - 1].end for i, n, _ in hits]

    # Annotate each pause with whether it's a hesitation (filler right before pause) and which slide
    annotated_pauses = []
    hesitations = 0
    for p in s.pauses.items:
        is_hes = any(abs(end - p["start"]) <= HESITATION_GAP for end in filler_ends)
        if is_hes:
            hesitations += 1
        annotated_pauses.append({
            **p,
            "duration": round(p["end"] - p["start"], 1),
            "hesitation": is_hes,
            "slide_index": _slide_at(s.slide_events, p["start"]) if s.slides else None,
        })

    speaking_span = (words[-1].end - words[0].start) if words else 0.0
    wpm, sps = pace.rate(words, words[0].start, words[-1].end + 1e-6, s.lang) if speaking_span > 0 else (0, 0)
    avg_wpm = round(wpm)
    avg_sps = round(sps, 1)

    transcript = [
        {
            "text": w.text,
            "start": w.start,
            "end": w.end,
            "conf": w.conf,
            "filler": i in filler_idx,
            "hotword": hw_flags[i],
            "unclear": bool(w.conf is not None and w.conf < UNCLEAR_CONF),
            "slide_index": _slide_at(s.slide_events, w.start) if s.slides else None,
        }
        for i, w in enumerate(words)
    ]

    filler_summary = fillers.summary(words, s.fillers, duration / 60)
    pause_counts = s.pauses.counts()
    tele_report = s.teleprompter.finish()

    slides_breakdown, slide_insights, slide_summary = compute_slide_breakdown(
        slides=s.slides,
        slide_events=s.slide_events,
        words=transcript,
        pauses=annotated_pauses,
        duration=duration,
        pace_band=s.pace_band,
        skipped_items=tele_report.get("skipped_items", []),
    )

    score, verdict, verdict_note = compute_score(
        avg_wpm=avg_wpm,
        pace_band=s.pace_band,
        fillers_per_min=filler_summary["per_min"],
        freezes=pause_counts.get("freeze", 0),
        hesitations=hesitations,
        duration=duration,
        target_duration_s=s.target_duration_s,
        slide_summary=slide_summary if s.slides else None,
        coverage_pct=tele_report.get("coverage_pct"),
    )

    longest_pause = max(annotated_pauses, key=lambda x: x["duration"], default=None)

    report = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "talk_title": s.talk_title,
        "run_number": s.run_number,
        "lang": s.lang,
        "feedback_level": s.feedback_level,
        "teleprompter_mode": s.teleprompter_mode,
        "engine_label": s.engine_label,
        "target_duration_s": s.target_duration_s,
        "duration": round(duration, 1),
        "word_count": len(words),
        "avg_wpm": avg_wpm,
        "avg_sps": avg_sps,
        "pace_band": list(s.pace_band),
        "pace_timeline": pace.timeline(words, duration, s.lang),
        "score": score,
        "verdict": verdict,
        "verdict_note": verdict_note,
        "fillers": filler_summary,
        "pauses": {"counts": pause_counts, "items": annotated_pauses, "longest": longest_pause},
        "hesitations": hesitations,
        "hotwords": s.hotwords,
        "slides_breakdown": slides_breakdown,
        "slide_insights": slide_insights,
        "slide_summary": slide_summary,
        "slide_events": s.slide_events,
        "teleprompter": tele_report,
        "rtf": round(s.compute_s / duration, 3) if duration else None,
        "transcript": transcript,
    }
    report["focus_tips"] = build_focus_tips(report)
    return report


def _slide_at(slide_events: list[dict], t: float) -> int:
    if not slide_events:
        return 1
    current = slide_events[0]["slide_index"]
    for ev in slide_events:
        if ev["t"] <= t + 0.05:
            current = ev["slide_index"]
        else:
            break
    return current


def to_markdown(r: dict) -> str:
    f, p = r["fillers"], r["pauses"]["counts"]
    title = r.get("talk_title") or "Rehearsal report"
    lines = [
        f"# {title}, Run {r.get('run_number', 1)} ({r['created_at']})",
        "",
        f"**Score:** {r.get('score', '-')} / 100 ({r.get('verdict', '')})",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Duration | {int(r['duration'] // 60)}:{int(r['duration'] % 60):02d} |",
        f"| Words | {r['word_count']} |",
        f"| Average pace | {r['avg_wpm']} wpm ({r['avg_sps']} syllables/s), target {r['pace_band'][0]}-{r['pace_band'][1]} wpm |",
        f"| Fillers | {f['total']} ({f['per_min']}/min) |",
        f"| Pauses | {p['good']} good, {p['long']} long, {p['freeze']} freezes |",
        f"| Hesitations (filler + pause) | {r['hesitations']} |",
    ]
    if r.get("teleprompter", {}).get("enabled"):
        lines.append(f"| Coverage | {r['teleprompter']['coverage_pct']}% |")
    lines += [
        "",
        "## Fillers",
        "",
        *[f"- {word}: {n}" for word, n in f["by_word"].items()],
        "",
        "## Pauses over 2 s",
        "",
        *[f"- {x['start']:.1f}s - {x['end']:.1f}s ({x['kind']})" for x in r["pauses"]["items"] if x["kind"] != "good"],
    ]
    if r.get("slides_breakdown"):
        lines += [
            "",
            "## Slide by slide",
            "",
            "| Slide | Actual / Plan | Pace | Fillers | Status |",
            "| --- | --- | --- | --- | --- |",
            *[
                f"| {s['slide_index']}. {s['title']} | {int(s['actual_s'])}s / {int(s['planned_s'])}s | {s['wpm']} wpm | {s['fillers']} | {s['status_label']} |"
                for s in r["slides_breakdown"]
            ],
        ]
    lines += [
        "",
        "## Transcript (fillers in **bold**)",
        "",
        " ".join(f"**{w['text']}**" if w["filler"] else w["text"] for w in r["transcript"]),
        "",
    ]
    return "\n".join(lines)
