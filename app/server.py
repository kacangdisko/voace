import asyncio
import json
import os
import threading
import time
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse

from app.auth import COOKIE_NAME, verify_cookie
from app.routes import auth as auth_routes
from app.routes import runs as runs_routes
from app.routes import talks as talks_routes
from coach import store
from coach.analyzers.fillers import DEFAULT_FILLERS
from coach.config import ASR_MODEL_DIR, PACE_BAND, PROVIDER, ROOT, WHISPER_MODEL_DIR
from coach.engines.nemotron import NemotronEngine
from coach.report import to_markdown
from coach.session import Session
from coach.slides import libreoffice_binary
from coach.vad import VAD

engine: NemotronEngine | None = None
_whisper = None  # Bahasa mode engine, loaded on the first Bahasa session
_whisper_lock = threading.Lock()
_beam = None     # English with hotwords: beam search, loaded on the first session that has hotwords
_beam_lock = threading.Lock()


def beam_engine() -> NemotronEngine:
    """Hotwords need beam search; without hotwords greedy search is more accurate (E5: WER 8.2% vs 8.6%)."""
    global _beam
    with _beam_lock:
        if _beam is None:
            _beam = NemotronEngine(ASR_MODEL_DIR, decoding="modified_beam_search")
        return _beam


def bahasa_available() -> bool:
    return (WHISPER_MODEL_DIR / "model.bin").is_file()


def whisper_engine():
    global _whisper
    with _whisper_lock:
        if _whisper is None:
            from coach.engines.whisper import FILLER_PROMPT, WhisperEngine  # needs faster-whisper; English mode does not
            _whisper = WhisperEngine(WHISPER_MODEL_DIR, prompt=FILLER_PROMPT)  # without it Whisper drops "eh"/"emm" (E5)
        return _whisper

WEB_OUT = ROOT / "web" / "out"
LEGACY_STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    global engine
    engine = NemotronEngine(ASR_MODEL_DIR)  # load once, ~1-2 s
    if url := os.getenv("VOACE_OPEN_BROWSER"):  # set by the start launchers: open the page once it can load
        webbrowser.open(url)
    yield


app = FastAPI(title="Voace Presentation Coach", lifespan=lifespan)

app.include_router(auth_routes.router)
app.include_router(talks_routes.router)
app.include_router(runs_routes.router)


@app.get("/api/health")
def health():
    provider_label = "CoreML" if PROVIDER == "coreml" else "CPU (Balanced)"
    return {
        "status": "ready" if engine is not None else "loading",
        "engine": f"Nemotron Streaming EN (int8, {provider_label})",
        "engine_short": "Nemotron EN on CPU" if PROVIDER == "cpu" else f"Nemotron EN ({PROVIDER})",
        "languages": ["en", "id"] if bahasa_available() else ["en"],
        "libreoffice_available": libreoffice_binary() is not None,
    }


@app.get("/api/defaults")
def defaults():
    return {"fillers": DEFAULT_FILLERS, "pace_band": list(PACE_BAND)}


@app.get("/api/sessions/{session_id}.md", response_class=PlainTextResponse)
def report_markdown(session_id: int):
    report = store.get_run(session_id) or store.load(session_id)
    if report is None:
        raise HTTPException(404)
    return PlainTextResponse(
        to_markdown(report),
        headers={"Content-Disposition": f'attachment; filename="rehearsal-{session_id}.md"'},
    )


