from agent.graph.state import AgentState


async def ppt_agent(state: AgentState) -> dict:
    """TODO: placeholder until we port the team's ppt.agent.js."""
    return {"ai_response": f"[ppt agent] {state.get('prompt', '')}"}
