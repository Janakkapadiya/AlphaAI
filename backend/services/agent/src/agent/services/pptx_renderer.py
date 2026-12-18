"""Turns a structured deck (title + slides) into a .pptx file.

python-pptx is Python's closest match to Node's pptxgenjs (which the team's
tutorial uses): PowerPoint files built in code, opened in PowerPoint, Keynote or
Google Slides.
"""

import re
from io import BytesIO
from typing import Literal

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt
from pydantic import BaseModel, Field

# ---------------------------------------------------------------- deck shape


class SlideContent(BaseModel):
    layout: Literal["bullets", "two_column", "quote", "section"] = Field(
        description="bullets: title + 3-6 bullets. two_column: compare/contrast. "
        "quote: one memorable quote or key statement. section: divider between parts."
    )
    title: str
    bullets: list[str] = Field(default_factory=list, description="bullets layout: 3-6 short points (max ~18 words each)")
    left_heading: str = ""
    left_bullets: list[str] = Field(default_factory=list, description="two_column: 2-5 points")
    right_heading: str = ""
    right_bullets: list[str] = Field(default_factory=list, description="two_column: 2-5 points")
    quote: str = Field(default="", description="quote layout: the quote or key statement")
    quote_author: str = ""
    notes: str = Field(default="", description="Speaker notes for this slide (2-4 sentences)")


class DeckContent(BaseModel):
    # optional: models sometimes leave these out, and providers that validate the
    # schema (Groq) then reject the whole answer. We fall back to the title.
    filename: str = Field(default="", description="Short file name in kebab-case, no extension")
    title: str
    subtitle: str = ""
    summary: str = Field(default="", description="One or two sentences for the chat, describing the deck")
    slides: list[SlideContent] = Field(description="6 to 12 slides (the title slide is added automatically)")
    closing: str = Field(default="Thank you", description="Text for the final slide, e.g. 'Thank you' or a call to action")


# ---------------------------------------------------------------- design

W, H = Inches(13.333), Inches(7.5)  # 16:9
DARK = RGBColor(0x1E, 0x1B, 0x4B)
VIOLET = RGBColor(0x6D, 0x28, 0xD9)
VIOLET_SOFT = RGBColor(0xC4, 0xB5, 0xFD)
CARD = RGBColor(0xF5, 0xF3, 0xFF)
TEXT = RGBColor(0x1F, 0x29, 0x37)
MUTED = RGBColor(0x6B, 0x72, 0x80)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = "Segoe UI"  # falls back to the viewer's default sans-serif if missing

_BOLD = re.compile(r"(\*\*.+?\*\*)")


def _clean(text: str) -> str:
    return text.replace("\u202f", " ").replace("\u2011", "-").strip()


