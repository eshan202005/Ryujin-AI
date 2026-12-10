from uuid import UUID
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

class ChatRequest(BaseModel):
    message : str
    thread_id: UUID
    include_status: bool = False

class ChatResponse(BaseModel):
    response: str


class AuthUser(BaseModel):
    # Data returned after Supabase verifies the request's access token.
    # Conversation records store this verified ID as their owner.
    id: UUID
    email: str | None = None


class CreateConversationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(default="New Chat", min_length=1, max_length=120)


class ConversationSummary(BaseModel):
    thread_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ConversationDetail(ConversationSummary):
    messages: list[ConversationMessage] = Field(default_factory=list)
    files: list[dict] = Field(default_factory=list)
