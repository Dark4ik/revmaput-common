"""Independent reference helpers for checking questionnaire JSON weights.

This is an analyst-side test oracle, not the production backend engine.
It reads a questionnaire JSON file and can be pointed to the backend's
actual file with the QUESTIONNAIRE_JSON environment variable.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Mapping

DEFAULT_JSON_PATH = Path(__file__).with_name("questionnaire_draft_v1.json")


def questionnaire_path() -> Path:
    """Return the configured questionnaire path or the checked-in snapshot."""
    configured = os.environ.get("QUESTIONNAIRE_JSON")
    return Path(configured).expanduser().resolve() if configured else DEFAULT_JSON_PATH


def load_questionnaire(path: str | Path | None = None) -> dict[str, Any]:
    """Load a JSON questionnaire and validate its root type."""
    file_path = Path(path).expanduser().resolve() if path else questionnaire_path()
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Questionnaire JSON not found: {file_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid questionnaire JSON at {file_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Questionnaire JSON root must be an object")
    return data


def get_block(questionnaire: Mapping[str, Any], block_code: str) -> Mapping[str, Any]:
    """Return a block by its contract code (A, B, V, G)."""
    for block in questionnaire.get("blocks", []):
        if block.get("code") == block_code:
            return block
    raise KeyError(f"Block {block_code!r} is not present in the questionnaire")


def calculate_block_score(
    questionnaire: Mapping[str, Any],
    block_code: str,
    answers: Mapping[str, str],
    *,
    require_all: bool = True,
) -> int:
    """Calculate one block using weights stored in the JSON.

    `answers` maps question codes to option values, e.g. {"A1": "yes"}.
    `require_all=False` is intended only for partial table/reference checks.
    """
    block = get_block(questionnaire, block_code)
    questions = block.get("questions", [])
    question_by_code = {q.get("code"): q for q in questions}

    unknown_codes = sorted(set(answers) - set(question_by_code))
    if unknown_codes:
        raise ValueError(
            f"Unknown question code(s) in block {block_code}: {unknown_codes}"
        )

    if require_all:
        missing = [
            q.get("code")
            for q in questions
            if q.get("required", False) and q.get("code") not in answers
        ]
        if missing:
            raise ValueError(
                f"Missing required answer(s) in block {block_code}: {missing}"
            )

    total = 0
    for question_code, selected_value in answers.items():
        question = question_by_code[question_code]
        option = next(
            (
                candidate
                for candidate in question.get("options", [])
                if candidate.get("value") == selected_value
            ),
            None,
        )
        if option is None:
            raise ValueError(
                f"Invalid option {selected_value!r} for question {question_code}"
            )
        weight = option.get("weight")
        if isinstance(weight, bool) or not isinstance(weight, int):
            raise ValueError(
                f"Question {question_code}, option {selected_value!r} "
                "does not have an integer weight"
            )
        if weight < 0:
            raise ValueError(f"Negative weight for {question_code}/{selected_value}")
        total += weight
    return total


def theoretical_max_score(questionnaire: Mapping[str, Any], block_code: str) -> int:
    """Sum each question's highest numeric option weight."""
    block = get_block(questionnaire, block_code)
    total = 0
    for question in block.get("questions", []):
        weights = [option.get("weight") for option in question.get("options", [])]
        valid_weights = [
            weight
            for weight in weights
            if isinstance(weight, int) and not isinstance(weight, bool)
        ]
        if not valid_weights:
            raise ValueError(
                f"Question {question.get('code')} has no numeric option weight"
            )
        total += max(valid_weights)
    return total
