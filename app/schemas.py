import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SessionStartOut(BaseModel):
    session_token: uuid.UUID
    id: uuid.UUID


class AnswerIn(BaseModel):
    question_code: str = Field(min_length=1, max_length=8)
    value: Any


class AnswerOut(BaseModel):
    question_code: str
    weighted_score: int
    is_red_flag_triggered: bool = False


class ResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    session_id: uuid.UUID
    block_scores: dict[str, int]
    total_score: int
    red_flag_codes: list[str]
    level: Literal["low", "medium", "high", "red_flag"]
    weights_version: str
    created_at: datetime