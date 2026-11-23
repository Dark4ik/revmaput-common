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

    def score(self, code: str, value: Any) -> int:
        q = self.questions[code]
        if q["type"] == "boolean":
            return q["weights"].get("yes" if value else "no", 0)
        if q["type"] == "single_choice":
            for opt in q["options"]:
                if opt["value"] == value:
                    return int(opt["weight"])
            raise ValueError(f"invalid option {value!r} for {code}")
        raise ValueError(f"unsupported type {q['type']}")

@lru_cache
def get_questionnaire(name: str = "questionnaire_v1.json") -> Questionnaire:
    with (DATA / name).open(encoding="utf-8") as f:
        return Questionnaire(json.load(f))