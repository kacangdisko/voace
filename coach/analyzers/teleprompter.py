"""Live teleprompter alignment (Speaker notes or Full script) using rapidfuzz."""
import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from ..events import Word, norm


@dataclass
class PromptLine:
    index: int
    slide_index: int | None
    text: str
    norm_tokens: list[str]


def split_lines(text: str, slide_index: int | None = None, start_index: int = 0) -> list[PromptLine]:
    """Split notes or a script into speakable bullet/sentence chunks."""
    out: list[PromptLine] = []
    idx = start_index
    for raw_line in text.splitlines():
        line = re.sub(r"^[\-\*\u2022\d\.\)\s]+", "", raw_line).strip()
        if not line:
            continue
        # If a single paragraph is very long, split on sentence endings
        parts = re.split(r"(?<=[.!?])\s+", line) if len(line) > 160 else [line]
        for part in parts:
            part = part.strip()
            if not part:
                continue
            toks = [norm(t) for t in part.split() if norm(t)]
            if toks:
                out.append(PromptLine(idx, slide_index, part, toks))
                idx += 1
    return out


class Teleprompter:
    """Tracks speaker progress across speaker notes (per slide) or a full script."""

    def __init__(self, mode: str, slides: list[dict] | None = None, script_text: str = ""):
        self.mode = mode  # "off" | "notes" | "script"
        self.lines: list[PromptLine] = []
        self.current_idx: int = 0
        self.covered: set[int] = set()
        self.skipped: set[int] = set()
        self.active_slide: int = 1
        self._last_word_count: int = 0

        if mode == "notes" and slides:
            idx = 0
            for s in slides:
                s_lines = split_lines(s.get("speaker_notes", ""), slide_index=s["slide_index"], start_index=idx)
                self.lines.extend(s_lines)
                idx += len(s_lines)
        elif mode == "script":
            if script_text.strip():
                self.lines = split_lines(script_text, slide_index=None, start_index=0)
            elif slides:
                idx = 0
                for s in slides:
                    src = s.get("speaker_notes") or s.get("extracted_text") or ""
                    s_lines = split_lines(src, slide_index=s["slide_index"], start_index=idx)
                    self.lines.extend(s_lines)
                    idx += len(s_lines)

    @property
    def enabled(self) -> bool:
        return self.mode in ("notes", "script") and len(self.lines) > 0

    def set_slide(self, slide_index: int) -> None:
        """When the speaker advances to a new slide, mark uncovered prior-slide lines skipped."""
        if not self.enabled:
            self.active_slide = slide_index
            return
        if slide_index > self.active_slide:
            for ln in self.lines:
                if ln.slide_index is not None and ln.slide_index < slide_index:
                    if ln.index not in self.covered:
                        self.skipped.add(ln.index)
        self.active_slide = slide_index
        # Move pointer to first line of this slide if notes mode
        for ln in self.lines:
            if ln.slide_index == slide_index:
                self.current_idx = ln.index
                break

    def update(self, words: list[Word]) -> dict | None:
        if not self.enabled:
            return None
        if len(words) < 3:
            return self.state()

        # Use the most recent window of spoken words for fuzzy line matching
        recent_tokens = [norm(w.text) for w in words[-28:] if norm(w.text)]
        recent_str = " ".join(recent_tokens)
        if not recent_str:
            return self.state()

        # Candidate search window: current line and up to 4 lines ahead (same slide in notes mode)
        lo = max(0, self.current_idx)
        hi = min(len(self.lines), lo + 5)
        best_idx, best_score = None, 0.0

        for i in range(lo, hi):
            ln = self.lines[i]
            if self.mode == "notes" and ln.slide_index is not None and ln.slide_index != self.active_slide:
                continue
            target_str = " ".join(ln.norm_tokens)
            score = fuzz.partial_ratio(target_str, recent_str)
            # Also check token set overlap for short lines
            tok_overlap = _token_overlap(ln.norm_tokens, recent_tokens)
            combined = 0.6 * score + 0.4 * (tok_overlap * 100)
            if combined > best_score:
                best_score = combined
                best_idx = i

        if best_idx is not None and best_score >= 58:
            # Mark lines strictly before best_idx: if we jumped ahead, earlier uncovered lines are skipped
            for j in range(self.current_idx, best_idx):
                if j not in self.covered:
                    self.skipped.add(j)
            self.current_idx = best_idx
            # Mark current line covered if strong overlap with its words
            ln = self.lines[best_idx]
            if _token_overlap(ln.norm_tokens, recent_tokens) >= 0.55 or best_score >= 76:
                self.covered.add(best_idx)
                self.skipped.discard(best_idx)
                if best_idx + 1 < len(self.lines):
                    nxt = self.lines[best_idx + 1]
                    if self.mode != "notes" or nxt.slide_index == self.active_slide:
                        self.current_idx = best_idx + 1

        self._last_word_count = len(words)
        return self.state()

    def finish(self) -> dict:
        """Finalize coverage and mark remaining uncovered lines as skipped."""
        if not self.enabled:
            return {"enabled": False, "mode": self.mode, "coverage_pct": None, "skipped_items": [], "lines": []}
        for ln in self.lines:
            if ln.index not in self.covered:
                self.skipped.add(ln.index)
        pct = round(100 * len(self.covered) / len(self.lines)) if self.lines else 0
        skipped_items = [
            {
                "index": ln.index,
                "slide_index": ln.slide_index,
                "text": ln.text,
            }
            for ln in self.lines
            if ln.index in self.skipped
        ]
        return {
            "enabled": True,
            "mode": self.mode,
            "coverage_pct": pct,
            "covered_count": len(self.covered),
            "total_count": len(self.lines),
            "skipped_items": skipped_items,
            "lines": [
                {
                    "index": ln.index,
                    "slide_index": ln.slide_index,
                    "text": ln.text,
                    "status": "covered" if ln.index in self.covered else "skipped",
                }
                for ln in self.lines
            ],
        }

    def state(self) -> dict:
        pct = round(100 * len(self.covered) / len(self.lines)) if self.lines else 0
        return {
            "type": "teleprompter",
            "mode": self.mode,
            "current_idx": self.current_idx,
            "covered_indices": sorted(self.covered),
            "skipped_indices": sorted(self.skipped),
            "coverage_pct": pct,
            "total_lines": len(self.lines),
        }


def _token_overlap(target_tokens: list[str], spoken_tokens: list[str]) -> float:
    if not target_tokens:
        return 0.0
    t_set = set(target_tokens)
    s_set = set(spoken_tokens)
    return len(t_set & s_set) / len(t_set)
