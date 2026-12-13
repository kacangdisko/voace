"""Talks, slide deck uploads, and local slide image serving."""
import shutil

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.auth import current_user
from coach import store
from coach.config import PACE_BAND, UPLOADS_DIR
from coach.slides import parse_deck

router = APIRouter(tags=["talks"])


def _require_user(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Sign in to save talks and slides")
    return user


class CreateTalkBody(BaseModel):
    title: str = "Untitled rehearsal"
    lang: str = "en"
    target_duration_s: int = 420
    pace_band: list[int] = list(PACE_BAND)
    script_text: str = ""
    hotwords: list[str] = []
    fillers: list[str] | None = None


class SlidePatch(BaseModel):
    slide_index: int
    planned_duration_s: int | None = None
    speaker_notes: str | None = None


class UpdateTalkBody(BaseModel):
    title: str | None = None
    lang: str | None = None
    target_duration_s: int | None = None
    pace_band: list[int] | None = None
    script_text: str | None = None
    hotwords: list[str] | None = None
    fillers: list[str] | None = None
    slides: list[SlidePatch] | None = None


@router.get("/api/talks")
def list_talks(request: Request):
    user = _require_user(request)
    return {"talks": store.list_talks(user["id"])}


@router.post("/api/talks")
def create_talk(body: CreateTalkBody, request: Request):
    user = _require_user(request)
    talk = store.create_talk(
        user["id"],
        title=body.title,
        lang=body.lang,
        target_duration_s=body.target_duration_s,
        pace_band=body.pace_band,
        script_text=body.script_text,
        hotwords=body.hotwords,
        fillers=body.fillers,
    )
    return {"talk": talk}


@router.get("/api/talks/{talk_id}")
def get_talk(talk_id: int, request: Request):
    user = _require_user(request)
    talk = store.get_talk(talk_id, user["id"])
    if not talk:
        raise HTTPException(404, "Talk not found")
    return {"talk": talk}


@router.patch("/api/talks/{talk_id}")
def patch_talk(talk_id: int, body: UpdateTalkBody, request: Request):
    user = _require_user(request)
    updates = body.model_dump(exclude_none=True)
    talk = store.update_talk(talk_id, user["id"], updates)
    if not talk:
        raise HTTPException(404, "Talk not found")
    return {"talk": talk}


@router.delete("/api/talks/{talk_id}")
def delete_talk(talk_id: int, request: Request):
    user = _require_user(request)
    if not store.delete_talk(talk_id, user["id"]):
        raise HTTPException(404, "Talk not found")
    upload_dir = UPLOADS_DIR / f"talk_{talk_id}"
    if upload_dir.exists():
        shutil.rmtree(upload_dir, ignore_errors=True)
    return {"ok": True}


@router.post("/api/talks/{talk_id}/slides")
async def upload_slides(talk_id: int, request: Request, file: UploadFile = File(...)):
    user = _require_user(request)
    talk = store.get_talk(talk_id, user["id"])
    if not talk:
        raise HTTPException(404, "Talk not found")
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "Uploaded file is empty")
    if len(raw) > 50 * 1024 * 1024:
        raise HTTPException(413, "File exceeds 50 MB limit")

    filename = file.filename or "slides.pdf"
    try:
        slides, extracted_hotwords = parse_deck(
            raw,
            filename,
            talk_id=talk_id,
            target_duration_s=talk["target_duration_s"],
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(400, f"Could not parse slide deck: {exc}")

    # Preserve any manually added hotwords alongside newly extracted ones
    merged_hw = list(dict.fromkeys(extracted_hotwords + talk.get("hotwords", [])))[:20]

    updated = store.replace_talk_slides(
        talk_id,
        user["id"],
        slides,
        deck_filename=filename,
        deck_size_bytes=len(raw),
        hotwords=merged_hw,
    )
    return {"talk": updated}


@router.delete("/api/talks/{talk_id}/slides")
def clear_slides(talk_id: int, request: Request):
    user = _require_user(request)
    updated = store.replace_talk_slides(
        talk_id,
        user["id"],
        [],
        deck_filename=None,
        deck_size_bytes=None,
    )
    if not updated:
        raise HTTPException(404, "Talk not found")
    upload_dir = UPLOADS_DIR / f"talk_{talk_id}"
    if upload_dir.exists():
        shutil.rmtree(upload_dir, ignore_errors=True)
    return {"talk": updated}


@router.get("/api/uploads/{talk_folder}/{filename}")
def serve_upload(talk_folder: str, filename: str):
    base = UPLOADS_DIR.resolve()
    target = (base / talk_folder / filename).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        raise HTTPException(404, "Asset not found")
    return FileResponse(target)
