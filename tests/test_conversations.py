import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, Header, HTTPException
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from backend.models import AuthUser, ConversationSummary
from backend.routers import conversations, chat, files
from backend.services import conversation_service as service
from backend.services.auth_service import get_current_user

USER_A, USER_B, THREAD_A, THREAD_B = (uuid4() for _ in range(4))
NOW = datetime.now(timezone.utc)


def summary(thread):
    return ConversationSummary(thread_id=thread, title="Saved chat", created_at=NOW, updated_at=NOW)


class ConversationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = FastAPI()
        for router, prefix in ((conversations.router, "/conversations"), (chat.router, "/chat"), (files.file_router, "/files")):
            self.app.include_router(router, prefix=prefix)

        async def identity(authorization: str | None = Header(default=None)):
            users = {"Bearer user-a": USER_A, "Bearer user-b": USER_B}
            if authorization not in users:
                raise HTTPException(401, "Sign in")
            return AuthUser(id=users[authorization])

        self.app.dependency_overrides[get_current_user] = identity
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

        async def require(user_id, thread_id):
            if {THREAD_A: USER_A, THREAD_B: USER_B}.get(thread_id) != user_id:
                raise HTTPException(404, "Conversation not found.")
            return summary(thread_id)

        for target in ("backend.services.conversation_service.require_conversation",
                       "backend.routers.chat.require_conversation", "backend.routers.files.require_conversation"):
            mock = patch(target, side_effect=require)
            mock.start()
            self.addCleanup(mock.stop)
        for target in ("backend.routers.chat.touch_conversation", "backend.routers.files.touch_conversation"):
            mock = patch(target, new_callable=AsyncMock)
            mock.start()
            self.addCleanup(mock.stop)

    async def call(self, method, path, user="a", **kwargs):
        return await self.client.request(method, path, headers={"Authorization": f"Bearer user-{user}"}, **kwargs)

    async def test_create_uses_verified_owner_and_rejects_owner_or_thread_injection(self):
        with patch.object(service, "create_conversation", new_callable=AsyncMock, return_value=summary(THREAD_A)) as create:
            response = await self.call("POST", "/conversations", json={"title": "Hello"})
            self.assertEqual(response.status_code, 201)
            create.assert_awaited_once_with(USER_A, "Hello")
            for extra in ({"user_id": str(USER_B)}, {"thread_id": str(THREAD_B)}):
                self.assertEqual((await self.call("POST", "/conversations", json={"title": "Hello", **extra})).status_code, 422)
            self.assertEqual(create.await_count, 1)

    async def test_list_uses_verified_owner(self):
        with patch.object(service, "list_conversations", new_callable=AsyncMock, return_value=[summary(THREAD_A)]) as listing:
            response = await self.call("GET", "/conversations")
            listing.assert_awaited_once_with(USER_A)
            self.assertEqual(response.json()[0]["thread_id"], str(THREAD_A))

    async def test_other_users_and_unowned_threads_never_read_checkpoints(self):
        with patch.object(service.checkpointer, "aget_tuple", new_callable=AsyncMock) as checkpoint:
            for thread in (THREAD_B, uuid4()):
                self.assertEqual((await self.call("GET", f"/conversations/{thread}")).status_code, 404)
            checkpoint.assert_not_awaited()

    async def test_history_restores_messages_and_files_without_tool_internals(self):
        messages = [HumanMessage(content="Question"),
                    AIMessage(content="Internal", tool_calls=[{"id": "c1", "name": "search", "args": {}}]),
                    ToolMessage(content="Tool result", tool_call_id="c1"), AIMessage(content="Answer")]
        snapshot = SimpleNamespace(checkpoint={"channel_values": {"messages": messages, "files": [{"filename": "notes.pdf"}]}})
        with patch.object(service.checkpointer, "aget_tuple", new_callable=AsyncMock, return_value=snapshot):
            result = (await self.call("GET", f"/conversations/{THREAD_A}")).json()
        self.assertEqual(result["messages"], [{"role": "user", "content": "Question"}, {"role": "assistant", "content": "Answer"}])
        self.assertEqual(result["files"], [{"filename": "notes.pdf"}])

    async def test_new_chat_has_empty_history(self):
        with patch.object(service.checkpointer, "aget_tuple", new_callable=AsyncMock, return_value=None):
            result = (await self.call("GET", f"/conversations/{THREAD_A}")).json()
        self.assertEqual(result["messages"], [])
        self.assertEqual(result["files"], [])

    async def test_cross_user_chat_rejected_before_model_or_stream(self):
        with patch.object(chat, "chat", new_callable=AsyncMock) as invoke, patch.object(chat, "stream_chat") as stream:
            for path in ("/chat/", "/chat/stream"):
                result = await self.call("POST", path, json={"message": "hi", "thread_id": str(THREAD_B)})
                self.assertEqual(result.status_code, 404)
            invoke.assert_not_awaited()
            stream.assert_not_called()

    async def test_owned_chat_uses_original_thread(self):
        with patch.object(chat, "chat", new_callable=AsyncMock, return_value="Answer") as invoke:
            result = await self.call("POST", "/chat/", json={"message": "hi", "thread_id": str(THREAD_A)})
            self.assertEqual(result.json(), {"response": "Answer"})
            invoke.assert_awaited_once_with("hi", str(THREAD_A))

    async def test_cross_user_upload_has_no_side_effects(self):
        with patch.object(files, "_store_pdf") as store, patch.object(files, "get_graph") as graph:
            result = await self.call("POST", "/files/upload", data={"thread_id": str(THREAD_B)}, files={"file": ("notes.pdf", b"PDF")})
            self.assertEqual(result.status_code, 404)
            store.assert_not_called()
            graph.assert_not_called()

    async def test_owned_upload_uses_unique_user_and_thread_path(self):
        graph = Mock(aget_state=AsyncMock(return_value=SimpleNamespace(values={})), aupdate_state=AsyncMock())
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(files, "UPLOAD_DIR", Path(folder)), patch.object(files, "_store_pdf", return_value=1) as store, patch.object(files, "get_graph", return_value=graph):
                result = await self.call("POST", "/files/upload", data={"thread_id": str(THREAD_A)}, files={"file": ("../notes.pdf", b"PDF")})
                self.assertEqual(result.status_code, 200)
                self.assertEqual(store.call_args.args[0].parent, Path(folder) / str(USER_A) / str(THREAD_A))
                UUID(store.call_args.args[0].stem)
        self.assertEqual(result.json()["filename"], "notes.pdf")
        graph.aupdate_state.assert_awaited_once()

    async def test_all_routes_require_identity(self):
        cases = [("GET", "/conversations", {}), ("POST", "/conversations", {"json": {"title": "Hi"}}),
                 ("GET", f"/conversations/{THREAD_A}", {}),
                 ("POST", "/chat/", {"json": {"message": "hi", "thread_id": str(THREAD_A)}}),
                 ("POST", "/chat/stream", {"json": {"message": "hi", "thread_id": str(THREAD_A)}}),
                 ("POST", "/files/upload", {"data": {"thread_id": str(THREAD_A)}, "files": {"file": ("a.pdf", b"PDF")}})]
        for method, path, kwargs in cases:
            self.assertEqual((await self.client.request(method, path, **kwargs)).status_code, 401)

    async def test_shared_host_execution_is_disabled(self):
        from backend.agents.coding.tools import python_execution, run_tests
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "must-not-exist"
            self.assertIn("No code or command was run", python_execution.invoke({"code": f"open({str(target)!r}, 'w').write('unsafe')"}))
            self.assertFalse(target.exists())
            self.assertIn("No code or command was run", run_tests.invoke({"test_command": "echo unsafe"}))
