"""Login sessions stored in Redis.

The browser's `session` cookie holds only a random id. Redis maps that id to
the user:  session-<id>  ->  {"user_id", "name", "email", "avatar"}
and deletes it automatically when it expires.

auth creates sessions at /login; other services can read them to know who is
calling without querying MongoDB.
"""

import json
import uuid

from shared.redis_client import get_redis

SESSION_TTL = 7 * 24 * 60 * 60  # 7 days, in seconds; same as the cookie's max_age


def _key(session_id: str) -> str:
    # `session-${sessionId}`
    return f"session-{session_id}"


async def create_session(
    user_id: str,
    name: str | None,
    email: str | None,
    avatar: str | None,
) -> str:
    """Save a new session and return its id (to put in the cookie)."""
    # const sessionId = crypto.randomUUID()
    session_id = str(uuid.uuid4())
    # await redis.set(`session-${sessionId}`, JSON.stringify({...}), "EX", 7*24*60*60)
    data = {"user_id": user_id, "name": name, "email": email, "avatar": avatar}
    await get_redis().set(_key(session_id), json.dumps(data), ex=SESSION_TTL)
    return session_id


async def get_session(session_id: str) -> dict | None:
    """The session's data, or None if it doesn't exist or has expired."""
    raw = await get_redis().get(_key(session_id))
    return json.loads(raw) if raw else None


async def delete_session(session_id: str) -> None:
    """Log out: the cookie stops working immediately."""
    await get_redis().delete(_key(session_id))
