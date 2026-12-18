import logging

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.runnables import Runnable
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_openrouter import ChatOpenRouter
from pydantic import BaseModel

from agent.config.settings import settings

logger = logging.getLogger(__name__)

# With a Gemini backup, a failing model (e.g. Groq's daily limit) should hand
# over at once instead of retrying with waits first; without one, retry.
HAS_BACKUP = bool(settings.gemini_api_key and settings.gemini_api_key.get_secret_value())
PRIMARY_RETRIES = 0 if HAS_BACKUP else 2

# Keys are passed explicitly: pydantic-settings reads .env into `settings`,
# not into os.environ, so the clients would not find them by themselves.
groq = ChatGroq(
    model=settings.groq_model,
    api_key=settings.groq_api_key,
    temperature=0,
    max_retries=PRIMARY_RETRIES,
)


# Gemini (ChatGoogleGenerativeAI): reads attached images, and is the backup for
# every other model (e.g. when Groq's daily limit is used up). It uses fixed
# sampling settings, so no temperature here.
gemini: ChatGoogleGenerativeAI | None = (
    ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
        max_retries=2,
        timeout=60,  # seconds: fail fast instead of hanging past the gateway's limit
    )
    if HAS_BACKUP
    else None
)

# Image reader when there's no Gemini key. Its reasoning is hidden so only the
# answer comes back.
groq_vision = ChatGroq(
    model=settings.groq_vision_model,
    api_key=settings.groq_api_key,
    temperature=0.2,
    max_retries=2,
    reasoning_format="hidden",
)


def _openrouter(max_tokens: int) -> ChatOpenRouter | None:
    if not settings.openrouter_api_key:
        return None
    return ChatOpenRouter(
        model=settings.openrouter_model,
        api_key=settings.openrouter_api_key,
        temperature=0,
        max_tokens=max_tokens,
        max_retries=PRIMARY_RETRIES,
    )


# Generated projects are returned as JSON, so the limit must be high enough
# that the JSON is not cut off mid-file.
# const openrouter = new ChatOpenRouter({ model: "deepseek/deepseek-chat", temperature: 0, maxTokens: 8000 })
openrouter = _openrouter(8000)

if openrouter is None:
    logger.warning("OPENROUTER_API_KEY not set: the coding agent uses Groq instead")
if gemini is None:
    logger.warning("GEMINI_API_KEY not set: no Gemini image reading or backup model")


def _primary(agent: str) -> BaseChatModel:
    """The main model for an agent (the team's getModel)."""
    match agent:
        case "chat":
            return groq
        case "search":
            return groq
        case "coding":
            return openrouter or groq
        case "imageAnalyzer":
            return gemini or groq_vision
        case _:
            return groq


def _backup(primary: BaseChatModel) -> BaseChatModel | None:
    if primary is gemini:
        return groq_vision  # Gemini can't read the image: try Groq's image model
    return gemini


def get_model(agent: str) -> Runnable:
    """The agent's model, falling back to a second provider if the first one
    fails (rate limit, outage, ...). Use like a chat model: `.ainvoke(...)`."""
    primary = _primary(agent)
    backup = _backup(primary)
    return primary.with_fallbacks([backup]) if backup else primary


def get_structured_model(agent: str, schema: type[BaseModel]) -> Runnable:
    """Like get_model(agent).with_structured_output(schema), with the same backup.
    (Fallbacks have to be added after with_structured_output.)"""
    primary = _primary(agent)
    backup = _backup(primary)
    structured = primary.with_structured_output(schema)
    return structured.with_fallbacks([backup.with_structured_output(schema)]) if backup else structured
