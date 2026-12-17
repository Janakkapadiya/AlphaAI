import logging

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from agent.config import get_model
from agent.graph.state import AgentName, AgentState

logger = logging.getLogger(__name__)

ROUTER_PROMPT = """You are an agent router.

Available agents:

- chat
- search
- coding
- pdf
- ppt
- vision

Rules:

chat:
General conversation,
explanations,
learning,
questions.

search:
Current events,
latest news,
prices, weather,
anything that needs up-to-date information from the web.

coding:
Writing, debugging, explaining or reviewing code.

pdf:
Questions about an uploaded PDF or document.

ppt:
Creating a presentation or slides.

vision:
Questions about an uploaded image or picture.

Pick exactly one agent. If unsure, pick chat."""


class Route(BaseModel):
    """Which agent should handle the user's prompt."""

    agent: AgentName = Field(description="The agent to route the prompt to")


ROUTER_CONTEXT_MESSAGES = 4  # last 2 question/answer pairs
ROUTER_CONTEXT_CHARS = 300  # per message: enough to know the topic, cheap to send


def _with_context(state: AgentState) -> str:
    """The new prompt plus a short recap of the conversation, so follow-ups
    ("make it shorter", "now in Java") are routed like the message they follow."""
    recent = state.get("history", [])[-ROUTER_CONTEXT_MESSAGES:]
    if not recent:
        return state["prompt"]
    recap = "\n".join(f"{m['role']}: {m['content'][:ROUTER_CONTEXT_CHARS]}" for m in recent)
    return (
        f"Recent conversation (for context only):\n{recap}\n\n"
        f"Route this NEW message:\n{state['prompt']}"
    )


async def router(state: AgentState) -> dict:
    # The user picked an agent chip: use it, no LLM call needed.
    requested = state.get("requested_agent", "auto")
    if requested != "auto":
        return {"agent": requested}

    # "Auto": let the LLM decide.
    llm = get_model("router").with_structured_output(Route)
    try:
        route = await llm.ainvoke(
            [SystemMessage(ROUTER_PROMPT), HumanMessage(_with_context(state))]
        )
        return {"agent": route.agent}
    except Exception:
        # A routing failure shouldn't kill the request: fall back to chat.
        logger.exception("router failed, falling back to chat")
        return {"agent": "chat"}
