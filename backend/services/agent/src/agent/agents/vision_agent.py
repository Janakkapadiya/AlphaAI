from agent.graph.state import AgentState


async def vision_agent(state: AgentState) -> dict:
    """TODO: placeholder until we port the team's vision.agent.js."""
    return {"ai_response": f"[vision agent] {state.get('prompt', '')}"}
