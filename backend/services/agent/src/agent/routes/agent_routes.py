from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile, status
from fastapi.responses import RedirectResponse

from agent.controllers import agent_controller, upload_controller
from agent.controllers.agent_controller import AgentRequest
from agent.controllers.upload_controller import UploadedFile

router = APIRouter()


# The gateway sets x-user-id after `protect`. Missing means the request didn't
# come through the gateway, so refuse it. (Header() x_user_id reads "x-user-id".)
def current_user_id(x_user_id: str | None = Header(default=None)) -> str:
    if not x_user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing x-user-id (call through the gateway)")
    return x_user_id


# The gateway strips "/agent": the browser calls /api/agent/chat.
# body: { prompt, conversation_id }  ->  the AI's answer (a JSON string, like the team's res.json(response))
@router.post("/chat")
async def chat(body: AgentRequest, user_id: str = Depends(current_user_id)) -> str:
    return await agent_controller.agent(body, user_id)


# multipart/form-data with a "file" field  ->  {key, name, content_type, size, url}
# Browser: /api/agent/upload
@router.post("/upload")
async def upload(file: UploadFile = File(...), user_id: str = Depends(current_user_id)) -> UploadedFile:
    return await upload_controller.upload(file, user_id)


# A fresh 1-hour link for one of your uploads: /api/agent/file-url?key=uploads/...
@router.get("/file-url")
async def file_url(key: str = Query(...), user_id: str = Depends(current_user_id)) -> dict:
    return {"url": await upload_controller.file_url(key, user_id)}


# Stable image address for chat messages: <img src="/api/agent/media/generated/...">.
# Checks the owner, then redirects to a fresh presigned S3 link, so images in old
# chats keep working even though each S3 link expires after an hour.
# ?download=1 makes the browser save the file instead of showing it.
@router.get("/media/{key:path}")
async def media(key: str, download: bool = False, user_id: str = Depends(current_user_id)) -> RedirectResponse:
    url = await upload_controller.file_url(key, user_id, download)
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "private, max-age=3000"})
