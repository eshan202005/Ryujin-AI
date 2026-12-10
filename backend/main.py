from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.graphs.checkpointer import initialize_checkpointer, close_checkpointer
from backend.routers.root import router as root_router
from backend.routers.chat import router as chat_router
from backend.routers.files import file_router
from backend.routers.auth import router as auth_router
from backend.routers.conversations import router as conversations_router
from backend.services.conversation_service import initialize_conversations


@asynccontextmanager
async def lifespan(app: FastAPI):
    await initialize_checkpointer()
    try:
        await initialize_conversations()
        yield
    finally:
        await close_checkpointer()


app = FastAPI(
    title="Ryujin AI",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(root_router,tags=["Root"])
app.include_router(chat_router, prefix="/chat", tags=["Chat"])
app.include_router(file_router, prefix="/files", tags=["Files"])
app.include_router(auth_router, prefix="/auth", tags=["Authentication"])
app.include_router(conversations_router, prefix="/conversations", tags=["Conversations"])
