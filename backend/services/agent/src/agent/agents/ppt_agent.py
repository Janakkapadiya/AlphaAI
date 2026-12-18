"""PPT agent: writes a slide deck and returns it as a downloadable .pptx.

1. The LLM writes the deck as structure (slides with layouts, bullets, notes)
   through structured output.
2. python-pptx renders it (services/pptx_renderer.py; the team uses Node's pptxgenjs).
3. The file is stored in S3 under generated/<user_id>/..., and the answer links
   it as /api/agent/media/<key>, shown by the frontend as a file card.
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
from agent.services.pptx_renderer import DeckContent, render_pptx

logger = logging.getLogger(__name__)

PPTX_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

WRITE_PROMPT = """You are AlphaAI's presentation designer. The user wants a slide deck.

Write a clear, engaging deck:
- A strong title and a short subtitle. The title slide and a closing slide are added
  automatically, so don't include them in `slides`.
- 6 to 12 slides that tell a story: introduction, main points, examples, conclusion.
- Mix layouts: mostly "bullets" (3-6 short points, max ~18 words each), "two_column" for
  comparisons, an occasional "quote" for a key statement, and "section" dividers for longer decks.
- Slide text is plain; **bold** is allowed for key numbers or terms. No other markdown.
- Add 2-4 sentences of speaker notes to each slide.
- Never invent statistics, studies, customer stories or quotes from named people. Use
  well-known facts you are sure of, or phrase points generally. A "quote" slide must be a
  famous real quote with its real author, or a key statement with no author.
- `closing`: a short final line ("Thank you", a call to action, or a key takeaway).
- If the user asks to change a deck made earlier in this conversation, write the complete
  updated deck (its outline is in the conversation).
- `summary`: one or two friendly sentences for the chat about the deck."""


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
    return f"{slug or 'presentation'}.pptx"


def _size(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def _md(text: str) -> str:
    """Safe inside a markdown link text / title."""
    return text.replace("[", "(").replace("]", ")").replace('"', "'").replace("\n", " ").strip()


async def ppt_agent(state: AgentState) -> dict:
    llm = get_structured_model("ppt", DeckContent)
    try:
        deck = await llm.ainvoke(
            [
                SystemMessage(WRITE_PROMPT + _source_material(state)),
                *chat_memory.to_langchain(state.get("history", [])),
                HumanMessage(state["prompt"]),
            ]
        )
    except Exception:
        logger.exception("deck content generation failed")
        return {"ai_response": "Sorry, I couldn't write the presentation this time. Please try again."}
    if not deck or not deck.slides:
        return {"ai_response": "Sorry, I couldn't write the presentation this time. Please try again."}

    try:
        data, count = await run_in_threadpool(render_pptx, deck)
    except Exception:
        logger.exception("pptx rendering failed")
        return {"ai_response": "Sorry, the slides were written but building the PowerPoint file failed."}

    name = _file_name(deck.filename or deck.title)
    key = f"generated/{state.get('user_id', 'anonymous')}/{uuid.uuid4().hex}/{name}"
    try:
        await storage.put_file(key, data, PPTX_TYPE)
    except HTTPException as error:
        logger.warning("storing pptx failed: %s", error.detail)
        return {"ai_response": f"Sorry, the presentation was created but couldn't be saved ({error.detail})."}

    meta = f"{count} slides · {_size(len(data))}"
    outline = " · ".join(_md(s.title) for s in deck.slides)
    # The link (alone in its paragraph) becomes a file card in the frontend; the
    # outline lets follow-ups ("add a slide about costs") see the deck.
    return {
        "ai_response": (
            f"{deck.summary.strip() or 'Here is your presentation.'}\n\n"
            f'[{_md(deck.title)}](/api/agent/media/{key} "{meta}")\n\n'
            f"**Slides:** {outline}"
        )
    }
