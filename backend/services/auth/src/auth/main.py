from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from shared.redis_client import close_redis, connect_redis

from auth.config import settings, connect_db, close_db, init_firebase
from auth.routes.auth_routes import router as auth_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_firebase()
    await connect_db()
    await connect_redis(settings.redis_url)
    yield
    await close_redis()
    await close_db()


app = FastAPI(title="AlphaAI Auth Service", lifespan=lifespan)
app.include_router(auth_router)


@app.get("/")
def root():
    return {"message": "hello from auth service"}


def start() -> None:
    print(f"auth service started at {settings.port}")
    uvicorn.run("auth.main:app", host="127.0.0.1", port=settings.port, reload=True)
