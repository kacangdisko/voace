"""Slide deck ingestion (.pdf and .pptx): text, speaker notes, slide PNGs, timing plan, and hotwords."""
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import pymupdf
from pptx import Presentation

from .config import UPLOADS_DIR

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "over", "under", "about", "after",
    "before", "between", "through", "during", "without", "within", "using", "based", "more", "than",
    "only", "each", "every", "some", "many", "most", "much", "very", "also", "just", "here", "there",
    "where", "when", "what", "which", "who", "how", "why", "will", "would", "could", "should", "have",
    "has", "had", "been", "being", "are", "was", "were", "can", "may", "not", "our", "your", "their",
    "they", "them", "these", "those", "such", "then", "into", "onto", "upon", "slide", "thank", "you",
    "today", "cover", "problem", "approach", "data", "model", "results", "limitations", "summary",
    "conclusion", "introduction", "overview", "agenda", "outline", "next", "first", "second", "third",
    "one", "two", "three", "four", "five", "ten", "years", "hours", "million", "per", "all", "new",
    "yang", "dan", "dari", "untuk", "dengan", "pada", "dalam", "atau", "akan", "kita", "kami", "ini",
    "itu", "juga", "bisa", "adalah", "terima", "kasih",
}


def libreoffice_binary() -> str | None:
    env_bin = os.getenv("COACH_SOFFICE")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    for candidate in (
        Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
        Path.home() / "Applications/LibreOffice.app/Contents/MacOS/soffice",
        Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
        Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
    ):
        if candidate.is_file():
            return str(candidate)
    return None


def parse_deck(file_bytes: bytes, filename: str, talk_id: int, target_duration_s: int = 420,
               uploads_dir: Path = UPLOADS_DIR) -> tuple[list[dict], list[str]]:
    """Parse a .pdf or .pptx deck into slide records and suggested hotwords.

    Returns (slides, hotwords). Each slide dict has:
      slide_index (1-based), title, planned_duration_s, speaker_notes, extracted_text, image_path
    """
    ext = Path(filename).suffix.lower()
    if ext not in {".pdf", ".pptx"}:
        raise ValueError("Only .pptx and .pdf slide decks are supported")

    out_dir = uploads_dir / f"talk_{talk_id}"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if ext == ".pdf":
        slides = _parse_pdf(file_bytes, out_dir, talk_id)
    else:
        slides = _parse_pptx(file_bytes, out_dir, talk_id)

    if not slides:
        raise ValueError("No slides were found in the uploaded file")

    _assign_planned_durations(slides, target_duration_s)
    hotwords = extract_hotwords(slides)
    return slides, hotwords


def _parse_pdf(file_bytes: bytes, out_dir: Path, talk_id: int) -> list[dict]:
    doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    slides = []
    try:
        for i, page in enumerate(doc, start=1):
            text = (page.get_text("text") or "").strip()
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            title = _clean_title(lines[0] if lines else f"Slide {i}", i)
            img_name = f"slide_{i:02d}.png"
            pix = page.get_pixmap(dpi=180)
            pix.save(str(out_dir / img_name))
            slides.append({
                "slide_index": i,
                "title": title,
                "planned_duration_s": 30,
                "speaker_notes": "",
                "extracted_text": "\n".join(lines[:12]),
                "image_path": f"/api/uploads/talk_{talk_id}/{img_name}",
            })
    finally:
        doc.close()
    return slides


def _parse_pptx(file_bytes: bytes, out_dir: Path, talk_id: int) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        pptx_path = tmp_path / "deck.pptx"
        pptx_path.write_bytes(file_bytes)

        prs = Presentation(str(pptx_path))
        slides = []
        for i, slide in enumerate(prs.slides, start=1):
            title_text = ""
            if slide.shapes.title and slide.shapes.title.text:
                title_text = slide.shapes.title.text.strip()

            body_lines: list[str] = []
            for shape in slide.shapes:
                if not shape.has_text_frame:
                    continue
                for p in shape.text_frame.paragraphs:
                    t = p.text.strip()
                    if t and t != title_text:
                        body_lines.append(t)

            if not title_text and body_lines:
                title_text = body_lines[0]
                body_lines = body_lines[1:]

            notes = ""
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                notes = slide.notes_slide.notes_text_frame.text.strip()

            slides.append({
                "slide_index": i,
                "title": _clean_title(title_text or f"Slide {i}", i),
                "planned_duration_s": 30,
                "speaker_notes": notes,
                "extracted_text": "\n".join(body_lines[:14]),
                "image_path": None,
            })

        # Render high-fidelity PNGs via headless LibreOffice -> PDF -> PyMuPDF.
        soffice = libreoffice_binary()
        if soffice and slides:
            try:
                profile_uri = (tmp_path / "lo_profile").resolve().as_uri()
                subprocess.run(
                    [
                        soffice,
                        "--headless",
                        "--norestore",
                        "--nolockcheck",
                        f"-env:UserInstallation={profile_uri}",
                        "--convert-to",
                        "pdf",
                        "--outdir",
                        str(tmp_path),
                        str(pptx_path),
                    ],
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=90,
                )
                pdf_path = tmp_path / "deck.pdf"
                if pdf_path.exists():
                    doc = pymupdf.open(str(pdf_path))
                    try:
                        for idx, page in enumerate(doc):
                            if idx < len(slides):
                                img_name = f"slide_{idx + 1:02d}.png"
                                page.get_pixmap(dpi=180).save(str(out_dir / img_name))
                                slides[idx]["image_path"] = f"/api/uploads/talk_{talk_id}/{img_name}"
                    finally:
                        doc.close()
            except (subprocess.SubprocessError, OSError):
                # Keep extracted text/notes and let frontend render styled slide cards.
                pass

    return slides


