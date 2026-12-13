"""Deterministic 0-100 rehearsal score, per-slide coaching breakdown, and focus tips."""


def compute_slide_breakdown(
    slides: list[dict],
    slide_events: list[dict],
    words: list[dict],
    pauses: list[dict],
    duration: float,
    pace_band: tuple[int, int],
    skipped_items: list[dict],
) -> tuple[list[dict], list[dict], dict]:
    """Compute per-slide actual vs plan timing, WPM, fillers, pauses, status, and top insights."""
    if not slides:
        return [], [], {"on_plan": 0, "total": 0, "way_off": 0}

    # Build contiguous time ranges per slide from recorded slide_events
    events = sorted(slide_events, key=lambda e: e["t"]) if slide_events else [{"slide_index": 1, "t": 0.0}]
    if events[0]["t"] > 0.01:
        events.insert(0, {"slide_index": slides[0]["slide_index"], "t": 0.0})

    # Aggregate ranges by slide_index (handles revisiting a slide cleanly)
    ranges_by_slide: dict[int, list[tuple[float, float]]] = {s["slide_index"]: [] for s in slides}
    for i, ev in enumerate(events):
        start = float(ev["t"])
        end = float(events[i + 1]["t"]) if i + 1 < len(events) else float(duration)
        if end > start and ev["slide_index"] in ranges_by_slide:
            ranges_by_slide[ev["slide_index"]].append((start, end))

    skipped_by_slide: dict[int, list[dict]] = {}
    for item in skipped_items:
        si = item.get("slide_index")
        if si is not None:
            skipped_by_slide.setdefault(si, []).append(item)

    rows = []
    on_plan_count = 0
    way_off_count = 0

    for s in slides:
        si = s["slide_index"]
        spans = ranges_by_slide.get(si, [])
        actual = round(sum(e - st for st, e in spans), 1)
        start_t = round(spans[0][0], 1) if spans else None
        end_t = round(spans[-1][1], 1) if spans else None
        planned = max(1, int(s.get("planned_duration_s") or 30))

        slide_words = [w for w in words if any(st <= w["start"] < en for st, en in spans)]
        slide_fillers = sum(1 for w in slide_words if w.get("filler"))
        slide_pauses = [p for p in pauses if any(st <= p["start"] < en for st, en in spans)]
        freezes = sum(1 for p in slide_pauses if p["kind"] == "freeze")
        wpm = round(len(slide_words) * 60 / actual) if actual >= 3 and slide_words else 0
        has_skip = len(skipped_by_slide.get(si, [])) > 0

        ratio = actual / planned if planned else 1.0
        if actual == 0:
            timing_tier = "way_off"
            status_label = "Skipped"
            status_tone = "alert"
        elif ratio < 0.55:
            timing_tier = "way_off"
            status_label = "Rushed"
            status_tone = "alert"
        elif ratio > 1.55:
            timing_tier = "way_off"
            status_label = "Too long"
            status_tone = "alert"
        elif ratio < 0.78:
            timing_tier = "bit_off"
            status_label = "Short"
            status_tone = "warn"
        elif ratio > 1.25:
            timing_tier = "bit_off"
            status_label = "Long"
            status_tone = "warn"
        else:
            timing_tier = "on_plan"
            status_label = "On plan"
            status_tone = "good"

        if timing_tier == "on_plan":
            on_plan_count += 1
        elif timing_tier == "way_off":
            way_off_count += 1

        # Refine badge label for freezes / skips / fast pace just like Figma Report
        if freezes and has_skip:
            status_label, status_tone = "Freeze + skip", "alert"
        elif freezes and status_tone == "good":
            status_label, status_tone = "Freeze", "alert"
        elif wpm > pace_band[1] and status_tone in ("good", "warn"):
            status_label, status_tone = "Too fast", "warn"

        rows.append({
            "slide_index": si,
            "title": s["title"],
            "image_path": s.get("image_path"),
            "start": start_t,
            "end": end_t,
            "actual_s": actual,
            "planned_s": planned,
            "wpm": wpm,
            "fillers": slide_fillers,
            "freezes": freezes,
            "pauses": len(slide_pauses),
            "skipped_notes": skipped_by_slide.get(si, []),
            "timing_tier": timing_tier,   # "on_plan" | "bit_off" | "way_off"
            "status_label": status_label,
            "status_tone": status_tone,   # "good" | "warn" | "alert"
        })

    insights = _build_slide_insights(rows, pace_band)
    summary = {"on_plan": on_plan_count, "total": len(slides), "way_off": way_off_count}
    return rows, insights, summary


