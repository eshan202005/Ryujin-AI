import streamlit as st

from utils.api import APIError
from utils.conversation import create_conversation


def render_input():
    prompt = st.chat_input("Ask Ryujin anything...", disabled=st.session_state.is_generating)
    if not prompt:
        return
    if st.session_state.current_thread is None:
        # Save ownership before sending the first message to LangGraph.
        title = prompt[:40] + ("..." if len(prompt) > 40 else "")
        try:
            create_conversation(title)
        except APIError as error:
            st.error(str(error))
            return
    conversation = st.session_state.conversations[st.session_state.current_thread]
    conversation["messages"].append({"role": "user", "content": prompt})
    st.session_state.pending_prompt = prompt
    st.session_state.is_generating = True
    st.rerun()
