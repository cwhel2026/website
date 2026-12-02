import hashlib
from unittest.mock import AsyncMock

import pytest

from app.services.quote_journey import token_digest, link_journey


def test_token_digest_is_sha256():
    assert token_digest("example") == hashlib.sha256(b"example").hexdigest()
    assert len(token_digest("example")) == 64


@pytest.mark.asyncio
async def test_invalid_token_does_not_query_database():
    db = AsyncMock()
    assert not await link_journey(db, None, "fingerprint", "quote")
    assert not await link_journey(db, "short", "fingerprint", "quote")
    db.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_unknown_token_cannot_link():
    db = AsyncMock()
    db.scalar.return_value = None
    assert not await link_journey(db, "a" * 43, "fingerprint", "quote")
    db.flush.assert_not_awaited()
