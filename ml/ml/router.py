"""FastAPI-роутер ML-модуля для подключения в app/main.py бэкенда.

Пример подключения на бэкенде:
    from ml.router import router as ml_router
    app.include_router(ml_router)
"""

from __future__ import annotations

from threading import Lock

from fastapi import APIRouter

from ml.ml.config import MLConfig
from ml.ml.generator import (
    DiaryEntryInput,
    ScreeningInput,
    generate_diary_explanation,
    generate_explanation,
)
from ml.ml.metrics import get_default_tracker
from ml.ml.schemas import (
    DiaryExplainRequest,
    DiaryExplainResponse,
    ScreeningExplainRequest,
    ScreeningExplainResponse,
)

router = APIRouter(prefix="/api/v1/ml", tags=["ml"])
screening_model_lock = Lock()


@router.get("/health")
def ml_health() -> dict[str, object]:
    cfg = MLConfig.from_env()
    return {
        "status": "ok",
        "gigachat_configured": cfg.is_gigachat_configured,
        "model": cfg.gigachat_model if cfg.is_gigachat_configured else "template-v1",
        "scope": cfg.gigachat_scope,
        "freemium_mode": cfg.freemium_mode,
    }


@router.get("/metrics")
def ml_metrics() -> dict[str, object]:
    cfg = MLConfig.from_env()
    tracker = get_default_tracker(
        daily_token_limit=cfg.daily_token_limit,
        daily_cost_limit_rub=cfg.daily_cost_limit_rub,
        freemium_mode=cfg.freemium_mode,
    )
    return tracker.snapshot()


@router.post("/explain", response_model=ScreeningExplainResponse)
def explain_screening(payload: ScreeningExplainRequest) -> ScreeningExplainResponse:
    inp = ScreeningInput(
        level=payload.level,
        total_score=payload.total_score,
        block_scores=payload.block_scores,
        red_flag_codes=payload.red_flag_codes,
        weights_version=payload.weights_version,
    )
    if inp.level == "red_flag" or inp.red_flag_codes or not screening_model_lock.acquire(blocking=False):
        out = generate_explanation(inp, use_llm_if_configured=False)
    else:
        try:
            out = generate_explanation(inp)
        finally:
            screening_model_lock.release()
    return ScreeningExplainResponse(**out.to_dict())


@router.post("/diary-explain", response_model=DiaryExplainResponse)
def explain_diary(payload: DiaryExplainRequest) -> DiaryExplainResponse:
    entries = [
        DiaryEntryInput(
            entry_date=item.entry_date,
            pain_vas=item.pain_vas,
            morning_stiffness_min=item.morning_stiffness_min,
            swollen_joints_selfreport=item.swollen_joints_selfreport,
            painful_joints_selfreport=item.painful_joints_selfreport,
            fatigue_vas=item.fatigue_vas,
            flares=item.flares,
        )
        for item in payload.entries
    ]
    out = generate_diary_explanation(
        entries,
        medication_adherence_pct=payload.medication_adherence_pct,
    )
    return DiaryExplainResponse(**out.to_dict())
