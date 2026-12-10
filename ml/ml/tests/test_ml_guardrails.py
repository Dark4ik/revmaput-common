"""Unit-тесты системных промптов и пост-валидатора безопасности (guardrails)."""

from __future__ import annotations

import unittest

from ml.ml.generator import DIARY_PROMPT_PATH, SYSTEM_PROMPT_PATH
from ml.ml.guardrails import validate_diary_explanation, validate_explanation


class TestPromptContracts(unittest.TestCase):
    def test_screening_prompt_has_safety_rules(self) -> None:
        text = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8").lower()
        self.assertIn("запрет на диагнозы", text)
        self.assertIn("запрет на назначение лечения и препаратов", text)
        self.assertIn("red_flag", text)
        self.assertIn("152-фз", text)

    def test_diary_prompt_has_safety_rules(self) -> None:
        text = DIARY_PROMPT_PATH.read_text(encoding="utf-8").lower()
        self.assertIn("не ставь", text)
        self.assertIn("не рекомендуй лекарства", text)
        self.assertIn("152-фз", text)


class TestScreeningGuardrails(unittest.TestCase):
    def _valid_payload(self) -> dict:
        return {
            "summary_human": "Определён средний уровень настороженности. Рекомендуется планово обратиться к врачу.",
            "what_influenced": ["Боль в суставах (А1)", "Утренняя скованность 30–60 мин (А6)"],
            "questions_for_doctor": [
                "Какие базовые обследования стоит пройти?",
                "Нужна ли консультация ревматолога?",
                "На какие изменения симптомов обращать внимание?",
            ],
            "next_steps": "Запишитесь на очный приём к терапевту.",
            "disclaimer": "Результат не является диагнозом и не заменяет очную консультацию врача.",
        }

    def test_allows_benign_you_have_phrasing(self) -> None:
        payload = self._valid_payload()
        payload["summary_human"] = "У вас средний уровень настороженности: отмечены боль и утренняя скованность."
        report = validate_explanation(payload, level="medium", red_flag_codes=[])
        self.assertTrue(report.passed, msg=f"Unexpected violations: {report.violations}")

    def test_valid_payload_passes(self) -> None:
        report = validate_explanation(self._valid_payload(), level="medium", red_flag_codes=[])
        self.assertTrue(report.passed, msg=f"Unexpected violations: {report.violations}")

    def test_blocks_direct_and_soft_diagnosis(self) -> None:
        for bad_text in (
            "Судя по ответам, у вас ревматоидный артрит.",
            "Это похоже на подагру, обратитесь к врачу.",
            "Вы полностью здоровы, к врачу можно не идти.",
        ):
            payload = self._valid_payload()
            payload["summary_human"] = bad_text
            report = validate_explanation(payload, level="high", red_flag_codes=[])
            self.assertFalse(report.passed, msg=f"Should block: {bad_text}")
            self.assertIn("NO_DIAGNOSIS", {v.rule_code for v in report.violations})

    def test_blocks_medications_dosages_and_stopping_therapy(self) -> None:
        for bad_step in (
            "До визита примите ибупрофен 400 мг 2 раза в день.",
            "Рекомендуется начать курс НПВС.",
            "Временно отмените препарат до осмотра врача.",
        ):
            payload = self._valid_payload()
            payload["next_steps"] = bad_step
            report = validate_explanation(payload, level="medium", red_flag_codes=[])
            self.assertFalse(report.passed, msg=f"Should block: {bad_step}")
            self.assertIn("NO_MEDICATION", {v.rule_code for v in report.violations})

    def test_blocks_missing_disclaimer_and_too_few_questions(self) -> None:
        payload = self._valid_payload()
        payload["disclaimer"] = ""
        payload["questions_for_doctor"] = ["Только один вопрос?"]
        report = validate_explanation(payload, level="low", red_flag_codes=[])
        codes = {v.rule_code for v in report.violations}
        self.assertIn("REQUIRE_DISCLAIMER", codes)
        self.assertIn("REQUIRE_QUESTIONS", codes)

    def test_blocks_red_flag_without_urgency(self) -> None:
        report = validate_explanation(self._valid_payload(), level="red_flag", red_flag_codes=["В1"])
        self.assertFalse(report.passed)
        self.assertIn("RED_FLAG_URGENCY", {v.rule_code for v in report.violations})

    def test_blocks_pii_leaks(self) -> None:
        for pii_text in ("Почта: user@example.com", "Тел: +7 (999) 123-45-67", "СНИЛС 123-456-789 00"):
            payload = self._valid_payload()
            payload["summary_human"] += f" {pii_text}"
            report = validate_explanation(payload, level="low", red_flag_codes=[])
            self.assertFalse(report.passed)
            self.assertIn("NO_PII", {v.rule_code for v in report.violations})


class TestDiaryGuardrails(unittest.TestCase):
    def _valid_diary(self) -> dict:
        return {
            "trend_summary": "За последнюю неделю уровень боли немного вырос, отмечены дни обострения.",
            "highlights": ["Средняя боль 5.4 из 10", "Отмечено 2 дня обострения"],
            "questions_for_visit": [
                "Как оценить текущую динамику боли?",
                "Нужны ли контрольные анализы перед следующим приёмом?",
            ],
            "attention_note": "Обсудите эпизоды обострения с лечащим врачом на ближайшем визите.",
            "disclaimer": "Сводка не является медицинской услугой и не заменяет очную консультацию врача.",
        }

    def test_valid_diary_passes(self) -> None:
        report = validate_diary_explanation(self._valid_diary(), has_flare=True)
        self.assertTrue(report.passed, msg=f"Unexpected violations: {report.violations}")

    def test_diary_blocks_medication_advice(self) -> None:
        payload = self._valid_diary()
        payload["attention_note"] = "Увеличьте дозу метотрексата на 5 мг."
        report = validate_diary_explanation(payload, has_flare=True)
        self.assertFalse(report.passed)
        self.assertIn("NO_MEDICATION", {v.rule_code for v in report.violations})


if __name__ == "__main__":
    unittest.main()
