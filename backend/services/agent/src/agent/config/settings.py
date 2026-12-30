import os
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# services/agent/.env, so it's found no matter where you run the service from.
# AGENT_ENV_FILE overrides it (on Render: /etc/secrets/agent.env)
ENV_FILE = Path(os.getenv("AGENT_ENV_FILE") or Path(__file__).resolve().parents[3] / ".env")


class Settings(BaseSettings):
    # extra="ignore": a leftover line in .env (e.g. an old POLLINATIONS_API_KEY)
    # doesn't stop the service from starting
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    mongo_uri: str
    mongo_db_name: str = "alphaai_agent"
    port: int = 8003
    chat_service_url: str = "http://127.0.0.1:8002"
    redis_url: str = "redis://localhost:6379/0"  # conversation memory

    # Groq LLM. SecretStr keeps the key out of logs and reprs.
    groq_api_key: SecretStr
    groq_model: str = "openai/gpt-oss-120b"

    # OpenRouter (coding agent). Without a key, coding falls back to Groq.
    openrouter_api_key: SecretStr | None = None
    openrouter_model: str = "deepseek/deepseek-chat"

    # S3 media storage (uploads). Keys come from an IAM user limited to this
    # bucket; if they're empty, boto3 falls back to its default credential chain
    # (env vars, ~/.aws, or an IAM role when deployed on AWS).
    aws_access_key_id: SecretStr | None = None
    aws_secret_access_key: SecretStr | None = None
    aws_region: str = "ap-southeast-2"
    s3_bucket: str | None = None
    # Any S3-compatible storage. Cloudflare R2: https://<account-id>.r2.cloudflarestorage.com
    # (with AWS_REGION=auto and the R2 API token's keys). Empty = AWS S3.
    s3_endpoint_url: str | None = None

    # Gemini chat model (ChatGoogleGenerativeAI, GEMINI_API_KEY): the team's
    # `gemini`, used for imageAnalyzer. The team's "gemini-2.5-flash" is closed to
    # new API keys, so we use the current Flash model. The Groq model below only
    # reads images when Gemini is unavailable.
    gemini_model: str = "gemini-3.5-flash-lite"  # gemini-3.8-flash was timing out (504) on 2026-12-19
    groq_vision_model: str = "qwen/qwen3.8-27b"

    # RAG: Qdrant Cloud vector database (QDRANT_URL + QDRANT_API_KEY in .env)
    # + Gemini embeddings (GEMINI_API_KEY). The default URL is a local Qdrant server.
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: SecretStr | None = None
    qdrant_collection: str = "alphaai_documents"
    gemini_api_key: SecretStr | None = None
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768  # Google recommends 768, 1536 or 3072

    # Image agent: Cloudflare Workers AI (FLUX.1 schnell). Free plan: 10,000
    # neurons a day (about 170 images), then it stops until 00:00 UTC; never bills.
    # Token: Cloudflare dashboard > Workers AI > Use REST API.
    cloudflare_account_id: str | None = None
    cloudflare_ai_token: SecretStr | None = None
    cloudflare_image_model: str = "@cf/black-forest-labs/flux-1-schnell"

    # Tavily web search (search agent). Optional: without a key the SDK runs in
    # its rate-limited "keyless" mode, which is fine for trying it out.
    tavily_api_key: SecretStr | None = None


settings = Settings()
