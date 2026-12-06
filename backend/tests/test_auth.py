import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest
from fastapi import HTTPException

from app.auth import validate_telegram_init_data


def build_init_data(bot_token: str, **overrides: object) -> str:
    values: dict[str, str] = {
        "auth_date": str(int(time.time())),
        "query_id": "AAHdF6IQAAAAAN0XohDhrOr",
        "user": json.dumps({"id": 123456, "first_name": "Matt", "username": "matt"}),
    }
    values.update({key: str(value) for key, value in overrides.items()})
    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


def test_valid_init_data() -> None:
    bot_token = "123456:test-token"
    init_data = build_init_data(bot_token)

    user = validate_telegram_init_data(init_data, bot_token)

    assert user["id"] == 123456
    assert user["username"] == "matt"


def test_rejects_tampered_init_data() -> None:
    bot_token = "123456:test-token"
    init_data = build_init_data(bot_token)

    tampered = init_data.replace("Matt", "Mallory")
    with pytest.raises(HTTPException) as exc_info:
        validate_telegram_init_data(tampered, bot_token)

    assert exc_info.value.status_code == 401


def test_rejects_expired_init_data() -> None:
    bot_token = "123456:test-token"
    init_data = build_init_data(bot_token, auth_date=int(time.time()) - 90000)

    with pytest.raises(HTTPException) as exc_info:
        validate_telegram_init_data(init_data, bot_token)

    assert exc_info.value.status_code == 401
