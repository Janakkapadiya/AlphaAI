import logging

from fastapi import HTTPException, Response, status
from fastapi.concurrency import run_in_threadpool
from firebase_admin import auth as firebase_auth
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError
from shared.session import SESSION_TTL, create_session, delete_session

from auth.config.settings import settings
from auth.model import User, users_collection

logger = logging.getLogger(__name__)

# Tolerated difference between this machine's clock and Google's (max 60).
CLOCK_SKEW_SECONDS = 10


class LoginRequest(BaseModel):
    token: str


async def login(body: LoginRequest, response: Response) -> User:
    # const decoded = await getAuth(app).verifyIdToken(token)
    # verify_id_token is sync (it may download Google's keys), so run it off
    # the event loop to keep the server responsive.
    # clock_skew_seconds: a token Google minted a moment ago can look "issued in
    # the future" if this PC's clock is slightly behind ("Token used too early").
    try:
        decoded = await run_in_threadpool(
            firebase_auth.verify_id_token, body.token, clock_skew_seconds=CLOCK_SKEW_SECONDS
        )
    except (firebase_auth.InvalidIdTokenError, ValueError) as error:
        logger.warning("rejected Firebase token: %s", error)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired Firebase token") from None

    # let user = await User.findOne({ firebaseUid: decoded.uid })
    doc = await users_collection().find_one({"firebase_uid": decoded["uid"]})

    if doc is None:
        # user = await User.create({...})
        user = User(
            firebase_uid=decoded["uid"],
            name=decoded.get("name"),
            email=decoded.get("email"),
            avatar=decoded.get("picture"),
        )
        try:
            result = await users_collection().insert_one(user.model_dump(exclude={"id"}))
            user.id = str(result.inserted_id)
        except DuplicateKeyError:
            # Two first-time logins raced; the unique index let only one insert.
            user = User.model_validate(await users_collection().find_one({"firebase_uid": decoded["uid"]}))
    else:
        user = User.model_validate(doc)

    # const sessionId = crypto.randomUUID()
    # await redis.set(`session-${sessionId}`, JSON.stringify({
    #     userId: user._id, name: user.name, email: user.email, avatar: user.avatar
    # }), "EX", 7*24*60*60)
    session_id = await create_session(
        user_id=user.id,
        name=user.name,
        email=user.email,
        avatar=user.avatar,
    )

    # res.cookie("session", sessionId, {...}); Express maxAge is ms, this is seconds
    response.set_cookie(
        "session",
        session_id,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        max_age=SESSION_TTL,
    )

    # return res.status(200).json(user)
    return user


async def logout(session_id: str | None, response: Response) -> dict:
    # const sessionId = req.cookies.session
    # if (sessionId) await redis.del(`session-${sessionId}`)
    if session_id:
        await delete_session(session_id)

    # res.clearCookie("session") -- same flags as when it was set,
    # otherwise the browser treats it as a different cookie and keeps it
    response.delete_cookie("session", httponly=True, secure=settings.cookie_secure, samesite="strict")

    # return res.status(200).json({ message: "Logged out" })
    return {"message": "Logged out"}
