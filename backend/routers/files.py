from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from starlette.concurrency import run_in_threadpool
from pathlib import Path
import uuid

from backend.services.chat_service import get_graph
from backend.models import AuthUser
from backend.services.auth_service import get_current_user
from backend.services.conversation_service import require_conversation, touch_conversation


file_router = APIRouter()

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
MAX_PDF_BYTES = 10 * 1024 * 1024


def _store_pdf(file_path, data, file_id, filename, user_id, thread_id):
    from backend.rag.loader import load_document
    from backend.rag.splitter import split_documents
    from backend.rag.vector_store import vector_store
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_bytes(data)
    documents = load_document(str(file_path))
    chunks = split_documents(documents)
    if not chunks:
        raise ValueError("The PDF has no readable text.")
    for chunk in chunks:
        chunk.metadata.update({
            "file_id": file_id, "file_name": filename,
            "file_type": "application/pdf", "user_id": str(user_id),
            "thread_id": str(thread_id),
        })
    vector_store.add_documents(chunks)
    return len(chunks)


@file_router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    thread_id: uuid.UUID = Form(...),
    user: AuthUser = Depends(get_current_user),
):
    # Never write a file, embed text, or touch graph state before checking owner.
    await require_conversation(user.id, thread_id)
    file_id = str(uuid.uuid4())
    filename = (file.filename or "document.pdf").replace("\\", "/").rsplit("/", 1)[-1]
    try:
        if not filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Choose a PDF file.")
        data = await file.read(MAX_PDF_BYTES + 1)
    finally:
        await file.close()
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="Choose a PDF smaller than 10 MB.")

    # Unique server-generated paths prevent users overwriting each other's PDFs.
    file_path = UPLOAD_DIR / str(user.id) / str(thread_id) / f"{file_id}.pdf"
    try:
        chunk_count = await run_in_threadpool(
            _store_pdf, file_path, data, file_id, filename, user.id, thread_id,
        )
    except Exception:
        file_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Could not process this PDF. Choose a readable, unencrypted PDF and try again.") from None

    # File metadata stays in this conversation's LangGraph checkpoint.
    file_metadata = {
        "file_id": file_id,
        "filename": filename,
        "file_type": "application/pdf",
    }

    # Identify the already-authorized LangGraph conversation.
    config = {
        "configurable": {
            "thread_id": str(thread_id)
        }
    }

    # Read and append the current thread's file list.
    graph = get_graph()
    current_state = await graph.aget_state(config)

    existing_files = []

    if current_state.values:
        existing_files = current_state.values.get("files", [])

    updated_files = [
        *existing_files,
        file_metadata,
    ]

    # Save the updated file list under the same thread ID.
    await graph.aupdate_state(
        config,
        {
            "files": updated_files
        },
    )

    await touch_conversation(user.id, thread_id)
    return {
        "file_id": file_id,
        "filename": filename,
        "chunks": chunk_count,
        "file_type": "application/pdf",
    }
