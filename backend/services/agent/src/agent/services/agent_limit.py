"""Per-user request limits per agent, counted in Redis (the team's agentLimit.js).

Key `rate:<userId>:<agent>` counts a user's requests to one agent. It expires
WINDOW_SECONDS after their first request, which resets the count.
"""

import logging
from dataclasses import dataclass

from redis.exceptions import RedisError
from shared.redis_client import get_redis

logger = logging.getLogger(__name__)

# const Limits = { chat: 20, coding: 5, pdf: 5, ppt: 5, image: 5, search: 5 }
LIMITS = {"chat": 20, "coding": 5, "pdf": 5, "ppt": 5, "image": 5, "search": 5}
WINDOW_SECONDS = 24 * 60 * 60  # limits reset 24 hours after the first request

# Our graph names the image agent "vision"; the team's limits call it "image".
LIMIT_NAMES = {"vision": "image"}


@dataclass
class LimitResult:
    allowed: bool
    agent: str  # the limit's name (chat, coding, pdf, ppt, image, search)
    max: int
    used: int
    resets_in: int  # seconds until the count resets


async def check_agent_limit(user_id: str, agent: str) -> LimitResult:
    """Count this request and say whether it's within the user's limit."""
    name = LIMIT_NAMES.get(agent, agent)
    # const max = Limits[agent] || Limits["chat"]
    limit = LIMITS.get(name, LIMITS["chat"])
    # const key = `rate:${userId}:${agent}`
    key = f"rate:{user_id}:{name}"
    try:
        # One atomic round trip: count the request, start the 24h window on the
        # first one (NX: never move an existing expiry), read the time left.
        async with get_redis().pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, WINDOW_SECONDS, nx=True)
            pipe.ttl(key)
            used, _, ttl = await pipe.execute()
    except RedisError:
        # Limits are a safeguard: if Redis is down, let the request through.
        logger.exception("rate limit check failed, allowing the request")
        return LimitResult(True, name, limit, 0, WINDOW_SECONDS)
    return LimitResult(used <= limit, name, limit, used, max(ttl, 0))
