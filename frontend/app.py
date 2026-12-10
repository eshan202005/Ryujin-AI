import streamlit as st


from utils.helpers import (
    load_css,
    set_background,
    LOGO_IMAGE,
)

from components.sidebar import render_sidebar
from components.header import render_header
from components.chat import render_chat
from components.input import render_input
from utils.chat_processor import process_pending_prompt
from components.auth import require_sign_in, render_account
from utils.persistence import load_persisted_conversations
from utils.api import APIError


# ==========================================================
# PAGE CONFIG
# ==========================================================

st.set_page_config(
    page_title="Ryujin AI",
    page_icon=str(LOGO_IMAGE) if LOGO_IMAGE.exists() else "🐉",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==========================================================
# LOAD GLOBAL STYLES
# ==========================================================

load_css()
set_background()

# The login screen runs before chat widgets or history access.
require_sign_in()

# ==========================================================
# SESSION STATE
# ==========================================================

user_id = st.session_state.auth_session["user"]["id"]
if st.session_state.get("history_owner_id") != user_id:
    st.session_state.conversations = {}
    st.session_state.current_thread = None
    st.session_state.is_generating = False
    st.session_state.pending_prompt = None
    st.session_state.history_loaded = False

if not st.session_state.get("history_loaded"):
    try:
        with st.spinner("Loading your conversations..."):
            st.session_state.conversations = load_persisted_conversations(
                st.session_state.auth_session["access_token"]
            )
        st.session_state.history_loaded = True
        st.session_state.history_owner_id = user_id
    except APIError as error:
        st.error(str(error))
        if st.button("Try loading chats again"):
            st.rerun()
        with st.sidebar:
            render_account()
        st.stop()
   

if "current_thread" not in st.session_state:
    st.session_state.current_thread = None

if "is_generating" not in st.session_state:
    st.session_state.is_generating = False
if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None
# ==========================================================
# SIDEBAR
# ==========================================================

with st.sidebar:
    render_sidebar()
    render_account()

render_header() #renders the header whenever reuns 
render_chat() #renders the chat interface, including the welcome screen and old messages
process_pending_prompt() #processes the pending prompt and displays the response from backend in chunks as it is being generated and then stores the response inside the messages list of the conversation dict
render_input() # takes the input as its the last thing and it makes genrating =true  then reruns the app so that chat_genrator can work
# and display the response from backend in chunks as it is being generated and then stores the response inside the messages list of the conversation dict
