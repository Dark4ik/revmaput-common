"""Pydantic-схемы API ML-модуля (совместимы с Pydantic v1/v2, ResultOut и Дополнением №1)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, NonNegativeInt


ScreeningLevel = Literal["low", "medium", "high", "red_flag"]
ScoringBlock = Literal["A", "B", "G", "А", "Б", "Г"]
RedFlagCode = Literal["В1", "В2", "В3", "В4"]


class ScreeningExplainRequest(BaseModel):
    level: ScreeningLevel
    total_score: NonNegativeInt
    block_scores: dict[ScoringBlock, NonNegativeInt] = Field(default_factory=dict)
    red_flag_codes: list[RedFlagCode] = Field(default_factory=list, max_length=4)
    weights_version: str = Field(default="draft-v1", pattern=r"^[a-zA-Z0-9._-]{1,48}$")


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
