import uuid
from typing import Any

from ml.ml.generator import ScreeningInput, generate_explanation
from app.pdf.screening_report import build_screening_pdf

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from app.api.deps import DB
from app.engine.questionnaire import get_questionnaire
from app.engine.scoring import compute
from app.models import ScreeningAnswer, ScreeningResult, ScreeningSession, AccessAudit
from app.schemas import AnswerIn, AnswerOut, ResultOut, SessionStartOut

router = APIRouter(prefix="/screening", tags=["screening"])
q = get_questionnaire()


@router.post("/sessions", response_model=SessionStartOut, status_code=201)
async def start_session(db: DB) -> SessionStartOut:
    s = ScreeningSession(session_token=uuid.uuid4(), user_id=db.info.get('user_id'))
    db.add(s)
    await db.commit()
    await db.refresh(s)
    return SessionStartOut(session_token=s.session_token, id=s.id)


async def _get_session(db: DB, token: uuid.UUID, *, lock: bool = False) -> ScreeningSession:
    query = select(ScreeningSession).where(ScreeningSession.session_token == token)
    if lock:
        query = query.with_for_update()
    s = (await db.execute(query)).scalar_one_or_none()
    if s is None or (s.user_id and s.user_id != db.info.get('user_id')):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "session not found")
    return s


@router.get("/questions")
async def list_questions() -> dict[str, Any]:
    """Отдаём клиенту JSON-контракт целиком."""
    return q.payload


@router.post("/sessions/{token}/answers", response_model=AnswerOut)
async def submit_answer(token: uuid.UUID, payload: AnswerIn, db: DB) -> AnswerOut:
    s = await _get_session(db, token, lock=True)
    question = q.questions.get(payload.question_code)
    if question is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown question_code")

    value = payload.value
    if question["type"] == "boolean" and isinstance(value, bool):
        value = "yes" if value else "no"
    if "options" in question:
        allowed_values = tuple(option["value"] for option in question["options"])
    else:
        allowed_values = ("yes", "no")
    if not isinstance(value, str) or value not in allowed_values:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid answer value")

    existing = (await db.execute(
        select(ScreeningAnswer).where(
            ScreeningAnswer.session_id == s.id,
            ScreeningAnswer.question_code == payload.question_code,
        )
    )).scalar_one_or_none()

    if s.status != "in_progress":
        if s.status == "completed" and existing is not None and existing.value == value:
            result = await _get_result(db, s)
            return AnswerOut(
                question_code=payload.question_code,
                weighted_score=existing.weighted_score,
                is_red_flag_triggered=result.level == "red_flag",
            )
        raise HTTPException(status.HTTP_409_CONFLICT, "session not in progress")

    weight = q.score(payload.question_code, value)
    if existing:
        existing.value = value
        existing.weighted_score = weight
    else:
        db.add(ScreeningAnswer(
            session_id=s.id,
            question_code=payload.question_code,
            value=value,
            weighted_score=weight,  # Теперь здесь 100% будет число
        ))

    # немедленный пересчёт по всем ответам
    answers = (await db.execute(
        select(ScreeningAnswer).where(ScreeningAnswer.session_id == s.id)
    )).scalars().all()
    snapshot = {a.question_code: a.value for a in answers}
    snapshot[payload.question_code] = value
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
    s = await _get_session(db, token, lock=True)
    if s.status == "completed":
        return await _get_result(db, s)
    if s.status != "in_progress":
        raise HTTPException(status.HTTP_409_CONFLICT, "session not in progress")
    answers = (await db.execute(
        select(ScreeningAnswer).where(ScreeningAnswer.session_id == s.id)
    )).scalars().all()
    snapshot = {a.question_code: a.value for a in answers}
    if any(question.get("required") and code not in snapshot for code, question in q.questions.items()):
        raise HTTPException(status.HTTP_409_CONFLICT, "required answers missing")
    result = compute(q, snapshot)
    await _upsert_result(db, s, result)
    await _complete(db, s)
    await db.commit()
    return await _get_result(db, s)


@router.get("/sessions/{token}/result", response_model=ResultOut)
async def get_result(token: uuid.UUID, db: DB) -> ResultOut:
    s = await _get_session(db, token)
    if s.status != "completed":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "result not ready")
    return await _get_result(db, s)


async def _get_result(db: DB, session: ScreeningSession) -> ResultOut:
    res = (await db.execute(
        select(ScreeningResult).where(ScreeningResult.session_id == session.id)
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



@router.get(
    "/sessions/{token}/result.pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def download_result_pdf(token: uuid.UUID, db: DB) -> Response:
    s = await _get_session(db, token)
    if s.status != "completed":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "result not ready")
    res = (await db.execute(
        select(ScreeningResult).where(ScreeningResult.session_id == s.id)
    )).scalar_one_or_none()
    if res is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "result not ready")

    # аудит экспорта медданных (Дополнение №1: action='export')
    db.add(AccessAudit(
        actor_user_id=s.user_id,
        patient_id=s.user_id or s.id,
        action="export",
        object_type="screening_results",
        object_id=str(res.id),
    ))
    await db.commit()

    # Keep exports deterministic and avoid a second disclosure to the external provider.
    ml_out = generate_explanation(ScreeningInput(
        level=res.level,
        total_score=res.total_score,
        block_scores=res.block_scores,
        red_flag_codes=res.red_flag_codes,
        weights_version=res.weights_version,
    ), use_llm_if_configured=False)

    pdf_bytes = build_screening_pdf(
        level=res.level,
        total_score=res.total_score,
        block_scores=res.block_scores,
        red_flag_codes=res.red_flag_codes,
        created_at=(s.completed_at or res.created_at).strftime("%d.%m.%Y %H:%M UTC"),
        summary_human=ml_out.summary_human,
        questions_for_doctor=ml_out.questions_for_doctor,
    )
    filename = "revmaput-result.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )