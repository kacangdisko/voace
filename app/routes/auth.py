"""Local name-only profile routes."""
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app.auth import clear_session_cookie, current_user, set_session_cookie
from coach import store

router = APIRouter(prefix="/api/auth", tags=["auth"])


class CreateProfileBody(BaseModel):
    name: str


class SwitchBody(BaseModel):
    user_id: int


class UpdateMeBody(BaseModel):
    name: str | None = None
    default_fillers: dict[str, list[str]] | None = None
    default_pace_band: list[int] | None = None


@router.get("/users")
def list_profiles():
    """List local profiles stored on this machine."""
    return {
        "users": [
            {"id": u["id"], "name": u["name"], "created_at": u["created_at"]}
            for u in store.list_users()
        ]
    }


@router.get("/me")
def get_me(request: Request):
    return {"user": current_user(request)}


@router.post("/register")
def register(body: CreateProfileBody, response: Response):
    clean = body.name.strip()
    if not clean:
        raise HTTPException(400, "Please enter a name")
    if store.get_user_by_name(clean):
        raise HTTPException(409, f"A profile named {clean} already exists. Pick it from the list instead.")
    user = store.create_user(clean)
    set_session_cookie(response, user["id"])
    return {"user": user}


@router.post("/switch")
def switch_profile(body: SwitchBody, response: Response):
    user = store.get_user(body.user_id)
    if not user:
        raise HTTPException(404, "Profile not found")
    set_session_cookie(response, user["id"])
    return {"user": user}


@router.delete("/users/{user_id}")
def delete_profile(user_id: int, request: Request, response: Response):
    active = current_user(request)
    if not store.delete_user(user_id):
        raise HTTPException(404, "Profile not found")
    if active and active["id"] == user_id:
        clear_session_cookie(response)
    return {"ok": True}


@router.post("/logout")
def logout(response: Response):
    clear_session_cookie(response)
    return {"ok": True}


@router.patch("/me")
def update_me(body: UpdateMeBody, request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Choose a profile first")
    updated = store.update_user(
        user["id"],
        name=body.name,
        default_fillers=body.default_fillers,
        default_pace_band=body.default_pace_band,
    )
    return {"user": updated}
