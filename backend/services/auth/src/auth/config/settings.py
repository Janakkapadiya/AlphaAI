import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# services/auth/.env, so it's found no matter where you run the service from.
# AUTH_ENV_FILE overrides it (on Render: /etc/secrets/auth.env)
ENV_FILE = Path(os.getenv("AUTH_ENV_FILE") or Path(__file__).resolve().parents[3] / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8")

    mongo_uri: str
    mongo_db_name: str = "alphaai_auth"
    port: int = 8001
    firebase_credentials: str = "serviceAccountKey.json"  # key file next to .env (local dev)
    firebase_credentials_json: str = ""  # the key's JSON itself (ECS, from Secrets Manager); used if set
    redis_url: str = "redis://localhost:6379/0"  # Redis from backend/docker-compose.yml
    # session cookie only over HTTPS; set COOKIE_SECURE=true when deployed (Render/Vercel)
    cookie_secure: bool = False


settings = Settings()
