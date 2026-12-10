import os
import json

import requests
from dotenv import load_dotenv
from pathlib import Path

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

BASE_URL = os.getenv("RYUJIN_API_URL", "http://127.0.0.1:8001").rstrip("/")


class APIError(RuntimeError):
    pass


def _check_response(response):
    if response.ok:
        return
    if response.status_code == 401:
        message = "Your sign-in has expired. Sign out and sign in again."
    elif response.status_code == 404:
        message = "This conversation is unavailable for your account."
    elif response.status_code == 413:
        message = "Choose a PDF smaller than 10 MB."
    else:
        message = "Ryujin could not complete this request. Please try again."
    raise APIError(message)


def _conversation_request(method, path, access_token, **kwargs):
    try:
        response = requests.request(
            method, f"{BASE_URL}/conversations{path}",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=(10, 30), **kwargs,
        )
    except requests.RequestException:
        raise APIError("Could not reach Ryujin to load or save your chats. Please try again.") from None
    _check_response(response)
    try:
        return response.json()
    except ValueError:
        raise APIError("Ryujin returned an unexpected conversation response.") from None


def list_conversations(access_token):
    return _conversation_request("GET", "", access_token)


def create_conversation(title, access_token):
    return _conversation_request("POST", "", access_token, json={"title": title})


def get_conversation(thread_id, access_token):
    return _conversation_request("GET", f"/{thread_id}", access_token)


def stream_chat(message: str, thread_id: str, on_status=None, access_token=None):
    with requests.post(
        f"{BASE_URL}/chat/stream",
        json={
            "message": message,
            "thread_id": thread_id,
            "include_status": on_status is not None,
        },
        stream=True,
        headers={"Authorization": f"Bearer {access_token}"} if access_token else {},
        timeout=(15, 180),
    ) as response:

        _check_response(response)

        # Preserve compatibility while Render and Streamlit update separately.
        if "application/x-ndjson" not in response.headers.get("Content-Type", ""):
            if on_status:
                on_status("Ryujin is preparing a response...")
            for chunk in response.iter_content(chunk_size=None, decode_unicode=True):
                if chunk:
                    yield chunk
            return

        response.encoding = "utf-8"
        complete = False
        for line in response.iter_lines(chunk_size=1, decode_unicode=True):
            if not line:
                continue
            event = json.loads(line)
            if event["type"] == "status" and on_status:
                on_status(event["label"])
            elif event["type"] == "token":
                yield event["content"]
            elif event["type"] == "error":
                raise RuntimeError(event["message"])
            elif event["type"] == "done":
                complete = True
        if not complete:
            raise RuntimeError("The connection ended before the response completed. Please try again.")


def upload_file(file, thread_id: str, access_token=None):

    response = requests.post(
        f"{BASE_URL}/files/upload",
        data={
            "thread_id": thread_id, #sends thread_id which it so the the files data can be associated in that thread_id state in the graph
        },
        files={
            "file": (
                file.name,
                file.getvalue(),
                file.type,
            )
        },
        headers={"Authorization": f"Bearer {access_token}"} if access_token else {},
        timeout=(15, 180),
    )

    _check_response(response)

    return response.json()# GETS THE RESPONSE
