from fastapi import APIRouter, Depends, Header, HTTPException, status

from chat.controllers import chat_controller
from chat.controllers.chat_controller import SaveMessageRequest, UpdateConversationRequest
from chat.model import Conversation, Message

router = APIRouter()


# const userId = req.headers["x-user-id"]
# The gateway sets it after `protect`. Missing means the request didn't come
# through the gateway, so refuse it. (Header() x_user_id reads "x-user-id".)
def current_user_id(x_user_id: str | None = Header(default=None)) -> str:
    if not x_user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing x-user-id (call through the gateway)")
    return x_user_id


# The gateway strips "/chat": the browser calls /api/chat/create-conversation etc.


# router.get("/create-conversation", createConversation)
# POST here, not GET: it creates something. Browsers and link previews may
# send GET requests on their own (prefetch), which would create empty chats.
@router.post("/create-conversation")
async def create_conversation(user_id: str = Depends(current_user_id)) -> Conversation:
    return await chat_controller.create_conversation(user_id)


# router.get("/get-conversations", getConversations)
@router.get("/get-conversations")
async def get_conversations(user_id: str = Depends(current_user_id)) -> list[Conversation]:
    return await chat_controller.get_conversations(user_id)


# router.post("/update-conversation", updateConversation)   body: { id, title }
@router.post("/update-conversation")
async def update_conversation(
    body: UpdateConversationRequest, user_id: str = Depends(current_user_id)
) -> Conversation:
    return await chat_controller.update_conversation(body, user_id)


# router.post("save-message", saveMessage)   body: { conversation_id, role, content }
@router.post("/save-message")
async def save_message(body: SaveMessageRequest, user_id: str = Depends(current_user_id)) -> Message:
    return await chat_controller.save_message(body, user_id)


# router.get("get-messages/:conversationId", getMessages)
# {conversation_id} in the path = Express's :conversationId (req.params)
@router.get("/get-messages/{conversation_id}")
async def get_messages(conversation_id: str, user_id: str = Depends(current_user_id)) -> list[Message]:
    return await chat_controller.get_messages(conversation_id, user_id)
