from fastapi import APIRouter, Cookie, Response

from auth.controllers import auth_controller
from auth.controllers.auth_controller import LoginRequest
from auth.model import User

router = APIRouter()


# The gateway strips "/auth", so this is reached as POST /auth/login.
@router.post("/login")
async def login(body: LoginRequest, response: Response) -> User:
    return await auth_controller.login(body, response)


# POST /auth/logout. Cookie(alias="session") is FastAPI's req.cookies.session.
@router.post("/logout")
async def logout(response: Response, session_id: str | None = Cookie(default=None, alias="session")) -> dict:
    return await auth_controller.logout(session_id, response)
