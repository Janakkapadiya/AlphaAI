"""Calls to the chat service, always as the same user (x-user-id).

Chat checks that the conversation belongs to that user, so its 4xx answers
(e.g. 404 "conversation not found") are passed through instead of becoming 500s.
"""

import httpx
from fastapi import HTTPException

from agent.config import settings
from agent.graph.state import ChatTurn


def _raise_for_status(res: httpx.Response) -> None:
    if res.is_error:
        is_json = res.headers.get("content-type", "").startswith("application/json")
        detail = res.json().get("detail", res.text) if is_json else res.text
        raise HTTPException(res.status_code, detail)


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=settings.chat_service_url, timeout=10)


async def save_message(conversation_id: str, role: str, content: str, user_id: str) -> None:
    """POST /save-message."""
    async with _client() as client:
        res = await client.post(
            "/save-message",
            json={"conversation_id": conversation_id, "role": role, "content": content},
            headers={"x-user-id": user_id},
        )
    _raise_for_status(res)


async def get_recent_messages(conversation_id: str, user_id: str, limit: int) -> list[ChatTurn]:
    """GET /get-messages: the last `limit` messages, oldest first."""
    async with _client() as client:
        res = await client.get(f"/get-messages/{conversation_id}", headers={"x-user-id": user_id})
    _raise_for_status(res)
    newest_first = res.json()[:limit]
    return [{"role": m["role"], "content": m["content"]} for m in reversed(newest_first)]
