from fastapi import APIRouter, Depends, Header, HTTPException, status

from agent.controllers import agent_controller
from agent.controllers.agent_controller import AgentRequest

router = APIRouter()


# The gateway sets x-user-id after `protect`. Missing means the request didn't
# come through the gateway, so refuse it. (Header() x_user_id reads "x-user-id".)
def current_user_id(x_user_id: str | None = Header(default=None)) -> str:
    if not x_user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing x-user-id (call through the gateway)")
    return x_user_id


# The gateway strips "/agent": the browser calls /api/agent/chat.
# body: { prompt, conversation_id }  ->  the AI's answer (a JSON string, like the team's res.json(response))
@router.post("/chat")
async def chat(body: AgentRequest, user_id: str = Depends(current_user_id)) -> str:
    return await agent_controller.agent(body, user_id)
