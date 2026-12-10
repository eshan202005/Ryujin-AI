"""Opt-in integration test against DATABASE_URL; creates and removes its own rows.

Run with RYUJIN_DATABASE_TESTS=1. It makes no model calls or Supabase accounts.
"""

import asyncio
import os
import unittest
from uuid import uuid4

from fastapi import HTTPException
from langchain_core.messages import AIMessage, HumanMessage


@unittest.skipUnless(os.getenv("RYUJIN_DATABASE_TESTS") == "1", "Live database tests are opt-in")
class DatabaseConversationTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = asyncio.SelectorEventLoop if os.name == "nt" else asyncio.new_event_loop

    async def test_two_owners_and_checkpoint_history(self):
        # Keep disposable integration-test data out of tracing services.
        os.environ["LANGSMITH_TRACING"] = "false"
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        from backend.graphs.checkpointer import initialize_checkpointer, close_checkpointer, checkpointer, get_connection_pool
        from backend.services import conversation_service as service
        await initialize_checkpointer()
        await service.initialize_conversations()
        user_a, user_b = uuid4(), uuid4()
        threads = []
        try:
            a = await service.create_conversation(user_a, "Disposable ownership test A")
            threads.append(a.thread_id)
            b = await service.create_conversation(user_b, "Disposable ownership test B")
            threads.append(b.thread_id)
            self.assertEqual([row.thread_id for row in await service.list_conversations(user_a)], [a.thread_id])
            self.assertEqual([row.thread_id for row in await service.list_conversations(user_b)], [b.thread_id])
            self.assertEqual(await service.list_conversations(uuid4()), [])
            for owner, thread in ((user_a, b.thread_id), (user_b, a.thread_id)):
                with self.assertRaises(HTTPException) as error:
                    await service.get_conversation(owner, thread)
                self.assertEqual(error.exception.status_code, 404)

            from backend.graphs.main_graph import main_graph
            config = {"configurable": {"thread_id": str(a.thread_id)}}
            await main_graph.aupdate_state(config, {
                "messages": [HumanMessage(content="Integration test question"), AIMessage(content="Integration test answer")],
                "files": [{"file_id": str(uuid4()), "filename": "test.pdf", "file_type": "application/pdf"}],
            }, as_node="writing")
            detail = await service.get_conversation(user_a, a.thread_id)
            self.assertEqual([message.content for message in detail.messages], ["Integration test question", "Integration test answer"])
            self.assertEqual(detail.files[0]["filename"], "test.pdf")
            await main_graph.aupdate_state(config, {
                "messages": [HumanMessage(content="Follow-up"), AIMessage(content="Follow-up answer")]
            }, as_node="writing")
            self.assertEqual(len((await service.get_conversation(user_a, a.thread_id)).messages), 4)

            # A pre-ownership checkpoint must not become accessible to any login.
            legacy_thread = uuid4()
            threads.append(legacy_thread)
            await main_graph.aupdate_state({"configurable": {"thread_id": str(legacy_thread)}}, {
                "messages": [HumanMessage(content="Unowned disposable checkpoint")]
            }, as_node="writing")
            with self.assertRaises(HTTPException) as error:
                await service.get_conversation(user_a, legacy_thread)
            self.assertEqual(error.exception.status_code, 404)
            await service.touch_conversation(user_a, a.thread_id)
        finally:
            # Exact random IDs allocated by this test only; no existing data.
            for thread in threads:
                await checkpointer.adelete_thread(str(thread))
                async with get_connection_pool().connection() as conn:
                    await conn.execute("DELETE FROM public.conversations WHERE thread_id = %s", (thread,))
            await close_checkpointer()
