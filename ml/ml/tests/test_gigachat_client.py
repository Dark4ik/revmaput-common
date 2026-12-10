"""Unit-тесты клиента GigaChat API (OAuth2, кэширование токена, ретраи, бюджет и стоимость)."""

from __future__ import annotations

import json
import time
import unittest
from unittest.mock import patch

from ml.ml.config import MLConfig
from ml.ml.gigachat_client import GigaChatClient, GigaChatError, extract_json_object
from ml.ml.metrics import BudgetTracker, UsageRecord, estimate_cost_rub


class TestExtractJsonObject(unittest.TestCase):
    def test_parses_plain_and_fenced_json(self) -> None:
        self.assertEqual(extract_json_object('{"a": 1}'), {"a": 1})
        fenced = '```json\n{"summary_human": "ok"}\n```'
        self.assertEqual(extract_json_object(fenced), {"summary_human": "ok"})
        wrapped = 'Вот результат:\n{"summary_human": "ok"}\nГотово.'
        self.assertEqual(extract_json_object(wrapped), {"summary_human": "ok"})


class TestGigaChatClient(unittest.TestCase):
    def _cfg(self) -> MLConfig:
        return MLConfig(
            gigachat_auth_key="dGVzdDp0ZXN0",
            gigachat_client_id="01a218bc-test",
            gigachat_scope="GIGACHAT_API_PERS",
            gigachat_model="GigaChat-2-Pro",
            max_retries=2,
            max_concurrency=1,
        )

    def test_caches_oauth_token_between_calls(self) -> None:
        client = GigaChatClient(self._cfg())
        future_ms = int((time.time() + 1800) * 1000)

        oauth_calls = 0

        def fake_post(url: str, *, data: bytes, headers: dict, timeout_s: float) -> dict:
            nonlocal oauth_calls
            if "oauth" in url:
                oauth_calls += 1
                self.assertIn("RqUID", headers)
                self.assertTrue(headers["Authorization"].startswith("Basic "))
                self.assertIn(b"scope=GIGACHAT_API_PERS", data)
                return {"access_token": "tok-1", "expires_at": future_ms}
            self.assertEqual(headers["Authorization"], "Bearer tok-1")
            return {
                "model": "GigaChat-2-Pro",
                "choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 80, "total_tokens": 200},
            }

        with patch.object(client, "_http_post", side_effect=fake_post):
            r1 = client.chat_completion([{"role": "user", "content": "hi"}])
            r2 = client.chat_completion([{"role": "user", "content": "hi again"}])

        self.assertEqual(oauth_calls, 1)
        self.assertEqual(r1.total_tokens, 200)
        self.assertEqual(r2.model, "GigaChat-2-Pro")
        self.assertAlmostEqual(r1.estimated_cost_rub, estimate_cost_rub("GigaChat-2-Pro", 200))

    def test_refreshes_token_on_401(self) -> None:
        client = GigaChatClient(self._cfg())
        future_ms = int((time.time() + 1800) * 1000)
        tokens_issued = []
        chat_attempts = 0

        def fake_post(url: str, *, data: bytes, headers: dict, timeout_s: float) -> dict:
            nonlocal chat_attempts
            if "oauth" in url:
                tok = f"tok-{len(tokens_issued) + 1}"
                tokens_issued.append(tok)
                return {"access_token": tok, "expires_at": future_ms}
            chat_attempts += 1
            if chat_attempts == 1:
                raise GigaChatError("HTTP 401", status_code=401)
            self.assertEqual(headers["Authorization"], "Bearer tok-2")
            return {
                "model": "GigaChat-2-Pro",
                "choices": [{"message": {"content": '{"recovered": true}'}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
            }

        with patch.object(client, "_http_post", side_effect=fake_post):
            res = client.chat_completion([{"role": "user", "content": "test"}])

        self.assertEqual(tokens_issued, ["tok-1", "tok-2"])
        self.assertEqual(json.loads(res.content), {"recovered": True})


class TestBudgetTracker(unittest.TestCase):
    def test_blocks_when_daily_token_limit_reached(self) -> None:
        tracker = BudgetTracker(daily_token_limit=1000, daily_cost_limit_rub=10.0, freemium_mode=True)
        self.assertEqual(tracker.can_spend(), (True, None))
        tracker.record(
            UsageRecord(
                latency_ms=420.5,
                total_tokens=1000,
                estimated_cost_rub=0.5,
                provider="gigachat",
                model="GigaChat-2-Pro",
            )
        )
        allowed, reason = tracker.can_spend()
        self.assertFalse(allowed)
        self.assertEqual(reason, "daily_token_limit_exceeded")
        snap = tracker.snapshot()
        self.assertEqual(snap["billed_cost_today_rub"], 0.0)
        self.assertEqual(snap["estimated_cost_today_rub"], 0.5)
        self.assertEqual(snap["llm_requests"], 1)




class TestDotenvLoader(unittest.TestCase):
    def test_loads_dotenv_values_without_overriding_existing_env(self) -> None:
        import os
        import tempfile
        from pathlib import Path
        from ml.ml.config import load_dotenv

        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(
                '# comment\nGIGACHAT_AUTH_KEY="secret-from-file"\nGIGACHAT_MODEL=GigaChat-2 # inline\n',
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"GIGACHAT_MODEL": "GigaChat-2-Pro"}, clear=False):
                os.environ.pop("GIGACHAT_AUTH_KEY", None)
                loaded = load_dotenv(env_file)
                self.assertEqual(loaded, env_file)
                self.assertEqual(os.environ.get("GIGACHAT_AUTH_KEY"), "secret-from-file")
                self.assertEqual(os.environ.get("GIGACHAT_MODEL"), "GigaChat-2-Pro")


if __name__ == "__main__":
    unittest.main()
