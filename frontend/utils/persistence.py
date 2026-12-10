"""Load this user's chat list through FastAPI; never query Neon from Streamlit."""

from .api import list_conversations


def conversation_from_api(data):
    return {
        "thread_id": str(data["thread_id"]),
        "name": data["title"],
        "messages": data.get("messages", []),
        "files": data.get("files", []),
        "created_at": data["created_at"],
        "updated_at": data["updated_at"],
    }


def load_persisted_conversations(access_token):
    # FastAPI verifies the token and filters records by the verified owner.
    # Full messages/files are loaded only when a conversation is selected.
    return {str(row["thread_id"]): conversation_from_api(row)
            for row in list_conversations(access_token)}
