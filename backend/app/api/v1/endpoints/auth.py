from fastapi import APIRouter, Depends

from app.models import User
from app.schemas.auth import AuthUserRead
from app.services.auth import get_current_user

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.get("/me", response_model=AuthUserRead, summary="Get the authenticated workspace user")
def read_current_user(
    user: User = Depends(get_current_user),
) -> AuthUserRead:
    return AuthUserRead(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
    )
