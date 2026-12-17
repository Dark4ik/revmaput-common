from collections.abc import AsyncIterator
from hashlib import sha256

from fastapi import Request, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.models import PortalSession

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
SECURE = settings.site_origin.startswith("https://")
SESSION = "__Host-revma" if SECURE else "revma-local"


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        raw = request.cookies.get(SESSION)
        if raw:
            digest = sha256(raw.encode()).digest()
            uid = await session.scalar(select(PortalSession.user_id).where(
                PortalSession.digest == digest, PortalSession.expires > func.now()))
            if uid:
                session.info.update(user_id=uid, digest=digest)
        if request.method not in ("GET", "HEAD") and (raw or request.url.path.startswith("/account/")):
            if request.headers.get("origin") != settings.site_origin:
                raise HTTPException(403, "invalid origin")
        yield session
