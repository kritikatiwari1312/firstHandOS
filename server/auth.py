"""Sign-in: Google (allow-listed addresses) or one test account. Off when neither is configured.

Env: GOOGLE_CLIENT_ID, ALLOWED_EMAILS (comma separated), DEMO_USER, DEMO_PASSWORD, SESSION_SECRET,
ACCESS_CODE (header key for server-to-server callers such as the hosted agent).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import limits
from .cases import CASE
from .store import get_store

COOKIE = "fhos_session"
LIFETIME = 12 * 3600
_SECRET = (os.getenv("SESSION_SECRET") or secrets.token_hex(32)).encode()
_failures: list[float] = []

router = APIRouter()


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


def enabled() -> bool:
    return bool(_env("DEMO_PASSWORD") or _env("GOOGLE_CLIENT_ID") or _env("GUEST_ACCESS"))


def _sign(body: str) -> str:
    return hmac.new(_SECRET, body.encode(), hashlib.sha256).hexdigest()


def _same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def session(request: Request) -> dict | None:
    body, _, mac = request.cookies.get(COOKIE, "").partition(".")
    if not body or not _same(mac, _sign(body)):
        return None
    data = json.loads(base64.urlsafe_b64decode(body))
    return data if data["exp"] > time.time() else None


def allowed(request: Request) -> bool:
    path = request.url.path
    if not enabled() or not path.startswith(("/api/", "/media/")) or path.startswith("/api/auth/"):
        return True
    code = _env("ACCESS_CODE")
    if code and _same(request.headers.get("x-access-code", ""), code):
        return True
    return session(request) is not None


def _start(request: Request, user: str, demo: bool, case: str = "") -> JSONResponse:
    body = base64.urlsafe_b64encode(json.dumps({"user": user, "demo": demo, "case": case, "exp": time.time() + LIFETIME}).encode()).decode()
    response = JSONResponse({"ok": True, "user": user, "demo": demo})
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, f"{body}.{_sign(body)}", max_age=LIFETIME, httponly=True, secure=secure, samesite="lax")
    return response


def _refuse(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": "sign_in_failed", "message": message}, status_code=status)


@router.get("/api/auth/me")
def me(request: Request):
    current = session(request) or {}
    return {
        "required": enabled(),
        "user": current.get("user"),
        "demo": current.get("demo", not enabled()),
        "google_client_id": _env("GOOGLE_CLIENT_ID"),
        "guest": bool(_env("GUEST_ACCESS")),
        "uploads": bool(_env("GOOGLE_CLIENT_ID")),
        "password": bool(_env("DEMO_PASSWORD")),
    }


def _fresh(case: str) -> None:
    token = CASE.set(case)
    try:
        get_store().reset()
    finally:
        CASE.reset(token)


@router.post("/api/auth/guest")
def guest(request: Request):
    """One click, no password: a private copy of the recorded case."""
    if not _env("GUEST_ACCESS"):
        return _refuse(403, "Guest runs are off.")
    address = request.headers.get("x-forwarded-for", request.client.host if request.client else "").split(",")[-1].strip()
    if not limits.take(("start", address), limits.STARTS_PER_ADDRESS, 3600):
        return _refuse(429, "Too many new runs from this network. Try again later.")
    case = "g" + secrets.token_hex(8)
    _fresh(case)
    return _start(request, "guest", demo=True, case=case)


@router.post("/api/auth/password")
def password(request: Request, body: dict):
    now = time.time()
    _failures[:] = [t for t in _failures if now - t < 60]
    if len(_failures) >= 10:
        return _refuse(429, "Too many attempts. Wait a minute.")
    user, given = str(body.get("username", "")), str(body.get("password", ""))
    expected = _env("DEMO_PASSWORD")
    ok_user = _same(user, _env("DEMO_USER") or "demo")
    if not expected or not (_same(given, expected) and ok_user):
        _failures.append(now)
        return _refuse(401, "Wrong username or password.")
    get_store().reset()  # the test account always opens a fresh demo run
    return _start(request, user, demo=True)


@router.post("/api/auth/google")
def google_sign_in(request: Request, body: dict):
    client_id = _env("GOOGLE_CLIENT_ID")
    if not client_id:
        return _refuse(400, "Google sign-in is not set up.")
    from google.auth.transport.requests import Request as GoogleRequest
    from google.oauth2 import id_token

    try:
        claims = id_token.verify_oauth2_token(str(body.get("credential", "")), GoogleRequest(), client_id)
    except ValueError:
        return _refuse(401, "Google could not confirm that account.")
    email = str(claims.get("email", "")).lower()
    permitted = {e.strip().lower() for e in _env("ALLOWED_EMAILS").split(",") if e.strip()}
    owner = email in permitted
    if not claims.get("email_verified") or not (owner or _env("OPEN_SIGNIN")):
        return _refuse(403, "This account does not have access.")
    if owner:
        return _start(request, email, demo=False)
    case = "u" + hashlib.sha256(email.encode()).hexdigest()[:16]
    _fresh(case)
    return _start(request, email, demo=True, case=case)


@router.post("/api/auth/logout")
def logout():
    response = JSONResponse({"ok": True})
    response.delete_cookie(COOKIE)
    return response