def _background(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _rect(slide, x, y, w, h, color: RGBColor, shape=MSO_SHAPE.RECTANGLE):
    box = slide.shapes.add_shape(shape, x, y, w, h)
    box.fill.solid()
    box.fill.fore_color.rgb = color
    box.line.fill.background()  # no outline
    box.shadow.inherit = False
    return box


def _textbox(slide, x, y, w, h, anchor=MSO_ANCHOR.TOP):
    frame = slide.shapes.add_textbox(x, y, w, h).text_frame
    frame.word_wrap = True
    frame.vertical_anchor = anchor
    frame.margin_left = frame.margin_right = Inches(0.05)
    return frame


def _runs(paragraph, text: str, size: float, color: RGBColor, bold=False, italic=False, font=FONT) -> None:
    """Text with **bold** segments as separate runs."""
    for part in _BOLD.split(_clean(text)):
        if not part:
            continue
        is_bold = part.startswith("**") and part.endswith("**") and len(part) > 4
        run = paragraph.add_run()
        run.text = part[2:-2] if is_bold else part
        run.font.name, run.font.size, run.font.color.rgb = font, Pt(size), color
        run.font.bold, run.font.italic = bold or is_bold, italic


def _write(frame, text: str, size: float, color: RGBColor, bold=False, italic=False, align=PP_ALIGN.LEFT, font=FONT) -> None:
    p = frame.paragraphs[0]
    p.alignment = align
    _runs(p, text, size, color, bold, italic, font)


def _bullet_format(paragraph, size: float) -> None:
    """A real PowerPoint bullet (violet dot) with a hanging indent, so wrapped
    lines line up with the text. python-pptx has no API for this, so set the
    paragraph XML directly. (Must run after space_after: a:pPr children are ordered.)"""
    indent = int(Pt(size * 1.1))
    pPr = paragraph._p.get_or_add_pPr()
    pPr.set("marL", str(indent))
    pPr.set("indent", str(-indent))
    bu_clr = pPr.makeelement(qn("a:buClr"), {})
    bu_clr.append(bu_clr.makeelement(qn("a:srgbClr"), {"val": str(VIOLET)}))
    pPr.append(bu_clr)
    pPr.append(pPr.makeelement(qn("a:buSzPct"), {"val": "70000"}))  # dot at 70% of text size
    pPr.append(pPr.makeelement(qn("a:buFont"), {"typeface": "Arial"}))
    pPr.append(pPr.makeelement(qn("a:buChar"), {"char": "\u25cf"}))


def _bullets(frame, items: list[str], size: float) -> None:
    first = True
    for item in [i for i in items if i.strip()]:
        p = frame.paragraphs[0] if first else frame.add_paragraph()
        first = False
        p.space_after = Pt(size * 0.6)
        _bullet_format(p, size)
        _runs(p, item, size, TEXT)


def _fit(items: list[str], base: float, roomy: int, tight: int) -> float:
    """Smaller text for longer content, so it stays inside the slide."""
    chars = sum(len(i) for i in items)
    return base if chars <= roomy else base - 3 if chars <= tight else base - 5


def _footer(slide, deck_title: str, number: int) -> None:
    _write(_textbox(slide, Inches(0.6), H - Inches(0.55), Inches(9), Inches(0.35)), deck_title, 10, MUTED)
    _write(_textbox(slide, W - Inches(1.6), H - Inches(0.55), Inches(1), Inches(0.35)), str(number), 10, MUTED, align=PP_ALIGN.RIGHT)


def _title(slide, text: str) -> None:
    _rect(slide, Inches(0.6), Inches(0.62), Inches(0.12), Inches(0.62), VIOLET)
    _write(_textbox(slide, Inches(0.9), Inches(0.5), W - Inches(1.6), Inches(0.9), MSO_ANCHOR.MIDDLE), text, 30, TEXT, bold=True)


# ---------------------------------------------------------------- slides


def _title_slide(prs, deck: DeckContent) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    _background(slide, DARK)
    _rect(slide, 0, 0, Inches(0.35), H, VIOLET)
    _write(_textbox(slide, Inches(1.2), Inches(2.3), W - Inches(2.4), Inches(1.9), MSO_ANCHOR.BOTTOM), deck.title, 46, WHITE, bold=True)
    if deck.subtitle:
        _write(_textbox(slide, Inches(1.2), Inches(4.35), W - Inches(2.4), Inches(1)), deck.subtitle, 22, VIOLET_SOFT)
    _write(_textbox(slide, Inches(1.2), H - Inches(0.9), Inches(6), Inches(0.4)), "Made with AlphaAI", 12, VIOLET_SOFT)


def _content_slide(prs, deck: DeckContent, content: SlideContent, number: int) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    if content.layout == "section":
        _background(slide, VIOLET)
        _write(_textbox(slide, Inches(1.2), Inches(2.6), W - Inches(2.4), Inches(2.2), MSO_ANCHOR.MIDDLE), content.title, 40, WHITE, bold=True)
    elif content.layout == "quote":
        _background(slide, WHITE)
        _write(_textbox(slide, Inches(0.9), Inches(0.9), Inches(1.5), Inches(1.5)), "\u201c", 120, VIOLET_SOFT, bold=True, font="Georgia")
        quote = (content.quote or content.title).strip().strip('"\u201c\u201d').strip()  # the slide adds its own quote mark
        _write(_textbox(slide, Inches(1.6), Inches(2.0), W - Inches(3.2), Inches(3), MSO_ANCHOR.MIDDLE),
               quote, 32 if len(quote) < 160 else 26, TEXT, italic=True)
        if content.quote_author.strip().lower() not in ("", "unknown", "anonymous", "n/a", "none"):
            _write(_textbox(slide, Inches(1.6), Inches(5.2), W - Inches(3.2), Inches(0.6)), f"\u2014 {content.quote_author}", 18, MUTED)
        _footer(slide, deck.title, number)
    elif content.layout == "two_column":
        _background(slide, WHITE)
        _title(slide, content.title)
        col_w, top, col_h = (W - Inches(1.2) - Inches(0.4)) / 2, Inches(1.75), Inches(5.0)
        size = _fit(content.left_bullets + content.right_bullets, 18, 360, 600)
        for i, (heading, items) in enumerate(
            [(content.left_heading, content.left_bullets), (content.right_heading, content.right_bullets)]
        ):
            x = Inches(0.6) + i * (col_w + Inches(0.4))
            _rect(slide, x, top, col_w, col_h, CARD, MSO_SHAPE.ROUNDED_RECTANGLE).adjustments[0] = 0.06
            if heading:
                _write(_textbox(slide, x + Inches(0.35), top + Inches(0.3), col_w - Inches(0.7), Inches(0.6)), heading, 20, VIOLET, bold=True)
            _bullets(_textbox(slide, x + Inches(0.35), top + Inches(1.0), col_w - Inches(0.7), col_h - Inches(1.2)), items, size)
        _footer(slide, deck.title, number)
    else:  # bullets
        _background(slide, WHITE)
        _title(slide, content.title)
        size = _fit(content.bullets, 22, 320, 520)
        _bullets(_textbox(slide, Inches(0.9), Inches(1.75), W - Inches(1.8), Inches(5.0)), content.bullets, size)
        _footer(slide, deck.title, number)

    if content.notes.strip():
        slide.notes_slide.notes_text_frame.text = _clean(content.notes)


def _closing_slide(prs, deck: DeckContent) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _background(slide, DARK)
    _rect(slide, 0, 0, Inches(0.35), H, VIOLET)
    _write(_textbox(slide, Inches(1.2), Inches(2.6), W - Inches(2.4), Inches(2.2), MSO_ANCHOR.MIDDLE),
           deck.closing or "Thank you", 44, WHITE, bold=True)


def render_pptx(deck: DeckContent) -> tuple[bytes, int]:
    """(pptx bytes, number of slides)."""
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(W), Emu(H)
    prs.core_properties.title = _clean(deck.title)
    prs.core_properties.author = "AlphaAI"

    _title_slide(prs, deck)
    for number, content in enumerate(deck.slides, start=2):
        _content_slide(prs, deck, content, number)
    _closing_slide(prs, deck)

    buffer = BytesIO()
    prs.save(buffer)
    return buffer.getvalue(), len(prs.slides)
