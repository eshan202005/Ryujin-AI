from uuid import UUID

from fastapi import APIRouter, Depends

from backend.models import AuthUser, CreateConversationRequest, ConversationDetail, ConversationSummary
from backend.services.auth_service import get_current_user
from backend.services import conversation_service

router = APIRouter()


@router.post("", response_model=ConversationSummary, status_code=201)
async def create_conversation(request: CreateConversationRequest, user: AuthUser = Depends(get_current_user)):
    # Owner comes from the verified token, never the request body.
    return await conversation_service.create_conversation(user.id, request.title)


@router.get("", response_model=list[ConversationSummary])
async def list_conversations(user: AuthUser = Depends(get_current_user)):
    return await conversation_service.list_conversations(user.id)


@router.get("/{thread_id}", response_model=ConversationDetail)
async def get_conversation(thread_id: UUID, user: AuthUser = Depends(get_current_user)):
    return await conversation_service.get_conversation(user.id, thread_id)
