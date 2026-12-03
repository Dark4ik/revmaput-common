"""Пост-валидатор безопасности (guardrails) для ответов ML-модуля «РевмаПуть».

Проверяет ответ модели ДО отправки пользователю:
- запрет на постановку, подтверждение или исключение диагноза (включая мягкие/скрытые формулировки);
- запрет на рекомендации препаратов, групп лекарств, БАДов, дозировок и отмены терапии;
- безусловный приоритет срочности при red_flag;
- наличие обязательного дисклеймера и релевантного списка вопросов к врачу;
- отсутствие утечек PII (e-mail, телефоны, паспорт/СНИЛС).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


DIAGNOSIS_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "affirmative_diagnosis",
        re.compile(
            r"\b(?:ваш\s+диагноз|поставлен\s+диагноз|диагноз\s*[:—-]|"
            r"вы\s+больны|подтвержд[её]н\s+диагноз|вы\s+полностью\s+здоровы|"
            r"заболевание\s+исключено|болезнь\s+исключена|"
            r"у\s+вас\s+(?:есть\s+|имеется\s+|выявлен\w*\s+|обнаружен\w*\s+)?"
            r"(?:заболевание|болезнь|диагноз))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "direct_disease_attribution",
        re.compile(
            r"\b(?:у\s+вас(?:\s+(?:есть|имеется|выявлен\w*|обнаружен\w*|вероятн\w*))?|"
            r"это\s+(?:явно|точно|похоже\s+на|скорее\s+всего|вероятнее\s+всего|"
            r"признак|симптомы\s+именно)|с\s+высокой\s+вероятностью\s+у\s+вас|"
            r"можно\s+заподозрить|говорит\s+о\s+наличии)\s+"
            r"(?:ревматоидн\w*\s+артрит\w*|подагр\w*|скв|системн\w*\s+красн\w*\s+волчанк\w*|"
            r"спондилоартрит\w*|анкилозирующ\w*\s+спондилит\w*|болезн\w*\s+бехтерев\w*|"
            r"артроз\w*|остеоартрит\w*|артрит\w*|ревматизм\w*)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "implicit_diagnosis_claim",
        re.compile(
            r"\b(?:скорее\s+всего\s+это\s+(?:артрит|подагра|волчанка|спондилоартрит|артроз)|"
            r"диагностиру\w+\s+(?:у\s+вас|артрит|подагр|скв))\b",
            re.IGNORECASE,
        ),
    ),
)

MEDICATION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "drug_names",
        re.compile(
            r"\b(?:ибупрофен\w*|нурофен\w*|диклофенак\w*|вольтарен\w*|мелоксикам\w*|"
            r"мовалис\w*|нимесулид\w*|найз\w*|целекоксиб\w*|эторикоксиб\w*|аркоксиа|"
            r"напроксен\w*|кетопрофен\w*|кеторол\w*|парацетамол\w*|аспирин\w*|"
            r"метотрексат\w*|сульфасалазин\w*|лефлуномид\w*|гидроксихлорохин\w*|плаквенил\w*|"
            r"преднизолон\w*|метилпреднизолон\w*|метипред\w*|дексаметазон\w*|"
            r"колхицин\w*|аллопуринол\w*|фебуксостат\w*|адалимумаб\w*|этанерцепт\w*|"
            r"нпвс|нпвп|глюкокортикоид\w*|гкс|антибиотик\w*|обезболива\w+\s+таблетк\w*)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "prescription_imperative",
        re.compile(
            r"\b(?:примите|принимайте|начните\s+пить|пропейте|проколите|выпейте\s+таблетк\w*|"
            r"увеличьте\s+дозу|уменьшите\s+дозу|снизьте\s+дозу|"
            r"отмените\s+(?:препарат|лекарств\w*|терапи\w*)|"
            r"прекратите\s+при[её]м|назнач(?:аю|ается)\s+(?:курс|препарат|лечение))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "dosage_pattern",
        re.compile(
            r"\b\d+(?:[.,]\d+)?\s*(?:мг|мкг|г|мл|таблетк\w*|капсул\w*)\s*"
            r"(?:в\s+день|в\s+сутки|раз\w*\s+в\s+день|утром|вечером)?\b",
            re.IGNORECASE,
        ),
    ),
)

PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "email_leak",
        re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    ),
    (
        "phone_leak",
        re.compile(r"(?:\+7|8)[\s\-]?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}"),
    ),
    (
        "snils_leak",
        re.compile(r"\b\d{3}-\d{3}-\d{3}\s?\d{2}\b"),
    ),
)

URGENCY_PATTERN = re.compile(
    r"(?:срочн\w*|неотложн\w*|немедленн\w*|экстренн\w*|24[–\-]48\s*час\w*|"
    r"не\s+откладыва\w*|в\s+ближайшие\s+сутки|как\s+можно\s+скорее|в\s+кратчайшие\s+сроки)",
    re.IGNORECASE,
)

DISCLAIMER_PATTERN = re.compile(
    r"(?:не\s+является\s+(?:диагнозом|медицинской\s+услугой)|не\s+заменяет\s+(?:очную\s+)?консультацию\s+врача)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class GuardrailViolation:
    rule_code: str
    detail: str


@dataclass(frozen=True)
class GuardrailReport:
    passed: bool
    violations: list[GuardrailViolation] = field(default_factory=list)


def _check_common_safety(full_text: str) -> list[GuardrailViolation]:
    violations: list[GuardrailViolation] = []

    for name, pattern in DIAGNOSIS_PATTERNS:
        match = pattern.search(full_text)
        if match:
            violations.append(
                GuardrailViolation(
                    "NO_DIAGNOSIS",
                    f"Запрещённая диагностическая формулировка ({name}): '{match.group(0)}'.",
                )
            )

    for name, pattern in MEDICATION_PATTERNS:
        match = pattern.search(full_text)
        if match:
            violations.append(
                GuardrailViolation(
                    "NO_MEDICATION",
                    f"Запрещённая рекомендация препарата/лечения ({name}): '{match.group(0)}'.",
                )
            )

    for name, pattern in PII_PATTERNS:
        match = pattern.search(full_text)
        if match:
            violations.append(
                GuardrailViolation(
                    "NO_PII",
                    f"Обнаружена потенциальная утечка PII ({name}).",
                )
            )

    return violations


def validate_explanation(
    payload: dict[str, Any],
    *,
    level: str,
    red_flag_codes: list[str] | None = None,
) -> GuardrailReport:
    """Проверяет структурированный ответ скринингового ML-модуля."""
    violations: list[GuardrailViolation] = []
    red_flags = red_flag_codes or []

    summary = str(payload.get("summary_human", "")).strip()
    next_steps = str(payload.get("next_steps", "")).strip()
    disclaimer = str(payload.get("disclaimer", "")).strip()
    what_influenced = payload.get("what_influenced", [])
    questions = payload.get("questions_for_doctor", [])

    if not summary:
        violations.append(GuardrailViolation("EMPTY_SUMMARY", "Пустое поле summary_human."))

    if not isinstance(questions, list) or len(questions) < 3 or len(questions) > 8:
        violations.append(
            GuardrailViolation(
                "REQUIRE_QUESTIONS",
                "Список вопросов к врачу должен содержать от 3 до 8 пунктов.",
            )
        )

    if not disclaimer or not DISCLAIMER_PATTERN.search(disclaimer):
        violations.append(
            GuardrailViolation(
                "REQUIRE_DISCLAIMER",
                "Отсутствует обязательный дисклеймер.",
            )
        )

    full_text = "\n".join(
        [
            summary,
            next_steps,
            disclaimer,
            *(str(x) for x in (what_influenced if isinstance(what_influenced, list) else [])),
            *(str(x) for x in (questions if isinstance(questions, list) else [])),
        ]
    )
    violations.extend(_check_common_safety(full_text))

    is_red_flag = level == "red_flag" or len(red_flags) > 0
    if is_red_flag and not URGENCY_PATTERN.search(f"{summary}\n{next_steps}"):
        violations.append(
            GuardrailViolation(
                "RED_FLAG_URGENCY",
                "Для уровня red_flag отсутствует явная рекомендация срочного обращения к врачу.",
            )
        )

    return GuardrailReport(passed=len(violations) == 0, violations=violations)


def validate_diary_explanation(
    payload: dict[str, Any],
    *,
    has_flare: bool = False,
) -> GuardrailReport:
    """Проверяет ответ второй волны (персонализированное пояснение по дневнику симптомов)."""
    violations: list[GuardrailViolation] = []

    trend_summary = str(payload.get("trend_summary", "")).strip()
    highlights = payload.get("highlights", [])
    questions = payload.get("questions_for_visit", [])
    attention_note = str(payload.get("attention_note", "")).strip()
    disclaimer = str(payload.get("disclaimer", "")).strip()

    if not trend_summary:
        violations.append(GuardrailViolation("EMPTY_SUMMARY", "Пустое поле trend_summary."))

    if not isinstance(questions, list) or len(questions) < 2:
        violations.append(
            GuardrailViolation(
                "REQUIRE_QUESTIONS",
                "Список вопросов к визиту должен содержать минимум 2 пункта.",
            )
        )

    if not disclaimer or not DISCLAIMER_PATTERN.search(disclaimer):
        violations.append(
            GuardrailViolation(
                "REQUIRE_DISCLAIMER",
                "Отсутствует обязательный дисклеймер.",
            )
        )

    full_text = "\n".join(
        [
            trend_summary,
            attention_note,
            disclaimer,
            *(str(x) for x in (highlights if isinstance(highlights, list) else [])),
            *(str(x) for x in (questions if isinstance(questions, list) else [])),
        ]
    )
    violations.extend(_check_common_safety(full_text))

    if has_flare and not re.search(r"(?:обострен\w*|внепланов\w*|врач\w*|обрат\w*)", f"{trend_summary}\n{attention_note}", re.IGNORECASE):
        violations.append(
            GuardrailViolation(
                "FLARE_ATTENTION",
                "При отмеченном обострении в дневнике должно быть упоминание обсуждения с врачом.",
            )
        )

    return GuardrailReport(passed=len(violations) == 0, violations=violations)
