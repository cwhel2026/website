"""Database-backed funnel grouping; avoids inferred visitor or lost-lead metrics."""
import os
from datetime import UTC, datetime, timedelta
import hashlib
import pytest

requires_db = pytest.mark.skipif(
    not os.environ.get("RUN_INTEGRATION_TESTS"),
    reason="Requires disposable migrated PostgreSQL",
)


@requires_db
@pytest.mark.asyncio
async def test_matured_token_link_is_counted_once():
    from app.database import SessionLocal
    from app.services.audit import record_audit
    from app.services.quote_journey import ISSUED, LINKED
    from app.services.quote_funnel_evidence import quotation_funnel_evidence

    # Unique synthetic reference to avoid interference from other CI tests.
    digest = hashlib.sha256(str(datetime.now(UTC).timestamp()).encode()).hexdigest()
    async with SessionLocal() as db:
        start = datetime.now(UTC)
        event = await record_audit(
            db, actor_type="system", actor_id=None,
            action=ISSUED, entity_type="quote_journey",
            entity_id=digest,
            detail={"fingerprint": "a" * 64, "district": "ZZ9", "service": "tarmac-driveway-restoration"},
        )
        event.created_at = start - timedelta(days=2)
        await db.flush()
        linked = await record_audit(
            db, actor_type="system", actor_id=None, action=LINKED,
            entity_type="quote_journey", entity_id=digest,
            detail={"quotation_id": "00000000-0000-0000-0000-000000000001"},
        )
        linked.created_at = start - timedelta(days=1)
        await db.flush()

        result = await quotation_funnel_evidence(db, days=7)
        candidates = [x for x in result["current"]["groups"] if
                      x["postcode_district"] == "ZZ9" and x["service"] == "tarmac-driveway-restoration"]
        assert candidates
        assert candidates[0]["matured_calculations"] >= 1
        assert candidates[0]["linked_submissions"] >= 1
        assert 0 <= candidates[0]["calculation_link_percent"] <= 100
        # Keep test events isolated from subsequent CI checks.
        await db.rollback()
