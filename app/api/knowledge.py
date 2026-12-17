from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import DB
from app.models import KnowledgeArticle

router = APIRouter(tags=["knowledge"])

# Контент страницы «К какому врачу и с чем идти».
# В MVP — константа; при желании выносится в таблицу static_pages.
DOCTOR_PAGE = {
    "slug": "k-kakomu-vrachu",
    "title": "К какому врачу и с чем идти",
    "body": (
        "Если по результатам скрининга выявлена настороженность, начните с "
        "терапевта: он оценит общую картину и при необходимости направит к "
        "ревматологу. К ревматологу стоит идти при сохраняющейся боли и "
        "припухлости в суставах, утренней скованности, системных проявлениях.\n\n"
        "Возьмите на приём: распечатку результата скрининга, список принимаемых "
        "препаратов, ранее выполненные анализы (СРБ, СОЭ, РФ, АЦЦП, АНА), "
        "выписки из стационара, если они есть.\n\n"
        "При красном флаге (срочный симптом) не откладывайте визит: обратитесь "
        "к врачу в течение 24–48 часов."
    ),
    "updated_at": "2026-01-01",
}


class ArticleListItem(BaseModel):
    slug: str
    title: str
    disease_tag: str
    published_at: datetime | None = None


class ArticleOut(BaseModel):
    slug: str
    title: str
    disease_tag: str
    body: str
    reviewer_id: str | None = None
    version: int
    published_at: datetime | None = None
    updated_at: datetime


@router.get("/articles", response_model=list[ArticleListItem])
async def list_articles(db: DB, disease_tag: str | None = None) -> list[ArticleListItem]:
    """Список опубликованных статей. Фильтр по disease_tag: RA, GOUT, SLE, SPA."""
    stmt = select(KnowledgeArticle).where(KnowledgeArticle.status == "published")
    if disease_tag:
        stmt = stmt.where(KnowledgeArticle.disease_tag == disease_tag.upper())
    stmt = stmt.order_by(KnowledgeArticle.published_at.desc().nullslast())
    rows = (await db.execute(stmt)).scalars().all()
    return [
        ArticleListItem(
            slug=r.slug, title=r.title, disease_tag=r.disease_tag,
            published_at=r.published_at,
        )
        for r in rows
    ]


@router.get("/articles/{slug}", response_model=ArticleOut)
async def get_article(slug: str, db: DB) -> ArticleOut:
    """Статья целиком. Только со статусом published — черновики не отдаём."""
    row = (await db.execute(
        select(KnowledgeArticle).where(
            KnowledgeArticle.slug == slug,
            KnowledgeArticle.status == "published",
        )
    )).scalar_one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "article not found")
    return ArticleOut(
        slug=row.slug, title=row.title, disease_tag=row.disease_tag,
        body=row.body,
        reviewer_id=str(row.reviewer_id) if row.reviewer_id else None,
        version=row.version,
        published_at=row.published_at,
        updated_at=row.updated_at,
    )


@router.get("/pages/k-kakomu-vrachu")
async def get_doctor_page() -> dict:
    """Страница «К какому врачу и с чем идти» — обязательная часть MVP."""
    return DOCTOR_PAGE