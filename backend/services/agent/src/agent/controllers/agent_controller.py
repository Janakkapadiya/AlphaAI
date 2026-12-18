import logging
from typing import Literal

from fastapi import HTTPException, status
from pydantic import BaseModel, Field

from agent.controllers.upload_controller import user_prefix
from agent.graph.graph import graph
from agent.graph.state import AgentChoice
from agent.memory import chat_memory
from agent.services import chat_client, vector_store

logger = logging.getLogger(__name__)

IMAGE_TYPES = ("image/png", "image/jpeg", "image/gif", "image/webp")


class AttachmentIn(BaseModel):
    """A file uploaded with POST /upload, attached to this message."""

    key: str
    name: str
    content_type: Literal["application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp"]


class AgentRequest(BaseModel):
    prompt: str = ""
    conversation_id: str
    # The chip the user picked. "auto" (default) = the router decides.
    agent: AgentChoice = "auto"
    attachments: list[AttachmentIn] = Field(default_factory=list, max_length=5)
    # The Retry button: the same question again after a failed answer.
    retry: bool = False


def _md(text: str) -> str:
    return text.replace("[", "(").replace("]", ")").replace('"', "'").replace("\n", " ").strip()


def message_content(prompt: str, attachments: list[AttachmentIn]) -> str:
    """What's saved as the user's message: the text, then one line per attachment
    (images as markdown images, PDFs as links), so they show again after a refresh.
    The frontend builds exactly the same string for the message it shows right away."""
    lines = [
        f"![{_md(a.name)}](/api/agent/media/{a.key})"
        if a.content_type in IMAGE_TYPES
        else f'[{_md(a.name)}](/api/agent/media/{a.key} "PDF")'
        for a in attachments
    ]
    return "\n\n".join([prompt.strip(), *lines]) if lines else prompt.strip()


def _default_prompt(attachments: list[AttachmentIn]) -> str:
    if any(a.content_type == "application/pdf" for a in attachments):
        return "Summarize this document."
    return "Describe this image."


# export const agent = async (req, res) => { ... }
async def agent(body: AgentRequest, user_id: str) -> str:
    # Attachments must be this user's own uploads.
    if any(not a.key.startswith(user_prefix(user_id)) or ".." in a.key for a in body.attachments):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid attachment")
    prompt = body.prompt.strip() or (_default_prompt(body.attachments) if body.attachments else "")
    if not prompt:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "prompt is empty")
    content = message_content(prompt, body.attachments)

    # 1. earlier messages from Redis memory (read BEFORE saving the new prompt,
    #    so a rebuild from MongoDB doesn't include it twice)
    history = await chat_memory.get_history(body.conversation_id, user_id)

    # 2. save the user's message in the chat service (also checks ownership: 404).
    #    Retry: the question is usually already saved (the answer failed), so only
    #    save it if it isn't the last message yet; never save it twice.
    already_saved = False
    if body.retry:
        last = await chat_client.get_recent_messages(body.conversation_id, user_id, 1)  # ownership: 404
        already_saved = bool(last) and last[-1]["role"] == "user" and last[-1]["content"] == content
    if not already_saved:
        await chat_client.save_message(body.conversation_id, "user", content, user_id)
    # Memory rebuilt from MongoDB can already end with this (unanswered) question.
    if history and history[-1]["role"] == "user" and history[-1]["content"] == content:
        history = history[:-1]

    # 3. PDFs sent in this chat become searchable in it (RAG)
    pdf_keys = [a.key for a in body.attachments if a.content_type == "application/pdf"]
    if pdf_keys:
        try:
            await vector_store.attach_to_conversation(user_id, pdf_keys, body.conversation_id)
        except Exception:
            logger.exception("linking PDFs to the conversation failed")

    # 4. run the graph: retrieve -> router -> chosen agent
    try:
        result = await graph.ainvoke(
            {
                "prompt": prompt,
                "conversation_id": body.conversation_id,
                "user_id": user_id,
                "history": history,
                "requested_agent": body.agent,
                "attachments": [a.model_dump() for a in body.attachments],
            }
        )
    except Exception as error:
        logger.exception("agent graph failed")
        text = str(error).lower()
        if "429" in text or "rate limit" in text or "quota" in text:
            # every model (including the backup) is at its usage limit
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "The AI models are busy or have reached their usage limit. Please try again in a few minutes.",
            ) from error
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"agent error: {error}") from error

    answer = result["ai_response"]

    # 5. save the AI's answer too, so the conversation survives a refresh
    #    (not in the team's code: they only save the user's message)
    await chat_client.save_message(body.conversation_id, "assistant", answer, user_id)

    # 6. remember this exchange for the next prompt
    await chat_memory.add_messages(
        body.conversation_id,
        {"role": "user", "content": content},
        {"role": "assistant", "content": answer},
    )

    # 7. return the AI's answer (the team's result.aiResponse)
    return answer
