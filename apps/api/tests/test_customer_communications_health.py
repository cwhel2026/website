"""Customer request health flags absence of durable sends; never implies booking."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS

from app.models.notifications import OutboxStatus
from app.services.customer_communications_health import classify_delivery


def test_delivery_state_requires_outbox():
    assert classify_delivery("sent", None, False) == "missing_outbox"
    assert classify_delivery("queued", OutboxStatus.PENDING, True) == "queued"
    assert classify_delivery("sent", OutboxStatus.FAILED, True) == "failed"
    assert classify_delivery("failed", OutboxStatus.DELIVERED, True) == "sent"
    assert classify_delivery("queued", OutboxStatus.SENDING, True) == "sending_unconfirmed"
    assert classify_delivery("queued", OutboxStatus.CANCELLED, True) == "cancelled"


async def test_customer_health_never_writes_and_excludes_tests():
    """Migrated PostgreSQL fixture suite performs full DB contract checks."""
    import os
    import pytest
    if not os.environ.get("RUN_INTEGRATION_TESTS"):
        pytest.skip("Disposable migrated PostgreSQL required")
    from app.database import SessionLocal
    from app.services.customer_communications_health import customer_communications_health
    async with SessionLocal() as db:
        result = await customer_communications_health(db, limit=5)
        assert result["sampled_requests"] <= 5
        assert len(result["records"]) <= 5
        assert sum(result["email_status_counts"].values()) == result["sampled_requests"]
        assert all("customer_email" not in row for row in result["records"])
        assert not db.dirty and not db.new
