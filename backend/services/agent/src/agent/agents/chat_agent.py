import re

from langchain_core.messages import HumanMessage, SystemMessage

from agent.config import get_model
from agent.graph.state import AgentState, SearchImage, SearchResult
from agent.memory import chat_memory

SYSTEM_PROMPT = "You are AlphaAI, an intelligent AI assistant."

SEARCH_PROMPT = """You are AlphaAI, an intelligent AI assistant with live web search.
Answer the user's message using the web search results below. Be accurate and concise.
Cite the results you use inline with their number as a markdown link, like [1](url).
If the results don't answer the question, say so and answer from your own knowledge.
Do not include any images or image markdown, and do not add a list of sources at the
end: an image gallery and the sources list are added for you.

Web search results for "{query}":

{results}"""

SEARCH_FAILED_NOTE = (
    "\n\nNote: the live web search failed, so answer from your own knowledge "
    "and mention that the information may be out of date."
)


def _results_block(results: list[SearchResult]) -> str:
    return "\n\n".join(
        f"[{i}] {r['title']}\nURL: {r['url']}\n{r['content']}" for i, r in enumerate(results, 1)
    )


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

    llm = get_model("chat")
    response = await llm.ainvoke(
        [
            SystemMessage(system),
            *chat_memory.to_langchain(state.get("history", [])),  # conversation memory
            HumanMessage(state["prompt"]),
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

    # LangGraph merges this into the state (no need for the team's `...state`).
    return {"ai_response": "\n\n".join(parts)}
