# All four services in one container (Render free plan). Build from backend/:
#   docker build -t alphaai-backend .
# The per-service Dockerfiles (gateway/, services/*/) are still there for running them separately.
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /uvx /bin/

WORKDIR /app

# PYTHONUNBUFFERED: show print() lines in the logs right away
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# install dependencies first (this layer is cached until a pyproject.toml / uv.lock changes)
COPY pyproject.toml uv.lock ./
COPY shared/pyproject.toml ./shared/
COPY gateway/pyproject.toml ./gateway/
COPY services/auth/pyproject.toml ./services/auth/
COPY services/chat/pyproject.toml ./services/chat/
COPY services/agent/pyproject.toml ./services/agent/
RUN uv sync --frozen --no-install-workspace

# copy the code and install it
COPY shared ./shared
COPY gateway ./gateway
COPY services ./services
COPY run_all.py ./
RUN uv sync --frozen

ENV PATH="/app/.venv/bin:$PATH"

# Render sets PORT (default 10000); the gateway listens on it
EXPOSE 10000

CMD ["python", "run_all.py"]
