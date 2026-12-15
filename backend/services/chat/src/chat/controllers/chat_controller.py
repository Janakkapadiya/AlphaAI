from typing import Literal

from bson import ObjectId
from fastapi import HTTPException, status
from pydantic import BaseModel
from pymongo import ReturnDocument

from chat.model import (
    Conversation,
    Message,
    conversations_collection,
    messages_collection,
    utc_now,
)

# user_id below always comes from the x-user-id header the gateway sets (see
# routes/chat_routes.py), so it's the logged-in user.


# ---- request bodies (req.body) ----

class SaveMessageRequest(BaseModel):
    conversation_id: str
    role: Literal["user", "assistant"]
    content: str


class UpdateConversationRequest(BaseModel):
    id: str
    title: str


# ---- helpers ----

async def _own_conversation(conversation_id: str, user_id: str) -> dict:
    """The conversation, if it exists AND belongs to this user; otherwise 404.

    Not in the team's code: without it, any logged-in user who knows (or
    guesses) a conversation id could read, write or rename someone else's chat.
    404 (not 403) so we don't even reveal that the id exists.
    """
    if not ObjectId.is_valid(conversation_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "conversation not found")
    doc = await conversations_collection().find_one(
        {"_id": ObjectId(conversation_id), "user_id": user_id}
    )
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "conversation not found")
    return doc


# ---- controllers ----
# (each Node catch -> 500 is left out: FastAPI returns 500 on unexpected errors)

async def create_conversation(user_id: str) -> Conversation:
    # const conversation = await Conversation.create({ userId })
    conversation = Conversation(user_id=user_id)
    result = await conversations_collection().insert_one(conversation.model_dump(exclude={"id"}))
    conversation.id = str(result.inserted_id)
    return conversation


async def get_conversations(user_id: str) -> list[Conversation]:
    # const conversation = await Conversation.find({ userId }).sort({ updatedAt: -1 })
    cursor = conversations_collection().find({"user_id": user_id}).sort("updated_at", -1)
    return [Conversation.model_validate(doc) async for doc in cursor]


async def save_message(body: SaveMessageRequest, user_id: str) -> Message:
    await _own_conversation(body.conversation_id, user_id)

    # const message = await Message.create({ conversationId, content, role })
    message = Message(conversation_id=body.conversation_id, role=body.role, content=body.content)
    result = await messages_collection().insert_one(message.to_mongo())
    message.id = str(result.inserted_id)

    # Not in the team's code: bump the conversation's updated_at, so the
    # newest-first list (get_conversations) puts the chat you just used on top.
    await conversations_collection().update_one(
        {"_id": ObjectId(body.conversation_id)}, {"$set": {"updated_at": utc_now()}}
    )
    return message


async def get_messages(conversation_id: str, user_id: str) -> list[Message]:
    await _own_conversation(conversation_id, user_id)

    # const messages = await Message.find({ conversationId }).sort({ createdAt: -1 })
    cursor = messages_collection().find({"conversation_id": ObjectId(conversation_id)}).sort("created_at", -1)
    return [Message.model_validate(doc) async for doc in cursor]


async def update_conversation(body: UpdateConversationRequest, user_id: str) -> Conversation:
    await _own_conversation(body.id, user_id)

    # const conversation = await Conversation.findByIdAndUpdate(id, { title })
    # Mongoose's findByIdAndUpdate returns the OLD document unless you pass
    # { new: true }; ReturnDocument.AFTER returns the updated one (new title).
    doc = await conversations_collection().find_one_and_update(
        {"_id": ObjectId(body.id), "user_id": user_id},
        {"$set": {"title": body.title, "updated_at": utc_now()}},
        return_document=ReturnDocument.AFTER,
    )
    return Conversation.model_validate(doc)
