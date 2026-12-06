from fastapi import APIRouter, Depends

from app.auth import get_telegram_user
from app.models import User
from app.schemas import UserResponse

router = APIRouter(prefix="/api", tags=["users"])


@router.get("/me", response_model=UserResponse)
async def get_me(user: User = Depends(get_telegram_user)) -> User:  # noqa: B008
    return user
