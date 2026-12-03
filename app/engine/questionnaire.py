import json
from functools import lru_cache
from pathlib import Path
from typing import Any

DATA = Path(__file__).resolve().parent.parent / "data"


class Questionnaire:
    def __init__(self, payload: dict[str, Any]):
        self.payload = payload
        self.questions: dict[str, dict] = {}
        self.block_of: dict[str, str] = {}
        self.red_flags: set[str] = set()
        for block in payload["blocks"]:
            for q in block["questions"]:
                self.questions[q["code"]] = q
                self.block_of[q["code"]] = block["code"]
                if q.get("red_flag") or block.get("red_flag"):
                    self.red_flags.add(q["code"])

    @property
    def weights_version(self) -> str:
        return self.payload["weights_version"]

    def score(self, question_code: str, value: str) -> int:
        q = self.questions.get(question_code)
        if not q:
            return 0

        # Вариант 1: Вопрос с фиксированными весами (Да/Нет)
        if "weights" in q and q["weights"]:
            val = q["weights"].get(value, 0)
            return int(val) if val is not None else 0

        # Вариант 2: Вопрос с выбором из списка (options)
        if "options" in q and q["options"]:
            for option in q["options"]:
                if option.get("value") == value:
                    val = option.get("weight", 0)
                    return int(val) if val is not None else 0

        # Если у вопроса нет весов (как у красного флага) — возвращаем 0
        return 0

@lru_cache
def get_questionnaire(name: str = "questionnaire_v1.json") -> Questionnaire:
    with (DATA / name).open(encoding="utf-8") as f:
        return Questionnaire(json.load(f))