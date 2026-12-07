import uuid
from unittest.mock import AsyncMock

import pytest

from app.api.tracks import user_owns_track


@pytest.mark.asyncio
async def test_track_access_requires_matching_owner() -> None:
    db = AsyncMock()
    db.scalar.return_value = None

    owned = await user_owns_track(db, uuid.uuid4(), user_id=123)

    assert owned is False


@pytest.mark.asyncio
async def test_track_access_allows_matching_owner() -> None:
    db = AsyncMock()
    db.scalar.return_value = 123

    owned = await user_owns_track(db, uuid.uuid4(), user_id=123)

    assert owned is True
