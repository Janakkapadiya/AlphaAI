"""auth.middleware.js -> a FastAPI dependency.

Express:  router.get("/x", protect, handler)   (protect calls next())
FastAPI:  @app.get("/x", dependencies=[Depends(protect)])
      or  async def handler(user: dict = Depends(protect))

If protect raises, the route never runs (same as not calling next()).
If it returns, the route runs and gets the session data (req.user).
"""

from fastapi import Cookie, HTTPException, Request, status
from shared.session import get_session


async def protect(
    request: Request,
    # const sessionId = req.cookies?.session
    session_id: str | None = Cookie(default=None, alias="session"),
) -> dict:
    # if (!sessionId) return res.status(400).json({ message: "unauthorized" })
    if not session_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unauthorized")

    # const session = await redis.get(`session-${sessionId}`)
    session = await get_session(session_id)

    # if (!session) return res.status(400).json({ message: "session expired" })
    if session is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session expired")

    # req.user = JSON.parse(session); next()
    request.state.user = session
    return session

    # catch (error): not needed. FastAPI turns an unexpected error
    # (e.g. Redis down) into a 500 response by itself.
