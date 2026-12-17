"""Single-page, tagged screening report without guest identifiers or raw answers."""
import io
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfdoc import PDFArray, PDFDictionary, PDFName, PDFtrue
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

FONT = "DejaVuSans"
pdfmetrics.registerFont(TTFont(FONT, str(Path(__file__).resolve().parents[1] / "assets/fonts/DejaVuSans.ttf")))

LEVELS = {
    "low": ("Низкая настороженность", "#11613F", "#E9F7EF",
            "Если симптомы сохраняются или усиливаются, обсудите их с терапевтом."),
    "medium": ("Средняя настороженность", "#774100", "#FFF4D9",
               "Запишитесь к терапевту или ревматологу. На приёме расскажите, когда появились симптомы и как они менялись."),
    "high": ("Высокая настороженность", "#982436", "#FFF0F1",
             "Запишитесь к ревматологу как можно скорее. Если записаться сложно, обратитесь к терапевту."),
    "red_flag": ("Нужна срочная медицинская оценка", "#982436", "#FFF0F1",
                 "Обратитесь за срочной медицинской помощью."),
}
BLOCKS = {"A": "Блок А · Суставной синдром", "B": "Блок Б · Системные проявления",
          "G": "Блок Г · Факторы риска"}
INK = "#17273E"
MUTED = "#41516A"
ACCENT = "#244BB4"

DISCLAIMER = (
    "Результат скрининга носит исключительно информационный характер, "
    "не является медицинской услугой, не устанавливает диагноз и не заменяет "
    "очную консультацию врача."
)

NEXT_STEPS_BY_LEVEL = {
    "red_flag": (
        "Обратитесь к врачу (терапевту, дежурному врачу или ревматологу) "
        "в течение 24–48 часов. При резком усилении боли, нарастании отёка "
        "или высокой температуре обратитесь за неотложной медицинской помощью."
    ),
    "high": (
        "Рекомендуется запланировать очный визит к ревматологу или терапевту "
        "в ближайшее время (желательно в течение 1–2 недель). Возьмите с собой "
        "этот документ и результаты ранее выполненных анализов."
    ),
    "medium": (
        "Рекомендуется запланировать плановую консультацию к терапевту "
        "(при возможности — к ревматологу). До приёма полезно несколько дней "
        "отмечать выраженность боли и длительность утренней скованности."
    ),
    "low": (
        "Специальных срочных действий не требуется. Если дискомфорт сохранится "
        "или появятся новые симптомы (припухлость, скованность по утрам, "
        "повышение температуры), обратитесь к терапевту в плановом порядке."
    ),
}


def build_screening_pdf(
    *,
    level: str,
    total_score: int,
    block_scores: dict[str, int],
    red_flag_codes: list[str],
    created_at: str,
    summary_human: str | None = None,
    questions_for_doctor: list[str] | None = None,
    next_steps: str | None = None,
    disclaimer: str | None = None,
) -> bytes:
    output = io.BytesIO()
    canvas = Canvas(output, pagesize=A4, pdfVersion=(1, 7), lang="ru-RU", initialFontName=FONT)
    canvas.setTitle("Результат скрининга")
    canvas.setAuthor("РевмаПуть")
    width, height = A4
    left = 44
    inner = width - 2 * left

    # Associate each marked paragraph with the page and its logical reading order.
    doc = canvas._doc
    page = doc.thisPageRef()
    root = PDFDictionary({"Type": PDFName("StructTreeRoot")})
    root_ref = doc.Reference(root)
    doc.Catalog.StructTreeRoot = root_ref
    doc.Catalog.MarkInfo = PDFDictionary({"Marked": PDFtrue})
    elements = []

    def panel(top, size, color):
        canvas.addLiteral("/Artifact BMC")
        canvas.setFillColor(HexColor(color))
        canvas.roundRect(left, height - top - size, inner, size, 10, fill=1, stroke=0)
        canvas.addLiteral("EMC")

    def paragraph(text, top, size=13, color=INK, tag="P", inset=0):
        index = len(elements)
        elements.append(doc.Reference(PDFDictionary({
            "Type": PDFName("StructElem"), "S": PDFName(tag), "P": root_ref, "Pg": page, "K": index,
        })))
        canvas.addLiteral(f"/{tag} <</MCID {index}>> BDC")
        canvas.setFont(FONT, size)
        canvas.setFillColor(HexColor(color))
        for line in simpleSplit(text, FONT, size, inner - 2 * inset):
            canvas.drawString(left + inset, height - top, line)
            top += size * 1.5
        canvas.addLiteral("EMC")
        return top

    urgent = level == "red_flag" or bool(red_flag_codes)
    label, ink, surface, advice = LEVELS["red_flag" if urgent else level]

    paragraph("РевмаПуть", 56, 16, ACCENT)
    paragraph("Результат скрининга", 104, 26, INK, "H1")
    paragraph(f"Анкета завершена {created_at}", 132, 12, MUTED)

    panel(160, 90, surface)
    paragraph("Уровень настороженности", 192, 12, ink, "H2", 16)
    paragraph(label, 226, 19, ink, inset=16)

    # ML: пояснение человеческим языком (если есть)
    top = 300
    if summary_human and summary_human.strip():
        top = paragraph("Что это значит", top, 18, INK, "H2")
        top = paragraph(summary_human, top + 6, 12, INK) + 18

    top = paragraph("Что повлияло", top, 18, INK, "H2")
    if urgent:
        end = paragraph(
            "Один из ответов указал на симптом, который нужно срочно оценить очно. "
            "Анкета завершена досрочно, сумма баллов не рассчитывалась.",
            top + 6,
        )
    else:
        end = top + 2
        for code, title in BLOCKS.items():
            if code in block_scores:
                end = paragraph(f"{title} — {block_scores[code]}", end) + 12
        end = paragraph(f"Сумма баллов — {total_score}", end + 4, 15, ACCENT)

    # ML: вопросы к врачу (если есть)
    if questions_for_doctor:
        end = paragraph("Вопросы, которые стоит обсудить с врачом", end + 36, 18, INK, "H2")
        for q in questions_for_doctor:
            if not str(q).strip():
                continue
            end = paragraph(f"• {q}", end + 4, 12, INK) + 6
        end += 24

    end = paragraph("Что делать дальше", end + 36, 18, INK, "H2")
    paragraph(next_steps or advice, end + 6)

    panel(674, 114, "#F1F5FA")
    paragraph("Об анкете", 705, 14, INK, "H2", 16)
    paragraph(
        disclaimer or DISCLAIMER,
        732, 12, MUTED, inset=16,
    )

    root["K"] = PDFArray(elements)
    root["ParentTree"] = PDFDictionary({"Nums": PDFArray([0, PDFArray(elements)])})
    root["ParentTreeNextKey"] = 1
    canvas.showPage()
    pdf_page = doc.Pages.pages[0]
    pdf_page.__NoDefault__ = list(pdf_page.__NoDefault__) + ["StructParents"]
    pdf_page.StructParents = 0
    canvas.save()
    return output.getvalue()