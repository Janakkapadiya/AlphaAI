from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# services/auth/.env, so it's found no matter where you run the service from
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8")

    mongo_uri: str
    mongo_db_name: str = "alphaai_auth"
    port: int = 8001
    firebase_credentials: str
    redis_url: str = "redis://localhost:6379/0"  # Redis from backend/docker-compose.yml


settings = Settings()
