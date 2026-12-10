import streamlit as st

from .api import create_conversation as save_conversation, get_conversation
from .persistence import conversation_from_api


def create_conversation(title="New Chat"):
    """Let FastAPI allocate the thread ID and save its verified owner in Neon."""
    result = save_conversation(title, st.session_state.auth_session["access_token"])
    conversation = conversation_from_api(result)
    thread_id = conversation["thread_id"]
    st.session_state.conversations = {
        thread_id: conversation, **st.session_state.conversations,
    }
    st.session_state.current_thread = thread_id


def open_conversation(thread_id):
    """Load saved messages and files only after the backend checks ownership."""
    result = get_conversation(thread_id, st.session_state.auth_session["access_token"])
    st.session_state.conversations[thread_id] = conversation_from_api(result)
    st.session_state.current_thread = thread_id
    st.session_state.pop("document_uploader", None)
