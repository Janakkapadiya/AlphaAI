"""Conversation memory in Redis.

Key `memory-<conversation_id>` is a Redis list of JSON messages, oldest first:
    {"role": "user" | "assistant", "content": "..."}

- Only the last MEMORY_LIMIT messages are kept (LTRIM), so prompts stay small.
- The key expires MEMORY_TTL after the last message (EXPIRE), like sessions.
- MongoDB (chat service) stays the source of truth: if the key is missing
  (expired, Redis restarted, or a chat older than this feature) it is rebuilt
  from the chat service's saved messages.
- Memory is a nice-to-have: if Redis fails, the chat still works without it.
"""

import json
import logging
import re

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from redis.exceptions import RedisError
from shared.redis_client import get_redis

from agent.graph.state import ChatTurn
from agent.services import chat_client

logger = logging.getLogger(__name__)

MEMORY_LIMIT = 20  # messages = the last 10 question/answer pairs
MEMORY_TTL = 7 * 24 * 60 * 60  # 7 days, same as the login session


def _key(conversation_id: str) -> str:
    return f"memory-{conversation_id}"


async def get_history(conversation_id: str, user_id: str) -> list[ChatTurn]:
    """Earlier messages of this conversation, oldest first."""
    try:
        raw = await get_redis().lrange(_key(conversation_id), 0, -1)
        if raw:
            return [json.loads(item) for item in raw]
    except RedisError:
        logger.exception("memory read failed, rebuilding from the chat service")

    # Cache miss: rebuild from MongoDB. This call also checks ownership (404).
    history = await chat_client.get_recent_messages(conversation_id, user_id, MEMORY_LIMIT)
    if history:
        await add_messages(conversation_id, *history)
    return history


async def add_messages(conversation_id: str, *messages: ChatTurn) -> None:
    """Append messages, keep only the newest MEMORY_LIMIT, refresh the expiry."""
    if not messages:
        return
    key = _key(conversation_id)
    try:
        # One atomic round trip (MULTI/EXEC).
        async with get_redis().pipeline(transaction=True) as pipe:
            pipe.rpush(key, *(json.dumps(m) for m in messages))
            pipe.ltrim(key, -MEMORY_LIMIT, -1)
            pipe.expire(key, MEMORY_TTL)
            await pipe.execute()
    except RedisError:
        logger.exception("memory write failed (chat continues without it)")


# Markdown images (the search agent's gallery): ![alt](<url>) or ![alt](url)
_IMAGE_MD = re.compile(r"!\[([^\]]*)\]\((?:<[^>]*>|[^)\s]*)\)")


# Older assistant answers are cut to this many characters (generated websites can
# be ~30k chars each). The latest answer stays whole so follow-ups like "make the
# header blue" can edit it.
OLD_ANSWER_CHARS = 2000


def to_langchain(history: list[ChatTurn]) -> list[BaseMessage]:
    """Memory -> LangChain messages for the LLM.

    Images become [image: <alt text>]: long URLs only cost tokens and could tempt
    the model into writing image markdown itself, but the description lets
    follow-ups ("make it blue") build on a generated image."""
    last_answer = max((i for i, m in enumerate(history) if m["role"] == "assistant"), default=-1)
    messages: list[BaseMessage] = []
    for i, m in enumerate(history):
        if m["role"] == "user":
            messages.append(HumanMessage(m["content"]))
            continue
        content = _IMAGE_MD.sub(lambda img: f"[image: {img.group(1)}]" if img.group(1) else "", m["content"]).strip()
        if i != last_answer and len(content) > OLD_ANSWER_CHARS:
            content = content[:OLD_ANSWER_CHARS] + "\n\n[... older answer shortened ...]"
        messages.append(AIMessage(content))
    return messages