def _clean_title(raw: str, index: int) -> str:
    cleaned = re.sub(r"\s+", " ", raw).strip()
    if not cleaned:
        return f"Slide {index}"
    return cleaned[:64] + ("…" if len(cleaned) > 64 else "")


def _assign_planned_durations(slides: list[dict], target_duration_s: int) -> None:
    """Split target_duration_s across slides weighted by notes + text length."""
    n = len(slides)
    if n == 0:
        return
    total = max(n * 10, int(target_duration_s))
    weights = []
    for i, s in enumerate(slides):
        words = len((s["speaker_notes"] + " " + s["extracted_text"] + " " + s["title"]).split())
        # Title and closing slides are typically shorter unless they have long notes
        base = 8 if (i == 0 or i == n - 1) and len(s["speaker_notes"].split()) < 15 else 18
        weights.append(max(base, words))
    w_sum = sum(weights) or n

    raw = [max(10, round((total * w / w_sum) / 5) * 5) for w in weights]
    diff = total - sum(raw)
    # Absorb rounding remainder on the heaviest middle slide
    if diff != 0:
        heaviest = max(range(n), key=lambda k: weights[k])
        raw[heaviest] = max(10, raw[heaviest] + diff)

    for s, dur in zip(slides, raw):
        s["planned_duration_s"] = int(dur)


def extract_hotwords(slides: list[dict], limit: int = 14) -> list[str]:
    """Extract likely domain terms, acronyms, proper nouns, and hyphenated terms from slides."""
    corpus = "\n".join(
        f"{s.get('title', '')}\n{s.get('extracted_text', '')}\n{s.get('speaker_notes', '')}"
        for s in slides
    )
    candidates: Counter[str] = Counter()

    # 1. Acronyms & mixed-case tech terms (BMKG, XGBoost, PyTorch, AUC, BPBD)
    for m in re.finditer(r"\b(?:[A-Z]{2,6}|[A-Z][a-z]+[A-Z][A-Za-z0-9]*)\b", corpus):
        term = m.group(0)
        if term.lower() not in _STOPWORDS and len(term) >= 2:
            candidates[term] += 4

    # 2. Hyphenated technical terms (gradient-boosted, land-use, real-time)
    for m in re.finditer(r"\b[A-Za-z]{3,}-[A-Za-z]{2,}\b", corpus):
        term = m.group(0).lower()
        if not all(part in _STOPWORDS for part in term.split("-")):
            candidates[term] += 3

    # 3. Multi-word Proper Nouns mid-sentence (Tanjung Priok, Muara Baru)
    for m in re.finditer(r"(?<=[a-z0-9,;:\s])\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,}){1,2})\b", corpus):
        term = m.group(1).strip()
        parts = term.lower().split()
        if not all(p in _STOPWORDS for p in parts):
            candidates[term] += 3

    # 4. Capitalized proper nouns or longer domain words appearing multiple times
    for m in re.finditer(r"\b[A-Z][a-z]{3,}\b", corpus):
        term = m.group(0)
        if term.lower() not in _STOPWORDS:
            candidates[term] += 1

    # Deduplicate case-insensitively keeping highest-weighted casing
    seen: set[str] = set()
    result: list[str] = []
    for term, _ in candidates.most_common(limit * 3):
        key = term.lower()
        if key in seen or key in _STOPWORDS:
            continue
        seen.add(key)
        result.append(term)
        if len(result) >= limit:
            break
    return result
