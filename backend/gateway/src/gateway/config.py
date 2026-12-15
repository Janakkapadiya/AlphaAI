from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/gateway/.env, found from this file so it works from any folder
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8")

    mongo_uri: str = "mongodb://localhost:27017/alphaai"
    port: int = 8000
    auth_service_url: str = "http://127.0.0.1:8001"
    chat_service_url: str = "http://127.0.0.1:8002"
    redis_url: str = "redis://localhost:6379/0"


settings = Settings()
