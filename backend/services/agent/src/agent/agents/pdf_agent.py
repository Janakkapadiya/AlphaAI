"""PDF agent: writes a document and returns it as a downloadable PDF.

1. The LLM writes the content as structure (title, sections, paragraphs,
   bullets, tables) through structured output.
2. ReportLab renders it (services/pdf_renderer.py; the team uses Node's pdfkit).
3. The PDF is stored in S3 under generated/<user_id>/..., and the answer links
   it as /api/agent/media/<key> (owner check + fresh presigned URL), which the
   frontend shows as a PDF card with Open / Download.
"""

import logging
import re
import uuid

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import HumanMessage, SystemMessage

from agent.config import get_structured_model
from agent.graph.state import AgentState
from agent.memory import chat_memory
from agent.services import storage
from agent.services.pdf_renderer import PdfDocument, render_pdf

logger = logging.getLogger(__name__)

WRITE_PROMPT = """You are AlphaAI's document writer. The user wants a PDF document
(report, guide, notes, resume, letter, plan, summary, cheat sheet, ...).

Write the complete document content:
- A clear title, and a subtitle if useful.
- 3 to 8 well-organised sections with real, specific, useful content (not placeholders).
- Paragraphs are plain text; **bold** is allowed. No other markdown, no headings inside paragraphs.
- Use bullets for lists and a table when data is naturally tabular (schedules, comparisons, prices).
- Never invent statistics, studies, quotes or named sources. Use well-known facts you are
  sure of, or phrase points generally; use clearly labelled placeholders (e.g. [Your Name])
  for personal details the user didn't give.
- If the user asks to change a PDF made earlier in this conversation, write the complete updated
  document (its outline is in the conversation).
- `summary`: one or two friendly sentences for the chat about what the PDF contains."""


def _source_material(state: AgentState) -> str:
    """Passages of the user's uploaded PDFs (RAG), e.g. for "make this into slides"."""
    chunks = state.get("doc_chunks") or []
    if not chunks:
        return ""
    excerpts = "\n\n".join(f"[{c['file_name']}, p. {c['page']}]\n{c['text']}" for c in chunks)
    return (
        "\n\nThe user has uploaded documents. If the request is about them, base the content on "
        f"these excerpts (don't invent beyond them):\n\n{excerpts}"
    )


def _file_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60]
    return f"{slug or 'document'}.pdf"


def _size(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def _md(text: str) -> str:
    """Safe inside a markdown link text / title."""
    return text.replace("[", "(").replace("]", ")").replace('"', "'").replace("\n", " ").strip()


async def pdf_agent(state: AgentState) -> dict:
    llm = get_structured_model("pdf", PdfDocument)
    try:
        document = await llm.ainvoke(
            [
                SystemMessage(WRITE_PROMPT + _source_material(state)),
                *chat_memory.to_langchain(state.get("history", [])),
                HumanMessage(state["prompt"]),
            ]
        )
    except Exception:
        logger.exception("pdf content generation failed")
        return {"ai_response": "Sorry, I couldn't write the document this time. Please try again."}
    if not document or not document.sections:
        return {"ai_response": "Sorry, I couldn't write the document this time. Please try again."}

    try:
        data, pages = await run_in_threadpool(render_pdf, document)
    except Exception:
        logger.exception("pdf rendering failed")
        return {"ai_response": "Sorry, the document was written but turning it into a PDF failed."}

    name = _file_name(document.filename or document.title)
    key = f"generated/{state.get('user_id', 'anonymous')}/{uuid.uuid4().hex}/{name}"
    try:
        await storage.put_file(key, data, "application/pdf")
    except HTTPException as error:
        logger.warning("storing pdf failed: %s", error.detail)
        return {"ai_response": f"Sorry, the PDF was created but couldn't be saved ({error.detail})."}

    meta = f"{pages} page{'s' if pages != 1 else ''} · {_size(len(data))}"
    contents = " · ".join(_md(s.heading) for s in document.sections)
    # The link (alone in its paragraph) becomes a PDF card in the frontend; the
    # contents line also lets follow-ups ("add a section on X") see the outline.
    return {
        "ai_response": (
            f"{document.summary.strip() or 'Here is your PDF.'}\n\n"
            f'[{_md(document.title)}](/api/agent/media/{key} "{meta}")\n\n'
            f"**Contents:** {contents}"
        )
    }
