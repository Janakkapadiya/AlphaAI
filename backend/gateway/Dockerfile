# Build from backend/:  docker build -f gateway/Dockerfile -t alphaai-gateway .
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /uvx /bin/

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# install dependencies first (this layer is cached until a pyproject.toml / uv.lock changes)
COPY pyproject.toml uv.lock ./
COPY shared/pyproject.toml ./shared/
COPY gateway/pyproject.toml ./gateway/
COPY services/auth/pyproject.toml ./services/auth/
COPY services/chat/pyproject.toml ./services/chat/
COPY services/agent/pyproject.toml ./services/agent/
RUN uv sync --frozen --no-install-workspace --package gateway

# copy the code and install it
COPY shared ./shared
COPY gateway ./gateway
RUN uv sync --frozen --package gateway

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

CMD ["uvicorn", "gateway.main:app", "--host", "0.0.0.0", "--port", "8000"]
