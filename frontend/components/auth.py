import time

import streamlit as st

from utils.auth import (
    AuthError, auth_configured, refresh_session, sign_in, sign_out, sign_up,
    start_session,
)
from utils.helpers import show_logo


def _submit(email, password, confirmation=None):
    if "@" not in email.strip() or not password:
        st.error("Enter your email and password to continue.")
        return
    if confirmation is not None:
        if len(password) < 8:
            st.error("Use at least 8 characters for your password.")
            return
        if password != confirmation:
            st.error("Your passwords do not match.")
            return
    try:
        with st.spinner("Creating your account..." if confirmation is not None else "Signing you in..."):
            session = sign_up(email, password) if confirmation is not None else sign_in(email, password)
    except AuthError as error:
        st.error(str(error))
        return
    if session is None:
        st.success("Check your inbox. If this address can be registered, you'll receive a confirmation email. Confirm it, then use the Sign in tab.")
        return
    start_session(st.session_state, session)
    st.rerun()


def render_auth():
    """Show the entrance to Ryujin. No chat history is loaded before login."""
    with st.container(key="auth_screen"):
        intro, form = st.columns([1.1, 1], gap="large", vertical_alignment="center")
        with intro:
            show_logo(width=84)
            st.markdown('''
<div class="auth-brand">RYUJIN <span>AI</span></div>
<div class="auth-eyebrow">YOUR NEXT IDEA STARTS HERE</div>
<h1 class="auth-headline">Make room<br>for possibility.</h1>
<p class="auth-description">A question to explore. A document to understand.<br>A thought worth turning into something.</p>
<div class="auth-capabilities"><span>Research</span><span>Code</span><span>Write</span><span>Document chat</span></div>
''', unsafe_allow_html=True)
        with form:
            with st.container(key="auth_panel"):
                st.markdown('<div class="auth-panel-eyebrow">WELCOME TO YOUR WORKSPACE</div>', unsafe_allow_html=True)
                st.markdown("## A little curiosity goes a long way.")
                st.caption("Sign in to Ryujin, or create an account to get started.")
                notice = st.session_state.pop("auth_notice", None)
                if notice:
                    st.info(notice)
                configured = auth_configured()
                if not configured:
                    st.info("Sign-in needs the Supabase connection settings. Add them to the app environment and restart Ryujin.")
                login, register = st.tabs(["Sign in", "Create account"])
                with login:
                    with st.form("login_form", clear_on_submit=True):
                        email = st.text_input("Email address", placeholder="you@example.com", key="login_email")
                        password = st.text_input("Password", type="password", placeholder="Your password", key="login_password")
                        submitted = st.form_submit_button("Sign in →", type="primary", use_container_width=True, disabled=not configured)
                    if submitted:
                        _submit(email, password)
                with register:
                    with st.form("signup_form", clear_on_submit=True):
                        email = st.text_input("Email address", placeholder="you@example.com", key="signup_email")
                        password = st.text_input("Password", type="password", placeholder="At least 8 characters", key="signup_password")
                        confirmation = st.text_input("Confirm password", type="password", placeholder="Enter your password again", key="signup_confirmation")
                        submitted = st.form_submit_button("Create account →", type="primary", use_container_width=True, disabled=not configured)
                    if submitted:
                        _submit(email, password, confirmation)
                    st.caption("After signup, check your email for a confirmation link.")
                st.markdown('<div class="auth-footnote">One workspace. Many possibilities.</div>', unsafe_allow_html=True)
                st.caption("Sign-in currently lasts for this page session. Refreshing the page requires signing in again.")


def require_sign_in():
    session = st.session_state.get("auth_session")
    if not session:
        render_auth()
        st.stop()
    # Renew expiring tokens during activity without sharing them across users.
    if session["expires_at"] <= time.time() + 60:
        try:
            st.session_state.auth_session = refresh_session(session)
        except AuthError as error:
            if error.expired:
                st.session_state.clear()
                st.session_state.auth_notice = "Your session has expired. Please sign in again."
                st.rerun()
            st.error(str(error))
            if st.button("Try verification again"):
                st.rerun()
            if st.button("Back to sign in"):
                st.session_state.clear()
                st.rerun()
            st.stop()


def render_account():
    with st.container(key="sidebar_account"):
        user = st.session_state.auth_session["user"]
        st.caption("SIGNED IN")
        st.text(user.get("email") or "Ryujin member")
        if st.button("Sign out", use_container_width=True, key="sign_out"):
            notice = "You're signed out of Ryujin."
            try:
                sign_out(st.session_state.auth_session)
            except AuthError:
                notice = "Signed out of this page. The sign-in service could not confirm session revocation."
            finally:
                st.session_state.clear()
            st.session_state.auth_notice = notice
            st.rerun()
