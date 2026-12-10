"""Supabase login requests. User tokens live only in that Streamlit session."""

import os
import time
from uuid import UUID

import requests

from .api import BASE_URL


class AuthError(Exception):
    def __init__(self, message, *, expired=False):
        super().__init__(message)
        self.expired = expired


def auth_configured():
    return bool(os.getenv("SUPABASE_URL", "").strip() and
                os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip())


def _supabase_request(path, *, payload=None, token=None, params=None):
    if not auth_configured():
        raise AuthError("Sign-in is not configured yet. Add the Supabase settings and restart Ryujin.")

    headers = {"apikey": os.environ["SUPABASE_PUBLISHABLE_KEY"].strip()}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.post(
            f"{os.environ['SUPABASE_URL'].strip().rstrip('/')}/auth/v1/{path}",
            headers=headers, json=payload, params=params, timeout=(10, 20),
        )
    except requests.RequestException:
        raise AuthError("Could not reach the sign-in service. Please try again.") from None

    if not response.ok:
        try:
            code = response.json().get("error_code", "")
        except (ValueError, AttributeError):
            code = ""
        messages = {
            "invalid_credentials": "The email or password is incorrect.",
            "email_not_confirmed": "Confirm your email first, then come back to sign in.",
            "weak_password": "Choose a stronger password and try again.",
            "user_already_exists": "Try signing in with this email instead.",
            "signup_disabled": "New accounts are not available right now.",
            "email_provider_disabled": "Email sign-in is not enabled for this workspace.",
            "email_address_invalid": "Enter a valid email address.",
            "email_address_not_authorized": "Email delivery is not configured for this address yet. The project owner needs to configure Supabase email delivery.",
            "over_email_send_rate_limit": "Too many emails requested. Please wait before trying again.",
            "captcha_failed": "The sign-in service requires a CAPTCHA. Contact the project owner.",
        }
        if response.status_code == 429:
            message = "Too many attempts. Please wait before trying again."
        elif response.status_code >= 500:
            message = "The sign-in service is temporarily unavailable. Please try again."
        else:
            message = messages.get(code, "Could not complete sign-in. Check your details and try again.")
        raise AuthError(message, expired=path == "token" and params == {"grant_type": "refresh_token"}
                        and response.status_code in (400, 401, 403))

    if response.status_code == 204:
        return {}
    try:
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError
        return data
    except ValueError:
        raise AuthError("The sign-in service returned an unexpected response. Please try again.") from None


def verify_identity(access_token):
    # FastAPI, rather than a frontend-supplied user ID, confirms the identity.
    try:
        response = requests.get(
            f"{BASE_URL}/auth/me",
            headers={"Authorization": f"Bearer {access_token}"}, timeout=(10, 20),
        )
    except requests.RequestException:
        raise AuthError("Could not reach Ryujin. Check that the backend is running and try again.") from None
    if response.status_code == 401:
        raise AuthError("Your session has expired. Please sign in again.", expired=True)
    if response.status_code != 200:
        raise AuthError("Ryujin could not verify your sign-in. Please try again shortly.")
    try:
        user = response.json()
        UUID(user["id"])
        if user.get("email") is not None and not isinstance(user["email"], str):
            raise ValueError
        return {"id": user["id"], "email": user.get("email")}
    except (ValueError, TypeError, KeyError, AttributeError):
        raise AuthError("Ryujin returned an unexpected identity response. Please try again.") from None


def _verified_session(data):
    try:
        access = data["access_token"]
        refresh = data["refresh_token"]
        if not isinstance(access, str) or not access or not isinstance(refresh, str) or not refresh:
            raise ValueError
        expires_at = float(data.get("expires_at") or time.time() + float(data["expires_in"]))
        if not time.time() < expires_at < float("inf"):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise AuthError("The sign-in service did not return a usable session. Please sign in again.") from None
    return {"access_token": access, "refresh_token": refresh,
            "expires_at": expires_at, "user": verify_identity(access)}


def sign_in(email, password):
    data = _supabase_request("token", payload={"email": email.strip(), "password": password},
                             params={"grant_type": "password"})
    return _verified_session(data)


def sign_up(email, password):
    data = _supabase_request("signup", payload={"email": email.strip(), "password": password})
    # With email confirmation enabled, signup creates no authenticated session.
    return _verified_session(data) if data.get("access_token") else None


def refresh_session(session):
    data = _supabase_request("token", payload={"refresh_token": session["refresh_token"]},
                             params={"grant_type": "refresh_token"})
    return _verified_session(data)


def sign_out(session):
    _supabase_request("logout", token=session["access_token"], params={"scope": "local"})


def start_session(state, session):
    # Clear old chats, file widgets and pending prompts before changing identity.
    # Never cache a logged-in client or token globally across Streamlit users.
    state.clear()
    state["auth_session"] = session
    state["conversations"] = {}
    state["current_thread"] = None
    state["is_generating"] = False
    state["pending_prompt"] = None
    state["history_loaded"] = False
