import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/gateway/.env, found from this file so it works from any folder.
# GATEWAY_ENV_FILE overrides it (on Render: /etc/secrets/gateway.env)
ENV_FILE = Path(os.getenv("GATEWAY_ENV_FILE") or Path(__file__).resolve().parents[2] / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8")

    port: int = 8000
    auth_service_url: str = "http://127.0.0.1:8001"
    chat_service_url: str = "http://127.0.0.1:8002"
    agent_service_url: str = "http://127.0.0.1:8003"
    redis_url: str = "redis://localhost:6379/0"


settings = Settings()
