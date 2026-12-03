from dataclasses import dataclass, field
from typing import Any

from app.engine.questionnaire import Questionnaire


@dataclass
class ScoreResult:
    block_scores: dict[str, int] = field(default_factory=dict)
    total_score: int = 0
    red_flag_codes: list[str] = field(default_factory=list)
    level: str = "low"


def compute(q: Questionnaire, answers: dict[str, Any]) -> ScoreResult:
    """answers: {question_code: value}"""
    result = ScoreResult()
    scored_blocks = q.payload["scoring"]["sum_blocks"]

    for code, value in answers.items():
        weight = q.score(code, value)

        # ИСПРАВЛЕНИЕ: проверяем строку "yes" или булево True
        if code in q.red_flags and (value == "yes" or value is True):
            result.red_flag_codes.append(code)
            result.level = "red_flag"
            return result

        block = q.block_of[code]
        if block in scored_blocks:
            result.block_scores[block] = result.block_scores.get(block, 0) + weight

    result.total_score = sum(result.block_scores.values())
    result.level = _level(q, result.total_score)
    return result


def _level(q: Questionnaire, total: int) -> str:
    th = q.payload["scoring"]["thresholds"]
    for name in ("low", "medium", "high"):
        lo, hi = th[name]
        if total >= lo and (hi is None or total <= hi):
            return name
    return "high"

