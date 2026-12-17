from contextlib import asynccontextmanager

import uvicorn
from fastapi import Depends, FastAPI, Request
from shared.redis_client import close_redis, connect_redis

from gateway.config import settings
from gateway.controllers import user_controller
from gateway.middleware.auth_middleware import protect
from gateway.proxy import client, forward
from gateway.utils.proxy_with_header import proxy_with_header


@asynccontextmanager
async def lifespan(app: FastAPI):
    # import redis from "../../shared/redis/redis" -- the middleware reads sessions
    await connect_redis(settings.redis_url)
    yield
    await close_redis()
    await client.aclose()


app = FastAPI(title="AlphaAI Gateway", lifespan=lifespan)


@app.get("/")
def root():
    return {"message": "hello from gateway"}


# app.get("/me", protect, getCurrentUser)
# protect runs first; without a valid session cookie it returns 401 and
# get_current_user never runs.
@app.get("/me", dependencies=[Depends(protect)])
async def me(request: Request) -> dict:
    return await user_controller.get_current_user(request)


# /auth/* stays public: /login is how you get a session in the first place.
@app.api_route("/auth/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def auth_proxy(path: str, request: Request):
    return await forward(request, settings.auth_service_url, path)


# app.use("/chat", protect, proxyWithHeader(CHAT_SERVICE_URL))
# Logged-in users only; chat gets the user's id in the x-user-id header.
@app.api_route(
    "/chat/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    dependencies=[Depends(protect)],
)
async def chat_proxy(path: str, request: Request):
    return await proxy_with_header(request, settings.chat_service_url, path)


# app.use("/api/agent", protect, proxyWithHeader(process.env.AGENT_SERVICE))
# Same as chat: logged-in users only, agent gets the user's id in x-user-id.
@app.api_route(
    "/agent/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    dependencies=[Depends(protect)],
)
async def agent_proxy(path: str, request: Request):
    return await proxy_with_header(request, settings.agent_service_url, path)


def start() -> None:
    print(f"gateway started at {settings.port}")
    uvicorn.run("gateway.main:app", host="127.0.0.1", port=settings.port, reload=True)
