"""Turns a structured document (title, sections, bullets, tables) into a PDF.

ReportLab is Python's closest match to Node's pdfkit (which the team's tutorial uses):
PDFs built in code, with automatic text wrapping and page breaks.
"""

import re
from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from pydantic import BaseModel, Field
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# ---------------------------------------------------------------- document shape


class PdfTable(BaseModel):
    columns: list[str] = Field(description="Column headers")
    rows: list[list[str]] = Field(description="Rows; each has one value per column")


class PdfSection(BaseModel):
    heading: str
    paragraphs: list[str] = Field(default_factory=list, description="Body paragraphs (plain text, **bold** allowed)")
    bullets: list[str] = Field(default_factory=list, description="Optional bullet points")
    table: PdfTable | None = Field(default=None, description="Optional table for tabular data")


class PdfDocument(BaseModel):
    # optional: models sometimes leave these out, and providers that validate the
    # schema (Groq) then reject the whole answer. We fall back to the title.
    filename: str = Field(default="", description="Short file name in kebab-case, no extension, e.g. 'react-study-guide'")
    title: str
    subtitle: str | None = Field(default=None, description="Optional one-line subtitle")
    summary: str = Field(default="", description="One or two sentences for the chat, describing the PDF")
    sections: list[PdfSection]


# ---------------------------------------------------------------- styles

VIOLET = colors.HexColor("#6d28d9")
VIOLET_DARK = colors.HexColor("#4c1d95")
VIOLET_LIGHT = colors.HexColor("#ede9fe")
TEXT = colors.HexColor("#1f2937")
MUTED = colors.HexColor("#6b7280")
LINE = colors.HexColor("#e5e7eb")

TITLE = ParagraphStyle(
    "Title", fontName="Helvetica-Bold", fontSize=22, leading=27, textColor=colors.white,
    backColor=VIOLET, borderPadding=(16, 16, 16, 16), spaceAfter=22, alignment=TA_LEFT,
)
SUBTITLE = ParagraphStyle("Subtitle", fontName="Helvetica", fontSize=11, leading=15, textColor=MUTED, spaceAfter=18)
HEADING = ParagraphStyle(
    "Heading", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=VIOLET_DARK, spaceBefore=14, spaceAfter=6
)
BODY = ParagraphStyle("Body", fontName="Helvetica", fontSize=10.5, leading=15, textColor=TEXT, spaceAfter=7)
CELL = ParagraphStyle("Cell", fontName="Helvetica", fontSize=9.5, leading=12.5, textColor=TEXT)
CELL_HEAD = ParagraphStyle("CellHead", parent=CELL, fontName="Helvetica-Bold", textColor=VIOLET_DARK)

# ---------------------------------------------------------------- text

# The built-in PDF fonts only cover Western European text (cp1252). Map the usual
# extra characters to look-alikes; anything else becomes "?" instead of a black box.
REPLACEMENTS = {
    "\u202f": " ", "\u00a0": " ", "\u2007": " ", "\u2009": " ", "\u2011": "-", "\u2212": "-",
    "\u2192": "->", "\u2190": "<-", "\u21d2": "=>", "\u2264": "<=", "\u2265": ">=", "\u2260": "!=",
    "\u2248": "~", "\u2713": "v", "\u2714": "v", "\u2717": "x", "\u2022": "\u2022",
}
_BOLD = re.compile(r"\*\*(.+?)\*\*")


def _clean(text: str) -> str:
    text = "".join(REPLACEMENTS.get(ch, ch) for ch in text)
    return text.encode("cp1252", errors="replace").decode("cp1252")


def _markup(text: str) -> str:
    """Plain text (+ **bold**) -> safe ReportLab paragraph markup."""
    return _BOLD.sub(r"<b>\1</b>", escape(_clean(text.strip())))


# ---------------------------------------------------------------- pages


def _decorate(title: str):
    def draw(canvas, doc):
        canvas.saveState()
        width, _ = A4
        canvas.setStrokeColor(LINE)
        canvas.line(doc.leftMargin, 1.5 * cm, width - doc.rightMargin, 1.5 * cm)
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(doc.leftMargin, 1.05 * cm, _clean(f"AlphaAI  \u00b7  {title}")[:90])
        canvas.drawRightString(width - doc.rightMargin, 1.05 * cm, f"Page {doc.page}")
        canvas.restoreState()

    return draw


def _table(table: PdfTable, width: float) -> Table:
    n = max(1, len(table.columns))
    data = [[Paragraph(_markup(c), CELL_HEAD) for c in table.columns]]
    for row in table.rows:
        cells = (row + [""] * n)[:n]  # pad/trim to the column count
        data.append([Paragraph(_markup(str(c)), CELL) for c in cells])
    t = Table(data, colWidths=[width / n] * n, repeatRows=1, hAlign="LEFT")
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), VIOLET_LIGHT),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fafafa")]),
                ("GRID", (0, 0), (-1, -1), 0.5, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return t


def render_pdf(document: PdfDocument) -> tuple[bytes, int]:
    """(PDF bytes, number of pages)."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2.2 * cm,
        title=_clean(document.title), author="AlphaAI", creator="AlphaAI",
    )
    story: list = [Paragraph(_markup(document.title), TITLE)]
    subtitle = document.subtitle.strip() if document.subtitle else ""
    story.append(Paragraph(_markup(f"{subtitle}  \u00b7  {date.today():%d %B %Y}" if subtitle else f"{date.today():%d %B %Y}"), SUBTITLE))

    for section in document.sections:
        story.append(Paragraph(_markup(section.heading), HEADING))
        for text in section.paragraphs:
            if text.strip():
                story.append(Paragraph(_markup(text), BODY))
        bullets = [b for b in section.bullets if b.strip()]
        if bullets:
            story.append(
                ListFlowable(
                    [ListItem(Paragraph(_markup(b), BODY), leftIndent=14) for b in bullets],
                    bulletType="bullet", start="\u2022", bulletColor=VIOLET, leftIndent=14, spaceAfter=6,
                )
            )
        if section.table and section.table.columns:
            story.append(Spacer(1, 4))
            story.append(_table(section.table, doc.width))
            story.append(Spacer(1, 8))

    decorate = _decorate(document.title)
    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue(), doc.page
