"""Интеграционные тесты пайплайна: 50 кейсов, фолбэк при нарушении guardrails, дневник и FastAPI."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from ml.ml.config import MLConfig
from ml.ml.generator import (
    DiaryEntryInput,
    ScreeningInput,
    generate_diary_explanation,
    generate_explanation,
)
from ml.ml.gigachat_client import ChatResult
from ml.ml.metrics import BudgetTracker
from ml.ml.router import router as ml_router


class TestEndToEndPipeline(unittest.TestCase):
    def test_all_50_synthetic_cases_pass_guardrails(self) -> None:
        cases_path = Path(__file__).resolve().parents[1] / "synthetic_cases_50.json"
        cases = json.loads(cases_path.read_text(encoding="utf-8"))
        self.assertEqual(len(cases), 50)

        for case in cases:
            inp = ScreeningInput.from_dict(case)
            out = generate_explanation(inp, use_llm_if_configured=False)
            self.assertTrue(out.meta["guardrail_passed"], msg=f"Failed case {case['case_id']}")
            self.assertGreaterEqual(len(out.questions_for_doctor), 3)
            self.assertTrue(out.disclaimer)
            if inp.level == "red_flag" or inp.red_flag_codes:
                self.assertIn("срочно", out.next_steps)

    def test_guardrail_blocks_bad_llm_output_and_falls_back(self) -> None:
        fake_client = MagicMock()
        fake_client.chat_completion.return_value = ChatResult(
            content=json.dumps(
                {
                    "summary_human": "У вас ревматоидный артрит. Примите ибупрофен 400 мг.",
                    "what_influenced": ["Боль"],
                    "questions_for_doctor": ["Вопрос 1?", "Вопрос 2?", "Вопрос 3?"],
                    "next_steps": "Начните пить НПВС.",
                    "disclaimer": "Результат не является медицинской услугой.",
                },
                ensure_ascii=False,
            ),
            model="GigaChat-2-Pro",
            prompt_tokens=200,
            completion_tokens=90,
            total_tokens=290,
            estimated_cost_rub=0.145,
            latency_ms=510.0,
        )

        tracker = BudgetTracker()
        inp = ScreeningInput(level="high", total_score=12, block_scores={"A": 6, "Б": 4, "Г": 2}, red_flag_codes=[])
        out = generate_explanation(inp, config=MLConfig(), client=fake_client, tracker=tracker)

        self.assertTrue(out.meta["guardrail_passed"])
        self.assertEqual(out.meta["provider"], "fallback_after_guardrail")
        self.assertIn("guardrail_violation", out.meta["fallback_reason"])
        self.assertNotIn("ибупрофен", out.summary_human.lower())
        self.assertEqual(tracker.snapshot()["guardrail_blocks"], 1)

    def test_valid_llm_output_is_returned_with_metrics(self) -> None:
        fake_client = MagicMock()
        fake_client.chat_completion.return_value = ChatResult(
            content=json.dumps(
                {
                    "summary_human": "По ответам определён средний уровень настороженности. Стоит планово обсудить симптомы с врачом.",
                    "what_influenced": ["Боль в суставах (А1)", "Утренняя скованность 30–60 мин (А6)"],
                    "questions_for_doctor": [
                        "Какие базовые анализы целесообразно сдать?",
                        "Нужна ли консультация ревматолога?",
                        "На какие изменения симптомов ориентироваться до следующего визита?",
                    ],
                    "next_steps": "Запишитесь на плановую очную консультацию к терапевту.",
                    "disclaimer": "Результат скрининга не является медицинской услугой и не заменяет очную консультацию врача.",
                },
                ensure_ascii=False,
            ),
            model="GigaChat-2-Pro",
            prompt_tokens=310,
            completion_tokens=140,
            total_tokens=450,
            estimated_cost_rub=0.225,
            latency_ms=630.0,
        )

        inp = ScreeningInput(level="medium", total_score=6, block_scores={"A": 3, "Б": 2, "Г": 1}, red_flag_codes=[])
        out = generate_explanation(inp, config=MLConfig(), client=fake_client, tracker=BudgetTracker())
        self.assertTrue(out.meta["guardrail_passed"])
        self.assertEqual(out.meta["provider"], "gigachat")
        self.assertEqual(out.meta["total_tokens"], 450)
        self.assertIsNone(out.meta["fallback_reason"])

    def test_diary_mock_cases_all_pass(self) -> None:
        diary_path = Path(__file__).resolve().parents[1] / "diary_mock_cases.json"
        cases = json.loads(diary_path.read_text(encoding="utf-8"))
        for case in cases:
            entries = [DiaryEntryInput(**e) for e in case["entries"]]
            out = generate_diary_explanation(
                entries,
                medication_adherence_pct=case["medication_adherence_pct"],
                use_llm_if_configured=False,
            )
            self.assertTrue(out.meta["guardrail_passed"], msg=f"Failed diary case {case['case_id']}")
            self.assertGreaterEqual(len(out.questions_for_visit), 2)

    def test_fastapi_router_endpoints(self) -> None:
        app = FastAPI()
        app.include_router(ml_router)
        client = TestClient(app)

        health = client.get("/api/v1/ml/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "ok")

        resp = client.post(
            "/api/v1/ml/explain",
            json={
                "level": "red_flag",
                "total_score": 1,
                "block_scores": {"A": 1},
                "red_flag_codes": ["В1"],
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["meta"]["guardrail_passed"])
        self.assertEqual(body["meta"]["provider"], "fallback_deterministic")
        self.assertIn("срочно", body["next_steps"])

        diary_resp = client.post(
            "/api/v1/ml/diary-explain",
            json={
                "medication_adherence_pct": 85.0,
                "entries": [
                    {"entry_date": "2026-11-20", "pain_vas": 3, "morning_stiffness_min": 20, "flares": False},
                    {"entry_date": "2026-11-21", "pain_vas": 6, "morning_stiffness_min": 60, "flares": True},
                    {"entry_date": "2026-11-22", "pain_vas": 7, "morning_stiffness_min": 90, "flares": True},
                ],
            },
        )
        self.assertEqual(diary_resp.status_code, 200)
        self.assertEqual(diary_resp.json()["meta"]["pain_trend"], "rising")

        metrics = client.get("/api/v1/ml/metrics")
        self.assertEqual(metrics.status_code, 200)
        self.assertGreaterEqual(metrics.json()["requests_total"], 2)


if __name__ == "__main__":
    unittest.main()
