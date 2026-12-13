"""Rehearsal runs, reports, Markdown export, and talk progress endpoints."""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse

from app.auth import current_user
from coach import store
from coach.report import to_markdown

router = APIRouter(tags=["runs"])


@router.get("/api/runs")
def list_runs(request: Request, talk_id: int | None = None):
    user = current_user(request)
    if not user:
        return {"runs": []}
    return {"runs": store.list_runs(user_id=user["id"], talk_id=talk_id)}


@router.get("/api/runs/{run_id}.md", response_class=PlainTextResponse)
def download_run_markdown(run_id: int, request: Request):
    user = current_user(request)
    uid = user["id"] if user else None
    report = store.get_run(run_id, user_id=uid) or store.load(run_id)
    if not report:
        raise HTTPException(404, "Report not found")
    return PlainTextResponse(
        to_markdown(report),
        headers={"Content-Disposition": f'attachment; filename="voace-run-{run_id}.md"'},
    )


@router.get("/api/runs/{run_id}")
def get_run(run_id: int, request: Request):
    user = current_user(request)
    uid = user["id"] if user else None
    report = store.get_run(run_id, user_id=uid)
    if not report:
        raise HTTPException(404, "Report not found")
    return {"report": report}


@router.delete("/api/runs/{run_id}")
def delete_run(run_id: int, request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Sign in required")
    if not store.delete_run(run_id, user["id"]):
        raise HTTPException(404, "Run not found")
    return {"ok": True}


@router.get("/api/talks/{talk_id}/progress")
def talk_progress(talk_id: int, request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Sign in to view progress")
    progress = store.get_talk_progress(talk_id, user["id"])
    if not progress:
        raise HTTPException(404, "Talk not found")
    return progress
