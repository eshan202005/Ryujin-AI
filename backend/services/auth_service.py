import os

import httpx
from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.models import AuthUser

# Load the Supabase URL and publishable key from .env for local development.
load_dotenv()

# This reads the Bearer token; Supabase below checks whether it is valid.
# auto_error=False lets us return our own "Sign in" message when it is missing.
bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> AuthUser:
    """Verify this request's login token and return the person it belongs to.

    Built: identity verification. No conversation is created or loaded here.
    Chat/history/upload endpoints depend on this function and check
    that the requested thread belongs to user.id in our Neon ownership table.
    Always use the verified ID, never an owner ID supplied by the frontend.
    """
    # Read the user's access token from Authorization: Bearer <token>.
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Sign in to continue.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # These settings identify our Supabase project, not the signed-in person.
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not url or not key:
        raise HTTPException(status_code=503, detail="Authentication is not configured.")

    # Supabase verifies the token. The publishable key identifies our project;
    # the access token identifies the person making this particular request.
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{url}/auth/v1/user",
                headers={
                    "apikey": key,
                    "Authorization": f"Bearer {credentials.credentials}",
                },
            )
    except httpx.RequestError:
        # A connection failure is different from an incorrect login.
        raise HTTPException(
            status_code=503, detail="Authentication is temporarily unavailable."
        ) from None

    if response.status_code in (401, 403):
        # Stop this request: Supabase did not accept the user's token.
        raise HTTPException(
            status_code=401,
            detail="Your login is invalid or expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if response.status_code != 200:
        raise HTTPException(
            status_code=503, detail="Authentication is temporarily unavailable."
        )

    # Keep only the verified ID and email. Ownership checks use
    # the stable ID; an email can change and should not be a chat's owner key.
    try:
        return AuthUser.model_validate(response.json())
    except ValueError:
        raise HTTPException(
            status_code=503, detail="Authentication returned an invalid response."
        ) from None
