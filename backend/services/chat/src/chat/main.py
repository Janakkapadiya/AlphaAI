from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from chat.config import settings, connect_db, close_db
from chat.routes.chat_routes import router as chat_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()
    yield
    await close_db()


app = FastAPI(title="AlphaAI Chat Service", lifespan=lifespan)
app.include_router(chat_router)


@app.get("/")
def root():
    return {"message": "hello from chat service"}


# nodemon -> reload=True restarts the server when a file changes
def start() -> None:
    print(f"chat service started at {settings.port}")
    uvicorn.run("chat.main:app", host="127.0.0.1", port=settings.port, reload=True)
