"""Compact business dashboard must avoid bulk lists and test customer records."""
import os
import pytest
from sqlalchemy import select
from app.models.crm import Customer

requires_db = pytest.mark.skipif(not os.environ.get("RUN_INTEGRATION_TESTS"),
                                 reason="Disposable migrated PostgreSQL required")


@requires_db
@pytest.mark.asyncio
async def test_dashboard_summary_never_returns_unbounded_lists():
    from app.database import SessionLocal
    from app.services.dashboard_summary import dashboard_summary
    async with SessionLocal() as db:
        result = await dashboard_summary(db)
        assert result["lists_bounded_to"] == 5
        for name in ("recent_quotes", "recent_enquiries",
                     "outstanding_invoices", "pending_approvals"):
            assert isinstance(result[name], list)
            assert len(result[name]) <= 5
        assert "bank settlement" in result["basis"]
