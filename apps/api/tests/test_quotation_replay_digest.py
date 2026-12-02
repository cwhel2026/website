"""Quotation replay content binding is immutable but journey token can rotate."""
from app.schemas.quotation import QuotationSubmitRequest
from app.services.quotation_persist import _submission_digest


def _request(**overrides):
    data = {
        "full_name": "Example Customer", "email": "person@example.co.uk",
        "address_line1": "1 Example Lane", "town": "Ormskirk", "postcode": "L39 2YG",
        "service_slug": "tarmac-driveway-restoration",
        "surface_type": "tarmac", "surface_condition": "fair",
        "sections": [{"length_m": 10, "width_m": 4}],
        "input_fingerprint": "a" * 64, "intention": "ready_to_book",
    }
    data.update(overrides)
    return QuotationSubmitRequest(**data)


def test_same_submission_digest_is_repeatable():
    a = _request(journey_token="a" * 43)
    b = _request(journey_token="b" * 43)
    assert _submission_digest(a, a.input_fingerprint) == _submission_digest(b, b.input_fingerprint)


def test_replay_digest_changes_with_customer_intention_and_measurement():
    source = _request()
    basis = _submission_digest(source, source.input_fingerprint)
    assert _submission_digest(_request(email="someoneelse@example.co.uk"), source.input_fingerprint) != basis
    assert _submission_digest(_request(intention="estimate_requested"), source.input_fingerprint) != basis
    assert _submission_digest(_request(sections=[{"length_m": 5, "width_m": 8}]), source.input_fingerprint) != basis
    assert _submission_digest(source, "b" * 64) != basis


import uuid
from unittest.mock import AsyncMock
import pytest
from fastapi import HTTPException
from app.services.quotation_persist import _unique_reference


@pytest.mark.asyncio
async def test_reference_allocator_retries_collision(monkeypatch):
    refs = iter(["SC-20261202-ABCD", "SC-20261202-1234"])
    monkeypatch.setattr("app.services.quotation_persist._reference", lambda: next(refs))
    db = AsyncMock()
    db.scalar.side_effect = [uuid.uuid4(), None]
    result = await _unique_reference(db)
    assert result == "SC-20261202-1234"
    assert db.scalar.await_count == 2
    assert db.execute.await_count == 1


@pytest.mark.asyncio
async def test_reference_allocator_fails_closed_when_exhausted(monkeypatch):
    monkeypatch.setattr("app.services.quotation_persist._reference", lambda: "SC-20261202-ABCD")
    db = AsyncMock()
    db.scalar.return_value = uuid.uuid4()
    with pytest.raises(HTTPException) as exc:
        await _unique_reference(db)
    assert exc.value.status_code == 503
    assert db.scalar.await_count == 100
