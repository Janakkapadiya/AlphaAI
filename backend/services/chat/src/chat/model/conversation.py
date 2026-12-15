from datetime import datetime, timezone
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from chat.config import get_db

# ObjectId from MongoDB -> str in Python/JSON
pyObjectId = Annotated[str, BeforeValidator(str)]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Conversation(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: pyObjectId | None = Field(default=None, alias="_id")
    # title: { type: String, default: "New Chat" }
    title: str = "New Chat"
    # userId: { type: String } -- the auth service's user id (from the Redis
    # session). A plain string: users live in another service's database.
    user_id: str
    # { timestamps: true } -- set updated_at yourself when changing a
    # conversation; Mongoose did that automatically, pymongo doesn't.
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


# mongoose.model("Conversation", ...) -> collection "conversations"
def conversations_collection():
    return get_db()["conversations"]
