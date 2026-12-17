from __future__ import annotations

import io
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
FONT_PATH = FONT_DIR / "DejaVuSans.ttf"
FONT_NAME = "DejaVuSans"

DISCLAIMER = (
    "Результат скрининга носит исключительно информационный характер, "
    "не является медицинской услугой, не устанавливает диагноз и не заменяет "
    "очную консультацию врача."
)

LEVEL_LABELS = {
    "low": "Низкая настороженность",
    "medium": "Средняя настороженность",
    "high": "Высокая настороженность",
    "red_flag": "Требуется срочная консультация",
}

BLOCK_LABELS = {
    "A": "Блок А — суставной синдром",
    "А": "Блок А — суставной синдром",
    "Б": "Блок Б — системные проявления",
    "Г": "Блок Г — факторы риска",
}

LEVEL_COLORS = {
    "low": colors.HexColor("#2e7d32"),
    "medium": colors.HexColor("#f9a825"),
    "high": colors.HexColor("#ef6c00"),
    "red_flag": colors.HexColor("#c62828"),
}


def _register_font() -> str:
    """Регистрирует DejaVuSans; если файла нет — возвращает Helvetica (без кириллицы)."""
    if FONT_NAME in pdfmetrics.getRegisteredFontNames():
        return FONT_NAME
    if FONT_PATH.is_file():
        pdfmetrics.registerFont(TTFont(FONT_NAME, str(FONT_PATH)))
        return FONT_NAME
    return "Helvetica"


def build_screening_pdf(
    *,
    session_token: str,
    level: str,
    total_score: int,
    block_scores: dict[str, int],
    red_flag_codes: list[str],
    weights_version: str,
    created_at: str,
) -> bytes:
    """Возвращает PDF-байты с результатом скрининга."""
    font = _register_font()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="Результат скрининга",
        author="РевмаПуть",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleRu", parent=styles["Title"], fontName=font, fontSize=18, leading=22,
    )
    h2_style = ParagraphStyle(
        "H2Ru", parent=styles["Heading2"], fontName=font, fontSize=13, leading=16,
        spaceBefore=10, spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "BodyRu", parent=styles["BodyText"], fontName=font, fontSize=10.5, leading=14,
        alignment=TA_LEFT,
    )
    small_style = ParagraphStyle(
        "SmallRu", parent=body_style, fontSize=9, leading=12, textColor=colors.grey,
    )
    level_style = ParagraphStyle(
        "LevelRu", parent=body_style, fontSize=15, leading=18, spaceAfter=4,
        textColor=LEVEL_COLORS.get(level, colors.black),
    )

    story: list = []

    # Заголовок
    story.append(Paragraph("Результат скрининга", title_style))
    story.append(Paragraph(f"РевмаПуть · сессия {session_token[:8]}…", small_style))
    story.append(Paragraph(f"Дата формирования: {created_at}", small_style))
    story.append(Spacer(1, 8 * mm))

    # Уровень настороженности
    story.append(Paragraph("Уровень настороженности", h2_style))
    story.append(Paragraph(LEVEL_LABELS.get(level, level), level_style))

    if level == "red_flag" and red_flag_codes:
        flags = ", ".join(red_flag_codes)
        story.append(Paragraph(
            f"<b>Сработали красные флаги:</b> {flags}. "
            "Рекомендуется обратиться к врачу в течение 24–48 часов.",
            body_style,
        ))
    else:
        story.append(Paragraph(
            f"Сумма баллов по блокам А, Б, Г: <b>{total_score}</b>. "
            f"Версия весов: {weights_version}.",
            body_style,
        ))
    story.append(Spacer(1, 6 * mm))

    # Разбивка «что повлияло»
    if block_scores:
        story.append(Paragraph("Что повлияло на результат", h2_style))
        rows = [["Блок", "Баллы"]]
        for code, score in block_scores.items():
            rows.append([BLOCK_LABELS.get(code, f"Блок {code}"), str(score)])
        if level != "red_flag":
            rows.append(["Итого", str(total_score)])

        table = Table(rows, colWidths=[120 * mm, 30 * mm])
        table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), font),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(table)
        story.append(Spacer(1, 6 * mm))

    # Что дальше
    story.append(Paragraph("Что делать дальше", h2_style))
    if level == "red_flag":
        next_steps = (
            "Обратитесь к врачу (терапевту, дежурному врачу или ревматологу) "
            "в течение 24–48 часов. При резком усилении боли, нарастании отёка "
            "или высокой температуре обратитесь за неотложной медицинской помощью."
        )
    elif level == "high":
        next_steps = (
            "Рекомендуется запланировать очный визит к ревматологу или терапевту "
            "в ближайшее время (желательно в течение 1–2 недель). Возьмите с собой "
            "этот документ и результаты ранее выполненных анализов."
        )
    elif level == "medium":
        next_steps = (
            "Рекомендуется запланировать плановую консультацию к терапевту "
            "(при возможности — к ревматологу). До приёма полезно несколько дней "
            "отмечать выраженность боли и длительность утренней скованности."
        )
    else:
        next_steps = (
            "Специальных срочных действий не требуется. Если дискомфорт сохранится "
            "или появятся новые симптомы (припухлость, скованность по утрам, "
            "повышение температуры), обратитесь к терапевту в плановом порядке."
        )
    story.append(Paragraph(next_steps, body_style))
    story.append(Spacer(1, 8 * mm))

    # Дисклеймер
    story.append(Paragraph("Дисклеймер", h2_style))
    story.append(Paragraph(DISCLAIMER, small_style))

    doc.build(story)
    return buffer.getvalue()