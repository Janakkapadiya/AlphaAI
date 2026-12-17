from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# services/agent/.env, so it's found no matter where you run the service from
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8")

    mongo_uri: str
    mongo_db_name: str = "alphaai_agent"
    port: int = 8003
    chat_service_url: str = "http://127.0.0.1:8002"
    redis_url: str = "redis://localhost:6379/0"  # conversation memory

    # Groq LLM. SecretStr keeps the key out of logs and reprs.
    groq_api_key: SecretStr
    groq_model: str = "openai/gpt-oss-120b"

    # Tavily web search (search agent). Optional: without a key the SDK runs in
    # its rate-limited "keyless" mode, which is fine for trying it out.
    tavily_api_key: SecretStr | None = None


settings = Settings()
