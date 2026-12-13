"""Unit & integration tests for local auth, talks/slides ingestion, teleprompter, scoring, and progress."""
import io

import pymupdf
import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

from app import auth as app_auth
from app import server
from coach import store
from coach.analyzers.scoring import compute_score, compute_slide_breakdown
from coach.analyzers.teleprompter import Teleprompter
from coach.events import Word
from coach.slides import extract_hotwords, libreoffice_binary, parse_deck


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    db = tmp_path / "test.db"
    uploads = tmp_path / "uploads"
    secret = tmp_path / ".secret"
    monkeypatch.setattr(store, "DB_PATH", db)
    monkeypatch.setattr("coach.config.DB_PATH", db)
    monkeypatch.setattr("coach.config.UPLOADS_DIR", uploads)
    monkeypatch.setattr("coach.slides.UPLOADS_DIR", uploads)
    monkeypatch.setattr("app.routes.talks.UPLOADS_DIR", uploads)
    monkeypatch.setattr(app_auth, "AUTH_SECRET_PATH", secret)
    monkeypatch.setattr(app_auth, "_SECRET_CACHE", None)

    # Override store default path cleanly for tests using the module default
    orig_db = store._db
    monkeypatch.setattr(store, "_db", lambda path=db: orig_db(db))
    return tmp_path


def _make_sample_pdf() -> bytes:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "Predicting Flood Risk in Jakarta\nBMKG rainfall and XGBoost model")
    p2 = doc.new_page()
    p2.insert_text((72, 72), "Land Subsidence Results\nTanjung Priok gradient-boosted AUC 0.87")
    data = doc.tobytes()
    doc.close()
    return data


def _make_sample_pptx() -> bytes:
    prs = Presentation()
    layout = prs.slide_layouts[1]
    s1 = prs.slides.add_slide(layout)
    s1.shapes.title.text = "Flood risk in Jakarta"
    s1.placeholders[1].text = "BMKG rainfall records and land-use maps"
    s1.notes_slide.notes_text_frame.text = "Good morning everyone.\nToday we present flood risk modeling."

    s2 = prs.slides.add_slide(layout)
    s2.shapes.title.text = "Gradient-boosted Results"
    s2.placeholders[1].text = "XGBoost achieves 0.87 AUC in Tanjung Priok"
    s2.notes_slide.notes_text_frame.text = "Our XGBoost model warns 48 hours ahead.\nPause on the 0.87 AUC result."

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def test_pdf_and_pptx_slide_parsing(tmp_path):
    pdf_slides, pdf_hw = parse_deck(_make_sample_pdf(), "flood.pdf", talk_id=1, target_duration_s=120, uploads_dir=tmp_path)
    assert len(pdf_slides) == 2
    assert sum(s["planned_duration_s"] for s in pdf_slides) == 120
    assert pdf_slides[0]["image_path"].endswith("slide_01.png")
    assert (tmp_path / "talk_1" / "slide_01.png").is_file()
    assert any(h in ("BMKG", "XGBoost", "AUC", "gradient-boosted") for h in pdf_hw)

    pptx_slides, pptx_hw = parse_deck(_make_sample_pptx(), "flood.pptx", talk_id=2, target_duration_s=180, uploads_dir=tmp_path)
    assert len(pptx_slides) == 2
    assert "Good morning" in pptx_slides[0]["speaker_notes"]
    assert "XGBoost" in pptx_slides[1]["speaker_notes"]
    assert sum(s["planned_duration_s"] for s in pptx_slides) == 180
    assert any(h in ("BMKG", "XGBoost", "AUC", "land-use") for h in pptx_hw)
    assert extract_hotwords(pptx_slides)
    if libreoffice_binary():
        assert pptx_slides[0]["image_path"] == "/api/uploads/talk_2/slide_01.png"
        assert (tmp_path / "talk_2" / "slide_01.png").stat().st_size > 1000
        assert (tmp_path / "talk_2" / "slide_02.png").stat().st_size > 1000


def test_teleprompter_tracks_coverage_and_skips():
    slides = [
        {"slide_index": 1, "speaker_notes": "Every rainy season flooding affects residents.\nCurrent early-warning systems rely on river gauges."},
        {"slide_index": 2, "speaker_notes": "Our approach combines ten years of rainfall records."},
    ]
    tp = Teleprompter("notes", slides=slides)
    assert tp.enabled
    ws = [Word(w, i * 0.3, i * 0.3 + 0.25) for i, w in enumerate("Every rainy season flooding affects residents".split())]
    st = tp.update(ws)
    assert 0 in st["covered_indices"]

    # Jump to slide 2 without covering note 1 -> note 1 marked skipped
    tp.set_slide(2)
    ws2 = ws + [Word(w, 5 + i * 0.3, 5 + i * 0.3 + 0.25) for i, w in enumerate("Our approach combines ten years of rainfall records".split())]
    tp.update(ws2)
    fin = tp.finish()
    assert fin["coverage_pct"] == 67
    assert len(fin["skipped_items"]) == 1
    assert "river gauges" in fin["skipped_items"][0]["text"]


