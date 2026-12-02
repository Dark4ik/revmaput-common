"""Учёт задержек, расхода токенов, расчётной стоимости и дневных лимитов."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import date
from typing import Any


# Справочные тарифы GigaChat (руб. за 1 млн токенов) для расчёта эквивалента стоимости.
# В режиме Freemium (GIGACHAT_API_PERS) фактическое списание = 0 руб., но расчётный
# эквивалент всё равно считаем — он нужен для контроля экономики и защиты проекта.
MODEL_PRICE_PER_1M_RUB: dict[str, float] = {
    "GigaChat": 65.0,
    "GigaChat-2": 65.0,
    "GigaChat-Pro": 500.0,
    "GigaChat-2-Pro": 500.0,
    "GigaChat-Max": 650.0,
    "GigaChat-2-Max": 650.0,
    "GigaChat-3-Ultra": 650.0,
}


def estimate_cost_rub(model: str, total_tokens: int) -> float:
    if total_tokens <= 0:
        return 0.0
    rate = MODEL_PRICE_PER_1M_RUB.get(model, 500.0)
    return round((total_tokens / 1_000_000) * rate, 6)


@dataclass
class UsageRecord:
    latency_ms: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_rub: float = 0.0
    provider: str = "fallback"
    model: str = "template-v1"
    guardrail_passed: bool = True
    fallback_reason: str | None = None


@dataclass
class BudgetTracker:
    daily_token_limit: int = 500_000
    daily_cost_limit_rub: float = 300.0
    freemium_mode: bool = True
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _day: date = field(default_factory=date.today, init=False)
    _requests_total: int = field(default=0, init=False)
    _llm_requests: int = field(default=0, init=False)
    _fallback_requests: int = field(default=0, init=False)
    _guardrail_blocks: int = field(default=0, init=False)
    _tokens_today: int = field(default=0, init=False)
    _estimated_cost_today_rub: float = field(default=0.0, init=False)
    _latencies_ms: list[float] = field(default_factory=list, init=False)

    def _rollover_if_new_day(self) -> None:
        today = date.today()
        if today != self._day:
            self._day = today
            self._tokens_today = 0
            self._estimated_cost_today_rub = 0.0

    def can_spend(self) -> tuple[bool, str | None]:
        with self._lock:
            self._rollover_if_new_day()
            if self._tokens_today >= self.daily_token_limit:
                return False, "daily_token_limit_exceeded"
            if not self.freemium_mode and self._estimated_cost_today_rub >= self.daily_cost_limit_rub:
                return False, "daily_cost_limit_exceeded"
            return True, None

    def record(self, rec: UsageRecord) -> None:
        with self._lock:
            self._rollover_if_new_day()
            self._requests_total += 1
            if rec.provider.startswith("gigachat"):
                self._llm_requests += 1
            else:
                self._fallback_requests += 1
            if rec.fallback_reason and rec.fallback_reason.startswith("guardrail_violation"):
                self._guardrail_blocks += 1
            self._tokens_today += max(0, rec.total_tokens)
            self._estimated_cost_today_rub = round(
                self._estimated_cost_today_rub + max(0.0, rec.estimated_cost_rub),
                6,
            )
            self._latencies_ms.append(rec.latency_ms)
            if len(self._latencies_ms) > 1000:
                self._latencies_ms = self._latencies_ms[-1000:]

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._rollover_if_new_day()
            lat = sorted(self._latencies_ms)
            avg_lat = round(sum(lat) / len(lat), 2) if lat else 0.0
            p95_lat = round(lat[int(0.95 * (len(lat) - 1))], 2) if lat else 0.0
            return {
                "date": self._day.isoformat(),
                "freemium_mode": self.freemium_mode,
                "requests_total": self._requests_total,
                "llm_requests": self._llm_requests,
                "fallback_requests": self._fallback_requests,
                "guardrail_blocks": self._guardrail_blocks,
                "tokens_today": self._tokens_today,
                "daily_token_limit": self.daily_token_limit,
                "estimated_cost_today_rub": self._estimated_cost_today_rub,
                "billed_cost_today_rub": 0.0 if self.freemium_mode else self._estimated_cost_today_rub,
                "daily_cost_limit_rub": self.daily_cost_limit_rub,
                "latency_avg_ms": avg_lat,
                "latency_p95_ms": p95_lat,
            }


_default_tracker: BudgetTracker | None = None


def get_default_tracker(
    daily_token_limit: int = 500_000,
    daily_cost_limit_rub: float = 300.0,
    freemium_mode: bool = True,
) -> BudgetTracker:
    global _default_tracker
    if _default_tracker is None:
        _default_tracker = BudgetTracker(
            daily_token_limit=daily_token_limit,
            daily_cost_limit_rub=daily_cost_limit_rub,
            freemium_mode=freemium_mode,
        )
    return _default_tracker