@app.websocket("/ws")
async def rehearse(ws: WebSocket):
    """Protocol:
    Client -> Server:
      1. JSON {"type":"start", lang, fillers, talk_id?, hotwords?, pace_band?, target_duration_s?, teleprompter_mode?, feedback_level?, script_text?}
      2. Binary int16 16 kHz mono PCM chunks
      3. Optional JSON {"type":"slide_change","slide_index":N} | {"type":"pause"} | {"type":"resume"}
      4. JSON {"type":"stop"}
    Server -> Client:
      JSON events: ready, transcript, metrics, teleprompter, slide, paused, nudge, report.
    """
    await ws.accept()
    if engine is None:
        await ws.send_json({"type": "error", "message": "ASR engine is still loading"})
        await ws.close()
        return

    user_id = verify_cookie(ws.cookies.get(COOKIE_NAME))
    try:
        start = await ws.receive_json()
    except WebSocketDisconnect:
        return

    talk = None
    talk_id = start.get("talk_id")
    if talk_id is not None and user_id is not None:
        talk = store.get_talk(int(talk_id), user_id)

    lang = start.get("lang") or (talk["lang"] if talk else "en")
    if lang != "en" and not bahasa_available():
        await ws.send_json({"type": "error", "message": f"Bahasa mode needs a Whisper model in {WHISPER_MODEL_DIR}"})
        await ws.close()
        return

    fillers = start.get("fillers") or (talk["fillers"] if talk and talk.get("fillers") else None)
    hotwords = start.get("hotwords") if start.get("hotwords") is not None else (talk["hotwords"] if talk else [])
    pace_band = start.get("pace_band") or (talk["pace_band"] if talk else list(PACE_BAND))
    target_duration_s = int(start.get("target_duration_s") or (talk["target_duration_s"] if talk else 420))
    slides = talk["slides"] if talk else (start.get("slides") or [])
    script_text = start.get("script_text") if start.get("script_text") is not None else (talk["script_text"] if talk else "")
    teleprompter_mode = start.get("teleprompter_mode", "off")
    feedback_level = start.get("feedback_level", "full")
    talk_title = start.get("talk_title") or (talk["title"] if talk else "Rehearsal")
    run_number = store.next_run_number(talk["id"] if talk else None, user_id)
    if lang == "en":
        engine_label = "Nemotron EN on CPU" if PROVIDER == "cpu" else f"Nemotron EN ({PROVIDER})"
        if hotwords:
            stream = (await asyncio.to_thread(beam_engine)).stream(hotwords)  # first time: a few seconds
            engine_label += " + hotwords"
        else:
            stream = engine.stream()
    else:
        lang = "id"
        whisper = await asyncio.to_thread(whisper_engine)  # first Bahasa session: a few seconds to load
        stream = whisper.stream(hotwords)                   # hotwords also bias Whisper's recognition
        engine_label = f"Whisper {whisper.name.removeprefix('faster-whisper-')} (Bahasa) on CPU"

    session = Session(
        stream,
        VAD(),
        lang,
        fillers,
        pace_band=pace_band,
        target_duration_s=target_duration_s,
        hotwords=hotwords,
        slides=slides,
        script_text=script_text,
        teleprompter_mode=teleprompter_mode,
        feedback_level=feedback_level,
        talk_title=talk_title,
        run_number=run_number,
        engine_label=engine_label,
    )

    await ws.send_json({
        "type": "ready",
        "run_number": run_number,
        "talk_title": talk_title,
        "hotwords_active": len(session.hotwords),
        "engine": engine_label,
        "pace_band": list(session.pace_band),
        "teleprompter_lines": [
            {"index": ln.index, "slide_index": ln.slide_index, "text": ln.text}
            for ln in session.teleprompter.lines
        ],
    })

    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                return
            if msg.get("bytes") is not None:
                arrived = time.time()
                samples = np.frombuffer(msg["bytes"], dtype="<i2").astype(np.float32) / 32768
                out = await asyncio.to_thread(session.feed, samples, arrived)
            else:
                text_payload = msg.get("text")
                if not text_payload:
                    continue
                data = json.loads(text_payload)
                kind = data.get("type")
                if kind == "slide_change":
                    out = session.set_slide(int(data.get("slide_index", 1)))
                elif kind == "pause":
                    out = [session.set_paused(True)]
                elif kind == "resume":
                    out = [session.set_paused(False)]
                elif kind == "stop":
                    out = await asyncio.to_thread(session.finish)
                    report_msg = out[-1]
                    if user_id is not None:
                        rid = store.save_run(report_msg, talk_id=talk["id"] if talk else None, user_id=user_id)
                        report_msg["id"] = rid
                        report_msg["saved"] = True
                    else:
                        rid = store.save(report_msg)
                        report_msg["id"] = rid
                        report_msg["saved"] = False
                else:
                    out = []

            for m in out:
                await ws.send_json(m)
            if out and out[-1].get("type") == "report":
                await ws.close()
                return
    except WebSocketDisconnect:
        pass


# Serve Next.js static export (web/out) when built, otherwise fallback to legacy app/static.
@app.get("/{full_path:path}")
def serve_frontend(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(404)
    static_root = WEB_OUT if (WEB_OUT / "index.html").is_file() else LEGACY_STATIC
    base = static_root.resolve()

    clean = full_path.strip("/")
    candidates = (
        [base / "index.html"]
        if not clean
        else [
            base / clean,
            base / f"{clean}.html",
            base / clean / "index.html",
            base / "index.html",
        ]
    )
    for cand in candidates:
        resolved = cand.resolve()
        if resolved.is_relative_to(base) and resolved.is_file():
            return FileResponse(resolved)
    raise HTTPException(404)
