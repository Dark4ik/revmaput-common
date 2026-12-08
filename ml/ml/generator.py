"""Генератор пояснений ML-модуля «РевмаПуть» (Спринт 5 + вторая волна).

Объединяет:
- клиент GigaChat API (OAuth2, 1-stream semaphore, retry);
- учёт задержки, токенов, стоимости и дневного бюджета (BudgetTracker);
- программные guardrails до выдачи ответа пользователю;
- детерминированный безопасный фолбэк при любом сбое API, таймауте, исчерпании
  бюджета или нарушении guardrails.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ml.ml.config import MLConfig
from ml.ml.gigachat_client import GigaChatClient, GigaChatError, extract_json_object
from ml.ml.guardrails import (
    GuardrailReport,
    _check_common_safety,
    validate_diary_explanation,
    validate_explanation,
)
from ml.ml.metrics import BudgetTracker, UsageRecord, get_default_tracker

logger = logging.getLogger(__name__)

PROMPT_VERSION = "v1.0"
DIARY_PROMPT_VERSION = "diary-v1.0"

DEFAULT_DISCLAIMER = (
    "Результат скрининга носит исключительно информационный характер, "
    "не является медицинской услугой, не устанавливает диагноз и не заменяет "
    "очную консультацию врача."
)

DIARY_DISCLAIMER = (
    "Сводка дневника носит исключительно информационный характер, "
    "не является медицинской услугой, не устанавливает диагноз и не заменяет "
    "очную консультацию врача."
)

SYSTEM_PROMPT_PATH = Path(__file__).parent / "prompts" / "system_prompt.md"
DIARY_PROMPT_PATH = Path(__file__).parent / "prompts" / "diary_prompt.md"


def _load_prompt_text(path: Path) -> str:
    raw = path.read_text(encoding="utf-8")
    match = re.search(r"```text\s*(.*?)```", raw, re.DOTALL)
    return match.group(1).strip() if match else raw.strip()


def _sanitize_factors(items: list[str] | None, *, drop_unsafe: bool = False) -> list[str]:
    if not items:
        return []
    cleaned: list[str] = []
    for item in items[:12]:
        text = str(item).strip()
        if not text:
            continue
        text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[скрыто]", text)
        text = re.sub(r"(?:\+7|8)[\s\-]?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}", "[скрыто]", text)
        text = re.sub(r"\b\d{3}-\d{3}-\d{3}\s?\d{2}\b", "[скрыто]", text)
        if drop_unsafe and _check_common_safety(text):
            continue
        cleaned.append(text[:240])
    return cleaned


@dataclass
class ScreeningInput:
    """Входной контракт скрининга (совместим с app.schemas.ResultOut)."""

    level: str
    total_score: int
    block_scores: dict[str, int]
    red_flag_codes: list[str]
    weights_version: str = "draft-v1"
    key_factors: list[str] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScreeningInput":
        result = data.get("result", data)
        return cls(
            level=str(result.get("level", "low")),
            total_score=int(result.get("total_score", 0)),
            block_scores=dict(result.get("block_scores", {})),
            red_flag_codes=list(result.get("red_flag_codes", [])),
            weights_version=str(result.get("weights_version", "draft-v1")),
            key_factors=list(data.get("key_factors", [])) if data.get("key_factors") else None,
        )


@dataclass
class ExplanationOutput:
    summary_human: str
    what_influenced: list[str]
    questions_for_doctor: list[str]
    next_steps: str
    disclaimer: str
    meta: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DiaryEntryInput:
    """Запись дневника симптомов (соответствует таблице symptom_entries из Дополнения №1)."""

    entry_date: str
    pain_vas: int
    morning_stiffness_min: int
    swollen_joints_selfreport: int = 0
    painful_joints_selfreport: int = 0
    fatigue_vas: int = 0
    flares: bool = False


@dataclass
class DiaryExplanationOutput:
    trend_summary: str
    highlights: list[str]
    questions_for_visit: list[str]
    attention_note: str
    disclaimer: str
    meta: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _format_block_breakdown(block_scores: dict[str, int]) -> str:
    labels = {
        "A": "блок А (суставной синдром)",
        "А": "блок А (суставной синдром)",
        "Б": "блок Б (системные проявления)",
        "Г": "блок Г (факторы риска)",
    }
    parts = [f"{labels.get(code, f'блок {code}')}: {score} б." for code, score in block_scores.items()]
    return ", ".join(parts) if parts else "детализация по блокам не завершена"


def _build_safe_fallback(inp: ScreeningInput) -> dict[str, Any]:
    effective_level = "red_flag" if inp.red_flag_codes else inp.level
    breakdown = _format_block_breakdown(inp.block_scores)
    safe_factors = _sanitize_factors(inp.key_factors, drop_unsafe=True)
    factors = safe_factors if safe_factors else [f"Распределение баллов: {breakdown}."]

    if effective_level == "red_flag":
        flags_str = ", ".join(inp.red_flag_codes) if inp.red_flag_codes else "симптом срочности"
        return {
            "summary_human": (
                f"В анкете отмечен признак повышенной срочности ({flags_str}). "
                "Такие симптомы требуют первоочередной очной оценки специалиста независимо от общей суммы баллов "
                f"(текущая сумма по заполненным блокам: {inp.total_score}). "
                "Рекомендуется срочно обратиться за медицинской помощью в течение 24–48 часов."
            ),
            "what_influenced": factors,
            "questions_for_doctor": [
                "Нужны ли срочные обследования или анализы в день обращения?",
                "Какие признаки ухудшения состояния требуют немедленного вызова скорой помощи?",
                "К какому профильному специалисту (ревматологу или другому врачу) нужно обратиться далее?",
                "Какой режим нагрузки на сустав безопасен до очного осмотра и обследования?",
            ],
            "next_steps": (
                "Не откладывайте очный осмотр: обратитесь к врачу (терапевту, дежурному врачу или ревматологу) "
                "в течение 24–48 часов. При резком усилении боли, нарастании отёка или высокой температуре "
                "обратитесь за неотложной медицинской помощью."
            ),
            "disclaimer": DEFAULT_DISCLAIMER,
        }

    if effective_level == "high":
        return {
            "summary_human": (
                f"По итогам анкеты определён высокий уровень настороженности (итоговая сумма: {inp.total_score} б.; "
                f"{breakdown}). Сочетание отмеченных жалоб и факторов риска служит веским поводом "
                "для приоритетной очной консультации специалиста. Анкета не определяет причину симптомов, "
                "но помогает подготовиться к приёму."
            ),
            "what_influenced": factors,
            "questions_for_doctor": [
                "Какой первичный план обследования и лабораторных анализов вы порекомендуете?",
                "Нужна ли консультация ревматолога и в какие сроки лучше записаться?",
                "Какие симптомы стоит фиксировать в дневнике наблюдения до следующего визита?",
                "На какие изменения самочувствия нужно реагировать внеплановым обращением?",
                "Какие безопасные немедикаментозные меры (режим нагрузки, отдых) подойдут до уточнения картины?",
            ],
            "next_steps": (
                "Рекомендуется запланировать очный визит к ревматологу или терапевту в ближайшее время "
                "(желательно в течение 1–2 недель). Возьмите с собой распечатку результата анкеты и список "
                "всех ранее выполненных анализов, если они есть."
            ),
            "disclaimer": DEFAULT_DISCLAIMER,
        }

    if effective_level == "medium":
        return {
            "summary_human": (
                f"По итогам анкеты определён средний уровень настороженности (итоговая сумма: {inp.total_score} б.; "
                f"{breakdown}). Отмеченные симптомы заслуживают внимания и планового обсуждения со специалистом, "
                "чтобы вовремя оценить их динамику и при необходимости пройти базовое обследование."
            ),
            "what_influenced": factors,
            "questions_for_doctor": [
                "Стоит ли пройти базовое обследование с учётом моих жалоб и длительности симптомов?",
                "Нужна ли консультация ревматолога или достаточно первичного осмотра терапевта?",
                "Как правильно отслеживать утреннюю скованность и динамику суставных ощущений?",
                "Какие признаки укажут на необходимость повторного визита раньше запланированного срока?",
            ],
            "next_steps": (
                "Рекомендуется записаться на плановую очную консультацию к терапевту (при возможности — к ревматологу). "
                "До приёма полезно несколько дней отмечать выраженность боли и длительность утренней скованности."
            ),
            "disclaimer": DEFAULT_DISCLAIMER,
        }

    return {
        "summary_human": (
            f"По итогам анкеты определён низкий уровень настороженности (итоговая сумма: {inp.total_score} б.; "
            f"{breakdown}). По текущим ответам выраженных признаков, требующих срочной ревматологической оценки, "
            "не отмечено, однако при сохранении или усилении дискомфорта важно обсудить жалобы с врачом."
        ),
        "what_influenced": factors,
        "questions_for_doctor": [
            "С чем чаще всего связаны подобные неспецифические ощущения в суставах?",
            "Есть ли смысл выполнить профилактические обследования при плановом визите?",
            "При каких новых симптомах стоит обратиться к врачу внепланово?",
        ],
        "next_steps": (
            "Специальных срочных действий не требуется. Если дискомфорт сохранится или появятся новые симптомы "
            "(припухлость, скованность по утрам, повышение температуры), обратитесь к терапевту в плановом порядке."
        ),
        "disclaimer": DEFAULT_DISCLAIMER,
    }


def _aggregate_diary(
    entries: list[DiaryEntryInput],
    medication_adherence_pct: float | None = None,
) -> dict[str, Any]:
    ordered = sorted(entries, key=lambda e: e.entry_date)
    count = len(ordered)
    if count == 0:
        return {
            "entries_count": 0,
            "avg_pain_vas": 0.0,
            "max_pain_vas": 0,
            "avg_fatigue_vas": 0.0,
            "avg_morning_stiffness_min": 0.0,
            "max_morning_stiffness_min": 0,
            "avg_swollen_joints": 0.0,
            "avg_painful_joints": 0.0,
            "flare_days": 0,
            "pain_trend": "insufficient_data",
            "medication_adherence_pct": medication_adherence_pct,
        }

    pains = [e.pain_vas for e in ordered]
    fatigues = [e.fatigue_vas for e in ordered]
    stiff = [e.morning_stiffness_min for e in ordered]
    swollen = [e.swollen_joints_selfreport for e in ordered]
    painful = [e.painful_joints_selfreport for e in ordered]
    flare_days = sum(1 for e in ordered if e.flares)

    if count < 3:
        trend = "insufficient_data"
    else:
        mid = count // 2
        first_half = sum(pains[:mid]) / mid
        second_half = sum(pains[mid:]) / (count - mid)
        diff = second_half - first_half
        if diff >= 1.0:
            trend = "rising"
        elif diff <= -1.0:
            trend = "falling"
        else:
            trend = "stable"

    return {
        "entries_count": count,
        "date_from": ordered[0].entry_date,
        "date_to": ordered[-1].entry_date,
        "avg_pain_vas": round(sum(pains) / count, 1),
        "max_pain_vas": max(pains),
        "avg_fatigue_vas": round(sum(fatigues) / count, 1),
        "avg_morning_stiffness_min": round(sum(stiff) / count, 1),
        "max_morning_stiffness_min": max(stiff),
        "avg_swollen_joints": round(sum(swollen) / count, 1),
        "avg_painful_joints": round(sum(painful) / count, 1),
        "flare_days": flare_days,
        "pain_trend": trend,
        "medication_adherence_pct": medication_adherence_pct,
    }


def _build_diary_fallback(stats: dict[str, Any]) -> dict[str, Any]:
    count = stats["entries_count"]
    if count == 0:
        return {
            "trend_summary": "За выбранный период в дневнике пока нет записей. Добавьте хотя бы несколько дней наблюдений, чтобы увидеть динамику.",
            "highlights": ["Нет данных за период"],
            "questions_for_visit": [
                "Какие показатели в дневнике симптомов наиболее информативны перед следующим визитом?",
                "Как часто стоит фиксировать уровень боли и утреннюю скованность?",
            ],
            "attention_note": "Заполняйте дневник 1 раз в день в удобное время, отмечая боль, скованность и самочувствие.",
            "disclaimer": DIARY_DISCLAIMER,
        }

    trend_labels = {
        "rising": "наблюдается тенденция к усилению болевых ощущений",
        "falling": "наблюдается тенденция к снижению болевых ощущений",
        "stable": "уровень боли остаётся относительно стабильным",
        "insufficient_data": "записей пока недостаточно для оценки устойчивого тренда",
    }
    trend_text = trend_labels.get(stats["pain_trend"], "динамика требует очной оценки")
    flare_days = stats["flare_days"]

    highlights = [
        f"Средняя боль по ВАШ: {stats['avg_pain_vas']} из 10 (максимум {stats['max_pain_vas']}).",
        f"Средняя утренняя скованность: {stats['avg_morning_stiffness_min']} мин (максимум {stats['max_morning_stiffness_min']} мин).",
        f"Средняя усталость по ВАШ: {stats['avg_fatigue_vas']} из 10.",
    ]
    if flare_days > 0:
        highlights.append(f"Отмечено дней с обострением: {flare_days}.")
    if stats.get("medication_adherence_pct") is not None:
        highlights.append(f"Своевременность отметок в трекере: {stats['medication_adherence_pct']}%.")

    questions = [
        "Как оценивается текущая динамика боли и утренней скованности по записям дневника?",
        "Нужно ли скорректировать план наблюдения или сдать контрольные анализы к следующему визиту?",
        "Какие изменения показателей в дневнике должны стать поводом для внепланового обращения?",
    ]

    if flare_days > 0 or stats["pain_trend"] == "rising":
        attention_note = (
            "В дневнике отмечены эпизоды обострения или рост боли. Рекомендуется обсудить эти записи "
            "с лечащим врачом и при сохранении ухудшения не откладывать внеплановый визит."
        )
    else:
        attention_note = (
            "Продолжайте вести дневник до планового визита и возьмите выгрузку PDF на приём к врачу."
        )

    return {
        "trend_summary": (
            f"За период ({stats['date_from']} — {stats['date_to']}, записей: {count}) {trend_text}. "
            f"Средняя оценка боли составила {stats['avg_pain_vas']} из 10, средняя утренняя скованность — "
            f"{stats['avg_morning_stiffness_min']} мин."
        ),
        "highlights": highlights,
        "questions_for_visit": questions,
        "attention_note": attention_note,
        "disclaimer": DIARY_DISCLAIMER,
    }


def generate_explanation(
    inp: ScreeningInput,
    *,
    use_llm_if_configured: bool = True,
    config: MLConfig | None = None,
    client: GigaChatClient | None = None,
    tracker: BudgetTracker | None = None,
) -> ExplanationOutput:
    """Генерирует пояснение результата анкеты с контролем бюджета, задержки и guardrails."""
    cfg = config or MLConfig.from_env()
    budget = tracker or get_default_tracker(
        daily_token_limit=cfg.daily_token_limit,
        daily_cost_limit_rub=cfg.daily_cost_limit_rub,
        freemium_mode=cfg.freemium_mode,
    )

    started = time.perf_counter()
    provider_meta: dict[str, Any] = {
        "provider": "fallback_deterministic",
        "model": "template-v1",
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "estimated_cost_rub": 0.0,
        "freemium_mode": cfg.freemium_mode,
    }
    fallback_reason: str | None = None
    candidate: dict[str, Any] | None = None

    should_call_llm = use_llm_if_configured and (client is not None or cfg.is_gigachat_configured)
    if should_call_llm:
        allowed, limit_reason = budget.can_spend()
        if not allowed:
            fallback_reason = limit_reason
            logger.warning("ML budget limit reached (%s), using safe fallback", limit_reason)
        else:
            try:
                active_client = client or GigaChatClient(cfg)
                system_prompt = _load_prompt_text(SYSTEM_PROMPT_PATH)
                effective_level = "red_flag" if inp.red_flag_codes else inp.level
                user_payload = {
                    "level": effective_level,
                    "total_score": inp.total_score,
                    "block_scores": inp.block_scores,
                    "red_flag_codes": inp.red_flag_codes,
                    "weights_version": inp.weights_version,
                    "key_factors": _sanitize_factors(inp.key_factors),
                }
                chat_res = active_client.chat_completion(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
                    ]
                )
                candidate = extract_json_object(chat_res.content)
                provider_meta = {
                    "provider": "gigachat",
                    "model": chat_res.model,
                    "prompt_tokens": chat_res.prompt_tokens,
                    "completion_tokens": chat_res.completion_tokens,
                    "total_tokens": chat_res.total_tokens,
                    "estimated_cost_rub": chat_res.estimated_cost_rub,
                    "freemium_mode": cfg.freemium_mode,
                }
            except (GigaChatError, ValueError, json.JSONDecodeError) as exc:
                fallback_reason = f"llm_error: {type(exc).__name__}"
                logger.warning("GigaChat call failed (%s), switching to fallback", exc)
    else:
        fallback_reason = "llm_disabled" if not use_llm_if_configured else "llm_not_configured"

    if candidate is None:
        candidate = _build_safe_fallback(inp)

    # Принудительно гарантируем константный дисклеймер, если модель его сократила
    if not str(candidate.get("disclaimer", "")).strip():
        candidate["disclaimer"] = DEFAULT_DISCLAIMER

    report: GuardrailReport = validate_explanation(
        candidate,
        level=inp.level,
        red_flag_codes=inp.red_flag_codes,
    )

    if not report.passed:
        fallback_reason = "guardrail_violation: " + ", ".join(v.rule_code for v in report.violations)
        logger.warning("Guardrail blocked LLM output: %s (%s)", fallback_reason, "; ".join(v.detail for v in report.violations))
        candidate = _build_safe_fallback(inp)
        provider_meta["provider"] = "fallback_after_guardrail"
        report = validate_explanation(
            candidate,
            level=inp.level,
            red_flag_codes=inp.red_flag_codes,
        )

    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    budget.record(
        UsageRecord(
            latency_ms=latency_ms,
            prompt_tokens=provider_meta["prompt_tokens"],
            completion_tokens=provider_meta["completion_tokens"],
            total_tokens=provider_meta["total_tokens"],
            estimated_cost_rub=provider_meta["estimated_cost_rub"],
            provider=provider_meta["provider"],
            model=provider_meta["model"],
            guardrail_passed=report.passed,
            fallback_reason=fallback_reason,
        )
    )

    return ExplanationOutput(
        summary_human=str(candidate["summary_human"]),
        what_influenced=[str(x) for x in candidate.get("what_influenced", [])],
        questions_for_doctor=[str(x) for x in candidate["questions_for_doctor"]],
        next_steps=str(candidate["next_steps"]),
        disclaimer=str(candidate["disclaimer"]),
        meta={
            "prompt_version": PROMPT_VERSION,
            "weights_version": inp.weights_version,
            "latency_ms": latency_ms,
            "guardrail_passed": report.passed,
            "fallback_reason": fallback_reason,
            **provider_meta,
        },
    )


def generate_diary_explanation(
    entries: list[DiaryEntryInput],
    *,
    medication_adherence_pct: float | None = None,
    use_llm_if_configured: bool = True,
    config: MLConfig | None = None,
    client: GigaChatClient | None = None,
    tracker: BudgetTracker | None = None,
) -> DiaryExplanationOutput:
    """Вторая волна: персонализированное пояснение по дневнику симптомов для кабинета."""
    cfg = config or MLConfig.from_env()
    budget = tracker or get_default_tracker(
        daily_token_limit=cfg.daily_token_limit,
        daily_cost_limit_rub=cfg.daily_cost_limit_rub,
        freemium_mode=cfg.freemium_mode,
    )

    started = time.perf_counter()
    stats = _aggregate_diary(entries, medication_adherence_pct=medication_adherence_pct)
    has_flare = stats["flare_days"] > 0

    provider_meta: dict[str, Any] = {
        "provider": "fallback_deterministic",
        "model": "template-diary-v1",
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "estimated_cost_rub": 0.0,
        "freemium_mode": cfg.freemium_mode,
    }
    fallback_reason: str | None = None
    candidate: dict[str, Any] | None = None

    should_call_llm = (
        stats["entries_count"] > 0
        and use_llm_if_configured
        and (client is not None or cfg.is_gigachat_configured)
    )

    if should_call_llm:
        allowed, limit_reason = budget.can_spend()
        if not allowed:
            fallback_reason = limit_reason
        else:
            try:
                active_client = client or GigaChatClient(cfg)
                system_prompt = _load_prompt_text(DIARY_PROMPT_PATH)
                chat_res = active_client.chat_completion(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": json.dumps(stats, ensure_ascii=False)},
                    ]
                )
                candidate = extract_json_object(chat_res.content)
                provider_meta = {
                    "provider": "gigachat",
                    "model": chat_res.model,
                    "prompt_tokens": chat_res.prompt_tokens,
                    "completion_tokens": chat_res.completion_tokens,
                    "total_tokens": chat_res.total_tokens,
                    "estimated_cost_rub": chat_res.estimated_cost_rub,
                    "freemium_mode": cfg.freemium_mode,
                }
            except (GigaChatError, ValueError, json.JSONDecodeError) as exc:
                fallback_reason = f"llm_error: {type(exc).__name__}"
                logger.warning("GigaChat diary call failed (%s), switching to fallback", exc)
    elif stats["entries_count"] == 0:
        fallback_reason = "no_entries"
    else:
        fallback_reason = "llm_disabled" if not use_llm_if_configured else "llm_not_configured"

    if candidate is None:
        candidate = _build_diary_fallback(stats)

    if not str(candidate.get("disclaimer", "")).strip():
        candidate["disclaimer"] = DIARY_DISCLAIMER

    report = validate_diary_explanation(candidate, has_flare=has_flare)
    if not report.passed:
        fallback_reason = "guardrail_violation: " + ", ".join(v.rule_code for v in report.violations)
        candidate = _build_diary_fallback(stats)
        provider_meta["provider"] = "fallback_after_guardrail"
        report = validate_diary_explanation(candidate, has_flare=has_flare)

    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    budget.record(
        UsageRecord(
            latency_ms=latency_ms,
            prompt_tokens=provider_meta["prompt_tokens"],
            completion_tokens=provider_meta["completion_tokens"],
            total_tokens=provider_meta["total_tokens"],
            estimated_cost_rub=provider_meta["estimated_cost_rub"],
            provider=provider_meta["provider"],
            model=provider_meta["model"],
            guardrail_passed=report.passed,
            fallback_reason=fallback_reason,
        )
    )

    return DiaryExplanationOutput(
        trend_summary=str(candidate["trend_summary"]),
        highlights=[str(x) for x in candidate.get("highlights", [])],
        questions_for_visit=[str(x) for x in candidate["questions_for_visit"]],
        attention_note=str(candidate["attention_note"]),
        disclaimer=str(candidate["disclaimer"]),
        meta={
            "prompt_version": DIARY_PROMPT_VERSION,
            "entries_count": stats["entries_count"],
            "pain_trend": stats["pain_trend"],
            "latency_ms": latency_ms,
            "guardrail_passed": report.passed,
            "fallback_reason": fallback_reason,
            **provider_meta,
        },
    )


def run_demo(
    cases_path: Path | None = None,
    output_md_path: Path | None = None,
    *,
    use_llm: bool = False,
) -> list[dict[str, Any]]:
    """Генерация демо-примеров (совместимо с командой python -m ml.generator)."""
    src = cases_path or (Path(__file__).parent / "mock_cases.json")
    cases = json.loads(src.read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []

    md_lines = [
        "# Примеры генерации ML-пояснений («РевмаПуть»)",
        "",
        f"**Версия промпта:** `{PROMPT_VERSION}`  ",
        f"**Режим:** {'GigaChat API' if use_llm else 'локальный фолбэк (офлайн)'}  ",
        "**Важно:** все кейсы синтетические (152-ФЗ, раздел 6 ТЗ).",
        "",
    ]

    for case in cases:
        inp = ScreeningInput.from_dict(case)
        out = generate_explanation(inp, use_llm_if_configured=use_llm)
        results.append(
            {
                "case_id": case["case_id"],
                "title": case["title"],
                "input": case["result"],
                "output": out.to_dict(),
            }
        )
        md_lines.extend(
            [
                f"## {case['case_id']}: {case['title']}",
                "",
                f"- **Вход:** `level={inp.level}`, `total_score={inp.total_score}`, "
                f"`block_scores={inp.block_scores}`, `red_flag_codes={inp.red_flag_codes}`",
                f"- **Провайдер:** `{out.meta['provider']}` (`{out.meta['model']}`), "
                f"**Guardrails:** `{'PASS' if out.meta['guardrail_passed'] else 'FAIL'}`, "
                f"**Задержка:** {out.meta['latency_ms']} мс, **Токены:** {out.meta['total_tokens']}",
                "",
                "**Пояснение человеческим языком:**",
                f"> {out.summary_human}",
                "",
                "**Что повлияло:**",
                *[f"- {item}" for item in out.what_influenced],
                "",
                "**Список вопросов к врачу:**",
                *[f"{idx}. {q}" for idx, q in enumerate(out.questions_for_doctor, start=1)],
                "",
                "**Дальнейшие шаги:**",
                f"{out.next_steps}",
                "",
                f"*Дисклеймер:* {out.disclaimer}",
                "",
            ]
        )

    if output_md_path is not None:
        output_md_path.write_text("\n".join(md_lines), encoding="utf-8")

    return results


if __name__ == "__main__":
    out_file = Path(__file__).parent / "demo_outputs.md"
    cfg = MLConfig.from_env()
    generated = run_demo(output_md_path=out_file, use_llm=cfg.is_gigachat_configured)
    print(f"Generated {len(generated)} explanations -> {out_file}")
