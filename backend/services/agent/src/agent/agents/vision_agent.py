"""Image agent (graph node "vision", chip "Image"): generates images with
Cloudflare Workers AI (FLUX.1 schnell, square 1024x1024).

1. An LLM turns the request (plus the conversation, for follow-ups like
   "make it blue") into a detailed image prompt and a caption.
2. Workers AI generates the image on the server (the API token never reaches
   the browser). Free plan: about 170 images a day, then it stops until 00:00 UTC.
3. The image is stored (R2) under generated/<user_id>/..., and the answer links
   it as /api/agent/media/<key>. That route checks the owner and redirects to a
   fresh presigned URL, so the image keeps working in old chats.
"""

import asyncio
import base64
import binascii
import logging
import uuid

import httpx
from fastapi import HTTPException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from agent.config import get_structured_model, settings
from agent.graph.state import AgentState
from agent.memory import chat_memory
from agent.services import storage

logger = logging.getLogger(__name__)

PLAN_PROMPT = """You write prompts for an AI image generator.
Turn the user's request into one detailed English image prompt: subject, setting,
style, lighting, colours and composition. Keep what the user asked for; add tasteful
detail they didn't specify. If the user asks to change an earlier image, start from
that image's prompt (shown in the conversation as [image: ...]) and apply the change.
The image is always square. Write a short friendly caption (one sentence)."""


class ImagePlan(BaseModel):
    prompt: str = Field(description="Detailed English prompt for the image generator, max 80 words")
    caption: str = Field(description="One short sentence telling the user what was made")


EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
STEPS = 4  # FLUX.1 schnell: 4 steps is its default and cheapest (max 8)


class ImageGenerationError(Exception):
    """A failure with a message we can show the user."""


async def _plan(state: AgentState) -> ImagePlan:
    # same form as memory: earlier images appear as [image: <their prompt>]
    recent = chat_memory.to_langchain(state.get("history", [])[-4:])
    recap = "\n".join(
        f"{'user' if isinstance(msg, HumanMessage) else 'assistant'}: {msg.content[:800]}" for msg in recent
    )
    text = f"Conversation:\n{recap}\n\nRequest: {state['prompt']}" if recap else state["prompt"]
    try:
        return await get_structured_model("router", ImagePlan).ainvoke(
            [SystemMessage(PLAN_PROMPT), HumanMessage(text)]
        )
    except Exception:
        logger.exception("image prompt planning failed, using the request as-is")
        return ImagePlan(prompt=state["prompt"], caption="Here's your image.")


async def _generate(prompt: str) -> tuple[bytes, str]:
    """(image bytes, content type) from Cloudflare Workers AI."""
    account = settings.cloudflare_account_id
    token = settings.cloudflare_ai_token.get_secret_value() if settings.cloudflare_ai_token else ""
    if not account or not token:
        raise ImageGenerationError(
            "Image generation isn't set up yet (CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_AI_TOKEN)."
        )
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{settings.cloudflare_image_model}"
    body = {"prompt": prompt[:2048], "steps": STEPS}  # the model accepts up to 2048 characters
    headers = {"Authorization": f"Bearer {token}"}

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
            res = await client.post(url, json=body, headers=headers)
            if res.status_code >= 500:  # busy/overloaded: one retry after a short pause
                logger.info("workers ai %s, retrying once", res.status_code)
                await asyncio.sleep(3)
                res = await client.post(url, json=body, headers=headers)
    except httpx.HTTPError as error:
        raise ImageGenerationError("The image service didn't respond in time. Please try again.") from error

    if res.status_code == 429:  # Workers AI error 3036: daily free allocation used up
        raise ImageGenerationError("Today's free image limit was reached. It resets at 00:00 UTC; try again then.")
    if res.status_code in (401, 403):
        raise ImageGenerationError("The image service rejected the API token (CLOUDFLARE_AI_TOKEN).")
    if res.status_code != 200:
        logger.warning("workers ai returned %s: %s", res.status_code, res.text[:300])
        raise ImageGenerationError(f"The image service returned an error ({res.status_code}). Please try again.")

    try:
        # {"result": {"image": "<base64 JPEG>"}, "success": true, ...}
        data = base64.b64decode(res.json()["result"]["image"])
    except (ValueError, KeyError, TypeError, binascii.Error):
        logger.warning("workers ai sent an unexpected response: %s", res.text[:300])
        raise ImageGenerationError("The image service sent an unexpected response. Please try again.") from None
    return data, "image/jpeg"


def _alt(text: str) -> str:
    return text.replace("[", "(").replace("]", ")").replace("\n", " ").strip()


async def vision_agent(state: AgentState) -> dict:
    plan = await _plan(state)
    try:
        data, content_type = await _generate(plan.prompt)
    except ImageGenerationError as error:
        return {"ai_response": f"Sorry, I couldn't create the image. {error}"}

    key = f"generated/{state.get('user_id', 'anonymous')}/{uuid.uuid4().hex}.{EXTENSIONS[content_type]}"
    try:
        await storage.put_file(key, data, content_type)
    except HTTPException as error:
        logger.warning("storing generated image failed: %s", error.detail)
        return {"ai_response": f"Sorry, the image was created but couldn't be saved ({error.detail})."}

    # The prompt is the alt text: screen readers get a description, and memory
    # keeps it as [image: ...] so follow-up edits can build on it.
    return {"ai_response": f"{plan.caption.strip()}\n\n![{_alt(plan.prompt)}](/api/agent/media/{key})"}
