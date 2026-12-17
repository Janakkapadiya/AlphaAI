from agent.graph.state import AgentState


async def coding_agent(state: AgentState) -> dict:
    """TODO: placeholder until we port the team's coding.agent.js."""
    return {"ai_response": f"[coding agent] {state.get('prompt', '')}"}
