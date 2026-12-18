"""Limit step: between the router and the agents.

Counts the request against the user's limit for the agent the router picked
(services/agent_limit.py). Over the limit: the agent doesn't run, and the answer
says when the limit resets.
"""

from agent.graph.state import AgentState
from agent.services.agent_limit import check_agent_limit

AGENT_LABELS = {"chat": "chat", "coding": "coding", "pdf": "PDF", "ppt": "presentation", "image": "image", "search": "web search"}


def _duration(seconds: int) -> str:
    hours, minutes = divmod(max(seconds, 60) // 60, 60)
    return f"{hours} h {minutes} m" if hours else f"{minutes} m"


async def limit_check(state: AgentState) -> dict:
    result = await check_agent_limit(state["user_id"], state.get("agent", "chat"))
    if result.allowed:
        return {"limit_reached": False}
    label = AGENT_LABELS.get(result.agent, result.agent)
    return {
        "limit_reached": True,
        "ai_response": (
            f"You've reached your limit for the **{label}** agent ({result.max} requests per day). "
            f"It resets in {_duration(result.resets_in)}."
        ),
    }
