import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import DB
from app.engine.questionnaire import get_questionnaire
from app.engine.scoring import compute
from app.models import ScreeningAnswer, ScreeningResult, ScreeningSession
from app.schemas import AnswerIn, AnswerOut, ResultOut, SessionStartOut

router = APIRouter(prefix="/screening", tags=["screening"])
q = get_questionnaire()


@router.post("/sessions", response_model=SessionStartOut, status_code=201)
async def start_session(db: DB) -> SessionStartOut:
    s = ScreeningSession(session_token=uuid.uuid4())
    db.add(s)
    await db.commit()
    await db.refresh(s)
    return SessionStartOut(session_token=s.session_token, id=s.id)


async def _get_session(db: DB, token: uuid.UUID) -> ScreeningSession:
    s = (await db.execute(
        select(ScreeningSession).where(ScreeningSession.session_token == token)
    )).scalar_one_or_none()
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "session not found")
    return s


@router.get("/questions")
async def list_questions() -> dict[str, Any]:
    """Отдаём клиенту JSON-контракт целиком."""
    return q.payload


@router.post("/sessions/{token}/answers", response_model=AnswerOut)
async def submit_answer(token: uuid.UUID, payload: AnswerIn, db: DB) -> AnswerOut:
    s = await _get_session(db, token)
    if s.status != "in_progress":
        raise HTTPException(status.HTTP_409_CONFLICT, "session not in progress")

    if payload.question_code not in q.questions:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown question_code")

    try:
        calculated_weight = q.score(payload.question_code, payload.value)
        weight = int(calculated_weight) if calculated_weight is not None else 0
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

        # idempotent upsert по (session_id, question_code)
    existing = (await db.execute(
        select(ScreeningAnswer).where(
            ScreeningAnswer.session_id == s.id,
            ScreeningAnswer.question_code == payload.question_code,
        )
    )).scalar_one_or_none()

    if existing:
        existing.value = payload.value
        existing.weighted_score = weight
    else:
        db.add(ScreeningAnswer(
            session_id=s.id,
            question_code=payload.question_code,
            value=payload.value,
            weighted_score=weight,  # Теперь здесь 100% будет число
        ))

    # немедленный пересчёт по всем ответам
    answers = (await db.execute(
        select(ScreeningAnswer).where(ScreeningAnswer.session_id == s.id)
    )).scalars().all()
    snapshot = {a.question_code: a.value for a in answers}
    snapshot[payload.question_code] = payload.value
    result = compute(q, snapshot)

    await _upsert_result(db, s, result)
    if result.level == "red_flag":
        await _complete(db, s)

    await db.commit()

    # ИСПРАВЛЕНИЕ: Возвращаем флаг фронтенду!
    is_red_flag = result.level == "red_flag"
    return AnswerOut(
        question_code=payload.question_code,
        weighted_score=weight,
        is_red_flag_triggered=is_red_flag
    )


@router.post("/sessions/{token}/complete", response_model=ResultOut)
async def complete_session(token: uuid.UUID, db: DB) -> ResultOut:
    s = await _get_session(db, token)
    answers = (await db.execute(
        select(ScreeningAnswer).where(ScreeningAnswer.session_id == s.id)
    )).scalars().all()
    result = compute(q, {a.question_code: a.value for a in answers})
    await _upsert_result(db, s, result)
    await _complete(db, s)
    await db.commit()
    res = (await db.execute(
        select(ScreeningResult).where(ScreeningResult.session_id == s.id)
    )).scalar_one()
    return ResultOut.model_validate(res)


@router.get("/sessions/{token}/result", response_model=ResultOut)
async def get_result(token: uuid.UUID, db: DB) -> ResultOut:
    s = await _get_session(db, token)
    res = (await db.execute(
        select(ScreeningResult).where(ScreeningResult.session_id == s.id)
    )).scalar_one_or_none()
    if res is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "result not ready")
    return ResultOut.model_validate(res)


async def _upsert_result(db: DB, s: ScreeningSession, r) -> None:
    existing = (await db.execute(
        select(ScreeningResult).where(ScreeningResult.session_id == s.id)
    )).scalar_one_or_none()
    if existing is None:
        db.add(ScreeningResult(
            session_id=s.id,
            block_scores=r.block_scores,
            total_score=r.total_score,
            red_flag_codes=r.red_flag_codes,
            level=r.level,
            weights_version=q.weights_version,
        ))
    else:
        existing.block_scores = r.block_scores
        existing.total_score = r.total_score
        existing.red_flag_codes = r.red_flag_codes
        # red_flag приоритетен: не понижаем уровень
        if existing.level != "red_flag":
            existing.level = r.level


async def _complete(db: DB, s: ScreeningSession) -> None:
    from datetime import datetime, timezone
    s.status = "completed"
    s.completed_at = datetime.now(timezone.utc)
