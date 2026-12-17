import hmac
import os
from datetime import date, datetime, timedelta, timezone

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import DB
from app.config import settings
from app.models import ScreeningResult, ScreeningSession, SymptomEntry, User

router = APIRouter(prefix="/account", tags=["account"])
notes_cipher = AESGCM(hmac.digest(settings.secret_key.encode(), b"revmaput:notes:v1", "sha256"))


def require_user(db):
    uid = db.info.get("user_id")
    if not uid:
        raise HTTPException(401, "sign in required")
    return uid


@router.get("/me")
async def me(db: DB):
    uid = db.info.get("user_id")
    if not uid:
        return {"user": None}
    user = await db.get(User, uid)
    return {"user": {"id": user.id, "login": user.yandex_login,
                     "admin": user.role == "admin", "since": user.created_at}}


@router.get("/results")
async def results(db: DB):
    uid = require_user(db)
    rows = (await db.execute(select(ScreeningSession, ScreeningResult)
            .join(ScreeningResult, ScreeningResult.session_id == ScreeningSession.id)
            .where(ScreeningSession.user_id == uid, ScreeningSession.status == "completed")
            .order_by(ScreeningSession.completed_at.desc()))).all()
    return [{"token": s.session_token, "date": s.completed_at, "level": r.level,
             "total_score": r.total_score, "block_scores": r.block_scores,
             "red_flag_codes": r.red_flag_codes, "weights_version": r.weights_version}
            for s, r in rows]


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: date
    pain: int | None = Field(default=None, ge=0, le=10)
    fatigue: int | None = Field(default=None, ge=0, le=10)
    stiffness: int | None = Field(default=None, ge=0, le=1440)
    swollen: int | None = Field(default=None, ge=0, le=32767)
    painful: int | None = Field(default=None, ge=0, le=32767)
    flare: bool = False
    notes: str = Field(default="", max_length=2000)


def read_entry(row):
    notes = ""
    if row.notes_enc:
        aad = f"{row.user_id}:{row.entry_date}".encode()
        notes = notes_cipher.decrypt(row.notes_enc[:12], row.notes_enc[12:], aad).decode()
    return Entry(date=row.entry_date, pain=row.pain_vas, fatigue=row.fatigue_vas,
                 stiffness=row.morning_stiffness_min, swollen=row.swollen_joints_selfreport,
                 painful=row.painful_joints_selfreport, flare=row.flares, notes=notes)


@router.get("/diary")
async def diary(db: DB):
    uid = require_user(db)
    entries = await db.scalars(select(SymptomEntry).where(SymptomEntry.user_id == uid)
                               .order_by(SymptomEntry.entry_date.desc()))
    return [read_entry(e) for e in entries]


@router.put("/diary")
async def save_diary(entry: Entry, db: DB, request: Request):
    uid = require_user(db)
    if request.headers.get("x-portal-user") != str(uid):
        raise HTTPException(409, "account changed")
    if entry.date > datetime.now(timezone(timedelta(hours=3))).date():
        raise HTTPException(422, "future date")
    if not entry.flare and not entry.notes.strip() and all(v is None for v in (
            entry.pain, entry.stiffness, entry.fatigue, entry.swollen, entry.painful)):
        raise HTTPException(422, "empty entry")
    encrypted = None
    if entry.notes:
        nonce = os.urandom(12)
        encrypted = nonce + notes_cipher.encrypt(nonce, entry.notes.encode(), f"{uid}:{entry.date}".encode())
    fields = dict(pain_vas=entry.pain, fatigue_vas=entry.fatigue, morning_stiffness_min=entry.stiffness,
                  swollen_joints_selfreport=entry.swollen, painful_joints_selfreport=entry.painful,
                  flares=entry.flare, notes_enc=encrypted)
    stmt = insert(SymptomEntry).values(user_id=uid, entry_date=entry.date, **fields)
    await db.execute(stmt.on_conflict_do_update(constraint="uq_symptom_user_date", set_=fields))
    await db.commit()
    return entry


@router.get("/admin")
async def admin(db: DB, page: int = Query(1, ge=1, le=1000000)):
    user = await db.get(User, require_user(db))
    if user.role != "admin":
        raise HTTPException(403, "administrator required")
    total = await db.scalar(select(func.count(User.id)))
    screens = await db.scalar(select(func.count(ScreeningSession.id)).where(
        ScreeningSession.status == "completed", ScreeningSession.user_id.is_not(None)))
    entries = await db.scalar(select(func.count(SymptomEntry.id)))
    active = await db.scalar(select(func.count(User.id)).where(
        User.last_login >= datetime.now(timezone.utc) - timedelta(days=7)))
    users = await db.execute(select(User.yandex_login, User.role, User.created_at, User.last_login)
                             .order_by(User.created_at.desc(), User.id).offset(25 * (page-1)).limit(25))
    return {"total": total, "active": active, "screens": screens, "entries": entries,
            "users": [{"login": name or "—", "admin": role == "admin", "created": created, "last": last}
                      for name, role, created, last in users]}
