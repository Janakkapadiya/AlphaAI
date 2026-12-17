"""Search agent: finds web pages and images with Tavily.

It doesn't write the answer itself: the graph sends search -> chat, and the
chat agent answers from `search_results` / `search_images` (with sources).
"""

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from tavily import AsyncTavilyClient

from agent.config import get_model, settings
from agent.graph.state import AgentState, SearchImage, SearchResult

logger = logging.getLogger(__name__)

MAX_RESULTS = 5
MAX_IMAGES = 4
SNIPPET_CHARS = 1500  # per result, keeps the chat agent's prompt small

QUERY_PROMPT = """Rewrite the user's latest message as a short, standalone web search query.
Use the conversation only to resolve references like "it", "that" or "what about yesterday".
Reply with the query only, no quotes or explanation."""

_client: AsyncTavilyClient | None = None


def _tavily() -> AsyncTavilyClient:
    """One client for the whole service (created on first use)."""
    global _client
    if _client is None:
        key = settings.tavily_api_key.get_secret_value() if settings.tavily_api_key else None
        _client = AsyncTavilyClient(api_key=key)
    return _client


async def _search_query(state: AgentState) -> str:
    """The prompt itself, or (for follow-ups) a standalone query written by the LLM."""
    prompt = state["prompt"]
    history = state.get("history", [])[-4:]
    if not history:
        return prompt
    recap = "\n".join(f"{m['role']}: {m['content'][:300]}" for m in history)
    try:
        res = await get_model("search").ainvoke(
            [SystemMessage(QUERY_PROMPT), HumanMessage(f"Conversation:\n{recap}\n\nLatest message: {prompt}")]
        )
        query = res.text.strip().strip('"')
        return query or prompt
    except Exception:
        logger.exception("query rewrite failed, searching the prompt as-is")
        return prompt


def _images(raw: list) -> list[SearchImage]:
    """Tavily returns plain URLs, or {url, description} with include_image_descriptions."""
    images: list[SearchImage] = []
    for item in raw:
        if isinstance(item, str):
            images.append({"url": item, "description": ""})
        elif isinstance(item, dict) and item.get("url"):
            images.append({"url": item["url"], "description": item.get("description") or ""})
    return images[:MAX_IMAGES]


async def search_agent(state: AgentState) -> dict:
    query = await _search_query(state)
    try:
        response = await _tavily().search(
            query,
            max_results=MAX_RESULTS,
            search_depth="basic",
            include_images=True,
            include_image_descriptions=True,  # passed through to the API
        )
    except Exception as error:
        # Don't fail the whole request: chat answers without web results.
        logger.exception("tavily search failed")
        return {"search_query": query, "search_results": [], "search_images": [], "search_error": str(error)}

    results: list[SearchResult] = [
        {
            "title": r.get("title") or r.get("url", ""),
            "url": r["url"],
            "content": (r.get("content") or "")[:SNIPPET_CHARS],
        }
        for r in response.get("results", [])
        if r.get("url")
    ]
    return {
        "search_query": query,
        "search_results": results,
        "search_images": _images(response.get("images") or []),
    }
