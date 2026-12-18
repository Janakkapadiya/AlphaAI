import logging

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from agent.config import get_structured_model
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
questions,
questions about an attached image or an uploaded document (PDF).

search:
Current events,
latest news,
prices, weather,
anything that needs up-to-date information from the web.

coding:
Writing, debugging, explaining or reviewing code.

pdf:
Creating a NEW PDF file: reports, guides, notes, resumes, letters,
plans or summaries the user wants as a PDF / downloadable document.
NOT questions about a PDF the user uploaded (those are chat).

ppt:
Creating a presentation, slide deck, slides or PowerPoint / PPT file.

vision:
Creating or generating NEW images: pictures, drawings, illustrations,
logos, wallpapers, art, "draw", "make an image of".
NOT questions about an image the user attached (those are chat).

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
    attached = ", ".join(
        f"{a['name']} ({'PDF' if a['content_type'] == 'application/pdf' else 'image'})"
        for a in state.get("attachments", [])
    )
    if not recent and not attached and not state.get("doc_chunks"):
        return state["prompt"]
    recap = "\n".join(f"{m['role']}: {m['content'][:ROUTER_CONTEXT_CHARS]}" for m in recent)
    parts = [f"Recent conversation (for context only):\n{recap}"] if recap else []
    if attached:
        parts.append(f"Files attached to the new message: {attached}")
    documents = sorted({c["file_name"] for c in state.get("doc_chunks", [])})
    if documents:
        parts.append(
            "This conversation has uploaded documents the user can ask about: " + ", ".join(documents)
            + ". Questions about them go to chat."
        )
    parts.append(f"Route this NEW message:\n{state['prompt']}")
    return "\n\n".join(parts)


async def router(state: AgentState) -> dict:
    # The user picked an agent chip: use it, no LLM call needed.
    requested = state.get("requested_agent", "auto")
    if requested != "auto":
        return {"agent": requested}

    # "Auto" with an attached image: only the chat agent can see images.
    if any(a["content_type"].startswith("image/") for a in state.get("attachments", [])):
        return {"agent": "chat"}

    # "Auto": let the LLM decide.
    llm = get_structured_model("router", Route)
    try:
        route = await llm.ainvoke(
            [SystemMessage(ROUTER_PROMPT), HumanMessage(_with_context(state))]
        )
        return {"agent": route.agent}
    except Exception:
        # A routing failure shouldn't kill the request: fall back to chat.
        logger.exception("router failed, falling back to chat")
        return {"agent": "chat"}
