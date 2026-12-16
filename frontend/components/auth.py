import time

import streamlit as st

from utils.auth import (
    AuthError, auth_configured, refresh_session, sign_in, sign_out, sign_up,
    start_session,
)
from utils.helpers import ASSETS_DIR, LOGO_IMAGE, _image_to_base64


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
        # The wide dragon is for the login hero; compact icons keep the original mark.
        hero_logo = ASSETS_DIR / "ryujin-dragon-horizontal.png"
        logo_path = hero_logo if hero_logo.exists() else LOGO_IMAGE
        logo = (
            f'<img src="data:image/png;base64,{_image_to_base64(logo_path)}" alt="Ryujin dragon">'
            if logo_path.exists() else '<span aria-hidden="true">✦</span>'
        )
        intro, form = st.columns([1, 1], gap="large", vertical_alignment="center")
        with intro:
            st.markdown(
                f'<div class="auth-wordmark">{logo}'
                '<div>RYUJIN <span class="auth-wordmark-ai">AI</span></div></div>',
                unsafe_allow_html=True,
            )
            st.markdown('''
<div class="auth-eyebrow"><span></span> YOUR SPACE TO THINK BIGGER</div>
<h1 class="auth-headline">Good ideas<br>start with <em>a spark.</em></h1>
<p class="auth-description">Meet your thinking partner. Explore a question, untangle<br class="auth-desktop-break"> a problem, or turn the first draft into something great.</p>
<div class="auth-feature-list">
<div><span class="auth-feature-icon">✧</span><div><strong>Follow your curiosity</strong><p>Research, write, and code in one conversation.</p></div></div>
<div><span class="auth-feature-icon">▤</span><div><strong>Bring your own context</strong><p>Upload a PDF. Find the answers inside.</p></div></div>
<div><span class="auth-feature-icon">↗</span><div><strong>Pick up where you left off</strong><p>Your conversations, saved to your account.</p></div></div>
</div>
<div class="auth-intro-footer">BUILT FOR THE WAY YOUR MIND WORKS.</div>
''', unsafe_allow_html=True)
        with form:
            with st.container(key="auth_panel"):
                st.markdown('<div class="auth-panel-eyebrow">YOUR PERSONAL AI WORKSPACE</div>', unsafe_allow_html=True)
                st.markdown("## Welcome to Ryujin")
                st.caption("A fresh thought, or right where you left off.")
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
                        submitted = st.form_submit_button("Continue →", type="primary", use_container_width=True, disabled=not configured)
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
                st.markdown('<div class="auth-footnote"><span>◇</span> Your space. Your conversations.</div>', unsafe_allow_html=True)
                st.caption("After refreshing, sign in again to return to your saved chats.")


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
