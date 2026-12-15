from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# services/chat/.env, so it's found no matter where you run the service from
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8")

    mongo_uri: str
    mongo_db_name: str = "alphaai_chat"
    port: int = 8002


settings = Settings()
