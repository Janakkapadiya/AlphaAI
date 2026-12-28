"""One Redis connection per service, shared code for all of them.

Same pattern as auth's config/database.py: call connect_redis() in the
service's lifespan, close_redis() on shutdown, get_redis() anywhere else.
"""

import redis.asyncio as redis

_client: redis.Redis | None = None


async def connect_redis(url: str) -> None:
    global _client
    # decode_responses: get() returns str instead of bytes
    _client = redis.from_url(url, decode_responses=True)
    await _client.ping()  # fails fast if Redis isn't running
    # log host:port only; the URL can contain the password
    conn = _client.connection_pool.connection_kwargs
    print(f"connected to Redis: {conn.get('host')}:{conn.get('port')}")


async def close_redis() -> None:
    if _client is not None:
        await _client.aclose()


def get_redis() -> redis.Redis:
    if _client is None:
        raise RuntimeError("Redis not connected")
    return _client
