import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.models import User


def validate_telegram_init_data(
    init_data: str, bot_token: str, max_age_seconds: int = 86400
) -> dict:
    if not bot_token:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="BOT_TOKEN is not configured",
        )

    values = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = values.pop("hash", None)
    if not received_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing initData hash",
        )

    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(values.items())
    )
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(
        secret_key, data_check_string.encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(received_hash, expected_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Telegram initData",
        )

    auth_date = int(values.get("auth_date", "0"))
    if auth_date <= 0 or time.time() - auth_date > max_age_seconds:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Telegram initData expired",
        )

    user_raw = values.get("user")
    if not user_raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Telegram user",
        )
    user = json.loads(user_raw)
    if not isinstance(user, dict) or not isinstance(user.get("id"), int):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Telegram user",
        )
    return user


async def get_telegram_user(
    authorization: str = Header(alias="Authorization"),
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> User:
    scheme, separator, init_data = authorization.partition(" ")
    if not separator or scheme.lower() != "tma" or not init_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization: tma <initData> required",
        )

    telegram_user = validate_telegram_init_data(init_data, get_settings().bot_token)
    user = await db.get(User, telegram_user["id"])
    if user is None:
        user = User(
            id=telegram_user["id"],
            username=telegram_user.get("username"),
            first_name=telegram_user.get("first_name", ""),
        )
        db.add(user)
    else:
        user.username = telegram_user.get("username")
        user.first_name = telegram_user.get("first_name", user.first_name)
    await db.commit()
    await db.refresh(user)
    return user
