from langgraph.graph import END, START, StateGraph

from agent.agents import (
    chat_agent,
    coding_agent,
    pdf_agent,
    ppt_agent,
    search_agent,
    vision_agent,
)
from agent.graph.router import router
from agent.graph.state import AgentState

AGENTS = ("chat", "search", "coding", "pdf", "ppt", "vision")

workflow = StateGraph(AgentState)

workflow.add_node("router", router)
workflow.add_node("chat", chat_agent)
workflow.add_node("search", search_agent)
workflow.add_node("coding", coding_agent)
workflow.add_node("pdf", pdf_agent)
workflow.add_node("ppt", ppt_agent)
workflow.add_node("vision", vision_agent)

workflow.add_edge(START, "router")


def route_by_agent(state: AgentState) -> str:
    """The team's `switch (state.agent)`: unknown or missing goes to chat."""
    agent = state.get("agent")
    return agent if agent in AGENTS else "chat"


workflow.add_conditional_edges(
    "router",
    route_by_agent,
    {name: name for name in AGENTS},  # {"chat": "chat", "search": "search", ...}
)

# The search agent hands its results to chat, which writes the answer.
workflow.add_edge("search", "chat")

for name in ("chat", "coding", "pdf", "ppt", "vision"):
    workflow.add_edge(name, END)

graph = workflow.compile()
