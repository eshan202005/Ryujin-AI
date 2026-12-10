from fastapi import APIRouter, Depends

from backend.models import AuthUser, ChatRequest, ChatResponse
from backend.services.chat_service import chat , stream_chat
from backend.services.auth_service import get_current_user
from backend.services.conversation_service import require_conversation, touch_conversation

router = APIRouter()


@router.post("/", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest, user: AuthUser = Depends(get_current_user)):

    await require_conversation(user.id, request.thread_id)
    await touch_conversation(user.id, request.thread_id)

    response = await chat(
        request.message,
        str(request.thread_id),
    )

    return ChatResponse(
        response=response
    )
from fastapi.responses import StreamingResponse

@router.post("/stream")
async def stream_chat_endpoint(request: ChatRequest, user: AuthUser = Depends(get_current_user)):
    # Reject unauthorized access before starting a 200 streaming response.
    await require_conversation(user.id, request.thread_id)
    await touch_conversation(user.id, request.thread_id)
    return StreamingResponse(
        stream_chat(
            request.message,
            str(request.thread_id),
            include_status=request.include_status,
        ),
        media_type="application/x-ndjson" if request.include_status else "text/plain",
    )