def test_slide_breakdown_and_scoring():
    slides = [
        {"slide_index": 1, "title": "Title", "planned_duration_s": 20, "image_path": None},
        {"slide_index": 2, "title": "Results", "planned_duration_s": 70, "image_path": None},
    ]
    events = [{"slide_index": 1, "t": 0.0}, {"slide_index": 2, "t": 20.0}]
    words = [
        {"text": "hello", "start": 1.0, "end": 1.3, "filler": False},
        {"text": "results", "start": 22.0, "end": 22.4, "filler": False},
    ]
    rows, insights, summary = compute_slide_breakdown(slides, events, words, [], duration=38.0, pace_band=(130, 160), skipped_items=[])
    assert rows[0]["timing_tier"] == "on_plan"
    assert rows[1]["status_label"] == "Rushed"
    assert summary["way_off"] == 1
    assert insights and "rushed" in insights[0]["title"].lower()

    score, verdict, note = compute_score(145, (130, 160), 1.5, freezes=0, hesitations=1, duration=410, target_duration_s=420, slide_summary={"on_plan": 8, "total": 10}, coverage_pct=90)
    assert 80 <= score <= 100
    assert verdict in ("Excellent run", "Strong run")
    assert note


def test_auth_talks_slides_and_progress_api(isolated_env):
    # Skip model loading in TestClient by not invoking lifespan
    client = TestClient(server.app)

    # Health & defaults
    r = client.get("/api/defaults")
    assert r.status_code == 200
    assert "en" in r.json()["fillers"]

    # Register local profile (name only)
    r = client.post("/api/auth/register", json={"name": "Jack"})
    assert r.status_code == 200
    user = r.json()["user"]
    assert user["name"] == "Jack"

    # Duplicate name returns 409; 1-click switch works
    assert client.post("/api/auth/register", json={"name": "jack"}).status_code == 409
    assert client.post("/api/auth/switch", json={"user_id": user["id"]}).status_code == 200

    # Me check
    assert client.get("/api/auth/me").json()["user"]["id"] == user["id"]

    # Create talk + upload PPTX (must NOT overwrite talk title with filename)
    r = client.post("/api/talks", json={"title": "My presentation", "target_duration_s": 420})
    assert r.status_code == 200
    talk_id = r.json()["talk"]["id"]

    r = client.post(
        f"/api/talks/{talk_id}/slides",
        files={"file": ("Thesis_defence.pptx", _make_sample_pptx(), "application/vnd.openxmlformats-officedocument.presentationml.presentation")},
    )
    assert r.status_code == 200
    talk = r.json()["talk"]
    assert len(talk["slides"]) == 2
    assert talk["deck_filename"] == "Thesis_defence.pptx"
    assert talk["title"] == "My presentation"

    # Rename talk explicitly
    r = client.patch(f"/api/talks/{talk_id}", json={"title": "Thesis defence"})
    assert r.status_code == 200
    assert r.json()["talk"]["title"] == "Thesis defence"

    # Save two synthetic runs and verify Progress API
    for idx, (score, fillers_n, wpm) in enumerate([(62, 20, 172), (84, 11, 146)], start=1):
        rep = {
            "created_at": f"2026-11-2{idx}T19:00:00",
            "talk_title": "Thesis defence",
            "lang": "en",
            "feedback_level": "full",
            "teleprompter_mode": "notes",
            "engine_label": "Nemotron EN on CPU",
            "target_duration_s": 420,
            "duration": 405.0,
            "word_count": 900,
            "avg_wpm": wpm,
            "avg_sps": 4.2,
            "pace_band": [130, 160],
            "pace_timeline": [],
            "score": score,
            "verdict": "Strong run",
            "verdict_note": "On time overall.",
            "fillers": {"total": fillers_n, "per_min": 2.0, "by_word": {"um": fillers_n}},
            "pauses": {"counts": {"good": 10, "long": 1, "freeze": 1}, "items": []},
            "hesitations": 2,
            "teleprompter": {"enabled": True, "coverage_pct": 80 + idx * 5},
            "rtf": 0.14,
            "transcript": [],
        }
        store.save_run(rep, talk_id=talk_id, user_id=user["id"])

    prog = client.get(f"/api/talks/{talk_id}/progress")
    assert prog.status_code == 200
    data = prog.json()
    assert data["run_count"] == 2
    assert data["deltas"]["score"]["diff"] == 22
    assert data["deltas"]["fillers"]["from"] == 20
    assert data["deltas"]["fillers"]["to"] == 11
    assert len(data["trend"]) == 2

    # Download Markdown for latest run
    latest_id = data["runs"][0]["id"]
    md = client.get(f"/api/runs/{latest_id}.md")
    assert md.status_code == 200
    assert "Thesis defence" in md.text

    # Delete talk cascades to runs & slides
    del_res = client.delete(f"/api/talks/{talk_id}")
    assert del_res.status_code == 200
    assert client.get(f"/api/talks/{talk_id}").status_code == 404
    assert client.get(f"/api/talks/{talk_id}/progress").status_code == 404


