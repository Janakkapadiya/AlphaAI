import logging

from fastapi import HTTPException, status
from pydantic import BaseModel

from agent.graph.graph import graph
from agent.graph.state import AgentChoice
from agent.memory import chat_memory
from agent.services import chat_client

logger = logging.getLogger(__name__)


class AgentRequest(BaseModel):
    prompt: str
    conversation_id: str
    # The chip the user picked. "auto" (default) = the router decides.
    agent: AgentChoice = "auto"


# export const agent = async (req, res) => { ... }
async def agent(body: AgentRequest, user_id: str) -> str:
    # 1. earlier messages from Redis memory (read BEFORE saving the new prompt,
    #    so a rebuild from MongoDB doesn't include it twice)
    history = await chat_memory.get_history(body.conversation_id, user_id)

    # 2. save the user's message in the chat service (also checks ownership: 404)
    await chat_client.save_message(body.conversation_id, "user", body.prompt, user_id)

    # 3. run the graph: router -> chosen agent, both see the history
    try:
        result = await graph.ainvoke(
            {
                "prompt": body.prompt,
                "conversation_id": body.conversation_id,
                "user_id": user_id,
                "history": history,
                "requested_agent": body.agent,
            }
        )
    except Exception as error:
        logger.exception("agent graph failed")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"agent error: {error}") from error

    answer = result["ai_response"]

    # 4. save the AI's answer too, so the conversation survives a refresh
    #    (not in the team's code: they only save the user's message)
    await chat_client.save_message(body.conversation_id, "assistant", answer, user_id)

    # 5. remember this exchange for the next prompt
    await chat_memory.add_messages(
        body.conversation_id,
        {"role": "user", "content": body.prompt},
        {"role": "assistant", "content": answer},
    )

    # 6. return the AI's answer (the team's result.aiResponse)
    return answer
