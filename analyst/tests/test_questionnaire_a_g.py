"""Analyst reference tests for blocks A and G against Addendum No. 2.

By default, tests use analyst/reference/questionnaire_draft_v1.json.
For integration, set QUESTIONNAIRE_JSON to the backend's actual JSON path.
"""

import unittest

from analyst.reference.questionnaire_reference import (
    calculate_block_score,
    get_block,
    load_questionnaire,
    theoretical_max_score,
)


EXPECTED_WEIGHTS = {
    "A": {
        "A1": {"yes": 1, "no": 0},
        "A2": {"small": 2, "large": 1, "spine": 1, "multiple": 2},
        "A3": {"yes": 2, "no": 0, "unknown": 0},
        "A4": {"yes": 2, "no": 0},
        "A5": {"yes": 1, "no": 0},
        "A6": {"lt30": 0, "30-60": 1, "gt60": 2},
        "A7": {"yes": 2, "no": 0, "unknown": 0},
        "A8": {"yes": 1, "no": 0},
    },
    "G": {
        "Г1": {"yes": 1, "no": 0},
        "Г2": {"yes": 1, "no": 0},
        "Г3": {"30-60": 1, "other": 0},
    },
}


class QuestionnaireJsonContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questionnaire = load_questionnaire()

    def test_json_contains_all_22_questions(self):
        self.assertEqual(
            sum(len(block.get("questions", [])) for block in self.questionnaire["blocks"]),
            22,
        )

    def test_blocks_a_and_g_have_expected_question_codes(self):
        self.assertEqual(
            [q["code"] for q in get_block(self.questionnaire, "A")["questions"]],
            list(EXPECTED_WEIGHTS["A"]),
        )
        self.assertEqual(
            [q["code"] for q in get_block(self.questionnaire, "G")["questions"]],
            list(EXPECTED_WEIGHTS["G"]),
        )

    def test_all_a_and_g_option_weights_match_addendum_no_2(self):
        for block_code, expected_questions in EXPECTED_WEIGHTS.items():
            with self.subTest(block=block_code):
                actual_questions = {
                    q["code"]: q for q in get_block(self.questionnaire, block_code)["questions"]
                }
                for question_code, expected_options in expected_questions.items():
                    with self.subTest(question=question_code):
                        actual_options = {
                            option["value"]: option["weight"]
                            for option in actual_questions[question_code]["options"]
                        }
                        self.assertEqual(actual_options, expected_options)

    def test_each_a_and_g_option_calculates_its_declared_weight(self):
        for block_code, expected_questions in EXPECTED_WEIGHTS.items():
            for question_code, options in expected_questions.items():
                for option_value, expected_weight in options.items():
                    with self.subTest(
                        block=block_code,
                        question=question_code,
                        option=option_value,
                    ):
                        actual = calculate_block_score(
                            self.questionnaire,
                            block_code,
                            {question_code: option_value},
                            require_all=False,
                        )
                        self.assertEqual(actual, expected_weight)

    def test_all_questions_in_a_and_g_are_required_in_current_json(self):
        for block_code in ("A", "G"):
            for question in get_block(self.questionnaire, block_code)["questions"]:
                with self.subTest(question=question["code"]):
                    self.assertIs(question.get("required"), True)

    def test_question_texts_preserve_the_source_table_meaning(self):
        actual = {
            q["code"]: q["text"]
            for block_code in ("A", "G")
            for q in get_block(self.questionnaire, block_code)["questions"]
        }
        exact_a_texts = {
            "A1": "Беспокоит ли вас боль или припухлость в суставах?",
            "A2": "Какие суставы вовлечены?",
            "A3": "Поражение симметрично (одинаковые суставы с двух сторон)?",
            "A4": "Есть ли припухлость (отёк мягких тканей), а не только «хруст»?",
            "A5": "Есть ли утренняя скованность?",
            "A6": "Сколько длится скованность после пробуждения?",
            "A7": "Симптомы длятся более 6 недель?",
            "A8": "Боль усиливается в покое и уменьшается при движении?",
        }
        for code, text in exact_a_texts.items():
            with self.subTest(question=code):
                self.assertEqual(actual[code], text)
        self.assertIn("кровные родственники", actual["Г1"].lower())
        self.assertIn("ревматическими заболеваниями", actual["Г1"].lower())
        self.assertIn("курили в прошлом", actual["Г2"].lower())
        self.assertIn("возраст", actual["Г3"].lower())

    def test_weights_version_is_draft_v1(self):
        self.assertEqual(self.questionnaire["weights_version"], "draft-v1")


class BlockAScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questionnaire = load_questionnaire()

    def score(self, answers, require_all=True):
        return calculate_block_score(
            self.questionnaire, "A", answers, require_all=require_all
        )

    def test_a1_yes_and_no(self):
        self.assertEqual(self.score({"A1": "yes"}, require_all=False), 1)
        self.assertEqual(self.score({"A1": "no"}, require_all=False), 0)

    def test_a2_all_four_options(self):
        expected = {"small": 2, "large": 1, "spine": 1, "multiple": 2}
        for value, weight in expected.items():
            with self.subTest(value=value):
                self.assertEqual(self.score({"A2": value}, require_all=False), weight)

    def test_a3_unknown_has_zero_weight(self):
        self.assertEqual(self.score({"A3": "unknown"}, require_all=False), 0)

    def test_a4_yes_has_two_points(self):
        self.assertEqual(self.score({"A4": "yes"}, require_all=False), 2)

    def test_a5_yes_has_one_point(self):
        self.assertEqual(self.score({"A5": "yes"}, require_all=False), 1)

    def test_a6_duration_weights(self):
        expected = {"lt30": 0, "30-60": 1, "gt60": 2}
        for value, weight in expected.items():
            with self.subTest(value=value):
                self.assertEqual(self.score({"A6": value}, require_all=False), weight)

    def test_a7_unknown_has_zero_weight(self):
        self.assertEqual(self.score({"A7": "unknown"}, require_all=False), 0)

    def test_a8_yes_has_one_point(self):
        self.assertEqual(self.score({"A8": "yes"}, require_all=False), 1)

    def test_k3_listed_joint_contributions_equal_12(self):
        # К3 перечисляет вклад A1-A7 на сумму 12; A8 в кейсе не указан.
        answers = {
            "A1": "yes",
            "A2": "small",
            "A3": "yes",
            "A4": "yes",
            "A5": "yes",
            "A6": "gt60",
            "A7": "yes",
        }
        self.assertEqual(self.score(answers, require_all=False), 12)

    def test_declared_max_score_discrepancy_is_detected(self):
        block = get_block(self.questionnaire, "A")
        self.assertEqual(block["max_score"], 12)
        self.assertEqual(theoretical_max_score(self.questionnaire, "A"), 13)

    def test_missing_required_answers_are_rejected(self):
        with self.assertRaises(ValueError):
            self.score({"A1": "yes"}, require_all=True)

    def test_invalid_option_is_rejected(self):
        with self.assertRaises(ValueError):
            self.score({"A6": "about-an-hour"}, require_all=False)

    def test_k2_case_is_incomplete_without_required_a2(self):
        # В К2 A=3 перечислено по A1, A5 и A6, но A2 помечен required.
        with self.assertRaises(ValueError):
            self.score(
                {"A1": "yes", "A5": "yes", "A6": "30-60"},
                require_all=True,
            )


class BlockGScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questionnaire = load_questionnaire()

    def score(self, answers, require_all=True):
        return calculate_block_score(
            self.questionnaire, "G", answers, require_all=require_all
        )

    def test_g1_and_g2_yes_no_weights(self):
        self.assertEqual(self.score({"Г1": "yes", "Г2": "yes"}, require_all=False), 2)
        self.assertEqual(self.score({"Г1": "no", "Г2": "no"}, require_all=False), 0)

    def test_g3_age_group_weights(self):
        self.assertEqual(self.score({"Г3": "30-60"}, require_all=False), 1)
        self.assertEqual(self.score({"Г3": "other"}, require_all=False), 0)

    def test_all_yes_in_g_equals_three(self):
        answers = {"Г1": "yes", "Г2": "yes", "Г3": "30-60"}
        self.assertEqual(self.score(answers), 3)

    def test_all_zero_weight_answers_in_g_equal_zero(self):
        answers = {"Г1": "no", "Г2": "no", "Г3": "other"}
        self.assertEqual(self.score(answers), 0)

    def test_declared_g_max_score_matches_option_weights(self):
        block = get_block(self.questionnaire, "G")
        self.assertEqual(block["max_score"], 3)
        self.assertEqual(theoretical_max_score(self.questionnaire, "G"), 3)

    def test_missing_required_g_answers_are_rejected(self):
        with self.assertRaises(ValueError):
            self.score({"Г1": "yes"}, require_all=True)


class ReferenceCaseConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questionnaire = load_questionnaire()

    def test_k5_unknown_answers_contribute_zero(self):
        a_score = calculate_block_score(
            self.questionnaire,
            "A",
            {"A3": "unknown", "A7": "unknown"},
            require_all=False,
        )
        self.assertEqual(a_score, 0)

    def test_block_g_in_k2_and_k3_examples_is_three_or_one_as_stated(self):
        g_score = calculate_block_score(
            self.questionnaire,
            "G",
            {"Г3": "30-60"},
            require_all=False,
        )
        self.assertEqual(g_score, 1)
        all_g = calculate_block_score(
            self.questionnaire,
            "G",
            {"Г1": "yes", "Г2": "yes", "Г3": "30-60"},
        )
        self.assertEqual(all_g, 3)


if __name__ == "__main__":
    unittest.main()
