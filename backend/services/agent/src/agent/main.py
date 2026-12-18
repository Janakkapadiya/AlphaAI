import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from shared.redis_client import close_redis, connect_redis

from agent.config import settings, connect_db, close_db
from agent.routes import agent_router
from agent.services import vector_store

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()
    await connect_redis(settings.redis_url)  # conversation memory
    try:
        await vector_store.init()  # RAG: Qdrant collection + embedding model
    except Exception:
        # Everything except questions about PDFs still works without Qdrant.
        logger.exception("Qdrant unavailable at %s: PDF questions (RAG) won't work", settings.qdrant_url)
    yield
    await vector_store.close()
    await close_redis()
    await close_db()


app = FastAPI(title="AlphaAI Agent Service", lifespan=lifespan)
app.include_router(agent_router)


@app.get("/")
def root():
    return {"message": "hello from agent service"}


# nodemon -> reload=True restarts the server when a file changes
def start() -> None:
    print(f"agent service started at {settings.port}")
    uvicorn.run("agent.main:app", host="127.0.0.1", port=settings.port, reload=True)
