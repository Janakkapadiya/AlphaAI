"""Image agent (graph node "vision", chip "Image"): generates images with Pollinations.

1. An LLM turns the request (plus the conversation, for follow-ups like
   "make it blue") into a detailed image prompt, a shape and a caption.
2. Pollinations generates the image on the server (the API key never reaches
   the browser).
3. The image is stored in S3 under generated/<user_id>/..., and the answer links
   it as /api/agent/media/<key>. That route checks the owner and redirects to a
   fresh presigned URL, so the image keeps working in old chats.
"""

import asyncio
import logging
import random
import uuid
from typing import Literal
from urllib.parse import quote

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
Pick the shape that suits the image, and write a short friendly caption (one sentence)."""


class ImagePlan(BaseModel):
    prompt: str = Field(description="Detailed English prompt for the image generator, max 80 words")
    shape: Literal["square", "landscape", "portrait"] = Field(description="Image shape")
    caption: str = Field(description="One short sentence telling the user what was made")


SIZES = {"square": (1024, 1024), "landscape": (1344, 768), "portrait": (768, 1344)}
EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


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
        return ImagePlan(prompt=state["prompt"], shape="square", caption="Here's your image.")


async def _generate(prompt: str, width: int, height: int) -> tuple[bytes, str]:
    """(image bytes, content type) from Pollinations."""
    seed = random.randint(1, 2**31 - 1)
    key = settings.pollinations_api_key.get_secret_value() if settings.pollinations_api_key else ""
    if key:
        url = f"https://gen.pollinations.ai/image/{quote(prompt, safe='')}"
        params = {"width": width, "height": height, "seed": seed}
        headers = {"Authorization": f"Bearer {key}"}
    else:
        # legacy free endpoint: 1 image every 45 seconds per network
        url = f"https://image.pollinations.ai/prompt/{quote(prompt, safe='')}"
        params = {"width": width, "height": height, "seed": seed, "nologo": "true"}
        headers = {}

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0), follow_redirects=True) as client:
            res = await client.get(url, params=params, headers=headers)
            if res.status_code >= 500:  # busy/overloaded: one retry after a short pause
                logger.info("pollinations %s, retrying once", res.status_code)
                await asyncio.sleep(3)
                res = await client.get(url, params=params, headers=headers)
    except httpx.HTTPError as error:
        raise ImageGenerationError("The image service didn't respond in time. Please try again.") from error

    content_type = res.headers.get("content-type", "").split(";")[0].strip()
    if res.status_code == 402:
        raise ImageGenerationError(
            "The free image limit was reached (1 image every 45 seconds). Wait a moment and try again"
            + ("." if key else ", or add a POLLINATIONS_API_KEY for unlimited images.")
        )
    if res.status_code == 401:
        raise ImageGenerationError("The image service rejected the API key (POLLINATIONS_API_KEY).")
    if res.status_code != 200 or content_type not in EXTENSIONS:
        logger.warning("pollinations returned %s %s: %s", res.status_code, content_type, res.text[:300])
        raise ImageGenerationError(f"The image service returned an error ({res.status_code}). Please try again.")
    return res.content, content_type


def _alt(text: str) -> str:
    return text.replace("[", "(").replace("]", ")").replace("\n", " ").strip()


async def vision_agent(state: AgentState) -> dict:
    plan = await _plan(state)
    width, height = SIZES[plan.shape]
    try:
        data, content_type = await _generate(plan.prompt, width, height)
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
