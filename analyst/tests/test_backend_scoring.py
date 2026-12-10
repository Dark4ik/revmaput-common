import unittest

from app.engine.questionnaire import get_questionnaire
from app.engine.scoring import compute


class BackendScoringTests(unittest.TestCase):
    def setUp(self):
        self.questionnaire = get_questionnaire()

    def test_result_uses_wire_block_codes_and_sums_their_scores(self):
        result = compute(self.questionnaire, {
            "A1": "yes",
            "A2": "small",
            "A4": "yes",
            "Б1": "yes",
            "Б5": "yes",
            "В1": "no",
            "Г1": "yes",
        })

        self.assertEqual(result.block_scores, {"A": 5, "B": 3, "G": 1})
        self.assertEqual(result.total_score, 9)
        self.assertEqual(result.level, "medium")
        self.assertEqual(result.red_flag_codes, [])

    def test_zero_scores_are_returned_for_answered_blocks(self):
        result = compute(self.questionnaire, {"A1": "no", "Б1": "no", "Г1": "no"})

        self.assertEqual(result.block_scores, {"A": 0, "B": 0, "G": 0})
        self.assertEqual(result.total_score, 0)
        self.assertEqual(result.level, "low")

    def test_red_flag_overrides_scores(self):
        result = compute(self.questionnaire, {"A1": "yes", "В1": "yes"})

        self.assertEqual(result.level, "red_flag")
        self.assertEqual(result.red_flag_codes, ["В1"])
        self.assertEqual(result.total_score, 0)
