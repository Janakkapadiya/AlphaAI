from langchain_core.language_models.chat_models import BaseChatModel
from langchain_groq import ChatGroq

from agent.config.settings import settings

# The key is passed explicitly: pydantic-settings reads .env into `settings`,
# not into os.environ, so ChatGroq would not find GROQ_API_KEY by itself.
groq = ChatGroq(
    model=settings.groq_model,
    api_key=settings.groq_api_key,
    temperature=0,
    max_retries=2,
)

# TODO: the team uses Gemini ("gemini-2.5-flash") for "coding"; Groq for now.


def get_model(agent: str) -> BaseChatModel:
    """Pick the LLM for an agent (the team's getModel)."""
    match agent:
        case "chat":
            return groq
        case "search":
            return groq
        case "coding":
            return groq
        case _:
            return groq
