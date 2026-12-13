"""Local profile session helpers using HMAC-signed HTTP-only cookies."""
import hashlib
import hmac
import secrets
from pathlib import Path

from fastapi import Request, Response

from coach import store
from coach.config import AUTH_SECRET_PATH

COOKIE_NAME = "voace_session"
_SECRET_CACHE: bytes | None = None


def _secret(path: Path = AUTH_SECRET_PATH) -> bytes:
    global _SECRET_CACHE
    if _SECRET_CACHE is not None:
        return _SECRET_CACHE
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raw = path.read_bytes().strip()
        if len(raw) >= 32:
            _SECRET_CACHE = raw
            return raw
    key = secrets.token_hex(32).encode("ascii")
    path.write_bytes(key)
    _SECRET_CACHE = key
    return key


def sign_user_id(user_id: int) -> str:
    payload = str(user_id).encode("ascii")
    sig = hmac.new(_secret(), payload, hashlib.sha256).hexdigest()
    return f"{user_id}.{sig}"


def verify_cookie(token: str | None) -> int | None:
    if not token or "." not in token:
        return None
    uid_str, sig = token.rsplit(".", 1)
    if not uid_str.isdigit():
        return None
    expected = hmac.new(_secret(), uid_str.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    return int(uid_str)


def set_session_cookie(response: Response, user_id: int) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=sign_user_id(user_id),
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 30,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, path="/")


def current_user(request: Request) -> dict | None:
    uid = verify_cookie(request.cookies.get(COOKIE_NAME))
    return store.get_user(uid) if uid is not None else None
