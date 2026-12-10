"""Ownership records alongside LangGraph's existing checkpoint tables."""

from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException

from backend.graphs.checkpointer import checkpointer, get_connection_pool
from backend.models import ConversationDetail, ConversationMessage, ConversationSummary


async def initialize_conversations():
    # Idempotent: creates the table/index once without deleting old checkpoints.
    sql = (Path(__file__).resolve().parents[1] / "migrations/001_conversations.sql").read_text()
    async with get_connection_pool().connection() as conn:
        async with conn.transaction():
            await conn.execute(sql, prepare=False)


async def create_conversation(user_id: UUID, title: str) -> ConversationSummary:
    # The server generates the thread ID. A client cannot claim an old thread.
    async with get_connection_pool().connection() as conn:
        cursor = await conn.execute(
            """INSERT INTO public.conversations (thread_id, user_id, title)
               VALUES (%s, %s, %s)
               RETURNING thread_id, title, created_at, updated_at""",
            (uuid4(), user_id, title),
        )
        return ConversationSummary.model_validate(await cursor.fetchone())


async def list_conversations(user_id: UUID) -> list[ConversationSummary]:
    async with get_connection_pool().connection() as conn:
        cursor = await conn.execute(
            """SELECT thread_id, title, created_at, updated_at
               FROM public.conversations WHERE user_id = %s
               ORDER BY updated_at DESC, thread_id""",
            (user_id,),
        )
        return [ConversationSummary.model_validate(row) for row in await cursor.fetchall()]


async def require_conversation(user_id: UUID, thread_id: UUID) -> ConversationSummary:
    async with get_connection_pool().connection() as conn:
        cursor = await conn.execute(
            """SELECT thread_id, title, created_at, updated_at
               FROM public.conversations WHERE thread_id = %s AND user_id = %s""",
            (thread_id, user_id),
        )
        row = await cursor.fetchone()
    if row is None:
        # Do not reveal whether another user owns this thread.
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return ConversationSummary.model_validate(row)


async def touch_conversation(user_id: UUID, thread_id: UUID):
    async with get_connection_pool().connection() as conn:
        await conn.execute(
            "UPDATE public.conversations SET updated_at = now() WHERE thread_id = %s AND user_id = %s",
            (thread_id, user_id),
        )


def _message_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(part.get("text", "") for part in content
                       if isinstance(part, dict) and part.get("type") in ("text", "output_text"))
    return ""


async def get_conversation(user_id: UUID, thread_id: UUID) -> ConversationDetail:
    summary = await require_conversation(user_id, thread_id)
    # Ownership is checked BEFORE reading checkpoints, including file metadata.
    snapshot = await checkpointer.aget_tuple({
        "configurable": {"thread_id": str(thread_id), "checkpoint_ns": ""}
    })
    values = snapshot.checkpoint.get("channel_values", {}) if snapshot else {}
    messages = []
    for message in values.get("messages", []):
        kind = getattr(message, "type", None)
        if kind not in ("human", "ai") or getattr(message, "tool_calls", None):
            continue
        text = _message_text(message.content)
        if text:
            messages.append(ConversationMessage(
                role="user" if kind == "human" else "assistant", content=text,
            ))
    return ConversationDetail(**summary.model_dump(), messages=messages, files=values.get("files", []))
