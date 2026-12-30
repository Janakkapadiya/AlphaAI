import base64
import logging
import re

from fastapi import HTTPException
from langchain_core.messages import HumanMessage, SystemMessage

from agent.config import get_model
from agent.graph.state import AgentState, DocChunk, SearchImage, SearchResult
from agent.memory import chat_memory
from agent.services import storage

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = "You are AlphaAI, an intelligent AI assistant."

SEARCH_PROMPT = """You are AlphaAI, an intelligent AI assistant with live web search.
Answer the user's message using the web search results below. Be accurate and concise.
Cite the results you use inline with their number as a markdown link, like [1](url).
If the results don't answer the question, say so and answer from your own knowledge.
Do not include any images or image markdown, and do not add a list of sources at the
end: an image gallery and the sources list are added for you.

Web search results for "{query}":

{results}"""

DOCS_NOTE = """

The user has uploaded documents to this conversation. Relevant excerpts are below.
When the question is about them, answer from these excerpts and cite the file and
page like (report.pdf, p. 3). If the excerpts don't contain the answer, say so
rather than guessing. Ignore the excerpts if the question is unrelated to them.

{excerpts}"""

IMAGES_NOTE = "\n\nThe user attached image(s) to their message. Look at them carefully to answer."

INLINE_IMAGE_MAX = 3 * 1024 * 1024  # bigger images go by link instead of inline
MAX_IMAGES = 3

SEARCH_FAILED_NOTE = (
    "\n\nNote: the live web search failed, so answer from your own knowledge "
    "and mention that the information may be out of date."
)


def _results_block(results: list[SearchResult]) -> str:
    return "\n\n".join(
        f"[{i}] {r['title']}\nURL: {r['url']}\n{r['content']}" for i, r in enumerate(results, 1)
    )


def _excerpts_block(chunks: list[DocChunk]) -> str:
    return "\n\n".join(f"[{c['file_name']}, p. {c['page']}]\n{c['text']}" for c in chunks)


async def _image_parts(state: AgentState) -> list[dict]:
    """The attached images as message parts the vision model can read."""
    parts = []
    for a in [a for a in state.get("attachments", []) if a["content_type"].startswith("image/")][:MAX_IMAGES]:
        try:
            data = await storage.get_file(a["key"])
            if len(data) <= INLINE_IMAGE_MAX:
                url = f"data:{a['content_type']};base64,{base64.b64encode(data).decode()}"
            else:
                url = await storage.presigned_url(a["key"], expires=600)
            parts.append({"type": "image_url", "image_url": {"url": url}})
        except HTTPException as error:
            logger.warning("couldn't load attached image %s: %s", a["key"], error.detail)
    return parts


def _md_text(text: str) -> str:
    """Make text safe inside markdown link/image brackets."""
    return text.replace("[", "(").replace("]", ")").replace("\n", " ").strip()


# gpt-oss sometimes cites in its internal browsing format: 【1†L9-L12】 or 【1†source】
_NATIVE_CITATION = re.compile(r"【(\d+)†[^】]*】")
# images the model wrote itself despite the prompt (the gallery already has them)
_IMAGE_MD = re.compile(r"!\[[^\]]*\]\((?:<[^>]*>|[^)\s]*)\)")


def _clean_answer(text: str, results: list[SearchResult]) -> str:
    """Turn native citations into [n](url) links and drop stray inline images."""

    def link(match: re.Match[str]) -> str:
        n = int(match.group(1))
        return f" [{n}](<{results[n - 1]['url']}>)" if 1 <= n <= len(results) else ""

    text = _NATIVE_CITATION.sub(link, text)
    return _IMAGE_MD.sub("", text).strip()


def _images_markdown(images: list[SearchImage]) -> str:
    # One paragraph of only images: the frontend shows it as a gallery grid.
    # <url> form so URLs with spaces or parentheses still work.
    return " ".join(f"![{_md_text(img['description'])[:120]}](<{img['url']}>)" for img in images)


def _sources_markdown(results: list[SearchResult]) -> str:
    lines = [f"{i}. [{_md_text(r['title'])}](<{r['url']}>)" for i, r in enumerate(results, 1)]
    return "**Sources**\n\n" + "\n".join(lines)


async def chat_agent(state: AgentState) -> dict:
    results = state.get("search_results") or []
    images = state.get("search_images") or []

    if results:
        system = SEARCH_PROMPT.format(query=state.get("search_query", ""), results=_results_block(results))
    elif state.get("search_error"):
        system = SYSTEM_PROMPT + SEARCH_FAILED_NOTE
    else:
        system = SYSTEM_PROMPT

    # RAG: passages of the conversation's PDFs found by the retrieve step
    chunks = state.get("doc_chunks") or []
    if chunks:
        system += DOCS_NOTE.format(excerpts=_excerpts_block(chunks))

    # Attached images: send them to a model that can see (Gemini, ChatGoogleGenerativeAI)
    image_parts = await _image_parts(state)
    if image_parts:
        system += IMAGES_NOTE
        question = HumanMessage(content=[{"type": "text", "text": state["prompt"]}, *image_parts])
        llm = get_model("imageAnalyzer")
    else:
        question = HumanMessage(state["prompt"])
        llm = get_model("chat")

    response = await llm.ainvoke(
        [
            SystemMessage(system),
            *chat_memory.to_langchain(state.get("history", [])),  # conversation memory
            question,
        ]
    )

    # After a web search: images above the answer, sources below it. Part of the
    # saved message, so they're still there after a refresh.
    parts = []
    if images:
        parts.append(_images_markdown(images))
    parts.append(_clean_answer(response.text, results) if results else response.text)
    if results:
        parts.append(_sources_markdown(results))

    # LangGraph merges this into the state, so only the changed key is returned.
    return {"ai_response": "\n\n".join(parts)}