def test_websocket_rehearse_flow_and_frontend_routes(isolated_env, monkeypatch):
    import numpy as np
    from coach.events import Transcript

    class FakeStream:
        def __init__(self):
            self.n = 0

        def accept(self, samples):
            self.n += 1
            if self.n == 1:
                return [Transcript("partial", [Word("Good", 0.1, 0.3, 0.95)], 1.0)]
            if self.n == 2:
                return [Transcript("final", [Word("Good", 0.1, 0.3, 0.95), Word("um", 0.4, 0.6, 0.50), Word("BMKG", 0.7, 1.0, 0.92)], 1.5)]
            return []

        def finish(self):
            return []

    class FakeEngine:
        def stream(self):
            return FakeStream()

    monkeypatch.setattr(server, "engine", FakeEngine())
    client = TestClient(server.app)

    # Register & create talk with slides
    reg = client.post("/api/auth/register", json={"name": "Tester"})
    assert reg.status_code == 200
    t_res = client.post("/api/talks", json={"title": "Demo talk", "target_duration_s": 120, "hotwords": ["BMKG"]})
    talk_id = t_res.json()["talk"]["id"]
    client.post(
        f"/api/talks/{talk_id}/slides",
        files={"file": ("demo.pptx", _make_sample_pptx(), "application/vnd.openxmlformats-officedocument.presentationml.presentation")},
    )

    chunk = (np.zeros(1600, dtype=np.int16)).tobytes()
    with client.websocket_connect("/ws") as ws:
        ws.send_json({
            "type": "start",
            "talk_id": talk_id,
            "lang": "en",
            "teleprompter_mode": "notes",
            "feedback_level": "full",
        })
        ready = ws.receive_json()
        assert ready["type"] == "ready"
        assert ready["run_number"] == 1

        ws.send_bytes(chunk)
        msgs1 = []
        for _ in range(5):
            m = ws.receive_json()
            msgs1.append(m)
            if m["type"] == "metrics":
                break
        assert any(m["type"] == "transcript" and m["kind"] == "partial" for m in msgs1)

        ws.send_json({"type": "pause"})
        paused = ws.receive_json()
        assert paused["type"] == "paused" and paused["paused"] is True

        ws.send_json({"type": "resume"})
        resumed = ws.receive_json()
        assert resumed["type"] == "paused" and resumed["paused"] is False

        ws.send_json({"type": "slide_change", "slide_index": 2})
        slide_ev = ws.receive_json()
        assert slide_ev["type"] == "slide" and slide_ev["slide_index"] == 2
        # consume teleprompter state event after slide change
        tp_ev = ws.receive_json()
        assert tp_ev["type"] == "teleprompter"

        ws.send_bytes(chunk)
        # Drain transcript + teleprompter + metrics until we get metrics
        got_final = False
        for _ in range(5):
            m = ws.receive_json()
            if m["type"] == "transcript" and m["kind"] == "final":
                got_final = True
                assert any(w["hotword"] and w["text"] == "BMKG" for w in m["words"])
                assert any(w["unclear"] and w["text"] == "um" for w in m["words"])
            if m["type"] == "metrics":
                break
        assert got_final

        ws.send_json({"type": "stop"})
        report = None
        for _ in range(5):
            m = ws.receive_json()
            if m["type"] == "report":
                report = m
                break
        assert report is not None
        assert report["saved"] is True
        assert report["score"] >= 0
        assert len(report["slides_breakdown"]) == 2
        run_id = report["id"]

    # Confirm saved report loads via REST
    fetched = client.get(f"/api/runs/{run_id}")
    assert fetched.status_code == 200
    assert fetched.json()["report"]["talk_title"] == "Demo talk"

    # Confirm bundled static frontend routes serve cleanly if web/out is built
    if (server.WEB_OUT / "index.html").is_file():
        for route in ("/", "/setup", "/rehearse", "/report", "/progress", "/login", "/worklet.js", "/logo.svg"):
            res = client.get(route)
            assert res.status_code == 200, f"Route {route} returned {res.status_code}"

