from datetime import datetime
from typing import Literal

from bson import ObjectId
from pydantic import BaseModel, ConfigDict, Field

from chat.config import get_db
from chat.model.conversation import pyObjectId, utc_now


class Message(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: pyObjectId | None = Field(default=None, alias="_id")
    # conversationId: { type: ObjectId, ref: "Conversation" }
    # A str in Python/JSON; stored as a real ObjectId in MongoDB (see to_mongo).
    conversation_id: pyObjectId
    # role: { type: String, enum: ["user", "assistant"] }
    role: Literal["user", "assistant"]
    # content: String
    content: str
    # { timestamps: true }
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    def to_mongo(self) -> dict:
        """The document to insert: conversation_id as an ObjectId, like
        Mongoose stores it, so it matches the conversation's _id."""
        doc = self.model_dump(exclude={"id"})
        doc["conversation_id"] = ObjectId(self.conversation_id)
        return doc


# mongoose.model("Message", ...) -> collection "messages"
def messages_collection():
    return get_db()["messages"]
