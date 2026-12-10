"""Sprint 3 tests for the backend scoring result contract.

These tests execute the production scoring function against the backend's
actual questionnaire JSON and assert exact block_scores and total_score.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from app.engine.questionnaire import Questionnaire
from app.engine.scoring import compute

REPO_ROOT = Path(__file__).resolve().parents[2]
QUESTIONNAIRE_PATH = REPO_ROOT / "app" / "data" / "questionnaire_v1.json"
RECOMMENDATIONS_QUESTIONNAIRE_PATH = REPO_ROOT / "app" / "data" / "questionnaire_v2.json"
RECOMMENDATIONS_PATH = Path(__file__).resolve().parents[1] / "sprint-3" / "result-recommendations.json"


def load_backend_questionnaire() -> Questionnaire:
    payload = json.loads(QUESTIONNAIRE_PATH.read_text(encoding="utf-8"))
    return Questionnaire(payload)


def baseline_answers() -> dict[str, str]:
    """Complete all scored blocks with minimum valid values; A2 has min 1."""
    return {
        # Block A
        "A1": "no",
        "A2": "large",  # A2 has no zero-weight option; minimum is 1.
        "A3": "no",
        "A4": "no",
        "A5": "no",
        "A6": "lt30",
        "A7": "no",
        "A8": "no",
        # Block Б
        "Б1": "no",
        "Б2": "no",
        "Б3": "no",
        "Б4": "no",
        "Б5": "no",
        "Б6": "no",
        "Б7": "no",
        # Block Г
        "Г1": "no",
        "Г2": "no",
        "Г3": "other",
    }


class ScreeningResultScoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.questionnaire = load_backend_questionnaire()

    def test_low_result_has_exact_block_scores_and_total(self) -> None:
        result = compute(self.questionnaire, baseline_answers())
        self.assertEqual(result.block_scores, {"A": 1, "B": 0, "G": 0})
        self.assertEqual(result.total_score, 1)
        self.assertEqual(result.level, "low")

    def test_medium_result_has_exact_block_scores_and_total(self) -> None:
        answers = baseline_answers()
        answers.update({
            "A1": "yes",  # +1
            "A5": "yes",  # +1
            "Б5": "yes",  # +1
            "Г3": "30-60",  # +1
        })
        result = compute(self.questionnaire, answers)
        self.assertEqual(result.block_scores, {"A": 3, "B": 1, "G": 1})
        self.assertEqual(result.total_score, 5)
        self.assertEqual(result.level, "medium")

    def test_high_result_has_exact_block_scores_and_total(self) -> None:
        answers = baseline_answers()
        answers.update({
            "A1": "yes",       # +1
            "A2": "multiple",  # +2
            "A3": "yes",       # +2
            "A4": "yes",       # +2
            "A6": "gt60",      # +2
            "Б1": "yes",       # +2
            "Г3": "30-60",     # +1
        })
        result = compute(self.questionnaire, answers)
        self.assertEqual(result.block_scores, {"A": 9, "B": 2, "G": 1})
        self.assertEqual(result.total_score, 12)
        self.assertEqual(result.level, "high")

    def test_total_score_equals_sum_of_block_scores(self) -> None:
        cases = [
            baseline_answers(),
            {
                **baseline_answers(),
                "A1": "yes",
                "A5": "yes",
                "Б5": "yes",
                "Г3": "30-60",
            },
            {
                **baseline_answers(),
                "A1": "yes",
                "A2": "multiple",
                "A3": "yes",
                "A4": "yes",
                "A6": "gt60",
                "Б1": "yes",
                "Г3": "30-60",
            },
        ]
        for answers in cases:
            with self.subTest(answers=answers):
                result = compute(self.questionnaire, answers)
                self.assertEqual(result.total_score, sum(result.block_scores.values()))

    def test_red_flag_overrides_a_high_scored_answer_set(self) -> None:
        answers = {
            **baseline_answers(),
            "A1": "yes",
            "A2": "multiple",
            "A3": "yes",
            "A4": "yes",
            "A6": "gt60",
            "Б1": "yes",
            "Г3": "30-60",
            "В2": "yes",
        }
        result = compute(self.questionnaire, answers)
        self.assertEqual(result.level, "red_flag")
        self.assertEqual(result.red_flag_codes, ["В2"])

    @unittest.expectedFailure
    def test_red_flag_continuation_keeps_full_block_scores_and_total(self) -> None:
        """After A4-RF continuation, scored blocks should still be fully tallied.

        The flag is deliberately first to make this independent of dictionary
        insertion order. Current compute() returns immediately at the flag,
        leaving block_scores/total_score incomplete. The marker should be
        removed after backend fixes the calculation flow.
        """
        answers = {
            "В2": "yes",
            **baseline_answers(),
            "A1": "yes",
            "A5": "yes",
            "Б5": "yes",
            "Г3": "30-60",
        }
        result = compute(self.questionnaire, answers)
        self.assertEqual(result.level, "red_flag")
        self.assertEqual(result.red_flag_codes, ["В2"])
        self.assertEqual(result.block_scores, {"A": 3, "B": 1, "G": 1})
        self.assertEqual(result.total_score, 5)

    def test_low_medium_high_recommendations_do_not_contain_diagnosis_word(self) -> None:
        recommendations = json.loads(
            RECOMMENDATIONS_PATH.read_text(encoding="utf-8")
        )
        backend_payload = json.loads(
            RECOMMENDATIONS_QUESTIONNAIRE_PATH.read_text(encoding="utf-8")
        )
        backend_texts = backend_payload["result_texts"]
        self.assertEqual(set(recommendations), {"low", "medium", "high"})
        for level, text in recommendations.items():
            with self.subTest(level=level):
                self.assertIsInstance(text, str)
                self.assertTrue(text.strip())
                self.assertNotIn("диагноз", text.casefold())
                self.assertEqual(backend_texts[level], text)


if __name__ == "__main__":
    unittest.main()
