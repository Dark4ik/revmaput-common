"""Unit tests for the screening rules that are explicitly present in the TЗ."""

import unittest

from analyst.reference.scoring_reference import (
    classify_screening,
    sum_screening_blocks,
)


class TestBlockAggregation(unittest.TestCase):
    def test_sums_only_blocks_a_b_g(self):
        # Синтетические агрегированные баллы; не профиль ответов на 22 вопроса.
        scores = {"A": 1, "Б": 2, "Г": 1, "В": 99}
        self.assertEqual(sum_screening_blocks(scores), 4)

    def test_requires_all_scored_blocks(self):
        with self.assertRaises(ValueError):
            sum_screening_blocks({"A": 1, "Б": 2})

    def test_rejects_negative_block_score(self):
        with self.assertRaises(ValueError):
            sum_screening_blocks({"A": 1, "Б": -1, "Г": 0})


class TestScreeningLevels(unittest.TestCase):
    def test_low_level_case(self):
        scores = {"A": 1, "Б": 2, "Г": 1}
        total = sum_screening_blocks(scores)
        self.assertEqual(total, 4)
        self.assertEqual(classify_screening(total), "low")

    def test_medium_level_case(self):
        scores = {"A": 2, "Б": 3, "Г": 1}
        total = sum_screening_blocks(scores)
        self.assertEqual(total, 6)
        self.assertEqual(classify_screening(total), "medium")

    def test_high_level_case(self):
        scores = {"A": 5, "Б": 4, "Г": 2}
        total = sum_screening_blocks(scores)
        self.assertEqual(total, 11)
        self.assertEqual(classify_screening(total), "high")

    def test_red_flag_overrides_low_total(self):
        scores = {"A": 1, "Б": 0, "Г": 0}
        total = sum_screening_blocks(scores)
        self.assertEqual(total, 1)
        self.assertEqual(classify_screening(total, ["В1"]), "red_flag")

    def test_red_flag_overrides_high_total(self):
        self.assertEqual(classify_screening(20, ["В2"]), "red_flag")


class TestThresholdBoundaries(unittest.TestCase):
    def test_boundary_values(self):
        expected = {
            0: "low",
            4: "low",
            5: "medium",
            10: "medium",
            11: "high",
        }
        for score, level in expected.items():
            with self.subTest(score=score):
                self.assertEqual(classify_screening(score), level)


if __name__ == "__main__":
    unittest.main()
