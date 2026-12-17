from agent.graph.state import AgentState


async def pdf_agent(state: AgentState) -> dict:
    """TODO: placeholder until we port the team's pdf.agent.js."""
    return {"ai_response": f"[pdf agent] {state.get('prompt', '')}"}
