"""Pydantic-схемы API ML-модуля (совместимы с Pydantic v1/v2, ResultOut и Дополнением №1)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


ScreeningLevel = Literal["low", "medium", "high", "red_flag"]


class ScreeningExplainRequest(BaseModel):
    level: ScreeningLevel
    total_score: int = Field(ge=0)
    block_scores: dict[str, int] = Field(default_factory=dict)
    red_flag_codes: list[str] = Field(default_factory=list)
    weights_version: str = "draft-v1"
    key_factors: list[str] | None = None


class ScreeningExplainResponse(BaseModel):
    summary_human: str
    what_influenced: list[str]
    questions_for_doctor: list[str]
    next_steps: str
    disclaimer: str
    meta: dict[str, Any]


class DiaryEntrySchema(BaseModel):
    entry_date: str = Field(..., description="Дата записи YYYY-MM-DD")
    pain_vas: int = Field(ge=0, le=10)
    morning_stiffness_min: int = Field(ge=0, le=1440)
    swollen_joints_selfreport: int = Field(default=0, ge=0)
    painful_joints_selfreport: int = Field(default=0, ge=0)
    fatigue_vas: int = Field(default=0, ge=0, le=10)
    flares: bool = False


class DiaryExplainRequest(BaseModel):
    entries: list[DiaryEntrySchema] = Field(default_factory=list)
    medication_adherence_pct: float | None = Field(default=None, ge=0.0, le=100.0)


class DiaryExplainResponse(BaseModel):
    trend_summary: str
    highlights: list[str]
    questions_for_visit: list[str]
    attention_note: str
    disclaimer: str
    meta: dict[str, Any]
