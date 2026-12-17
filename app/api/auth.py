"""Authorization code + S256. Only opaque, short-lived cookies leave this server."""
import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import DB
from app.config import settings
from app.db import SECURE, SESSION
from app.models import OAuthFlow, PortalSession, ScreeningSession, User

router = APIRouter(prefix="/account", tags=["account"])
FLOW = "__Host-revma-flow" if SECURE else "revma-flow-local"
COOKIE = dict(httponly=True, secure=SECURE, samesite="lax", path="/")


def digest(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()


def redirect_uri():
    return settings.site_origin + "/auth"


class Start(BaseModel):
    screening: uuid.UUID | None = None


@router.post("/login")
async def login(data: Start, db: DB, response: Response):
    if not settings.yandex_client_id:
        raise HTTPException(503, "login not configured")
    if db.info.get("user_id"):
        raise HTTPException(409, "already signed in")
    sid = None
    if data.screening:
        sid = await db.scalar(select(ScreeningSession.id).where(
            ScreeningSession.session_token == data.screening, ScreeningSession.user_id.is_(None),
            ScreeningSession.status == "completed"))
        if not sid:
            raise HTTPException(409, "screening unavailable")
    verifier = secrets.token_urlsafe(48)
    state = secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(digest(verifier)).decode().rstrip("=")
    await db.execute(delete(OAuthFlow).where(OAuthFlow.expires < func.now()))
    await db.execute(delete(PortalSession).where(PortalSession.expires < func.now()))
    db.add(OAuthFlow(digest=digest(state + ":" + verifier), screening_id=sid,
                     expires=datetime.now(timezone.utc) + timedelta(minutes=10)))
    await db.commit()
    response.set_cookie(FLOW, verifier, max_age=600, **COOKIE)
    return {"url": "https://oauth.yandex.ru/authorize?" + urlencode({
        "response_type": "code", "client_id": settings.yandex_client_id,
        "redirect_uri": redirect_uri(), "scope": "login:info", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
    })}


async def yandex_profile(code: str, verifier: str):
    async with httpx.AsyncClient(timeout=12) as client:
        exchanged = await client.post("https://oauth.yandex.ru/token", data={
            "grant_type": "authorization_code", "code": code,
            "client_id": settings.yandex_client_id, "code_verifier": verifier,
            "redirect_uri": redirect_uri(),
        })
        exchanged.raise_for_status()
        token = exchanged.json()["access_token"]
        info = await client.get("https://login.yandex.ru/info", params={"format": "json"},
                                headers={"Authorization": "OAuth " + token})
        info.raise_for_status()
        profile = info.json()
    uid, login_name = str(profile["id"]), profile["login"]
    if (not uid.isascii() or not uid.isdigit() or len(uid) > 64 or not isinstance(login_name, str)
            or not 1 <= len(login_name) <= 128 or profile.get("client_id", settings.yandex_client_id) != settings.yandex_client_id):
        raise ValueError("invalid Yandex profile")
    return uid, login_name


async def identity(db, uid: str, login_name: str):
    # The legacy password columns are mandatory. Never store an email or a usable password.
    key = hmac.digest(settings.email_hmac_key.encode(), ("yandex:" + uid).encode(), "sha256")
    stmt = insert(User).values(yandex_uid=uid, yandex_login=login_name, email_hash=key,
                               password_hash="!", consent_version="pending", last_login=func.now())
    stmt = stmt.on_conflict_do_update(index_elements=[User.yandex_uid],
                                      set_={"yandex_login": login_name, "last_login": func.now()})
    user = (await db.scalars(stmt.returning(User))).one()
    admin = settings.yandex_admin_login.strip().lower().replace(".", "-")
    if admin and login_name.isascii() and login_name.lower().replace(".", "-") == admin and not user.admin_binding:
        # Bind once. A renamed or recycled login must not transfer privileges.
        await db.execute(select(func.pg_advisory_xact_lock(734980241)))
        if not await db.scalar(select(User.id).where(User.admin_binding == admin)):
            user.role = "admin"
            user.admin_binding = admin
    return user


def redirect(path):
    result = RedirectResponse(path, status_code=303, headers={
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
    })
    result.delete_cookie(FLOW, **COOKIE)
    return result


@router.get("/callback")
async def callback(request: Request, db: DB, state: str = "", code: str = "", error: str = ""):
    verifier = request.cookies.get(FLOW, "")
    if not state or len(state) > 200 or not verifier or db.info.get("user_id"):
        return redirect("/account?auth=expired")
    flow = (await db.scalars(delete(OAuthFlow).where(
        OAuthFlow.digest == digest(state + ":" + verifier),
        OAuthFlow.expires > func.now()).returning(OAuthFlow))).one_or_none()
    await db.commit()
    if not flow:
        return redirect("/account?auth=expired")
    if error or not code or len(code) > 1024:
        return redirect("/account?auth=cancelled")
    try:
        uid, login_name = await yandex_profile(code, verifier)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return redirect("/account?auth=failed")
    user = await identity(db, uid, login_name)
    destination = "/account"
    if flow.screening_id:
        screening = await db.get(ScreeningSession, flow.screening_id, with_for_update=True)
        if screening and screening.status == "completed" and screening.user_id is None:
            screening.user_id = user.id
            destination = "/account?saved=1"
        elif not screening or screening.user_id != user.id:
            destination = "/account?auth=unavailable"
    raw = secrets.token_urlsafe(48)
    age = 60 * settings.access_token_ttl_min
    db.add(PortalSession(digest=digest(raw), user_id=user.id,
                         expires=datetime.now(timezone.utc) + timedelta(seconds=age)))
    await db.commit()
    result = redirect(destination)
    result.set_cookie(SESSION, raw, max_age=age, **COOKIE)
    return result


@router.post("/logout")
async def logout(db: DB, response: Response, request: Request):
    if raw := request.cookies.get(SESSION):
        await db.execute(delete(PortalSession).where(PortalSession.digest == digest(raw)))
    await db.commit()
    response.delete_cookie(SESSION, **COOKIE)
    response.delete_cookie(FLOW, **COOKIE)
    return {"ok": True}
