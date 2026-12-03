import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from app.services.ai.employee_experience import experience_row, employee_experience


def test_report_is_not_verified_outcome():
    row = SimpleNamespace(id="123", created_at=datetime.now(UTC),
        detail_json=json.dumps({"question": "Scale?", "reply": "Test Preston", "evidence_tools": ["capacity"]}))
    result = experience_row(row)
    assert result["outcome_status"] == "not_verified"
    assert result["previous_recommendation"] == "Test Preston"


def test_malformed_report_ignored():
    assert experience_row(SimpleNamespace(detail_json="[]")) is None
    assert experience_row(SimpleNamespace(detail_json="bad")) is None


@pytest.mark.asyncio
async def test_invalid_department_rejected_before_query():
    db = AsyncMock()
    with pytest.raises(ValueError):
        await employee_experience(db, "unknown")
    db.scalars.assert_not_awaited()
