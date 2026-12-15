from datetime import datetime, timezone
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from auth.config import get_db

pyObjectId = Annotated[str, BeforeValidator(str)]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: pyObjectId | None = Field(default=None, alias="_id")
    firebase_uid: str
    name: str | None = None
    email: str | None = None
    avatar: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


def users_collection():
    return get_db()["users"]