def _fmt_clock(sec: float) -> str:
    s = max(0, int(round(sec)))
    return f"{s // 60}:{s % 60:02d}"


def _build_slide_insights(rows: list[dict], pace_band: tuple[int, int]) -> list[dict]:
    insights: list[dict] = []
    # Highlight most rushed slide
    rushed = [r for r in rows if r["actual_s"] > 0 and (r["actual_s"] / r["planned_s"]) < 0.65]
    if rushed:
        worst = min(rushed, key=lambda r: r["actual_s"] / r["planned_s"])
        wpm_note = f" at {worst['wpm']} WPM" if worst["wpm"] > pace_band[1] else ""
        insights.append({
            "tone": "alert",
            "slide_index": worst["slide_index"],
            "image_path": worst["image_path"],
            "title": f"You rushed slide {worst['slide_index']}: {worst['title']}",
            "detail": (
                f"{_fmt_clock(worst['actual_s'])} spent vs {_fmt_clock(worst['planned_s'])} planned"
                f"{wpm_note}. Slow down and let the key point land."
            ),
        })

    # Highlight longest over-plan slide
    over = [r for r in rows if (r["actual_s"] / r["planned_s"]) > 1.35]
    if over:
        worst = max(over, key=lambda r: r["actual_s"] / r["planned_s"])
        insights.append({
            "tone": "warn",
            "slide_index": worst["slide_index"],
            "image_path": worst["image_path"],
            "title": f"Slide {worst['slide_index']} ({worst['title']}) ran {_fmt_clock(worst['actual_s'])}",
            "detail": (
                f"Over your {_fmt_clock(worst['planned_s'])} plan. "
                "Trim one example or move extra detail to a backup slide."
            ),
        })

    # Fallback positive insight if everything stayed close to plan
    if not insights and rows:
        best = min(rows, key=lambda r: abs(r["actual_s"] - r["planned_s"]))
        insights.append({
            "tone": "good",
            "slide_index": best["slide_index"],
            "image_path": best["image_path"],
            "title": f"Steady slide pacing across {len(rows)} slides",
            "detail": f"Slide {best['slide_index']} ({best['title']}) hit {_fmt_clock(best['actual_s'])} of {_fmt_clock(best['planned_s'])} planned.",
        })
    return insights[:2]


