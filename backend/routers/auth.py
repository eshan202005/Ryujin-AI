from fastapi import APIRouter, Depends

from backend.models import AuthUser
from backend.services.auth_service import get_current_user

router = APIRouter()


# main.py adds /auth, so this becomes GET /auth/me.
@router.get("/me", response_model=AuthUser)
async def current_user_endpoint(user: AuthUser = Depends(get_current_user)):
    # FastAPI runs get_current_user first. If verification fails, this function
    # never runs. Otherwise, return the verified person's ID and email.
    # This endpoint checks identity; the Streamlit login form obtains the token.
    return user