def compute_score(
    avg_wpm: int,
    pace_band: tuple[int, int],
    fillers_per_min: float,
    freezes: int,
    hesitations: int,
    duration: float,
    target_duration_s: int,
    slide_summary: dict | None = None,
    coverage_pct: int | None = None,
) -> tuple[int, str, str]:
    """Return (score_0_100, verdict_label, verdict_note)."""
    lo, hi = pace_band
    if avg_wpm <= 0:
        pace_pts = 15.0
    elif lo <= avg_wpm <= hi:
        pace_pts = 30.0
    else:
        delta = min(abs(avg_wpm - lo), abs(avg_wpm - hi))
        pace_pts = max(8.0, 30.0 - delta * 0.45)

    # Fillers: <= 1/min = 25, ~2/min = 21, ~5/min = 10
    filler_pts = max(4.0, 25.0 - max(0.0, fillers_per_min - 0.8) * 3.8)

    # Pauses: penalize freezes & hesitations
    pause_pts = max(4.0, 20.0 - freezes * 4.5 - hesitations * 1.5)

    # Duration adherence against target
    if target_duration_s > 0:
        err = abs(duration - target_duration_s) / target_duration_s
        time_pts = 15.0 if err <= 0.1 else max(3.0, 15.0 - (err - 0.1) * 30.0)
    else:
        time_pts = 15.0

    # Slide timing & coverage (10 pts)
    extra_pts = 10.0
    if slide_summary and slide_summary.get("total", 0) > 0:
        on_ratio = slide_summary["on_plan"] / slide_summary["total"]
        extra_pts = 4.0 + 6.0 * on_ratio
    if coverage_pct is not None:
        cov_pts = 10.0 * (coverage_pct / 100.0)
        extra_pts = (extra_pts + cov_pts) / 2.0 if (slide_summary and slide_summary.get("total")) else cov_pts

    score = max(0, min(100, round(pace_pts + filler_pts + pause_pts + time_pts + extra_pts)))

    if score >= 88:
        verdict = "Excellent run"
    elif score >= 75:
        verdict = "Strong run"
    elif score >= 60:
        verdict = "Solid run"
    else:
        verdict = "Needs practice"

    # Build one concise verdict note
    notes = []
    if target_duration_s > 0:
        if duration > target_duration_s * 1.05:
            notes.append("Ran slightly over target time")
        elif duration < target_duration_s * 0.8:
            notes.append("Finished well under target time")
        else:
            notes.append("On time overall")
    if avg_wpm > hi:
        notes.append(f"pace ran fast at {avg_wpm} WPM")
    elif 0 < avg_wpm < lo:
        notes.append(f"pace ran slow at {avg_wpm} WPM")
    if freezes > 0:
        notes.append(f"{freezes} freeze{'s' if freezes > 1 else ''} detected")
    elif fillers_per_min >= 3.0:
        notes.append(f"{fillers_per_min}/min filler rate")

    note_str = ", ".join(notes[:2]) + "." if notes else "Clear pacing and structure."
    note_str = note_str[0].upper() + note_str[1:]
    return score, verdict, note_str


def build_focus_tips(report: dict) -> list[dict]:
    """Generate up to 3 concrete 'Focus for next run' tips from a completed report."""
    tips: list[dict] = []
    pauses = report.get("pauses", {})
    freezes = pauses.get("counts", {}).get("freeze", 0)
    if freezes > 0:
        freeze_items = [p for p in pauses.get("items", []) if p["kind"] == "freeze"]
        first_at = _fmt_clock(freeze_items[0]["start"]) if freeze_items else ""
        tips.append({
            "tone": "alert",
            "icon": "alert",
            "title": "Freezes when you lose your place",
            "detail": (
                f"{freezes} freeze{'s' if freezes > 1 else ''} over 3 s"
                f"{f' (first at {first_at})' if first_at else ''}. "
                "Glance at your notes, take a calm breath, then resume."
            ),
        })

    by_word = report.get("fillers", {}).get("by_word", {})
    total_fillers = report.get("fillers", {}).get("total", 0)
    if by_word:
        top_word, top_n = next(iter(by_word.items()))
        tips.append({
            "tone": "warn",
            "icon": "mic",
            "title": f'“{top_word}” is your top filler',
            "detail": f'{top_n} of your {total_fillers} fillers. Try a silent 1-second breath where you would usually say “{top_word}”.',
        })

    slides = report.get("slides_breakdown", [])
    rushed = [s for s in slides if s.get("status_label") in ("Rushed", "Too long", "Too fast")]
    if rushed:
        s = rushed[0]
        tips.append({
            "tone": "warn",
            "icon": "gauge",
            "title": f"Re-pace slide {s['slide_index']}: {s['title']}",
            "detail": f"Spent {_fmt_clock(s['actual_s'])} of {_fmt_clock(s['planned_s'])} planned ({s['wpm']} WPM). Practice this slide once on its own.",
        })
    elif report.get("avg_wpm", 0) > report.get("pace_band", [130, 160])[1]:
        lo, hi = report.get("pace_band", [130, 160])
        tips.append({
            "tone": "warn",
            "icon": "gauge",
            "title": "Bring average pace into target band",
            "detail": f"Averaged {report['avg_wpm']} WPM vs {lo}–{hi} WPM target. Pause briefly at the end of key sentences.",
        })

    if not tips:
        tips.append({
            "tone": "good",
            "icon": "target",
            "title": "Keep this rhythm in your next run",
            "detail": "Pace, fillers, and pauses were all well controlled. Try rehearsing with teleprompter off to test recall.",
        })
    return tips[:3]
